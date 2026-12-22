#!/usr/bin/env python3
"""Continue the same ordinary chat through native reset in the disposable GUI fixture."""
import argparse
import asyncio
from datetime import timedelta
from decimal import Decimal
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.parse import urlsplit
from unittest.mock import patch

MODELS = ("goal584-a", "goal584-b")
COST = Decimal(".20")
RESULT = "/proof-private/calendar-browser-native.safe.json"


class CalendarProofError(AssertionError):
    pass


def require(condition, message):
    if not condition:
        raise CalendarProofError(message)


def snapshot(native, payer):
    from litellm.proxy.utils import hash_token
    from provision_cost_display import persisted_scope

    user = native.user_info(payer)
    keys = {model: native.key_info(payer, model) for model in MODELS}
    fields = ("max_budget", "spend", "budget_duration", "budget_reset_at")
    require(all(field in user for field in fields)
            and all(all(field in key for field in (*fields, "key_alias")) for key in keys.values()),
            "Calendar native user/key scalar fields are missing")
    require(user["user_id"] == payer and user["budget_duration"] == "1mo" and user["max_budget"] is not None
            and all(key["max_budget"] is None and (key.get("blocked") is False or key.get("blocked") is None)
                    and key["budget_duration"] == "1mo" for key in keys.values()),
            "Calendar browser requires one common monthly budget and two null keys")
    # Native /key/info deliberately removes the token field. Native /user/info
    # returns the same owned assignment hashes in its key list.
    assignments = user.get("keys")
    require(isinstance(assignments, list) and len(assignments) == len(MODELS)
            and all(isinstance(entry, dict) for entry in assignments), "Calendar native assignments are incomplete")
    projected_keys = {}
    for model, key in keys.items():
        key_hash = hash_token(native.keys[payer, model]["token"])
        matches = [entry for entry in assignments if entry.get("token") == key_hash]
        require(len(matches) == 1, "Calendar native assignment identity differs")
        assignment = matches[0]
        require(assignment.get("key_alias") == key["key_alias"] and assignment.get("models") == [model]
                and assignment.get("blocked") == key.get("blocked"),
                "Calendar native assignment details differ")
        projected_keys[model] = {**{field: key[field] for field in fields},
                                 "alias": key["key_alias"], "blocked": key.get("blocked"),
                                 "identity": hashlib.sha256(key_hash.encode()).hexdigest()}
    rows = [{"id": row["request_id"], "spend": row["spend"], "model": row["model_group"],
             "session": row["session_id"], "scope": persisted_scope(row, payer)}
            for row in native.logs(payer) if Decimal(str(row["spend"])) > 0]
    return {"user": {field: user[field] for field in fields},
            "keys": projected_keys, "rows": sorted(rows, key=lambda row: row["id"])}


async def reset_native(boundary, payer, key_hashes):
    from importlib.metadata import version
    import litellm
    from litellm.proxy import proxy_server as ps
    from litellm.proxy.common_utils import reset_budget_job, timezone_utils
    from litellm.proxy.utils import PrismaClient
    from prove_calendar_reset import clock_at, NATIVE_HASHES, native_sdk

    require(version("litellm") == "1.105.1" and ps.prisma_client is None,
            "Calendar GUI reset requires the pinned standalone native process")
    package = Path(litellm.__file__).parent
    require(all(hashlib.sha256((package / name).read_bytes()).hexdigest() == digest
                for name, digest in native_sdk.selected_hashes(NATIVE_HASHES).items()),
            "Calendar GUI reset owner differs from the pinned native source")

    config = await ps.proxy_config.get_config(config_file_path="/proof/config.yaml")
    general, settings = config["general_settings"], config["litellm_settings"]
    require(general["database_url"] == os.environ["DATABASE_URL"]
            and general["coordination_redis"] == {"host": "redis", "port": 6379}
            and general["custom_auth"] == "capture_webui_auth.gateway_auth"
            and settings.get("budget_rollover", False) is False and litellm.budget_rollover is False
            and settings.get("timezone", "UTC") == "UTC"
            and {row["model_name"] for row in config["model_list"]} == set(MODELS)
            and all(row["litellm_params"]["api_base"] == "http://provider:8000/v1"
                    and row["litellm_params"]["model"] == "openai/goal584-fake-" + row["model_name"][-1]
                    for row in config["model_list"]),
            "Calendar browser requires synthetic GUI native configuration")
    reset_settings = timezone_utils.BudgetResetSettings(timezone=settings.get("timezone") or "UTC",
        reset_time_of_day=timezone_utils.parse_budget_reset_time(settings.get("budget_reset_time")))
    redis = ps.proxy_config._init_coordination_redis(config=config)
    require(redis is not None and redis.namespace is None, "Expected disposable coordination Redis")
    ps._set_redis_usage_cache(redis)
    ps.proxy_logging_obj.update_values(redis_cache=redis)
    lock = ps.proxy_logging_obj.db_spend_update_writer.pod_lock_manager
    db = PrismaClient(database_url=general["database_url"], proxy_logging_obj=ps.proxy_logging_obj)
    try:
        await db.connect()
        require(await redis.ping() and ps.spend_counter_cache.redis_cache is redis and lock.redis_cache is redis,
                "Native reset cache/lease wiring differs")
        require(await redis.async_get_cache(lock.get_redis_lock_key(reset_budget_job.RESET_BUDGET_JOB_NAME)) is None,
                "Native reset lease is held")
        job = reset_budget_job.ResetBudgetJob(proxy_logging_obj=ps.proxy_logging_obj, prisma_client=db,
                                              reset_settings=reset_settings, pod_lock_manager=lock)
        ps.prisma_client = db
        at = boundary + timedelta(seconds=1)
        with patch.object(reset_budget_job, "datetime", clock_at(at)), patch.object(timezone_utils, "datetime", clock_at(at)):
            await asyncio.wait_for(job.reset_budget(), timeout=30)
        require(await redis.async_get_cache(lock.get_redis_lock_key(reset_budget_job.RESET_BUDGET_JOB_NAME)) is None,
                "Native reset lease was not released")
        # Observe the writer DB immediately, independently of the live
        # management endpoint and its caches.
        users = await db.writer_db.query_raw(
            'SELECT "max_budget","spend","budget_duration","budget_reset_at" '
            'FROM "LiteLLM_UserTable" WHERE "user_id"=$1', payer)
        keys = await db.writer_db.query_raw(
            'SELECT "key_alias","max_budget","spend","budget_duration","budget_reset_at","blocked" '
            'FROM "LiteLLM_VerificationToken" WHERE "user_id"=$1 ORDER BY "key_alias"', payer)
        require(len(users) == 1 and len(keys) == len(MODELS), "Calendar writer DB population differs")
        def project(row):
            return {**row, "budget_reset_at": str(row["budget_reset_at"]),
                    "spend": str(row["spend"]),
                    "max_budget": str(row["max_budget"]) if row["max_budget"] is not None else None}
        def cache_value(value):
            return None if value is None else str(value)
        counters = {"user": cache_value(await redis.async_get_cache(key="spend:user:" + payer)),
                    "models": {model: cache_value(await redis.async_get_cache(key="spend:key:" + key_hash))
                               for model, key_hash in key_hashes.items()}}
        return {"writer_db": {"user": project(users[0]), "keys": [project(row) for row in keys]},
                "redis_counters": counters}
    finally:
        try:
            await db.disconnect()
        finally:
            await redis.disconnect()


def worker(phase, restore_cap=None):
    from litellm.proxy.utils import hash_token
    from prove_gateway_auth import read_private, write_private
    from provision_webui import native_client
    from provision_cost_display import STATE
    from prove_calendar_reset import timestamp
    from prove_native_budgets import close_amount

    dsn = urlsplit(os.environ.get("DATABASE_URL", ""))
    require(os.environ.get("PROOF_GOAL649") == "true"
            and os.environ.get("PROOF_NATIVE_VARIANT") == "positive-floor-v1.105.1"
            and dsn.hostname == "postgres" and dsn.path == "/goal584",
            "Calendar continuation requires the disposable GUI database")
    state = read_private(STATE)
    require(state["stage"] == "setup_complete" and state["key_budget_duration"] == "1mo"
            and len(state["users"]) == 2 and len(state["native_keys"]) == 4,
            "Calendar continuation requires the existing GUI fixture")
    payer = state["users"][0]["id"]
    native = native_client(state)
    with native.opener.open("http://provider:8000/__proof/requests", timeout=5) as response:
        require(json.load(response).get("synthetic") is True, "Expected synthetic provider")
    if phase == "accounting-diagnostic":
        from provision_cost_display import persisted_scope
        rows = []
        for row in native.logs(payer):
            metadata = row.get("metadata") or {}
            if isinstance(metadata, str):
                metadata = json.loads(metadata)
            error = metadata.get("error_information")
            info = error if isinstance(error, dict) else {}
            try:
                scope = persisted_scope(row, payer)
            except Exception:
                scope = None
            rows.append({"id": row["request_id"], "status": row.get("status"), "spend": row.get("spend"),
                         "model": row.get("model_group"), "session": row.get("session_id"), "scope": scope,
                         "usage": {key: row.get(key) for key in ("prompt_tokens", "completion_tokens", "total_tokens")},
                         "metadata_status": metadata.get("status"),
                         "error_class": info.get("error_class"), "error_code": info.get("error_code"),
                         "error_budget_entity_type": info.get("error_budget_entity_type"),
                         "error_budget_entity_id_matches_user": info.get("error_budget_entity_id") == payer,
                         "error_budget_entity_id_matches_key": (info.get("error_budget_entity_id") is not None
                                                                and info.get("error_budget_entity_id") == row.get("api_key")),
                         "error_budget_limit": info.get("error_budget_limit"),
                         "error_budget_spend": info.get("error_budget_spend"),
                         "provider_request_id_present": info.get("error_provider_request_id") is not None,
                         "error_information_present": error is not None,
                         "cost_failure_debug_present": any(metadata.get(key) is not None for key in (
                             "response_cost_failure_debug_info", "response_cost_failure_debug_information"))})
        write_private(Path(RESULT), {"rows": rows})
        return
    before = snapshot(native, payer)
    if phase == "seed-raise":
        def seed_settled():
            current = snapshot(native, payer)
            if (close_amount(current["user"]["spend"], Decimal(".70"))
                    and all(close_amount(key["spend"], Decimal(".35")) for key in current["keys"].values())
                    and len(current["rows"]) == 2):
                return current
            return None
        before = native.poll("calendar seed native settlement", seed_settled)
    if phase in ("seed-budget", "seed-raise", "underfund", "exhaust", "zero-cap", "restore-cap"):
        spend = before["user"]["spend"]
        if phase == "seed-budget":
            require(spend == 0 and not before["rows"]
                    and all(key["spend"] == 0 for key in before["keys"].values()),
                    "Calendar seed requires an unused employee")
            cap = .70
        elif phase == "seed-raise":
            require(close_amount(before["user"]["max_budget"], Decimal(".70")),
                    "Calendar seed must consume the original common cap")
            cap = 2.0
        elif phase in ("zero-cap", "restore-cap"):
            require(close_amount(spend, Decimal(0)), "Zero-cap phase requires a freshly reset employee")
            if phase == "zero-cap":
                require(before["user"]["max_budget"] > 0, "Expected rearmed positive common cap")
                cap = 0.0
            else:
                require(before["user"]["max_budget"] == 0 and restore_cap is not None,
                        "Restore phase requires a paused common budget")
                restored = Decimal(restore_cap)
                require(restored.is_finite() and restored > 0 and close_amount(
                    restored, sum((Decimal(str(row["spend"])) for row in before["rows"]), Decimal(0))),
                    "Restored common budget differs from the old period's exhausted cap")
                cap = float(restored)
        else:
            require(Decimal(str(spend)) > Decimal(".10"), "Expected earlier paid GUI messages")
            cap = float(Decimal(str(spend)) - Decimal(".10")) if phase == "underfund" else spend
        native.ok("POST", "/user/update", body={"user_id": payer, "max_budget": cap})
        after = native.poll("lower common cap",
                            lambda: (current if (current := snapshot(native, payer))["user"]["max_budget"] == cap else None))
        require(before["keys"] == after["keys"] and before["rows"] == after["rows"]
                and {**before["user"], "max_budget": cap} == after["user"], "Cap change altered history or period")
    elif phase == "reset":
        boundary = timestamp(before["user"]["budget_reset_at"])
        require(boundary.day == 1 and (boundary.hour, boundary.minute, boundary.second) == (0, 0, 0),
                "GUI period is not a UTC calendar boundary")
        next_boundary = boundary.replace(year=boundary.year + (boundary.month == 12),
                                         month=1 if boundary.month == 12 else boundary.month + 1)
        require(before["user"]["spend"] >= before["user"]["max_budget"]
                and all(timestamp(key["budget_reset_at"]) == boundary for key in before["keys"].values()),
                "Expected exhausted common budget and aligned native periods")
        key_hashes = {model: hash_token(native.keys[payer, model]["token"]) for model in MODELS}
        reset_observation = asyncio.run(reset_native(boundary, payer, key_hashes))
        diagnostic = {"phase": "reset", "failed": True, **reset_observation, "management_read": None}
        write_private(Path(RESULT), diagnostic)
        after = snapshot(native, payer)
        diagnostic["management_read"] = after
        write_private(Path(RESULT), diagnostic)
        observed_db = reset_observation["writer_db"]
        observed_redis = reset_observation["redis_counters"]
        if (not close_amount(observed_db["user"]["spend"], Decimal(0))
                or any(not close_amount(key["spend"], Decimal(0)) for key in observed_db["keys"])
                or not close_amount(after["user"]["spend"], Decimal(0))
                or any(not close_amount(key["spend"], Decimal(0)) for key in after["keys"].values())):
            raise CalendarProofError("Native reset counters did not clear immediately")
        require(timestamp(observed_db["user"]["budget_reset_at"]) == next_boundary
                and all(timestamp(key["budget_reset_at"]) == next_boundary for key in observed_db["keys"])
                and observed_redis["user"] is None and all(value is None for value in observed_redis["models"].values()),
                "Native reset writer period or shared spend cache differs")
        require(after["rows"] == before["rows"] and after["user"]["max_budget"] == before["user"]["max_budget"]
                and after["user"]["budget_duration"] == "1mo"
                and timestamp(after["user"]["budget_reset_at"]) == next_boundary
                and all({k: v for k, v in after["keys"][model].items() if k not in ("spend", "budget_reset_at")}
                        == {k: v for k, v in before["keys"][model].items() if k not in ("spend", "budget_reset_at")}
                        and timestamp(after["keys"][model]["budget_reset_at"]) == next_boundary for model in MODELS),
                "Native reset lost history, cap, period or canonical assignment")
        after["reset_observation"] = reset_observation
    else:
        after = before
    write_private(Path(RESULT), after)


def browser(args):
    from prove_webui_browser import (Fixture, login, chat, same_money, write_json, expect, sync_playwright,
                                     text_content, safe_failure)
    from prove_admin_browser import STAFF_CALL_COST, STAFF_PROMPT_TOKENS, remember_submission
    from prove_calendar_reset import timestamp
    from verify_admin_calls import compare_provider

    target = urlsplit(args.base_url)
    require(target.scheme == "http" and target.port == 8080 and target.path in ("", "/")
            and not target.username and not target.password and not target.query and not target.fragment
            and isinstance(ipaddress.ip_address(target.hostname), ipaddress.IPv4Address)
            and ipaddress.ip_address(target.hostname).is_private,
            "Calendar browser target must be disposable private IPv4:8080")
    for private in (args.accounts, args.env_file):
        require(args.output.resolve() not in private.resolve().parents, "Private handoff cannot be uploaded")
    accounts = json.loads(args.accounts.read_text(encoding="utf-8"))["users"]
    require(len(accounts) == 2, "Expected two fixture employees")
    payer = accounts[0]["id"]
    fresh_seed = args.admin_receipt is None
    earlier, chat_id = [], None
    if not fresh_seed:
        receipt = json.loads(args.admin_receipt.read_text(encoding="utf-8"))
        require(receipt["passed"] is True and receipt["staff_ids"] == [account["id"] for account in accounts],
                "Missing accepted ordinary chat and fixture employees")
        earlier = [call for call in receipt["calls"] if call["user_id"] == payer]
        require(len(earlier) == 5 and sum(call["outcome"] == "success" for call in earlier) == 3
                and receipt["reopened_history"]["native_outcomes_and_visible_costs_preserved"] is True,
                "Calendar continuation requires the accepted three-success/two-denial chat")
        chat_id = receipt["reopened_history"]["chat_id"]
        require(all(call["chat_id"] == chat_id for call in earlier), "Calendar continuation needs the same chat")
    args.output.mkdir(exist_ok=True)
    fixture = Fixture(args.env_file, args.output)

    def native(phase, *, restore_cap=None):
        command = fixture.command + ["exec", "-T", "proxy", "python", "-B",
            "/proof/prove_calendar_browser.py", "--worker", phase]
        if restore_cap is not None:
            command += ["--restore-cap", restore_cap]
        result = subprocess.run(command, capture_output=True, text=True, timeout=75)
        if result.returncode != 0:
            marker = "CALENDAR_SAFE_FAILURE "
            detail = next((line[len(marker):] for line in result.stdout.splitlines() if line.startswith(marker)),
                          "unknown")
            if phase == "reset":
                diagnostic = subprocess.run(fixture.command + ["exec", "-T", "proxy", "cat", RESULT],
                                            capture_output=True, text=True, timeout=10)
                if diagnostic.returncode == 0:
                    data = json.loads(diagnostic.stdout)
                    if data.get("phase") == "reset" and data.get("failed") is True:
                        outcome["reset_diagnostic"] = data
            raise CalendarProofError("Calendar native operation failed: " + phase + ": " + detail)
        result = subprocess.run(fixture.command + ["exec", "-T", "proxy", "cat", RESULT],
                                capture_output=True, text=True, timeout=10)
        require(result.returncode == 0, "Calendar native receipt unavailable")
        return json.loads(result.stdout)

    def read_chat(page, token):
        response = page.context.request.get(args.base_url + "/api/v1/chats/" + chat_id,
                                            headers={"Authorization": "Bearer " + token}, timeout=10000)
        require(response.status == 200, "Cannot read ordinary persisted chat")
        data = response.json()
        require(data["id"] == chat_id and data["user_id"] == payer, "Calendar chat owner differs")
        return data["chat"]["history"]["messages"]

    def monthly(page, token):
        response = page.context.request.get(args.base_url + "/api/v1/employee-budgets/monthly",
                                            headers={"Authorization": "Bearer " + token}, timeout=10000)
        require(response.status == 200 and response.headers.get("cache-control") == "no-store",
                "Cannot read ordinary monthly budget")
        data = response.json()
        require(data["user_id"] == payer and data["budget_duration"] == "1mo"
                and {model["id"] for model in data["models"]} == set(MODELS)
                and all(model["allowed"] is True and model["ready"] is True
                        and {"cap_usd", "remaining_usd", "share_percent"}.isdisjoint(model)
                        for model in data["models"]), "Monthly GUI scope or readiness differs")
        return data

    outcome = {"schema": 1, "proof": "goal649-native-calendar-browser", "passed": False, "payer": payer, "chat_id": chat_id}
    with sync_playwright() as playwright:
        chrome = playwright.chromium.launch(channel="chrome", headless=True, args=["--no-sandbox"])
        context = None
        try:
            context, page, token = login(chrome, args.base_url, accounts[0])
            if fresh_seed:
                initial_provider = fixture.provider()
                require(initial_provider["synthetic"] is True and not initial_provider["requests"]
                        and not fixture.context()["requests"], "Calendar seed requires fresh synthetic observations")
                outcome["seed_budget"] = native("seed-budget")
                try:
                    control = fixture.provider_control({"prompt_tokens": STAFF_PROMPT_TOKENS, "completion_tokens": 5})
                    require(control["prompt_tokens"] == STAFF_PROMPT_TOKENS and control["completion_tokens"] == 5,
                            "Calendar seed usage control did not persist")
                    for index, model in enumerate((MODELS[0], MODELS[1], MODELS[1]), 1):
                        if index == 3:
                            outcome["seed_raised"] = native("seed-raise")
                        label = "calendar-seed-" + str(index)
                        call = chat(page, args.base_url, token, payer, model, "success", label, args.output,
                                    start_new=False, expected_costs=("0.35", f"{index * STAFF_CALL_COST:.2f}"))
                        chat_id = chat_id or call["chat_id"]
                        require(call["chat_id"] == chat_id, "Calendar seed model change opened another chat")
                        call["user_id"] = payer
                        remember_submission(call, fixture, label, page, args.base_url, token, payer)
                        if index == 1:
                            require(call["expected_model_messages"] == [{"role": "user", "content": "Hi"}],
                                    "Calendar seed did not start from the ordinary empty chat")
                        earlier.append(call)
                finally:
                    control = fixture.provider_control({"prompt_tokens": 10, "completion_tokens": 5})
                    require(control["prompt_tokens"] == 10 and control["completion_tokens"] == 5,
                            "Calendar seed usage control did not restore")
                deadline = time.monotonic() + 45
                while True:
                    seed_final = native("snapshot")
                    if (same_money(seed_final["user"]["spend"], 3 * STAFF_CALL_COST)
                            and same_money(seed_final["keys"][MODELS[0]]["spend"], STAFF_CALL_COST)
                            and same_money(seed_final["keys"][MODELS[1]]["spend"], 2 * STAFF_CALL_COST)
                            and len(seed_final["rows"]) == 3):
                        break
                    require(time.monotonic() < deadline, "Calendar seed native counters did not settle")
                    page.wait_for_timeout(250)
                outcome.update(chat_id=chat_id, seed_calls=earlier, seed_final=seed_final)
            else:
                page.goto(args.base_url + "/c/" + chat_id, wait_until="domcontentloaded")
                expect(page.locator("#chat-input")).to_be_visible(timeout=45_000)
            stored = read_chat(page, token)
            old_cost = sum((STAFF_CALL_COST for call in earlier if call["outcome"] == "success"), Decimal(0))
            outcome["underfunded"] = native("underfund")
            require(same_money(outcome["underfunded"]["user"]["spend"], old_cost),
                    "Old period spend differs from actual chat")
            negative = monthly(page, token)
            require(same_money(negative["budget_usd"], old_cost - Decimal(".10"))
                    and same_money(negative["spend_usd"], old_cost)
                    and same_money(negative["remaining_usd"], Decimal("-.10")),
                    "Lowered native budget must show negative monthly remaining")
            outcome["monthly_negative"] = negative
            physical_before = fixture.provider()
            require(physical_before["synthetic"] is True
                    and len(physical_before["requests"]) == (len(earlier) if fresh_seed else 0),
                    "Calendar continuation synthetic observation baseline differs")
            denied = chat(page, args.base_url, token, payer, MODELS[0], "budget_blocked", "before-reset-denied",
                          args.output, start_new=False)
            require(denied["chat_id"] == chat_id and fixture.provider() == physical_before, "Exhausted chat dispatched to provider")
            denied["user_id"] = payer
            remember_submission(denied, fixture, "before-reset-denied", page, args.base_url, token, payer)
            outcome["denied_before_reset"] = denied
            outcome["exhausted"] = native("exhaust")
            at_limit = monthly(page, token)
            require(same_money(at_limit["budget_usd"], old_cost)
                    and same_money(at_limit["spend_usd"], old_cost)
                    and same_money(at_limit["remaining_usd"], Decimal(0))
                    and outcome["underfunded"]["keys"] == outcome["exhausted"]["keys"]
                    and outcome["underfunded"]["rows"] == outcome["exhausted"]["rows"],
                    "Exact common limit must show zero remaining and preserve the paid history")
            outcome["monthly_at_limit"] = at_limit
            outcome["reset"] = native("reset")
            zero = monthly(page, token)
            require(Decimal(zero["spend_usd"]) == 0 and Decimal(zero["remaining_usd"]) == Decimal(zero["budget_usd"])
                    and timestamp(zero["budget_reset_at"]) == timestamp(outcome["reset"]["user"]["budget_reset_at"])
                    and all(Decimal(model["spend_usd"]) == 0
                            and timestamp(model["budget_reset_at"]) == timestamp(zero["budget_reset_at"])
                            for model in zero["models"]),
                    "Monthly GUI did not rearm")
            outcome["monthly_before_first_call"] = zero
            outcome["zero_cap"] = native("zero-cap")
            paused = monthly(page, token)
            require(all(Decimal(paused[field]) == 0 for field in ("budget_usd", "spend_usd", "remaining_usd"))
                    and paused["budget_reset_at"] == zero["budget_reset_at"]
                    and paused["models"] == zero["models"]
                    and outcome["zero_cap"]["keys"] == outcome["reset"]["keys"]
                    and outcome["zero_cap"]["rows"] == outcome["reset"]["rows"],
                    "Explicit zero cap changed new-period history or readiness")
            outcome["monthly_zero_cap"] = paused
            zero_denied = chat(page, args.base_url, token, payer, MODELS[0], "budget_blocked", "zero-cap-denied",
                               args.output, start_new=False)
            require(zero_denied["chat_id"] == chat_id and fixture.provider() == physical_before,
                    "Zero common cap dispatched to provider")
            zero_denied["user_id"] = payer
            remember_submission(zero_denied, fixture, "zero-cap-denied", page, args.base_url, token, payer)
            outcome["denied_zero_cap"] = zero_denied
            outcome["restored_cap"] = native("restore-cap", restore_cap=str(outcome["reset"]["user"]["max_budget"]))
            restored_month = monthly(page, token)
            require(all(outcome["restored_cap"][field] == outcome["reset"][field] for field in ("user", "keys", "rows"))
                    and {key: value for key, value in restored_month.items() if key != "as_of"}
                        == {key: value for key, value in zero.items() if key != "as_of"},
                    "Restored common cap changed reset history or remaining")
            outcome["monthly_restored_cap"] = restored_month
            calls = []
            for index, model in enumerate(MODELS, 1):
                label = "after-reset-" + str(index)
                call = chat(page, args.base_url, token, payer, model, "success", label,
                    args.output, start_new=False, expected_costs=("0.20", f"{old_cost + index * COST:.2f}"))
                call["user_id"] = payer
                remember_submission(call, fixture, label, page, args.base_url, token, payer)
                expect(page.locator("#message-" + call["message_id"])).to_contain_text(
                    "Остаток: $" + format(old_cost - index * COST, ".2f"))
                calls.append(call)
            require(all(call["chat_id"] == chat_id for call in calls), "New-month calls changed chat")
            deadline = time.monotonic() + 30
            while True:
                final_month = monthly(page, token)
                if same_money(final_month["spend_usd"], 2 * COST) and all(
                        same_money(model["spend_usd"], COST) for model in final_month["models"]):
                    break
                require(time.monotonic() < deadline, "New-period native counters did not settle")
                page.wait_for_timeout(250)
            require(same_money(final_month["spend_usd"], 2 * COST)
                    and same_money(final_month["remaining_usd"], old_cost - 2 * COST)
                    and all(same_money(model["spend_usd"], COST) for model in final_month["models"]),
                    "New month retained old spend")
            final = native("snapshot")
            require(same_money(final["user"]["spend"], 2 * COST)
                    and {key: value for key, value in final["user"].items() if key != "spend"}
                        == {key: value for key, value in outcome["reset"]["user"].items() if key != "spend"}
                    and all(same_money(final["keys"][model]["spend"], COST)
                            and {key: value for key, value in final["keys"][model].items() if key != "spend"}
                            == {key: value for key, value in outcome["reset"]["keys"][model].items() if key != "spend"}
                            for model in MODELS), "New-period native cap/identity/reset changed")
            old_rows = {row["id"]: row for row in outcome["reset"]["rows"]}
            final_rows = {row["id"]: row for row in final["rows"]}
            physical = fixture.provider()
            old_provider = {row["id"] for row in physical_before["requests"]}
            provider_rows = {row["id"]: row for row in physical["requests"]}
            new_provider = {identifier: row for identifier, row in provider_rows.items() if identifier not in old_provider}
            require(all(final_rows.get(i) == row for i, row in old_rows.items())
                    and len(new_provider) == 2 and set(final_rows) - set(old_rows) == set(new_provider),
                    "Native new-period ledger/provider boundary differs")
            if fresh_seed:
                require(old_provider == set(old_rows), "Native calendar seed ledger/provider IDs differ")
            context_rows = fixture.context()["requests"]
            outcome["accounting_diagnostic"] = native("accounting-diagnostic")
            audit_rows = outcome["accounting_diagnostic"]["rows"]
            rejected_rows = [row for row in audit_rows if row["status"] == "failure"]
            require(all(failure["metadata_status"] in (None, "failure")
                        and Decimal(str(failure["spend"])) == 0
                        and all(type(value) is int and value == 0 for value in failure["usage"].values())
                        and failure["error_class"] == "BudgetExceededError"
                        and str(failure["error_code"]) == "422"
                        and failure["error_budget_entity_type"] == "user"
                        and failure["error_budget_entity_id_matches_user"] is True
                        and failure["provider_request_id_present"] is False
                        and failure["cost_failure_debug_present"] is False for failure in rejected_rows),
                    "Native budget denial audit does not prove zero provider usage")
            current_calls = [*(earlier if fresh_seed else []), denied, zero_denied, *calls]
            require(len(context_rows) == len(current_calls), "Calendar chat generated an unexpected signed attempt")
            for call in current_calls:
                observed, = [record for record in context_rows
                    if (record.get("verified_cost_scope") or {}).get("answer_id") == call["message_id"]]
                scope = observed["verified_cost_scope"]
                require(scope["category"] == "personal" and scope["user_id"] == observed["user_id"] == payer
                        and scope["chat_id"] == scope["root_chat_id"] == chat_id
                        and scope["answer_id"] == scope["root_answer_id"] == call["message_id"]
                        and scope["model"] == call["model"] and observed["task"] == "",
                        "Calendar signed scope differs from the actual chat submission")
                messages = observed["body"]["messages"]
                require([(item["role"], text_content(item.get("content", ""))) for item in messages]
                        == [(item["role"], text_content(item.get("content", ""))) for item in call["expected_model_messages"]],
                        "Calendar native model context differs from its stored chat parents")
                matching = [row for row in final_rows.values() if row["scope"]["answer_id"] == call["message_id"]]
                if call["outcome"] == "budget_blocked":
                    require(not matching, "Exhausted calendar chat acquired a positive spend row")
                    compare_provider(observed, None, call["model"])
                    failures = [row for row in rejected_rows if row["scope"] == scope]
                    if call is zero_denied:
                        require(len(failures) == 1, "Zero-cap denial lacks its single native failure audit row")
                    for failure in failures:
                        rejected_rows.remove(failure)
                else:
                    row, = matching
                    seed_call = fresh_seed and call in earlier
                    cost = STAFF_CALL_COST if seed_call else COST
                    require(row["scope"] == scope and row["model"] == call["model"]
                            and row["session"] == chat_id and same_money(row["spend"], cost),
                            "Calendar spend attribution differs")
                    compare_provider(observed, provider_rows[row["id"]], call["model"],
                                     prompt_tokens=STAFF_PROMPT_TOKENS if seed_call else 10)
            # Native common auth denies the underfunded employee before the
            # request-scoped audit is attached. The user-level audit has no
            # session, unlike the post-auth zero-cap denial.
            underfund_audits = [row for row in rejected_rows if row["session"] is None and row["scope"] is None
                                and row["model"] == MODELS[0]
                                and same_money(row["error_budget_limit"], old_cost - Decimal(".10"))
                                and same_money(row["error_budget_spend"], old_cost)]
            require(len(underfund_audits) == 1, "Underfunded employee lacks its native user-level denial audit")
            rejected_rows.remove(underfund_audits[0])
            prior_denials = [call for call in earlier if call["outcome"] == "budget_blocked"]
            require(len(rejected_rows) <= len(prior_denials) and all(not fresh_seed and (
                        row["scope"] is not None and row["scope"]["root_chat_id"] == chat_id
                        and any(row["scope"]["root_answer_id"] == call["message_id"] for call in prior_denials)
                        or row["scope"] is None and row["session"] is None
                        and any(row["model"] == call["model"] for call in prior_denials)) for row in rejected_rows),
                    "Unexpected scoped native failure audit row")
            page.reload(wait_until="domcontentloaded")
            now = read_chat(page, token)
            preserved = ("role", "content", "model", "done", "error", "statusHistory")
            require(all(message_id in now and all(now[message_id].get(field) == message.get(field) for field in preserved)
                        for message_id, message in stored.items()), "Calendar reset changed old chat content")
            accrued = Decimal(0)
            for call in (*earlier, denied, zero_denied, *calls):
                card = page.locator("#message-" + call["message_id"])
                if call["outcome"] == "success":
                    cost = STAFF_CALL_COST if call in earlier else COST
                    accrued += cost
                    expect(card).to_contain_text("Ответ: $" + format(cost, ".2f") + " · Чат: $" + format(accrued, ".2f"))
                    expect(card).to_contain_text("Proof")
                else:
                    expect(card).to_contain_text(call["budget_message"])
            outcome.update(passed=True, final=final, monthly_before_first_call=zero, monthly_after_calls=final_month,
                           calls=calls, retained_chat_messages=len(stored), previous_chat_cost_usd=str(old_cost),
                           reopened_visible_costs_preserved=True)
        except Exception as error:
            outcome["failure"] = safe_failure(error, accounts)
            try:
                fixture.provider()
                fixture.context()
                outcome["accounting_diagnostic"] = native("accounting-diagnostic")
            except Exception as diagnostic_error:
                outcome["accounting_diagnostic_failure"] = safe_failure(diagnostic_error, accounts)
            raise
        finally:
            if context is not None:
                context.close()
            chrome.close()
            write_json(args.output / "calendar-browser.json", outcome)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", choices=("snapshot", "seed-budget", "seed-raise", "underfund", "exhaust", "reset",
                                               "zero-cap", "restore-cap", "accounting-diagnostic"))
    parser.add_argument("--restore-cap")
    parser.add_argument("--base-url")
    for field in ("env-file", "accounts", "admin-receipt", "output"):
        parser.add_argument("--" + field, type=Path)
    args = parser.parse_args()
    if args.worker:
        try:
            worker(args.worker, args.restore_cap)
        except Exception as error:
            # Worker-local assertions use fixed messages; native exceptions
            # can carry configuration details and expose only their class.
            detail = str(error) if type(error) is CalendarProofError else type(error).__name__
            print("CALENDAR_SAFE_FAILURE " + detail[:256])
            raise SystemExit(1)
    else:
        browser(args)


if __name__ == "__main__":
    main()
