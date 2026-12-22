"""Measure the existing native admin browser path on the disposable 41-user fixture."""
from datetime import datetime, timezone
from decimal import Decimal
import json
import subprocess
import time
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from prove_admin_browser import (INTENT, SERVER_TITLE, acknowledgement, admin_editor_diagnostic, admin_login,
                                 capture_editor, diff_lines, fill_plan, observe_admin_browser, review_plan,
                                 staff_projection, wait_editor)
from prove_webui_browser import Fixture, require, safe_failure, text_content, write_json


def snapshot(fixture, label):
    process = subprocess.run(fixture.command + ["exec", "-T", "proxy", "python", "-B", "/proof/provision_admin.py",
        "--phase", "save-benchmark-snapshot", "--private-state", "/proof-private/webui-state.private.json",
        "--receipt", "/proof-private/admin-save-benchmark-observed.safe.json"], capture_output=True, text=True, timeout=90)
    try:
        observed = json.loads(process.stdout)
    except ValueError:
        raise AssertionError("Save benchmark native snapshot did not return safe JSON") from None
    require(process.returncode == 0 and observed.get("passed") is True, "Save benchmark native snapshot failed")
    require(len(observed["users"]) == 41 and len(observed["keys"]) == 82, "Native benchmark directory differs")
    write_json(fixture.output / ("benchmark-native-" + label + ".json"), observed)
    return observed


def apply(page, frame, plan, args, token, handoff, label, source, browser_codes, *, partial=False):
    base, admin_id, model_id = args.base_url, handoff["admin"]["id"], handoff["model_id"]
    expected_diff = diff_lines(json.loads(frame.locator("#budget-data").text_content()), plan)
    text = json.dumps(plan, ensure_ascii=False, separators=(",", ":"))
    diagnostics = []
    def observe(stage):
        try:
            details = admin_editor_diagnostic(page, frame, source, browser_codes)
        except Exception:
            details = {"capture_unavailable": True}
        diagnostics.append({"stage": stage, **details})
        write_json(args.output / ("benchmark-" + label + "-diagnostic.json"), diagnostics)

    observe("before_fill")
    fill_plan(frame, plan)
    expect(review_plan(frame)).to_contain_text("→")
    apply_button = frame.get_by_role("button", name="Применить изменения", exact=True)
    expect(apply_button).to_be_enabled()
    observe("after_fill")
    capture_editor(page, frame, args.output, "benchmark-" + label + "-preview", source)
    apply_button.click()
    observe("after_click")
    prompt = page.get_by_role("dialog", name="Confirm Prompt from Embed", exact=True)
    try:
        expect(prompt).to_be_visible()
    except Exception:
        observe("missing_embed_confirmation")
        raise
    with page.expect_response(lambda response: urlsplit(response.url).path == "/api/chat/completions"
                              and response.request.method == "POST", timeout=45_000) as pending:
        prompt.get_by_role("button", name="Confirm", exact=True).click()
    sent, chat_id = acknowledgement(pending.value)
    require(text_content(sent["user_message"]["content"]) == text, "Benchmark proposal changed in transport")
    server = page.get_by_role("dialog", name=SERVER_TITLE, exact=True)
    expect(server).to_be_visible(timeout=90_000)
    for line in expected_diff:
        expect(server).to_contain_text(line)
    started = time.perf_counter()
    server.get_by_role("button", name="Confirm", exact=True).click()
    card = page.locator("#message-" + sent["id"])
    iframe = card.locator('iframe[srcdoc*="data-budget-editor"]').first
    expect(iframe).to_be_visible(timeout=90_000)
    visible = iframe.content_frame
    expect(visible.locator('main[data-budget-editor="v1"]')).to_be_visible(timeout=90_000)
    elapsed = time.perf_counter() - started
    frame, rows, proof = wait_editor(page, base, token, chat_id, sent, admin_id, model_id, text, args.output,
        "benchmark-" + label, status="Изменения не завершены" if partial else "Изменения применены.", expected_count=41)
    counts = json.loads(frame.locator("#admin-save-benchmark").text_content())
    expected_writes = 2 if partial else len(plan["changes"])
    require(counts["total"]["writes"] == counts["after_confirmation"]["writes"] == expected_writes,
            "Native benchmark write count differs")
    statuses = frame.locator("[data-save-status]").evaluate_all("elements => elements.map(el => el.dataset.saveStatus)")
    if statuses:  # The baseline did not render per-request readback results.
        require(statuses == ["matched"] * expected_writes + ["unchanged"] * (len(plan["changes"]) - expected_writes),
                "Per-employee browser result differs from the confirmed native caps")
    observation = {"submitted_changes": len(plan["changes"]), "visible_seconds_after_confirmation": elapsed,
                   **counts, "row_result_available": bool(statuses), "row_result_statuses": statuses}
    return frame, rows, proof["diagnostic_source"], observation


def verify_observation(before, after, rows, plan, *, partial=False):
    ids = [row["user_id"] for row in rows]
    old, new = staff_projection(before, ids), staff_projection(after, ids)
    committed = plan["changes"][:2] if partial else plan["changes"]
    caps = {change["user_id"]: Decimal(change["budget_usd"]) for change in committed}
    by_user = {row["user_id"]: row for row in rows}
    require(old["keys"] == new["keys"], "Save benchmark changed key state")
    for previous, actual in zip(old["users"], new["users"]):
        cap = caps.get(actual["user_id"], Decimal(previous["max_budget_usd"]))
        require(Decimal(actual["max_budget_usd"]) == cap == Decimal(by_user[actual["user_id"]]["budget_usd"])
                and {key: val for key, val in previous.items() if key != "max_budget_usd"}
                == {key: val for key, val in actual.items() if key != "max_budget_usd"},
                "Visible/native benchmark amount or unchanged employee fields differ")


def run(args, handoff):
    fixture = Fixture(args.env_file, args.output)
    receipt = {"schema": 1, "proof": "goal651-native-admin-save-benchmark", "passed": False,
               "started_at_utc": datetime.now(timezone.utc).isoformat(), "employee_count": 41,
               "model_assignments_per_employee": 2, "measurements": {}}
    try:
        before = snapshot(fixture, "before")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome", headless=True)
            try:
                page, token = admin_login(browser, args.base_url, handoff["admin"])
                browser_codes = observe_admin_browser(page)
                page.locator('button[id^="model-selector-"][aria-haspopup="listbox"]').first.click()
                page.locator('button[data-value="' + handoff["model_id"] + '"]').click()
                page.locator("#chat-input").fill(INTENT)
                with page.expect_response(lambda response: urlsplit(response.url).path == "/api/chat/completions"
                                          and response.request.method == "POST") as pending:
                    page.locator("#send-message-button").click()
                sent, chat_id = acknowledgement(pending.value)
                frame, rows, opened = wait_editor(page, args.base_url, token, chat_id, sent, handoff["admin"]["id"],
                    handoff["model_id"], INTENT, args.output, "benchmark-open", expected_count=41)
                source = opened["diagnostic_source"]
                ids = [row["user_id"] for row in rows if row["name"].startswith("Benchmark employee ")][:5]
                require(len(ids) == 5, "Benchmark employees were not independently created")
                for label, selected, amounts in (("one", ids[:1], ["21"]),
                    ("five", ids, ["31", "32", "33", "34", "35"]),
                    ("partial", ids, ["73.5", "73.51", "73.52", "73.53", "73.54"]),
                    ("remaining", ids[2:], ["73.52", "73.53", "73.54"])):
                    current = {row["user_id"]: row for row in rows}
                    plan = {"schema": 2, "type": "employee_budget_plan", "changes": [
                        {"user_id": uid, "expected_revision": current[uid]["revision"], "budget_usd": amount}
                        for uid, amount in zip(selected, amounts)]}
                    partial = label == "partial"
                    frame, rows, source, observation = apply(page, frame, plan, args, token, handoff, label, source,
                        browser_codes, partial=partial)
                    after = snapshot(fixture, label)
                    verify_observation(before, after, rows, plan, partial=partial)
                    receipt["measurements"][label] = observation
                    write_json(args.output / "admin-save-benchmark.json", receipt)
                    before = after
                receipt["passed"] = True
            finally:
                browser.close()
    except Exception as error:
        receipt["failure"] = safe_failure(error, [handoff["admin"]])
    receipt["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    write_json(args.output / "admin-save-benchmark.json", receipt)
    print(json.dumps(receipt, indent=2))
    return 0 if receipt["passed"] else 1
