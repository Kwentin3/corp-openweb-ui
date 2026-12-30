"""Real Event/FastAPI/projection; native auth, DB and ledger IO leaves are doubled.

These component/API checks do not qualify native JWT authentication, ledger
persistence, ordinary-user browser use or deployment.
"""
from __future__ import annotations

import asyncio
import copy
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock
from uuid import NAMESPACE_URL, uuid5

import httpx
import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.routing import APIRoute
from starlette.responses import PlainTextResponse
from starlette.routing import Mount


BUDGETS = Path(__file__).resolve().parents[1]
ACTOR, OTHER, ADMIN = (str(uuid5(NAMESPACE_URL, label)) for label in
                       ("monthly-actor", "monthly-other", "monthly-admin"))
FUNCTION_ID = "employee_budget_monthly_view"
KEY = "sk-synthetic-monthly-server-management-key"
BASE_URL = "http://synthetic-ledger.invalid"
RESET = "2099-01-01T00:00:00Z"


def load(monkeypatch, name, filename):
    spec = importlib.util.spec_from_file_location(name, BUDGETS / filename)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def native(monkeypatch):
    def module(name, **values):
        result = ModuleType(name)
        result.__dict__.update(values)
        monkeypatch.setitem(sys.modules, name, result)
        return result

    contract = load(monkeypatch, "employee_budget_admin_contract", "admin_contract.py")
    policy = load(monkeypatch, "employee_budget_admin_policy", "admin_policy.py")
    load(monkeypatch, "employee_budget_webui_model_binding", "webui_model_binding.py")
    owner = load(monkeypatch, "monthly_view_under_test", "monthly_view.py")
    users = {uid: SimpleNamespace(id=uid, role=role, name=name, email=name + "@synthetic.invalid",
             info={"department": "R&D", "private_configuration": "must-not-disclose"}) for uid, role, name in
             ((ACTOR, "user", "employee"), (OTHER, "user", "other"), (ADMIN, "admin", "admin"))}
    get_user = AsyncMock(side_effect=lambda uid: copy.deepcopy(users.get(uid)))
    model = contract.ModelBudget("native-a", "a" * 64, "private-native-key-alias", None,
                                 Decimal("3"), "1mo", RESET, False)
    states = {uid: contract.EmployeeBudget(uid, Decimal("10"), Decimal("3"), "1mo", RESET, (model,))
              for uid in users}
    observations = {uid: {} for uid in users}
    read_employee = AsyncMock(side_effect=lambda uid, models: copy.deepcopy(states[uid]))
    read_user_budget = AsyncMock(side_effect=lambda uid: replace(copy.deepcopy(states[uid]), models=()))
    read_unknown = AsyncMock(side_effect=lambda session, **kw: {uid: observations[uid] for uid in kw["states"]})
    created_clients = []
    class Reader:
        def __init__(self, session, url, key):
            created_clients.append((session, url, key))
        async def read_employee(self, uid, models):
            return await read_employee(uid, models)
        async def read_user_budget(self, uid):
            return await read_user_budget(uid)

    session = object()
    get_session = AsyncMock(return_value=session)
    function = SimpleNamespace(id=FUNCTION_ID, type="event", is_active=True)
    common = {"ledger_base_url": BASE_URL, "ledger_admin_key": KEY,
              "private_connection_setting": "must-not-disclose"}
    get_valves = AsyncMock(return_value=common)
    event = owner.Event()
    cached = AsyncMock(return_value=(event, None, None))
    async def verified(request: Request):
        uid = request.headers.get("Authorization", "").removeprefix("Bearer ")
        user = copy.deepcopy(users.get(uid))
        if user is None or user.role not in {"user", "admin"}:
            raise HTTPException(401, "Not authenticated")
        return user

    module("employee_budget_admin_client", BudgetAdminClient=Reader)
    module("employee_budget_cost_readback", read_unknown_presence=read_unknown)
    module("open_webui.env", VERSION="0.12.2")
    module("open_webui.models.users", Users=SimpleNamespace(get_user_by_id=get_user))
    module("open_webui.models.models", Models=SimpleNamespace(get_model_by_id=AsyncMock(return_value=None)))
    module("open_webui.routers.openai", get_openai_connection=AsyncMock(
        return_value=(BASE_URL + "/v1", "private-gateway-key", {})))
    module("open_webui.utils.model_ids", strip_provider_model_prefix=lambda model, prefix: model)
    check_access = AsyncMock()
    get_catalog = AsyncMock(side_effect=lambda request, user=None: list(request.app.state.MODELS.values()))
    module("open_webui.utils.models", check_model_access=check_access, get_all_models=get_catalog)
    module("open_webui.models.functions", Functions=SimpleNamespace(
        get_function_by_id=AsyncMock(return_value=function), get_function_valves_by_id=get_valves))
    module("open_webui.utils.auth", get_verified_user=verified)
    module("open_webui.utils.plugin", get_function_module_from_cache=cached)
    module("open_webui.utils.session_pool", get_session=get_session)
    app = FastAPI()
    app.state.MODELS = {"native-a": {"id": "native-a", "name": "Model A", "owned_by": "openai"}}
    app.state.OPENAI_MODELS = {"native-a": {"urlIdx": 0}}
    async def spa(scope, receive, send):
        await PlainTextResponse("spa", status_code=404)(scope, receive, send)
    app.mount("/", spa)
    asyncio.run(event.event({}, __event_name__="system.startup.completed", __id__=FUNCTION_ID, __app__=app))
    async def request(*, uid=ACTOR, target=None, method="GET", json=None):
        headers = {"Authorization": "Bearer " + uid} if uid is not None else {}
        params = {} if target is None else {"user_id": target}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://monthly.invalid") as client:
            return await client.request(method, owner.ROUTE_PATH, headers=headers, params=params, json=json)
    return SimpleNamespace(owner=owner, event=event, app=app, request=request, users=users, states=states,
        observations=observations, read_employee=read_employee, read_user_budget=read_user_budget,
        read_unknown=read_unknown, get_user=get_user,
        check_access=check_access, get_catalog=get_catalog, direct_request=SimpleNamespace(app=app),
        get_valves=get_valves, function=function, cached=cached, created_clients=created_clients,
        session=session, policy=policy, contract=contract, get_session=get_session)


def test_authenticated_self_uses_selected_native_counter_and_private_server_credentials(native):
    response = asyncio.run(native.request())
    assert response.status_code == 200, response.text
    data = response.json()
    assert (data["user_id"], data["budget_usd"], data["spend_usd"], data["remaining_usd"]) == (ACTOR, "10", "3", "7")
    assert data["budget_duration"] == "1mo" and data["budget_reset_at"] == RESET
    assert data["models"][0]["budget_duration"] == "1mo"
    assert data["models"][0]["budget_reset_at"] == RESET
    assert "remaining_usd" not in data["models"][0]
    assert data["models"][0]["blocked"] is False
    assert "expense_status" not in data
    assert data["expense_observation_scope"] == "native_budget_counters"
    assert datetime.fromisoformat(data["as_of"]).utcoffset().total_seconds() == 0
    assert response.headers["Cache-Control"] == "no-store"
    native.read_employee.assert_awaited_once_with(ACTOR, ("native-a",))
    assert native.created_clients == [(native.session, BASE_URL, KEY)]
    native.get_valves.assert_awaited_once_with("employee_budget_cost")
    native.read_unknown.assert_not_awaited()
    for private in (BASE_URL, KEY, "a" * 64, "private-native-key-alias", "must-not-disclose"):
        assert private not in response.text


def test_public_monthly_read_reuses_projection_and_rechecks_native_actor(native):
    actor = copy.deepcopy(native.users[ACTOR])
    response = asyncio.run(native.event.read_monthly(native.direct_request, actor, None))
    assert json.loads(response.body)["user_id"] == ACTOR
    native.read_employee.assert_awaited_once_with(ACTOR, ("native-a",))
    native.users[ACTOR].role = "pending"
    native.read_employee.reset_mock()
    with pytest.raises(HTTPException) as denied:
        asyncio.run(native.event.read_monthly(native.direct_request, actor, None))
    assert denied.value.status_code == 403
    native.read_employee.assert_not_awaited()


def test_last_model_revocation_preserves_monthly_total_and_history(native):
    native.check_access.side_effect = Exception("Model not found")
    state = native.states[ACTOR]
    native.states[ACTOR] = replace(state, max_budget=Decimal("20"), spend=Decimal("12"),
        models=(replace(state.models[0], spend=Decimal("12"), allowed=False),))
    response = asyncio.run(native.request())
    assert response.status_code == 200
    data = response.json()
    assert (data["budget_usd"], data["spend_usd"], data["remaining_usd"]) == ("20", "12", "8")
    assert [(model["id"], model["spend_usd"], model["allowed"]) for model in data["models"]] == [
        ("native-a", "12", False)]
    assert data["ready"] is False and data["code"] == "no_allowed_models"
    assert {"cap_usd", "share_percent", "remaining_usd"}.isdisjoint(data["models"][0])
    native.read_employee.assert_awaited_once_with(ACTOR, ())
    native.states[ACTOR] = replace(native.states[ACTOR], models=(replace(native.states[ACTOR].models[0], allowed=True),))
    native.check_access.side_effect = None
    granted = asyncio.run(native.request()).json()
    assert granted["ready"] is True and granted["code"] is None
    assert (granted["spend_usd"], granted["remaining_usd"]) == ("12", "8")
    assert granted["models"][0]["spend_usd"] == "12" and granted["models"][0]["budget_reset_at"] == RESET


def test_revoked_model_with_unknown_period_preserves_monthly_total_and_history(native):
    native.check_access.side_effect = Exception("Model not found")
    state = native.states[ACTOR]
    native.states[ACTOR] = replace(state, max_budget=Decimal("20"), spend=Decimal("12"),
        models=(replace(state.models[0], spend=Decimal("12"), allowed=False, budget_reset_at=None),))
    response = asyncio.run(native.request())
    assert response.status_code == 200
    data = response.json()
    assert (data["budget_usd"], data["spend_usd"], data["remaining_usd"]) == ("20", "12", "8")
    assert data["ready"] is False and data["code"] == "no_allowed_models"
    assert data["models"][0]["spend_usd"] == "12" and data["models"][0]["period_known"] is False
    assert data["models"][0]["budget_reset_at"] is None


def test_catalog_acl_transport_error_does_not_become_empty_history(native):
    native.check_access.side_effect = RuntimeError("private native database error")
    response = asyncio.run(native.request())
    assert response.status_code == 503
    assert response.json() == {"detail": native.owner.UNAVAILABLE}
    native.read_employee.assert_not_awaited()


def test_scalar_monthly_read_uses_native_user_only_when_catalog_is_unavailable(native):
    native.get_catalog.side_effect = RuntimeError("native catalog unavailable")
    response = asyncio.run(native.event.read_monthly(native.direct_request, native.users[ACTOR],
                                                     include_models=False))
    data = json.loads(response.body)
    assert (data["budget_usd"], data["spend_usd"], data["remaining_usd"]) == ("10", "3", "7")
    assert data["models"] is None and data["ready"] is None and data["needs_preparation"] is None
    assert response.headers["Cache-Control"] == "no-store"
    native.read_user_budget.assert_awaited_once_with(ACTOR)
    native.read_employee.assert_not_awaited()
    native.get_catalog.assert_not_awaited()
    native.check_access.assert_not_awaited()
    assert [call.args[0] for call in native.get_user.await_args_list] == [ACTOR, ACTOR]


@pytest.mark.parametrize("defect", ["role", "foreign_state", "period"])
def test_scalar_monthly_read_requires_verified_role_and_native_user_period(native, defect):
    def read(uid):
        state = native.states[uid]
        if defect == "role":
            native.users[ACTOR].role = "admin"
        elif defect == "foreign_state":
            state = replace(state, user_id=OTHER)
        else:
            state = replace(state, budget_reset_at=None)
        return replace(state, models=())
    native.read_user_budget.side_effect = read
    with pytest.raises((HTTPException, native.contract.BudgetAdminError)):
        asyncio.run(native.event.read_monthly(native.direct_request, native.users[ACTOR], include_models=False))
    native.read_user_budget.assert_awaited_once_with(ACTOR)


def test_scalar_monthly_foreign_target_denied_before_native_read(native):
    with pytest.raises(HTTPException) as denied:
        asyncio.run(native.event.read_monthly(native.direct_request, native.users[ACTOR], OTHER, include_models=False))
    assert denied.value.status_code == 403
    native.read_user_budget.assert_not_awaited()


def test_catalog_resolves_native_base_model_independently_of_current_inference(native):
    native.app.state.MODELS = {
        "custom-a": {"id": "custom-a", "name": "Custom A", "owned_by": "openai"},
    }
    models = sys.modules["open_webui.models.models"].Models
    models.get_model_by_id.return_value = SimpleNamespace(base_model_id="native-a")
    native.direct_request.base_model_id = "unrelated-current-inference"
    response = asyncio.run(native.event.read_monthly(native.direct_request, native.users[ACTOR]))
    data = json.loads(response.body)
    assert data["models"][0]["id"] == "native-a"
    assert data["models"][0]["label"] == "Custom A"
    native.read_employee.assert_awaited_once_with(ACTOR, ("native-a",))
    assert native.check_access.await_args.args[1]["id"] == "custom-a"


def test_monthly_cold_registry_uses_native_owner_result(native):
    native.app.state.MODELS = {}
    native.app.state.OPENAI_MODELS = {}
    native.get_catalog.return_value = [{"id": "native-a", "name": "Live A", "owned_by": "openai"}]
    native.get_catalog.side_effect = None
    async def restore_connections(request, user=None):
        request.app.state.OPENAI_MODELS = {"native-a": {"urlIdx": 0}}
        return {"data": [{"id": "native-a"}]}
    native_router = sys.modules["open_webui.routers.openai"]
    native_router.get_all_models = AsyncMock(side_effect=restore_connections)
    response = asyncio.run(native.request())
    assert response.status_code == 200
    assert response.json()["models"][0]["label"] == "Live A"
    native.read_employee.assert_awaited_once_with(ACTOR, ("native-a",))
    assert native.get_catalog.await_args.kwargs["user"].id == ACTOR
    assert native_router.get_all_models.await_args.kwargs["user"].id == ACTOR


def test_native_catalog_empty_result_does_not_reuse_stale_registry(native):
    native.get_catalog.side_effect = None
    native.get_catalog.return_value = []
    state = native.states[ACTOR]
    native.states[ACTOR] = replace(state, models=(replace(state.models[0], allowed=False),))
    response = asyncio.run(native.request())
    assert response.status_code == 200
    assert response.json()["models"][0]["allowed"] is False
    assert response.json()["spend_usd"] == "3"
    native.read_employee.assert_awaited_once_with(ACTOR, ())


@pytest.mark.parametrize("uid", [None, "pending"])
def test_anonymous_and_unverified_callers_cannot_read(native, uid):
    if uid == "pending":
        native.users[ACTOR].role = "pending"
        uid = ACTOR
    response = asyncio.run(native.request(uid=uid))
    assert response.status_code == 401
    native.read_employee.assert_not_awaited()
    native.get_valves.assert_not_awaited()


def test_employee_foreign_target_is_denied_before_backend_or_foreign_user_read(native):
    response = asyncio.run(native.request(target=OTHER, json={"role": "admin", "id": ADMIN}))
    assert response.status_code == 403
    assert response.json() == {"detail": native.owner.DENIED}
    native.read_employee.assert_not_awaited()
    native.get_valves.assert_not_awaited()
    assert [call.args[0] for call in native.get_user.await_args_list] == [ACTOR]


def test_admin_selected_target_uses_only_that_employee(native):
    response = asyncio.run(native.request(uid=ADMIN, target=OTHER))
    assert response.status_code == 200
    assert response.json()["user_id"] == OTHER
    assert response.json()["email"] == native.users[OTHER].email
    native.read_employee.assert_awaited_once_with(OTHER, ("native-a",))
    native.read_unknown.assert_not_awaited()


@pytest.mark.parametrize("change", ["admin_demoted", "actor_disabled", "target_deleted"])
def test_fresh_role_and_target_are_rechecked_before_disclosure(native, change):
    def budget(uid, models):
        if change == "admin_demoted":native.users[ADMIN].role = "user"
        elif change == "actor_disabled":native.users[ADMIN].role = "pending"
        else:native.users.pop(OTHER)
        return copy.deepcopy(native.states[uid])
    native.read_employee.side_effect = budget
    response = asyncio.run(native.request(uid=ADMIN, target=OTHER))
    assert response.status_code == 403
    assert response.json() == {"detail": native.owner.DENIED}
    assert "budget_usd" not in response.text


@pytest.mark.parametrize("cap,spend,remaining", [(Decimal("0"), Decimal("0"), "0"),
    (Decimal("0"), Decimal("3"), "-3"), (None, Decimal("3"), None)])
def test_zero_over_budget_and_nullable_caps_are_native_projections(native, cap, spend, remaining):
    state = native.states[ACTOR]
    model = replace(state.models[0], max_budget=cap, spend=spend, blocked=None)
    native.states[ACTOR] = replace(state, max_budget=cap, spend=spend, models=(model,))
    response = asyncio.run(native.request())
    assert response.status_code == 200
    data = response.json()
    assert data["remaining_usd"] == remaining
    assert "remaining_usd" not in data["models"][0]
    assert data["models"][0]["blocked"] is None


@pytest.mark.parametrize("confirmed,blocked", [(True, False), (False, True)])
def test_native_budget_counters_do_not_require_historical_guard_observation(native, confirmed, blocked):
    state = native.states[ACTOR]
    native.states[ACTOR] = replace(state, models=(replace(state.models[0], blocked=blocked),))
    native.observations[ACTOR] = {"native-a": {"unknown_confirmed": confirmed, "as_of": "2026-11-10T00:00:00+00:00"}}
    response = asyncio.run(native.request())
    assert response.status_code == 200
    data = response.json()
    assert "expense_status" not in data and "expense_status" not in data["models"][0]
    assert data["models"][0]["blocked"] is blocked
    assert (data["spend_usd"], data["remaining_usd"]) == ("3", "7")
    assert data["expense_observation_scope"] == "native_budget_counters"
    native.read_unknown.assert_not_awaited()


@pytest.mark.parametrize("defect", ["missing_state", "native_http_error", "period", "foreign_state"])
def test_native_read_errors_never_become_zero_or_expose_private_errors(native, defect):
    if defect == "missing_state":native.read_employee.side_effect = native.contract.BudgetAdminError("native_http_404")
    elif defect == "native_http_error":native.read_employee.side_effect = HTTPException(502, KEY + BASE_URL)
    elif defect == "period":native.states[ACTOR] = replace(native.states[ACTOR], budget_duration="1d")
    else:native.states[ACTOR] = replace(native.states[ACTOR], user_id=OTHER)
    response = asyncio.run(native.request())
    assert response.status_code == 503
    assert response.json() == {"detail": native.owner.UNAVAILABLE}
    assert KEY not in response.text and BASE_URL not in response.text
    assert "budget_usd" not in response.text


def test_only_get_is_a_budget_read_and_inactive_function_fails_closed(native):
    response = asyncio.run(native.request(method="POST", json={"budget_usd": "999"}))
    assert response.status_code in (404, 405)
    native.read_employee.assert_not_awaited()
    native.function.is_active = False
    response = asyncio.run(native.request())
    assert response.status_code == 503
    native.read_employee.assert_not_awaited()
    native.cached.assert_not_awaited()


@pytest.mark.parametrize(("version", "enable_name", "disable_name"), [
    ("0.12.2", "function.enable_started", "function.disable_started"),
    ("0.14.0", "function.enabling", "function.disabling"),
])
def test_event_route_lifecycle_collision_and_native_cache_reload(native, version, enable_name, disable_name):
    sys.modules["open_webui.env"].VERSION = version
    path = native.owner.ROUTE_PATH
    routes = lambda: [route for route in native.app.router.routes if getattr(route, "path", None) == path]
    assert len(routes()) == 1
    assert native.app.router.routes.index(routes()[0]) < next(i for i, r in enumerate(native.app.router.routes) if isinstance(r, Mount) and r.path == "")
    asyncio.run(native.event.event({}, __event_name__="system.startup.completed", __id__=FUNCTION_ID, __app__=native.app))
    assert len(routes()) == 1
    class Reloaded(native.owner.Event):
        async def read_monthly(self, *args):
            result = await super().read_monthly(*args)
            result.headers["X-Selected-Function"] = "current-cache"
            return result
    native.cached.return_value = (Reloaded(), None, None)
    response = asyncio.run(native.request())
    assert response.status_code == 200 and response.headers["X-Selected-Function"] == "current-cache"
    asyncio.run(native.event.event({"subject": {"type": "function", "id": FUNCTION_ID}},
        __event_name__=disable_name, __id__=FUNCTION_ID, __app__=native.app))
    assert routes() == []
    asyncio.run(native.event.event({"subject": {"type": "function", "id": FUNCTION_ID}},
        __event_name__=enable_name, __id__=FUNCTION_ID, __app__=native.app))
    assert len(routes()) == 1
    asyncio.run(native.event.event({"subject": {"type": "function", "id": FUNCTION_ID}},
        __event_name__=disable_name, __id__=FUNCTION_ID, __app__=native.app))
    assert routes() == []
    async def claimed():return None
    native.app.router.routes.insert(0, APIRoute(path, claimed, methods=["GET"], name="other-owner"))
    with pytest.raises(RuntimeError, match="already claimed"):
        asyncio.run(native.event.event({}, __event_name__="system.startup.completed", __id__=FUNCTION_ID, __app__=native.app))
