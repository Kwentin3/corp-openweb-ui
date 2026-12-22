"""Real local HTTP management boundary; no LiteLLM or provider requests."""

import asyncio
import copy
from dataclasses import asdict, FrozenInstanceError
from decimal import Decimal
import hashlib
import hmac
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from aiohttp import ClientSession, web


HERE = Path(__file__).parents[1]


def load(name, path):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


assignment = load("employee_budget_assignment", HERE / "assignment.py")
contract = load("employee_budget_admin_contract", HERE / "admin_contract.py")
client = load("employee_budget_admin_client_test", HERE / "admin_client.py")
USER = "1296bad0-1491-4c19-b7f2-93e57d812864"
OTHER = "cf931dc8-a099-4471-9173-27b1e296bb59"
MODELS = ("goal584-a", "goal584-b")
OPERATOR = "sk-synthetic-native-management-only"
PRIVATE = "sk-synthetic-employee-secret-never-return"
GATEWAY = "sk-synthetic-shared-gateway-secret"
INITIAL_MODELS = tuple(reversed(MODELS))


def row(model, *, identifier=None):
    return {"token": identifier or hashlib.sha256(model.encode()).hexdigest(), "user_id": USER,
            "team_id": None, "models": [model], "key_alias": assignment.assignment_alias(USER, model),
            "metadata": {**assignment.assignment_metadata(model), "unrelated_native_private_field": PRIVATE},
            "max_budget": "0.40", "spend": "0.20", "budget_duration": "1mo",
            "budget_reset_at": "2026-12-01T00:00:00Z", "blocked": False}


class AdminClientTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.user = {"user_id": USER, "user_role": "internal_user", "models": list(MODELS),
                     "max_budget": "0.80", "spend": "0.40", "budget_duration": "1mo",
                     "budget_reset_at": "2026-12-01T00:00:00Z", "unrelated_private_field": PRIVATE}
        self.rows = [row(model) for model in MODELS]
        self.requests, self.handler, self.unexpected_hits = [], None, 0
        app = web.Application()
        for path in ("/user/info", "/key/list", "/user/update", "/key/update", "/key/block", "/user/new", "/key/generate"):
            app.router.add_route("*", path, self.serve)
        app.router.add_route("*", "/unexpected", self.unexpected)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        self.base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
        self.session = ClientSession()
        self.admin = client.BudgetAdminClient(self.session, self.base, key=OPERATOR)

    async def asyncTearDown(self):
        await self.session.close()
        await self.runner.cleanup()

    async def unexpected(self, request):
        self.unexpected_hits += 1
        return web.json_response({"unexpected": PRIVATE})

    async def serve(self, request):
        body = await request.json() if request.method == "POST" else None
        self.requests.append((request.method, request.path, dict(request.query), body))
        self.assertEqual(request.headers.get("Authorization"), "Bearer " + OPERATOR)
        if self.handler:
            result = await self.handler(request)
            if result is not None:
                return result
        if request.path == "/user/info":
            self.assertEqual(dict(request.query), {"user_id": USER})
            return web.json_response({"user_info": self.user, "keys": [PRIVATE]})
        if request.path == "/key/list":
            self.assertEqual(request.query.get("user_id"), USER)
            self.assertEqual(request.query.get("substring_matching"), "false")
            self.assertEqual(request.query.get("return_full_object"), "true")
            self.assertEqual(request.query.get("include_team_keys"), "false")
            self.assertEqual(request.query.get("include_created_by_keys"), "false")
            page, size = int(request.query["page"]), int(request.query["size"])
            return web.json_response({"keys": self.rows[(page-1)*size:page*size], "current_page": page,
                                      "total_count": len(self.rows), "total_pages": (len(self.rows)+size-1)//size})
        self.assertEqual(request.method, "POST")
        return web.json_response({"updated": True, "native_private_field": PRIVATE})

    async def read(self):
        return await self.admin.read_employee(USER, MODELS)

    async def test_block_model_key_sends_only_key_hash_with_operator_bearer(self):
        before = copy.deepcopy((self.user, self.rows))
        key_hash = self.rows[0]["token"]
        async def native_block(request):
            self.assertEqual(request.path, "/key/block")
            body = await request.json()
            self.assertEqual(body, {"key": key_hash})
            self.rows[0]["blocked"] = True
            return web.json_response(self.rows[0])
        self.handler = native_block
        self.assertIsNone(await self.admin.block_model_key(key_hash))
        self.assertEqual(self.requests, [("POST", "/key/block", {}, {"key": key_hash})])
        self.assertTrue(self.rows[0]["blocked"])
        after = copy.deepcopy((self.user, self.rows))
        after[1][0]["blocked"] = before[1][0]["blocked"]
        self.assertEqual(after, before)

    async def test_block_model_key_rejects_invalid_identifiers_before_http(self):
        for value in (None, True, "sk-raw-secret", "", "a" * 63, "A" * 64, "g" * 64):
            with self.subTest(value=value), self.assertRaises(contract.BudgetAdminError):
                await self.admin.block_model_key(value)
        self.assertEqual(self.requests, [])

    async def test_block_model_key_requires_native_matching_commit_and_never_retries(self):
        key_hash = self.rows[0]["token"]
        for record in ({"updated": True}, {"token": key_hash, "blocked": False},
                       {"token": "a" * 64, "blocked": True}, {"token": key_hash, "blocked": 1}):
            async def incomplete(request):
                return web.json_response(record)
            self.handler = incomplete
            self.requests.clear()
            with self.subTest(record=record), self.assertRaises(contract.BudgetAdminError) as caught:
                await self.admin.block_model_key(key_hash)
            self.assertEqual(caught.exception.code, "block_unconfirmed")
            self.assertEqual(len(self.requests), 1)
        async def unavailable(request):
            return web.json_response({"detail": PRIVATE}, status=503)
        self.handler = unavailable
        self.requests.clear()
        with self.assertRaises(contract.BudgetAdminError) as caught:
            await self.admin.block_model_key(key_hash)
        self.assertEqual(caught.exception.code, "native_http_503")
        self.assertNotIn(PRIVATE, str(caught.exception))
        self.assertEqual(len(self.requests), 1)

    async def inspect(self):
        return await self.admin.inspect_employee(USER, MODELS)

    async def missing_user(self, request):
        if request.path == "/user/info":
            return web.json_response({"detail": "User not found", "private": PRIVATE}, status=404)

    async def bootstrap_boundary(self, request):
        """Emulate only public native row effects; return misleading POST data."""
        if request.path == "/user/info":
            if self.user is None:
                return await self.missing_user(request)
            return web.json_response({"user_info": self.user, "teams": [], "keys": [PRIVATE]})
        if request.path == "/user/new":
            body = await request.json()
            self.user = {"user_id": body["user_id"], "user_role": body["user_role"],
                         "models": body["models"], "teams": [], "team_id": None,
                         "max_budget": body["max_budget"], "spend": 0,
                         "budget_duration": body["budget_duration"], "budget_reset_at": "2099-01-01T00:00:00Z"}
            return web.json_response({"user_id": OTHER, "max_budget": 999, "key": PRIVATE})
        if request.path == "/key/generate":
            body = await request.json()
            model = body["models"][0]
            entry = row(model, identifier=hashlib.sha256(body["key"].encode()).hexdigest())
            entry.update({"models": body["models"], "metadata": body["metadata"], "key_alias": body["key_alias"],
                          "max_budget": body["max_budget"], "spend": 0, "blocked": body["blocked"],
                          "budget_duration": body["budget_duration"], "budget_reset_at": self.user["budget_reset_at"],
                          "expires": None, "budget_id": None, "allowed_routes": body["allowed_routes"]})
            self.rows.append(entry)
            return web.json_response({"key": PRIVATE, "max_budget": 999, "token_id": "wrong"})

    def start_absent(self):
        self.user, self.rows, self.handler = None, [], self.bootstrap_boundary

    async def initialize(self, *, before_write=None, gateway_secret=GATEWAY, models=INITIAL_MODELS, total=Decimal(".80")):
        async def permit():
            pass
        return await self.admin.initialize_employee(USER, models, total, gateway_secret,
                                                     before_write=before_write or permit)

    async def test_inspection_ready_reuses_exact_read_budget_without_private_data(self):
        expected = await self.read()
        self.requests.clear()
        result = await self.inspect()
        self.assertEqual(result.kind, "incomplete")  # Legacy scalar key caps are visible but unready.
        self.assertEqual(result.user_id, USER)
        self.assertEqual(result.allowed_wire_models, MODELS)
        self.assertEqual(result.employee_budget, expected)
        self.assertEqual(result.code, "assignments_not_ready")
        self.assertNotIn(PRIVATE, repr(asdict(result)))
        self.assertNotIn(OPERATOR, repr(asdict(result)))
        self.assertEqual([entry[:2] for entry in self.requests], [("GET", "/user/info"), ("GET", "/key/list")])
        with self.assertRaises(FrozenInstanceError):
            result.kind = "absent"

    async def test_inspection_absent_needs_user_404_and_complete_exact_empty_keys(self):
        self.handler, self.rows = self.missing_user, []
        result = await self.inspect()
        self.assertEqual(result.kind, "absent")
        self.assertEqual(result.code, "missing_native_user")
        self.assertIsNone(result.employee_budget)
        self.assertEqual([entry[:2] for entry in self.requests], [("GET", "/user/info"), ("GET", "/key/list")])
        self.assertNotIn(PRIVATE, repr(asdict(result)))
        self.requests.clear()
        with self.assertRaises(contract.BudgetAdminError) as caught:
            await self.read()
        self.assertEqual(caught.exception.code, "native_http_404")
        self.assertEqual(len(self.requests), 1)

    async def test_inspection_existing_user_missing_assignments_are_explicit_pending_without_writes(self):
        for rows in [[], [row(MODELS[0])], [{"token": "c"*64, "user_id": USER,
                                           "key_alias": "other-application", "metadata": {}}]]:
            self.rows = rows
            with self.subTest(key_count=len(rows)):
                result = await self.inspect()
                self.assertEqual(result.kind, "incomplete")
                self.assertEqual(result.employee_budget.max_budget, Decimal(".80"))
                actual = await self.read()
                for model in actual.models:
                    if any(item.get("models") == [model.model] for item in rows):
                        self.assertFalse(model.pending)
                        self.assertEqual(model.spend, Decimal(".20"))
                    else:
                        self.assertTrue(model.pending)
                        self.assertEqual((model.key_hash, model.key_alias, model.max_budget, model.spend,
                                          model.budget_duration, model.budget_reset_at, model.blocked), (None,) * 7)
                self.assertTrue(all(entry[0] == "GET" for entry in self.requests))

    async def test_inspection_404_with_canonical_or_unrelated_keys_is_orphan_conflict(self):
        self.handler = self.missing_user
        for rows in [[row(MODELS[0])], [{"token": "c"*64, "user_id": USER,
                                         "key_alias": "other-application", "metadata": {}}]]:
            self.rows = rows
            with self.subTest(key_count=len(rows)):
                result = await self.inspect()
                self.assertEqual(result.kind, "conflict")
                self.assertEqual(result.code, "orphan_assignments")
                self.assertIsNone(result.employee_budget)

    async def test_inspection_validates_all_pages_before_ready_or_incomplete(self):
        self.rows = [row(MODELS[0])]
        for number in range(100):
            self.rows.append({"token": hashlib.sha256(str(number).encode()).hexdigest(),
                              "user_id": USER, "key_alias": "other-application", "metadata": {}})
        for missing in [True, False]:
            if not missing:
                self.rows.append(row(MODELS[1]))
            self.requests.clear()
            result = await self.inspect()
            self.assertEqual(result.kind, "incomplete")
            self.assertEqual(result.employee_budget.models[1].pending, missing)
            self.assertEqual([entry[2]["page"] for entry in self.requests if entry[1] == "/key/list"], ["1", "2"])
        self.rows[-1]["metadata"] = {}
        result = await self.inspect()
        self.assertEqual((result.kind, result.code), ("conflict", "invalid_assignment"))

    async def test_inspection_data_conflicts_never_become_missing_or_zero(self):
        mutations = [({"user_role": "proxy_admin"}, None, "invalid_employee"),
                     ({"user_id": OTHER}, None, "invalid_employee"),
                     ({"spend": None}, [], "invalid_native_amount"),
                     ({"max_budget": "NaN"}, [], "invalid_native_amount"),
                     ({"budget_reset_at": ""}, [], "invalid_native_response")]
        for user_mutation, rows, code in mutations:
            original = self.user.copy()
            self.user.update(user_mutation)
            self.rows = [row(model) for model in MODELS] if rows is None else rows
            with self.subTest(code=code):
                result = await self.inspect()
                self.assertEqual((result.kind, result.code), ("conflict", code))
                self.assertIsNone(result.employee_budget)
            self.user = original
        for mutation, code in [({"team_id": "team"}, "invalid_assignment"),
                               ({"metadata": {}}, "invalid_assignment"),
                               ({"models": [*MODELS]}, "invalid_assignment"),
                               ({"key_alias": []}, "invalid_assignment"),
                               ({"token": PRIVATE}, "invalid_key_hash"),
                               ({"user_id": OTHER}, "foreign_assignment")]:
            self.rows = [row(model) for model in MODELS]
            self.rows[0].update(mutation)
            with self.subTest(code=code):
                result = await self.inspect()
                self.assertEqual((result.kind, result.code), ("conflict", code))
                self.assertIsNone(result.employee_budget)
                self.assertNotIn(PRIVATE, repr(asdict(result)))
        for rows, code in [([row(MODELS[0]), row(MODELS[0])], "duplicate_key"),
                           ([row(MODELS[0]), row(MODELS[0], identifier="a"*64)], "duplicate_assignment")]:
            self.rows = rows
            result = await self.inspect()
            self.assertEqual((result.kind, result.code), ("conflict", code))

    async def test_inspection_auth_db_transport_or_key_404_raise_never_absence(self):
        self.rows = []
        for route in ["/user/info", "/key/list"]:
            for status in [401, 403, 429, 500, 503, 404]:
                if route == "/user/info" and status == 404:
                    continue
                async def failure(request):
                    if request.path == route:
                        return web.Response(status=status, text=PRIVATE)
                    return await self.missing_user(request)
                self.handler = failure
                with self.subTest(route=route, status=status), self.assertRaises(contract.BudgetAdminError) as caught:
                    await self.inspect()
                self.assertEqual(caught.exception.code, "native_http_" + str(status))
                self.assertNotIn(PRIVATE, str(caught.exception))
                self.assertNotIn(OPERATOR, str(caught.exception))
        async def invalid_json(request):
            if request.path == "/key/list":
                return web.Response(text=PRIVATE)
            return await self.missing_user(request)
        self.handler = invalid_json
        with self.assertRaises(contract.BudgetAdminError) as caught:
            await self.inspect()
        self.assertEqual(caught.exception.code, "native_transport")
        async def delayed(request):
            await asyncio.sleep(.1)
            return web.json_response({})
        self.handler = delayed
        with patch.object(client, "READ_TIMEOUT", .02), self.assertRaises(contract.BudgetAdminError) as caught:
            await self.inspect()
        self.assertEqual(caught.exception.code, "native_transport")

    async def test_inspection_absence_does_not_hide_malformed_or_incomplete_key_pages(self):
        for malformed in [{"keys": [], "total_count": 0, "total_pages": 1, "current_page": 1},
                          {"keys": [], "total_count": 1, "total_pages": 1, "current_page": 1},
                          {"keys": [], "total_count": 0, "total_pages": 0, "current_page": True},
                          {"keys": [], "total_count": 10001, "total_pages": 101, "current_page": 1}]:
            async def bad_page(request):
                if request.path == "/key/list":
                    return web.json_response(malformed)
                return await self.missing_user(request)
            self.handler = bad_page
            with self.subTest(payload=malformed), self.assertRaises(contract.BudgetAdminError) as caught:
                await self.inspect()
            self.assertEqual(caught.exception.code, "incomplete_pagination")
        self.rows = [{"token": hashlib.sha256(str(number).encode()).hexdigest(),
                      "user_id": USER, "key_alias": "other", "metadata": {}} for number in range(101)]
        async def changed_page(request):
            if request.path == "/key/list" and request.query["page"] == "2":
                return web.json_response({"keys": self.rows[100:], "total_count": 102,
                                          "total_pages": 2, "current_page": 2})
            return await self.missing_user(request)
        self.handler = changed_page
        with self.assertRaises(contract.BudgetAdminError) as caught:
            await self.inspect()
        self.assertEqual(caught.exception.code, "incomplete_pagination")

    async def test_initialization_creates_explicit_user_and_sorted_deterministic_keys_then_reads_actual_state(self):
        self.start_absent()
        guarded_prefixes = []
        async def guard():
            guarded_prefixes.append(tuple(entry[:2] for entry in self.requests))
        result = await self.initialize(before_write=guard)
        self.assertEqual(result.max_budget, Decimal(".80"))
        self.assertEqual(result.spend, 0)
        self.assertEqual(tuple(entry.model for entry in result.models), MODELS)
        posts = [entry for entry in self.requests if entry[0] == "POST"]
        self.assertEqual([entry[1] for entry in posts], ["/user/new", "/key/generate", "/key/generate"])
        self.assertEqual(len(guarded_prefixes), 3)
        for number, prefix in enumerate(guarded_prefixes):
            self.assertEqual(sum(method == "POST" for method, _ in prefix), number)
        self.assertEqual(posts[0][3], {"user_id": USER, "user_role": "internal_user", "models": list(INITIAL_MODELS),
                                     "max_budget": .8, "budget_duration": "1mo", "spend": 0,
                                     "auto_create_key": False, "send_invite_email": False, "teams": []})
        for post, model in zip(posts[1:], sorted(MODELS)):
            body = post[3]
            identity = json.dumps([USER, model], ensure_ascii=True, separators=(",", ":")).encode()
            expected = "sk-" + hmac.new(GATEWAY.encode(), b"employee-budget-bootstrap-key-v1\0" + identity,
                                         hashlib.sha256).hexdigest()
            self.assertEqual(body, {"key": expected, "user_id": USER, "models": [model],
                                    "key_alias": assignment.assignment_alias(USER, model),
                                    "metadata": assignment.assignment_metadata(model),
                                    "max_budget": None, "budget_duration": "1mo", "spend": 0,
                                    "blocked": False, "allowed_routes": ["llm_api_routes"], "duration": None,
                                    "team_id": None, "budget_id": None, "send_invite_email": False})
            actual = next(entry for entry in result.models if entry.model == model)
            self.assertEqual(actual.key_hash, hashlib.sha256(expected.encode()).hexdigest())
            self.assertIsNone(actual.max_budget)
            self.assertNotIn(expected, repr(asdict(result)))
        self.assertNotIn(GATEWAY, repr(asdict(result)))
        self.assertNotIn(PRIVATE, repr(asdict(result)))
        self.assertEqual((await self.inspect()).kind, "ready")

    async def test_initialization_existing_ready_or_partial_or_orphan_state_does_not_write(self):
        for kind in ["ready", "incomplete", "orphan"]:
            self.requests.clear()
            self.user = {"user_id": USER, "user_role": "internal_user", "max_budget": ".8", "spend": "0",
                         "budget_duration": "1mo", "budget_reset_at": "2099-01-01T00:00:00Z", "models": list(MODELS)}
            self.rows = [row(model) for model in MODELS] if kind == "ready" else []
            self.handler = None
            if kind == "orphan":
                self.handler, self.rows = self.missing_user, [row(MODELS[0])]
            with self.subTest(kind=kind), self.assertRaises(contract.BudgetAdminError) as caught:
                await self.initialize()
            self.assertEqual(caught.exception.code, "initialization_requires_absence")
            self.assertTrue(all(entry[0] == "GET" for entry in self.requests))

    async def test_initialization_with_no_current_access_creates_only_common_budget(self):
        self.start_absent()
        initialized = await self.initialize(models=(), gateway_secret="")
        self.assertEqual(initialized.models, ())
        self.assertEqual(initialized.max_budget, Decimal(".80"))
        self.assertEqual(self.rows, [])
        self.assertEqual([entry[1] for entry in self.requests if entry[0] == "POST"], ["/user/new"])
        observed = await self.admin.inspect_employee(USER, ())
        self.assertEqual(observed.kind, "ready")
        self.assertEqual(observed.employee_budget, initialized)

    async def test_initialization_accepts_native_null_blocked_and_preserves_it(self):
        self.start_absent()
        async def native_default(request):
            response = await self.bootstrap_boundary(request)
            if request.path == "/key/generate":
                self.rows[-1]["blocked"] = None
            return response
        self.handler = native_default
        initialized = await self.initialize()
        self.assertTrue(all(entry.ready for entry in initialized.models))
        self.assertTrue(all(entry.blocked is None for entry in initialized.models))
        self.assertEqual((await self.inspect()).kind, "ready")

    async def test_initialization_rechecks_guard_before_every_individual_post_and_stops_with_honest_prefix(self):
        for deny_number in [0, 1, 2]:
            self.start_absent()
            self.requests.clear()
            calls = 0
            async def guard():
                nonlocal calls
                if calls == deny_number:
                    raise contract.BudgetAdminError("admin_revoked")
                calls += 1
            with self.subTest(deny_number=deny_number), self.assertRaises(contract.BudgetAdminError) as caught:
                await self.initialize(before_write=guard)
            self.assertEqual(caught.exception.code, "admin_revoked")
            self.assertEqual(len([entry for entry in self.requests if entry[0] == "POST"]), deny_number)
            self.assertEqual(self.user is None, deny_number == 0)
            self.assertEqual(len(self.rows), max(0, deny_number-1))
            self.assertEqual((await self.inspect()).kind,
                             "absent" if deny_number == 0 else "incomplete")

    async def test_initialization_actual_user_drift_blocks_all_key_creation_even_with_successful_post(self):
        for mutation in [{"max_budget": .9}, {"spend": .1}, {"models": [MODELS[0]]},
                         {"user_role": "proxy_admin"}, {"team_id": "team"}, {"teams": ["team"]},
                         {"budget_duration": "30d"}, {"budget_reset_at": "2000-01-01T00:00:00Z"},
                         {"budget_reset_at": "2099-01-01T00:00:00"}]:
            self.start_absent()
            self.requests.clear()
            async def changed(request):
                response = await self.bootstrap_boundary(request)
                if request.path == "/user/new":
                    self.user.update(mutation)
                return response
            self.handler = changed
            with self.subTest(mutation=mutation), self.assertRaises(contract.BudgetAdminError):
                await self.initialize()
            self.assertEqual([entry[1] for entry in self.requests if entry[0] == "POST"], ["/user/new"])
            self.assertEqual(self.rows, [])

    async def test_initialization_actual_key_drift_blocks_next_key_without_repair(self):
        for mutation in [{"max_budget": .6}, {"spend": .1}, {"token": "a"*64}, {"blocked": True},
                         {"budget_duration": "30d"}, {"budget_reset_at": "2099-02-01T00:00:00Z"},
                         {"expires": "2099-02-01T00:00:00Z"}, {"budget_id": "tier"},
                         {"allowed_routes": []}, {"allowed_routes": ["management_routes"]}]:
            self.start_absent()
            self.requests.clear()
            async def changed(request):
                response = await self.bootstrap_boundary(request)
                if request.path == "/key/generate":
                    self.rows[-1].update(mutation)
                return response
            self.handler = changed
            with self.subTest(mutation=mutation), self.assertRaises(contract.BudgetAdminError) as caught:
                await self.initialize()
            self.assertEqual(caught.exception.code, "initialization_unconfirmed")
            self.assertEqual([entry[1] for entry in self.requests if entry[0] == "POST"], ["/user/new", "/key/generate"])
            self.assertEqual(len(self.rows), 1)

    async def test_initialization_unexpected_or_duplicate_actual_key_rows_fail_closed(self):
        for foreign in [False, True]:
            self.start_absent()
            self.requests.clear()
            async def changed(request):
                response = await self.bootstrap_boundary(request)
                if request.path == "/key/generate":
                    extra = copy.deepcopy(self.rows[-1])
                    extra["token"] = "a"*64
                    if foreign:
                        extra["key_alias"], extra["metadata"] = "other-application", {}
                    self.rows.append(extra)
                return response
            self.handler = changed
            with self.subTest(foreign=foreign), self.assertRaises(contract.BudgetAdminError):
                await self.initialize()
            self.assertEqual([entry[1] for entry in self.requests if entry[0] == "POST"], ["/user/new", "/key/generate"])
            self.assertEqual(len(self.rows), 2)

    async def test_initialization_native_failure_is_safe_and_has_no_automatic_retry(self):
        for failed_route, status in [("/user/new", 409), ("/key/generate", 400), ("/key/generate", 503)]:
            self.start_absent()
            self.requests.clear()
            async def failed(request):
                if request.path == failed_route:
                    return web.Response(status=status, text=PRIVATE)
                return await self.bootstrap_boundary(request)
            self.handler = failed
            with self.subTest(route=failed_route, status=status), self.assertRaises(contract.BudgetAdminError) as caught:
                await self.initialize()
            self.assertEqual(caught.exception.code, "native_http_" + str(status))
            self.assertNotIn(PRIVATE, str(caught.exception))
            self.assertNotIn(GATEWAY, str(caught.exception))
            self.assertEqual(len([entry for entry in self.requests if entry[1] == failed_route]), 1)
            self.assertEqual(self.user is None, failed_route == "/user/new")
            self.assertEqual(self.rows, [])

    async def test_initialization_final_ready_read_still_verifies_actual_user_cap(self):
        self.start_absent()
        async def changed(request):
            if request.path == "/user/info" and len(self.rows) == 2:
                self.user["max_budget"] = .9
            return await self.bootstrap_boundary(request)
        self.handler = changed
        with self.assertRaises(contract.BudgetAdminError) as caught:
            await self.initialize()
        self.assertEqual(caught.exception.code, "initialization_unconfirmed")
        self.assertEqual(len([entry for entry in self.requests if entry[0] == "POST"]), 3)
        self.assertEqual(len(self.rows), 2)

    async def test_initialization_rejects_precision_or_invalid_configuration_before_network(self):
        for kwargs in [{"total": Decimal(".8000000000000000000001")},
                       {"models": (None,)},
                       {"gateway_secret": ""},
                       {"models": (MODELS[0], MODELS[0])}]:
            with self.subTest(kwargs=kwargs), self.assertRaises(contract.BudgetAdminError):
                await self.initialize(**kwargs)
        self.assertEqual(self.requests, [])

    async def test_service_uses_explicit_native_models_and_same_readonly_decimal_dto(self):
        embedding = "embedding-e"
        self.user.update(models=[MODELS[0], embedding], max_budget="20", spend=".6")
        self.rows = [row(MODELS[0]), row(embedding)]
        self.rows[1].update(max_budget=0, spend=".4", blocked=None)
        actual = await self.admin.read_service(USER)
        self.assertEqual(tuple(v.model for v in actual.models), tuple(sorted([MODELS[0], embedding])))
        self.assertEqual((actual.max_budget, actual.spend), (Decimal(20), Decimal(".6")))
        self.assertEqual(actual.models[0].max_budget, Decimal(0))
        self.assertIsNone(actual.models[0].blocked)
        self.assertEqual(actual.models[0].spend, Decimal(".4"))
        self.assertNotIn(PRIVATE, repr(asdict(actual)))
        self.assertEqual([(method, path) for method, path, _, _ in self.requests],
                         [("GET", "/user/info"), ("GET", "/key/list"), ("GET", "/user/info")])
        with self.assertRaises(FrozenInstanceError):
            actual.spend = Decimal(0)

    async def test_service_rejects_missing_malformed_wildcard_and_native_sentinel_models_before_keys(self):
        for value in (None, [], MODELS[0], {}, [MODELS[0], MODELS[0]], [1], [None], [""],
                      [" model"], ["model\n"], ["x" * 257], [str(i) for i in range(101)],
                      ["*"], ["openai/*"], ["all-proxy-models"], ["all-team-models"], ["no-default-models"]):
            self.requests.clear()
            self.user["models"] = value
            with self.subTest(value=value), self.assertRaisesRegex(contract.BudgetAdminError, "invalid_models"):
                await self.admin.read_service(USER)
            self.assertEqual(len(self.requests), 1)
        self.requests.clear()
        self.user.pop("models")
        with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_models"):
            await self.admin.read_service(USER)
        self.assertEqual(len(self.requests), 1)
        self.user["models"] = ["*"]
        with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_models"):
            await self.read()

    async def test_service_missing_or_unknown_canonical_assignment_does_not_infer_or_repair(self):
        original = copy.deepcopy(self.rows)
        variants = [([original[0]], "missing_assignment"),
                    ([*original, row("unknown-canonical")], "unsupported_assignment"),
                    ([original[0], original[0]], "duplicate_key"),
                    ([dict(original[0], team_id="team"), original[1]], "invalid_assignment")]
        for rows, code in variants:
            self.requests.clear()
            self.rows = rows
            with self.subTest(code=code), self.assertRaisesRegex(contract.BudgetAdminError, code):
                await self.admin.read_service(USER)
            self.assertTrue(all(method == "GET" for method, *_ in self.requests))
        self.rows = original
        self.user["models"] = [MODELS[0]]
        with self.assertRaisesRegex(contract.BudgetAdminError, "unsupported_assignment"):
            await self.admin.read_service(USER)

    async def test_service_reads_all_pages_and_rejects_allowlist_drift_without_retry(self):
        canonical = copy.deepcopy(self.rows)
        self.rows = canonical + [dict(row("app-" + str(i)), key_alias="application-" + str(i), metadata={})
                                 for i in range(100)]
        actual = await self.admin.read_service(USER)
        self.assertEqual(len(actual.models), 2)
        self.assertEqual([q[2]["page"] for q in self.requests if q[1] == "/key/list"], ["1", "2"])
        self.requests.clear()
        async def drift(request):
            if request.path == "/key/list" and request.query["page"] == "2":
                self.user["models"] = [MODELS[0]]
        self.handler = drift
        with self.assertRaisesRegex(contract.BudgetAdminError, "service_configuration_changed"):
            await self.admin.read_service(USER)
        self.assertEqual([q[1] for q in self.requests], ["/user/info", "/key/list", "/key/list", "/user/info"])
        self.assertTrue(all(q[0] == "GET" for q in self.requests))

    async def test_service_final_recheck_accepts_order_only_and_uses_latest_native_scalar(self):
        async def update(request):
            if request.path == "/key/list":
                self.user.update(models=list(reversed(MODELS)), spend=".6", max_budget="21")
        self.handler = update
        actual = await self.admin.read_service(USER)
        self.assertEqual(tuple(v.model for v in actual.models), MODELS)
        self.assertEqual((actual.spend, actual.max_budget), (Decimal(".6"), Decimal(21)))
        self.assertEqual(tuple(v.spend for v in actual.models), (Decimal(".2"), Decimal(".2")))

    async def test_service_native_user_identity_amount_and_final_unavailability_fail_closed(self):
        original = copy.deepcopy(self.user)
        for field, value, code in (("user_id", OTHER, "invalid_employee"),
                                  ("user_role", "proxy_admin", "invalid_employee"),
                                  ("spend", None, "invalid_native_amount")):
            self.user = {**original, field: value}
            with self.subTest(field=field), self.assertRaisesRegex(contract.BudgetAdminError, code):
                await self.admin.read_service(USER)
        self.user = original
        for status in (401, 403, 404, 500, 503):
            self.requests.clear()
            async def unavailable(request):
                if request.path == "/user/info" and len([q for q in self.requests if q[1] == "/user/info"]) == 2:
                    return web.json_response({"private": PRIVATE}, status=status)
            self.handler = unavailable
            with self.subTest(status=status), self.assertRaises(contract.BudgetAdminError) as caught:
                await self.admin.read_service(USER)
            self.assertEqual(caught.exception.code, "native_http_" + str(status))
            self.assertNotIn(PRIVATE, str(caught.exception))
            self.assertEqual(len(self.requests), 3)

    async def test_service_transport_and_incomplete_pagination_have_existing_safe_bounds(self):
        async def incomplete(request):
            if request.path == "/key/list":
                return web.json_response({"keys": self.rows, "total_count": 3, "total_pages": 1, "current_page": 1})
        self.handler = incomplete
        with self.assertRaisesRegex(contract.BudgetAdminError, "incomplete_pagination"):
            await self.admin.read_service(USER)
        self.requests.clear()
        async def slow(request):
            await asyncio.sleep(.05)
        self.handler = slow
        with patch.object(client, "READ_TIMEOUT", .01), self.assertRaisesRegex(contract.BudgetAdminError, "native_transport"):
            await self.admin.read_service(USER)
        # The operation deadline may cancel before the HTTP connection arrives.
        self.assertLessEqual(len(self.requests), 1)

    async def test_typed_native_read_discards_private_fields_and_preserves_decimal_none(self):
        self.rows[0]["max_budget"] = None
        self.rows[0]["blocked"] = None
        self.rows[1]["metadata"] = json.dumps(self.rows[1]["metadata"])
        dto = await self.read()
        self.assertIsInstance(dto, contract.EmployeeBudget)
        self.assertEqual(dto.spend, Decimal("0.40"))
        self.assertEqual(tuple(entry.model for entry in dto.models), MODELS)
        self.assertIsNone(dto.models[0].max_budget)
        self.assertIsNone(dto.models[0].blocked)
        self.assertEqual(dto.models[1].max_budget, Decimal("0.40"))
        self.assertNotIn(PRIVATE, repr(asdict(dto)))
        self.assertEqual(len(self.requests), 2)

    async def test_scalar_user_budget_reads_only_verified_native_user_info(self):
        self.user.update(max_budget="20", spend="12")
        self.rows[0]["budget_reset_at"] = None
        # A scalar read cannot depend on key enumeration or model catalog fields.
        self.user.pop("models")
        actual = await self.admin.read_user_budget(USER)
        self.assertEqual((actual.user_id, actual.max_budget, actual.spend),
                         (USER, Decimal("20"), Decimal("12")))
        self.assertEqual(actual.models, ())
        self.assertEqual(self.requests, [("GET", "/user/info", {"user_id": USER}, None)])
        self.assertNotIn(PRIVATE, repr(actual))
        for defect in ({"user_id": OTHER}, {"user_role": "proxy_admin"}, {"spend": "-1"}, {"max_budget": "NaN"}):
            with self.subTest(defect=defect):
                before = self.user.copy()
                self.user.update(defect)
                with self.assertRaises(contract.BudgetAdminError):
                    await self.admin.read_user_budget(USER)
                self.user = before

    async def test_native_reset_tiny_negative_spend_is_zero_but_caps_and_material_negative_are_strict(self):
        residue = -2.220446049250313e-16
        self.user["spend"] = residue
        for entry in self.rows:
            entry.update(max_budget=None, spend=residue)
        actual = await self.read()
        self.assertEqual(actual.spend, Decimal(0))
        self.assertEqual([entry.spend for entry in actual.models], [Decimal(0), Decimal(0)])
        policy = load("employee_budget_admin_policy", HERE / "admin_policy.py")
        public = policy.public_employee({"user_id": USER, "name": "Ada", "email": "ada@example.invalid"}, actual)
        self.assertEqual((public["spend_usd"], public["remaining_usd"]), ("0", "0.8"))
        self.assertEqual([entry["spend_usd"] for entry in public["models"]], ["0", "0"])
        self.assertEqual((await self.inspect()).kind, "ready")
        self.assertEqual((await self.admin.read_service(USER)).spend, Decimal(0))
        self.assertEqual(self.user["spend"], residue)
        self.assertTrue(all(entry["spend"] == residue for entry in self.rows))
        for owner in (self.user, self.rows[0]):
            owner["spend"] = -0.01
            with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_native_amount"):
                await self.read()
            owner["spend"] = residue
            old_cap = owner["max_budget"]
            owner["max_budget"] = residue
            with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_native_amount"):
                await self.read()
            owner["max_budget"] = old_cap
        self.user["spend"] = -residue
        self.assertEqual((await self.read()).spend, Decimal(str(-residue)))

    async def test_all_pages_native_hashes_and_unrelated_keys_have_one_read_owner(self):
        for number in range(101):
            self.rows.append({"token": hashlib.sha256(str(number).encode()).hexdigest(),
                              "user_id": USER, "key_alias": "other-application", "metadata": {}})
        dto = await self.read()
        self.assertEqual(len(dto.models), 2)
        self.assertEqual([entry[2]["page"] for entry in self.requests if entry[1] == "/key/list"], ["1", "2"])

    async def test_cap_posts_use_hash_and_only_max_budget_including_zero(self):
        key_hash = self.rows[0]["token"]
        await self.admin.set_user_cap(USER, Decimal("1.20"))
        await self.admin.set_model_cap(key_hash, Decimal("0"))
        await self.admin.set_model_cap(key_hash, None)
        self.assertEqual(self.requests, [("POST", "/user/update", {}, {"user_id": USER, "max_budget": 1.2}),
                                         ("POST", "/key/update", {}, {"key": key_hash, "max_budget": 0.0}),
                                         ("POST", "/key/update", {}, {"key": key_hash, "max_budget": None})])

    async def test_foreign_user_or_role_fails_before_key_enumeration(self):
        for mutation in [{"user_id": OTHER}, {"user_role": "proxy_admin"}]:
            with self.subTest(mutation=mutation):
                self.requests.clear()
                original = self.user.copy()
                self.user.update(mutation)
                with self.assertRaises(contract.BudgetAdminError) as caught:
                    await self.read()
                self.assertEqual(caught.exception.code, "invalid_employee")
                self.assertEqual(len(self.requests), 1)
                self.user = original

    async def test_scope_namespace_models_and_required_field_mutations_fail_closed(self):
        mutations = [{"user_id": OTHER}, {"team_id": "team"}, {"models": [*MODELS]},
                     {"metadata": {}}, {"metadata": {"owui_budget_namespace": assignment.ASSIGNMENT_NAMESPACE,
                                                    "owui_budget_model": "unsupported"}},
                     {"blocked": "false"}, {"token": "sk-raw-employee-secret"}, {"spend": "NaN"}]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                original = copy.deepcopy(self.rows)
                self.rows[0].update(mutation)
                with self.assertRaises(contract.BudgetAdminError):
                    await self.read()
                self.rows = original
        self.rows[0].pop("max_budget")
        with self.assertRaises(contract.BudgetAdminError):
            await self.read()

    async def test_duplicate_hash_and_duplicate_assignment_rejected(self):
        original = copy.deepcopy(self.rows)
        for rows, code in [([*original, copy.deepcopy(original[0])], "duplicate_key"),
                           ([*original, row(MODELS[0], identifier="a"*64)], "duplicate_assignment")]:
            self.rows = rows
            with self.subTest(code=code), self.assertRaises(contract.BudgetAdminError) as caught:
                await self.read()
            self.assertEqual(caught.exception.code, code)

    async def test_revoked_canonical_assignment_is_validated_and_preserved_in_history(self):
        self.rows.append(row("not-in-the-caller-models"))
        before = copy.deepcopy((self.user, self.rows))
        result = await self.read()
        self.assertEqual(tuple(item.model for item in result.models), (*MODELS, "not-in-the-caller-models"))
        self.assertFalse(result.models[-1].allowed)
        self.assertEqual(result.models[-1].spend, Decimal(".20"))
        revoked = await self.admin.read_employee(USER, ())
        self.assertEqual((revoked.max_budget, revoked.spend), (Decimal(".80"), Decimal(".40")))
        self.assertTrue(all(not item.allowed for item in revoked.models))
        self.assertEqual((self.user, self.rows), before)
        self.assertTrue(all(item[0] == "GET" for item in self.requests))
        self.rows[-1]["key_alias"] = "forged-alias"
        with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_assignment"):
            await self.read()

    async def expansion(self, *, before_write=None):
        async def permit():
            pass
        return await self.admin.create_model_assignment(USER, "new-model", GATEWAY,
                                                        before_write=before_write or permit)

    async def expansion_boundary(self, request):
        if request.path == "/user/update":
            body = await request.json()
            self.user["models"] = body["models"]
            return web.json_response({"updated": True})
        if request.path == "/key/generate":
            return await self.bootstrap_boundary(request)

    async def test_confirmed_expansion_creates_only_missing_null_cap_key_and_appends_native_acl(self):
        self.handler = self.expansion_boundary
        self.user["budget_reset_at"] = "2099-01-01T00:00:00Z"
        self.rows.append(row("revoked-model"))
        before = copy.deepcopy((self.user, self.rows))
        result = await self.expansion()
        self.assertEqual((result.model, result.max_budget, result.spend, result.pending),
                         ("new-model", None, Decimal(0), False))
        self.assertEqual(self.rows[:-1], before[1])
        self.assertEqual({k: v for k, v in self.user.items() if k != "models"},
                         {k: v for k, v in before[0].items() if k != "models"})
        self.assertEqual(self.user["models"], [*MODELS, "new-model"])
        posts = [entry for entry in self.requests if entry[0] == "POST"]
        self.assertEqual([entry[1] for entry in posts], ["/key/generate", "/user/update"])
        self.assertIsNone(posts[0][3]["max_budget"])
        self.assertEqual(posts[0][3]["models"], ["new-model"])
        self.assertEqual(posts[0][3]["allowed_routes"], ["llm_api_routes"])
        self.assertEqual(posts[1][3], {"user_id": USER, "models": [*MODELS, "new-model"]})
        self.assertNotIn(GATEWAY, repr(asdict(result)))
        self.assertEqual(await self.expansion(), result)
        self.assertEqual(len([entry for entry in self.requests if entry[0] == "POST"]), 2)

    async def test_expansion_rechecks_each_post_and_preserves_honest_partial_state(self):
        self.handler = self.expansion_boundary
        self.user["budget_reset_at"] = "2099-01-01T00:00:00Z"
        before = copy.deepcopy((self.user, self.rows))
        calls = 0
        async def revoke():
            nonlocal calls
            calls += 1
            if calls == 2:
                raise contract.BudgetAdminError("admin_revoked")
        with self.assertRaisesRegex(contract.BudgetAdminError, "admin_revoked"):
            await self.expansion(before_write=revoke)
        self.assertEqual(self.user, before[0])
        self.assertEqual(self.rows[:-1], before[1])
        self.assertIsNone(self.rows[-1]["max_budget"])
        self.assertEqual([entry[1] for entry in self.requests if entry[0] == "POST"], ["/key/generate"])
        existing = copy.deepcopy(self.rows[-1])
        before_recovery = await self.admin.read_employee(USER, (*MODELS, "new-model"))
        self.assertEqual(before_recovery.models[-1].code, "missing_native_model")
        recovered = await self.expansion()
        self.assertEqual(recovered.key_hash, existing["token"])
        self.assertEqual(self.rows[-1], existing)
        self.assertEqual([entry[1] for entry in self.requests if entry[0] == "POST"], ["/key/generate", "/user/update"])

    async def test_expansion_existing_native_model_permission_needs_only_null_cap_key(self):
        self.handler = self.expansion_boundary
        self.user["budget_reset_at"] = "2099-01-01T00:00:00Z"
        self.user["models"].append("new-model")
        before = copy.deepcopy(self.user)
        result = await self.expansion()
        self.assertEqual(self.user, before)
        self.assertEqual((result.model, result.max_budget, result.spend), ("new-model", None, Decimal(0)))
        self.assertEqual([entry[1] for entry in self.requests if entry[0] == "POST"], ["/key/generate"])

    async def test_expansion_retains_native_null_blocked_flag_during_membership_recovery(self):
        self.user["budget_reset_at"] = "2099-01-01T00:00:00Z"
        existing = row("new-model")
        existing.update(max_budget=None, blocked=None, budget_reset_at=self.user["budget_reset_at"])
        self.rows.append(existing)
        self.handler = self.expansion_boundary
        before = copy.deepcopy(existing)
        observed = await self.admin.read_employee(USER, (*MODELS, "new-model"))
        self.assertEqual(observed.models[-1].code, "missing_native_model")
        result = await self.expansion()
        self.assertTrue(result.ready)
        self.assertIsNone(result.blocked)
        self.assertEqual(self.rows[-1], before)
        self.assertEqual([entry[1] for entry in self.requests if entry[0] == "POST"], ["/user/update"])

    async def test_expansion_does_not_grant_model_permission_if_actual_key_null_was_not_confirmed(self):
        before = copy.deepcopy(self.user)
        async def wrong_key(request):
            result = await self.expansion_boundary(request)
            if request.path == "/key/generate":
                self.rows[-1]["max_budget"] = .01
            return result
        self.handler = wrong_key
        with self.assertRaisesRegex(contract.BudgetAdminError, "assignment_creation_unconfirmed"):
            await self.expansion()
        self.assertEqual(self.user, before)
        self.assertEqual([entry[1] for entry in self.requests if entry[0] == "POST"], ["/key/generate"])

    async def test_expansion_rejects_nonexplicit_acl_before_any_write(self):
        for models in (["*"], ["all-proxy-models"], ["no-default-models"]):
            self.user["models"] = models
            with self.subTest(models=models), self.assertRaisesRegex(contract.BudgetAdminError, "invalid_models"):
                await self.expansion()
        self.assertTrue(all(item[0] == "GET" for item in self.requests))

    async def test_pagination_missing_changed_or_duplicate_pages_rejected(self):
        for malformed in [{"keys": self.rows, "total_count": 3, "total_pages": 1, "current_page": 1},
                          {"keys": self.rows, "total_count": 2, "total_pages": 1, "current_page": True},
                          {"keys": [], "total_count": 10001, "total_pages": 101, "current_page": 1}]:
            async def override(request):
                return web.json_response(malformed) if request.path == "/key/list" else None
            self.handler = override
            with self.subTest(payload_keys=list(malformed)), self.assertRaises(contract.BudgetAdminError):
                await self.read()
        self.handler = None
        for number in range(100):
            self.rows.append({"token": hashlib.sha256(str(number).encode()).hexdigest(), "user_id": USER,
                              "key_alias": "other", "metadata": {}})
        async def changed(request):
            if request.path == "/key/list" and request.query["page"] == "2":
                return web.json_response({"keys": self.rows[100:], "total_count": 103, "total_pages": 2, "current_page": 2})
        self.handler = changed
        with self.assertRaises(contract.BudgetAdminError) as caught:
            await self.read()
        self.assertEqual(caught.exception.code, "incomplete_pagination")
        async def repeated(request):
            if request.path == "/key/list" and request.query["page"] == "2":
                return web.json_response({"keys": self.rows[:2], "total_count": 102,
                                          "total_pages": 2, "current_page": 2})
        self.handler = repeated
        with self.assertRaises(contract.BudgetAdminError) as caught:
            await self.read()
        self.assertEqual(caught.exception.code, "duplicate_key")

    async def test_http_error_redirect_and_invalid_json_never_expose_bodies_or_follow(self):
        for response, code in [(web.Response(status=403, text=PRIVATE), "native_http_403"),
                               (web.Response(status=302, headers={"Location": self.base + "/unexpected"}, text=PRIVATE), "native_http_302"),
                               (web.Response(status=200, text=PRIVATE), "native_transport")]:
            async def override(request): return response
            self.handler = override
            with self.subTest(code=code), self.assertRaises(contract.BudgetAdminError) as caught:
                await self.read()
            self.assertEqual(caught.exception.code, code)
            self.assertNotIn(PRIVATE, str(caught.exception))
            self.assertNotIn(OPERATOR, str(caught.exception))
        self.assertEqual(self.unexpected_hits, 0)

    async def test_response_and_timeout_bounds_are_real_http_boundaries(self):
        async def huge(request): return web.json_response({"padding": "x" * 4096})
        self.handler = huge
        with patch.object(client, "MAX_BYTES", 1024), self.assertRaises(contract.BudgetAdminError) as caught:
            await self.read()
        self.assertEqual(caught.exception.code, "native_response_too_large")
        async def delayed(request):
            await asyncio.sleep(.1)
            return web.json_response({"unused": True})
        self.handler = delayed
        with patch.object(client, "REQUEST_TIMEOUT", .02), self.assertRaises(contract.BudgetAdminError) as caught:
            await self.read()
        self.assertEqual(caught.exception.code, "native_transport")

    async def test_invalid_inputs_fail_without_network_or_implicit_rounding_policy(self):
        for base in [None, "ftp://example.com", "http://user:password@example.com", "http://127.0.0.1:bad"]:
            with self.subTest(base_type=type(base).__name__), self.assertRaises(contract.BudgetAdminError):
                client.BudgetAdminClient(self.session, base, key=OPERATOR)
        for value in [Decimal("NaN"), Decimal("Infinity"), Decimal("-1"), Decimal("1e999"), Decimal("1e-999"), .4]:
            with self.subTest(value_type=type(value).__name__), self.assertRaises(contract.BudgetAdminError):
                await self.admin.set_user_cap(USER, value)
        for value in ["sk-raw-secret", "A"*64, "short"]:
            with self.assertRaises(contract.BudgetAdminError):
                await self.admin.set_model_cap(value, Decimal("1"))
        with self.assertRaises(contract.BudgetAdminError):
            await self.admin.read_employee(USER, (MODELS[0], MODELS[0]))
        with self.assertRaises(contract.BudgetAdminError):
            await self.admin.read_employee("not-a-uuid", MODELS)
        for user_id, models in [("not-a-uuid", MODELS), (USER, (MODELS[0], MODELS[0])),
                                (USER, [])]:
            with self.assertRaises(contract.BudgetAdminError):
                await self.admin.inspect_employee(user_id, models)
        self.assertEqual(self.requests, [])


if __name__ == "__main__":
    unittest.main()
