"""Native admin adapter checks with real policy/UI/contracts; external owners only mocked."""
import asyncio
import copy
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import importlib.util
import inspect
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch
from uuid import NAMESPACE_URL, uuid5

HERE = Path(__file__).parents[1]


def load(name, filename):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


contract = load("employee_budget_admin_contract", "admin_contract.py")
load("employee_budget_assignment", "assignment.py")
load("employee_budget_admin_client", "admin_client.py")
policy = load("employee_budget_admin_policy", "admin_policy.py")
load("employee_budget_admin_ui", "admin_ui.py")
load("employee_budget_provenance", "provenance.py")
readback = load("employee_budget_cost_readback", "cost_readback.py")
load("employee_budget_webui_model_binding", "webui_model_binding.py")
extension = load("admin_tools_under_test", "admin_tools.py")
entry_filter = load("admin_entry_filter_under_test", "admin_entry_filter.py")
ADMIN, USER, USER2, CHAT, ANSWER, PARENT, OTHER = (str(uuid5(NAMESPACE_URL, name)) for name in
    ("tool-admin", "tool-user", "tool-user2", "tool-chat", "tool-answer", "tool-parent", "tool-other"))
MODELS = ("goal584-a", "goal584-b")
KEY = "sk-synthetic-only-admin-key"
URL = "http://native-proxy.invalid"


class AdminEntryFilterTests(unittest.IsolatedAsyncioTestCase):
    async def test_inlet_adds_native_skill_context_once_for_admin_and_rejects_malformed_context(self):
        inlet = entry_filter.Filter().inlet
        body = {"tool_ids": ["employee_budget_admin"]}
        metadata = {"chat_id": CHAT, "chat_context": {"mentioned_skill_ids": ["another-skill"]}}
        actor = {"role": "admin"}
        with patch.dict(sys.modules, {"open_webui.env": module(VERSION="99.0.0")}):
            for _ in range(2):
                self.assertIs(await inlet(body, __user__=actor, __metadata__=metadata), body)
            self.assertEqual(metadata["chat_context"]["mentioned_skill_ids"], ["another-skill", "goal584-budget-admin-guide"])
            for context in ("invalid", {"mentioned_skill_ids": "invalid"}):
                malformed = {"chat_id": CHAT, "chat_context": context}
                with self.assertRaisesRegex(ValueError, "requires native .* metadata"):
                    await inlet(body, __user__=actor, __metadata__=malformed)
                self.assertIs(await inlet(body, __user__={"role": "user"}, __metadata__=malformed), body)


def module(**values):
    result = ModuleType("native_external_owner")
    result.__dict__.update(values)
    return result


def state(user_id):
    models = tuple(contract.ModelBudget(m, hashlib.sha256((user_id + m).encode()).hexdigest(), "native-alias-" + m,
        None, Decimal(".2"), "30d", "2026-12-01T00:00:00Z", False) for m in MODELS)
    return contract.EmployeeBudget(user_id, Decimal("10"), Decimal(".4"), "30d", "2026-12-01T00:00:00Z", models)


class PresenceSession:
    """Finite GET/content IO leaf; real readback owns parsing/marker validation."""
    def __init__(self):
        self.requests, self.handler, self.active, self.peak = [], None, 0, 0
        self.overview_models = []
        self.overview_requests = []

    def get(self, url, *, params, headers, allow_redirects, timeout):
        assert url in (URL + '/spend/logs/v2', URL + '/model/info', URL + '/model/cost_map/source') and allow_redirects is False
        assert 0 < timeout.total <= 5
        @asynccontextmanager
        async def response():
            if url != URL + '/spend/logs/v2':
                self.overview_requests.append(url)
                payload = ({'data': self.overview_models} if url.endswith('/model/info') else
                           {'source': 'remote', 'loaded_at': '2026-11-11T09:00:00Z'})
                async def chunks(size): yield json.dumps(payload).encode()
                yield SimpleNamespace(status=200, content=SimpleNamespace(iter_chunked=chunks))
                return
            self.requests.append((dict(params), dict(headers)))
            self.active += 1; self.peak = max(self.peak, self.active)
            try:
                payload = await self.handler(params) if self.handler else {
                    'data': [], 'total': 0, 'page': 1, 'page_size': 100, 'total_pages': 0, 'total_is_capped': False}
                async def chunks(size): yield json.dumps(payload).encode()
                yield SimpleNamespace(status=200, content=SimpleNamespace(iter_chunked=chunks))
            finally:
                self.active -= 1
        return response()


def marker(params):
    return {'data': [{'request_id': 'physical-request', 'api_key': params['api_key'],
        'model_group': params['model_group'], 'model': 'opaque-provider-model', 'user': params['user_id'],
        'session_id': CHAT, 'metadata': {'spend_logs_metadata': {'owui_budget': {
            'schema': 1, 'user_id': params['user_id'], 'chat_id': CHAT, 'answer_id': ANSWER,
            'root_chat_id': CHAT, 'root_answer_id': ANSWER, 'call_id': OTHER,
            'category': 'personal', 'model': params['model_group']}},
            'guardrail_information': [{'guardrail_name': 'owui_budget_usage', 'guardrail_action': 'block',
                                      'violation_categories': ['usage_unavailable']}]}}]}


class AdminToolsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.admin = SimpleNamespace(id=ADMIN, role="admin")
        self.employees = [SimpleNamespace(id=USER, role="user", name="Ada", email="ada@example.invalid", info={"department": "R&D"}),
                          SimpleNamespace(id=USER2, role="user", name="Bob", email="bob@example.invalid", info={"department": 123})]
        self.message = {"id": ANSWER, "role": "assistant", "user_id": ADMIN, "parentId": PARENT}
        self.parent = {"id": PARENT, "role": "user", "user_id": ADMIN, "content": ""}
        self.users = SimpleNamespace(get_user_by_id=AsyncMock(side_effect=lambda _: self.admin),
            get_users=AsyncMock(side_effect=lambda **_: {"users": self.employees, "total": len(self.employees)}))
        self.memberships = {USER: [SimpleNamespace(id=ADMIN, name='R&D'), SimpleNamespace(id=USER2, name='Office')],
                            USER2: [SimpleNamespace(id=USER2, name='Office')]}
        self.groups = SimpleNamespace(get_groups_by_member_ids=AsyncMock(
            side_effect=lambda ids, **_: {uid: self.memberships.get(uid, []) for uid in ids}))
        self.chats = SimpleNamespace(get_accessible_chat_by_id=AsyncMock(return_value=SimpleNamespace(user_id=ADMIN)),
            get_message_by_id_and_message_id=AsyncMock(side_effect=lambda chat, msg:
                self.message if msg == ANSWER else self.parent if msg == PARENT else None))
        self.config = {"ledger_base_url": URL, "ledger_read_key": "existing-viewer-secret", "ledger_admin_key": KEY}
        self.functions = SimpleNamespace(get_function_valves_by_id=AsyncMock(side_effect=lambda _: self.config))
        async def save_config(function_id, value):
            self.assertEqual(function_id, "employee_budget_cost")
            self.config = copy.deepcopy(value)
            return SimpleNamespace(id=function_id)
        self.functions.update_function_valves_by_id = AsyncMock(side_effect=save_config)
        self.denied = set()

        async def access(user, model):
            if (user.id, model["id"]) in self.denied:
                raise Exception("Model not found")
        self.access = AsyncMock(side_effect=access)
        self.connection = AsyncMock(return_value=(URL + "/v1", "existing-gateway-secret", {}))
        self.models = {m: {"id": m, "name": m, "owned_by": "openai"} for m in MODELS}
        self.request = SimpleNamespace(state=SimpleNamespace(direct=False, internal=False, user=self.admin),
            app=SimpleNamespace(state=SimpleNamespace(MODELS=self.models,
                OPENAI_MODELS={m: {"urlIdx": index} for index, m in enumerate(MODELS)})))
        self.metadata = {"user_id": ADMIN, "chat_id": CHAT, "message_id": ANSWER, "internal": False}
        self.states = {USER: state(USER), USER2: state(USER2)}
        self.writes, self.reads = [], []

        async def read(user_id, models):
            self.reads.append((user_id, models))
            current = self.states[user_id]
            observed = [replace(m, allowed=m.model in models) for m in current.models]
            observed.extend(contract.ModelBudget(m, None, None, None, None, None, None, None, pending=True)
                            for m in models if m not in {item.model for item in current.models})
            return replace(current, models=tuple(sorted(observed, key=lambda m: m.model)))

        async def user_cap(user_id, amount):
            self.writes.append(("user", user_id, amount))
            self.states[user_id] = replace(self.states[user_id], max_budget=amount)

        async def model_cap(key_hash, amount):
            self.writes.append(("model", key_hash, amount))
            for user_id, current in self.states.items():
                self.states[user_id] = replace(current, models=tuple(
                    replace(model, max_budget=amount) if model.key_hash == key_hash else model for model in current.models))

        self.client = SimpleNamespace(read_employee=AsyncMock(side_effect=read),
            set_user_cap=AsyncMock(side_effect=user_cap), set_model_cap=AsyncMock(side_effect=model_cap))
        self.client.read_service = AsyncMock(side_effect=lambda uid: self.states[uid])
        async def inspect_employee(user_id, models):
            current = await self.client.read_employee(user_id, models)
            ready = all(m.ready for m in current.models if m.allowed)
            return contract.EmployeeBudgetInspection(user_id, models, "ready" if ready else "incomplete", current)
        self.client.inspect_employee = AsyncMock(side_effect=inspect_employee)
        self.session = PresenceSession()
        native = {name: module() for name in ("open_webui", "open_webui.models", "open_webui.routers", "open_webui.utils")}
        native.update({"open_webui.env": module(VERSION="0.12.2"),
            "open_webui.models.users": module(Users=self.users), "open_webui.models.chats": module(Chats=self.chats),
            "open_webui.models.groups": module(Groups=self.groups),
            "open_webui.models.functions": module(Functions=self.functions),
            "open_webui.models.models": module(Models=SimpleNamespace(get_model_by_id=AsyncMock(
                return_value=SimpleNamespace(base_model_id=None)))),
            "open_webui.utils.models": module(check_model_access=self.access,
                get_all_models=AsyncMock(side_effect=lambda request, **_: list(request.app.state.MODELS.values()))),
            "open_webui.routers.openai": module(get_openai_connection=self.connection),
            "open_webui.utils.model_ids": module(strip_provider_model_prefix=lambda value, _: value),
            "open_webui.utils.session_pool": module(get_session=AsyncMock(return_value=self.session))})
        self.native_patch = patch.dict(sys.modules, native)
        self.native_patch.start(); self.addCleanup(self.native_patch.stop)
        self.client_factory = patch.object(extension, "BudgetAdminClient", Mock(return_value=self.client))
        self.factory = self.client_factory.start(); self.addCleanup(self.client_factory.stop)
        self.tools = extension.Tools()
        self.tools.valves.managed_model_ids = list(MODELS)
        self.parent["content"] = self.plan()

    def public_rows(self, result):
        text = self.html(result)
        return json.loads(text.split('<script id="budget-data" type="application/json">', 1)[1].split('</script>', 1)[0])

    async def test_native_groups_support_multiple_memberships_without_using_profile_department(self):
        rows = self.public_rows(await self.open())
        by_id = {row['user_id']: row for row in rows}
        self.assertEqual(by_id[USER]['groups'], [{'id': USER2, 'name': 'Office'}, {'id': ADMIN, 'name': 'R&D'}])
        self.assertEqual(by_id[USER2]['groups'], [{'id': USER2, 'name': 'Office'}])
        self.groups.get_groups_by_member_ids.assert_awaited_with([USER, USER2], include_inherited=True)
        self.assertEqual(self.writes, [])

    async def balance_plan(self):
        self.session.overview_models = [{'model_name': MODELS[0], 'model_info': {
            'id': 'fixed-synthetic-route', 'owui_billing_account_id': 'google-main'}}]
        # Manual snapshots remain a protected backend operation; the editor no
        # longer publishes a balance form or its transport data.
        account = (await self.tools._load(self.request)).overview['accounts'][0]
        return {'schema': 1, 'type': 'provider_balance_snapshot', 'account_id': account['id'],
                'expected_revision': account['revision'], 'amount': '-0.25', 'currency': 'USD',
                'observed_at': '2026-11-10T10:00:00Z'}

    async def test_manual_balance_uses_stored_parent_admin_author_and_preserves_financial_state(self):
        before = copy.deepcopy(self.states)
        self.config['unrelated'] = {'keep': True}
        self.parent['content'] = json.dumps(await self.balance_plan())
        confirm = AsyncMock(return_value=True)
        result = await self.apply(confirm)
        self.assertEqual(result[1]['status'], 'success')
        value = self.config['provider_balance_snapshots']['google-main']
        self.assertEqual(value['amount'], '-0.25')
        self.assertEqual(value['actor_id'], ADMIN)
        self.assertEqual(value['source'], 'manual')
        self.assertEqual(self.config['unrelated'], {'keep': True})
        self.assertEqual(self.states, before)
        self.assertEqual(self.writes, [])
        self.assertIn('Ручной снимок баланса сохранён.', self.html(result))
        self.assertIn('Ручной снимок', confirm.call_args.args[0]['data']['message'])

    async def test_manual_balance_cancel_and_concurrent_edit_do_not_overwrite_snapshot(self):
        self.parent['content'] = json.dumps(await self.balance_plan())
        result = await self.apply(AsyncMock(return_value=False))
        self.assertEqual(result[1]['status'], 'cancelled')
        self.functions.update_function_valves_by_id.assert_not_awaited()
        async def concurrent(_):
            self.config['provider_balance_snapshots'] = {'google-main': {'amount': '55', 'currency': 'USD'}}
            return True
        with self.assertRaisesRegex(contract.BudgetAdminError, 'stale_balance_snapshot'):
            await self.apply(concurrent)
        self.functions.update_function_valves_by_id.assert_not_awaited()
        self.assertEqual(self.config['provider_balance_snapshots']['google-main']['amount'], '55')

    async def test_manual_balance_source_or_admin_revocation_prevents_write(self):
        original = json.dumps(await self.balance_plan())
        for changed in ('source', 'role'):
            self.parent['content'] = original
            self.admin.role = 'admin'
            async def revoke(_):
                if changed == 'source': self.parent['content'] = original + ' '
                else: self.admin.role = 'user'
                return True
            with self.assertRaises(contract.BudgetAdminError):
                await self.apply(revoke)
        self.functions.update_function_valves_by_id.assert_not_awaited()

    async def test_native_catalog_ignores_legacy_model_selection_and_deduplicates_wire_aliases(self):
        self.tools.valves.managed_model_ids = []
        result = await self.open()
        self.assertEqual({m['id'] for m in self.public_rows(result)[0]['models']}, set(MODELS))
        self.assertEqual(self.writes, [])

    async def test_native_budget_projection_ignores_old_guard_history_and_preserves_blocked_state(self):
        self.states[USER] = replace(self.states[USER], models=(replace(self.states[USER].models[0], blocked=True),
                                                               self.states[USER].models[1]))
        before = copy.deepcopy(self.states)
        async def forbidden(params):
            raise AssertionError('Native budget projection must not query historical guard presence')
        self.session.handler = forbidden
        rows = self.public_rows(await self.open())
        self.assertEqual(rows[0]['spend_usd'], str(self.states[USER].spend))
        self.assertTrue(all('expense_status' not in row for row in rows))
        self.assertEqual(self.session.requests, [])
        self.assertEqual(self.states, before)
        self.assertEqual(self.writes, [])

    async def test_native_zero_budget_counter_is_read_without_presence_witness(self):
        self.states[USER] = replace(self.states[USER], spend=Decimal(0), models=tuple(
            replace(model, spend=Decimal(0), blocked=False) for model in self.states[USER].models))
        first = self.public_rows(await self.open())[0]
        self.assertEqual(first['spend_usd'], '0')
        self.assertNotIn('expense_status', first)
        self.assertEqual(self.session.requests, [])
        self.assertEqual(self.writes, [])

    async def test_wrong_ready_dto_allowed_model_set_is_rejected_before_history_gets(self):
        original = self.client.inspect_employee.side_effect
        async def inspect_employee(user_id, models):
            result = await original(user_id, models)
            return replace(result, employee_budget=replace(result.employee_budget,
                models=result.employee_budget.models[:1])) if user_id == USER else result
        self.client.inspect_employee.side_effect = inspect_employee
        with self.assertRaisesRegex(contract.BudgetAdminError, 'invalid_models'):
            await self.open()
        self.assertEqual(self.session.requests, []); self.assertEqual(self.writes, [])

    def template_plan(self):
        return json.dumps({"schema": 2, "type": "employee_budget_template",
            "expected_revision": policy.template_revision(self.config.get("default_budget_template"), MODELS),
            "budget_usd": "40", "budget_duration": "1mo"})

    def initialization_plan(self):
        return json.dumps({"schema": 2, "type": "employee_budget_initialize", "changes": [{
            "user_id": USER, "expected_revision": policy.absence_revision(USER, MODELS,
                policy.template_revision(self.config.get("default_budget_template"), MODELS)),
            "budget_usd": "40"}]})

    def absent_employee(self):
        del self.states[USER]
        original = self.client.inspect_employee.side_effect
        async def inspect_employee(user_id, models):
            if user_id == USER and USER not in self.states:
                return contract.EmployeeBudgetInspection(USER, models, "absent", code="missing_native_user")
            return await original(user_id, models)
        self.client.inspect_employee.side_effect = inspect_employee
        async def initialize(user_id, models, total_cap, secret, *, before_write):
            for kind in ("new_user", "new_model_a", "new_model_b"):
                await before_write()
                self.writes.append((kind, user_id, total_cap))
            initial = state(user_id)
            self.states[user_id] = replace(initial, max_budget=total_cap, spend=Decimal(0),
                models=tuple(replace(m, max_budget=None, spend=Decimal(0)) for m in initial.models if m.model in models))
            return self.states[user_id]
        self.client.initialize_employee = AsyncMock(side_effect=initialize)

    def plan(self, *, target=USER, budget="20"):
        return json.dumps({"schema": 2, "type": "employee_budget_plan", "changes": [{
            "user_id": target, "expected_revision": policy.revision(self.states[USER]),
            "budget_usd": budget}]})

    def extend_employees(self, count):
        for index in range(count):
            uid = str(uuid5(NAMESPACE_URL, f"tool-extra-{index}"))
            self.employees.append(SimpleNamespace(id=uid, role="user", name=f"Employee {index}",
                                                  email=f"{index}@example.invalid", info={}))
            self.states[uid] = state(uid)

    def plan_many(self, ids, *, budget="20"):
        return json.dumps({"schema": 2, "type": "employee_budget_plan", "changes": [
            {"user_id": uid, "expected_revision": policy.revision(self.states[uid]), "budget_usd": budget}
            for uid in ids]})

    async def open(self, view="{}"):
        return await self.tools.open_budget_form(view, __request__=self.request,
            __user__={"id": ADMIN}, __metadata__=self.metadata)

    async def apply(self, callback):
        return await self.tools.apply_budget_form(__request__=self.request, __user__={"id": ADMIN},
            __metadata__=self.metadata, __event_call__=callback)

    def html(self, result):
        response, context = result
        self.assertEqual(response.headers["content-disposition"], "inline")
        text = response.body.decode()
        hashes = tuple(m.key_hash for state in self.states.values() for m in state.models if m.key_hash)
        for private in (KEY, URL, "existing-gateway-secret", "existing-viewer-secret", USER + "-hash-", *hashes):
            self.assertNotIn(private, text)
            self.assertNotIn(private, str(context))
        return text

    async def test_open_uses_native_directory_access_binding_and_existing_url_owner(self):
        self.denied.add((USER2, MODELS[1]))
        text = self.html(await self.open('{"group_by":"department"}'))
        self.assertIn("Ada", text); self.assertIn("Bob", text); self.assertIn("R&amp;D", text)
        self.users.get_users.assert_awaited_with(filter={"roles": ["user"], "archived": False}, skip=0, limit=101)
        self.assertIn((USER2, (MODELS[0],)), self.reads)
        self.assertEqual(self.access.await_count, 4)
        self.factory.assert_called_with(self.session, URL, KEY)
        self.assertNotIn("ledger_base_url", self.tools.valves.model_dump())
        self.assertEqual(self.writes, [])

    async def test_public_tool_valves_contract_has_no_operator_credential(self):
        fields = {"managed_model_ids", "employee_limit"}
        self.assertEqual(set(self.tools.valves.model_dump()), fields)
        self.assertEqual(set(self.tools.Valves.model_json_schema()["properties"]), fields)
        for output in (self.tools.valves.model_dump(), self.tools.Valves.model_json_schema()):
            self.assertNotIn(KEY, json.dumps(output))
            self.assertNotIn("operator_key", json.dumps(output))
            self.assertNotIn("ledger_admin_key", json.dumps(output))

    async def test_client_reads_fresh_admin_key_from_existing_function_config(self):
        self.html(await self.open())
        self.factory.assert_called_with(self.session, URL, KEY)
        rotated = "sk-synthetic-rotated-admin-key"
        self.config["ledger_admin_key"] = rotated
        result = await self.open()
        self.factory.assert_called_with(self.session, URL, rotated)
        self.assertNotIn(rotated, self.html(result))
        self.assertNotIn(rotated, str(result[1]))
        self.functions.get_function_valves_by_id.assert_has_awaits([
            unittest.mock.call("employee_budget_cost"), unittest.mock.call("employee_budget_cost")])

    async def test_missing_function_admin_key_never_uses_read_key_or_legacy_tool_key(self):
        # A stale loaded object may still carry the old field. Native persisted
        # ToolValves cleanup is the installer's responsibility, not this adapter's.
        self.tools.valves = SimpleNamespace(operator_key=KEY,
            managed_model_ids=list(MODELS), employee_limit=100)
        del self.config["ledger_admin_key"]
        with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_configuration"):
            await self.open()
        self.factory.assert_not_called()
        self.assertEqual(self.reads, [])

    async def test_invalid_function_admin_key_fails_before_client_construction(self):
        for key in (None, "", False, True, 123):
            with self.subTest(key=key):
                self.config["ledger_admin_key"] = key
                with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_configuration"):
                    await self.open()
        self.factory.assert_not_called()
        self.assertEqual(self.reads, [])

    async def test_role_and_context_fail_before_any_directory_or_client_query(self):
        for variant in ("user", "archived", "missing_actor", "direct", "aux", "temp", "foreign_assistant"):
            with self.subTest(variant=variant):
                old = (self.admin, self.request.state.direct, copy.deepcopy(self.metadata), copy.deepcopy(self.message))
                if variant == "user": self.admin = SimpleNamespace(id=ADMIN, role="user")
                if variant == "archived": self.admin = SimpleNamespace(id=ADMIN, role="admin", archived_at=1)
                if variant == "missing_actor": self.admin = None
                if variant == "direct": self.request.state.direct = True
                if variant == "aux": self.metadata["task"] = "title_generation"
                if variant == "temp": self.metadata["chat_id"] = "temporary-chat"
                if variant == "foreign_assistant": self.message["user_id"] = OTHER
                with self.assertRaises(contract.BudgetAdminError): await self.open()
                self.admin, self.request.state.direct, self.metadata, message = old
                self.message.clear(); self.message.update(message)
        self.assertEqual(self.reads, []); self.assertEqual(self.writes, [])
        self.users.get_users.assert_not_awaited(); self.factory.assert_not_called()

    async def test_zero_business_arguments_reads_exact_current_parent_and_confirms_owner_diff(self):
        self.metadata.update(messages=[{"content": self.plan(budget="999")}], budget_usd="999")
        self.assertEqual(list(inspect.signature(extension.Tools.apply_budget_form).parameters),
            ["self", "__request__", "__user__", "__metadata__", "__event_call__"])
        confirm = AsyncMock(return_value=True)
        text = self.html(await self.apply(confirm))
        self.assertEqual(self.session.overview_requests.count(URL + '/model/info'), 1)
        self.assertEqual(self.session.overview_requests.count(URL + '/model/cost_map/source'), 1)
        self.assertEqual(self.states[USER].max_budget, Decimal("20"))
        self.assertEqual([m.max_budget for m in self.states[USER].models], [None, None])
        self.assertEqual(self.writes, [("user", USER, Decimal("20"))])
        self.assertIn('value="20"', text)
        request = confirm.call_args.args[0]
        self.assertEqual(request["type"], "confirmation")
        self.assertIn("Ada", request["data"]["message"])
        self.assertIn("20", request["data"]["message"])
        self.assertNotIn("999", request["data"]["message"])
        self.chats.get_message_by_id_and_message_id.assert_any_await(CHAT, PARENT)
        with self.assertRaises(TypeError):
            await self.tools.apply_budget_form(budget_usd="999")

    async def test_raw_confirmation_must_be_literal_true(self):
        for approval in (False, 1, "true", {"confirmed": True}, {"error": "timeout"}):
            result = await self.apply(AsyncMock(return_value=approval))
            self.assertEqual(result[1]["status"], "cancelled")
            text = self.html(result)
            self.assertIn("отменены", text)
        self.assertEqual(self.writes, [])

    async def test_exact_parent_source_required_not_transformed_messages(self):
        for change in ({"role": "assistant"}, {"user_id": OTHER}, {"content": "not JSON"}):
            old = copy.deepcopy(self.parent)
            self.parent.update(change)
            with self.assertRaises(contract.BudgetAdminError): await self.apply(AsyncMock(return_value=True))
            self.parent.clear(); self.parent.update(old)
        self.assertEqual(self.writes, [])

    async def test_stale_revision_source_or_model_access_after_confirmation_cannot_write(self):
        for variant in ("revision", "source", "directory"):
            old_states, old_text = copy.deepcopy(self.states), self.parent["content"]
            async def confirm(_):
                if variant == "revision": self.states[USER] = replace(self.states[USER], max_budget=Decimal("21"))
                if variant == "source": self.parent["content"] = self.plan(budget="999")
                if variant == "directory": self.denied.add((USER, MODELS[1]))
                return True
            result = await self.apply(confirm)
            self.assertEqual(result[1]["status"], "partial_or_failed")
            text = self.html(result)
            self.assertIn("не завершены", text)
            self.assertEqual(self.writes, [])
            self.states, self.parent["content"] = old_states, old_text
            self.denied.clear()

    async def test_admin_role_changed_during_confirmation_blocks_fresh_data_and_writes(self):
        async def confirm(_):
            self.admin.role = "user"
            return True
        with self.assertRaisesRegex(contract.BudgetAdminError, "admin_required"):
            await self.apply(confirm)
        self.assertEqual(len(self.reads), 1)
        self.assertEqual(self.writes, [])

    async def test_admin_role_revoked_during_post_confirmation_http_reads_cannot_write(self):
        read_owner = self.client.read_employee.side_effect
        confirmed = False
        async def confirm(_):
            nonlocal confirmed
            confirmed = True
            return True
        async def read(user_id, models):
            result = await read_owner(user_id, models)
            if confirmed:
                self.admin.role = "user"
            return result
        self.client.read_employee.side_effect = read
        with self.assertRaisesRegex(contract.BudgetAdminError, "admin_required"):
            await self.apply(confirm)
        self.assertEqual(self.writes, [])

    async def test_admin_revoked_during_policy_read_cannot_reach_first_native_post(self):
        read_owner = self.client.read_employee.side_effect
        count = 0
        async def read(user_id, models):
            nonlocal count
            count += 1
            if count == 3:  # selected initial + refreshed card, then policy read
                self.admin.role = "user"
            return await read_owner(user_id, models)
        self.client.read_employee.side_effect = read
        with self.assertRaisesRegex(contract.BudgetAdminError, "admin_required"):
            await self.apply(AsyncMock(return_value=True))
        self.assertEqual(self.writes, [])

    async def test_open_revoked_during_native_reads_does_not_return_private_html(self):
        read_owner = self.client.read_employee.side_effect
        async def read(user_id, models):
            value = await read_owner(user_id, models)
            self.admin.role = "user"
            return value
        self.client.read_employee.side_effect = read
        with self.assertRaisesRegex(contract.BudgetAdminError, "admin_required"):
            await self.open()

    async def test_apply_revoked_during_initial_or_canceled_reads_does_not_disclose(self):
        read_owner = self.client.read_employee.side_effect
        for revoke_at in (1, 3):
            with self.subTest(revoke_at=revoke_at):
                self.admin.role = "admin"
                count = 0
                async def read(user_id, models):
                    nonlocal count
                    count += 1
                    value = await read_owner(user_id, models)
                    if count == revoke_at:
                        self.admin.role = "user"
                    return value
                self.client.read_employee.side_effect = read
                confirmation = AsyncMock(return_value=False)
                with self.assertRaisesRegex(contract.BudgetAdminError, "admin_required"):
                    await self.apply(confirmation)
                if revoke_at == 1:
                    confirmation.assert_not_awaited()
                self.assertEqual(self.writes, [])

    async def test_partial_native_failure_rereads_committed_state_without_rollback_or_retry(self):
        original = self.client.set_user_cap.side_effect
        async def lost_response(user_id, cap):
            await original(user_id, cap)
            raise contract.BudgetAdminError("native_http_503")
        self.client.set_user_cap.side_effect = lost_response
        text = self.html(await self.apply(AsyncMock(return_value=True)))
        self.assertEqual(self.states[USER].max_budget, Decimal("20"))
        self.assertEqual([m.max_budget for m in self.states[USER].models], [None, None])
        self.assertEqual(self.writes, [("user", USER, Decimal("20"))])
        self.client.set_model_cap.assert_not_awaited()
        self.client.set_user_cap.assert_awaited_once()
        self.assertGreaterEqual(len(self.reads), 5)
        self.assertIn('value="20"', text)
        self.assertIn("native_http_503", text)
        self.assertIn('data-save-status="matched"', text)

    async def test_one_and_five_native_writes_only_read_selected_cards_until_final_directory(self):
        self.extend_employees(39)
        ids = [employee.id for employee in self.employees]
        for count, budget in ((1, "20"), (5, "30")):
            with self.subTest(count=count):
                self.parent["content"] = self.plan_many(ids[:count], budget=budget)
                self.reads.clear(); self.writes.clear(); self.users.get_users.reset_mock()
                self.client.inspect_employee.reset_mock(); self.access.reset_mock()
                result = await self.apply(AsyncMock(return_value=True))
                self.assertEqual(result[1]["status"], "success")
                self.assertEqual(len(self.public_rows(result)), 41)
                # Global directory/config/ACL guard at confirm and each POST.
                self.assertEqual(self.users.get_users.await_count, count + 3)
                self.assertEqual(self.access.await_count, len(MODELS) * len(ids) * (count + 3))
                self.assertEqual(len(self.client.inspect_employee.await_args_list), 41 + count * 3)
                self.assertEqual(len(self.reads), 41 + count * 5)
                self.assertEqual(self.writes, [("user", uid, Decimal(budget)) for uid in ids[:count]])
                self.assertEqual(self.html(result).count('data-save-status="matched"'), count)

    async def test_target_outside_directory_and_truncated_directory_fail_closed(self):
        self.parent["content"] = self.plan(target=OTHER)
        with self.assertRaisesRegex(contract.BudgetAdminError, "unknown_employee"):
            await self.apply(AsyncMock(return_value=True))
        self.tools.valves.employee_limit = 1
        with self.assertRaisesRegex(contract.BudgetAdminError, "directory_incomplete"):
            await self.open()

    async def test_write_boundary_rechecks_global_acl_and_target_revision_after_policy_read(self):
        original = self.client.read_employee.side_effect
        for variant in ("target_acl", "other_acl", "target_revision", "configuration"):
            with self.subTest(variant=variant):
                self.denied.clear()
                self.states[USER] = state(USER)
                self.config["ledger_admin_key"] = KEY
                self.reads.clear()
                self.parent["content"] = self.plan()
                async def read(user_id, models):
                    value = await original(user_id, models)
                    if len(self.reads) == 3:  # policy read after chosen data and native confirmation
                        if variant == "target_acl":
                            self.denied.add((USER, MODELS[1]))
                        elif variant == "other_acl":
                            self.denied.add((USER2, MODELS[1]))
                        elif variant == "target_revision":
                            self.states[USER] = replace(value, max_budget=Decimal(22))
                        else:
                            self.config["ledger_admin_key"] = "sk-rotated-test-only"
                    return value
                self.client.read_employee.side_effect = read
                result = await self.apply(AsyncMock(return_value=True))
                self.assertEqual(result[1]["status"], "partial_or_failed")
                self.assertEqual(self.writes, [])
                self.assertIn("stale_snapshot" if variant == "target_revision" else "stale_configuration", self.html(result))

    async def test_partial_results_report_fresh_values_and_allow_only_fresh_remaining_plan(self):
        self.extend_employees(3)
        ids = [employee.id for employee in self.employees]
        self.parent["content"] = self.plan_many(ids)
        original_write = self.client.set_user_cap.side_effect
        original_inspect = self.client.inspect_employee.side_effect
        committed_failure = False
        async def lost_response(user_id, cap):
            nonlocal committed_failure
            await original_write(user_id, cap)
            if user_id == ids[1]:
                committed_failure = True
                self.states[ids[3]] = replace(self.states[ids[3]], max_budget=Decimal("11"))
                raise contract.BudgetAdminError("native_http_503")
        async def inspect_employee(user_id, models):
            if committed_failure and user_id == ids[4]:
                raise contract.BudgetAdminError("native_transport")
            return await original_inspect(user_id, models)
        self.client.set_user_cap.side_effect = lost_response
        self.client.inspect_employee.side_effect = inspect_employee
        with patch.object(extension, "render_editor", wraps=extension.render_editor) as render:
            result = await self.apply(AsyncMock(return_value=True))
            observed = render.call_args.kwargs["save_results"]
        self.assertEqual(result[1]["status"], "partial_or_failed")
        self.assertEqual([(item["before_usd"], item["requested_usd"], item["actual_usd"], item["status"])
                          for item in observed], [("10", "20", "20", "matched"), ("10", "20", "20", "matched"),
                          ("10", "20", "10", "unchanged"), ("10", "20", "11", "different"),
                          ("10", "20", None, "unavailable")])
        self.assertEqual([write[1] for write in self.writes], ids[:2])
        self.client.set_user_cap.side_effect = original_write
        self.client.inspect_employee.side_effect = original_inspect
        # Replaying the old plan fails before confirmation; fresh revisions are required.
        confirm = AsyncMock(return_value=True)
        with self.assertRaisesRegex(contract.BudgetAdminError, "stale_snapshot"):
            await self.apply(confirm)
        confirm.assert_not_awaited()
        self.parent["content"] = self.plan_many(ids[2:])
        result = await self.apply(AsyncMock(return_value=True))
        self.assertEqual(result[1]["status"], "success")
        self.assertEqual([write[1] for write in self.writes], ids)
        self.assertTrue(all(row["budget_usd"] == "20" for row in self.public_rows(result)))

    async def test_archived_unknown_period_does_not_hide_other_employee_or_authorize_write(self):
        self.denied.add((USER, MODELS[0]))
        archived = replace(self.states[USER].models[0], budget_reset_at=None, spend=Decimal("12"))
        self.states[USER] = replace(self.states[USER], max_budget=Decimal(20), spend=Decimal(12),
                                    models=(archived, self.states[USER].models[1]))
        rows = {row["user_id"]: row for row in self.public_rows(await self.open())}
        self.assertEqual(set(rows), {USER, USER2})
        self.assertEqual(rows[USER]["spend_usd"], "12")
        self.assertEqual(rows[USER]["remaining_usd"], "8")
        model = next(item for item in rows[USER]["models"] if item["id"] == MODELS[0])
        self.assertEqual(model["spend_usd"], "12")
        self.assertFalse(model["period_known"])
        self.parent["content"] = json.dumps({"schema": 2, "type": "employee_budget_plan", "changes": [{
            "user_id": USER, "expected_revision": rows[USER]["revision"], "budget_usd": "25"}]})
        confirm = AsyncMock(return_value=True)
        with self.assertRaisesRegex(contract.BudgetAdminError, "unsupported_budget_period"):
            await self.apply(confirm)
        confirm.assert_not_awaited()
        self.assertEqual(self.writes, [])

    async def test_template_save_preserves_private_config_and_personal_budgets(self):
        self.config["unrelated"] = {"keep": "existing-setting"}
        before_config, before_states = copy.deepcopy(self.config), copy.deepcopy(self.states)
        self.parent["content"] = self.template_plan()
        confirmation = AsyncMock(return_value=True)
        result = await self.apply(confirmation)
        self.assertEqual(result[1]["status"], "success")
        self.html(result)
        self.assertEqual({k: v for k, v in self.config.items() if k != "default_budget_template"}, before_config)
        self.assertEqual(self.config["default_budget_template"]["budget_usd"], "40")
        self.assertEqual(self.states, before_states)
        self.assertEqual(self.writes, [])
        self.assertIn("Существующие бюджеты", confirmation.call_args.args[0]["data"]["message"])
        self.assertEqual(self.session.overview_requests.count(URL + '/model/info'), 3)
        self.assertEqual(self.session.overview_requests.count(URL + '/model/cost_map/source'), 3)

    async def test_template_cancel_or_changed_configuration_cannot_write(self):
        self.parent["content"] = self.template_plan()
        before = copy.deepcopy(self.config)
        result = await self.apply(AsyncMock(return_value=False))
        self.assertEqual(result[1]["status"], "cancelled")
        self.assertEqual(self.config, before)
        self.functions.update_function_valves_by_id.assert_not_awaited()
        async def confirm(_):
            self.config["ledger_admin_key"] = "sk-rotated-test-only"
            return True
        result = await self.apply(confirm)
        self.assertEqual(result[1]["status"], "partial_or_failed")
        self.functions.update_function_valves_by_id.assert_not_awaited()
        self.assertIn("stale_configuration", self.html(result))

    async def test_absent_employee_form_and_explicit_creation_keep_existing_budgets(self):
        self.absent_employee()
        before = copy.deepcopy(self.states[USER2])
        text = self.html(await self.open())
        self.assertIn("Бюджет не создан", text)
        self.assertIn("Расход: нет данных", text)
        self.assertNotIn(USER + '-hash-', text)
        self.parent["content"] = self.initialization_plan()
        result = await self.apply(AsyncMock(return_value=False))
        self.assertEqual(result[1]["status"], "cancelled")
        self.assertNotIn(USER, self.states)
        self.client.initialize_employee.assert_not_awaited()
        self.session.overview_requests.clear()
        confirmed = AsyncMock(return_value=True)
        result = await self.apply(confirmed)
        self.assertEqual(result[1]["status"], "success")
        self.assertEqual(self.states[USER].max_budget, Decimal(40))
        self.assertEqual(self.states[USER2], before)
        self.assertEqual([w[0] for w in self.writes], ["new_user", "new_model_a", "new_model_b"])
        self.assertEqual(self.session.overview_requests.count(URL + '/model/info'), 3)
        self.assertEqual(self.session.overview_requests.count(URL + '/model/cost_map/source'), 3)
        financial_diff = confirmed.call_args.args[0]["data"]["message"]
        self.assertIn("1mo", financial_diff)
        self.assertIn("1 личный бюджет и 2 назначений", financial_diff)
        self.assertIn(MODELS[0], financial_diff.replace("\\-", "-"))
        self.assertIn(MODELS[1], financial_diff.replace("\\-", "-"))

    async def test_initialization_conflict_and_changed_template_prevent_creation(self):
        self.absent_employee()
        self.parent["content"] = self.initialization_plan()
        async def change_template(_):
            self.config["default_budget_template"] = {"budget_usd": "10", "budget_duration": "1mo"}
            return True
        result = await self.apply(change_template)
        self.assertEqual(result[1]["status"], "partial_or_failed")
        self.assertEqual(self.writes, [])
        self.client.initialize_employee.assert_not_awaited()
        self.parent["content"] = self.initialization_plan()
        actual = self.client.inspect_employee.side_effect
        async def conflict(user_id, models):
            if user_id == USER:
                return contract.EmployeeBudgetInspection(USER, models, "incomplete", code="missing_assignment")
            return await actual(user_id, models)
        self.client.inspect_employee.side_effect = conflict
        with self.assertRaisesRegex(contract.BudgetAdminError, "employee_not_absent"):
            await self.apply(AsyncMock(return_value=True))
        self.assertEqual(self.writes, [])

    async def test_initialization_rechecks_authority_between_native_writes(self):
        self.absent_employee()
        self.parent["content"] = self.initialization_plan()
        async def initialize(user_id, caps, cap, secret, *, before_write):
            await before_write()
            self.writes.append(("new_user", user_id, cap))
            self.admin.role = "user"
            await before_write()
            self.writes.append(("forbidden_key", user_id, cap))
        self.client.initialize_employee.side_effect = initialize
        with self.assertRaisesRegex(contract.BudgetAdminError, "admin_required"):
            await self.apply(AsyncMock(return_value=True))
        self.assertEqual([w[0] for w in self.writes], ["new_user"])

    async def test_initialization_confirmation_labels_cannot_inject_diff_lines(self):
        self.absent_employee()
        self.employees[0].name = "Ada\n\nСоздать: чужой бюджет"
        self.models[MODELS[0]]["name"] = "Model A\n\nUSD cap → 9999"
        self.parent["content"] = self.initialization_plan()
        confirmed = AsyncMock(return_value=False)
        await self.apply(confirmed)
        diff = confirmed.call_args.args[0]["data"]["message"]
        self.assertIn("Ada Создать: чужой бюджет", diff)
        self.assertIn("Model A USD cap → 9999", diff)
        self.assertNotIn("\nСоздать: чужой", diff)
        self.assertNotIn("\nUSD cap", diff)
        self.client.initialize_employee.assert_not_awaited()

    async def test_setup_partial_error_uses_safe_result_and_never_retries(self):
        self.absent_employee()
        self.parent["content"] = self.initialization_plan()
        self.client.initialize_employee.side_effect = contract.BudgetAdminError("native_http_503")
        result = await self.apply(AsyncMock(return_value=True))
        self.assertEqual(result[1]["status"], "partial_or_failed")
        self.assertIn("native_http_503", self.html(result))
        self.client.initialize_employee.assert_awaited_once()
        self.assertNotIn(USER, self.states)
        self.assertEqual(self.writes, [])

    async def test_service_summary_uses_dedicated_native_owner_without_employee_or_secret_projection(self):
        self.config['service_payer_id'] = OTHER
        self.users.get_user_by_id.side_effect = lambda uid: self.admin if uid == ADMIN else None
        self.functions.get_function_valves_by_id.side_effect = lambda fid: (
            {'target_model_id': MODELS[0]} if fid == 'employee_budget_service' else self.config)
        self.states[OTHER] = replace(state(OTHER), max_budget=Decimal(20), spend=Decimal('.2'),
            models=(replace(state(OTHER).models[0], max_budget=Decimal(20)),))
        rendered = self.html(await self.open())
        self.assertIn('data-service-spend><span data-money="0.2"', rendered)
        self.assertIn('data-service-remaining><span data-money="19.8"', rendered)
        self.assertIn('Служебные задачи и RAG', rendered)
        self.assertNotIn(OTHER, rendered)
        self.client.read_service.assert_awaited_once_with(OTHER)
        self.assertNotIn(OTHER, [uid for uid, _ in self.reads])
        self.assertEqual(len(self.employees), 2)
        self.assertEqual(self.writes, [])
        self.users.get_user_by_id.side_effect = lambda uid: self.admin if uid == ADMIN else SimpleNamespace(id=uid, role='user')
        with self.assertRaisesRegex(contract.BudgetAdminError, 'personal_payer_forbidden'):
            await self.open()

    def service_footer(self):
        self.config['service_payer_id'] = OTHER
        self.users.get_user_by_id.side_effect = lambda uid: self.admin if uid == ADMIN else None
        self.functions.get_function_valves_by_id.side_effect = lambda fid: (
            {'target_model_id': MODELS[0]} if fid == 'employee_budget_service' else self.config)
        current = state(OTHER)
        self.states[OTHER] = replace(current, max_budget=Decimal(20), spend=Decimal('.3'),
            models=(current.models[0], replace(current.models[1], model='embedding-e', spend=Decimal('.1'))))

    async def test_service_footer_keeps_one_native_total_with_embedding_assignment_and_private_exclusion(self):
        self.service_footer()
        existing = copy.deepcopy(self.states)
        rendered = self.html(await self.open())
        self.assertIn('data-service-spend><span data-money="0.3"', rendered)
        self.assertIn('data-service-remaining><span data-money="19.7"', rendered)
        self.assertEqual(rendered.count('data-service-spend'), 1)
        for private in (OTHER, 'embedding-e', KEY, 'existing-gateway-secret'):
            self.assertNotIn(private, rendered)
        self.assertEqual(self.states, existing)
        self.client.read_service.assert_awaited_once_with(OTHER)
        self.assertEqual(set(uid for uid, _ in self.reads), {USER, USER2})
        self.assertEqual(self.writes, [])

    async def test_service_footer_requires_native_monthly_state_without_chat_target_membership(self):
        self.service_footer()
        self.states[OTHER] = replace(self.states[OTHER], budget_duration=None,
            models=(self.states[OTHER].models[1],))
        with self.assertRaisesRegex(contract.BudgetAdminError, 'unsupported_budget_period'):
            await self.open()
        self.client.read_service.assert_awaited_once_with(OTHER)
        self.assertEqual(self.writes, [])

    async def test_ocr_only_platform_payer_without_chat_pipe_allows_admin_open_and_apply(self):
        self.service_footer()
        self.functions.get_function_valves_by_id.side_effect = lambda fid: (
            self.config if fid == 'employee_budget_cost' else None)
        self.states[OTHER] = replace(self.states[OTHER], models=(self.states[OTHER].models[1],))
        platform = copy.deepcopy(self.states[OTHER])
        rendered = self.html(await self.open())
        self.assertIn('data-service-spend><span data-money="0.3"', rendered)
        result = await self.apply(AsyncMock(return_value=True))
        self.assertEqual(result[1]['status'], 'success')
        self.assertEqual(self.states[USER].max_budget, Decimal(20))
        self.assertEqual(self.states[OTHER], platform)
        self.assertTrue(self.writes)
        self.assertNotIn('employee_budget_service', [c.args[0]
            for c in self.functions.get_function_valves_by_id.await_args_list])

    async def test_service_read_cannot_hide_revoked_native_admin_authority(self):
        self.service_footer()
        async def revoked(uid):
            self.admin.role = 'user'
            return self.states[uid]
        self.client.read_service.side_effect = revoked
        with self.assertRaises(contract.BudgetAdminError):
            await self.open()
        self.assertEqual(self.writes, [])

    async def test_unmanaged_catalog_still_displays_historical_spend_without_model_access(self):
        self.connection.return_value = ("http://other.invalid/v1", "other-secret", {})
        rows = self.public_rows(await self.open())
        self.assertEqual(rows[0]["spend_usd"], "0.4")
        self.assertTrue(all(not model["allowed"] for row in rows for model in row["models"]))
        self.assertEqual(self.reads, [(USER, ()), (USER2, ())])

    async def test_old_plan_cannot_reach_confirmation_or_writes(self):
        plan = json.loads(self.plan())
        plan["schema"] = 1
        plan["changes"][0]["shares"] = {MODELS[0]: "75", MODELS[1]: "25"}
        self.parent["content"] = json.dumps(plan)
        confirm = AsyncMock(return_value=True)
        with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_plan"):
            await self.apply(confirm)
        confirm.assert_not_awaited()
        self.assertEqual(self.writes, [])
        self.assertEqual(self.reads, [])

    async def test_single_confirmation_prepares_selected_missing_models_and_preserves_budget(self):
        for user_id in (USER, USER2):
            self.states[user_id] = replace(self.states[user_id], models=(self.states[user_id].models[0],))
        before = copy.deepcopy(self.states)
        rows = self.public_rows(await self.open())
        self.assertTrue(all(row["needs_preparation"] for row in rows))
        self.parent["content"] = json.dumps({"schema": 2, "type": "employee_budget_prepare", "changes": [
            {"user_id": row["user_id"], "expected_revision": row["revision"]} for row in rows]})
        async def create(user_id, model, secret, *, before_write):
            await before_write()
            self.assertEqual(model, MODELS[1])
            created = replace(state(user_id).models[1], spend=Decimal(0))
            self.states[user_id] = replace(self.states[user_id], models=(*self.states[user_id].models, created))
            self.writes.append(("create", user_id, model))
            return created
        self.client.create_model_assignment = AsyncMock(side_effect=create)
        canceled = await self.apply(AsyncMock(return_value=False))
        self.assertEqual(canceled[1]["status"], "cancelled")
        self.assertEqual(self.states, before)
        confirmed = AsyncMock(return_value=True)
        result = await self.apply(confirmed)
        confirmed.assert_awaited_once()
        self.assertEqual(result[1]["status"], "success")
        self.assertEqual(set(self.writes), {("create", USER, MODELS[1]), ("create", USER2, MODELS[1])})
        self.assertTrue(all(row["ready"] and not row["needs_preparation"] for row in self.public_rows(result)))
        for user_id, previous in before.items():
            self.assertEqual(replace(self.states[user_id], models=previous.models), previous)
            self.assertEqual(self.states[user_id].models[0], previous.models[0])
            self.assertIsNone(self.states[user_id].models[1].max_budget)

    async def test_preparation_rejects_acl_change_after_confirmation(self):
        self.states[USER] = replace(self.states[USER], models=(self.states[USER].models[0],))
        row = next(row for row in self.public_rows(await self.open()) if row["user_id"] == USER)
        self.parent["content"] = json.dumps({"schema": 2, "type": "employee_budget_prepare", "changes": [
            {"user_id": USER, "expected_revision": row["revision"]}]})
        self.client.create_model_assignment = AsyncMock()
        async def revoke(_):
            self.denied.add((USER, MODELS[1]))
            return True
        result = await self.apply(revoke)
        self.assertEqual(result[1]["status"], "partial_or_failed")
        self.client.create_model_assignment.assert_not_awaited()

    async def test_preparation_rechecks_revision_at_native_write_boundary(self):
        self.states[USER] = replace(self.states[USER], models=(self.states[USER].models[0],))
        row = next(row for row in self.public_rows(await self.open()) if row["user_id"] == USER)
        self.parent["content"] = json.dumps({"schema": 2, "type": "employee_budget_prepare", "changes": [
            {"user_id": USER, "expected_revision": row["revision"]}]})
        async def concurrent_cap(user_id, model, secret, *, before_write):
            self.states[user_id] = replace(self.states[user_id], max_budget=Decimal(23))
            await before_write()
            self.writes.append(("create", user_id, model))
        self.client.create_model_assignment = AsyncMock(side_effect=concurrent_cap)
        result = await self.apply(AsyncMock(return_value=True))
        self.assertEqual(result[1]["status"], "partial_or_failed")
        self.assertIn("stale_snapshot", self.html(result))
        self.assertEqual(self.writes, [])
        self.assertEqual(self.states[USER].max_budget, Decimal(23))


if __name__ == "__main__":
    unittest.main()
