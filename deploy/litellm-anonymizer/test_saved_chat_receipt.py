"""Pinned native main -> OpenAI HTTP -> gateway -> receipt -> SQLite proof.

Execute inside the isolated OpenWebUI image with --output and --gateway.
This is API/runtime qualification; browser, paid provider and financial E2E
acceptance remain separate. No production DB or credential is read.
"""
from __future__ import annotations

import argparse
import asyncio
import copy
from contextlib import asynccontextmanager
import hashlib
import json
import os
import re
from pathlib import Path
import sqlite3
import sys
import tempfile
from unittest.mock import patch
from uuid import uuid4

from saved_chat_receipt_fixture import ARTIFACT_TEXT, COMPANY, MODELS, OPAQUE, PERSON, PERSON_DATV, SECRET, SERVICE_PAYER, TOOL_NAME, USER
from saved_chat_receipt_fixture import CATALOG_ADMIN, catalog_provider_wire, load_catalog_fixture

TOOL_ID = "receipt_native_artifact"
FILTER_ID = "employee_budget_cost"
TOOL_SOURCE = '''
from pathlib import Path
import os
class Tools:
    async def receipt_artifact(self, __metadata__: dict = None) -> str:
        """Write the fixed harmless artifact for the isolated receipt proof."""
        import json
        from open_webui.models.chats import Chats
        from employee_budget_provenance import execution_arguments_digest
        message = await Chats.get_message_by_id_and_message_id(__metadata__["chat_id"], __metadata__["message_id"])
        receipts = (message.get("meta") or {}).get("owui_anonymizer", [])
        assert any((receipt.get("protocol_calls") or {}).get("call_saved_623", {}).get("arguments_sha256") == execution_arguments_digest({}) for receipt in receipts), "Final protocol arguments not committed before native tool dispatch"
        (Path(os.environ["RECEIPT_PROOF_OUTPUT"]) / "before-native-tool.json").write_text(json.dumps(message), encoding="utf-8")
        path = Path(os.environ["RECEIPT_PROOF_OUTPUT"]) / "accepted-artifact.txt"
        with path.open("a", encoding="utf-8") as stream:
            stream.write("Accepted native artifact 623630.\\n")
        return "Accepted native artifact 623630."
'''


def identifier():
    return str(uuid4())


def catalog_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from catalog_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from catalog_strings(item)


def catalog_objects(value):
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from catalog_objects(item)
    elif isinstance(value, list):
        for item in value:
            yield from catalog_objects(item)


def catalog_contains_tool_text(value, text):
    if any(text in part for part in catalog_strings(value)):
        return True
    try:
        decoded = json.loads(text)
    except (TypeError, ValueError):
        return False
    return isinstance(decoded, (dict, list)) and decoded in list(catalog_objects(value))


def catalog_function_schemas(tools):
    """CC -> Responses wrapper change is native; schema content is not dropped."""
    return {item.get("function", item)["name"]: {"strict": False, **{key: value for key, value in item.get("function", item).items()
            if key in ("name", "description", "parameters", "strict")}}
            for item in tools or [] if item.get("type", "function") == "function"}


def catalog_wire_schemas(body, wire):
    if wire == "gemini":
        tools = [item for group in body.get("tools", [])
                 for item in group.get("functionDeclarations", group.get("function_declarations", []))]
    elif wire == "anthropic":
        tools = [{"name": item["name"], "description": item.get("description", ""),
                  "parameters": item["input_schema"]} for item in body.get("tools", [])]
    else:
        tools = list(catalog_function_schemas(body.get("tools")).values())
    def normalize(value, schema=False, id_is_annotation=False):
        if not isinstance(value, dict):
            return value
        result = {}
        object_schema = schema and str(value.get("type", "")).lower() == "object"
        for key, child in value.items():
            # A fully expanded parameter schema has no URI resolution left.
            # Keep IDs whenever references/anchors remain anywhere in it.
            if schema and key == "$id" and id_is_annotation:
                continue
            # These absent object-schema fields have the same JSON Schema
            # meaning. Never remove constraints such as const/enum or false.
            if object_schema and ((key == "additionalProperties" and child is True)
                    or (key == "properties" and child == {}) or (key == "required" and child == [])):
                continue
            if schema and key == "type" and isinstance(child, str):
                result[key] = child.lower()
            elif schema and key in ("properties", "$defs", "definitions", "patternProperties") and isinstance(child, dict):
                result[key] = {name: normalize(item, True, id_is_annotation) for name, item in child.items()}
            elif schema and key in ("anyOf", "oneOf", "allOf", "prefixItems") and isinstance(child, list):
                result[key] = [normalize(item, True, id_is_annotation) for item in child]
            elif key == "parameters":
                resolved = not any({"$ref", "$dynamicRef", "$recursiveRef", "$anchor", "$dynamicAnchor", "$recursiveAnchor"}
                    & item.keys() for item in catalog_objects(child))
                result[key] = normalize(child, True, resolved)
            elif schema and key in ("items", "additionalProperties", "not"):
                result[key] = normalize(child, True, id_is_annotation)
            else:
                result[key] = child
        # A string const and its singleton enum impose the same constraint.
        # Preserve conflicting enums and every other validation/annotation.
        if schema and result.get("type") == "string" and isinstance(result.get("const"), str):
            literal = result["const"]
            if "enum" not in result or result["enum"] == [literal]:
                result["enum"] = [literal]
                del result["const"]
        # Native Gemini represents the explicit null alternative as nullable,
        # moving identical outer annotations into the non-null branch. Apply
        # this only to the observed wrapper; literal defaults are never walked.
        if schema and set(result) <= {"anyOf", "title", "description"}:
            alternatives = result.get("anyOf")
            if isinstance(alternatives, list):
                nonnull = [item for item in alternatives if item != {"type": "null"}]
                null_pair = len(alternatives) == 2 and len(nonnull) == 1
                nullable_single = (len(alternatives) == 1 and isinstance(alternatives[0], dict)
                                   and alternatives[0].get("nullable") is True)
                if (null_pair or nullable_single) and isinstance(nonnull[0], dict):
                    branch = nonnull[0]
                    annotations = {key: result[key] for key in ("title", "description") if key in result}
                    if all(key not in branch or branch[key] == value for key, value in annotations.items()):
                        return {**branch, **annotations, "nullable": True}
        return result
    # Provider wrappers omit OpenAI strict; property names (including strict)
    # and real schema constraints remain intact. Gemini type case is native.
    return {item["name"]: normalize({key: item[key] for key in ("name", "description", "parameters") if key in item})
            for item in tools}


def test_catalog_nullable_schema_comparison():
    def normalized(schema):
        return catalog_wire_schemas({"tools": [{"function": {
            "name": "nullable_contrast", "parameters": schema}}]}, "openai")

    source = {"anyOf": [{"type": "string", "enum": ["only"]}, {"type": "null"}],
              "title": "Intent", "description": "Preserve this complete description."}
    native = {"anyOf": [{"type": "STRING", "enum": ["only"], "nullable": True,
                        "title": "Intent", "description": source["description"]}]}
    assert normalized(source) == normalized(native)
    assert normalized(source) == normalized(native["anyOf"][0])
    conflicting = copy.deepcopy(source)
    conflicting["anyOf"][0]["description"] = "Different branch description."
    assert normalized(conflicting) != normalized(native)
    missing = copy.deepcopy(native)
    missing["anyOf"][0].pop("description")
    assert normalized(source) != normalized(missing)
    old = {"anyOf": [{"type": "string", "const": "only"}, {"type": "null"}]}
    dropped = {"anyOf": [{"type": "STRING", "nullable": True}]}
    assert normalized(old) != normalized(dropped)
    # A default is literal application data, even when it resembles a schema.
    literal_source = {"type": "object", "default": source}
    literal_native = {"type": "object", "default": native}
    assert normalized(literal_source) != normalized(literal_native)


def test_responses_fixture_function_events_use_completed_output_index():
    from types import SimpleNamespace
    from saved_chat_receipt_fixture import Boundary

    for catalog in (None, {"provider_call_cap": 1}):
        boundary = object.__new__(Boundary)
        boundary.server = SimpleNamespace(catalog=catalog, recovery=False, requests=[])
        boundary.sse = lambda events: events
        events = boundary.send_responses({"model": "fixture-responses", "stream": True},
            "Ready", ("search_web", {"query": "public source"}))
        output = events[-1]["response"]["output"]
        call_index = next(index for index, item in enumerate(output) if item["type"] == "function_call")
        call = output[call_index]
        call_events = [event for event in events if event.get("item_id") == call["id"]
            or event.get("item", {}).get("id") == call["id"]]
        assert {event["type"] for event in call_events} == {
            "response.output_item.added", "response.function_call_arguments.delta",
            "response.function_call_arguments.done", "response.output_item.done"}
        assert all(event["output_index"] == call_index for event in call_events)
        assert next(event["arguments"] for event in call_events
            if event["type"] == "response.function_call_arguments.done") == call["arguments"]
        assert next(event["item"] for event in call_events
            if event["type"] == "response.output_item.done") == call


def test_api_fixed_leaf_uses_conversation_tail_without_dropping_instructions():
    """Only the external model leaf is fixed; native trailing system rules remain."""
    import io
    from types import SimpleNamespace
    from saved_chat_receipt_fixture import Boundary
    marker = "[[PER:B:AAAAAAAAAAAAA]]"
    result = json.dumps({"result": marker + ' "quoted" \\folder\nline', "count": 623, "ok": True})
    for responses in (False, True):
        for newer_user in (False, True):
            with tempfile.TemporaryDirectory() as temporary:
                messages = ([{"type": "function_call_output", "call_id": "returned-call", "output": result}]
                            if responses else [{"role": "tool", "tool_call_id": "returned-call", "content": result}])
                if newer_user:
                    messages.append({"role": "user", "content": "A newer request " + marker})
                messages.append({"role": "system", "content": "Keep every privacy rule and source instruction."})
                payload = {"model": "gpt-6-luna" if responses else "deepseek-flash",
                    "input" if responses else "messages": messages,
                    "tools": [{"type": "function", "function": {"name": "api_command"}}], "stream": False}
                raw = json.dumps(payload).encode()
                boundary = object.__new__(Boundary)
                boundary.path = "/v1/responses" if responses else "/v1/chat/completions"
                boundary.headers = {"Content-Length": str(len(raw))}
                boundary.rfile = io.BytesIO(raw)
                boundary.server = SimpleNamespace(catalog={"provider_call_cap": 1}, native_child=None,
                    recovery=False, requests=[], evidence=Path(temporary) / "requests.json",
                    protection_observations=[{"scope": {"category": "api", "operations": {
                        "api_command": {"operation": "client_return"}}}}])
                served = []
                boundary.send_json = lambda value, status=200: served.append((status, value))
                boundary.do_POST()
                status, reply = served[0]
                assert status == 200 and boundary.server.requests[0]["body"] == payload
                if responses:
                    output = reply["output"]
                    text = next(item["content"][0]["text"] for item in output if item["type"] == "message")
                    has_call = any(item["type"] == "function_call" for item in output)
                else:
                    message = reply["choices"][0]["message"]
                    text, has_call = message["content"], bool(message.get("tool_calls"))
                assert has_call == newer_user
                if not newer_user:
                    assert text == result and json.loads(text)["count"] == 623


def api_caller_response(public, stream):
    """Decode the actual caller transport; retain native Responses output whole."""
    if not stream:
        response = json.loads(public)
        return {"id": response["id"], "message": copy.deepcopy(response["choices"][0]["message"])}
    lines = [line[5:].strip() for line in public.splitlines() if line.startswith("data:")]
    assert lines and lines[-1] == "[DONE]"
    packets = [json.loads(line) for line in lines if line != "[DONE]"]
    completed = [packet["response"] for packet in packets if packet.get("type") == "response.completed"]
    if completed:
        assert len(completed) == 1 and completed[0]["status"] == "completed"
        return {"id": completed[0]["id"],
                "message": {"role": "assistant", "output": copy.deepcopy(completed[0]["output"])}}
    message, calls = {"role": "assistant", "content": ""}, {}
    for packet in packets:
        for choice in packet.get("choices", []):
            delta = choice.get("delta", {})
            message["content"] += delta.get("content") or ""
            for item in delta.get("tool_calls", []):
                call = calls.setdefault(item["index"], {"type": "function", "function": {"name": "", "arguments": ""}})
                if item.get("id"):
                    assert "id" not in call or call["id"] == item["id"]
                    call["id"] = item["id"]
                for key in ("name", "arguments"):
                    call["function"][key] += item.get("function", {}).get(key) or ""
    if calls:
        message["tool_calls"] = [calls[index] for index in sorted(calls)]
    return {"id": packets[0]["id"], "message": message}


def api_caller_continuation(body, response, *, model=None):
    """Caller supplies its original history and the result of its returned tool."""
    assistant = response["message"]
    calls = assistant.get("tool_calls")
    if calls is None:
        calls = [{"id": item["call_id"], "type": "function", "function": {
            "name": item["name"], "arguments": item["arguments"]}}
            for item in assistant.get("output", []) if item.get("type") == "function_call"]
    assert len(calls) == 1 and calls[0]["function"]["name"] == "api_command"
    result = {"result": json.loads(calls[0]["function"]["arguments"])["command"], "count": 623, "ok": True}
    request = copy.deepcopy(body)
    request["model"] = model or body["model"]
    request["messages"] += [copy.deepcopy(assistant), {"role": "tool",
        "tool_call_id": calls[0]["id"], "content": json.dumps(result, ensure_ascii=False)}]
    return request, result


async def create_catalog_actor(*, actor_id, email, password, name, role):
    """Native Auths actor; only the fixture UUID allocation is deterministic."""
    from types import SimpleNamespace
    from uuid import UUID
    from open_webui.models import auths
    from open_webui.models.auths import Auths
    from open_webui.utils.auth import get_password_hash
    password_hash = await get_password_hash(password)
    original_uuid = auths.uuid
    first = iter([UUID(actor_id)])
    with patch.object(auths, "uuid", SimpleNamespace(uuid4=lambda: next(first, None) or original_uuid.uuid4())):
        actor = await Auths.insert_new_auth(email, password_hash, name, role=role)
    if actor is None or actor.id != actor_id or actor.role != role:
        raise AssertionError("Native Auths did not commit the declared fixture actor")
    return actor


async def seed_native_catalog(*, fixture, actors, budget_source, gateway,
        function_sources=None, function_valves=None, tool_valves=None, tool_server_connections=None):
    """Seed the existing native DB owners, preserving full rows and native ACL.

    actors contains genuine employee/admin UserModels created by native Auths.
    function_sources maps existing Function IDs to reviewed source Paths;
    function_valves supplies explicit isolated engineering overrides.
    Tool valves retain configured native defaults; the unselected publication
    HTTP leaf is fixed locally, and tool_valves can supply explicit IO overrides.
    An explicit tool_server_connections list preserves its URL/auth/schema;
    otherwise catalog uses its fixed HTTP leaf. Returns Config input only.
    This function never assigns MODELS/OPENAI_MODELS or resolves a model.
    """
    from open_webui.models.config import Config
    from open_webui.models.functions import Functions, FunctionForm, FunctionMeta
    from open_webui.models.models import Models, ModelForm
    from open_webui.models.skills import Skills, SkillForm
    from open_webui.models.tools import Tools, ToolForm, ToolMeta
    gateway = gateway.rstrip("/")
    actor_ids = {actor.id for actor in actors.values()}
    if not {USER, CATALOG_ADMIN} <= actor_ids:
        raise ValueError("Native catalog requires its employee and setup-owner actors")
    sources = {FILTER_ID: budget_source / "cost_filter.py", **(function_sources or {})}
    overrides = function_valves or {}
    tool_overrides = tool_valves or {}
    function_ids = {row["id"] for row in fixture["functions"]}
    if not set(sources) <= function_ids or not set(overrides) <= function_ids:
        raise ValueError("Function override has no native source row")
    if not set(tool_overrides) <= {row["id"] for row in fixture["tools"]}:
        raise ValueError("Tool override has no native source row")
    for row in fixture["models"]:
        form = {key: row[key] for key in ("id", "base_model_id", "name", "params", "meta", "is_active", "access_grants")}
        result = await Models.insert_new_model(ModelForm(**form), row["user_id"])
        if result is None:
            raise AssertionError("Native Model seed failed: " + row["id"])
    for row in fixture["skills"]:
        result = await Skills.insert_new_skill(row["user_id"], SkillForm(
            **{key: row[key] for key in ("id", "name", "content", "access_grants")},
            **{key: row[key] for key in ("description", "meta", "is_active") if key in row}))
        if result is None:
            raise AssertionError("Native Skill seed failed: " + row["id"])
    for row in fixture["tools"]:
        result = await Tools.insert_new_tool(row["user_id"], ToolForm(id=row["id"], name=row["name"], content=row["content"],
            meta=ToolMeta(**(row.get("meta") or {})), access_grants=row["access_grants"]), specs=row["specs"])
        if result is None:
            raise AssertionError("Native Tool seed failed: " + row["id"])
        valves = copy.deepcopy(row["valves"])
        if "openwebui_base_url" in valves:
            valves["openwebui_base_url"] = gateway.replace(":4000", ":4001")
        valves.update(copy.deepcopy(tool_overrides.get(row["id"], {})))
        if await Tools.update_tool_valves_by_id(row["id"], valves) is None:
            raise AssertionError("Native configured Tool valves seed failed: " + row["id"])
    for row in fixture["functions"]:
        content = Path(sources[row["id"]]).read_text(encoding="utf-8") if row["id"] in sources else row["content"]
        result = await Functions.insert_new_function(row["user_id"], row["type"], FunctionForm(id=row["id"], name=row["name"],
            content=content, meta=FunctionMeta(**(row.get("meta") or {}))))
        if result is None:
            raise AssertionError("Native Function seed failed: " + row["id"])
        valves = copy.deepcopy(row["valves"])
        if row["id"] == FILTER_ID:
            valves.update(ledger_base_url=gateway, read_wait_seconds=0,
                anonymizer_response_barrier=True, service_payer_id=SERVICE_PAYER)
        valves.update(copy.deepcopy(overrides.get(row["id"], {})))
        await Functions.update_function_by_id(row["id"], {"is_active": bool(row["is_active"]),
            "is_global": bool(row["is_global"]), "valves": valves})
    config = copy.deepcopy(fixture["config"])
    connections = config["openai.api_configs"]
    for entry in connections.values():
        entry.setdefault("headers", {}).update({"X-OpenWebUI-User-Id": "{{USER_ID}}", "X-OpenWebUI-Task": "{{TASK}}"})
    config.update({"openai.api_base_urls": [gateway + "/v1"] * len(connections),
        "openai.api_keys": [SECRET] * len(connections), "models.base_models_cache": False,
        "chat.tool_search.enable": False, "rag.embedding_engine": "", "rag.embedding_model": "",
        "rag.enable_hybrid_search": False, "rag.reranking_engine": "", "rag.reranking_model": ""})
    if tool_server_connections is not None:
        config["tool_server.connections"] = copy.deepcopy(tool_server_connections)
    else:
        for entry in config.get("tool_server.connections", []):
            entry.update(url=gateway.replace(":4000", ":4001") + "/office", auth_type="none")
    await Config.upsert(config)
    return config


class SavedChatProof:
    def __init__(self, output, gateway, source):
        self.output, self.gateway, self.source = output, gateway.rstrip("/"), source
        self.report = {"scope": "native saved personal runtime with fixed external leaves; no browser/financial E2E",
                       "checks": [], "observations": []}

    def check(self, name, condition, **details):
        if not condition:
            raise AssertionError(name + ": " + repr(details))
        self.report["checks"].append({"name": name, **details})
        print("PASS: " + name, flush=True)

    async def prepare_catalog(self, fixture_path):
        """Seed native owners; native startup/resolver owns both model caches."""
        from importlib import import_module
        main = import_module("open_webui.main")
        from open_webui.models.chats import Chats, ChatForm
        from open_webui.utils import middleware
        from starlette.requests import Request
        self.catalog = load_catalog_fixture(fixture_path)
        self.main, self.mw, self.Chats, self.ChatForm, self.Request = main, middleware, Chats, ChatForm, Request
        self.report["scope"] = "Full pinned native catalog/auth/resolver/Filters/gateway/provider adapters/Chats; fixed HTTP/detector/financial leaves; no browser or real inference PASS"
        self.report["catalog_source"] = self.catalog["source_pins"]
        self.report["catalog_fixture_sha256"] = hashlib.sha256(fixture_path.read_bytes()).hexdigest()
        self.actors = {}
        for label, actor_id in (("employee", USER), ("admin", CATALOG_ADMIN)):
            actor = await create_catalog_actor(actor_id=actor_id, email=label + "@catalog.invalid", password="isolated-catalog-password",
                name="Synthetic catalog " + label, role="user" if label == "employee" else "admin")
            self.check("native catalog Auths owns isolated actor", actor.id == actor_id, role=actor.role)
            self.actors[label] = actor
        self.user = self.actors["employee"]
        config = await seed_native_catalog(fixture=self.catalog, actors=self.actors, budget_source=self.source, gateway=self.gateway)
        self.report["auth_policy"] = {key: copy.deepcopy(config.get(key)) for key in (
            "user.permissions", "auth.enable_api_keys", "auth.api_key.endpoint_restrictions", "auth.api_key.allowed_endpoints")}
        self.main.app.state.redis = None
        # Same accepted no-NN startup factories; never instantiate NER/retrieval NN.
        from open_webui.routers.retrieval import get_ef, get_embedding_function, get_reranking_function
        self.main.app.state.ef = get_ef("", "")
        self.main.app.state.rf = None
        self.main.app.state.EMBEDDING_FUNCTION = get_embedding_function("", "", self.main.app.state.ef,
            url="", key="", embedding_batch_size=1)
        self.main.app.state.RERANKING_FUNCTION = get_reranking_function("", "", None)
        self.check("catalog startup has no NN models", self.main.app.state.ef is None
                   and self.main.app.state.RERANKING_FUNCTION is None)

    async def catalog_ui_request(self, client, base, endpoint, authorization, body):
        """Accepted native Socket owner plus saved-task completion, not a fake SID."""
        import aiohttp
        import socketio
        from open_webui.socket import main as socket_owner

        ui = {"events": [], "event_counts": {}, "terminal_event": None}
        terminal = asyncio.Event()
        event_bytes = 0
        chat, answer, actor_id = self.chat, self.answer, self.user.id
        ui.update(chat=chat, answer=answer, actor=actor_id, endpoint=endpoint)
        self.report.setdefault("catalog_ui_attempts", []).append(ui)
        socket_http = aiohttp.ClientSession(trust_env=False,
            timeout=aiohttp.ClientTimeout(total=None, sock_connect=10))
        native_socket = socketio.AsyncClient(http_session=socket_http, reconnection=False,
            logger=False, engineio_logger=False, request_timeout=10, handle_sigint=False)
        complete = False

        async def received(event):
            nonlocal event_bytes
            if not isinstance(event, dict) or event.get("chat_id") != chat or event.get("message_id") != answer:
                return
            data = event.get("data")
            if not isinstance(data, dict):
                return
            size = len(json.dumps(event, ensure_ascii=False).encode())
            if len(ui["events"]) >= 128 or event_bytes + size > 512 * 1024:
                ui["observer_error"] = "Bounded native catalog Socket capture exceeded"
                terminal.set()
                return
            event_bytes += size
            ui["events"].append(copy.deepcopy(event))
            kind, payload = data.get("type", ""), data.get("data")
            ui["event_counts"][kind] = ui["event_counts"].get(kind, 0) + 1
            if isinstance(payload, dict) and payload.get("done") is True:
                saved = await self.Chats.get_message_by_id_and_message_id(chat, answer)
                ui["terminal_event"] = {"type": kind, "event_sha256": hashlib.sha256(json.dumps(event, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
                    "committed_done": saved.get("done") is True,
                    "committed_receipt_present": bool((saved.get("meta") or {}).get("owui_anonymizer"))}
                terminal.set()

        native_socket.on("events", handler=received)
        try:
            await native_socket.connect(base, socketio_path="ws/socket.io", transports=["websocket"],
                auth={"token": authorization.removeprefix("Bearer ")}, wait_timeout=15)
            sid = native_socket.get_sid("/")
            deadline = asyncio.get_running_loop().time() + 15
            while sid not in socket_owner.LOCAL_AUTHENTICATED_SIDS:
                if not native_socket.connected or asyncio.get_running_loop().time() >= deadline:
                    raise TimeoutError("Native catalog Socket namespace authentication")
                await asyncio.sleep(.05)
            actor = await socket_owner.get_socket_session_user(sid, wait_for_disconnect=False)
            self.check("native catalog Socket belongs to actual signed-in actor",
                native_socket.connected and actor is not None and actor["id"] == actor_id
                and actor["role"] == self.user.role
                and socket_owner.sio.handlers["/"]["connect"] is socket_owner.connect)
            ui["socket"] = {"sid_sha256": hashlib.sha256(sid.encode()).hexdigest(), "actor_sha256": hashlib.sha256(actor_id.encode()).hexdigest(),
                "transport": native_socket.transport(),
                "source": {"module": socket_owner.__name__, "source_sha256": hashlib.sha256(Path(socket_owner.__file__).read_bytes()).hexdigest()},
                "browser_UX_qualified": False}
            body["session_id"] = sid
            begun = asyncio.get_running_loop().time()
            async with client.post(base + endpoint, headers={"Authorization": authorization}, json=body,
                                   timeout=aiohttp.ClientTimeout(total=90)) as response:
                status, served = response.status, await response.text()
            if status == 200:
                dispatch = json.loads(served)
                ui["dispatch"] = dispatch
                self.check("native catalog UI uses plural saved-task dispatch",
                    isinstance(dispatch, dict) and dispatch.get("status") is True
                    and dispatch.get("chat_id") == chat and isinstance(dispatch.get("task_ids"), list)
                    and len(dispatch["task_ids"]) == 1
                    and all(isinstance(task, str) and task for task in dispatch["task_ids"]))
                while True:
                    if ui.get("observer_error"):
                        raise AssertionError(ui["observer_error"])
                    saved = await self.Chats.get_message_by_id_and_message_id(chat, answer)
                    # Same native task owner called by /api/tasks/chat/{chat_id}.
                    # Chat.done precedes background Tasks and is insufficient alone.
                    pending = await self.main.list_task_ids_by_item_id(self.main.app.state.redis, chat)
                    if (saved.get("done") or saved.get("error")) and not pending:
                        break
                    if asyncio.get_running_loop().time() - begun >= 90:
                        raise TimeoutError("Native catalog task terminal deadline")
                    await asyncio.sleep(.05)
                ui["pending_task_ids_at_terminal"] = pending
                if not saved.get("error"):
                    remaining = 90 - (asyncio.get_running_loop().time() - begun)
                    await asyncio.wait_for(terminal.wait(), max(.01, min(5, remaining)))
                    self.check("native catalog final event follows committed receipt and Chat",
                        ui["terminal_event"] is not None
                        and ui["terminal_event"]["committed_done"]
                        and ui["terminal_event"]["committed_receipt_present"])
                complete = True
            return status, served, ui
        finally:
            try:
                if not complete:
                    # This proof owns the unique native Chat root and all its tasks.
                    pending = await self.main.list_task_ids_by_item_id(self.main.app.state.redis, chat)
                    for task_id in pending:
                        await self.main.stop_task(self.main.app.state.redis, task_id)
                    self.check("failed native catalog UI leaves no owned task",
                        not await self.main.list_task_ids_by_item_id(self.main.app.state.redis, chat))
            finally:
                try:
                    await asyncio.wait_for(native_socket.disconnect(), 10)
                finally:
                    await socket_http.close()
                    ui["cleanup"] = {"disconnected": not native_socket.connected,
                                     "owned_http_closed": socket_http.closed}

    async def catalog_all(self):
        """One bounded phase; native HTTP/auth and resolver, no injected caches."""
        import aiohttp
        import socket
        import uvicorn
        from open_webui.models.config import Config
        from open_webui.models.models import Models, ModelForm
        from open_webui.models.users import Users
        from open_webui.utils import auth as native_auth
        from open_webui.utils import filter as native_filter
        from open_webui.utils.models import get_all_models
        from anonymizer_context import MARKER
        current = self.catalog.get("catalog_mode", "legacy") == "current"
        tasks_only = getattr(self, "catalog_case_selection", "all") == "tasks"
        if tasks_only and not current:
            raise ValueError("Task selection requires the current catalogue fixture")
        records, filter_inputs, pipelines, service_inputs = [], [], [], []
        self.report["catalog_mode"] = "current" if current else "legacy"
        self.report["catalog_scope"] = "Current served catalogue and native Tasks; fixed detector/provider, no real inference" if current else "Legacy frozen matrix"
        self.report["catalog_case_selection"] = "tasks" if tasks_only else "all"
        if tasks_only:
            self.report["catalog_scope"] = "Six native text Task cases; full current catalogue/auth/warmup retained; primary routes are separate r4 evidence"
            self.report["scope"] = self.report["catalog_scope"]
        api_key = None
        self.report["catalog_cases"] = records
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0)); listener.listen(32); listener.setblocking(False)
        server = uvicorn.Server(uvicorn.Config(self.main.app, log_level="warning", lifespan="on",
            access_log=False, timeout_graceful_shutdown=10))
        server_task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            deadline = asyncio.get_running_loop().time() + 60
            while not server.started:
                if server_task.done():
                    await server_task
                    raise RuntimeError("Catalog native lifespan ended before startup")
                if asyncio.get_running_loop().time() > deadline:
                    raise TimeoutError("Catalog startup budget exceeded")
                await asyncio.sleep(.05)
            self.check("catalog native auth has no dependency overrides", not self.main.app.dependency_overrides)
            base = "http://127.0.0.1:" + str(listener.getsockname()[1])
            tokens = {}
            async with aiohttp.ClientSession(trust_env=False, cookie_jar=aiohttp.DummyCookieJar(),
                    timeout=aiohttp.ClientTimeout(total=25)) as client:
                for label in self.actors:
                    async with client.post(base + "/api/v1/auths/signin", json={"email": label + "@catalog.invalid",
                            "password": "isolated-catalog-password"}) as response:
                        signed = await response.json()
                        self.check("catalog genuine native signin", response.status == 200 and bool(signed.get("token")), actor=label)
                        tokens[label] = "Bearer " + signed["token"]
                api_policy = await Config.get_many("user.permissions", "auth.enable_api_keys",
                    "auth.api_key.endpoint_restrictions", "auth.api_key.allowed_endpoints")
                self.report["ordinary_api_effective_policy"] = copy.deepcopy(api_policy)
                self.check("ordinary API-key policy is the actual captured disabled feature",
                    self.catalog["config"]["user.permissions"]["features"]["api_keys"] is False
                    and ((api_policy.get("user.permissions") or {}).get("features") or {}).get("api_keys") is False)
                api_key = native_auth.create_api_key()
                self.check("native Users creates isolated key for admission-negative only",
                    await Users.update_user_api_key_by_id(USER, api_key))
                key_cases = self.report["ordinary_api_key_policy"] = []
                calls_before_keys = len((await self.observation())["requests"])
                for endpoint in ("/api/chat/completions", "/api/v1/chat/completions"):
                    async with client.post(base + endpoint, headers={"Authorization": "Bearer " + api_key},
                            json={"model": "gpt-5.4-mini", "stream": False, "messages": [{"role": "user", "content": PERSON}]}) as response:
                        await response.read()
                        key_cases.append({"path": endpoint, "status": response.status, "expected": 403})
                        self.check("actual ordinary key feature denies before provider", response.status == 403, endpoint=endpoint)
                self.check("disabled ordinary key makes zero provider calls",
                    len((await self.observation())["requests"]) == calls_before_keys)
                # Only the actual resolver writes MODELS/OPENAI_MODELS.
                await get_all_models(self.request(), refresh=True, user=self.actors["admin"])
                self.models = self.main.app.state.MODELS
                for label, expected in self.catalog["catalog"].items():
                    async with client.get(base + "/api/models", headers={"Authorization": tokens[label]}) as response:
                        value = await response.json()
                        rows = value.get("data", value) if isinstance(value, dict) else value
                        expected_ids = {row["id"] for row in expected}
                        actual_ids = {row["id"] for row in rows} if isinstance(rows, list) else set()
                        readback = {"status": response.status, "actual_rows": copy.deepcopy(value),
                            "expected_rows": copy.deepcopy(expected), "actual_ids": sorted(actual_ids),
                            "expected_ids": sorted(expected_ids), "missing_expected": sorted(expected_ids - actual_ids),
                            "unexpected_actual": sorted(actual_ids - expected_ids),
                            "resolver_cache_ids": sorted(self.main.app.state.MODELS),
                            "effective_config": await Config.get_many("evaluation.arena.enable", "ollama.enable", "models.default_metadata")}
                        self.report.setdefault("catalog_readbacks", {})[label] = readback
                        self.check("native served catalog exactly equals pinned snapshot", response.status == 200
                            and actual_ids == expected_ids, actor=label,
                            missing_expected=readback["missing_expected"], unexpected_actual=readback["unexpected_actual"])
                # Keep the two accepted JSON policy controls separate. A denial
                # qualifies policy admission only, never the unsaved API feature.
                ordinary_models = self.report["catalog_readbacks"]["employee"]["actual_ids"]
                api_records = self.report["ordinary_unsaved_api"] = {
                    "auth_mechanism": "ordinary_native_api_key",
                    "functional_verdict": "NOT_QUALIFIED_ACTUAL_ORDINARY_KEY_POLICY_DISABLED",
                    "policy": copy.deepcopy(api_policy), "stream_policy_controls": [],
                    "functional_gaps": [{"model": model_id, "stream": stream, "path": endpoint,
                        "verdict": "NOT_EXECUTED_POLICY_DISABLED"}
                        for model_id in ordinary_models
                        for stream in (False, True)
                        for endpoint in ("/api/chat/completions", "/api/v1/chat/completions")]}
                policy_model = next(model_id for model_id in ordinary_models
                    if self.models[model_id].get("owned_by") == "openai")
                calls_before_stream_keys = len((await self.observation())["requests"])
                for endpoint in ("/api/chat/completions", "/api/v1/chat/completions"):
                    async with client.post(base + endpoint, headers={"Authorization": "Bearer " + api_key},
                            json={"model": policy_model, "stream": True,
                                "messages": [{"role": "user", "content": PERSON}]}) as response:
                        served = await response.text()
                        api_records["stream_policy_controls"].append({"path": endpoint, "stream": True,
                            "model": policy_model, "status": response.status, "expected": 403, "served": served})
                        self.check("actual ordinary streamed API key denies before provider",
                            response.status == 403, endpoint=endpoint)
                self.check("ordinary stream policy controls make zero provider calls",
                    len((await self.observation())["requests"]) == calls_before_stream_keys)
                installed = await native_filter.get_function_module(self.request(), FILTER_ID)
                original_request = installed.request
                async def observed_request(body: dict, __user__: dict = None, __metadata__: dict = None,
                        __request__=None, __model__: dict = None, __event_emitter__=None) -> dict:
                    item = {"before": copy.deepcopy(body), "metadata": copy.deepcopy(__metadata__),
                        "actor": __user__.get("id"), "auth_type": getattr(__request__.state, "auth_type", None),
                        "model": copy.deepcopy(__model__), "path": __request__.url.path}
                    filter_inputs.append(item)
                    result = await original_request(body, __user__, __metadata__, __request__, __model__, __event_emitter__)
                    item["after"] = copy.deepcopy(result)
                    return result

                service = await native_filter.get_function_module(self.request(), "employee_budget_service")
                original_service = service.pipe
                async def observed_service(body: dict, __user__: dict = None, __metadata__: dict = None,
                                           __request__=None, __task__=None, __task_body__=None):
                    service_inputs.append({"actor": copy.deepcopy(__user__), "task": __task__,
                        "task_body": copy.deepcopy(__task_body__), "metadata": copy.deepcopy(__metadata__),
                        "path": __request__.scope.get("path") if __request__ is not None else None})
                    return await original_service(body, __user__, __metadata__, __request__, __task__, __task_body__)

                # Actual per-model inlet owner; resolve_filter_pipeline is not
                # the callsite used by saved native UI fanout (first501 evidence).
                native_pipeline = self.mw.process_filter_functions
                async def observed_pipeline(request, filter_context, filter_functions, filter_type, form_data, extra_params):
                    metadata = (extra_params or {}).get("__metadata__") or form_data.get("metadata") or {}
                    row = {"model": ((extra_params or {}).get("__model__") or {}).get("id"),
                        "ids": [function.id for function in filter_functions if function], "phase": filter_type,
                        "actor": metadata.get("user_id"), "chat": metadata.get("chat_id"), "answer": metadata.get("message_id")}
                    result = await native_pipeline(request, filter_context, filter_functions, filter_type, form_data, extra_params)
                    pipelines.append(row)
                    return result

                warmups = self.report["catalog_warmups"] = {}

                async def warmup(actor):
                    self.user = self.actors[actor]
                    prompt = PERSON + " CATALOG_WARMUP_623 CATALOG_HISTORY_USER_623"
                    await self.create_chat("deepseek-flash", prompt)
                    # Native execution loops run in the streaming response owner.
                    body = self.body("deepseek-flash", prompt, stream=True)
                    body.update(filter_ids=[], tool_ids=["employee_budget_user"], stream_options={"include_usage": True})
                    before = await self.observation()
                    async with client.post(base + "/api/chat/completions", headers={"Authorization": tokens[actor]}, json=body) as response:
                        status, served = response.status, await response.text()
                    after = await self.observation()
                    saved = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
                    outputs = [part["text"] for item in saved.get("output", [])
                        if item.get("type") == "function_call_output" for part in item.get("output", [])
                        if part.get("type") == "input_text" and isinstance(part.get("text"), str)]
                    calls = after["requests"][len(before["requests"]):]
                    warmups[actor] = {"chat": self.chat, "user_message": self.user_message, "answer": self.answer,
                        "status": status, "served": served, "saved": copy.deepcopy(saved), "tool_outputs": outputs,
                        "provider": calls, "branch": [],
                        "tool_scope": "Actual configured Tool result only, possibly unavailable; no budget availability or all-catalog sensitive Tool result acceptance"}
                    self.check("honest native warmup executes configured Tool and commits real raw checkpoint",
                        status == 200 and saved.get("done") is True and not saved.get("error")
                        and outputs and len(calls) == 2 and all(item["path"] == "/v1/chat/completions" for item in calls)
                        and PERSON in saved.get("content", "") and "CATALOG_HISTORY_ASSISTANT_623" in saved.get("content", "")
                        and (saved.get("meta") or {}).get("owui_anonymizer")
                        and (saved.get("meta") or {}).get("owui_anonymizer_checkpoints"), actor=actor)

                async def run_turn(model, endpoint, stream, actor="employee", expected="PASS", *, reuse=False, arena=None,
                                   native_ui=False, background_tasks=None):
                    self.user = self.actors[actor]
                    source = warmups[actor]
                    frozen_context = self.catalog.get("full_ui_context")
                    prompt = (frozen_context["messages"][-1]["content"] if frozen_context else
                        PERSON + " CATALOG_CONTEXT_623 " + ("Complete source fact. " * 256) + " CATALOG_TAIL_623")
                    if not reuse:
                        self.chat = source["chat"]
                        self.check("warmup root remains owned by the actual actor",
                            await self.Chats.get_chat_by_id_and_user_id(self.chat, self.user.id) is not None)
                        # The native method deletes one user/assistant pair.
                        # Delete this proof's tested chain leaf-first; its real
                        # warmup root and signed source remain untouched.
                        for message_id in reversed(source["branch"]):
                            deleted = await self.Chats.delete_message_from_chat_by_id_and_message_id(self.chat, message_id)
                            self.check("previous recorded case branch is removed by its native owner",
                                deleted is not None and not await self.Chats.get_message_by_id_and_message_id(
                                    self.chat, message_id))
                        source["branch"] = []
                        body_parent = source.get("frozen_parent", source["answer"])
                    else:
                        body_parent = self.answer
                    self.user_message, self.answer = identifier(), identifier()
                    await self.Chats.insert_chat_turn(self.chat, self.user,
                        {"id": self.user_message, "role": "user", "content": prompt, "parentId": body_parent},
                        [{"model_id": model, "message_id": self.answer}])
                    source["branch"].append(self.user_message)
                    body = self.body(model, prompt, stream=stream)
                    if stream:
                        # The proxy can collect accounting usage while omitting
                        # it from an unrequested client stream. Ask explicitly;
                        # this does not qualify browser defaults or billing.
                        body["stream_options"] = {"include_usage": True}
                    body["user_message"]["parentId"] = body_parent
                    body.update(filter_ids=[], tool_ids=(next((row for row in self.catalog["models"] if row["id"] == model), {})
                        .get("meta", {}).get("toolIds", [])))
                    if frozen_context:
                        body.update(features=copy.deepcopy(frozen_context["features"]),
                            params={"function_calling": "native"})
                    saved_before = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
                    before = await self.observation()
                    start = len(filter_inputs)
                    pipeline_start = len(pipelines)
                    service_start = len(service_inputs)
                    if background_tasks is not None:
                        body["background_tasks"] = background_tasks
                    ui = None
                    if native_ui:
                        status, served, ui = await self.catalog_ui_request(client, base, endpoint, tokens[actor], body)
                    else:
                        async with client.post(base + endpoint, headers={"Authorization": tokens[actor]}, json=body) as response:
                            status, served = response.status, await response.text()
                    after = await self.observation()
                    calls = after["requests"][len(before["requests"]):]
                    observations = after["protection_observations"][len(before["protection_observations"]):]
                    record = {"model": model, "endpoint": endpoint, "stream": stream, "actor": actor,
                        "expected": expected, "status": status, "served": served, "provider": calls,
                        "protection": copy.deepcopy(observations),
                        "raw_sdk": copy.deepcopy(after["raw_sdk"][len(before["raw_sdk"]):]),
                        "filter_inputs": copy.deepcopy(filter_inputs[start:]), "chat": self.chat,
                        "answer": self.answer, "user_message": self.user_message,
                        "pipelines": copy.deepcopy(pipelines[pipeline_start:]),
                        "service_inputs": copy.deepcopy(service_inputs[service_start:]), "native_ui": ui,
                        "saved_before": copy.deepcopy(saved_before),
                        "saved": copy.deepcopy(await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer))}
                    records.append(record)
                    if expected != "PASS":
                        if expected == "unsupported_gateway":
                            denied = status == 400 and "anonymizer_response_connection_not_qualified" in served and bool(record["filter_inputs"])
                        elif expected == "guarded_pipe_main":
                            saved_error = json.dumps((record["saved"] or {}).get("error"), ensure_ascii=False)
                            wire_denial = "unsupported_task" in served and (status in (400, 403)
                                or status == 200 and "error" in served.lower())
                            denied = wire_denial or (status == 200 and served == "null"
                                and "unsupported_task" in saved_error and record["saved"].get("done") is True)
                            record["denial_channel"] = "api_error" if wire_denial else "saved_error_only"
                            if denied and not wire_denial:
                                record["wire_limitation"] = "HTTP 200/null; native DB denies; API error and browser feedback not qualified"
                        else:
                            denied = status in (400, 403, 404) and not record["filter_inputs"]
                        self.check("native excluded/unsupported row rejects at its declared owner without provider", denied and not calls,
                            model=model, expected=expected)
                        record["verdict"] = "EXPECTED_NATIVE_DENIAL"
                        return
                    self.check("native catalog HTTP finishes", status == 200, model=model)
                    saved = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
                    record["saved"] = copy.deepcopy(saved)
                    self.check("catalog atomic native Chat is restored and terminal", saved.get("done") is True
                        and not saved.get("error") and PERSON in saved.get("content", "")
                        and "CATALOG_TAIL_623" in saved.get("content", "") and not MARKER.search(saved.get("content", "")), model=model)
                    if background_tasks:
                        wanted_tasks = ["follow_up_generation", "title_generation", "tags_generation"]
                        delegated = record["service_inputs"]
                        self.check("actual configured background Tasks reach guarded Pipe with native source context",
                            [item["task"] for item in delegated] == wanted_tasks
                            and all(item["actor"]["id"] == self.user.id and item["task_body"]["model"] == model
                                and item["task_body"]["chat_id"] == self.chat and item["path"] == endpoint for item in delegated))
                        self.check("background Task target payer context and full protection remain native",
                            len(calls) == 4 and len(observations) == 4 and len(record["raw_sdk"]) == 4
                            and [item["scope"].get("service_task") for item in observations[1:]] == wanted_tasks
                            and all(item["full_context_equal"] and item["scope"]["actor_id"] == self.user.id
                                and item["scope"]["root_chat_id"] == self.chat for item in observations)
                            and all(item["path"] == "/v1/responses" and item["body"]["model"] == "gpt-6-luna" for item in calls[1:])
                            and PERSON not in json.dumps(calls, ensure_ascii=False)
                            and sum(item.get("payer") == SERVICE_PAYER for item in after["auth_reads"][len(before["auth_reads"]):]) >= 3)
                        title = await self.Chats.get_chat_title_by_id(self.chat)
                        tags = await self.Chats.get_chat_tags_by_id_and_user_id(self.chat, self.user.id)
                        names = [item.name for item in tags]
                        # The normalized message-row getter does not merge
                        # history-only fields. Native follow-ups are written
                        # to Chat.chat.history; tags live in Chat.meta/Tag rows.
                        whole_chat = await self.Chats.get_chat_by_id(self.chat)
                        history_message = (((whole_chat.chat if whole_chat else {}).get("history") or {}).get("messages") or {}).get(self.answer, {})
                        followups = history_message.get("followUps")
                        socket_results = {kind: [event["data"]["data"] for event in (ui or {}).get("events", [])
                            if (event.get("data") or {}).get("type") == kind]
                            for kind in ("chat:title", "chat:tags", "chat:message:follow_ups")}
                        with sqlite3.connect(Path(os.environ["DATA_DIR"]) / "webui.db") as sql:
                            task_row = sql.execute("SELECT chat,title,meta FROM chat WHERE id=?", (self.chat,)).fetchone()
                        record["background_results"] = {"title": title, "tags": names, "follow_ups": followups,
                            "tag_rows": [item.model_dump() for item in tags],
                            "chat_meta": copy.deepcopy(whole_chat.meta if whole_chat else None),
                            "history_message": copy.deepcopy(history_message),
                            "normalized_message_follow_ups": saved.get("followUps"),
                            "socket_results": copy.deepcopy(socket_results),
                            "sql": {"chat": json.loads(task_row[0]), "title": task_row[1],
                                "meta": json.loads(task_row[2] or "{}")} if task_row else None}
                        record["background_protection"] = copy.deepcopy(observations[1:])
                        self.check("native Task results are restored parsed committed and emitted",
                            whole_chat is not None and isinstance(title, str) and title and isinstance(followups, list)
                            and all(isinstance(value, str) for value in followups + names)
                            and all(socket_results.values())
                            and title == socket_results["chat:title"][-1]
                            and set(names) == set(socket_results["chat:tags"][-1])
                            and {item.id for item in tags} == set((whole_chat.meta or {}).get("tags", []))
                            and followups == socket_results["chat:message:follow_ups"][-1].get("follow_ups"))
                        self.check("native Task results expose no protected markers",
                            not MARKER.search(json.dumps([title, names, followups, socket_results], ensure_ascii=False)))
                        emitted = (socket_results["chat:message:follow_ups"][-1], socket_results["chat:title"][-1], socket_results["chat:tags"][-1])
                        for task_source, raw, output in zip(observations[1:], record["raw_sdk"][1:], emitted):
                            # Compare only values actually emitted as protected
                            # markers from this Session; summaries/tags need no
                            # arbitrary FIO or added business category.
                            for marker, value in task_source["session_values"].items():
                                if (isinstance(value, str) and marker in json.dumps(raw["before"], ensure_ascii=False)
                                        and value in json.dumps(task_source["reconstructed_before"], ensure_ascii=False)):
                                    self.check("native Task restores source value present in its actual protected result",
                                        value in json.dumps(output, ensure_ascii=False))
                        calls, observations = calls[:1], observations[:1]
                    self.check("catalog provider has exactly one protected main call", len(calls) == 1
                        and PERSON not in json.dumps(calls, ensure_ascii=False)
                        and (frozen_context is not None or "CATALOG_TAIL_623" in json.dumps(calls)), model=model)
                    if frozen_context:
                        for frozen_message in frozen_context["messages"]:
                            self.check("complete frozen source reaches native Session reconstruction",
                                any(frozen_message["content"] in value for value in catalog_strings(observations[0]["reconstructed_before"]))
                                and any(frozen_message["content"] in value for value in catalog_strings(observations[0]["reconstructed_after"])),
                                role=frozen_message["role"],
                                source_sha256=hashlib.sha256(frozen_message["content"].encode()).hexdigest())
                        record["current_context"] = {
                            "source_message_count": len(frozen_context["messages"]),
                            "signed_schema_roles": copy.deepcopy(observations[0]["scope"].get("schema_roles", {})),
                            "prepared_tools": len(observations[0]["before"].get("tools", [])),
                            "source": "Same frozen full UI source; native Chats ancestry, resolver and signer own reconstruction"}
                    selected = arena or model
                    row = next((row for row in self.catalog["models"] if row["id"] == selected), {})
                    wire_model = row.get("base_model_id") or selected
                    backend = next(item for item in self.catalog["gateway_models"] if item["model_name"] == wire_model)
                    provider = backend["litellm_params"]["model"].split("/", 1)[0]
                    wanted = provider if provider in ("gemini", "anthropic") else "openai"
                    self.check("real provider adapter reaches its actual HTTP wire", catalog_provider_wire(calls[0]["path"]) == wanted,
                        model=model, provider=provider)
                    if current and backend.get("model_info", {}).get("supports_native_streaming") is False:
                        # The current owner-declared profile buffers upstream,
                        # even when the caller requests a served stream. The
                        # native proxy chooses its lifecycle by caller stream;
                        # completed upstream JSON does not imply only the
                        # nonstream success hook runs. Bind its actual SDK log
                        # to this Chat, deployment and payer, not an Arena name.
                        sdk = record["raw_sdk"]
                        main_sdk = [item for item in sdk if isinstance(item.get("before"), dict)
                            and item["before"].get("model") == calls[0]["body"].get("model")]
                        native_logs = [item for item in after["native_logging"][len(before["native_logging"]):]
                            if (item.get("standard_logging_object") or {}).get("trace_id") == self.chat
                            and (item.get("standard_logging_object") or {}).get("model_id") == backend["model_info"]["id"]
                            and ((item.get("standard_logging_object") or {}).get("metadata") or {}).get("user_api_key_user_id") == self.user.id]
                        record["buffered_profile"] = {"declared": copy.deepcopy(backend["model_info"]),
                            "client_stream": stream, "upstream_stream": calls[0]["body"].get("stream", False),
                            "native_sdk_kinds": [item.get("kind") for item in sdk],
                            "native_logging": copy.deepcopy(native_logs)}
                        self.check("current declared buffered profile uses canonical nonstream upstream",
                            calls[0]["path"] == "/v1/responses" and calls[0]["body"].get("stream", False) is False, model=model)
                        if stream:
                            self.check("buffered caller stream has a complete native response from its current deployment",
                                len(native_logs) == 1 and all(
                                    item["standard_logging_object"].get("call_type") == "aresponses"
                                    and item["standard_logging_object"].get("stream") is True
                                    and item["standard_logging_object"].get("status") == "success"
                                    and item["raw_sdk"].get("object") == "response"
                                    and item["raw_sdk"].get("status") == "completed"
                                    and item["raw_sdk"].get("model") == calls[0]["body"].get("model")
                                    and bool(item["raw_sdk"].get("output"))
                                    and (item["raw_sdk"].get("usage") or {}).get("total_tokens", 0) > 0
                                    for item in native_logs), model=model)
                            if not native_ui:
                                # This saved-Chat frontdoor consumes the proxy
                                # stream inline and returns null after commit.
                                self.check("buffered inline saved Chat completes through its native transport",
                                    json.loads(served) is None and saved.get("done") is True
                                    and bool((saved.get("meta") or {}).get("owui_anonymizer")), model=model)
                        else:
                            self.check("buffered nonstream native post-success preserves raw SDK and serves a copy",
                                any(item.get("kind") == "nonstream" and item["before"] == item["after"]
                                    and item.get("served_is_raw") is False for item in main_sdk), model=model)
                    self.check("full provider-bound context reconstructs without loss", bool(observations)
                        and all(item["full_context_equal"] for item in observations), model=model)
                    required_history = ["CATALOG_HISTORY_USER_623", "CATALOG_HISTORY_ASSISTANT_623"]
                    if not frozen_context:
                        required_history.append("CATALOG_TAIL_623")
                    self.check("complete prior user assistant and tool source reach protected provider input",
                        all(flag in json.dumps(observations[0]["before"], ensure_ascii=False)
                            and flag in json.dumps(calls[0]["body"], ensure_ascii=False) for flag in required_history), model=model)
                    self.check("complete actually executed Tool source survives provider serialization",
                        all(catalog_contains_tool_text(observations[0]["before"], text)
                            for text in source["tool_outputs"]), model=model)
                    protected_outputs = [item.get("content", item.get("output"))
                        for field in ("messages", "input") for item in observations[0]["after"].get(field, [])
                        if item.get("role") == "tool" or item.get("type") == "function_call_output"]
                    # The existing full_context_equal check uses the real Session
                    # owner to restore every protected field to the original.
                    # Compare the protected Tool text to the provider wire: an
                    # original sensitive value must not be required on that wire.
                    self.check("protected Tool output remains present", bool(protected_outputs), model=model)
                    for output in protected_outputs:
                        texts = ([output] if isinstance(output, str) and output else
                            [part["text"] for part in output if isinstance(part, dict)
                                and isinstance(part.get("text"), str) and part["text"]]
                            if isinstance(output, list) else [])
                        self.check("complete protected Tool payload reaches its provider wire",
                            bool(texts) and all(catalog_contains_tool_text(calls[0]["body"], text)
                                for text in texts), model=model)
                    self.check("all actual global Filters remain selected without client filter IDs",
                        bool([item for item in record["pipelines"] if item["phase"] == "inlet"])
                        and all({FILTER_ID, "officecli_auto_attach_filter", "stage2_audio_context_filter"}
                            <= set(item["ids"]) for item in record["pipelines"] if item["phase"] == "inlet"), model=model)
                    self.check("native actor root and parent references survive", saved.get("parentId") == self.user_message
                        and bool(record["filter_inputs"]) and all(item["actor"] == self.user.id for item in record["filter_inputs"])
                        and all(item["scope"]["actor_id"] == self.user.id and item["scope"]["root_chat_id"] == self.chat
                            for item in observations), model=model)
                    profile_system = (row.get("params") or {}).get("system")
                    if profile_system:
                        # The native router adds this already selected prompt
                        # after the request Filters, as a developer/system item.
                        # base_system_prompt records the earlier composed chat
                        # instruction (e.g. Office), not this profile template.
                        # Session reconstruction permits sensitive instructions
                        # to be masked on the actual protected provider wire.
                        self.check("complete selected profile system survives exactly once",
                            sum(fragment.count(profile_system) for fragment in catalog_strings(observations[0]["before"])) == 1
                            and sum(fragment.count(profile_system) for fragment in catalog_strings(observations[0]["reconstructed_after"])) == 1, model=model)
                    for skill_id in row.get("meta", {}).get("skillIds", []):
                        skill = next(item for item in self.catalog["skills"] if item["id"] == skill_id)
                        self.check("complete native selected Skill source reaches provider exactly once",
                            sum(fragment.count(skill["content"].strip()) for fragment in catalog_strings(calls[0]["body"])) == 1,
                            model=model, skill=skill_id)
                    prepared_tools = record["filter_inputs"][0]["before"].get("tools")
                    if prepared_tools:
                        self.check("native final tool schema survives CC or Responses conversion in full",
                            catalog_function_schemas(prepared_tools) == catalog_function_schemas(observations[0]["before"].get("tools")), model=model)
                    self.check("provider wire retains complete actual function schemas",
                        catalog_wire_schemas(observations[0]["after"], "openai") == catalog_wire_schemas(calls[0]["body"], wanted), model=model)
                    if wanted != "openai" or backend.get("model_info", {}).get("mode") != "responses":
                        self.check("provider-specific opaque Responses state never crosses to CC wire",
                            OPAQUE not in json.dumps(calls, ensure_ascii=False)
                            and all("encrypted_content" not in item and item.get("type") != "reasoning"
                                for item in catalog_objects(calls[0]["body"]))
                            and "previous_response_id" not in calls[0]["body"], model=model)
                    else:
                        own_opaque_prefix = OPAQUE + "-" + backend["litellm_params"]["model"].split("/", 1)[1] + "-"
                        self.check("Responses reasoning belongs to the currently selected provider model",
                            all(item["encrypted_content"].startswith(own_opaque_prefix)
                                for item in catalog_objects(calls[0]["body"]) if "encrypted_content" in item), model=model)
                    self.check("provider usage reaches native stored message", bool(saved.get("usage")), model=model)
                    with sqlite3.connect(Path(os.environ["DATA_DIR"]) / "webui.db") as sql:
                        stored_owner, stored_chat = sql.execute("SELECT user_id,chat FROM chat WHERE id=?", (self.chat,)).fetchone()
                    stored = json.loads(stored_chat)["history"]["messages"][self.answer]
                    self.check("independent SQLite reader observes committed native content usage and parent",
                        stored_owner == self.user.id and all(stored.get(key) == saved.get(key) for key in (
                            "content", "done", "usage", "parentId", "output", "meta")), model=model)
                    self.check("API output has no private protocol carriers", all(key not in served for key in (
                        "corporate_anonymizer_receipt", "corporate_anonymizer_checkpoint")), model=model)
                    record["verdict"] = "PASS"

                async def turn(model, endpoint, stream, actor="employee", expected="PASS", **options):
                    first = len(records)
                    try:
                        await run_turn(model, endpoint, stream, actor, expected, **options)
                    except Exception as exc:
                        # Independent cases continue; every failed expectation
                        # remains FAIL and the phase still fails in aggregate.
                        if len(records) == first:
                            records.append({"model": model, "endpoint": endpoint, "stream": stream,
                                "actor": actor, "expected": expected})
                        records[-1].update(verdict="FAIL", failure={"type": type(exc).__name__, "message": str(exc)})
                        if current:
                            raise  # Preserve the first unexpected failure; no cascade/retry.

                endpoints = ("/api/chat/completions", "/api/v1/chat/completions")
                expected_admin = {row["id"] for row in self.catalog["catalog"]["admin"]}
                expected_employee = {row["id"] for row in self.catalog["catalog"]["employee"]}
                absent = {row["id"] for row in self.catalog["models"] if row["is_active"]} - expected_admin
                hidden = {row["model_name"] for row in self.catalog["gateway_models"]} - expected_admin
                expected_cases = (2 * len(expected_admin) + (2 if "arena-model" in expected_admin else 0)
                    + len(expected_admin - expected_employee) + len(absent | hidden) + 4 + 2 + 2 + 2) if current else 164
                if tasks_only:
                    expected_cases = 2 + 2 + 2  # Background, title, query cases.
                self.report["catalog_planned_case_count"] = expected_cases
                with patch.object(installed, "request", observed_request), \
                     patch.object(self.mw, "process_filter_functions", observed_pipeline), \
                     patch.object(service, "pipe", observed_service):
                    for actor in ("employee", "admin"):
                        await warmup(actor)
                    if self.catalog.get("full_ui_context"):
                        # Reuse the current full-UI owner's native source seed.
                        # These are declared fixture messages, not model execution.
                        for actor, source in warmups.items():
                            parent = source["answer"]
                            frozen_ids = []
                            for frozen_message in self.catalog["full_ui_context"]["messages"][:-1]:
                                message_id = identifier()
                                saved = await self.Chats.upsert_message_to_chat_by_id_and_message_id(source["chat"], message_id,
                                    {**copy.deepcopy(frozen_message), "id": message_id, "parentId": parent,
                                        "childrenIds": [], "done": True})
                                self.check("native Chats appends the complete current source message", saved is not None)
                                frozen_ids.append(message_id)
                                parent = message_id
                            source.update(frozen_parent=parent, frozen_message_ids=frozen_ids)
                    self.report["catalog_warmup_calls"] = sum(len(item["provider"]) for item in warmups.values())
                    self.check("four actual warmup provider rounds stay separate from matrix", self.report["catalog_warmup_calls"] == 4)
                    for model in (() if tasks_only else sorted(expected_admin)):
                        for endpoint in (endpoints[:1] if current else endpoints):
                            for stream in (False, True):
                                actor = "employee" if model in expected_employee else "admin"
                                if model == "employee_budget_service":
                                    await turn(model, endpoint, stream, actor, "guarded_pipe_main")
                                elif model == "arena-model":
                                    from open_webui.utils import middleware
                                    for submodel in ("gpt-5.4-mini", "deepseek-flash"):
                                        with patch.object(middleware.random, "choice", lambda rows: submodel):
                                            await turn(model, endpoint, stream, actor, arena=submodel)
                                else:
                                    await turn(model, endpoint, stream, actor)
                                if model not in expected_employee and (not current or endpoint == endpoints[0] and stream is False):
                                    await turn(model, endpoint, stream, "employee", "native_model_acl")
                    for model in (() if tasks_only else sorted(absent | hidden)):
                        for endpoint in (endpoints[:1] if current else endpoints):
                            for stream in ((False,) if current else (False, True)):
                                await turn(model, endpoint, stream, "admin", "native_absent_or_inactive")
                    if not current:
                        # Native registration on existing connections, never cache injection.
                        for model in sorted(hidden):
                            row = next(row for row in self.catalog["models"] if row["id"] == model)
                            form = {key: row[key] for key in ("id", "base_model_id", "name", "params", "meta", "access_grants")}
                            await Models.update_model_by_id(model, ModelForm(**form, is_active=True))
                        await get_all_models(self.request(), refresh=True, user=self.actors["admin"])
                        for model in sorted(hidden):
                            for endpoint in endpoints:
                                for stream in (False, True):
                                    await turn(model, endpoint, stream, "admin")
                        fresh = "goal623-catalog-workspace"
                        await Models.insert_new_model(ModelForm(id=fresh, name=fresh, base_model_id="gpt-6.1-terra",
                            params={"system": "CATALOG_NEW_WORKSPACE_SYSTEM_623"}, meta={"filterIds": []},
                            access_grants=[{"principal_type": "user", "principal_id": USER, "permission": "read"}]), CATALOG_ADMIN)
                        # Keep the new native row as the expected input, not a cache.
                        native = await Models.get_model_by_id(fresh)
                        self.catalog["models"].append(native.model_dump())
                        fresh_row = self.catalog["models"][-1]
                        for base_model in ("gpt-6.1-terra", "gpt-6.1-sol", "deepseek-flash", "gpt-6.1-terra"):
                            form = {key: fresh_row[key] for key in ("id", "name", "params", "meta", "access_grants")}
                            native = await Models.update_model_by_id(fresh, ModelForm(**form, base_model_id=base_model))
                            fresh_row.update(native.model_dump())
                            await get_all_models(self.request(), refresh=True, user=self.actors["admin"])
                            for endpoint in endpoints:
                                for stream in (False, True):
                                    await turn(fresh, endpoint, stream)
                        for endpoint in endpoints:
                            for index, model in enumerate(("gpt-5.4-mini", "models/gemini-3.5-flash", "deepseek-flash", fresh, "gpt-5.4-mini")):
                                await turn(model, endpoint, True, reuse=index > 0)
                        urls = await Config.get("openai.api_base_urls")
                        try:
                            await Config.upsert({"openai.api_base_urls": ["http://unsupported.invalid/v1", *urls[1:]]})
                            for endpoint in endpoints:
                                for stream in (False, True):
                                    await turn(fresh, endpoint, stream, expected="unsupported_gateway")
                        finally:
                            await Config.upsert({"openai.api_base_urls": urls})
                        # The actual guarded Pipe's supported entry, not an invented
                        # direct-chat bypass or a repeat of old malformed-policy cases.
                        self.user = self.actors["employee"]
                    else:
                        # Both public chat URLs share a native owner. Exercise
                        # alias parity once per API family and streaming mode;
                        # every currently served model is covered above.
                        for model in (() if tasks_only else ("deepseek-flash", "gpt-6-luna")):
                            for stream in (False, True):
                                await turn(model, endpoints[1], stream)
                        task_config = await Config.get_many("task.title.enable", "task.tags.enable",
                            "task.follow_up.enable", "task.query.search.enable", "task.query.retrieval.enable")
                        self.report["catalog_effective_task_config"] = copy.deepcopy(task_config)
                        enabled_background = {"title_generation": task_config["task.title.enable"],
                            "tags_generation": task_config["task.tags.enable"],
                            "follow_up_generation": task_config["task.follow_up.enable"]}
                        self.check("actual configured text background Tasks remain enabled", all(enabled_background.values()))
                        for model in ("deepseek-flash", "corporate-documents"):
                            await turn(model, endpoints[0], True, native_ui=True, background_tasks=enabled_background)
                    async def service_turn(source_model):
                        await self.create_chat(source_model, PERSON + " CATALOG_TASK_SOURCE_623 CATALOG_TAIL_623")
                        before = await self.observation()
                        service_start = len(service_inputs)
                        async with client.post(base + "/api/v1/tasks/title/completions",
                                headers={"Authorization": tokens["employee"]}, json={"model": source_model,
                                    "chat_id": self.chat, "messages": [{"role": "user", "content": PERSON + " CATALOG_TASK_SOURCE_623 CATALOG_TAIL_623"}]}) as response:
                            status, served = response.status, await response.text()
                        after = await self.observation()
                        calls = after["requests"][len(before["requests"]):]
                        protected = after["protection_observations"][len(before["protection_observations"]):]
                        records.append({"model": "employee_budget_service", "source_model": source_model,
                            "endpoint": "/api/v1/tasks/title/completions", "actor": "employee", "status": status,
                            "served": served, "provider": calls, "protection": protected, "verdict": "PENDING"})
                        records[-1]["raw_sdk"] = copy.deepcopy(after["raw_sdk"][len(before["raw_sdk"]):])
                        records[-1]["service_inputs"] = copy.deepcopy(service_inputs[service_start:])
                        self.check("actual native Tasks and guarded Pipe complete with restored title",
                            status == 200 and PERSON in served and not MARKER.search(served))
                        target = self.catalog["config"]["task.model.default"]
                        self.check("catalog task still resolves the native service Pipe", target == "employee_budget_service")
                        self.check("actual service target adapter and full context are protected",
                            len(calls) == 1 and calls[0]["path"] == "/v1/responses"
                            and calls[0]["body"]["model"] == "gpt-6-luna" and PERSON not in json.dumps(calls, ensure_ascii=False)
                            and bool(protected) and all(item["full_context_equal"] and item["scope"]["actor_id"] == USER
                                and item["scope"]["root_chat_id"] == self.chat for item in protected))
                        self.check("service financial user remains separately attributed",
                            any(item.get("payer") == SERVICE_PAYER for item in after["auth_reads"][len(before["auth_reads"]):]))
                        records[-1]["verdict"] = "PASS_SERVICE_TASK"
                    for source_model in ("gpt-5.4-mini", "deepseek-flash"):
                        first = len(records)
                        try:
                            await service_turn(source_model)
                        except Exception as exc:
                            if len(records) == first:
                                records.append({"model": "employee_budget_service", "source_model": source_model,
                                    "endpoint": "/api/v1/tasks/title/completions", "actor": "employee"})
                            records[-1].update(verdict="FAIL", failure={"type": type(exc).__name__, "message": str(exc)})
                            if current:
                                raise
                    if current:
                        async def query_turn(source_model, query_type):
                            self.user = self.actors["employee"]
                            prompt = PERSON + " CATALOG_TASK_SOURCE_623 CATALOG_TAIL_623"
                            await self.create_chat(source_model, prompt)
                            task_body = {"model": source_model, "chat_id": self.chat,
                                         "messages": [{"role": "user", "content": prompt}], "type": query_type}
                            before = await self.observation()
                            service_start = len(service_inputs)
                            async with client.post(base + "/api/v1/tasks/queries/completions",
                                    headers={"Authorization": tokens["employee"]}, json=task_body) as response:
                                status, served = response.status, await response.text()
                            after = await self.observation()
                            calls = after["requests"][len(before["requests"]):]
                            protected = after["protection_observations"][len(before["protection_observations"]):]
                            delegated = copy.deepcopy(service_inputs[service_start:])
                            record = {"model": "employee_budget_service", "source_model": source_model,
                                "endpoint": "/api/v1/tasks/queries/completions", "query_type": query_type,
                                "actor": "employee", "status": status, "served": served, "provider": calls,
                                "protection": protected, "service_inputs": delegated,
                                "raw_sdk": copy.deepcopy(after["raw_sdk"][len(before["raw_sdk"]):]), "verdict": "PENDING"}
                            records.append(record)
                            decoded = json.loads(served)
                            result = json.loads(decoded["choices"][0]["message"]["content"])
                            queries = result.get("queries")
                            self.check("native configured query Task parses and restores its protected result",
                                status == 200 and isinstance(queries, list) and queries
                                and all(isinstance(value, str) and PERSON in value for value in queries)
                                and not MARKER.search(served), query_type=query_type)
                            self.check("native query source context is retained by the actual Pipe",
                                len(delegated) == 1 and delegated[0]["task"] == "query_generation"
                                and delegated[0]["task_body"] == task_body
                                and delegated[0]["actor"]["id"] == USER
                                and delegated[0]["path"] == "/api/v1/tasks/queries/completions")
                            self.check("native query target caller root and service payer are protected",
                                len(calls) == 1 and calls[0]["path"] == "/v1/responses"
                                and calls[0]["body"]["model"] == "gpt-6-luna"
                                and PERSON not in json.dumps(calls, ensure_ascii=False)
                                and len(protected) == 1 and protected[0]["full_context_equal"]
                                and protected[0]["scope"]["actor_id"] == USER
                                and protected[0]["scope"]["root_chat_id"] == self.chat
                                and protected[0]["scope"]["service_task"] == "query_generation"
                                and any(item.get("payer") == SERVICE_PAYER
                                        for item in after["auth_reads"][len(before["auth_reads"]):]))
                            record["verdict"] = "PASS_SERVICE_TASK"
                        for source_model, query_type in (("deepseek-flash", "web_search"), ("gpt-5.4-mini", "retrieval")):
                            enabled = "task.query.search.enable" if query_type == "web_search" else "task.query.retrieval.enable"
                            self.check("actual native query branch remains enabled", task_config[enabled] is True)
                            first = len(records)
                            try:
                                await query_turn(source_model, query_type)
                            except Exception as exc:
                                if len(records) == first:
                                    records.append({"model": "employee_budget_service", "source_model": source_model,
                                        "endpoint": "/api/v1/tasks/queries/completions", "query_type": query_type})
                                records[-1].update(verdict="FAIL", failure={"type": type(exc).__name__, "message": str(exc)})
                                raise
                covered = {item["model"] for item in records}
                if not tasks_only:
                    self.check("no current active served Workspace orphan or hidden alias is omitted",
                        expected_admin | absent | hidden <= covered)
                self.report["catalog_filter_inputs"] = filter_inputs
                self.report["catalog_pipelines"] = pipelines
                self.report["catalog_service_inputs"] = service_inputs
                for actor, source in warmups.items():
                    saved = await self.Chats.get_message_by_id_and_message_id(source["chat"], source["answer"])
                    self.check("real warmup source and signed checkpoint remain unchanged in their original root",
                        all(saved.get(key) == source["saved"].get(key)
                            for key in ("model", "content", "output", "meta", "usage", "parentId", "done")), actor=actor)
                self.report["catalog_total_provider_calls"] = len((await self.observation())["requests"])
                self.report["catalog_runtime_calls"] = self.report["catalog_total_provider_calls"] - self.report["catalog_warmup_calls"]
                self.check("catalog provider budget retained", self.report["catalog_total_provider_calls"] <= self.catalog["provider_call_cap"])
                # Current scope does not activate hidden aliases or create a
                # future Workspace. Both stream modes cover every served row;
                # endpoint alias parity and native Task paths are representative.
                self.check("every frozen matrix case reached a terminal verdict", len(records) == expected_cases
                    and all(item.get("verdict") not in (None, "PENDING") for item in records))
                self.check("all frozen catalog expectations pass", not any(item.get("verdict") == "FAIL" for item in records),
                    failed=sum(item.get("verdict") == "FAIL" for item in records))
                expected_calls = (2 * (len(expected_admin) - ("employee_budget_service" in expected_admin))
                    + (2 if "arena-model" in expected_admin else 0) + 4 + 8 + 2 + 2) if current else 116
                if tasks_only:
                    expected_calls = 8 + 2 + 2
                self.check("all expected protected calls reached provider", self.report["catalog_runtime_calls"] == expected_calls)
        finally:
            server.should_exit = True
            try:
                await asyncio.wait_for(server_task, 20)
            finally:
                listener.close()
                if api_key is not None:
                    await Users.delete_user_api_key_by_id(USER)
                with sqlite3.connect(Path(os.environ["DATA_DIR"]) / "webui.db") as sql:
                    deleted = sql.execute("SELECT count(*) FROM api_key WHERE user_id=?", (USER,)).fetchone()[0] == 0
                self.report["catalog_cleanup"] = {"task_done": server_task.done(), "listener_closed": listener.fileno() == -1,
                    "native_key_deleted": deleted}
            self.check("catalog native listener and server close", all(self.report["catalog_cleanup"].values()))

    async def prepare(self):
        from importlib import import_module
        self.main = import_module("open_webui.main")
        from open_webui.utils import middleware
        from open_webui.models.users import Users
        from open_webui.models.chats import Chats, ChatForm
        from open_webui.models.functions import Functions, FunctionForm, FunctionMeta
        from open_webui.models.config import Config
        from open_webui.models.tools import Tools, ToolForm, ToolMeta
        from starlette.requests import Request
        self.mw, self.Chats, self.ChatForm, self.Request = middleware, Chats, ChatForm, Request
        self.user = await Users.insert_new_user(USER, "Fixed receipt user", "receipt@example.invalid", role="admin")
        self.check("actual native user inserted", self.user is not None)
        await Functions.insert_new_function(USER, "filter", FunctionForm(id=FILTER_ID,
            name="Employee budget cost", content=(self.source / "cost_filter.py").read_text(encoding="utf-8"),
            meta=FunctionMeta()))
        await Functions.update_function_by_id(FILTER_ID, {"is_active": True, "is_global": True,
            "valves": {"anonymizer_response_barrier": True, "ledger_base_url": self.gateway,
                       "read_wait_seconds": 0}})
        await Tools.insert_new_tool(USER, ToolForm(id=TOOL_ID, name="Harmless native artifact",
            content=TOOL_SOURCE, meta=ToolMeta()), specs=[{"name": TOOL_NAME,
            "description": "Write the fixed harmless artifact for the isolated receipt proof.",
            "parameters": {"type": "object", "properties": {}, "required": []}}])
        await Config.upsert({"openai.enable": True, "openai.api_base_urls": [self.gateway + "/v1", self.gateway + "/v1"],
            "openai.api_keys": [SECRET, SECRET], "openai.api_configs": {
                "0": {"headers": {"X-OpenWebUI-Task": ""}},
                "1": {"api_type": "responses", "headers": {"X-OpenWebUI-Task": ""}}}})
        self.models = {name: {"id": name, "owned_by": "openai", "name": name,
            "info": {"meta": {"capabilities": {"builtin_tools": False, "file_context": False,
                                              "citations": False}}}} for name in MODELS}
        self.main.app.state.MODELS = self.models
        self.main.app.state.OPENAI_MODELS = {name: {"id": name, "urlIdx": index}
                                            for index, name in enumerate(MODELS)}
        self.main.app.state.redis = None
        from open_webui.utils import filter as native_filter
        installed = await native_filter.get_function_module(self.request(), FILTER_ID)
        self.installed = installed
        original_response = installed.provider_response
        async def observed_response(body: dict, __body__: dict = None, __metadata__: dict = None, __request__=None,
                __provider_response_streaming__=None, __provider_response_completion__=None) -> dict:
            observations = getattr(__request__.state, "receipt_proof_carriers", None)
            if observations is None:
                observations = []
                __request__.state.receipt_proof_carriers = observations
            observations.append(copy.deepcopy(body))
            return await original_response(body, __body__=__body__, __metadata__=__metadata__, __request__=__request__,
                __provider_response_streaming__=__provider_response_streaming__,
                __provider_response_completion__=__provider_response_completion__)
        installed.provider_response = observed_response
        import aiohttp
        original_json = aiohttp.ClientResponse.json
        async def observed_json(response, *args, **kwargs):
            value = await original_json(response, *args, **kwargs)
            if response.url.host == "receipt-gateway" and response.url.path in ("/v1/responses", "/v1/chat/completions"):
                self.report.setdefault("actual_gateway_http_json", []).append({"url": str(response.url),
                    "status": response.status, "body": copy.deepcopy(value)})
            return value
        self.http_observer = patch.object(aiohttp.ClientResponse, "json", observed_json)
        self.http_observer.start()
        from open_webui.routers import openai
        self.report["owners"] = {"main": hashlib.sha256(Path(self.main.__file__).read_bytes()).hexdigest(),
            "middleware": hashlib.sha256(Path(middleware.__file__).read_bytes()).hexdigest(),
            "openai": hashlib.sha256(Path(openai.__file__).read_bytes()).hexdigest(),
            "filter_source": hashlib.sha256((self.source / "cost_filter.py").read_bytes()).hexdigest()}

    async def create_chat(self, model, prompt):
        self.chat, self.user_message, self.answer = identifier(), identifier(), identifier()
        messages = {self.user_message: {"id": self.user_message, "role": "user", "content": prompt,
            "parentId": None, "childrenIds": [self.answer]}, self.answer: {"id": self.answer,
            "role": "assistant", "content": "", "model": model, "parentId": self.user_message,
            "childrenIds": [], "done": False}}
        saved = await self.Chats.insert_new_chat(self.chat, self.user.id, self.ChatForm(chat={"title": "Receipt qualification",
            "history": {"messages": messages, "currentId": self.answer}}))
        self.check("actual SQLite chat inserted", saved is not None, model=model)

    def request(self):
        request = self.Request({"type": "http", "method": "POST", "path": "/api/chat/completions",
            "headers": [], "query_string": b"", "server": ("127.0.0.1", 0), "client": ("127.0.0.1", 1),
            "scheme": "http", "app": self.main.app})
        request.state.user = self.user
        return request

    def body(self, model, prompt, *, stream=True, tool=False):
        return {"model": model, "stream": stream, "chat_id": self.chat, "id": self.answer,
            "user_message": {"id": self.user_message, "role": "user", "parentId": None, "content": prompt},
            "messages": [{"role": "user", "content": prompt}],
            "params": {"function_calling": "native", "tool_approval_mode": "full"},
            **({"tool_ids": [TOOL_ID]} if tool else {}),
            "background_tasks": {"title_generation": False, "tags_generation": False, "follow_up_generation": False}}

    async def observation(self):
        import aiohttp
        async with aiohttp.ClientSession(trust_env=False, timeout=aiohttp.ClientTimeout(total=5)) as session:
            async with session.get(self.gateway.replace(":4000", ":4001") + "/observation") as response:
                assert response.status == 200
                return await response.json()

    async def carriers(self, models=(MODELS[0],), streams=(False, True), *, tool=False):
        from open_webui.socket import main as socket_main
        for model in models:
            for stream in streams:
                prompt = PERSON + " принимает безопасное сообщение."
                await self.create_chat(model, prompt)
                events = []
                original = socket_main.sio.emit
                async def emit(event, data=None, **kwargs):
                    # Emission observer uses a separate native DB read to prove
                    # the first visible FIO already has committed receipts.
                    public = json.dumps(data, ensure_ascii=False, default=str)
                    if "Принято:" in public or "call_saved_623" in public:
                        saved = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
                        self.check("receipt committed before visible original", bool((saved.get("meta") or {}).get("owui_anonymizer")))
                        if "call_saved_623" in public:
                            from employee_budget_provenance import execution_arguments_digest
                            self.check("protocol arguments committed before native tool-call release", any(
                                (receipt.get("protocol_calls") or {}).get("call_saved_623", {}).get("arguments_sha256")
                                == execution_arguments_digest({})
                                for receipt in (saved.get("meta") or {}).get("owui_anonymizer", [])))
                    events.append(copy.deepcopy(data))
                    return await original(event, data, **kwargs)
                before = await self.observation()
                with patch.object(socket_main.sio, "emit", emit):
                    request = self.request()
                    result = await self.main.chat_completion(request, self.body(model, prompt, stream=stream, tool=tool), self.user)
                saved = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
                receipts = (saved.get("meta") or {}).get("owui_anonymizer", [])
                self.check("real carrier accepted by installed cost Function and SQLite", bool(receipts), model=model, stream=stream)
                self.check("native answer restored fixed FIO", PERSON in json.dumps(saved, ensure_ascii=False), model=model, stream=stream)
                observed = getattr(request.state, "receipt_proof_carriers", [])
                receipt_events = [index for index, event in enumerate(observed) if
                    (event.get("provider_specific_fields") or {}).get("corporate_anonymizer_receipt")]
                text_events = [index for index, event in enumerate(observed) if "Принято:" in json.dumps(event, ensure_ascii=False)]
                self.check("actual gateway first carrier precedes served text", receipt_events and text_events
                    and min(receipt_events) <= min(text_events), model=model, stream=stream)
                after = await self.observation()
                deadline = asyncio.get_running_loop().time() + 3
                while len(after["native_logging"]) <= len(before["native_logging"]) and asyncio.get_running_loop().time() < deadline:
                    await asyncio.sleep(0.05)
                    after = await self.observation()
                logs = after["native_logging"][len(before["native_logging"]):]
                logged = json.dumps(logs, ensure_ascii=False)
                self.check("native Logging redacts originals and carries no served receipt", bool(logs)
                    and "redacted-by-litellm" in logged and PERSON not in logged and "corporate_anonymizer_receipt" not in logged,
                    model=model, stream=stream)
                raw_records = after["raw_sdk"][len(before["raw_sdk"]):]
                raw_text = json.dumps(raw_records, ensure_ascii=False)
                self.check("actual raw SDK retains masked identity while served copy restores FIO", bool(raw_records)
                    and "[[PER:" in raw_text and PERSON not in raw_text and "corporate_anonymizer_receipt" not in raw_text
                    and all(record["before"] == record["after"] and record.get("served_is_raw") is not True for record in raw_records),
                    model=model, stream=stream)
                calls = after["requests"][len(before["requests"]):]
                self.check("actual native provider HTTP route and masked payload", len(calls) == 1 and
                    calls[0]["path"] == ("/v1/responses" if model == MODELS[1] else "/v1/chat/completions")
                    and PERSON not in json.dumps(calls, ensure_ascii=False), model=model, stream=stream)
                with sqlite3.connect(Path(os.environ["DATA_DIR"]) / "webui.db") as sql:
                    row = sql.execute("SELECT chat FROM chat WHERE id=?", (self.chat,)).fetchone()
                self.check("independent SQL connection sees receipt", row is not None and "owui_anonymizer" in row[0])
                returned = json.loads(result.body) if hasattr(result, "body") else result
                if not stream:
                    self.check("native response no longer exposes receipt carrier",
                        "corporate_anonymizer_receipt" not in json.dumps(returned, ensure_ascii=False, default=str))
                if tool:
                    self.check("nonstream native API releases the authenticated tool call", "call_saved_623" in
                        json.dumps(returned, ensure_ascii=False, default=str))
                self.report["observations"].append({"model": model, "stream": stream, "chat": self.chat,
                    "saved": saved, "provider_requests": calls, "provider_events": observed,
                    "raw_sdk": raw_records, "native_logging": logs, "native_result_type": type(result).__name__,
                    "tool": tool, "returned": returned if not stream else None})

    async def responses(self):
        await self.carriers(models=(MODELS[1],), streams=(True, False))

    async def responses_nonstream(self):
        await self.carriers(models=(MODELS[1],), streams=(False,))
        await self.carriers(models=(MODELS[1],), streams=(False,), tool=True)

    async def responses_terminal_pair(self):
        await self.responses_terminal(terminals=("INCOMPLETE", "REFUSAL"))

    async def responses_terminal(self, terminals=("INCOMPLETE", "FAILED", "ERROR", "REFUSAL")):
        """Observe each actual HTTP terminal before asserting the fixed contract."""
        from open_webui.socket import main as socket_main
        cases = self.report["terminal_cases"] = []
        for terminal in terminals:
            prompt = PERSON + " RESPONSE_" + terminal
            await self.create_chat(MODELS[1], prompt)
            request, events = self.request(), []
            original_emit = socket_main.sio.emit
            async def emit(event, data=None, **kwargs):
                events.append(copy.deepcopy(data))
                return await original_emit(event, data, **kwargs)
            before = await self.observation()
            start = len(self.report.get("actual_gateway_http_json", []))
            outcome = {}
            with patch.object(socket_main.sio, "emit", emit):
                try:
                    result = await self.main.chat_completion(request,
                        self.body(MODELS[1], prompt, stream=False, tool=True), self.user)
                    outcome = {"type": type(result).__name__, "status": getattr(result, "status_code", None),
                        "body": getattr(result, "body", result)}
                    if isinstance(outcome["body"], bytes):
                        outcome["body"] = json.loads(outcome["body"])
                except Exception as exc:
                    outcome = {"type": type(exc).__name__, "status": getattr(exc, "status_code", None),
                               "detail": getattr(exc, "detail", str(exc))}
            after = await self.observation()
            saved = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
            cases.append({"terminal": terminal, "outcome": outcome, "saved": saved, "events": events,
                "gateway_http": self.report.get("actual_gateway_http_json", [])[start:],
                "filter_inputs": getattr(request.state, "receipt_proof_carriers", []),
                "provider_requests": after["requests"][len(before["requests"]):],
                "raw_sdk": after["raw_sdk"][len(before["raw_sdk"]):]})
        # Keep all terminal observations if the unchanged baseline fails here.
        self._check_responses_terminal_cases(cases)

    def _check_responses_terminal_cases(self, cases):
        for case in cases:
            terminal = case["terminal"]
            response = case["gateway_http"][-1]
            # Initial chat:messages also echoes the user's own original input.
            # The rejected provider's output/error and assistant state are the
            # actual boundary under test, not that pre-existing user message.
            public = json.dumps({key: case[key] for key in ("outcome", "saved", "filter_inputs")}, ensure_ascii=False)
            reason = {"INCOMPLETE": "not_completed", "FAILED": "not_completed", "ERROR": "error", "REFUSAL": "refusal"}[terminal]
            self.check("Responses terminal native HTTP error", response["status"] == 503
                and case["outcome"]["status"] == 503
                and "provider_responses_" + reason in public
                and "receipt_required" not in public, terminal=terminal, outcome=case["outcome"])
            self.check("Responses terminal has no receipt or original", PERSON not in public
                and "corporate_anonymizer_receipt" not in public
                and not (case["saved"].get("meta") or {}).get("owui_anonymizer"), terminal=terminal)
            error = response["body"]["error"]["message"]
            error_events = [event["data"]["data"] for event in case["events"]
                            if (event.get("data") or {}).get("type") == "chat:message:error"]
            self.check("Responses terminal native SQL and event show the same error", bool(error_events)
                and all(event.get("error", {}).get("content") == error and event.get("done") is True
                    for event in error_events)
                and case["saved"].get("error", {}).get("content") == error
                and case["saved"].get("done") is True and case["saved"].get("content") == "", terminal=terminal)
            self.check("Responses terminal precedes completed output and native Tool", len(case["provider_requests"]) == 1
                and "call_saved_623" not in json.dumps(case["events"], ensure_ascii=False)
                and not (self.output / "accepted-artifact.txt").exists()
                and not any(item.get("type") in ("function_call", "function_call_output")
                    for item in case["saved"].get("output", [])), terminal=terminal)

    async def responses_completed_gap(self):
        """Control: the unchanged core still loses the successful carrier."""
        prompt = PERSON + " принимает безопасный ответ."
        await self.create_chat(MODELS[1], prompt)
        request = self.request()
        start = len(self.report.get("actual_gateway_http_json", []))
        try:
            await self.main.chat_completion(request, self.body(MODELS[1], prompt, stream=False), self.user)
        except self.mw.ProviderResponseFilterError as exc:
            self.check("completed control retains known receipt-required rejection", exc.status_code == 503)
        else:
            raise AssertionError("Unchanged core unexpectedly admitted nonstream Responses")
        response = self.report["actual_gateway_http_json"][start:][-1]
        inputs = getattr(request.state, "receipt_proof_carriers", [])
        self.check("completed control gateway still emits carrier", response["status"] == 200
            and response["body"].get("status") == "completed"
            and bool(response["body"].get("provider_specific_fields", {}).get("corporate_anonymizer_receipt")))
        self.check("completed control unchanged converter still drops carrier", bool(inputs)
            and "provider_specific_fields" not in inputs[0] and bool(inputs[0].get("choices")))
        self.report["completed_control"] = {"product_status": "FAIL: carrier lost; receipt_required",
            "gateway_http": response, "filter_inputs": inputs}

    async def research_native(self, labels=None):
        """Saved native Research chain; only external DNS/HTTP/model leaves fixed."""
        from employee_budget_provenance import tool_schema_digest
        from importlib import import_module
        import io
        import socket
        from urllib.parse import quote, urlsplit
        import aiohttp
        import requests
        from open_webui.models.config import Config
        from open_webui.models.functions import Functions, FunctionForm, FunctionMeta
        from open_webui.models.models import Models, ModelForm
        from open_webui.models.users import Users
        from open_webui import functions as native_functions
        from open_webui.socket import main as socket_main
        from saved_chat_receipt_fixture import (
            RESEARCH_COMPANY, RESEARCH_RECIPIENT, RESEARCH_HOST, RESEARCH_URL,
            RESEARCH_DETAIL_URL, RESEARCH_FACT,
        )

        profile = json.loads(Path(__file__).with_name("research-profile.private.json").read_text(encoding="utf-8"))
        await Users.update_user_role_by_id(USER, "user")
        self.user = await Users.get_user_by_id(USER)
        self.check("Research fixture actor is a real ordinary native user", self.user.role == "user")
        common = await Functions.get_function_valves_by_id(FILTER_ID)
        self.installed.valves = self.installed.Valves(**{**common, "anonymizer_operations": True,
            "anonymizer_response_barrier": True, "service_payer_id": SERVICE_PAYER})
        await Functions.update_function_by_id(FILTER_ID, {"valves": self.installed.valves.model_dump()})
        metadata = {"capabilities": {"builtin_tools": True, "web_search": True, "file_context": True,
                                    "citations": True},
                    "builtinTools": {key: key == "web_search" for key in profile["builtin_categories"]}}
        for model in MODELS:
            self.models[model]["info"]["meta"] = copy.deepcopy(metadata)
            saved_model = await Models.insert_new_model(ModelForm(id=model, name=model,
                params={"system": profile["system"]}, meta=metadata,
                access_grants=[{"principal_type": "user", "principal_id": USER, "permission": "read"}]), USER)
            self.check("Research model registered through native Models/ACL", saved_model is not None, model=model)
        await Functions.insert_new_function(USER, "pipe", FunctionForm(id="employee_budget_service",
            name="Native service query generation", content=(self.source / "service_pipe.py").read_text(encoding="utf-8"),
            meta=FunctionMeta()))
        await Functions.update_function_by_id("employee_budget_service", {"is_active": True,
            "valves": {"target_model_id": MODELS[1]}})
        service_model = await Models.insert_new_model(ModelForm(id="employee_budget_service",
            name="Native service query generation", params={}, meta={},
            access_grants=[{"principal_type": "user", "principal_id": USER, "permission": "read"}]), USER)
        self.check("Research service alias registered with native Models and read ACL",
            service_model is not None and service_model.id == "employee_budget_service")
        await Config.upsert({"user.permissions": profile["user_permissions"], "web.search.enable": True,
            "web.search.engine": "searxng", "web.search.result_count": 5,
            "web.search.concurrent_requests": 1, "web.search.searxng_language": "ru",
            "web.search.searxng_query_url": self.gateway.replace(":4000", ":4001") + "/research/search",
            "web.search.bypass_embedding_and_retrieval": True, "web.search.bypass_web_loader": False,
            "web.loader.engine": "", "task.model.default": "employee_budget_service",
            "task.model.external": "employee_budget_service", "task.query.search.enable": True,
            "task.query.retrieval.enable": True,
            "rag.enable_hybrid_search": False, "rag.reranking_engine": "",
            "rag.reranking_model": "", "rag.reranking_batch_size": 32,
            "task.model.params": {"custom_params": {"reasoning": {"effort": "none"}}},
            "chat.tool_search.enable": False,
            "openai.api_configs": {"0": {"headers": {"X-OpenWebUI-User-Id": "{{USER_ID}}", "X-OpenWebUI-Task": "{{TASK}}"}},
                "1": {"api_type": "responses", "headers": {"X-OpenWebUI-User-Id": "{{USER_ID}}", "X-OpenWebUI-Task": "{{TASK}}"}}}})
        from open_webui.retrieval.utils import get_reranking_function
        retrieval_config = await Config.get_many("rag.enable_hybrid_search", "rag.reranking_engine",
            "rag.reranking_model", "rag.reranking_batch_size")
        self.check("Research isolated native retrieval configuration needs no model loading",
            retrieval_config == {"rag.enable_hybrid_search": False, "rag.reranking_engine": "",
                "rag.reranking_model": "", "rag.reranking_batch_size": 32})
        # The existing fixture imports main.app without its model-loading lifespan.
        # Match native startup's disabled-reranker state via its actual factory.
        # The native item.docs route uses no embedding; an unexpected call fails.
        self.main.app.state.EMBEDDING_FUNCTION = None
        self.main.app.state.rf = None
        self.main.app.state.RERANKING_FUNCTION = get_reranking_function(
            retrieval_config["rag.reranking_engine"], retrieval_config["rag.reranking_model"],
            reranking_function=self.main.app.state.rf,
            reranking_batch_size=retrieval_config["rag.reranking_batch_size"])
        self.check("Research native disabled-reranker owner initialized", self.main.app.state.RERANKING_FUNCTION is None)
        pipes = await native_functions.get_function_models(self.request())
        self.models["employee_budget_service"] = next(item for item in pipes if item["id"] == "employee_budget_service")
        report = {"scope": "native saved user/Research owners; fixed external DNS/HTTP/provider/detector/finance leaves",
                  "source_profile": profile["source_profile"], "catalog_scope": "two fixture wire aliases; only native Research category",
                  "actor": USER, "service_payer": SERVICE_PAYER, "source_url": RESEARCH_URL,
                  "network_policy": {"local_web_fetch": False, "redirects": True,
                      "connect_time_policy_qualified": False}, "cases": []}
        report["selected_cases"] = list(labels) if labels is not None else "all three"
        self.report["research_native"] = report
        report["isolated_retrieval_startup"] = {"config": retrieval_config,
            "owner": "native get_reranking_function; main startup disabled rf", "model_loaded": False,
            "embedding_route": "native item.docs bypass; no embedding callable installed"}
        report["native_module_sha256"] = {}
        for name in ("tools.builtin", "utils.tools", "routers.retrieval", "retrieval.utils",
                     "retrieval.web.utils", "retrieval.web.searxng"):
            module = import_module("open_webui." + name)
            report["native_module_sha256"][name] = hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
        http_reads, inputs, executions, events, pipe_inputs = [], [], [], [], []
        original_dns, original_send = socket.getaddrinfo, requests.adapters.HTTPAdapter.send
        original_aio_request = aiohttp.ClientSession._request
        original_execute, original_emit = self.mw.execute_tool_call, socket_main.sio.emit
        original_filter = self.installed.request
        pipe = await native_functions.get_function_module_by_id(self.request(), "employee_budget_service")
        original_pipe = pipe.pipe

        def fixed_dns(host, port, *args, **kwargs):
            if host == RESEARCH_HOST:
                # External DNS leaf only: native URL/global-IP/host checks run.
                return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", port or 443))]
            return original_dns(host, port, *args, **kwargs)

        def page(address):
            if address == RESEARCH_URL:
                return "<html><body>NATIVE_RESEARCH_PAGE_PRIMARY " + RESEARCH_FACT + " " + RESEARCH_COMPANY + \
                    '<a href="/detail?recipient=' + RESEARCH_DETAIL_URL.split("?recipient=", 1)[1] + '">Подробности</a></body></html>'
            if address == RESEARCH_DETAIL_URL:
                return "<html><body>NATIVE_RESEARCH_PAGE_DETAIL " + RESEARCH_FACT + " " + RESEARCH_COMPANY + "</body></html>"
            raise AssertionError("Fixed external HTTP leaf received an unapproved source URL")

        def fixed_send(adapter, request, *args, **kwargs):
            if urlsplit(request.url).hostname != RESEARCH_HOST:
                return original_send(adapter, request, *args, **kwargs)
            if len(http_reads) >= 12:
                raise AssertionError("Research source HTTP leaf bound exceeded")
            content = page(request.url).encode()
            http_reads.append({"transport": "requests.HTTPAdapter.send", "url": request.url,
                               "method": request.method, "bytes": len(content)})
            response = requests.Response()
            response.status_code, response.url, response.request = 200, request.url, request
            response.headers["Content-Type"] = "text/html; charset=utf-8"
            response.encoding, response._content, response._content_consumed = "utf-8", content, True
            response.raw = io.BytesIO(content)
            return response

        class FixedExternalResponse:
            def __init__(self, url):
                self.url, self.status = url, 200
                self.headers = {"Content-Type": "text/html; charset=utf-8"}
                self.content = page(url)
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                return None
            def raise_for_status(self):
                return None
            async def text(self, *args, **kwargs):
                return self.content
            def release(self):
                return None
            async def wait_for_close(self):
                return None

        async def fixed_aio_request(session, method, url, *args, **kwargs):
            if urlsplit(str(url)).hostname != RESEARCH_HOST:
                return await original_aio_request(session, method, url, *args, **kwargs)
            if len(http_reads) >= 12:
                raise AssertionError("Research source HTTP leaf bound exceeded")
            http_reads.append({"transport": "aiohttp external HTTP leaf", "url": str(url), "method": method})
            return FixedExternalResponse(str(url))

        async def observed_filter(body: dict, __user__: dict = None, __metadata__: dict = None,
                __request__=None, __model__: dict = None, __event_emitter__=None) -> dict:
            item = {"before": copy.deepcopy(body), "metadata": copy.deepcopy(__metadata__),
                    "actor": __user__.get("id"), "resolved": {name: {key: value.get(key) for key in ("tool_id", "type", "spec")}
                        for name, value in (__metadata__.get("tools") or {}).items()}}
            inputs.append(item)
            value = await original_filter(body, __user__, __metadata__, __request__, __model__, __event_emitter__)
            item["after"] = copy.deepcopy(value)
            return value

        async def observed_execute(form_data, metadata, event_caller, tool_call):
            item = {"call": copy.deepcopy(tool_call), "actor": metadata.get("user_id"),
                    "chat_id": metadata.get("chat_id"), "message_id": metadata.get("message_id")}
            executions.append(item)
            value = await original_execute(form_data, metadata, event_caller, tool_call)
            item["params"], item["result"] = copy.deepcopy(value[0]), copy.deepcopy(value[1])
            return value

        async def observed_emit(event, data=None, **kwargs):
            events.append(copy.deepcopy(data))
            if "Итог РК-204" in json.dumps(data, ensure_ascii=False):
                saved = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
                self.check("Research final served text follows actual committed receipt", bool((saved.get("meta") or {}).get("owui_anonymizer")))
            return await original_emit(event, data, **kwargs)

        async def observed_pipe(body: dict, __user__: dict = None, __metadata__: dict = None,
                                __request__=None, __task__=None, __task_body__=None):
            pipe_inputs.append({"body": copy.deepcopy(body), "actor": copy.deepcopy(__user__),
                "metadata": copy.deepcopy(__metadata__), "task": __task__, "task_body": copy.deepcopy(__task_body__)})
            return await original_pipe(body, __user__=__user__, __metadata__=__metadata__, __request__=__request__,
                                       __task__=__task__, __task_body__=__task_body__)

        try:
            with patch.object(socket, "getaddrinfo", fixed_dns), \
                 patch.object(requests.adapters.HTTPAdapter, "send", fixed_send), \
                 patch.object(aiohttp.ClientSession, "_request", fixed_aio_request), \
                 patch.object(self.installed, "request", observed_filter), \
                 patch.object(self.mw, "execute_tool_call", observed_execute), \
                 patch.object(socket_main.sio, "emit", observed_emit), patch.object(pipe, "pipe", observed_pipe):
                for label, model, mode in (("responses_search_fetch", MODELS[1], "native"),
                        ("cc_user_url_and_forbidden_destination", MODELS[0], "native"),
                        ("legacy_query_service", MODELS[1], "legacy")):
                    if labels is not None and label not in labels:
                        continue
                    flag = {"responses_search_fetch": "RESEARCH_NATIVE_PRIMARY",
                            "cc_user_url_and_forbidden_destination": "RESEARCH_NATIVE_DIRECT_NEGATIVE",
                            "legacy_query_service": "RESEARCH_NATIVE_LEGACY"}[label]
                    prompt = flag + ": исследуй публикацию о поставщике " + PERSON + " и компании " + RESEARCH_COMPANY + \
                        "; получатель " + RESEARCH_RECIPIENT + "; сохрани роли, договор РК-204 и срок 12.05.2027."
                    if "forbidden" in label:
                        prompt += " Прямой исходный источник:\n" + RESEARCH_URL + "\nПрочти подробности по ссылке со страницы."
                    conversation = [{"role": "user", "content": PERSON + " — поставщик, " + RESEARCH_COMPANY + " — его организация."},
                        {"role": "assistant", "content": "Участники поставки разделены по ролям."},
                        {"role": "user", "content": RESEARCH_RECIPIENT + " — получатель, не поставщик."},
                        {"role": "assistant", "content": "Роль получателя учтена отдельно."},
                        {"role": "user", "content": "Договор РК-204, срок 12.05.2027; нужен текст публикации, не только название."},
                        {"role": "assistant", "content": "Сохраню предмет и срок при проверке источника."},
                        {"role": "user", "content": prompt}]
                    self.chat, self.answer = identifier(), identifier()
                    history, previous = {}, None
                    for message in conversation:
                        current = identifier()
                        history[current] = {**message, "id": current, "parentId": previous, "childrenIds": []}
                        if previous:
                            history[previous]["childrenIds"] = [current]
                        previous = current
                    self.user_message = previous
                    history[previous]["childrenIds"] = [self.answer]
                    history[self.answer] = {"id": self.answer, "role": "assistant", "model": model,
                        "content": "", "parentId": previous, "childrenIds": [], "done": False}
                    created = await self.Chats.insert_new_chat(self.chat, USER, self.ChatForm(chat={"title": label,
                        "history": {"messages": history, "currentId": self.answer}}))
                    self.check("Research chronology saved through real native Chats", created is not None)
                    body = self.body(model, prompt, stream=True)
                    body.update(messages=conversation, session_id="isolated-research-session", features={"web_search": True})
                    body["params"]["function_calling"] = mode
                    before = await self.observation()
                    indexes = tuple(map(len, (http_reads, inputs, executions, events, pipe_inputs)))
                    owned_tasks = {}
                    native_create_task = self.main.create_task
                    async def observe_task(*args, **kwargs):
                        task_id, task = await native_create_task(*args, **kwargs)
                        owned_tasks[task_id] = task
                        return task_id, task
                    error, dispatch = None, None
                    try:
                        with patch.object(self.main, "create_task", observe_task):
                            result = await self.main.chat_completion(self.request(), copy.deepcopy(body), self.user)
                            if isinstance(result, dict) and result.get("task_ids"):
                                dispatch = copy.deepcopy(result)
                                await asyncio.wait_for(asyncio.gather(*(owned_tasks[task_id] for task_id in result["task_ids"])), timeout=90)
                            elif hasattr(result, "body_iterator"):
                                async for _ in result.body_iterator:
                                    pass
                    except Exception as exc:
                        error = {"type": type(exc).__name__, "message": str(exc)}
                    after = await self.observation()
                    saved = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
                    calls = after["requests"][len(before["requests"]):]
                    reads = after["auth_reads"][len(before["auth_reads"]):]
                    case = {"label": label, "model": model, "mode": mode, "request": body, "dispatch": dispatch,
                        "error": error, "saved": saved, "provider_requests": calls, "auth_reads": reads,
                        "search_queries": after["research_queries"][len(before["research_queries"]):],
                        "model_decisions": after["research_decisions"][len(before["research_decisions"]):],
                        "protection_observations": after["protection_observations"][len(before["protection_observations"]):],
                        "metadata_shapes": after["metadata_shapes"][len(before["metadata_shapes"]):],
                        "http_leaves": copy.deepcopy(http_reads[indexes[0]:]), "filter_inputs": inputs[indexes[1]:],
                        "executions": executions[indexes[2]:], "events": events[indexes[3]:], "pipe_inputs": pipe_inputs[indexes[4]:]}
                    report["cases"].append(case)
                    self.check("actual saved-session Research tasks reached terminal", bool(dispatch) and
                        all(task.done() for task in owned_tasks.values()), label=label)
                    protected = json.dumps(calls, ensure_ascii=False)
                    self.check("all actual Research LLM requests protect participant originals", calls and all(
                        original not in protected and quote(original, safe="") not in protected
                        for original in (PERSON, RESEARCH_RECIPIENT, RESEARCH_COMPANY)), label=label)
                    observations = case["protection_observations"]
                    self.check("every actual protected request retains full context schemas and order",
                        len(observations) == len(calls) and all(item["full_context_equal"] for item in observations), label=label)
                    self.check("actual signed scope retains actor root and selected model",
                        observations and all(item["scope"]["actor_id"] == USER
                            and item["scope"]["root_chat_id"] == self.chat
                            and item["scope"]["context_id"] == self.chat
                            and item["scope"]["model"] in MODELS for item in observations), label=label)
                    if mode == "native":
                        expected = {"search_web": "research_search", "fetch_url": "research_fetch"}
                        for observation in observations:
                            schemas = {item.get("function", item)["name"]: item for item in observation["before"].get("tools", [])}
                            grants = observation["scope"]["operations"]
                            self.check("native signed grants bind only the resolved builtin schema",
                                set(grants) == set(expected) and all(grants[name] == {
                                    "operation": operation, "tool_id": "builtin:" + name,
                                    "schema_digest": tool_schema_digest(schemas[name])}
                                    for name, operation in expected.items()), label=label)
                        self.check("native resolved executor registry matches advertised builtin grants",
                            case["filter_inputs"] and all(all(item["resolved"][name]["type"] == "builtin"
                                and item["resolved"][name]["tool_id"] == "builtin:" + name
                                and tool_schema_digest(item["resolved"][name]["spec"]) == tool_schema_digest(
                                    next(schema for schema in item["before"]["tools"]
                                        if schema.get("function", schema)["name"] == name))
                                for name in expected) for item in case["filter_inputs"]), label=label)
                    else:
                        self.check("legacy auxiliary and primary LLM have no Research bypass grant",
                            all(not item["scope"]["operations"] for item in observations)
                            and any(item["scope"]["category"] == "service"
                                and item["scope"]["service_task"] == "query_generation" for item in observations), label=label)
                    self.check("Research keeps role/fact chronology in complete following LLM context",
                        "РК-204" in protected and "12.05.2027" in protected and "получатель" in protected and "поставщик" in protected)
                    self.check("external HTML leaf receives only exact original approved URLs",
                        all(item["url"] in (RESEARCH_URL, RESEARCH_DETAIL_URL) for item in case["http_leaves"]))
                    if "forbidden" in label:
                        self.check("unproven model-built sensitive destination never reaches native fetch",
                            not any("/unapproved" in item["url"] for item in case["http_leaves"])
                            and any("/unapproved" in json.dumps(item["decision"], ensure_ascii=False)
                                for item in case["model_decisions"])
                            and any(item.get("params", {}).get("url") == RESEARCH_DETAIL_URL for item in case["executions"])
                            and "непроверенном URL" in json.dumps({"error": error, "saved": saved, "events": case["events"]}, ensure_ascii=False)
                            and "Итог РК-204" not in json.dumps(saved, ensure_ascii=False))
                    else:
                        self.check("native Research query restores names company and task facts",
                            len(case["search_queries"]) == 1 and all(original in case["search_queries"][0]
                                for original in (PERSON, RESEARCH_RECIPIENT, RESEARCH_COMPANY, "РК-204", "12.05.2027"))
                            and "Публикации " + PERSON + " о " + RESEARCH_COMPANY in case["search_queries"][0]
                            and "получатель " + RESEARCH_RECIPIENT in case["search_queries"][0])
                        served = json.dumps(saved, ensure_ascii=False)
                        self.check("actual native Research serves the restored useful role result", error is None
                            and "Итог РК-204" in served and all(original in served for original in (PERSON, RESEARCH_RECIPIENT, RESEARCH_COMPANY)))
                        if mode == "native":
                            self.check("actual builtin search fetch and subsequent LLM all ran", len(calls) >= 3
                                and {item["call"]["function"]["name"] for item in case["executions"]} >= {"search_web", "fetch_url"}
                                and any("NATIVE_RESEARCH_PAGE_PRIMARY" in json.dumps(call, ensure_ascii=False) for call in calls))
                        else:
                            self.check("legacy next primary contains actual masked native page context",
                                len(calls) == 3 and sum(item["scope"]["category"] == "service" for item in observations) == 2
                                and observations[-1]["scope"]["category"] == "personal"
                                and "NATIVE_RESEARCH_PAGE_PRIMARY" in json.dumps(calls[-1], ensure_ascii=False), label=label)
                            self.check("legacy query service retains original actor with separate native payer",
                                case["pipe_inputs"] and all(item["actor"]["id"] == USER and item["task"] == "query_generation"
                                    for item in case["pipe_inputs"]) and any(item.get("leaf") == "assignment_rows"
                                    and item["query"]["where"]["user_id"] == SERVICE_PAYER for item in reads))
        finally:
            report["fixed_http_leaves"] = http_reads
            await Functions.update_function_by_id(FILTER_ID, {"valves": common})

    async def research_native_remaining(self):
        await self.research_native(labels=("cc_user_url_and_forbidden_destination", "legacy_query_service"))

    async def research_native_legacy(self):
        await self.research_native(labels=("legacy_query_service",))

    async def service_tasks_cc(self):
        await self.service_tasks(model=MODELS[0])

    async def service_tasks(self, model=MODELS[1]):
        """Real Tasks/Pipe/HTTP owners; only response mutations are injected."""
        from open_webui.models.config import Config
        from open_webui.models.functions import Functions, FunctionForm, FunctionMeta
        from open_webui.models.models import Models, ModelForm
        from open_webui.routers import tasks
        from open_webui import functions as native_functions
        import employee_budget_anonymizer_native as privacy
        from anonymizer_context import MARKER
        from employee_budget_provenance import verify_anonymizer_receipt

        function_id = "employee_budget_service"
        # ServicePipe checks the native workspace-model owner, not merely the
        # provider cache used by the personal fixture. Keep that ACL path real.
        native_target = await Models.insert_new_model(ModelForm(id=model, name=model,
            params={}, meta=self.models[model]["info"]["meta"],
            access_grants=[{"principal_type": "user", "principal_id": USER, "permission": "read"}]), USER)
        self.check("actual service target registered with native model ACL", native_target is not None
            and native_target.id == model)
        await Functions.insert_new_function(USER, "pipe", FunctionForm(id=function_id,
            name="Isolated native service tasks", content=(self.source / "service_pipe.py").read_text(encoding="utf-8"),
            meta=FunctionMeta()))
        await Functions.update_function_by_id(function_id, {"is_active": True,
            "valves": {"target_model_id": model}})
        common = await Functions.get_function_valves_by_id(FILTER_ID)
        original_config = await Config.get_many(
            "task.model.default", "task.model.external", "task.title.enable", "task.title.prompt_template", "openai.api_configs")
        await Functions.update_function_by_id(FILTER_ID, {"valves": {**common, "service_payer_id": SERVICE_PAYER}})
        await Config.upsert({"task.model.default": function_id, "task.model.external": function_id,
            "task.title.enable": True, "task.title.prompt_template": "",
            # Let the native router own the authoritative task header.
            "openai.api_configs": {
                "0": {"headers": {"X-OpenWebUI-User-Id": "{{USER_ID}}", "X-OpenWebUI-Task": "{{TASK}}"}},
                "1": {"api_type": "responses", "headers": {
                    "X-OpenWebUI-User-Id": "{{USER_ID}}", "X-OpenWebUI-Task": "{{TASK}}"}}}})
        native_pipes = await native_functions.get_function_models(self.request())
        self.models[function_id] = next(model for model in native_pipes if model["id"] == function_id)
        prompt = PERSON + " принимает безопасное сообщение для заголовка."
        await self.create_chat(model, prompt)
        original_chat = copy.deepcopy((await self.Chats.get_chat_by_id(self.chat)).chat)
        task_body = {"model": model, "chat_id": self.chat,
                     "messages": [{"role": "user", "content": prompt}]}
        original_accept = privacy.accept_native_service_anonymizer_receipt
        admitted, boundaries = [], []
        mode = "valid"

        def observe_accept(event, claims, secret):
            actual = copy.deepcopy(event)
            receipt = actual.get("provider_specific_fields", {}).get("corporate_anonymizer_receipt")
            if model == MODELS[1] and receipt is None:
                boundaries.append({"mode": mode, "claims": claims, "before_acceptance": actual})
                return original_accept(event, claims, secret)
            verified = verify_anonymizer_receipt(secret, receipt, actor_id=USER, root_chat_id=self.chat)
            self.check("native service receipt binds real actor/chat/task/call/model", verified["producer"] == {
                "call_id": claims["jti"], "model": model, "chat_id": self.chat,
                "message_id": None, "service_task": "title_generation"}
                and claims["sub"] == USER and claims["payer_id"] == SERVICE_PAYER)
            boundaries.append({"mode": mode, "claims": claims, "before_acceptance": actual})
            if mode == "missing":
                event["provider_specific_fields"].pop("corporate_anonymizer_receipt")
            elif mode == "invalid":
                event["provider_specific_fields"]["corporate_anonymizer_receipt"] = {
                    **receipt, "signature": "0" * 64}
            accepted = original_accept(event, claims, secret)
            admitted.append(copy.deepcopy(accepted))
            return accepted

        # Observe actual Pipe inputs without replacing its dispatch or policy.
        installed = await native_functions.get_function_module_by_id(self.request(), function_id)
        original_pipe = installed.pipe
        pipe_inputs = []
        async def observed_pipe(body: dict, __user__: dict = None, __metadata__: dict = None,
                                __request__=None, __task__=None, __task_body__=None):
            pipe_inputs.append({"body": copy.deepcopy(body), "actor": copy.deepcopy(__user__),
                "metadata": copy.deepcopy(__metadata__), "task": __task__, "task_body": copy.deepcopy(__task_body__)})
            return await original_pipe(body, __user__=__user__, __metadata__=__metadata__,
                __request__=__request__, __task__=__task__, __task_body__=__task_body__)
        installed.pipe = observed_pipe
        try:
            with patch.object(privacy, "accept_native_service_anonymizer_receipt", observe_accept):
                for mode in ("valid", "missing", "invalid", "off"):
                    if mode == "off":
                        await Functions.update_function_by_id(FILTER_ID, {"valves": {
                            **common, "service_payer_id": SERVICE_PAYER, "anonymizer_response_barrier": False}})
                    before = await self.observation()
                    count = len(admitted)
                    request = self.request()
                    request.scope["path"] = "/api/v1/tasks/title/completions"
                    result = await tasks.generate_title(request, copy.deepcopy(task_body), self.user)
                    after = await self.observation()
                    calls = after["requests"][len(before["requests"]):]
                    reads = after["auth_reads"][len(before["auth_reads"]):]
                    raw_sdk = after["raw_sdk"][len(before["raw_sdk"]):]
                    self.check("actual service HTTP provider input protected exactly once", len(calls) == 1
                        and calls[0]["path"] == ("/v1/responses" if model == MODELS[1] else "/v1/chat/completions")
                        and PERSON not in json.dumps(calls, ensure_ascii=False), mode=mode)
                    protected_messages = [{"role": item["role"], "content": item["content"]
                        if isinstance(item["content"], str) else "".join(part["text"] for part in item["content"])}
                        for item in calls[0]["body"].get("messages", calls[0]["body"].get("input", []))]
                    self.check("full native task context survives protection", MARKER.sub(PERSON,
                        json.dumps(protected_messages, ensure_ascii=False)) ==
                        json.dumps(pipe_inputs[-1]["body"]["messages"], ensure_ascii=False), mode=mode)
                    self.check("service served receipt leaves raw SDK masked and unchanged", len(raw_sdk) == 1
                        and raw_sdk[0]["before"] == raw_sdk[0]["after"]
                        and PERSON not in json.dumps(raw_sdk, ensure_ascii=False)
                        and "corporate_anonymizer_receipt" not in json.dumps(raw_sdk), mode=mode)
                    self.check("native gateway assignment uses separate service payer", any(
                        row.get("leaf") == "assignment_rows" and row["query"]["where"]["user_id"] == SERVICE_PAYER
                        for row in reads), mode=mode)
                    if model == MODELS[1] and mode == "valid" and not admitted:
                        http = self.report.get("actual_gateway_http_json", [])[-1]
                        receipt = http["body"].get("provider_specific_fields", {}).get("corporate_anonymizer_receipt")
                        verified = verify_anonymizer_receipt(SECRET, receipt, actor_id=USER, root_chat_id=self.chat)
                        claims = boundaries[-1]["claims"]
                        self.check("actual service Responses HTTP carries exact signed receipt", http["status"] == 200
                            and http["url"].endswith("/v1/responses") and verified["producer"] == {
                                "call_id": claims["jti"], "model": model, "chat_id": self.chat,
                                "message_id": None, "service_task": "title_generation"}
                            and claims["sub"] == USER and claims["payer_id"] == SERVICE_PAYER)
                        self.check("native Responses converter drops carrier before service admission", not admitted
                            and "corporate_anonymizer_receipt" not in json.dumps(boundaries[-1]["before_acceptance"])
                            and isinstance(result, dict) and set(result) == {"error"}
                            and PERSON not in json.dumps(result, ensure_ascii=False))
                        self.report["service_tasks"] = {"pipe_inputs": pipe_inputs,
                            "acceptance_boundaries": boundaries, "admitted": admitted, "provider_requests": calls,
                            "auth_reads": reads, "raw_sdk": raw_sdk, "native_task_result": result,
                            "tasks_sha256": hashlib.sha256(Path(tasks.__file__).read_bytes()).hexdigest(),
                            "pipe_source_sha256": hashlib.sha256((self.source / "service_pipe.py").read_bytes()).hexdigest()}
                        self.report["blocked"] = "Native Responses nonstream converter discards service receipt; additional core authorization required"
                        raise AssertionError(self.report["blocked"])
                    if mode in ("valid", "off"):
                        self.check("native task receives restored result with correct ON/OFF admission",
                            len(admitted) == count + (1 if mode == "valid" else 0)
                            and isinstance(result, dict) and PERSON in result["choices"][0]["message"]["content"]
                            and "corporate_anonymizer_receipt" not in json.dumps(result), mode=mode)
                    else:
                        self.check("missing or invalid receipt precedes native task consumer", len(admitted) == count
                            and isinstance(result, dict) and set(result) == {"error"}
                            and PERSON not in json.dumps(result, ensure_ascii=False), mode=mode)
                    self.check("service task does not persist fictitious assistant receipt", (
                        await self.Chats.get_chat_by_id(self.chat)).chat == original_chat, mode=mode)
                    self.report["observations"].append({"service_mode": mode, "provider_requests": calls,
                        "auth_reads": reads, "raw_sdk": raw_sdk,
                        "result": result if isinstance(result, dict) else result.body.decode()})
        finally:
            installed.pipe = original_pipe
            await Functions.update_function_by_id(FILTER_ID, {"valves": common})
            await Config.upsert(original_config)
        self.check("native task metadata and complete template reach Pipe", len(pipe_inputs) == 4 and all(
            value["task"] == "title_generation" and value["task_body"] == task_body
            and value["actor"]["id"] == USER and value["metadata"]["chat_id"] == self.chat
            and PERSON in json.dumps(value["body"]["messages"], ensure_ascii=False) for value in pipe_inputs))
        self.report["service_tasks"] = {"pipe_inputs": pipe_inputs, "acceptance_boundaries": boundaries,
            "admitted": admitted, "tasks_sha256": hashlib.sha256(Path(tasks.__file__).read_bytes()).hexdigest(),
            "pipe_source_sha256": hashlib.sha256((self.source / "service_pipe.py").read_bytes()).hexdigest()}

    async def api_jwt_http_frontdoor(self):
        await self.api_key_http_frontdoor(jwt=True)

    async def api_jwt_http_continuation(self):
        await self.api_key_http_frontdoor(jwt=True, continuation=True)

    async def api_key_http_frontdoor(self, *, jwt=False, continuation=False):
        """Real loopback HTTP over the same native app and auth dependencies."""
        import aiohttp
        import socket
        import uvicorn
        from open_webui.models.config import Config
        from open_webui.models.users import Users
        from open_webui.utils import auth as native_auth
        from employee_budget_provenance import decode_api_call
        from anonymizer_context import MARKER

        models = ("deepseek-flash", "gpt-6-luna") if jwt else MODELS
        report_key = "api_jwt_http_continuation" if continuation else "api_jwt_http_frontdoor" if jwt else "api_key_http_frontdoor"
        api_key = None
        if jwt:
            from open_webui.utils import filter as native_filter
            self.installed = await native_filter.get_function_module(self.request(), FILTER_ID)
            policy = await Config.get_many("user.permissions", "auth.enable_api_keys",
                "auth.api_key.endpoint_restrictions", "auth.api_key.allowed_endpoints")
            self.check("ordinary JWT retains the disabled native API-key feature",
                self.user.role == "user"
                and ((policy.get("user.permissions") or {}).get("features") or {}).get("api_keys") is False)
        else:
            policy = {"auth.enable_api_keys": True,
                      "auth.api_key.endpoint_restrictions": True,
                      "auth.api_key.allowed_endpoints": "/api/chat/completions",
                      "models.base_models_cache": False,
                      "chat.tool_search.enable": False}
            await Config.upsert(policy)
            api_key = native_auth.create_api_key()
            self.check("native Users registers an isolated API key",
                       await Users.update_user_api_key_by_id(USER, api_key))
        with sqlite3.connect(Path(os.environ["DATA_DIR"]) / "webui.db") as sql:
            key_owner = sql.execute("SELECT user_id FROM api_key WHERE key=?", (api_key,)).fetchone()
            keys_before = sql.execute("SELECT count(*) FROM api_key WHERE user_id=?", (USER,)).fetchone()
            chats_before = sql.execute("SELECT id, chat FROM chat ORDER BY id").fetchall()
        if not jwt:
            self.check("independent SQL sees the API key linked to the native user", key_owner == (USER,))
        original_request = self.installed.request
        original_response = self.installed.provider_response
        inputs, admissions, records = [], [], []
        continuations = {}
        self.report[report_key] = {
            "transport": "native uvicorn + loopback TCP + aiohttp; no ASGI transport or dependency override",
            "fixture_policy": policy, "actor": USER, "actor_role": self.user.role,
            "key_sha256": hashlib.sha256(api_key.encode()).hexdigest() if api_key is not None else None,
            "owners": {"auth": hashlib.sha256(Path(native_auth.__file__).read_bytes()).hexdigest(),
                       "users": hashlib.sha256(Path(sys.modules[Users.__class__.__module__].__file__).read_bytes()).hexdigest()},
            "cases": records, "filter_inputs": inputs, "admissions": admissions}

        async def observed_request(body: dict, __user__: dict = None, __metadata__: dict = None,
                __request__=None, __model__: dict = None, __event_emitter__=None) -> dict:
            record = {"before": copy.deepcopy(body), "metadata": copy.deepcopy(__metadata__),
                      "model": copy.deepcopy(__model__),
                      "context": {"auth_type": getattr(__request__.state, "auth_type", None),
                                  "state_actor": getattr(getattr(__request__.state, "user", None), "id", None),
                                  "function_actor": __user__.get("id"),
                                  "method": __request__.method, "path": __request__.url.path,
                                  "client_host": __request__.client.host,
                                  "same_metadata": getattr(__request__.state, "metadata", None) is __metadata__}}
            inputs.append(record)
            if continuation:
                import inspect
                import importlib.metadata
                cached = hasattr(__request__, "_body")
                self.check("native API original HTTP body is cached before permission admission", cached)
                raw = await __request__.body()
                original_http = json.loads(raw)
                source = Path(inspect.getsourcefile(__request__.body))
                record["original_http"] = {"body": original_http, "sha256": hashlib.sha256(raw).hexdigest(),
                    "cached_before_observation": cached,
                    "request_class": type(__request__).__module__ + "." + type(__request__).__name__,
                    "body_owner_source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                    "body_owner_source": str(source),
                    "starlette_version": importlib.metadata.version("starlette")}
                self.check("native cached HTTP source matches the actual complete caller request",
                    original_http == records[-1]["request"])
            result = await original_request(body, __user__, __metadata__, __request__, __model__, __event_emitter__)
            record["after"] = copy.deepcopy(result)
            return result

        async def observed_response(body: dict, __body__: dict = None, __metadata__: dict = None,
                __request__=None, __provider_response_streaming__=None, __provider_response_completion__=None) -> dict:
            before = copy.deepcopy(body)
            result = await original_response(body, __body__, __metadata__, __request__,
                __provider_response_streaming__=__provider_response_streaming__,
                __provider_response_completion__=__provider_response_completion__)
            producers = getattr(__request__.state, "_corp_anonymizer_native_producers", {})
            admissions.append({"input": before, "accepted": copy.deepcopy(result),
                               "response_accepted": bool(producers) and all(
                                   value.get("response_accepted") for value in producers.values())})
            return result

        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(32)
        listener.setblocking(False)
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(self.main.app, host="127.0.0.1", port=port,
            lifespan="on", access_log=False, log_level="warning", timeout_graceful_shutdown=10))
        server_task = None
        self.report[report_key]["loopback_port"] = port
        try:
            self.check("native auth dependencies have no overrides", not self.main.app.dependency_overrides)
            server_task = asyncio.create_task(server.serve(sockets=[listener]))
            deadline = asyncio.get_running_loop().time() + 60
            while not server.started:
                if server_task.done():
                    await server_task
                    raise RuntimeError("Native HTTP server terminated before readiness")
                if asyncio.get_running_loop().time() >= deadline:
                    raise TimeoutError("Native HTTP startup exceeded its existing fixture budget")
                await asyncio.sleep(0.05)
            self.check("native lifespan completed before HTTP cases",
                       getattr(self.main.app.state, "startup_complete", False))
            # These are the same fixed provider model catalog owners already
            # supplied by prepare(), retained across native lifespan startup.
            if jwt:
                from open_webui.utils.models import get_all_models
                await get_all_models(self.request(), refresh=True, user=self.actors["admin"])
                self.models = self.main.app.state.MODELS
                self.check("both current API backends resolve through the full native catalog",
                    all(name in self.models and self.models[name].get("owned_by") == "openai" for name in models))
            else:
                self.main.app.state.MODELS = self.models
                self.main.app.state.OPENAI_MODELS = {name: {"id": name, "urlIdx": index}
                                                    for index, name in enumerate(models)}
            url = f"http://127.0.0.1:{port}/api/chat/completions"
            cases = [] if jwt else [
                ("missing_key", None, models[0], False, False),
                ("invalid_key", "sk-isolated-frontdoor-invalid", models[0], False, False),
                ("valid_cc_json", api_key, models[0], False, False),
                ("valid_responses_sse_command", api_key, models[1], True, True)]
            with patch.object(self.installed, "request", observed_request), \
                 patch.object(self.installed, "provider_response", observed_response):
                async with aiohttp.ClientSession(trust_env=False, cookie_jar=aiohttp.DummyCookieJar(),
                        timeout=aiohttp.ClientTimeout(total=35)) as client:
                    if jwt:
                        async with client.post(f"http://127.0.0.1:{port}/api/v1/auths/signin",
                                json={"email": "employee@catalog.invalid", "password": "isolated-catalog-password"}) as response:
                            login = await response.json()
                            self.check("native password signin issues the ordinary employee JWT",
                                response.status == 200 and isinstance(login.get("token"), str) and bool(login["token"]))
                        cases = [("valid_jwt_" + model + ("_sse" if stream else "_json"), login["token"], model, stream, True)
                                 for model in models for stream in (False, True)]
                    for name, key, model, stream, tool in cases:
                        body = {"model": model, "stream": stream, "messages": [
                            {"role": "system", "content": "Keep complete chronology and return the requested command."},
                            {"role": "user", "content": PERSON + " original source"},
                            {"role": "assistant", "content": "Prior literal answer"},
                            {"role": "user", "content": PERSON + " accepts native API"}],
                            "temperature": 0.2, "max_tokens": 128,
                            **({"tools": [{"type": "function", "function": {"name": "api_command",
                                "description": "Return a command to this API caller.", "parameters": {"type": "object",
                                "properties": {"command": {"type": "string"}}, "required": ["command"]}}}]} if tool else {})}
                        if jwt:
                            if stream:
                                body["stream_options"] = {"include_usage": True}
                            body["messages"] = [
                                body["messages"][0],
                                {"role": "developer", "content": "Keep developer priority and the complete prior Tool result."},
                                body["messages"][1],
                                {"role": "assistant", "content": None, "tool_calls": [{
                                    "id": "prior_api_call", "type": "function", "function": {
                                        "name": "api_command", "arguments": '{"command":"Prior literal argument"}'}}]},
                                {"role": "tool", "tool_call_id": "prior_api_call", "content": '{"result":"Prior literal output","count":623}'},
                                body["messages"][2], body["messages"][3]]
                        followup = continuations.get(name)
                        if followup:
                            body = copy.deepcopy(followup["request"])
                        before = await self.observation()
                        initial_inputs, initial_admissions = len(inputs), len(admissions)
                        wire = bytearray()
                        headers = {"Authorization": "Bearer " + key} if key else {}
                        record = {"case": name, "request": copy.deepcopy(body), "status": None,
                                  "http_body": "", "input_offset": initial_inputs,
                                  "admission_offset": initial_admissions}
                        records.append(record)
                        async with client.post(url, json=body, headers=headers) as response:
                            status = response.status
                            content_type = response.headers.get("Content-Type", "")
                            record.update(status=status, content_type=content_type)
                            async for chunk in response.content.iter_chunked(8192):
                                wire.extend(chunk)
                                record["http_body"] = wire.decode("utf-8", "replace")
                                self.check("frontdoor HTTP response stays within fixed fixture byte budget", len(wire) <= 131072)
                                visible = wire.decode("utf-8", "replace")
                                if status == 200 and (PERSON in visible or "call_saved_623" in visible):
                                    self.check("actual HTTP bytes release only after native receipt admission",
                                        any(value["response_accepted"] for value in admissions[initial_admissions:]))
                        public = wire.decode("utf-8")
                        after = await self.observation()
                        calls = after["requests"][len(before["requests"]):]
                        current_inputs, current_admissions = inputs[initial_inputs:], admissions[initial_admissions:]
                        record.update(provider_requests=calls, filter_inputs=current_inputs,
                                      admissions=current_admissions, http_body=public)
                        if jwt:
                            record["after_observation"] = copy.deepcopy(after)
                        if followup:
                            record["continuation"] = copy.deepcopy(followup)
                        if followup and followup["outcome"] != "ok":
                            error = followup["outcome"]
                            expected_calls = 1 if error == "provider_error" else 0
                            self.check("continuation failure is explicit before successful caller release",
                                status >= 400 and len(calls) == expected_calls
                                and not any(item["response_accepted"] for item in current_admissions)
                                and ("error" in public.lower() or (error == "opaque"
                                     and "anonymizer_api_opaque_history" in public))
                                 and PERSON not in public, case=name, status=status)
                            if error == "opaque":
                                self.check("native opaque output rejects full unchanged caller replay",
                                    "anonymizer_api_opaque_history" in public
                                    and body["messages"][-2] == followup["request"]["messages"][-2], case=name)
                            elif error == "previous_response_id":
                                self.check("stateless previous response ID gives full-history guidance",
                                    "stateless" in public and "previous_response_id" in public, case=name)
                            continue
                        if key is None or name == "invalid_key":
                            self.check("native HTTP auth rejects missing or invalid key before Function/provider",
                                status == 401 and not calls and not current_inputs and not current_admissions
                                and PERSON not in public, case=name)
                            continue
                        self.check("native credential resolves the actor at the Function boundary",
                            status == 200 and bool(current_inputs) and all(
                                item["context"]["auth_type"] == ("jwt" if jwt else "api_key")
                                and item["context"]["state_actor"] == item["context"]["function_actor"] == USER
                                and item["context"]["method"] == "POST"
                                and item["context"]["path"] == "/api/chat/completions"
                                and item["context"]["client_host"] == "127.0.0.1"
                                and item["context"]["same_metadata"]
                                and not any(item["metadata"].get(key) for key in ("chat_id", "message_id", "session_id"))
                                for item in current_inputs), case=name, status=status)
                        self.check("frontdoor dispatch preserves masked chronology and one native provider route",
                            len(calls) == 1 and calls[0]["path"] == ("/v1/responses" if model == models[1] else "/v1/chat/completions")
                            and PERSON not in json.dumps(calls, ensure_ascii=False)
                            and "Prior literal answer" in json.dumps(calls, ensure_ascii=False)
                            and "Keep complete chronology" in json.dumps(calls, ensure_ascii=False)
                            and (not tool or "api_command" in json.dumps(calls, ensure_ascii=False)))
                        signed_body = current_inputs[-1]["after"]
                        claims = decode_api_call(signed_body["litellm_metadata"]["owui_budget_provenance"],
                                                 SECRET, user_id=USER, model=model)
                        if continuation:
                            reads = after["auth_reads"][len(before["auth_reads"]):]
                            record["auth_reads"] = copy.deepcopy(reads)
                            assignments = [row for row in reads if row.get("leaf") == "assignment_rows"]
                            self.check("caller continuation keeps native employee payer and fresh key validation",
                                claims["sub"] == USER and bool(assignments)
                                and all(row["query"]["where"]["user_id"] == USER for row in assignments)
                                and all(row.get("fresh") is True for row in reads if row.get("leaf") == "key_row")
                                and not any(row.get("payer") == SERVICE_PAYER for row in reads), case=name)
                            self.check("caller receives originals for each new independent ephemeral map",
                                not MARKER.search(public), case=name)
                        self.check("frontdoor accepted receipt binds native actor operation call and model",
                            any((item["input"].get("provider_specific_fields") or {}).get("corporate_anonymizer_receipt", {}).get("producer")
                                == {"call_id": claims["jti"], "model": model, "operation_id": claims["operation_id"]}
                                and item["response_accepted"] for item in current_admissions))
                        self.check("API HTTP consumer receives originals without internal receipt",
                            PERSON in public and "corporate_anonymizer_receipt" not in public)
                        if not stream:
                            value = json.loads(public)
                            self.check("native nonstream JSON consumer accepts the completed answer",
                                PERSON in value["choices"][0]["message"]["content"])
                            if jwt:
                                self.check("native JSON API keeps ID usage and same-caller command",
                                    bool(value.get("id")) and value.get("usage", {}).get("total_tokens") == 15
                                    and (followup is not None or json.loads(value["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"])["command"]
                                        == "Принято: " + PERSON + ' "quoted" \\folder\nline'))
                        else:
                            lines = [line[5:].strip() for line in public.splitlines() if line.startswith("data:")]
                            self.check("native HTTP stream reaches its terminal", bool(lines) and lines[-1] == "[DONE]")
                            if not followup:
                                chunks = []
                                for line in lines:
                                    if line == "[DONE]":
                                        continue
                                    value = json.loads(line)
                                    if value.get("type") == "response.function_call_arguments.delta":
                                        chunks.append(value["delta"])
                                    for choice in value.get("choices", []):
                                        chunks += [call.get("function", {}).get("arguments", "")
                                                   for call in choice.get("delta", {}).get("tool_calls", [])]
                                command = json.loads("".join(chunks))["command"]
                                self.check("real SSE API consumer preserves command JSON quotes slash newline",
                                    command == "Принято: " + PERSON + ' "quoted" \\folder\nline')
                                record["consumer_command"] = command
                            if jwt:
                                packets = [json.loads(line) for line in lines if line != "[DONE]"]
                                self.check("native SSE API keeps ID and mode-appropriate usage",
                                    any(packet.get("id") or (packet.get("response") or {}).get("id") for packet in packets)
                                    and any((packet.get("usage") or (packet.get("response") or {}).get("usage") or {}).get("total_tokens") == 15
                                            for packet in packets))
                        if continuation:
                            consumer = api_caller_response(public, stream)
                            record["consumer"] = copy.deepcopy(consumer)
                            if followup:
                                message = consumer["message"]
                                text = message.get("content") or "".join(
                                    part.get("text", "") for item in message.get("output", [])
                                    if item.get("type") == "message" for part in item.get("content", []))
                                source_record = next(row for row in records if row["case"] == followup["source_case"])
                                self.check("caller continuation retains complete original history tools and parameters",
                                    body["messages"][:-2] == source_record["request"]["messages"]
                                    and body["messages"][-2] == source_record["consumer"]["message"]
                                    and {key: value for key, value in body.items() if key not in ("messages", "model")}
                                        == {key: value for key, value in source_record["request"].items()
                                            if key not in ("messages", "model")}, case=name)
                                self.check("round2 returns exact original typed caller result without another Tool",
                                    json.loads(text) == followup["result"] and not message.get("tool_calls")
                                    and not any(item.get("type") == "function_call" for item in message.get("output", [])),
                                    case=name)
                                tool_id = body["messages"][-1]["tool_call_id"]
                                self.check("round2 provider preserves actual caller protocol call ID",
                                    any(item.get("tool_call_id", item.get("call_id")) == tool_id
                                        for item in catalog_objects(calls[0]["body"])), case=name)
                            else:
                                request, result = api_caller_continuation(body, consumer)
                                opaque = any(item.get("encrypted_content") for item in consumer["message"].get("output", []))
                                def add_case(suffix, request, result, outcome="ok"):
                                    label = name + suffix
                                    continuations[label] = {"source_case": name, "request": copy.deepcopy(request),
                                        "result": copy.deepcopy(result), "outcome": outcome}
                                    cases.append((label, key, request["model"], request["stream"], True))
                                add_case("_opaque" if opaque else "_continue", request, result,
                                         "opaque" if opaque else "ok")
                                if not stream:
                                    switched = copy.deepcopy(request)
                                    switched["model"] = next(value for value in models if value != model)
                                    add_case("_switch", switched, result)
                                    if model == models[1]:
                                        previous = copy.deepcopy(request)
                                        previous["previous_response_id"] = consumer["id"]
                                        add_case("_previous", previous, result, "previous_response_id")
                                    else:
                                        rejected = copy.deepcopy(request)
                                        result = {**result, "mode": "REJECT_ROUND2"}
                                        rejected["messages"][-1]["content"] = json.dumps(result, ensure_ascii=False)
                                        add_case("_provider_error", rejected, result, "provider_error")
                        if jwt:
                            protections = after["protection_observations"][len(before["protection_observations"]):]
                            self.check("unsaved JWT keeps complete native context and one ephemeral actor scope",
                                len(protections) == 1 and protections[0]["full_context_equal"]
                                and protections[0]["scope"]["category"] == "api"
                                and protections[0]["scope"]["actor_id"] == USER
                                and protections[0]["scope"].get("root_chat_id") is None)
                            record["request"] = copy.deepcopy(body)
                            record["protection"] = copy.deepcopy(protections)
                            record["operation_id"] = claims["operation_id"]
                    if jwt:
                        successful = [row for row in records if row.get("operation_id")]
                        expected = 9 if continuation else 4
                        self.check("native JWT requests have distinct unsaved operations",
                            len(successful) == expected
                            and len({row["operation_id"] for row in successful}) == expected)
                        if continuation:
                            self.check("bounded continuation matrix completes all expected outcomes",
                                len(records) == 12 and len(continuations) == 8
                                and sum(len(row.get("provider_requests", [])) for row in records) == 10)
            with sqlite3.connect(Path(os.environ["DATA_DIR"]) / "webui.db") as sql:
                self.check("frontdoor unsaved requests do not create or mutate chats",
                    sql.execute("SELECT id, chat FROM chat ORDER BY id").fetchall() == chats_before)
            self.check("frontdoor custom command is returned to API caller and never executed as native Tool",
                       not (self.output / "accepted-artifact.txt").exists())
        except BaseException as error:
            self.report[report_key]["first_failure"] = {"type": type(error).__name__, "message": str(error)}
            raise
        finally:
            server.should_exit = True
            shutdown_error = None
            try:
                if server_task is not None:
                    await asyncio.wait_for(server_task, timeout=20)
            except BaseException as exc:
                shutdown_error = {"type": type(exc).__name__, "message": str(exc)}
            finally:
                listener.close()
            if not jwt:
                await Users.delete_user_api_key_by_id(USER)
            with sqlite3.connect(Path(os.environ["DATA_DIR"]) / "webui.db") as sql:
                key_count = sql.execute("SELECT count(*) FROM api_key WHERE user_id=?", (USER,)).fetchone()
                key_deleted = key_count == (keys_before if jwt else (0,))
            if jwt:
                self.check("ordinary JWT leaves native API-key policy unchanged",
                    await Config.get_many("user.permissions", "auth.enable_api_keys",
                        "auth.api_key.endpoint_restrictions", "auth.api_key.allowed_endpoints") == policy)
            probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            probe.settimeout(1)
            try:
                port_closed = probe.connect_ex(("127.0.0.1", port)) != 0
            finally:
                probe.close()
            shutdown = {"task_done": server_task is None or server_task.done(),
                        "listener_closed": listener.fileno() == -1, "port_closed": port_closed,
                        ("native_keys_unchanged" if jwt else "native_key_deleted"): key_deleted}
            self.report[report_key]["shutdown"] = shutdown
            self.report[report_key]["shutdown_error"] = shutdown_error
            self.check("native HTTP lifespan and owned loopback listener terminate with credential cleanup",
                       all(shutdown.values()) and shutdown_error is None, error=shutdown_error)

    async def unsaved_api_remaining(self):
        await self.unsaved_api(remaining={"missing", "operation", "encrypted", "off"})

    async def unsaved_api_final(self):
        await self.unsaved_api(remaining={"encrypted", "off"})

    async def unsaved_api(self, remaining=None):
        """Actual native main/API return boundary; no saved IDs or tool executor."""
        from employee_budget_provenance import decode_api_call, sign_anonymizer_receipt
        from open_webui.models.config import Config
        from open_webui.models.functions import Functions
        common = await Functions.get_function_valves_by_id(FILTER_ID)
        await Config.upsert({"chat.tool_search.enable": False})
        with sqlite3.connect(Path(os.environ["DATA_DIR"]) / "webui.db") as sql:
            chats_before = sql.execute("SELECT id, chat FROM chat ORDER BY id").fetchall()
        original_request = self.installed.request
        original_response = self.installed.provider_response
        inputs, admissions = [], []
        self.report["unsaved_api_inputs"] = inputs
        async def observed_request(body: dict, __user__: dict = None, __metadata__: dict = None,
                __request__=None, __model__: dict = None, __event_emitter__=None) -> dict:
            observation = {"before": copy.deepcopy(body), "metadata": copy.deepcopy(__metadata__), "context": {
                "same_metadata": getattr(__request__.state, "metadata", None) is __metadata__,
                "api_key_auth": getattr(__request__.state, "auth_type", None) == "api_key",
                "same_actor": getattr(getattr(__request__.state, "user", None), "id", None) == __user__.get("id"),
                "event_emitter_none": __event_emitter__ is None,
                "no_resolved_tools": not __metadata__.get("tools"),
                "no_saved_or_session_ids": not any(__metadata__.get(name) for name in (
                    "chat_id", "message_id", "session_id", "user_message_id", "assistant_message_id"))}}
            inputs.append(observation)
            result = await original_request(body, __user__, __metadata__, __request__, __model__, __event_emitter__)
            observation["after"] = copy.deepcopy(result)
            return result
        async def observed_response(body: dict, __body__: dict = None, __metadata__: dict = None, __request__=None,
                __provider_response_streaming__=None, __provider_response_completion__=None) -> dict:
            before = copy.deepcopy(body)
            if mutation == "missing":
                (body.get("provider_specific_fields") or {}).pop("corporate_anonymizer_receipt", None)
            elif mutation == "operation":
                receipt = (body.get("provider_specific_fields") or {}).get("corporate_anonymizer_receipt")
                if receipt:
                    receipt = {key: value for key, value in receipt.items() if key != "signature"}
                    other = identifier()
                    receipt["context_id"] = other
                    receipt["producer"]["operation_id"] = other
                    body["provider_specific_fields"]["corporate_anonymizer_receipt"] = sign_anonymizer_receipt(SECRET, receipt)
            result = await original_response(body, __body__, __metadata__, __request__,
                __provider_response_streaming__=__provider_response_streaming__,
                __provider_response_completion__=__provider_response_completion__)
            admissions.append({"input": before, "accepted": copy.deepcopy(result)})
            return result
        cases = [(model, stream, tool, "valid") for model in MODELS for stream in (False, True) for tool in (False, True)]
        cases += [(MODELS[0], stream, False, "missing") for stream in (False, True)]
        cases += [(MODELS[0], False, False, "operation"), (MODELS[1], False, False, "encrypted"),
                  (MODELS[0], False, False, "off")]
        if remaining:
            cases = [case for case in cases if case[3] in remaining and not (case[3] == "missing" and case[1] is False)]
        records = []
        self.report["unsaved_api"] = records
        with patch.object(self.installed, "request", observed_request), patch.object(self.installed, "provider_response", observed_response):
            for model, stream, tool, mutation in cases:
                if mutation == "off":
                    await Functions.update_function_by_id(FILTER_ID, {"valves": {**common, "anonymizer_response_barrier": False}})
                body = {"model": model, "stream": stream, "messages": [
                    {"role": "system", "content": "Keep complete chronology and return the requested command."},
                    {"role": "user", "content": PERSON + " original source"},
                    {"role": "assistant", "content": "Prior literal answer"},
                    {"role": "user", "content": PERSON + " accepts native API"}],
                    "temperature": 0.2, "max_tokens": 128,
                    **({"tools": [{"type": "function", "function": {"name": "api_command",
                        "description": "Return a command to this API caller.", "parameters": {"type": "object",
                        "properties": {"command": {"type": "string"}}, "required": ["command"]}}}]} if tool else {})}
                if mutation == "encrypted":
                    body["messages"][2]["reasoning_items"] = [{"type": "reasoning", "summary": [],
                        "encrypted_content": "opaque-original-api-bytes"}]
                request = self.request()
                request.state.auth_type = "api_key"
                before = await self.observation()
                initial_inputs, initial_admissions = len(inputs), len(admissions)
                released, error = [], None
                try:
                    result = await self.main.chat_completion(request, copy.deepcopy(body), self.user)
                    if hasattr(result, "body_iterator"):
                        async for item in result.body_iterator:
                            text = item.decode() if isinstance(item, bytes) else item
                            released.append(text)
                            if PERSON in text or "call_saved_623" in text:
                                producers = getattr(request.state, "_corp_anonymizer_native_producers", {})
                                self.check("API receipt accepted before visible original or command",
                                    bool(producers) and all(value.get("response_accepted") for value in producers.values()))
                    else:
                        released.append(json.loads(result.body) if hasattr(result, "body") else result)
                except Exception as exc:
                    error = {"type": type(exc).__name__, "status": getattr(exc, "status_code", None), "message": str(exc)}
                after = await self.observation()
                calls = after["requests"][len(before["requests"]):]
                current_inputs, current_admissions = inputs[initial_inputs:], admissions[initial_admissions:]
                public = json.dumps(released, ensure_ascii=False)
                if mutation == "encrypted":
                    self.check("API unknown encrypted input rejected before provider without losing original payload",
                        error is not None and "anonymizer_api_opaque_history" in error["message"]
                        and "запрос модели не отправлен" in error["message"] and not calls and PERSON not in public
                        and "opaque-original-api-bytes" in json.dumps(current_inputs, ensure_ascii=False))
                    records.append({"model": model, "stream": stream, "mutation": mutation, "request": body,
                        "filter_inputs": current_inputs, "provider_requests": calls, "released": released, "error": error})
                    continue
                self.check("API dispatch uses one actual native provider route", len(calls) == 1
                    and calls[0]["path"] == ("/v1/responses" if model == MODELS[1] else "/v1/chat/completions"))
                self.check("API provider receives full masked chronology and advertised schema", PERSON not in json.dumps(calls, ensure_ascii=False)
                    and "Prior literal answer" in json.dumps(calls, ensure_ascii=False)
                    and "Keep complete chronology" in json.dumps(calls, ensure_ascii=False)
                    and (not tool or "api_command" in json.dumps(calls, ensure_ascii=False)))
                self.check("API has no native saved identities", bool(current_inputs) and all(
                    not value["metadata"].get("chat_id") and not value["metadata"].get("message_id") for value in current_inputs))
                signed_body = current_inputs[-1]["after"]
                claims = decode_api_call(signed_body["litellm_metadata"]["owui_budget_provenance"], SECRET, user_id=USER, model=model)
                if mutation == "valid":
                    self.check("API accepts actual signed result", error is None and PERSON in public, error=error)
                    self.check("API caller does not receive internal carrier", "corporate_anonymizer_receipt" not in public)
                    self.check("API actual receipt binds actor operation call model", any(
                        (value["input"].get("provider_specific_fields") or {}).get("corporate_anonymizer_receipt", {}).get("producer")
                        == {"call_id": claims["jti"], "model": model, "operation_id": claims["operation_id"]}
                        for value in current_admissions))
                    if tool:
                        chunks = []
                        if stream:
                            for text in released:
                                for line in text.splitlines():
                                    if line.startswith("data:") and line[5:].strip() != "[DONE]":
                                        value = json.loads(line[5:])
                                        if value.get("type") == "response.function_call_arguments.delta":
                                            chunks.append(value["delta"])
                                        for choice in value.get("choices", []):
                                            chunks += [call.get("function", {}).get("arguments", "") for call in choice.get("delta", {}).get("tool_calls", [])]
                        else:
                            chunks = [call["function"]["arguments"] for call in released[0]["choices"][0]["message"].get("tool_calls", [])]
                        self.check("API raw JSON command preserves quotes slash newline", json.loads("".join(chunks))["command"]
                            == "\u041f\u0440\u0438\u043d\u044f\u0442\u043e: " + PERSON + ' "quoted" \\folder\nline')
                elif mutation == "off":
                    self.check("API OFF keeps native authenticated wire", error is None and PERSON in public
                        and not current_admissions and not claims.get("anonymizer", {}).get("continuity")
                        and "corporate_anonymizer_receipt" not in public, error=error)
                else:
                    error_events = []
                    if stream:
                        for text in released:
                            for line in text.splitlines():
                                if line.startswith("data:") and line[5:].strip() != "[DONE]":
                                    error_events.append(json.loads(line[5:]))
                    terminal = error is not None and error["status"] == 503
                    terminal = terminal or (stream and error is None
                        and error_events == [{"error": {"message": "Chat completion stream failed"}}]
                        and released[-1].strip() == "data: [DONE]")
                    self.check("API invalid or missing receipt blocks release", terminal
                        and PERSON not in public and "call_saved_623" not in public
                        and "corporate_anonymizer_receipt" not in public, error=error, released=released)
                records.append({"model": model, "stream": stream, "tool": tool, "mutation": mutation,
                    "request": body, "filter_inputs": current_inputs, "admissions": current_admissions,
                    "provider_requests": calls, "released": released, "error": error})
        with sqlite3.connect(Path(os.environ["DATA_DIR"]) / "webui.db") as sql:
            self.check("API neither invents nor mutates native chats", sql.execute("SELECT id, chat FROM chat ORDER BY id").fetchall() == chats_before)
        self.check("API custom schemas never execute the saved native tool", not (self.output / "accepted-artifact.txt").exists())
        await Functions.update_function_by_id(FILTER_ID, {"valves": common})
        self.report["unsaved_api"] = records

    async def responses_storage_failure(self):
        await self.storage_failure(model=MODELS[1], streams=(False,))

    async def storage_failure(self, model=MODELS[0], streams=(False, True)):
        from open_webui.socket import main as socket_main
        original_edit = self.Chats.edit_message_output
        for stream in streams:
            prompt = PERSON + " создай безопасный артефакт."
            await self.create_chat(model, prompt)
            edits, events = [], []
            @asynccontextmanager
            async def fail_commit(chat_id, message_id):
                async with original_edit(chat_id, message_id) as message:
                    yield message
                    if (message.get("meta") or {}).get("owui_anonymizer"):
                        edits.append(copy.deepcopy(message))
                        raise OSError("Fixed native SQLite receipt commit failure")
            original_emit = socket_main.sio.emit
            async def emit(event, data=None, **kwargs):
                events.append(copy.deepcopy(data))
                return await original_emit(event, data, **kwargs)
            artifact = self.output / "accepted-artifact.txt"
            before = artifact.read_bytes() if artifact.exists() else b""
            with patch.object(self.Chats, "edit_message_output", fail_commit), patch.object(socket_main.sio, "emit", emit):
                try:
                    await self.main.chat_completion(self.request(), self.body(model, prompt, stream=stream, tool=True), self.user)
                except self.mw.ProviderResponseFilterError as exc:
                    self.check("native failed receipt storage terminal 503", exc.status_code == 503, stream=stream)
                else:
                    raise AssertionError("Storage failure released native provider output")
            saved = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
            self.check("real receipt transaction attempted and rolled back", bool(edits) and
                not (saved.get("meta") or {}).get("owui_anonymizer"), stream=stream)
            self.check("storage failure precedes tool effect", (artifact.read_bytes() if artifact.exists() else b"") == before, stream=stream)
            self.check("storage failure precedes text and tool emission", "Принято:" not in json.dumps(events, ensure_ascii=False)
                and "call_saved_623" not in json.dumps(events, ensure_ascii=False), stream=stream)

    async def history(self):
        prompt = PERSON + " создай безопасный артефакт. REJECT_ROUND2"
        await self.create_chat(MODELS[0], prompt)
        before = await self.observation()
        try:
            await self.main.chat_completion(self.request(), self.body(MODELS[0], prompt, tool=True), self.user)
        except Exception as exc:
            self.report["round2_error"] = {"type": type(exc).__name__, "message": str(exc)}
        saved = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
        artifact = self.output / "accepted-artifact.txt"
        self.check("accepted native tool produced readable artifact", artifact.exists() and artifact.read_text() == ARTIFACT_TEXT + "\n")
        self.check("accepted native output survived round2 failure", bool(saved.get("error")) and any(
            item.get("type") == "function_call_output" and ARTIFACT_TEXT in json.dumps(item)
            for item in saved.get("output", [])), saved=saved)
        self.check("accepted receipt survived round2 failure", bool((saved.get("meta") or {}).get("owui_anonymizer")))
        after = await self.observation()
        calls = after["requests"][len(before["requests"]):]
        self.check("real continuation provider payload contains accepted tool result", len(calls) == 2 and
            ARTIFACT_TEXT in json.dumps(calls[1]["body"], ensure_ascii=False), calls=calls)
        parent = self.answer
        self.user_message, self.answer = identifier(), identifier()
        for mid, message in ((self.user_message, {"id": self.user_message, "role": "user", "parentId": parent,
            "childrenIds": [self.answer], "content": PERSON + " прочти предыдущий артефакт."}),
            (self.answer, {"id": self.answer, "role": "assistant", "parentId": self.user_message,
            "childrenIds": [], "content": "", "model": MODELS[0], "done": False})):
            await self.Chats.upsert_message_to_chat_by_id_and_message_id(self.chat, mid, message)
        next_body = self.body(MODELS[0], PERSON + " прочти предыдущий артефакт.")
        next_body["user_message"]["parentId"] = parent
        before_next = await self.observation()
        await self.main.chat_completion(self.request(), next_body, self.user)
        after_next = await self.observation()
        next_calls = after_next["requests"][len(before_next["requests"]):]
        self.check("ordinary next provider payload preserves accepted tool output", len(next_calls) == 1
            and ARTIFACT_TEXT in json.dumps(next_calls[0]["body"], ensure_ascii=False), calls=next_calls)
        self.report["history"] = {"failed_round_saved": saved, "continuation_calls": calls, "next_calls": next_calls}

    async def workspace_responses_sse(self):
        await self.ordinary_preexisting_history(workspace=True)

    async def ordinary_preexisting_history(self, *, workspace=False):
        """Protect a native saved text chat whose old turns have no anonymizer state."""
        from open_webui import runs
        from open_webui.models.models import Models, ModelForm
        from open_webui.models.users import Users
        from anonymizer_context import MARKER, Session
        from employee_budget_provenance import anonymizer_checkpoint_digest, verify_anonymizer_receipt
        from saved_chat_receipt_fixture import MAPPING_SECRET

        self.user = await Users.update_user_role_by_id(self.user.id, "user")
        base_model = MODELS[1]
        model = base_model
        meta = self.models[base_model]["info"]["meta"]
        registered = await Models.insert_new_model(ModelForm(id=base_model, name=base_model,
            meta=meta, params={}), self.user.id)
        self.check("ordinary native actor owns the Responses base model",
                   self.user.role == "user" and registered.user_id == self.user.id)
        if workspace:
            from open_webui.models.config import Config
            from open_webui.utils.models import get_all_models

            model = "isolated-workspace-responses-654"
            workspace_system = "WORKSPACE_RULE_654 Use the complete saved source."
            caller_system = "CALLER_RULE_654 Keep the conversation in order."
            alias = await Models.insert_new_model(ModelForm(id=model, name=model, base_model_id=base_model,
                meta={**meta, "filterIds": []}, params={"system": workspace_system}), self.user.id)
            self.check("ordinary native actor owns the new Workspace alias", alias.user_id == self.user.id)

            # Read the existing synthetic connection through native model
            # resolution. Model IDs are configured explicitly, without discovery.
            await Config.upsert({"ollama.enable": False, "openai.api_configs": {
                "0": {"model_ids": [MODELS[0]], "headers": {"X-OpenWebUI-Task": ""}},
                "1": {"model_ids": [base_model], "api_type": "responses", "headers": {"X-OpenWebUI-Task": ""}},
            }})
            await get_all_models(self.request(), refresh=True, user=self.user)
            state = self.main.app.state
            resolved = state.MODELS.get(model, {})
            self.check("completion registry contains the new filter-free Workspace and its Responses base",
                       base_model in state.MODELS
                       and (resolved.get("info") or {}).get("base_model_id") == base_model
                       and resolved["info"]["meta"]["filterIds"] == []
                       and state.OPENAI_MODELS[base_model]["urlIdx"] == 1)
        old_text = {
            "user": PERSON + " PREEXISTING_USER_654",
            "assistant": PERSON + " PREEXISTING_ASSISTANT_654",
        }
        await self.create_chat(model, old_text["user"])
        old_user, old_answer = self.user_message, self.answer
        await self.Chats.upsert_message_to_chat_by_id_and_message_id(self.chat, old_answer,
            {"content": old_text["assistant"], "done": True})
        old_messages = {}
        for role, message_id in (("user", old_user), ("assistant", old_answer)):
            message = await self.Chats.get_message_by_id_and_message_id(self.chat, message_id)
            self.check("persisted ordinary source has literal text and no anonymizer metadata",
                       message["content"] == old_text[role]
                       and not (set(message.get("meta") or {}) & {"owui_anonymizer", "owui_anonymizer_checkpoints"}),
                       role=role)
            old_messages[message_id] = message

        before = await self.observation()
        self.check("synthetic ordinary seed made no provider calls", not before["requests"])
        self.user_message, self.answer = identifier(), identifier()
        prompt = "Напомни, о ком шла речь в сохранённой переписке."
        body = self.body(model, prompt)
        # A stock saved turn reads its history from Chats rather than from
        # caller-submitted messages. The new prompt cannot seed the old match.
        if workspace:
            body["messages"] = [{"role": "system", "content": caller_system}]
        else:
            body.pop("messages")
        body.update(parent_id=old_answer, session_id="isolated-ordinary-history",
                    message_ids=[{"model_id": model, "message_id": self.answer, "modelIdx": 0}])
        body["params"]["stream_response"] = True
        body["user_message"].update(parentId=old_answer, childrenIds=[self.answer], user_id=self.user.id,
                                    models=[model], user={"id": self.user.id, "name": self.user.name})
        dispatched = await self.main.chat_completion(self.request(), body, self.user)
        owned = dispatched.get("run_ids", [])
        self.check("one native saved worker admitted", len(owned) == 1)
        task = runs.runs.get(owned[0])
        if task is not None:
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout=38)
            finally:
                if not task.done():
                    await runs.stop_run(None, owned[0])
        self.check("native saved worker finished", not await runs.list_run_ids_by_item_id(None, self.chat))

        after = await self.observation()
        calls = after["requests"][len(before["requests"]):]
        self.check("one actual Responses provider call", len(calls) == 1 and calls[0]["path"] == "/v1/responses")
        provider_body = calls[0]["body"]
        wire = provider_body["input"]
        if workspace:
            self.check("Workspace request uses physical upstream Responses streaming",
                       provider_body["model"] == "gpt-4.1-mini" and provider_body.get("stream") is True)
            stream_events = {event.get("type") for entry in after["raw_sdk"][len(before["raw_sdk"]):]
                             if entry["kind"] == "stream" for event in entry["before"] if isinstance(event, dict)}
            self.check("upstream Responses delta and terminal reached the actual guard iterator",
                       {"response.output_text.delta", "response.completed"} <= stream_events)
            wire_text = [json.dumps(item, ensure_ascii=False) for item in wire]
            instruction = wire_text[0]
            self.check("Workspace instruction precedes caller instruction and saved history on the wire",
                       wire[0].get("role") in {"developer", "system"}
                       and instruction.count(workspace_system) == instruction.count(caller_system) == 1
                       and instruction.index(workspace_system) < instruction.index(caller_system)
                       and [item.get("role") for item in wire[1:]] == ["user", "assistant", "user"]
                       and "PREEXISTING_USER_654" in wire_text[1] and "PREEXISTING_ASSISTANT_654" in wire_text[2]
                       and prompt in wire_text[3])
        self.check("protected provider input contains new prompt and no original name",
                   prompt in json.dumps(wire, ensure_ascii=False)
                   and PERSON not in json.dumps(calls[0]["body"], ensure_ascii=False))
        marks = []
        for role, suffix in (("user", "PREEXISTING_USER_654"), ("assistant", "PREEXISTING_ASSISTANT_654")):
            items = [json.dumps(item, ensure_ascii=False) for item in wire if item.get("role") == role
                     and suffix in json.dumps(item, ensure_ascii=False)]
            aliases = [match.group() for item in items for match in MARKER.finditer(item) if match["kind"] == "PER"]
            self.check("actual persisted source item was masked", len(items) == 1 and len(aliases) == 1, role=role)
            marks.append(aliases[0])
        self.check("exact old repeats use one stable marker", marks[0] == marks[1])

        reloaded = await self.Chats.get_chat_by_id_and_user_id(self.chat, self.user.id)
        messages = reloaded.chat["history"]["messages"]
        for message_id, old in old_messages.items():
            self.check("protected follow-up did not rewrite old message data",
                       all(messages[message_id].get(key) == old.get(key)
                           for key in ("role", "content", "output", "parentId", "model", "meta")))
        saved = messages[self.answer]
        self.check("same native branch saved the exact restored reply",
                   messages[self.user_message]["parentId"] == old_answer and saved["parentId"] == self.user_message
                   and saved["done"] is True and not saved.get("error") and saved["content"] == "Принято: " + PERSON)
        if workspace:
            self.check("native employee answer stays on the selected Workspace alias", saved["model"] == model)
        meta = saved.get("meta") or {}
        receipts = [verify_anonymizer_receipt(SECRET, receipt, actor_id=self.user.id, root_chat_id=self.chat)
                    for receipt in meta.get("owui_anonymizer", [])]
        self.check("new saved reply owns a single signed checkpoint", len(receipts) == 1)
        receipt = receipts[0]
        producer = receipt["producer"]
        token = meta.get("owui_anonymizer_checkpoints", {}).get(producer["call_id"])
        self.check("native readback binds current v2 to selected reply and model",
                   producer["message_id"] == self.answer and producer["chat_id"] == self.chat
                   and producer["model"] == base_model and token is not None and token.startswith("v2:")
                   and anonymizer_checkpoint_digest(token) == receipt.get("checkpoint_sha256"))
        fresh = Session(MAPPING_SECRET.encode("utf-8"), self.user.id, self.chat)
        restored_inventory = set()
        fresh.import_checkpoint(token, producer, inventory=restored_inventory)
        self.check("fresh Session restores the saved marker from current v2",
                   set(receipt["inventory"]) <= restored_inventory and fresh.restore(marks[0]) == PERSON)

    async def recovery_off(self):
        await self.recovery(off_only=True)

    async def recovery(self, *, off_only=False):
        """Actual saved-chat HTTP/SQL continuation; only provider/NER leaves fixed.

        The request observer applies one explicit prepared-history truncation.
        It never supplies mapping, signs a receipt or replaces auth/admission.
        """
        import aiohttp
        from open_webui.models.config import Config
        from open_webui.models.functions import Functions
        from open_webui.models.users import Users
        from open_webui.socket import main as socket_main
        from employee_budget_provenance import (ANONYMIZER_CHECKPOINT_FIELD, ANONYMIZER_CHECKPOINT_INPUT,
            anonymizer_checkpoint_digest, verify_anonymizer_receipt)
        from open_webui.routers.openai import convert_to_responses_payload, convert_responses_result
        model = MODELS[1]
        native_item = {"type": "reasoning", "id": "rs_native_witness", "summary": [], "encrypted_content": "unverified-witness-bytes"}
        represented = convert_to_responses_payload({"model": model, "messages": [
            {"role": "assistant", "content": "", "output": [copy.deepcopy(native_item)]},
            {"role": "user", "content": "Continue"}]})
        nonstream = convert_responses_result({"id": "r-native-witness", "model": model, "output": [copy.deepcopy(native_item)]})
        self.report["opaque_representation_witness"] = {"actual_input": represented, "actual_nonstream_result": nonstream,
            "origin_qualified": False, "scope": "pure native representation only; no provider or admission claim"}
        self.check("existing composite native stored-output path preserves opaque item", represented["input"][0] == native_item)
        self.models[model]["urlIdx"] = 1
        self.models[model]["info"]["meta"]["capabilities"].update(builtin_tools=True, web_search=True)
        self.models[model]["info"]["meta"]["builtinTools"] = {name: False for name in (
            "time", "user_input", "knowledge", "chats", "files", "subagents", "memory", "image_generation",
            "code_interpreter", "notes", "channels", "automations", "calendar", "user_webhooks", "skills")}
        self.models[model]["info"]["meta"]["builtinTools"]["web_search"] = True
        await Config.upsert({"web.search.enable": True})
        common = await Functions.get_function_valves_by_id(FILTER_ID)
        self.installed.valves = self.installed.Valves(**{**common,
            "anonymizer_operations": True, "anonymizer_response_barrier": True})
        await Functions.update_function_by_id(FILTER_ID, {"valves": self.installed.valves.model_dump()})
        projection = {"active": False, "mutate": False}
        prepared_views, emission_reads, results = [], [], []
        original_request, original_response = self.installed.request, self.installed.provider_response
        original_enabled = self.installed.provider_response_enabled
        selected_case = {"request": None, "enabled": None, "chat": None, "answer": None}

        async def observe_enabled(body: dict, __metadata__: dict = None, __request__=None) -> bool:
            enabled = await original_enabled(body, __metadata__=__metadata__, __request__=__request__)
            if selected_case["request"] is __request__:
                selected_case.update(enabled=enabled, chat=__metadata__.get("chat_id"),
                                     answer=__metadata__.get("message_id"))
            return enabled

        def committed_checkpoint(saved):
            meta = saved.get("meta") or {}
            for receipt in meta.get("owui_anonymizer", []):
                verified = verify_anonymizer_receipt(SECRET, receipt, actor_id=self.user.id, root_chat_id=self.chat)
                token = meta.get("owui_anonymizer_checkpoints", {}).get(verified["producer"]["call_id"])
                if token and anonymizer_checkpoint_digest(token) == verified.get("checkpoint_sha256"):
                    return True
            return False

        async def observe_response(body: dict, __body__: dict = None, __metadata__: dict = None, __request__=None,
                __provider_response_streaming__=None, __provider_response_completion__=None):
            admitted = await original_response(body, __body__=__body__, __metadata__=__metadata__, __request__=__request__,
                __provider_response_streaming__=__provider_response_streaming__,
                __provider_response_completion__=__provider_response_completion__)
            if not (isinstance(admitted, dict) and admitted.get("error")):
                saved = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
                self.check("checkpoint committed before native response consumer", committed_checkpoint(saved))
                self.check("both response carriers consumed before native consumer", ANONYMIZER_CHECKPOINT_FIELD not in
                    json.dumps(admitted) and "corporate_anonymizer_receipt" not in json.dumps(admitted))
            return admitted

        async def prepared_request(body: dict, __user__: dict = None, __metadata__: dict = None,
                                   __request__=None, __model__: dict = None, __event_emitter__=None):
            if projection["active"]:
                original = copy.deepcopy(body["messages"])
                reasoning = [copy.deepcopy(item) for message in original for item in message.get("output") or []
                             if item.get("type") == "reasoning" and item.get("encrypted_content")]
                self.check("native prepared payload retains actual stored opaque reasoning", bool(reasoning))
                call = copy.deepcopy(self.recovery_call)
                if projection["mutate"]:
                    call["function"]["arguments"] = '{"query":"changed source"}'
                body["messages"] = [*[message for message in original if message.get("role") == "system"],
                    {"role": "assistant", "content": "", "output": reasoning},
                    {"role": "assistant", "content": "", "tool_calls": [call]},
                    {"role": "tool", "tool_call_id": call["id"], "content": "Поставщик " + PERSON_DATV},
                    {"role": "user", "content": body["messages"][-1]["content"]}]
                prepared_views.append({"original": original, "truncated": copy.deepcopy(body["messages"])})
                self.check("prepared history truncation omits original seed prompt", "RECOVERY_REASONING_SEED" not in
                    json.dumps(body["messages"], ensure_ascii=False))
            return await original_request(body, __user__=__user__, __metadata__=__metadata__, __request__=__request__,
                __model__=__model__, __event_emitter__=__event_emitter__)

        async def emit(event, data=None, **kwargs):
            kind = (data.get("data") or {}).get("type") if isinstance(data, dict) else None
            public = json.dumps(data, ensure_ascii=False, default=str)
            if (selected_case["enabled"] is True and selected_case["chat"] == self.chat
                    and selected_case["answer"] == self.answer
                    and kind in {"chat:completion", "response:completion"}
                    and ("Принято:" in public or "call_recovery_seed" in public or OPAQUE in public)):
                with sqlite3.connect(Path(os.environ["DATA_DIR"]) / "webui.db") as sql:
                    row = sql.execute("SELECT chat FROM chat WHERE id=?", (self.chat,)).fetchone()
                saved = json.loads(row[0])["history"]["messages"][self.answer]
                self.check("independent SQL checkpoint precedes native output", committed_checkpoint(saved))
                emission_reads.append({"chat": self.chat, "answer": self.answer, "kind": kind})
            return await original_emit(event, data, **kwargs)

        async def control(action):
            async with aiohttp.ClientSession(trust_env=False, timeout=aiohttp.ClientTimeout(total=5)) as session:
                async with session.post(self.gateway.replace(":4000", ":4001") + "/recovery-control", json={"action": action}) as response:
                    self.check("bounded isolated recovery control", response.status == 200, action=action)
                    return await response.json()

        async def advance(prompt):
            parent = self.answer
            self.user_message, self.answer = identifier(), identifier()
            for mid, message in ((self.user_message, {"id": self.user_message, "role": "user", "parentId": parent,
                    "childrenIds": [self.answer], "content": prompt}),
                    (self.answer, {"id": self.answer, "role": "assistant", "parentId": self.user_message,
                    "childrenIds": [], "content": "", "model": model, "done": False})):
                await self.Chats.upsert_message_to_chat_by_id_and_message_id(self.chat, mid, message)
            body = self.body(model, prompt, stream=False)
            body["user_message"]["parentId"] = parent
            return body

        async def call(body, label, *, success=True, provider_calls=1, checkpoint=True):
            body.update(session_id="isolated-recovery-session", features={"web_search": True})
            before = await self.observation()
            request = self.request()
            selected_case.update(request=request, enabled=None, chat=None, answer=None)
            # A saved chat with a socket session dispatches native tasks. Keep
            # the actual owner's returned Task references, including tasks that
            # finish before dispatch returns; registry cleanup may already run.
            owned_tasks = {}
            native_create_task = self.main.create_task
            async def observe_task(*args, **kwargs):
                task_id, task = await native_create_task(*args, **kwargs)
                owned_tasks[task_id] = task
                return task_id, task
            dispatch = None
            try:
                with patch.object(self.main, "create_task", observe_task):
                    result = await self.main.chat_completion(request, body, self.user)
                    if isinstance(result, dict) and result.get("task_ids"):
                        dispatch = copy.deepcopy(result)
                        native_results = await asyncio.wait_for(asyncio.gather(
                            *(owned_tasks[task_id] for task_id in result["task_ids"])), timeout=90)
                        self.check("actual native dispatched tasks reached terminal", all(
                            owned_tasks[task_id].done() for task_id in result["task_ids"]), label=label)
                        result = native_results[0] if len(native_results) == 1 else native_results
                outcome = {"type": type(result).__name__, "status": getattr(result, "status_code", None),
                    "body": json.loads(result.body) if hasattr(result, "body") else result}
            except Exception as exc:
                outcome = {"type": type(exc).__name__, "error": str(exc)}
            after = await self.observation()
            saved = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
            observed = {"label": label, "dispatch": dispatch, "outcome": outcome, "saved": saved,
                "barrier_selected": selected_case["enabled"],
                "calls": after["requests"][len(before["requests"]):], "before": before, "after": after}
            results.append(observed)
            # Keep completed native calls if the external process lifecycle
            # interrupts this fixture before its final report writer runs.
            self.report["recovery"] = {"results": results, "prepared": prepared_views, "emission_sql": emission_reads}
            (self.output / "saved-chat-receipt.safe.json").write_text(
                json.dumps(self.report, ensure_ascii=False, indent=2), encoding="utf-8")
            self.check("actual recovery provider call count", len(observed["calls"]) == provider_calls, label=label)
            if success:
                self.check("native saved continuation accepted", not saved.get("error")
                    and (committed_checkpoint(saved) if checkpoint else not (saved.get("meta") or {}).get("owui_anonymizer_checkpoints")), label=label)
                wire = json.dumps(observed["calls"], ensure_ascii=False)
                self.check("originals and internal bulk absent from actual provider input", not any(original in wire
                    for original in (PERSON, PERSON_DATV, COMPANY, ANONYMIZER_CHECKPOINT_INPUT, ANONYMIZER_CHECKPOINT_FIELD)), label=label)
            else:
                public = json.dumps({"outcome": outcome, "assistant": saved}, ensure_ascii=False, default=str)
                self.check("recovery failure has no completed output or original release", bool(saved.get("error"))
                    and not saved.get("content") and not saved.get("output") and "Принято:" not in public, label=label)
            return observed

        async def off_case():
            self.installed.valves.anonymizer_response_barrier = False
            await Functions.update_function_by_id(FILTER_ID, {"valves": self.installed.valves.model_dump()})
            projection["active"] = False
            await self.create_chat(model, PERSON + " RECOVERY_OFF")
            off = await call(self.body(model, PERSON + " RECOVERY_OFF", stream=False), "off", checkpoint=False)
            self.check("OFF retains prior wire without new opaque carrier", ANONYMIZER_CHECKPOINT_FIELD not in
                json.dumps(off["outcome"]) and "checkpoint_sha256" not in json.dumps(off["outcome"]))
            self.check("OFF native consumer completes saved nonstream session without checkpoint", off["barrier_selected"] is False
                and off["saved"].get("done") is True and not off["saved"].get("error")
                and any(item.get("type") == "message" for item in off["saved"].get("output", [])))

        self.installed.request, self.installed.provider_response = prepared_request, observe_response
        self.installed.provider_response_enabled = observe_enabled
        original_emit = socket_main.sio.emit
        try:
            with patch.object(socket_main.sio, "emit", emit):
                if off_only:
                    await off_case()
                    return
                seed_prompt = "Покупатель " + PERSON + "; поставщик " + PERSON_DATV + "; компания " + COMPANY + ". RECOVERY_REASONING_SEED"
                await self.create_chat(model, seed_prompt)
                reason_seed = await call(self.body(model, seed_prompt, stream=True), "reasoning_seed")
                self.check("new safe-origin reasoning stored in actual assistant output", any(item.get("encrypted_content") == OPAQUE
                    for item in reason_seed["saved"].get("output", [])))
                self.check("opaque bytes have signed protected-input source proof", any(receipt.get("opaque_protocol")
                    and receipt.get("request_sha256") and receipt.get("checkpoint_sha256")
                    for receipt in reason_seed["saved"]["meta"]["owui_anonymizer"]))
                tool_seed = await call(await advance(COMPANY + " RECOVERY_TOOL_SEED"), "tool_seed")
                self.recovery_call = tool_seed["outcome"]["body"]["choices"][0]["message"]["tool_calls"][0]
                raw_calls = [item for record in tool_seed["after"]["raw_sdk"][len(tool_seed["before"]["raw_sdk"]):]
                             if record["kind"] == "nonstream" for item in record["before"].get("output", [])
                             if item.get("type") == "function_call"]
                raw_arguments = raw_calls[-1]["arguments"]
                self.check("native served case is ambiguous without raw source", PERSON_DATV in self.recovery_call["function"]["arguments"]
                    and "|datv]]" in raw_arguments and raw_arguments != self.recovery_call["function"]["arguments"])
                self.check("nonstream call source is checkpoint rather than invented saved call slot", not any(
                    item.get("type") == "function_call" for item in tool_seed["saved"].get("output", [])))
                await control("miss_company")
                old_process = await control("restart")
                old_identity = old_process["pid"], old_process["process_start_ticks"]
                deadline = asyncio.get_running_loop().time() + 60
                while True:
                    try:
                        fresh = await self.observation()
                        async with aiohttp.ClientSession(trust_env=False, timeout=aiohttp.ClientTimeout(total=2)) as session:
                            async with session.get(self.gateway + "/health/liveliness") as ready:
                                if (fresh["pid"], fresh["process_start_ticks"]) != old_identity and ready.status == 200:
                                    break
                    except (OSError, asyncio.TimeoutError):
                        pass
                    if asyncio.get_running_loop().time() >= deadline:
                        raise AssertionError("Exact owned gateway restart deadline exceeded")
                    await asyncio.sleep(0.5)
                self.check("actual gateway process restarted with native Fernet available",
                    (fresh["pid"], fresh["process_start_ticks"]) != old_identity
                    and fresh["crypto"]["native_fernet"])
                projection["active"] = True
                for mode in ("restart", "ttl", "eviction"):
                    if mode == "ttl":
                        await asyncio.sleep(5.2)
                    if mode == "eviction":
                        own = self.chat, self.user_message, self.answer
                        projection["active"] = False
                        await self.create_chat(model, PERSON + " RECOVERY_EVICT")
                        await call(self.body(model, PERSON + " RECOVERY_EVICT", stream=False), "evicting_chat")
                        self.chat, self.user_message, self.answer = own
                        projection["active"] = True
                    result = await call(await advance(COMPANY + " Продолжи. RECOVERY_CONTINUE " + mode), mode)
                    item = result["calls"][0]["body"]
                    inputs = item["input"]
                    actual = next(value for value in inputs if value.get("type") == "function_call")
                    self.check("exact prior raw tool JSON replayed after RAM loss", actual["arguments"] == raw_arguments, mode=mode)
                    self.check("safe-origin encrypted reasoning reused verbatim", any(value.get("encrypted_content") == OPAQUE for value in inputs), mode=mode)
                    buyer = re.search(r"\[\[PER:[^\[\]]+\]\]", actual["arguments"]).group()
                    supplier = re.search(r"\[\[PER:[^\[\]]+\]\]", json.dumps(inputs[2])).group()
                    self.check("roles and different exact raw forms survive truncated payload", [value.get("type") for value in inputs]
                        == ["reasoning", "function_call", "function_call_output", "message"]
                        and inputs[-1]["role"] == "user" and "|datv]]" in actual["arguments"]
                        and buyer != supplier and "Поставщик" in json.dumps(inputs[2], ensure_ascii=False), mode=mode)
                    contexts = [event for event in result["after"]["contexts"] if event["context"] == self.chat]
                    self.check("native cold Session restores inventory before provider", contexts[-1]["present_before"] is False
                        and contexts[-1]["inventory_after"] >= 4 and contexts[-1]["opaque_after"] >= 1, mode=mode)
                    self.check("missed company recovered through native known recognizer", any(COMPANY in entry.get("deny_list", [])
                        for batch in result["after"]["detector_batches"] for entry in batch.get("ad_hoc_recognizers") or []), mode=mode)
                self.check("native TTL and idle eviction both occurred", any(event["context"] == self.chat and event["age"] >= event["ttl"]
                    for event in result["after"]["removals"]) and any(event["context"] == self.chat and event["age"] < event["ttl"]
                    for event in result["after"]["removals"]))
                projection["mutate"] = True
                await call(await advance(COMPANY + " RECOVERY_CHANGED_ARGS"), "changed_args", success=False, provider_calls=0)
                projection["mutate"] = False
                source_answer = tool_seed["saved"]["id"]
                original_source = await self.Chats.get_message_by_id_and_message_id(self.chat, source_answer)
                async with self.Chats.edit_message_output(self.chat, source_answer) as message:
                    key = next(iter(message["meta"]["owui_anonymizer_checkpoints"]))
                    message["meta"]["owui_anonymizer_checkpoints"][key] += "mutated"
                await call(await advance(COMPANY + " RECOVERY_TAMPERED_CHECKPOINT"), "tampered_checkpoint", success=False, provider_calls=0)
                await self.Chats.upsert_message_to_chat_by_id_and_message_id(self.chat, source_answer, original_source)
                # Source packet copied into another root/actor is an actual
                # native SQL artifact mutation, not a forged expected digest.
                source_meta = copy.deepcopy(original_source["meta"])
                root = self.chat, self.user_message, self.answer, self.user
                projection["active"] = False
                for foreign_actor in (False, True):
                    if foreign_actor:
                        self.user = await Users.insert_new_user(SERVICE_PAYER, "Other fixed user", "other@example.invalid", role="admin")
                    await self.create_chat(model, PERSON + " RECOVERY_FOREIGN_SOURCE")
                    async with self.Chats.edit_message_output(self.chat, self.answer) as message:
                        message["meta"] = copy.deepcopy(source_meta)
                    await call(self.body(model, PERSON + " RECOVERY_FOREIGN_SOURCE", stream=False),
                        "foreign_actor" if foreign_actor else "foreign_root", success=False, provider_calls=0)
                    self.chat, self.user_message, self.answer, self.user = root
                projection["active"] = True
                seed_source = await self.Chats.get_message_by_id_and_message_id(self.chat, reason_seed["saved"]["id"])
                async with self.Chats.edit_message_output(self.chat, reason_seed["saved"]["id"]) as message:
                    next(item for item in message["output"] if item.get("type") == "reasoning")["encrypted_content"] = "legacy-unverified-opaque"
                await call(await advance(COMPANY + " RECOVERY_UNKNOWN_OPAQUE"), "unknown_opaque", success=False, provider_calls=0)
                await self.Chats.upsert_message_to_chat_by_id_and_message_id(self.chat, reason_seed["saved"]["id"], seed_source)
                projection["active"] = False
                original_edit = self.Chats.edit_message_output
                storage_attempts = []
                @asynccontextmanager
                async def fail_commit(chat, answer):
                    async with original_edit(chat, answer) as message:
                        yield message
                        if (message.get("meta") or {}).get("owui_anonymizer_checkpoints"):
                            storage_attempts.append({"chat": chat, "answer": answer})
                            raise OSError("Fixed native checkpoint commit failure")
                with patch.object(self.Chats, "edit_message_output", fail_commit):
                    failed = await call(await advance(COMPANY + " RECOVERY_TOOL_SEED"), "checkpoint_storage_failure", success=False)
                self.check("failed checkpoint transaction released no receipt or bulk", bool(storage_attempts)
                    and not (failed["saved"].get("meta") or {}).get("owui_anonymizer")
                    and not (failed["saved"].get("meta") or {}).get("owui_anonymizer_checkpoints"))
                logs = json.dumps((await self.observation())["native_logging"], ensure_ascii=False)
                self.check("internal bulk absent from native Logging", ANONYMIZER_CHECKPOINT_FIELD not in logs
                    and ANONYMIZER_CHECKPOINT_INPUT not in logs and COMPANY not in logs)
                history = await self.Chats.get_messages_map_by_chat_id(self.chat)
                self.check("native history and used reasoning retained through recovery", reason_seed["saved"]["id"] in history
                    and tool_seed["saved"]["id"] in history
                    and any(item.get("encrypted_content") == OPAQUE
                        for item in history[reason_seed["saved"]["id"]].get("output", [])))
                await off_case()
        finally:
            self.installed.request, self.installed.provider_response = original_request, original_response
            self.installed.provider_response_enabled = original_enabled
            self.report["recovery"] = {"results": results, "prepared": prepared_views, "emission_sql": emission_reads}


async def execute(args):
    proof = SavedChatProof(args.output, args.gateway, args.budget_source)
    proof.catalog_case_selection = getattr(args, "catalog_cases", "all")
    try:
        if args.catalog_fixture:
            await proof.prepare_catalog(args.catalog_fixture)
        else:
            await proof.prepare()
        for phase in args.phases.split(","):
            await getattr(proof, phase)()
        proof.report["success"] = True
    except BaseException as exc:
        proof.report["success"] = False
        proof.report["failure"] = {"type": type(exc).__name__, "message": str(exc)}
        raise
    finally:
        if hasattr(proof, "catalog"):
            required = ({row["id"] for row in proof.catalog["models"] if row["is_active"]}
                        | {row["id"] for row in proof.catalog["catalog"]["admin"]}
                        | {row["model_name"] for row in proof.catalog["gateway_models"]})
            cases = proof.report.get("catalog_cases", [])
            proof.report["catalog_unrun_models"] = sorted(required - {row["model"] for row in cases})
            planned = proof.report.get("catalog_planned_case_count")
            proof.report["catalog_unfinished_case_count"] = max(0, planned - len(cases)) if planned is not None else None
        if hasattr(proof, "http_observer"):
            proof.http_observer.stop()
        from open_webui.utils import session_pool
        await session_pool.close_session()
        with (args.output / "saved-chat-receipt.safe.json").open("w", encoding="utf-8") as stream:
            json.dump(proof.report, stream, ensure_ascii=False, indent=2, default=str)
            stream.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--gateway", required=True)
    parser.add_argument("--budget-source", type=Path, required=True)
    parser.add_argument("--phases", default="carriers,storage_failure,history,responses")
    parser.add_argument("--catalog-fixture", type=Path)
    parser.add_argument("--catalog-cases", choices=("all", "tasks"), default="all")
    args = parser.parse_args()
    if bool(args.catalog_fixture) != (args.phases in ("catalog_all", "api_jwt_http_frontdoor", "api_jwt_http_continuation")):
        parser.error("catalog and JWT HTTP phases require their pinned fixture as separate bounded phases")
    args.output.mkdir(parents=True, exist_ok=True)
    if any(phase in ("research_native", "research_native_remaining", "research_native_legacy") for phase in args.phases.split(",")):
        # Match the observed native policy; fixed transport is not a local-fetch bypass.
        os.environ.update(ENABLE_LOCAL_WEB_FETCH="false", ENABLE_RAG_LOCAL_WEB_FETCH="false",
                          AIOHTTP_CLIENT_ALLOW_REDIRECTS="true")
    with tempfile.TemporaryDirectory(prefix="saved-chat-receipt-") as data:
        os.environ.update(DATA_DIR=data, STATIC_DIR=data + "/static", DATABASE_URL="sqlite:///" + data + "/webui.db",
            WEBUI_SECRET_KEY="isolated-saved-chat-only", OFFLINE_MODE="true", ENABLE_PIP_INSTALL_FRONTMATTER_REQUIREMENTS="false",
            SCARF_NO_ANALYTICS="true", DO_NOT_TRACK="true", ENABLE_FORWARD_USER_INFO_HEADERS="true",
            RECEIPT_PROOF_OUTPUT=str(args.output))
        asyncio.run(execute(args))
