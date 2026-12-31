"""Native-owner boundary unit checks; real WebUI/browser proof is still required."""

import ast
import copy
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from dataclasses import replace
from decimal import Decimal
import importlib.util
import json
import os
from pathlib import Path
import sys
import subprocess
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch
from uuid import NAMESPACE_URL, uuid5

from test_anonymizer_context import native_builtin_modules


HERE = Path(__file__).parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


protocol = load("employee_budget_provenance", HERE / "provenance.py")
if "employee_budget_webui_model_binding" not in sys.modules:
    load("employee_budget_webui_model_binding", HERE / "webui_model_binding.py")
extension = load("cost_filter_under_test", HERE / "cost_filter.py")
native_root = Path(os.environ.get("GOAL584_NATIVE_SOURCE_ROOT", str(
    HERE.parents[1] / "local/goal584/cost-display/open-webui/backend/open_webui")))
native_ids = native_root / "utils/model_ids.py"
if not native_ids.exists():
    native_ids = Path("/app/backend/open_webui/utils/model_ids.py")
prefix_owner = load("native_model_ids_for_cost_test", native_ids) if native_ids.exists() else None
USER, OTHER, CHAT, ANSWER, CHILD_CHAT, CHILD_ANSWER, NEXT_ANSWER = (
    str(uuid5(NAMESPACE_URL, name)) for name in
    ("user", "other", "chat", "answer", "child-chat", "child-answer", "next-answer"))
SECRET = "synthetic-only-test-gateway-secret-" * 2
MODEL = "goal584-a"


def module(**values):
    result = ModuleType("native_owner_fixture")
    result.__dict__.update(values)
    return result


def native_functions(path, names, namespace):
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    nodes = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
             and node.name in names]
    if {node.name for node in nodes} != set(names):
        raise AssertionError("Required native outlet boundary missing")
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec",
                 flags=__import__("__future__").annotations.compiler_flag), namespace)


class CostFilterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        if prefix_owner is None:
            self.skipTest("Exact native model-ID helper missing; actual-image proof remains required")
        self.user = SimpleNamespace(id=USER, role="user")
        self.actor = {"id": USER}
        self.model = {"id": MODEL, "owned_by": "openai"}
        self.metadata = {"user_id": USER, "chat_id": CHAT, "message_id": ANSWER,
                         "chat_context": {"messages": [], "params": {}}, "internal": False}
        self.request = SimpleNamespace(state=SimpleNamespace(internal=False, metadata=self.metadata),
            app=SimpleNamespace(state=SimpleNamespace(OPENAI_MODELS={MODEL: {"urlIdx": 0}})))
        self.messages = {(CHAT, ANSWER): {"id": ANSWER, "role": "assistant", "model": MODEL},
                         (CHAT, NEXT_ANSWER): {"id": NEXT_ANSWER, "role": "assistant", "model": MODEL},
                         (CHILD_CHAT, CHILD_ANSWER): {"id": CHILD_ANSWER, "role": "assistant", "model": MODEL}}
        self.chats = SimpleNamespace(get_accessible_chat_by_id=AsyncMock(return_value=SimpleNamespace(user_id=USER)),
            get_message_by_id_and_message_id=AsyncMock(side_effect=lambda chat, answer: self.messages.get((chat, answer))),
            get_chat_by_id_and_user_id=AsyncMock(return_value=SimpleNamespace(user_id=USER, chat={"history": {"messages": {}}})),
            get_messages_map_by_chat_id=AsyncMock(side_effect=lambda chat: {
                mid: value for (cid, mid), value in self.messages.items() if cid == chat}))
        self.models = SimpleNamespace(get_model_by_id=AsyncMock(return_value=SimpleNamespace(base_model_id=None)))
        self.connection = AsyncMock(return_value=("http://proxy:4000/v1", SECRET, {}))
        misc_owner = module()
        native_functions(native_root / "utils/misc.py", {"get_message_list"}, misc_owner.__dict__)
        modules = {name: module() for name in ("open_webui", "open_webui.models", "open_webui.routers", "open_webui.utils")}
        modules.update({"open_webui.models.users": module(Users=SimpleNamespace(get_user_by_id=AsyncMock(return_value=self.user))),
            "open_webui.env": module(VERSION="0.12.2"),
            "open_webui.models.chats": module(Chats=self.chats),
            "open_webui.models.models": module(Models=self.models),
            "open_webui.models.config": module(Config=SimpleNamespace(get=AsyncMock(return_value=False))),
            "open_webui.routers.openai": module(get_openai_connection=self.connection),
            "open_webui.utils.misc": misc_owner,
            "open_webui.utils.model_ids": prefix_owner})
        self.patch = patch.dict(sys.modules, modules)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.filter = extension.Filter()
        self.filter.valves.ledger_base_url = "http://proxy:4000"

    def body(self):
        return {"model": MODEL, "messages": [{"role": "system", "content": "Keep context"},
                {"role": "user", "content": "Hi"}], "tools": [{"type": "function", "function": {"name": "fixture"}}],
                "stream": True, "max_tokens": 5}

    async def sign(self, body=None, emitter=None):
        body = self.body() if body is None else body
        request = self.request
        if self.metadata.get("chat_id") == "":
            from starlette.requests import Request
            # Freeze the caller's HTTP bytes before the filter can mutate body.
            raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
            async def receive():
                return {"type": "http.request", "body": raw, "more_body": False}
            request = Request({"type": "http", "method": "POST", "path": "/api/chat/completions",
                "headers": [(b"content-type", b"application/json")], "app": self.request.app,
                "state": vars(self.request.state)}, receive)
            await request.body()
        return await self.filter.request(body,
            __user__=self.actor, __metadata__=self.metadata, __request__=request, __model__=self.model,
            __event_emitter__=emitter)

    async def test_server_mode_preserves_off_context_and_requires_on_response_capability(self):
        native = module(
            native_provider_response_available=Mock(return_value=False),
            native_anonymizer_permissions=AsyncMock(return_value={"operations": {}, "url_hashes": [],
                "inventory": [], "protocol_calls": {}, "continuity": "new"}),
            bind_native_anonymizer_producer=Mock(),
            bind_native_office_history=AsyncMock(),
        )
        sys.modules["open_webui.env"].VERSION = "0.14.1"
        self.filter.valves.anonymizer_response_barrier = True
        self.filter.valves.anonymizer_operations = True
        self.filter.valves.anonymizer_office_workflow = True
        body = self.body()
        before = copy.deepcopy(body)
        with patch.dict(sys.modules, {"employee_budget_anonymizer_native": native}):
            with patch.dict(os.environ, {"OWUI_ANONYMIZER_MODE": "off"}):
                result = await self.sign(body)
                self.assertEqual({key: result[key] for key in before}, before)
                self.assertFalse(await self.filter.provider_response_enabled(result, self.metadata, self.request))
                claims = protocol.decode_call(result["litellm_metadata"]["owui_budget_provenance"],
                                              SECRET, user_id=USER, model=MODEL)
                self.assertNotIn("anonymizer", claims)
                native.bind_native_anonymizer_producer.assert_called_once_with(
                    self.request, self.metadata, claims, SECRET, self.user)
                native.bind_native_office_history.assert_awaited_once_with(
                    body, self.metadata, self.request, self.user, CHAT, SECRET)
                native.native_provider_response_available.assert_not_called()
                native.native_anonymizer_permissions.assert_not_awaited()

            self.filter.valves.anonymizer_response_barrier = False
            self.filter.valves.anonymizer_operations = False
            self.filter.valves.anonymizer_office_workflow = False
            with patch.dict(os.environ, {"OWUI_ANONYMIZER_MODE": "on"}):
                with self.assertRaises(extension.HTTPException) as denied:
                    await self.sign()
                self.assertEqual(denied.exception.status_code, 503)
                native.native_anonymizer_permissions.assert_not_awaited()
                native.native_provider_response_available.return_value = True
                result = await self.sign()
                claims = protocol.decode_call(result["litellm_metadata"]["owui_budget_provenance"],
                                              SECRET, user_id=USER, model=MODEL)
                self.assertIs(claims["anonymizer"]["saved_checkpoint"], True)
                self.assertTrue(native.native_anonymizer_permissions.await_args.kwargs["office_workflow"])
                native.bind_native_office_history.assert_awaited_once()

    async def test_off_emits_native_status_once_only_for_qualified_interactive_root(self):
        emitter = AsyncMock()
        owner = AsyncMock(return_value=emitter)
        native = module(bind_native_anonymizer_producer=Mock(), bind_native_office_history=AsyncMock())
        self.metadata["session_id"] = "browser-session"
        self.actor["valves"] = self.filter.UserValves(enabled=False)
        with patch.dict(os.environ, {"OWUI_ANONYMIZER_MODE": "off"}), patch.dict(sys.modules, {
            "employee_budget_anonymizer_native": native, "open_webui.socket.main": module(get_event_emitter=owner),
        }):
            self.connection.return_value = ("http://other:4000/v1", SECRET, {})
            with self.assertRaisesRegex(ValueError, "anonymizer_response_connection_not_qualified"):
                await self.sign(emitter=emitter)
            owner.assert_not_called()
            self.connection.return_value = ("http://proxy:4000/v1", SECRET, {})

            await self.sign(emitter=emitter)
            await self.sign(emitter=emitter)
            owner.assert_awaited_once_with(self.metadata, update_db=False)
            emitter.assert_awaited_once_with({"type": "status", "data": {
                "action": "staff_anonymizer_mode", "description": "Обезличивание в этом чате выключено",
                "done": True,
            }})

            self.metadata.update(internal=True, chat_id=CHILD_CHAT, message_id=CHILD_ANSWER,
                                 chat_context=self.metadata["chat_context"].copy())
            self.request.state.internal = True
            await self.sign(emitter=emitter)
            owner.assert_awaited_once()

    async def test_1c_native_api_key_uses_owned_saved_root_in_both_staff_modes(self):
        user_message_id = str(uuid5(NAMESPACE_URL, "1c-user-message"))
        self.request.scope = {"method": "POST", "path": "/api/chat/completions"}
        self.request.state.auth_type = "api_key"
        self.request.state.user = self.user
        self.metadata["user_message_id"] = user_message_id
        self.messages[(CHAT, ANSWER)]["parentId"] = user_message_id
        # Native dispatch shallow-merges its initial metadata before request Filters.
        self.request.state.metadata = self.metadata.copy()
        original = self.body()
        native = module(native_provider_response_available=lambda: False)
        with patch.dict(sys.modules, {"employee_budget_anonymizer_native": native}):
            for mode in ("off", "on", "off", "on"):
                with self.subTest(mode=mode), patch.dict(os.environ, {
                    "OWUI_ANONYMIZER_MODE": mode, "OWUI_1C_API_OWNER_ID": USER,
                }):
                    result = await self.sign(copy.deepcopy(original))
                    self.assertEqual({key: result[key] for key in original}, original)
                    claims = protocol.decode_call(result["litellm_metadata"]["owui_budget_provenance"],
                                                  SECRET, user_id=USER, model=MODEL)
                    self.assertEqual((claims["sub"], claims["root_chat_id"], claims["root_answer_id"]),
                                     (USER, CHAT, ANSWER))
                    self.assertIs(claims["one_c"], True)
                    self.assertNotIn("anonymizer", claims)
                    self.assertFalse(await self.filter.provider_response_enabled(
                        result, self.metadata, self.request))

            with patch.dict(os.environ, {"OWUI_ANONYMIZER_MODE": "on", "OWUI_1C_API_OWNER_ID": USER}):
                self.request.state.auth_type = "jwt"
                with self.assertRaises(extension.HTTPException) as denied:
                    await self.sign()
                self.assertEqual(denied.exception.status_code, 503)
                self.request.state.auth_type = "api_key"
                self.request.state.metadata["user_message_id"] = NEXT_ANSWER
                with self.assertRaises(extension.HTTPException):
                    await self.sign()
                self.request.state.metadata["user_message_id"] = user_message_id
                self.messages[(CHAT, ANSWER)]["parentId"] = NEXT_ANSWER
                with self.assertRaisesRegex(ValueError, "integration_answer_parent"):
                    await self.sign()
                self.messages[(CHAT, ANSWER)]["parentId"] = user_message_id
                self.chats.get_accessible_chat_by_id.return_value = SimpleNamespace(user_id=OTHER)
                with self.assertRaisesRegex(ValueError, "chat_access"):
                    await self.sign()

    async def test_response_barrier_flag_is_separate_and_binds_each_signed_round(self):
        issuer = load("employee_budget_anonymizer_native", HERE / "anonymizer_native.py")
        self.filter.valves.anonymizer_response_barrier = True
        self.assertFalse(self.filter.valves.anonymizer_operations)
        user_message_id = str(uuid5(NAMESPACE_URL, "parent-user-message"))
        self.messages[(CHAT, user_message_id)] = {"id": user_message_id, "role": "user"}
        self.messages[(CHAT, ANSWER)]["parentId"] = user_message_id
        self.request.state.metadata = {"chat_id": CHAT, "user_message_id": user_message_id}
        with patch.object(issuer, "native_history_context", wraps=issuer.native_history_context) as read_history:
            prepared = await self.sign()
        read_history.assert_awaited_once()
        self.assertIs(read_history.await_args.kwargs.get("metadata"), self.metadata)
        self.assertTrue(await self.filter.provider_response_enabled(prepared, self.metadata, self.request, __provider_response_streaming__=False, __provider_response_completion__=None))
        before = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]
        before["response_accepted"] = True
        await self.sign(prepared)
        after = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]
        self.assertNotEqual(before["receipt"]["producer"]["call_id"], after["receipt"]["producer"]["call_id"])
        self.assertNotIn("response_accepted", after)

    async def test_response_barrier_on_unsaved_api_binds_native_operation_and_preserves_input(self):
        load("employee_budget_anonymizer_native", HERE / "anonymizer_native.py")
        self.api_context()
        self.filter.valves.anonymizer_response_barrier = True
        for stream in (False, True):
            body = self.body()
            body["stream"] = stream
            before = copy.deepcopy(body)
            prepared = await self.sign(body)
            self.assertEqual({key: value for key, value in prepared.items() if key != "litellm_metadata"}, before)
            self.assertTrue(await self.filter.provider_response_enabled(prepared, self.metadata, self.request, __provider_response_streaming__=False, __provider_response_completion__=None))
            claims = protocol.decode_api_call(prepared["litellm_metadata"]["owui_budget_provenance"], SECRET,
                user_id=USER, model=MODEL)
            self.assertEqual(claims["anonymizer"]["continuity"], "new")
            self.assertEqual(claims["anonymizer"]["operations"]["fixture"]["operation"], "client_return")
            private = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]
            self.assertEqual(private["receipt"]["producer"], {"call_id": claims["jti"], "model": MODEL,
                "operation_id": claims["operation_id"]})
            self.assertIsNone(private["receipt"]["root_chat_id"])
            self.assertNotIn("root_message_id", private)
            self.assertNotIn("response_accepted", private)
            event = {"choices": [{"message": {"content": "accepted"}}], "provider_specific_fields": {
                "corporate_anonymizer_receipt": protocol.sign_anonymizer_receipt(SECRET, private["receipt"])}}
            admitted = await self.filter.provider_response(event, prepared, self.metadata, self.request, __provider_response_streaming__=False, __provider_response_completion__=None)
            self.assertEqual(admitted["choices"][0]["message"]["content"], "accepted")
            self.assertNotIn("corporate_anonymizer_receipt", admitted["provider_specific_fields"])
            self.chats.get_chat_by_id_and_user_id.assert_not_called()
            self.chats.get_message_by_id_and_message_id.assert_not_called()

    async def test_response_barrier_api_refuses_missing_receipt_and_resolved_executor(self):
        load("employee_budget_anonymizer_native", HERE / "anonymizer_native.py")
        self.api_context()
        self.filter.valves.anonymizer_response_barrier = True
        prepared = await self.sign()
        with self.assertRaisesRegex(ValueError, "anonymizer_response_receipt_required"):
            await self.filter.provider_response({"choices": [{"message": {"content": "withheld"}}]},
                prepared, self.metadata, self.request, __provider_response_streaming__=False, __provider_response_completion__=None)
        self.metadata["tools"] = {"fixture": {"callable": lambda: None}}
        with self.assertRaisesRegex(ValueError, "anonymizer_api_return_context"):
            await self.sign()

    async def test_api_opaque_admission_uses_trusted_server_barrier_flag_before_signing(self):
        load("employee_budget_anonymizer_native", HERE / "anonymizer_native.py")
        self.api_context()
        self.request.state.auth_type = "jwt"
        self.filter.valves.anonymizer_response_barrier = True
        body = self.body()
        # Native Responses SSE returns these output items; the same-model
        # history converter keeps encrypted reasoning in assistant.output.
        body["messages"].insert(1, {"role": "assistant", "content": "prior answer", "output": [
            {"type": "reasoning", "id": "rs-native", "summary": [], "encrypted_content": "opaque-exact-bytes"}]})
        before = copy.deepcopy(body)
        with self.assertRaisesRegex(ValueError, "anonymizer_api_opaque_history"):
            await self.sign(body)
        self.assertEqual(body, before)
        self.assertNotIn(extension.ISSUED_SCOPE, self.metadata)
        self.filter.valves.anonymizer_response_barrier = False
        self.filter.valves.anonymizer_operations = True
        self.metadata["anonymizer_response_barrier"] = True
        signed = await self.sign(body)
        self.assertEqual(signed["messages"], before["messages"])
        claims = protocol.decode_api_call(signed["litellm_metadata"]["owui_budget_provenance"], SECRET,
            user_id=USER, model=MODEL)
        self.assertNotIn("continuity", claims["anonymizer"])

    async def test_response_barrier_saved_chat_api_principal_keeps_chat_contract(self):
        load("employee_budget_anonymizer_native", HERE / "anonymizer_native.py")
        self.request.state.auth_type = "api_key"
        self.request.state.user = self.user
        self.request.state.metadata = self.metadata
        self.filter.valves.anonymizer_response_barrier = True
        prepared = await self.sign()
        self.assertNotEqual(self.metadata[extension.ISSUED_SCOPE].get("category"), "api")
        self.assertTrue(await self.filter.provider_response_enabled(prepared, self.metadata, self.request, __provider_response_streaming__=False, __provider_response_completion__=None))

    async def test_response_barrier_on_other_native_connection_refuses_instead_of_exempting(self):
        self.connection.return_value = ("https://unqualified-provider.invalid/v1", "synthetic-other-key", {})
        prepared = await self.sign()
        self.assertTrue(self.metadata[extension.SKIPPED_SCOPE])
        self.assertNotIn("litellm_metadata", prepared)
        self.filter.valves.anonymizer_response_barrier = True
        with self.assertRaisesRegex(ValueError, "connection_not_qualified"):
            await self.sign()
        self.assertNotIn(extension.ISSUED_SCOPE, self.metadata)

    async def test_native_anonymizer_peer_composes_with_existing_personal_signing(self):
        load("employee_budget_anonymizer_native", HERE / "anonymizer_native.py")
        tools = module(builtin=SimpleNamespace(search_web=lambda: None, fetch_url=lambda: None))
        self.request.state.metadata = self.metadata
        self.filter.valves.anonymizer_operations = True
        with patch.dict(sys.modules, {"open_webui.tools": tools}):
            prepared = await self.sign()
        claims = protocol.decode_call(prepared["litellm_metadata"]["owui_budget_provenance"], SECRET,
                                      user_id=USER, model=MODEL)
        self.assertEqual((claims["sub"], claims["root_chat_id"]), (USER, CHAT))
        self.assertEqual(claims["anonymizer"]["operations"], {})
        self.assertEqual(prepared["messages"], self.body()["messages"])

    async def test_native_followup_replaces_body_proof_and_verified_private_producer(self):
        peer = load("employee_budget_anonymizer_native", HERE / "anonymizer_native.py")
        source = native_root / "utils/middleware.py"
        if not source.is_file():
            self.skipTest("Exact native middleware source required for followup constructor")
        self.assertEqual(__import__("hashlib").sha256(source.read_bytes()).hexdigest(),
            "d0c6eb1d111db4f977da98d14f2f0f668b828729f304469cebb9d11d8cf35201")
        url = "https://example.org/company"
        async def search_web(query):
            return json.dumps([{"link": url}])
        builtin = module(builtin=SimpleNamespace(search_web=search_web, fetch_url=lambda: None))
        spec = {"name": "search_web", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}
        self.metadata["tools"] = {"search_web": {"tool_id": "builtin:search_web", "type": "builtin", "callable": search_web, "spec": spec}}
        self.request.state.metadata = self.metadata
        self.filter.valves.anonymizer_operations = True
        body = self.body()
        body["tools"] = [{"type": "function", "function": spec}]
        recorder = AsyncMock()
        with patch.dict(sys.modules, native_builtin_modules(builtin, {search_web: spec}, provenance=protocol)), \
                patch.object(peer, "_record_native_execution", recorder):
            first = await self.sign(body)
            original_token = first["litellm_metadata"]["owui_budget_provenance"]
            before = protocol.decode_call(original_token, SECRET, user_id=USER, model=MODEL)
            result = await self.metadata["tools"]["search_web"]["callable"](query="example")
            # Execute the exact normal native tool-loop shallow constructor.
            tree = ast.parse(source.read_text(encoding="utf-8"))
            assignment = next(node for node in ast.walk(tree) if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == "new_form_data" for target in node.targets)
                and isinstance(node.value, ast.Dict) and {"model", "stream", "metadata"} <= {
                    key.value for key in node.value.keys if isinstance(key, ast.Constant)})
            namespace = {"form_data": first, "model_id": MODEL, "metadata": self.metadata}
            exec(compile(ast.Module(body=[assignment], type_ignores=[]), str(source), "exec"), namespace)
            following = namespace["new_form_data"]
            following["messages"] = [*first["messages"], {"role": "assistant", "tool_calls": [{"id": "search-call",
                "function": {"name": "search_web", "arguments": '{"query":"example"}'}}]},
                {"role": "tool", "tool_call_id": "search-call", "content": result}]
            expected_messages = copy.deepcopy(following["messages"])
            self.assertEqual(following["litellm_metadata"]["owui_budget_provenance"], original_token)
            self.assertIs(self.request.state.metadata, self.metadata)
            self.assertIsNone(getattr(self.request.state, "litellm_metadata", None))
            signed = await self.sign(following)
            after = protocol.decode_call(signed["litellm_metadata"]["owui_budget_provenance"], SECRET, user_id=USER, model=MODEL)
        self.assertNotEqual(before["jti"], after["jti"])
        self.assertEqual(before["root_chat_id"], after["root_chat_id"])
        self.assertEqual(before["anonymizer"]["url_hashes"], [])
        self.assertEqual(after["anonymizer"]["url_hashes"], [])
        self.assertEqual(json.loads(result), [{"link": url}])
        recorder.assert_awaited_once_with(self.request, self.metadata, "search_web",
            {"query": "example"}, result, "research_search")
        self.assertEqual(signed["messages"], expected_messages)
        private = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]
        self.assertEqual(private["receipt"]["producer"]["call_id"], after["jti"])
        self.assertIsNone(getattr(self.request.state, "litellm_metadata", None))

    def api_context(self):
        self.metadata.update(chat_id="", message_id=None)
        self.request.state.auth_type = "api_key"
        self.request.state.user = self.user
        self.request.state.metadata = self.metadata

    async def test_api_supplied_schemas_are_same_caller_returns_without_server_executor(self):
        load("employee_budget_anonymizer_native", HERE / "anonymizer_native.py")
        self.api_context()
        self.filter.valves.anonymizer_operations = True
        for streaming in (False, True):
            body = self.body()
            body["stream"] = streaming
            signed = await self.sign(body)
            claims = protocol.decode_api_call(signed["litellm_metadata"]["owui_budget_provenance"], SECRET,
                user_id=USER, model=MODEL)
            self.assertEqual(claims["anonymizer"]["operations"], {"fixture": {
                "operation": "client_return", "tool_id": "api:client_return",
                "schema_digest": protocol.tool_schema_digest(body["tools"][0])}})
        self.metadata["tools"] = {"fixture": {"callable": lambda: None}}
        with self.assertRaisesRegex(ValueError, "anonymizer_api_return_context"):
            await self.sign()

    async def test_api_signs_shared_account_preserves_complete_input_and_never_displays_chat_cost(self):
        self.api_context()
        operations, nonces = [], []
        for auth_type, streaming in ((kind, stream) for kind in ("api_key", "jwt") for stream in (False, True)):
            self.request.state.auth_type = auth_type
            body = self.body()
            body.update(stream=streaming, temperature=0.2, tool_choice="auto")
            body["messages"] = [
                {"role": "system", "content": "Keep original system instruction"},
                {"role": "developer", "content": "Keep developer priority"},
                {"role": "user", "content": "Previous question"},
                {"role": "assistant", "content": None, "tool_calls": [
                    {"id": "tool_prior", "type": "function", "function": {"name": "fixture", "arguments": "{}"}}]},
                {"role": "tool", "tool_call_id": "tool_prior", "content": '{"result":"actual prior output"}'},
                {"role": "user", "content": [{"type": "text", "text": "Use prior result"},
                    {"type": "image_url", "image_url": {"url": "data:image/png;base64,c3ludGhldGlj"}}]},
            ]
            body["metadata"] = {"chat_id": OTHER, "category": "service"}
            body["litellm_metadata"] = {"unrelated": "keep", "owui_budget_provenance": "forged",
                "spend_logs_metadata": {"owui_budget": {"user_id": OTHER}}}
            expected = copy.deepcopy(body)
            signed = await self.sign(body)
            token = signed["litellm_metadata"]["owui_budget_provenance"]
            expected["litellm_metadata"] = {"unrelated": "keep", "owui_budget_provenance": token}
            self.assertEqual(signed, expected)
            claims = protocol.decode_api_call(token, SECRET, user_id=USER, model=MODEL)
            operations.append(claims["operation_id"])
            nonces.append(claims["jti"])
            with self.assertRaises(protocol.ProtocolError):
                protocol.decode_call(token, SECRET, user_id=USER, model=MODEL)
            self.assertEqual(self.metadata["chat_id"], "")
            self.assertIsNone(self.metadata["message_id"])
            self.assertNotIn(extension.ROOT_CAPSULE, self.metadata["chat_context"])
            event = {"object": "chat.completion.chunk", "id": "provider-real-id"}
            self.assertIs(await self.filter.stream(event, __metadata__=self.metadata), event)
            emitter = AsyncMock()
            self.assertIs(await self.filter.outlet(signed, __user__=self.actor, __metadata__=self.metadata,
                __request__=self.request, __event_emitter__=emitter, __model__=self.model), signed)
            emitter.assert_not_called()
        self.assertEqual(len(set(operations)), 1)
        self.assertEqual(len(set(nonces)), 4)
        self.chats.get_accessible_chat_by_id.assert_not_called()
        self.chats.get_message_by_id_and_message_id.assert_not_called()
        previous = operations[-1]
        self.request.state = SimpleNamespace(internal=False, auth_type="api_key", user=self.user, metadata=self.metadata)
        claims = protocol.decode_api_call((await self.sign())["litellm_metadata"]["owui_budget_provenance"],
            SECRET, user_id=USER, model=MODEL)
        self.assertNotEqual(previous, claims["operation_id"])

    async def test_api_signing_requires_native_auth_identity_metadata_and_no_partial_chat_or_task(self):
        self.api_context()
        native = self.request.state
        cases = [(native, "auth_type", "bearer"), (native, "user", SimpleNamespace(id=OTHER)),
            (native, "metadata", dict(self.metadata)), (native, "internal", True),
            (native, "direct", True), (native, extension.API_OPERATION, "not-a-uuid")]
        for target, name, value in cases:
            with self.subTest(field=name), patch.object(target, name, value, create=True):
                with self.assertRaises(ValueError):
                    await self.sign()
        for changes in ({"chat_id": CHAT}, {"message_id": ANSWER}, {"task": "sub_agent"},
                        {"internal": True}, {"assistant_message_id": ANSWER}, {"session_id": "session"}):
            with self.subTest(changes=changes), patch.dict(self.metadata, changes):
                with self.assertRaises(ValueError):
                    await self.sign()

    async def test_api_key_saved_chat_keeps_existing_owner_validation(self):
        self.request.state.auth_type = "api_key"
        self.request.state.user = self.user
        self.request.state.metadata = self.metadata
        self.chats.get_accessible_chat_by_id.return_value = None
        body = self.body()
        body["litellm_metadata"] = {"owui_budget_provenance": protocol.encode_api_call(
            SECRET, user_id=USER, operation_id=CHAT, model=MODEL), "category": "api"}
        with self.assertRaises(ValueError):
            await self.sign(body)
        self.chats.get_accessible_chat_by_id.assert_awaited_once()

    async def test_signed_actual_scope_replaces_caller_and_preserves_model_context(self):
        self.filter.valves.ledger_admin_key = "synthetic-management-not-forwarded"
        body = self.body()
        original = copy.deepcopy(body)
        body["metadata"] = {"chat_id": "caller-forgery"}
        body["litellm_metadata"] = {"owui_budget_provenance": "caller-token",
                                    "spend_logs_metadata": {"owui_budget": {"user_id": OTHER}}}
        signed = await self.sign(body)
        for field, value in original.items():
            self.assertEqual(signed[field], value)
        claims = protocol.decode_call(signed["litellm_metadata"]["owui_budget_provenance"], SECRET, user_id=USER, model=MODEL)
        self.assertEqual((claims["chat_id"], claims["answer_id"], claims["root_chat_id"], claims["root_answer_id"]),
                         (CHAT, ANSWER, CHAT, ANSWER))
        self.assertNotIn("spend_logs_metadata", signed["litellm_metadata"])
        root = protocol.decode_root(self.metadata["chat_context"][extension.ROOT_CAPSULE], SECRET)
        self.assertEqual(root["root_answer_id"], ANSWER)
        self.assertEqual(self.metadata[extension.ISSUED_SCOPE]["call_id"], claims["jti"])
        self.assertEqual(self.metadata["chat_context"]["messages"], [])
        self.assertNotIn(self.filter.valves.ledger_admin_key, json.dumps(signed))
        self.assertNotIn(self.filter.valves.ledger_admin_key, json.dumps(self.metadata))

    async def test_display_disabled_does_not_disable_signing(self):
        self.actor["valves"] = self.filter.UserValves(enabled=False)
        signed = await self.sign()
        self.assertIn("owui_budget_provenance", signed["litellm_metadata"])
        emitter = AsyncMock()
        body = {"messages": [{"role": "assistant", "content": "unchanged"}]}
        self.assertIs(await self.filter.outlet(body, __user__=self.actor,
            __metadata__=self.metadata, __event_emitter__=emitter), body)
        emitter.assert_not_called()

    async def test_foreign_user_or_chat_rejected_before_signing(self):
        self.metadata["user_id"] = OTHER
        with self.assertRaises(ValueError):
            await self.sign()
        self.metadata["user_id"] = USER
        self.chats.get_accessible_chat_by_id.return_value = None
        with self.assertRaises(ValueError):
            await self.sign()

    async def test_existing_native_base_link_and_prefix_helper_define_wire_model(self):
        self.models.get_model_by_id.return_value = SimpleNamespace(base_model_id="gateway.goal584-a")
        self.request.app.state.OPENAI_MODELS = {"gateway.goal584-a": {"urlIdx": 2}}
        self.connection.return_value = ("http://proxy:4000/v1", SECRET, {"prefix_id": "gateway"})
        signed = await self.sign()
        self.connection.assert_awaited_once_with(2)
        protocol.decode_call(signed["litellm_metadata"]["owui_budget_provenance"], SECRET, user_id=USER, model=MODEL)

    async def test_wrong_native_model_rejected_and_unmanaged_connection_passes_unchanged(self):
        self.model["id"] = "other"
        with self.assertRaises(ValueError):
            await self.sign()
        self.model["id"] = MODEL
        self.connection.return_value = ("https://external.invalid/v1", SECRET, {})
        body = self.body()
        before = copy.deepcopy(body)
        self.metadata[extension.ISSUED_SCOPE] = {"foreign": "stale"}
        self.assertIs(await self.sign(body), body)
        self.assertEqual(body, before)
        self.assertTrue(self.metadata[extension.SKIPPED_SCOPE])
        self.assertNotIn(extension.ISSUED_SCOPE, self.metadata)
        emitter = AsyncMock()
        event = {"object": "chat.completion.chunk", "id": "unmanaged-answer"}
        self.assertIs(await self.filter.stream(event, __metadata__=self.metadata), event)
        self.assertIs(await self.filter.outlet(body, __metadata__=self.metadata,
            __user__=self.actor, __event_emitter__=emitter), body)
        emitter.assert_not_called()

    async def test_privacy_barrier_rejects_direct_before_client_route_skip(self):
        self.filter.valves.anonymizer_response_barrier = True
        for model in ({"id": MODEL, "owned_by": "openai"},
                      {"id": MODEL, "owned_by": "ollama"},
                      {"id": MODEL, "owned_by": "arena"},
                      {"id": MODEL, "owned_by": "openai", "pipe": {"id": "client-pipe"}}):
            self.model = model
            for server_direct, metadata_direct in ((True, False), (False, True)):
                self.request.state.direct = server_direct
                self.metadata["direct"] = metadata_direct
                body = self.body()
                before = copy.deepcopy(body)
                with self.subTest(model=model, server_direct=server_direct):
                    with self.assertRaisesRegex(ValueError, "unsupported_task_or_direct"):
                        await self.sign(body)
                    self.assertEqual(body, before)
        self.connection.assert_not_awaited()
        self.models.get_model_by_id.assert_not_awaited()
        self.chats.get_accessible_chat_by_id.assert_not_awaited()

    async def test_privacy_barrier_off_preserves_direct_nonprovider_and_pipe_skip(self):
        self.filter.valves.anonymizer_response_barrier = False
        self.request.state.direct = True
        self.metadata["direct"] = True
        self.metadata["anonymizer_response_barrier"] = True
        for model in ({"id": MODEL, "owned_by": "ollama"},
                      {"id": MODEL, "owned_by": "openai", "pipe": {"id": "client-pipe"}}):
            self.model = model
            body = self.body()
            before = copy.deepcopy(body)
            with self.subTest(model=model):
                self.assertIs(await self.sign(body), body)
                self.assertEqual(body, before)
                self.assertTrue(self.metadata[extension.SKIPPED_SCOPE])
        self.connection.assert_not_awaited()

    async def test_global_scope_skips_native_nonopenai_and_pipe_routes_without_changing_context(self):
        for model in ({"id": MODEL, "owned_by": "ollama"},
                      {"id": MODEL, "owned_by": "openai", "pipe": {"id": "native-pipe"}}):
            self.model = model
            body = self.body()
            before = copy.deepcopy(body)
            with self.subTest(model=model):
                self.assertIs(await self.sign(body), body)
                self.assertEqual(body, before)
                self.assertTrue(self.metadata[extension.SKIPPED_SCOPE])
        self.connection.assert_not_awaited()
        self.chats.get_accessible_chat_by_id.assert_not_awaited()

    async def test_native_separate_chat_completed_outlet_reclassifies_foreign_without_status_or_history_changes(self):
        path = native_root / "utils/chat.py"
        if not path.exists():
            self.skipTest("Exact native chat_completed missing")
        self.request.app.state.MODELS = {MODEL: self.model}
        emitter = AsyncMock()
        seen = []
        async def dispatch(**kwargs):
            params = kwargs["extra_params"]
            seen.append(params)
            return await self.filter.outlet(kwargs["form_data"], __user__=params["__user__"],
                __metadata__=params["__metadata__"], __request__=params["__request__"],
                __event_emitter__=params["__event_emitter__"], __model__=params["__model__"]), {}
        native = {"Request": object, "Any": object, "UserModel": type("NativeUser", (), {}),
                  "get_all_models": AsyncMock(),
                  "process_pipeline_outlet_filter": AsyncMock(side_effect=lambda request, body, user, models: body),
                  "get_event_emitter": AsyncMock(return_value=emitter), "get_event_call": AsyncMock(),
                  "get_filter_functions": AsyncMock(return_value=[SimpleNamespace(id="employee_budget_cost")]),
                  "process_filter_functions": dispatch}
        native_functions(path, {"chat_completed"}, native)
        body = {"id": ANSWER, "chat_id": CHAT, "session_id": "native-session", "model": MODEL,
                "messages": [{"role": "assistant", "content": "Preserved native answer."}]}
        before = copy.deepcopy(body)
        for url, skipped in (("https://external.invalid/v1", True), ("http://proxy:4000/v1", False)):
            emitter.reset_mock()
            self.connection.return_value = (url, SECRET, {})
            result = await native["chat_completed"](self.request, body, self.user)
            self.assertIs(result, body)
            self.assertEqual(result, before)
            self.assertNotIn(extension.SKIPPED_SCOPE, seen[-1]["__metadata__"])
            self.assertNotIn(extension.ISSUED_SCOPE, seen[-1]["__metadata__"])
            self.assertIs(seen[-1]["__model__"], self.model)
            if skipped:
                emitter.assert_not_called()
            else:
                self.assertIn("ещё не подтверждена", emitter.call_args.args[0]["data"]["description"])

    async def test_global_scope_auxiliary_task_skip_requires_authoritative_server_metadata(self):
        self.metadata["task"] = "title_generation"
        body = self.body()
        before = copy.deepcopy(body)
        with self.assertRaisesRegex(ValueError, "unsupported_task_or_direct"):
            await self.sign(body)
        self.assertEqual(body, before)
        self.request.state.metadata = self.metadata
        self.assertIs(await self.sign(body), body)
        self.assertEqual(body, before)
        self.assertTrue(self.metadata[extension.SKIPPED_SCOPE])
        self.assertNotIn("litellm_metadata", body)

    async def test_global_scope_missing_managed_native_binding_and_invalid_managed_auth_fail_closed(self):
        self.request.app.state.OPENAI_MODELS = {}
        with self.assertRaisesRegex(ValueError, "native_connection"):
            await self.sign()
        self.request.app.state.OPENAI_MODELS = {MODEL: {"urlIdx": 0}}
        self.connection.return_value = ("http://proxy:4000/v1", SECRET, {"auth_type": "oauth"})
        with self.assertRaisesRegex(ValueError, "gateway_configuration"):
            await self.sign()
        self.assertNotIn(extension.SKIPPED_SCOPE, self.metadata)

    async def test_native_global_selection_covers_new_model_once_and_preserves_prepared_primary_and_worker_context(self):
        selector = native_root / "utils/filter.py"
        if not selector.exists():
            self.skipTest("Exact native global Filter selector missing")
        native = {}
        native_functions(selector, {"get_model_filter_ids"}, native)
        select = native["get_model_filter_ids"]
        active = [("employee_budget_cost", True)]
        self.assertEqual(select({"id": "new-model"}, active), ["employee_budget_cost"])
        self.assertEqual(select({"id": MODEL, "info": {"meta": {"filterIds": ["employee_budget_cost"]}}},
                                active), ["employee_budget_cost"])
        for delegated in (False, True):
            with self.subTest(delegated=delegated):
                if delegated:
                    body, _, _ = await self.community_worker(inherited_base="gpt-6.1-sol")
                else:
                    body = self.body()
                body["messages"] = [
                    {"role": "system", "content": "Native model preset: retain source citations."},
                    {"role": "user", "content": "Inspect the attached source."},
                    {"role": "assistant", "content": None, "tool_calls": [{"id": "read-source", "type": "function",
                        "function": {"name": "read_source", "arguments": '{"file_id":"fixture-source"}'}}]},
                    {"role": "tool", "tool_call_id": "read-source", "content": "Source paragraph: exact evidence."}]
                body["tools"] = [{"type": "function", "function": {"name": "read_source", "parameters": {
                    "type": "object", "properties": {"file_id": {"type": "string"}}, "required": ["file_id"]}}}]
                body["temperature"] = .2
                body["instructions"] = "Retain all prepared instructions."
                before = copy.deepcopy(body)
                context_before = copy.deepcopy(self.metadata["chat_context"])
                signed = await self.sign(body)
                self.assertEqual({k: v for k, v in signed.items() if k != "litellm_metadata"}, before)
                self.assertEqual({k: v for k, v in self.metadata["chat_context"].items() if k != extension.ROOT_CAPSULE},
                                 {k: v for k, v in context_before.items() if k != extension.ROOT_CAPSULE})
                self.assertNotIn(extension.SKIPPED_SCOPE, json.dumps(signed))
                claims = protocol.decode_call(signed["litellm_metadata"]["owui_budget_provenance"], SECRET,
                    user_id=USER, model="gpt-6.1-terra" if delegated else MODEL)
                self.assertEqual((claims["root_chat_id"], claims["root_answer_id"]), (CHAT, ANSWER))

    async def test_internal_child_requires_server_flag_and_signed_root_capsule(self):
        capsule = protocol.encode_root(SECRET, user_id=USER, root_chat_id=CHAT, root_answer_id=ANSWER)
        self.metadata.update(chat_id=CHILD_CHAT, message_id=CHILD_ANSWER, internal=True)
        self.metadata["chat_context"][extension.ROOT_CAPSULE] = capsule
        with self.assertRaises(ValueError):
            await self.sign()
        self.request.state.internal = True
        signed = await self.sign()
        claims = protocol.decode_call(signed["litellm_metadata"]["owui_budget_provenance"], SECRET, user_id=USER, model=MODEL)
        self.assertEqual((claims["chat_id"], claims["answer_id"]), (CHILD_CHAT, CHILD_ANSWER))
        self.assertEqual((claims["root_chat_id"], claims["root_answer_id"]), (CHAT, ANSWER))
        self.assertEqual(getattr(self.request.state, extension.ROOT_STATE, None), capsule)
        self.metadata["chat_context"][extension.ROOT_CAPSULE] = "imported-fake-root"
        # Reader tests also load the real module under its deployed alias.
        # Assert the class used by the Filter's native import, not an old load.
        with self.assertRaises(sys.modules["employee_budget_provenance"].ProtocolError):
            await self.sign()

    async def community_worker(self, *, parent="gpt-6.1-sol", parent_base=None, inherited_base=None):
        """Server-context fixture; the exact cached Tool has a separate source replay."""
        worker = "corporate-office-worker"
        self.metadata = {"user_id": USER, "chat_id": CHAT, "message_id": ANSWER,
                         "chat_context": {"messages": [], "params": {}}, "internal": False}
        self.request = SimpleNamespace(state=SimpleNamespace(internal=False),
            app=SimpleNamespace(state=SimpleNamespace(OPENAI_MODELS={
                "gpt-6.1-sol": {"urlIdx": 0}, "gpt-6.1-terra": {"urlIdx": 1}})))
        if inherited_base is not None:
            self.request.base_model_id = inherited_base
        self.models.get_model_by_id.side_effect = lambda model: (
            SimpleNamespace(base_model_id="gpt-6.1-terra") if model == worker
            else SimpleNamespace(base_model_id=parent_base) if parent_base else None)
        self.messages[(CHAT, ANSWER)] = {"id": ANSWER, "role": "assistant", "model": parent}
        self.model = {"id": parent, "owned_by": "openai"}
        self.connection.reset_mock()
        self.connection.side_effect = None
        self.connection.return_value = ("http://proxy:4000/v1", SECRET, {})
        parent_body = self.body();parent_body["model"] = parent
        await self.sign(parent_body)
        parent_request, parent_metadata = self.request, self.metadata
        self.metadata = copy.deepcopy(parent_metadata)
        self.metadata["task"] = "sub_agent"
        self.request = copy.copy(parent_request)
        self.request.state = copy.copy(parent_request.state)
        self.request.state.metadata = self.metadata
        self.model = {"id": worker, "owned_by": "openai"}
        body = self.body();body.update(model=worker, stream=False)
        return body, parent_request, parent_metadata

    async def test_community_worker_uses_native_model_default_and_keeps_parent_context(self):
        for parent, base, inherited in (("gpt-6.1-sol", None, None),
                ("corporate-documents", "gpt-6.1-terra", "gpt-6.1-terra"),
                ("corporate-documents", "gpt-6.1-sol", "gpt-6.1-sol")):
            with self.subTest(parent=parent, inherited=inherited):
                body, parent_request, parent_metadata = await self.community_worker(
                    parent=parent, parent_base=base, inherited_base=inherited)
                before, parent_before = copy.deepcopy(body), copy.deepcopy(parent_metadata)
                signed = await self.sign(body)
                self.assertEqual({k: v for k, v in signed.items() if k != "litellm_metadata"}, before)
                self.assertEqual(parent_metadata, parent_before)
                self.assertEqual(self.metadata["task"], "sub_agent")
                self.assertFalse(hasattr(self.request, "base_model_id"))
                self.assertEqual(getattr(parent_request, "base_model_id", None), inherited)
                claims = protocol.decode_call(signed["litellm_metadata"]["owui_budget_provenance"], SECRET,
                                              user_id=USER, model="gpt-6.1-terra")
                self.assertEqual((claims["chat_id"], claims["answer_id"], claims["root_chat_id"], claims["root_answer_id"]),
                                 (CHAT, ANSWER, CHAT, ANSWER))
                self.assertNotEqual(claims["jti"], parent_metadata[extension.ISSUED_SCOPE]["call_id"])
                self.assertEqual(self.connection.await_args_list[-1].args, (1,))
                self.assertNotIn(extension.ROOT_STATE, json.dumps(signed))

    async def test_community_worker_each_real_request_gets_its_own_personal_nonce(self):
        body, _, _ = await self.community_worker(inherited_base="gpt-6.1-sol")
        first = await self.sign(copy.deepcopy(body))
        second = await self.sign(copy.deepcopy(body))
        scopes = [protocol.decode_call(value["litellm_metadata"]["owui_budget_provenance"], SECRET,
                                      user_id=USER, model="gpt-6.1-terra") for value in (first, second)]
        self.assertNotEqual(scopes[0]["jti"], scopes[1]["jti"])
        self.assertTrue(all(scope["root_answer_id"] == ANSWER for scope in scopes))
        self.assertTrue(all("payer_id" not in scope and "task" not in scope for scope in scopes))

    async def test_community_worker_rejects_spoofed_parent_before_route_or_token_change(self):
        for case in ("no_state", "state_mismatch", "forged_root", "foreign_user", "foreign_root", "expired_root",
                     "wrong_metadata_object", "foreign_answer_owner", "wrong_worker", "unknown_task", "direct"):
            with self.subTest(case=case):
                body, parent_request, _ = await self.community_worker(inherited_base="gpt-6.1-sol")
                if case == "no_state":delattr(self.request.state, extension.ROOT_STATE)
                elif case == "state_mismatch":setattr(self.request.state, extension.ROOT_STATE, "other")
                elif case in ("forged_root", "foreign_user", "foreign_root", "expired_root"):
                    token = "forged" if case == "forged_root" else protocol.encode_root(SECRET,
                        user_id=OTHER if case == "foreign_user" else USER,
                        root_chat_id=OTHER if case == "foreign_root" else CHAT, root_answer_id=ANSWER,
                        now=int(datetime.now(timezone.utc).timestamp()) - 86401 if case == "expired_root" else None)
                    self.metadata["chat_context"][extension.ROOT_CAPSULE] = token
                    setattr(self.request.state, extension.ROOT_STATE, token)
                elif case == "wrong_metadata_object":self.request.state.metadata = copy.deepcopy(self.metadata)
                elif case == "foreign_answer_owner":self.messages[(CHAT, ANSWER)]["user_id"] = OTHER
                elif case == "wrong_worker":self.model["id"] = "another-worker"
                elif case == "unknown_task":self.metadata["task"] = "sub_agent_other"
                elif case == "direct":self.request.state.direct = True
                with self.assertRaises(ValueError):await self.sign(body)
                self.assertEqual(self.request.base_model_id, "gpt-6.1-sol")
                self.assertEqual(parent_request.base_model_id, "gpt-6.1-sol")
                self.assertNotIn("litellm_metadata", body)

    async def test_community_worker_cannot_move_the_signed_parent_to_another_gateway(self):
        body, parent_request, _ = await self.community_worker(inherited_base="gpt-6.1-sol")
        self.connection.side_effect = lambda index: ("http://proxy:4000/v1",
            SECRET if index == 0 else "another-synthetic-gateway-key-" * 2, {})
        with self.assertRaises(ValueError):await self.sign(body)
        self.assertEqual(parent_request.base_model_id, "gpt-6.1-sol")
        self.assertNotIn("litellm_metadata", body)

    def arena_context(self):
        wrapper = {"id": "arena-model", "owned_by": "arena"}
        self.messages[(CHAT, ANSWER)]["model"] = wrapper["id"]
        self.metadata.update(model=wrapper, selected_model_id=MODEL)
        self.request.app.state.MODELS = {wrapper["id"]: wrapper, MODEL: self.model}
        self.request.state.metadata = self.metadata
        self.request.state.model_id = wrapper["id"]
        return wrapper

    async def test_native_arena_control_never_unlocks_content_before_the_signed_receipt(self):
        load("employee_budget_anonymizer_native", HERE / "anonymizer_native.py")
        self.arena_context()
        self.filter.valves.anonymizer_response_barrier = True
        prepared = await self.sign()
        # Match native utils.chat: selection is removed from metadata before
        # its local control prelude is prefixed to the real provider stream.
        self.metadata.pop("selected_model_id")
        producer = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]
        writes = []

        @asynccontextmanager
        async def edit_message(chat_id, message_id):
            writes.append((chat_id, message_id))
            yield self.messages[(chat_id, message_id)]

        self.chats.edit_message_output = edit_message
        control = {"selected_model_id": MODEL}
        self.assertIs(await self.filter.provider_response(control, prepared, self.metadata, self.request, __provider_response_streaming__=True, __provider_response_completion__='server-tools-v1'), control)
        self.assertNotIn("response_accepted", producer)
        self.assertEqual(writes, [])
        with self.assertRaisesRegex(ValueError, "anonymizer_response_receipt_required"):
            await self.filter.provider_response({"choices": [{"delta": {"content": "withheld"}}]},
                prepared, self.metadata, self.request, __provider_response_streaming__=True, __provider_response_completion__='server-tools-v1')
        self.assertNotIn("response_accepted", producer)
        self.assertEqual(writes, [])
        event = {"choices": [{"delta": {"content": "accepted"}}], "provider_specific_fields": {
            "corporate_anonymizer_receipt": protocol.sign_anonymizer_receipt(SECRET, producer["receipt"])}}
        admitted = await self.filter.provider_response(event, prepared, self.metadata, self.request, __provider_response_streaming__=True, __provider_response_completion__='server-tools-v1')
        self.assertEqual(admitted["choices"][0]["delta"]["content"], "accepted")
        self.assertTrue(producer["response_accepted"])
        self.assertEqual(writes, [(CHAT, ANSWER)])
        self.assertEqual(len(self.messages[(CHAT, ANSWER)]["meta"]["owui_anonymizer"]), 1)
        self.assertNotIn("corporate_anonymizer_receipt", admitted["provider_specific_fields"])

    async def test_native_arena_control_rejects_spoofed_scope_and_mixed_content(self):
        load("employee_budget_anonymizer_native", HERE / "anonymizer_native.py")
        for case in ("wrong_selection", "malformed_selection", "mixed_content", "client_wrapper", "stale_wrapper",
                     "wrong_selected_cache", "wrong_request_model", "wrong_actor", "wrong_chat", "wrong_answer",
                     "foreign_producer", "internal", "nonstream"):
            with self.subTest(case=case):
                self.metadata.update(user_id=USER, chat_id=CHAT, message_id=ANSWER, task=None, internal=False)
                self.request.state.internal = False
                wrapper = self.arena_context()
                self.filter.valves.anonymizer_response_barrier = True
                prepared = await self.sign()
                self.metadata.pop("selected_model_id")
                producer = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]
                control = {"selected_model_id": MODEL}
                if case == "wrong_selection": control["selected_model_id"] = "another-model"
                elif case == "malformed_selection": control["selected_model_id"] = [MODEL]
                elif case == "mixed_content": control["choices"] = [{"delta": {"content": "withheld"}}]
                elif case == "client_wrapper": self.metadata["model"] = copy.deepcopy(wrapper)
                elif case == "stale_wrapper": self.request.app.state.MODELS[wrapper["id"]] = copy.deepcopy(wrapper)
                elif case == "wrong_selected_cache": self.request.app.state.MODELS[MODEL] = {"id": "foreign", "owned_by": "openai"}
                elif case == "wrong_request_model": self.request.state.model_id = MODEL
                elif case == "wrong_actor": self.metadata["user_id"] = OTHER
                elif case == "wrong_chat": self.metadata["chat_id"] = CHILD_CHAT
                elif case == "wrong_answer": self.metadata["message_id"] = NEXT_ANSWER
                elif case == "foreign_producer": producer["receipt"]["actor_id"] = OTHER
                elif case == "internal": self.request.state.internal = True
                elif case == "nonstream": prepared["stream"] = False
                with self.assertRaises(ValueError):
                    await self.filter.provider_response(control, prepared, self.metadata, self.request, __provider_response_streaming__=True, __provider_response_completion__='server-tools-v1')
                self.assertNotIn("response_accepted", producer)
                self.assertNotIn("meta", self.messages[(CHAT, ANSWER)])

    async def test_native_arena_control_does_not_select_the_response_barrier_when_off(self):
        self.arena_context()
        self.filter.valves.anonymizer_response_barrier = False
        prepared = await self.sign()
        self.assertFalse(await self.filter.provider_response_enabled(prepared, self.metadata, self.request, __provider_response_streaming__=True, __provider_response_completion__='server-tools-v1'))
        self.assertFalse(hasattr(self.request.state, "_corp_anonymizer_native_producers"))

    async def test_native_arena_signs_selected_provider_without_rewriting_saved_wrapper(self):
        self.arena_context()
        # The native saved-session branch shallow-copies per-answer metadata.
        self.request.state.metadata = dict(self.metadata)
        body = self.body()
        before = copy.deepcopy(body)
        prepared = await self.sign(body)
        claims = protocol.decode_call(prepared["litellm_metadata"]["owui_budget_provenance"], SECRET,
            user_id=USER, model=MODEL)
        self.assertEqual(claims["answer_id"], ANSWER)
        self.assertEqual(claims["root_chat_id"], CHAT)
        self.assertEqual(self.messages[(CHAT, ANSWER)]["model"], "arena-model")
        self.assertEqual({key: value for key, value in body.items() if key != "litellm_metadata"}, before)

    async def test_arena_selection_requires_native_cached_objects_and_request_context(self):
        for case in ("client_wrapper", "client_selection", "wrong_selection", "missing_selection",
                     "wrong_request_model", "wrong_server_wrapper", "wrong_server_actor", "wrong_server_chat",
                     "foreign_answer", "ordinary_wrapper", "nested_arena"):
            with self.subTest(case=case):
                wrapper = self.arena_context()
                self.request.state.metadata = dict(self.metadata)
                self.model["owned_by"] = "openai"
                self.messages[(CHAT, ANSWER)].pop("user_id", None)
                body = self.body()
                if case == "client_wrapper": self.metadata["model"] = copy.deepcopy(wrapper)
                elif case == "client_selection": self.request.app.state.MODELS[MODEL] = copy.deepcopy(self.model)
                elif case == "wrong_selection": self.metadata["selected_model_id"] = "another-model"
                elif case == "missing_selection": self.metadata.pop("selected_model_id")
                elif case == "wrong_request_model": self.request.state.model_id = MODEL
                elif case == "wrong_server_wrapper": self.request.state.metadata["model"] = copy.deepcopy(wrapper)
                elif case == "wrong_server_actor": self.request.state.metadata["user_id"] = OTHER
                elif case == "wrong_server_chat": self.request.state.metadata["chat_id"] = CHILD_CHAT
                elif case == "foreign_answer": self.messages[(CHAT, ANSWER)]["user_id"] = OTHER
                elif case == "ordinary_wrapper": wrapper["owned_by"] = "openai"
                elif case == "nested_arena": self.model["owned_by"] = "arena"
                # Non-provider models retain their existing early skip; exercise
                # the new predicate directly for a nested Arena object.
                if case == "nested_arena":
                    self.assertFalse(extension.native_arena_answer(self.messages[(CHAT, ANSWER)], body,
                        self.metadata, self.request, self.model))
                else:
                    with self.assertRaises(ValueError): await self.sign(body)
                self.assertNotIn("litellm_metadata", body)

    async def test_ordinary_request_still_requires_its_saved_answer_model(self):
        body, _, _ = await self.community_worker(inherited_base="gpt-6.1-sol")
        self.metadata["task"] = ""
        with self.assertRaisesRegex(ValueError, "answer_model"):await self.sign(body)
        self.assertEqual(self.request.base_model_id, "gpt-6.1-sol")

    async def test_every_workflow_displays_accrued_snapshot_with_pending_distinction(self):
        await self.sign()
        snapshot = SimpleNamespace(answer=SimpleNamespace(spend=Decimal("0.20")),
            chat=SimpleNamespace(spend=Decimal("0.60")), pending=False,
            as_of=datetime(2026, 11, 2, 13, 0, tzinfo=timezone.utc))
        real_reader = load("employee_budget_cost_readback", HERE / "cost_readback.py")
        for name in (None, "delegate_task", "run_sub_agent", "run_parallel_sub_agents", "future_workflow_tool"):
            for pending in (False, True):
                with self.subTest(tool=name, pending=pending):
                    snapshot.pending = pending
                    message = {"id": ANSWER, "role": "assistant", "content": "Proof"}
                    if name:
                        message["output"] = [{"type": "function_call", "name": name}]
                    body = {"messages": [message]}
                    before, metadata = copy.deepcopy(body), copy.deepcopy(self.metadata)
                    emitter, reader = AsyncMock(), AsyncMock(return_value=snapshot)
                    with patch.object(real_reader, "read_cost_snapshot", reader), patch.dict(sys.modules,
                            {"open_webui.utils.session_pool": module(get_session=AsyncMock(return_value=object()))}):
                        result = await self.filter.outlet(body, __user__=self.actor,
                            __metadata__=self.metadata, __event_emitter__=emitter)
                    expected = "Ответ: $0.20 · Чат: $0.60"
                    if pending:
                        expected = "≈ " + expected
                    expected += " · Остаток недоступен"
                    self.assertEqual(emitter.call_args.args[0], {"type": "status", "data": {
                        "action": "employee_budget_cost", "description": expected, "done": True,
                        "position": "after_content"}})
                    self.assertIs(result, body)
                    self.assertEqual(body, before)
                    self.assertEqual(self.metadata, metadata)

    async def test_resumed_parent_owns_new_answer_and_ignores_inherited_capsule(self):
        self.metadata["message_id"] = NEXT_ANSWER
        self.metadata["chat_context"][extension.ROOT_CAPSULE] = protocol.encode_root(SECRET,
            user_id=USER, root_chat_id=CHAT, root_answer_id=ANSWER)
        signed = await self.sign()
        claims = protocol.decode_call(signed["litellm_metadata"]["owui_budget_provenance"], SECRET, user_id=USER, model=MODEL)
        self.assertEqual(claims["root_answer_id"], NEXT_ANSWER)

    async def test_observed_physical_ids_are_request_local_and_do_not_modify_stream(self):
        await self.sign()
        event = {"id": "provider-one", "object": "chat.completion.chunk", "choices": []}
        before = copy.deepcopy(event)
        self.assertIs(await self.filter.stream(event, __metadata__=self.metadata), event)
        await self.filter.stream(event, __metadata__=self.metadata)
        self.assertEqual(event, before)
        self.assertEqual(self.metadata[extension.OBSERVED_IDS], ["provider-one"])
        isolated = {extension.ISSUED_SCOPE: {}}
        await self.filter.stream({"type": "response.created", "response": {"id": "response-two"}}, __metadata__=isolated)
        self.assertNotIn(extension.OBSERVED_IDS, isolated)
        self.assertNotIn(extension.OBSERVED_CALL_IDS, isolated)
        self.assertTrue(isolated[extension.UNBOUND_RESPONSE])
        self.assertEqual(self.metadata[extension.OBSERVED_IDS], ["provider-one"])

    async def test_responses_uses_own_jwt_nonce_and_accumulates_tool_round_with_cc_ids(self):
        self.connection.return_value = ("http://proxy:4000", SECRET, {"api_type": "responses"})
        first_body = self.body()
        first_body["max_tokens"] = 16
        signed = await self.sign(first_body)
        first = protocol.decode_call(signed["litellm_metadata"]["owui_budget_provenance"], SECRET, user_id=USER, model=MODEL)["jti"]
        event = {"type": "response.created", "response": {"id": "resp_encrypted_first", "call_id": OTHER}, "call_id": OTHER}
        original = copy.deepcopy(event)
        await self.filter.stream(event, __metadata__=self.metadata)
        await self.filter.stream(event, __metadata__=self.metadata)
        self.assertEqual(event, original)
        self.assertEqual(self.metadata[extension.OBSERVED_CALL_IDS], [first])
        self.assertNotIn(extension.OBSERVED_IDS, self.metadata)
        body = self.body()
        body["max_tokens"] = 16
        body["messages"] += [{"role": "assistant", "tool_calls": [{"id": "call_fixture", "type": "function",
            "function": {"name": "fixture", "arguments": "{}"}}]}, {"role": "tool", "tool_call_id": "call_fixture", "content": "synthetic result"}]
        before = copy.deepcopy(body)
        signed = await self.sign(body)
        self.assertEqual({k: v for k, v in signed.items() if k != "litellm_metadata"}, before)
        second = protocol.decode_call(signed["litellm_metadata"]["owui_budget_provenance"], SECRET, user_id=USER, model=MODEL)["jti"]
        self.assertNotEqual(first, second)
        await self.filter.stream({"type": "response.completed", "response": {"id": "resp_encrypted_second"}}, __metadata__=self.metadata)
        await self.filter.stream({"object": "chat.completion.chunk", "id": "cc-physical"}, __metadata__=self.metadata)
        self.assertEqual(self.metadata[extension.OBSERVED_CALL_IDS], [first, second])
        self.assertEqual(self.metadata[extension.OBSERVED_IDS], ["cc-physical"])
        self.assertNotIn(extension.UNBOUND_RESPONSE, self.metadata)
        snapshot = SimpleNamespace(answer=SimpleNamespace(spend=Decimal("0.40")), chat=SimpleNamespace(spend=Decimal("0.40")),
            pending=False, as_of=datetime(2026, 11, 2, tzinfo=timezone.utc))
        reader = AsyncMock(return_value=snapshot)
        real_reader = load("employee_budget_cost_readback", HERE / "cost_readback.py")
        emitter = AsyncMock()
        with patch.object(real_reader, "read_cost_snapshot", reader), patch.dict(sys.modules,
                {"open_webui.utils.session_pool": module(get_session=AsyncMock(return_value=object()))}):
            await self.filter.outlet({"messages": []}, __user__=self.actor, __metadata__=self.metadata, __event_emitter__=emitter)
        self.assertEqual(reader.call_args.kwargs["observed_call_ids"], [first, second])
        self.assertEqual(reader.call_args.kwargs["observed_request_ids"], ["cc-physical"])
        self.assertFalse(emitter.call_args.args[0]["data"]["description"].startswith("≈ "))

    async def test_unbound_responses_marker_is_safe_and_cannot_make_mixed_display_complete(self):
        await self.sign()
        for marker in (None, "forged", "", {}, 123):
            isolated = {extension.ISSUED_SCOPE: {"call_id": marker}}
            event = {"type": "response.completed", "response": {"id": "resp_opaque", "call_id": ANSWER}}
            self.assertIs(await self.filter.stream(event, __metadata__=isolated), event)
            self.assertTrue(isolated[extension.UNBOUND_RESPONSE])
            self.assertNotIn(extension.OBSERVED_CALL_IDS, isolated)
            self.assertNotIn(extension.OBSERVED_IDS, isolated)
        self.metadata[extension.OBSERVED_IDS] = ["settled-cc"]
        self.metadata[extension.ISSUED_SCOPE].pop("call_id")
        await self.filter.stream({"type": "response.created", "response": {"id": "resp_opaque"}}, __metadata__=self.metadata)
        snapshot = SimpleNamespace(answer=SimpleNamespace(spend=Decimal("0.20")), chat=SimpleNamespace(spend=Decimal("0.20")),
            pending=False, as_of=datetime(2026, 11, 2, tzinfo=timezone.utc))
        real_reader = load("employee_budget_cost_readback", HERE / "cost_readback.py")
        emitter = AsyncMock()
        with patch.object(real_reader, "read_cost_snapshot", AsyncMock(return_value=snapshot)), patch.dict(sys.modules,
                {"open_webui.utils.session_pool": module(get_session=AsyncMock(return_value=object()))}):
            await self.filter.outlet({"messages": []}, __user__=self.actor, __metadata__=self.metadata, __event_emitter__=emitter)
        self.assertTrue(emitter.call_args.args[0]["data"]["description"].startswith("≈ "))

    async def test_actual_native_detached_logging_id_differs_but_server_nonce_survives(self):
        cache = Path(os.environ.get("GOAL584_LITELLM_SOURCE_ROOT", str(HERE.parents[1] / "local/goal584/litellm/upstream")))
        if not (cache / ".git").exists():
            self.skipTest("Exact cached d665 Git source missing; native-image Responses proof remains required")
        def source(path):
            result = subprocess.run(["git", "-c", "gc.auto=0", "show", "d665dc1a6315847fcad6cc2c1264ceb47c06abce:" + path],
                cwd=cache, env=dict(os.environ, GIT_NO_LAZY_FETCH="1"), capture_output=True, timeout=10)
            if result.returncode:
                self.skipTest("Exact cached d665 method unavailable; no lazy fetch allowed")
            return ast.parse(result.stdout)
        # Pydantic shape adapters only; actual copy and advertised-ID rewrite
        # method bodies are executed unchanged from the pinned cached owner.
        class Response(extension.BaseModel):
            id: str
        class Event(extension.BaseModel):
            response: Response
        env = {"BaseModel": extension.BaseModel, "ResponsesAPIResponse": Response}
        for path, names in (("litellm/responses/streaming_iterator.py", {"_logging_copy", "_detached_shallow_copy"}),
                            ("litellm/proxy/hooks/responses_id_security.py", {"_rewrite_advertised_id"})):
            nodes = [node for node in source(path).body if isinstance(node, ast.FunctionDef) and node.name in names]
            self.assertEqual(len(nodes), len(names))
            exec(compile(ast.Module(body=nodes, type_ignores=[]), path, "exec",
                         flags=__import__("__future__").annotations.compiler_flag), env)
        event = Event(response=Response(id="resp_sdk_model_encoded"))
        logged = env["_logging_copy"](event)
        env["_rewrite_advertised_id"](event, lambda _: "resp_security_opaque")
        self.assertIsNot(logged.response, event.response)
        self.assertNotEqual(logged.response.id, event.response.id)
        signed = await self.sign()
        nonce = protocol.decode_call(signed["litellm_metadata"]["owui_budget_provenance"], SECRET, user_id=USER, model=MODEL)["jti"]
        await self.filter.stream({"type": "response.completed", **event.model_dump()}, __metadata__=self.metadata)
        self.assertEqual(self.metadata[extension.OBSERVED_CALL_IDS], [nonce])
        self.assertNotIn(extension.OBSERVED_IDS, self.metadata)

    async def test_native_valves_payload_is_json_serializable_and_visibility_default_on(self):
        self.assertFalse(self.filter.toggle)
        self.assertTrue(self.filter.UserValves().enabled)
        values = self.filter.Valves(ledger_read_key="synthetic-viewer-key",
                                   ledger_admin_key="synthetic-admin-key").model_dump(exclude_unset=True)
        self.assertEqual(json.loads(json.dumps(values)), values)
        self.assertEqual(set(self.filter.UserValves().model_dump()), {"enabled"})
        schema = self.filter.Valves.model_json_schema()["properties"]["ledger_admin_key"]
        self.assertTrue(schema["writeOnly"])
        self.assertEqual(schema["format"], "password")
        self.assertEqual(extension.money_text(Decimal("0.20")), "$0.20")
        self.assertEqual(extension.money_text(Decimal("0.000000001")), "<$0.0001")

    def test_money_text_compact_rounding_preserves_small_positive_amounts(self):
        for amount, places, expected in (
                ("0", 4, "$0.00"), ("0.20", 4, "$0.20"),
                ("1.23456", 4, "$1.2346"), ("2.34501", 4, "$2.345"),
                ("0.00009", 4, "<$0.0001"), ("0.0001", 4, "$0.0001"),
                ("7.126", 2, "$7.13"), ("0.009", 2, "<$0.01")):
            with self.subTest(amount=amount, places=places):
                self.assertEqual(extension.money_text(Decimal(amount), places=places), expected)

    async def test_outlet_emits_separate_snapshot_without_changing_model_history(self):
        await self.sign()
        self.metadata[extension.OBSERVED_IDS] = ["provider-one"]
        snapshot = SimpleNamespace(answer=SimpleNamespace(spend=Decimal("0.20")),
            chat=SimpleNamespace(spend=Decimal("0.60")), pending=False,
            as_of=datetime(2026, 11, 2, 13, 0, tzinfo=timezone.utc))
        reader = AsyncMock(return_value=snapshot)
        get_session = AsyncMock(return_value=object())
        real_reader = load("employee_budget_cost_readback", HERE / "cost_readback.py")
        body = {"messages": [{"id": ANSWER, "role": "assistant", "content": "Proof"}]}
        original = copy.deepcopy(body)
        emitter = AsyncMock()
        with patch.object(real_reader, "read_cost_snapshot", reader), patch.dict(sys.modules,
                {"open_webui.utils.session_pool": module(get_session=get_session)}):
            result = await self.filter.outlet(body, __user__=self.actor,
                __metadata__=self.metadata, __event_emitter__=emitter)
        self.assertIs(result, body)
        self.assertEqual(result, original)
        event = emitter.call_args.args[0]
        self.assertEqual(event["type"], "status")
        self.assertEqual(event["data"]["description"],
                         "Ответ: $0.20 · Чат: $0.60 · Остаток недоступен")
        self.assertEqual(event["data"]["position"], "after_content")
        self.assertEqual(reader.call_args.args, (get_session.return_value,))
        self.assertEqual(reader.call_args.kwargs, {
            "base_url": self.filter.valves.ledger_base_url,
            "read_key": self.filter.valves.ledger_read_key,
            "user_id": USER, "root_chat_id": CHAT, "root_answer_id": ANSWER,
            "observed_request_ids": ["provider-one"], "observed_call_ids": [],
            "wait_seconds": self.filter.valves.read_wait_seconds})

    def monthly_owner(self):
        # Real public Event + projection; only native DB/cache and ledger IO
        # are leaves. A different chat cost must never become the monthly spend.
        contract = load("employee_budget_admin_contract", HERE / "admin_contract.py")
        load("employee_budget_admin_policy", HERE / "admin_policy.py")
        event = load("monthly_view_for_cost_test", HERE / "monthly_view.py").Event()
        self.user.name, self.user.email, self.user.info = "Employee", "employee@synthetic.invalid", {}
        self.request.app.state.MODELS = {}
        state = contract.EmployeeBudget(USER, Decimal("10"), Decimal("3"), "1mo",
            "2099-01-01T00:00:00Z", ())
        read_user_budget = AsyncMock(return_value=state)
        read_employee = AsyncMock(return_value=state)
        class Reader:
            def __init__(self, *args): pass
            async def read_employee(self, uid, models): return await read_employee(uid, models)
            async def read_user_budget(self, uid): return await read_user_budget(uid)
        function = SimpleNamespace(type="event", is_active=True)
        lookup = AsyncMock(return_value=function)
        cached = AsyncMock(return_value=(event, None, None))
        replacements = {
            "open_webui.utils.models": module(check_model_access=AsyncMock(),
                get_all_models=AsyncMock(return_value=[])),
            "employee_budget_admin_client": module(BudgetAdminClient=Reader),
            "open_webui.models.functions": module(Functions=SimpleNamespace(get_function_by_id=lookup,
                get_function_valves_by_id=AsyncMock(return_value={"ledger_base_url": "http://proxy:4000",
                    "ledger_admin_key": "synthetic-private-key"}))),
            "open_webui.utils.plugin": module(get_function_module_from_cache=cached),
            "open_webui.utils.session_pool": module(get_session=AsyncMock(return_value=object())),
        }
        return SimpleNamespace(event=event, state=state, read_employee=read_employee, read_user_budget=read_user_budget,
            function=function, lookup=lookup, cached=cached, modules=replacements)

    async def monthly_outlet(self, native):
        real_reader = load("employee_budget_cost_readback", HERE / "cost_readback.py")
        costs = SimpleNamespace(answer=SimpleNamespace(spend=Decimal("0.20")),
            chat=SimpleNamespace(spend=Decimal("0.60")), pending=False)
        body = {"messages": [{"id": ANSWER, "role": "assistant", "content": "Completed answer"}]}
        before, metadata = copy.deepcopy(body), copy.deepcopy(self.metadata)
        emitter = AsyncMock()
        with patch.object(real_reader, "read_cost_snapshot", AsyncMock(return_value=costs)), \
                patch.dict(sys.modules, native.modules):
            result = await self.filter.outlet(body, __user__=self.actor, __metadata__=self.metadata,
                __request__=self.request, __event_emitter__=emitter)
        self.assertIs(result, body)
        self.assertEqual(body, before)
        self.assertEqual(self.metadata, metadata)
        emitter.assert_awaited_once()
        event = emitter.call_args.args[0]
        self.assertEqual((event["type"], event["data"]["position"], event["data"]["done"]),
            ("status", "after_content", True))
        self.assertTrue(event["data"]["description"].startswith("Ответ: $0.20 · Чат: $0.60 · "))
        return event["data"]["description"]

    async def test_monthly_snapshot_uses_public_self_reader_for_finite_zero_and_unlimited(self):
        await self.sign()
        native = self.monthly_owner()
        catalog = native.modules["open_webui.utils.models"].get_all_models
        catalog.side_effect = RuntimeError("native model catalog unavailable")
        public_read = AsyncMock(wraps=native.event.read_monthly)
        native.event.read_monthly = public_read
        for cap, spend, expected in ((Decimal("10"), Decimal("3"), "Остаток: $7.00"),
                (Decimal("0"), Decimal("0"), "Остаток: $0.00"), (None, Decimal("3"), "Остаток недоступен")):
            with self.subTest(cap=cap):
                native.read_user_budget.return_value = replace(native.state, max_budget=cap, spend=spend)
                self.assertTrue((await self.monthly_outlet(native)).endswith(" · " + expected))
                native.read_user_budget.assert_awaited_with(USER)
                public_read.assert_awaited_with(self.request, self.user, None, include_models=False)
                native.cached.assert_awaited_with(self.request, "employee_budget_monthly_view", function=native.function)
        self.assertTrue(all(call.args == (USER,) for call in native.read_user_budget.await_args_list))
        self.user.role = "admin"
        self.assertTrue((await self.monthly_outlet(native)).endswith(" · Без лимита"))
        catalog.assert_not_awaited()
        native.modules["open_webui.utils.models"].check_model_access.assert_not_awaited()
        native.read_employee.assert_not_awaited()

    async def test_monthly_missing_failed_inactive_or_foreign_owner_preserves_confirmed_costs(self):
        await self.sign()
        for defect in ("missing", "inactive", "wrong_type", "read_failure", "foreign_state", "inactive_user", "foreign_user"):
            with self.subTest(defect=defect):
                native = self.monthly_owner()
                self.user.id, self.user.role = USER, "user"
                if defect == "missing": native.lookup.return_value = None
                elif defect == "inactive": native.function.is_active = False
                elif defect == "wrong_type": native.function.type = "tool"
                elif defect == "read_failure": native.read_user_budget.side_effect = RuntimeError("private-key-must-not-disclose")
                elif defect == "foreign_state": native.read_user_budget.return_value = replace(native.state, user_id=OTHER)
                elif defect == "inactive_user": self.user.role = "pending"
                else: self.user.id = OTHER
                self.assertTrue((await self.monthly_outlet(native)).endswith("Остаток недоступен"))
                if defect in ("missing", "inactive", "wrong_type", "inactive_user", "foreign_user"):
                    native.cached.assert_not_awaited()
                    native.read_user_budget.assert_not_awaited()
        self.user.id, self.user.role = USER, "user"

    async def test_malformed_monthly_public_response_never_becomes_zero_or_unlimited(self):
        await self.sign()
        for defect in ("missing_cap", "missing_remaining", "foreign_identity", "unknown_remaining", "malformed_remaining", "nonfinite_remaining", "non200", "wrong_period"):
            with self.subTest(defect=defect):
                native = self.monthly_owner()
                public_read = native.event.read_monthly
                async def damaged(request, user, selected, **kwargs):
                    response = await public_read(request, user, selected, **kwargs)
                    snapshot = json.loads(response.body)
                    if defect == "missing_cap": snapshot.pop("budget_usd")
                    elif defect == "missing_remaining": snapshot.pop("remaining_usd")
                    elif defect == "foreign_identity": snapshot["user_id"] = OTHER
                    elif defect == "unknown_remaining": snapshot["remaining_usd"] = None
                    elif defect == "malformed_remaining": snapshot["remaining_usd"] = {}
                    elif defect == "nonfinite_remaining": snapshot["remaining_usd"] = "NaN"
                    elif defect == "wrong_period": snapshot["budget_duration"] = "1d"
                    return SimpleNamespace(status_code=503 if defect == "non200" else 200,
                        body=json.dumps(snapshot).encode())
                native.event.read_monthly = damaged
                self.assertTrue((await self.monthly_outlet(native)).endswith("Остаток недоступен"))

    async def test_changed_current_identity_after_monthly_read_does_not_disclose_balance(self):
        await self.sign()
        native = self.monthly_owner()
        public_read = native.event.read_monthly
        async def changed(request, user, selected, **kwargs):
            response = await public_read(request, user, selected, **kwargs)
            request.state.user = SimpleNamespace(id=OTHER)
            return response
        native.event.read_monthly = changed
        self.assertTrue((await self.monthly_outlet(native)).endswith("Остаток недоступен"))

    async def test_changed_role_after_monthly_read_cannot_leak_unlimited_balance(self):
        await self.sign()
        native = self.monthly_owner()
        self.user.role = "admin"
        native.read_user_budget.return_value = replace(native.state, max_budget=None)
        public_read = native.event.read_monthly
        async def changed(request, user, selected, **kwargs):
            response = await public_read(request, user, selected, **kwargs)
            self.user.role = "user"
            return response
        native.event.read_monthly = changed
        self.assertTrue((await self.monthly_outlet(native)).endswith("Остаток недоступен"))

    async def test_monthly_reader_is_not_reached_for_suppressed_or_invalid_scope(self):
        await self.sign()
        load("employee_budget_cost_readback", HERE / "cost_readback.py")
        baseline = copy.deepcopy(self.metadata)
        for path in ("off", "service", "api", "skipped", "invalid_scope"):
            with self.subTest(path=path):
                self.metadata = copy.deepcopy(baseline)
                self.actor["valves"] = self.filter.UserValves(enabled=path != "off")
                if path == "service": self.metadata["internal"] = True
                elif path == "api": self.metadata[extension.ISSUED_SCOPE]["category"] = "api"
                elif path == "skipped": self.metadata[extension.SKIPPED_SCOPE] = True
                elif path == "invalid_scope": self.metadata[extension.ISSUED_SCOPE]["user_id"] = OTHER
                native = self.monthly_owner()
                emitter = AsyncMock()
                body = {"messages": [{"role": "assistant", "content": "Completed answer"}]}
                with patch.dict(sys.modules, native.modules):
                    self.assertIs(await self.filter.outlet(body, __user__=self.actor,
                        __metadata__=self.metadata, __request__=self.request, __event_emitter__=emitter), body)
                native.lookup.assert_not_awaited()
                native.cached.assert_not_awaited()
                native.read_employee.assert_not_awaited()
                native.read_user_budget.assert_not_awaited()
                if path == "invalid_scope":
                    self.assertNotIn("Остаток", emitter.call_args.args[0]["data"]["description"])
                else:
                    emitter.assert_not_awaited()

    async def test_display_scope_mismatch_does_not_query_foreign_costs(self):
        await self.sign()
        self.metadata[extension.ISSUED_SCOPE]["user_id"] = OTHER
        real_reader = load("employee_budget_cost_readback", HERE / "cost_readback.py")
        reader = AsyncMock()
        emitter = AsyncMock()
        body = {"messages": [{"id": ANSWER, "role": "assistant", "content": "Proof"}]}
        with patch.object(real_reader, "read_cost_snapshot", reader), patch.dict(sys.modules,
                {"open_webui.utils.session_pool": module(get_session=AsyncMock())}):
            self.assertIs(await self.filter.outlet(body, __user__=self.actor,
                __metadata__=self.metadata, __event_emitter__=emitter), body)
        reader.assert_not_called()
        self.assertEqual(emitter.call_args.args[0]["data"]["position"], "after_content")
        self.assertNotIn("$", emitter.call_args.args[0]["data"]["description"])

    async def nonstream_scope(self):
        body = self.body()
        body["stream"] = False
        signed = await self.sign(body)
        nonce = protocol.decode_call(signed["litellm_metadata"]["owui_budget_provenance"],
            SECRET, user_id=USER, model=MODEL)["jti"]
        self.assertNotIn(extension.OBSERVED_CALL_IDS, self.metadata)
        return nonce, {"model": MODEL, "id": ANSWER, "chat_id": CHAT,
                       "messages": [{"id": ANSWER, "role": "assistant", "content": "Proof"}]}

    async def native_nonstream(self, response, emitter):
        # Execute the exact native success/error handler AND its real outlet
        # projection. Only persistence, filter discovery/dispatch and events are
        # leaves; the handler must save done before the Filter re-reads it.
        if not (native_root / "utils/middleware.py").exists():
            self.skipTest("Exact native middleware missing; actual-image proof remains required")
        self.request.app.state.MODELS = {MODEL: self.model}
        self.user.model_dump = lambda: self.actor.copy()
        async def persist(chat, answer, values):
            self.messages[(chat, answer)].update(copy.deepcopy(values))
        self.chats.upsert_message_to_chat_by_id_and_message_id = AsyncMock(side_effect=persist)
        self.chats.get_messages_map_by_chat_id = AsyncMock(side_effect=lambda chat:
            {answer: copy.deepcopy(value) for (owner, answer), value in self.messages.items() if owner == chat})
        self.chats.get_chat_title_by_id = AsyncMock(return_value="Fixture")
        async def dispatch(**kwargs):
            projected = kwargs["form_data"]
            self.assertNotIn("done", projected["messages"][-1])
            self.assertNotIn("error", projected["messages"][-1])
            return await self.filter.outlet(projected, __user__=self.actor, __metadata__=self.metadata,
                __request__=self.request, __event_emitter__=emitter), {}
        native = {"copy": copy, "Chats": self.chats, "log": extension.log,
            "JSONResponse": type("UnusedJSONResponse", (), {}), "JSONCodec": json,
            "UserModel": SimpleNamespace, "ENABLE_FUNCTIONS": True,
            "get_filter_functions": AsyncMock(return_value=[object()]),
            "get_sorted_filters": lambda *args: [], "process_filter_functions": AsyncMock(side_effect=dispatch),
            "process_pipeline_outlet_filter": AsyncMock(side_effect=lambda request, body, user, models: body),
            "normalize_usage": lambda value: {}, "output_id": lambda prefix: "native-output",
            "publish_chat_finished_event": AsyncMock(), "publish_chat_failed_event": AsyncMock(),
            "background_tasks_handler": AsyncMock(), "ENABLE_API_OUTLET_FILTERS": True}
        chat_ids = load("native_chat_ids_for_cost_test", native_root / "utils/chat_id.py")
        native["is_saved_chat_id"] = chat_ids.is_saved_chat_id
        native_functions(native_root / "utils/misc.py", {"get_message_list", "get_output_text", "get_reasoning_details"}, native)
        native_functions(native_root / "utils/middleware.py", {
            "get_response_data", "build_response_object", "merge_events_into_response",
            "outlet_filter_handler", "non_streaming_chat_response_handler"}, native)
        ctx = {"request": self.request, "user": self.user, "model": self.model, "metadata": self.metadata,
               "events": [], "event_emitter": emitter, "event_caller": None}
        result = await native["non_streaming_chat_response_handler"](response, ctx)
        native["publish_chat_failed_event"].assert_not_awaited()
        return result, native

    async def test_native_nonstream_saved_success_waits_for_its_nonce_and_preserves_answer(self):
        nonce, _ = await self.nonstream_scope()
        self.messages[(CHAT, ANSWER)]["done"] = False
        self.filter.valves.ledger_read_key = "synthetic-viewer-key"
        self.filter.valves.read_wait_seconds = 0.5
        real_reader = load("employee_budget_cost_readback", HERE / "cost_readback.py")
        settled = real_reader._Row("native-spend-row", nonce, ANSWER, MODEL, Decimal("0.20"), 2, 1, 3)
        rows = AsyncMock(side_effect=[[], [settled]])
        reader = AsyncMock(wraps=real_reader.read_cost_snapshot)
        emitter = AsyncMock()
        response = {"choices": [{"message": {"role": "assistant", "content": "Proof"}, "finish_reason": "stop"}]}
        original, metadata = copy.deepcopy(response), copy.deepcopy(self.metadata)
        with patch.object(real_reader, "_rows", rows), patch.object(real_reader, "read_cost_snapshot", reader), \
                patch.dict(sys.modules, {"open_webui.utils.session_pool": module(get_session=AsyncMock(return_value=object()))}):
            result, native = await self.native_nonstream(response, emitter)
        self.assertEqual(result, original)
        self.assertEqual(self.metadata, metadata)
        self.assertTrue(self.messages[(CHAT, ANSWER)]["done"])
        self.assertEqual(self.messages[(CHAT, ANSWER)]["model"], MODEL)
        self.assertEqual(rows.await_count, 2)
        self.assertEqual(reader.call_args.kwargs["observed_call_ids"], [nonce])
        self.assertEqual(reader.call_args.kwargs["observed_request_ids"], [])
        self.assertEqual(reader.call_args.kwargs["wait_seconds"], 0.5)
        descriptions = [call.args[0]["data"]["description"] for call in emitter.call_args_list
                        if call.args[0]["type"] == "status"]
        self.assertEqual(len(descriptions), 1)
        self.assertIn("Ответ: $0.20 · Чат: $0.20", descriptions[0])
        self.assertFalse(descriptions[0].startswith("≈ "))
        native["publish_chat_failed_event"].assert_not_awaited()
        self.chats.get_accessible_chat_by_id.assert_awaited_with(CHAT, self.user, permission="write")

    async def test_native_nonstream_provider_error_finishes_without_success_outlet(self):
        await self.nonstream_scope()
        self.messages[(CHAT, ANSWER)]["done"] = False
        real_reader = load("employee_budget_cost_readback", HERE / "cost_readback.py")
        reader = AsyncMock()
        emitter = AsyncMock()
        with patch.object(real_reader, "read_cost_snapshot", reader):
            result, native = await self.native_nonstream({"error": {"detail": "Fixture error"}}, emitter)
        self.assertEqual(result, {"error": {"detail": "Fixture error"}})
        self.assertTrue(self.messages[(CHAT, ANSWER)]["done"])
        self.assertEqual(self.messages[(CHAT, ANSWER)]["error"], {"content": "Fixture error"})
        native["process_filter_functions"].assert_not_awaited()
        reader.assert_not_awaited()
        self.assertNotIn(extension.OBSERVED_CALL_IDS, self.metadata)

    async def test_native_nonstream_delayed_unavailable_row_emits_warning_after_wait(self):
        await self.nonstream_scope()
        self.messages[(CHAT, ANSWER)]["done"] = False
        self.filter.valves.ledger_read_key = "synthetic-viewer-key"
        self.filter.valves.read_wait_seconds = 0.5
        real_reader = load("employee_budget_cost_readback", HERE / "cost_readback.py")
        rows = AsyncMock(side_effect=[[], real_reader.CostReadError("accounting_unavailable")])
        emitter = AsyncMock()
        response = {"choices": [{"message": {"role": "assistant", "content": "Proof"}}]}
        original, metadata = copy.deepcopy(response), copy.deepcopy(self.metadata)
        with patch.object(real_reader, "_rows", rows), patch.dict(sys.modules,
                {"open_webui.utils.session_pool": module(get_session=AsyncMock(return_value=object()))}):
            result, _ = await self.native_nonstream(response, emitter)
        self.assertEqual(result, original)
        self.assertEqual(self.metadata, metadata)
        self.assertTrue(self.messages[(CHAT, ANSWER)]["done"])
        self.assertEqual(rows.await_count, 2)
        statuses = [call.args[0] for call in emitter.call_args_list if call.args[0]["type"] == "status"]
        self.assertEqual(statuses, [{"type": "status", "data": {"action": "employee_budget_cost",
            "description": "Расход неизвестен. Обратитесь к администратору.", "done": True,
            "position": "after_content"}}])

    async def test_nonstream_unverified_native_completion_never_adds_nonce_or_reads_cost(self):
        await self.nonstream_scope()
        real_reader = load("employee_budget_cost_readback", HERE / "cost_readback.py")
        baseline = copy.deepcopy(self.metadata)
        saved = {"id": ANSWER, "role": "assistant", "model": MODEL, "done": True}
        for case in ("not_done", "missing_done", "nonboolean_done", "error", "empty_error", "foreign_owner", "foreign_chat_owner", "wrong_role", "wrong_model",
                     "wrong_answer", "denied_acl", "lookup_failed", "inactive_user", "wrong_native_user",
                     "metadata_user", "scope_user", "scope_chat", "scope_answer", "scope_model",
                     "body_model", "body_answer", "body_chat", "bad_nonce", "no_request"):
            with self.subTest(case=case):
                self.metadata = copy.deepcopy(baseline)
                self.messages[(CHAT, ANSWER)] = copy.deepcopy(saved)
                body = {"model": MODEL, "id": ANSWER, "chat_id": CHAT,
                        "messages": [{"id": ANSWER, "role": "assistant", "content": "Proof", "done": True}]}
                self.user.id, self.user.role = USER, "user"
                self.chats.get_accessible_chat_by_id.return_value = SimpleNamespace(user_id=USER)
                self.chats.get_accessible_chat_by_id.side_effect = None
                request = self.request
                if case == "not_done": self.messages[(CHAT, ANSWER)]["done"] = False
                elif case == "missing_done": self.messages[(CHAT, ANSWER)].pop("done")
                elif case == "nonboolean_done": self.messages[(CHAT, ANSWER)]["done"] = 1
                elif case in ("error", "empty_error"): self.messages[(CHAT, ANSWER)]["error"] = {"content": "failed"} if case == "error" else {}
                elif case == "foreign_owner": self.messages[(CHAT, ANSWER)]["user_id"] = OTHER
                elif case == "foreign_chat_owner": self.chats.get_accessible_chat_by_id.return_value = SimpleNamespace(user_id=OTHER)
                elif case == "wrong_role": self.messages[(CHAT, ANSWER)]["role"] = "user"
                elif case == "wrong_model": self.messages[(CHAT, ANSWER)]["model"] = "foreign-model"
                elif case == "wrong_answer": self.messages[(CHAT, ANSWER)]["id"] = NEXT_ANSWER
                elif case == "denied_acl": self.chats.get_accessible_chat_by_id.return_value = None
                elif case == "lookup_failed": self.chats.get_accessible_chat_by_id.side_effect = RuntimeError("private DB details")
                elif case == "inactive_user": self.user.role = "pending"
                elif case == "wrong_native_user": self.user.id = OTHER
                elif case == "metadata_user": self.metadata["user_id"] = OTHER
                elif case.startswith("scope_"):
                    key = {"scope_user": "user_id", "scope_chat": "root_chat_id", "scope_answer": "root_answer_id", "scope_model": "model"}[case]
                    self.metadata[extension.ISSUED_SCOPE][key] = OTHER
                elif case.startswith("body_"): body[{"body_model": "model", "body_answer": "id", "body_chat": "chat_id"}[case]] = OTHER
                elif case == "bad_nonce": self.metadata[extension.ISSUED_SCOPE]["call_id"] = "not-a-canonical-nonce"
                elif case == "no_request": request = None
                before, metadata = copy.deepcopy(body), copy.deepcopy(self.metadata)
                emitter, reader = AsyncMock(), AsyncMock()
                with patch.object(real_reader, "read_cost_snapshot", reader), patch.dict(sys.modules,
                        {"open_webui.utils.session_pool": module(get_session=AsyncMock(return_value=object()))}):
                    result = await self.filter.outlet(body, __user__=self.actor, __metadata__=self.metadata,
                        __request__=request, __event_emitter__=emitter)
                self.assertIs(result, body)
                self.assertEqual(body, before)
                self.assertEqual(self.metadata, metadata)
                reader.assert_not_awaited()
                description = emitter.call_args.args[0]["data"]["description"]
                self.assertNotIn("$", description)
                self.assertNotIn("private", description)

    async def test_nonstream_unknown_cost_warning_and_off_remain_optional(self):
        nonce, body = await self.nonstream_scope()
        self.messages[(CHAT, ANSWER)]["done"] = True
        metadata, before = copy.deepcopy(self.metadata), copy.deepcopy(body)
        real_reader = load("employee_budget_cost_readback", HERE / "cost_readback.py")
        reader = AsyncMock(side_effect=real_reader.CostReadError("accounting_unavailable"))
        emitter = AsyncMock()
        with patch.object(real_reader, "read_cost_snapshot", reader), patch.dict(sys.modules,
                {"open_webui.utils.session_pool": module(get_session=AsyncMock(return_value=object()))}):
            result = await self.filter.outlet(body, __user__=self.actor, __metadata__=self.metadata,
                __request__=self.request, __event_emitter__=emitter)
        self.assertIs(result, body)
        self.assertEqual(reader.call_args.kwargs["observed_call_ids"], [nonce])
        self.assertEqual(emitter.call_args.args[0]["data"]["description"], "Расход неизвестен. Обратитесь к администратору.")
        self.actor["valves"] = self.filter.UserValves(enabled=False)
        self.chats.get_accessible_chat_by_id.reset_mock()
        reader.reset_mock(); emitter.reset_mock()
        with patch.object(real_reader, "read_cost_snapshot", reader):
            self.assertIs(await self.filter.outlet(body, __user__=self.actor, __metadata__=self.metadata,
                __request__=self.request, __event_emitter__=emitter), body)
        reader.assert_not_awaited()
        emitter.assert_not_awaited()
        self.chats.get_accessible_chat_by_id.assert_not_awaited()
        self.assertEqual(body, before)
        self.assertEqual(self.metadata, metadata)

    async def test_native_money_and_accounting_failure_preserve_history_without_fake_zero(self):
        await self.sign()
        real_reader = load("employee_budget_cost_readback", HERE / "cost_readback.py")
        body = {"messages": [{"id": ANSWER, "role": "assistant", "content": "Proof",
                              "output": [{"type": "function_call_output", "output": "unchanged tool result"}]}]}
        original, metadata = copy.deepcopy(body), copy.deepcopy(self.metadata)
        self.filter.valves.ledger_read_key = "synthetic-viewer-key"
        self.filter.valves.read_wait_seconds = 0
        call_id = self.metadata[extension.ISSUED_SCOPE]["call_id"]
        native_row = real_reader._row({"request_id": "native-cost-row", "user": USER, "session_id": CHAT,
            "status": "success", "spend": ".20", "prompt_tokens": None, "completion_tokens": 0, "total_tokens": None,
            "metadata": {"spend_logs_metadata": {"owui_budget": {"schema": 1, "user_id": USER,
                "chat_id": CHAT, "answer_id": ANSWER, "root_chat_id": CHAT, "root_answer_id": ANSWER,
                "call_id": call_id, "model": MODEL, "category": "personal"}},
                "guardrail_information": [{"guardrail_name": "owui_budget_usage", "guardrail_action": "block",
                    "violation_categories": ["usage_unavailable"]}]}}, USER, CHAT)
        for rows in ([native_row], []):
            emitter = AsyncMock()
            with patch.object(real_reader, "_rows", AsyncMock(return_value=rows)), patch.dict(sys.modules,
                    {"open_webui.utils.session_pool": module(get_session=AsyncMock(return_value=object()))}):
                result = await self.filter.outlet(body, __user__=self.actor,
                    __metadata__=self.metadata, __event_emitter__=emitter)
            self.assertIs(result, body)
            self.assertEqual(body, original)
            self.assertEqual(self.metadata, metadata)
            description = emitter.call_args.args[0]["data"]["description"]
            if rows:
                self.assertIn("Ответ: $0.20 · Чат: $0.20", description)
            else:
                self.assertNotIn("$", description)
        for code in ("accounting_unavailable", "spend_api_unavailable"):
            reader = AsyncMock(side_effect=real_reader.CostReadError(code))
            emitter = AsyncMock()
            with patch.object(real_reader, "read_cost_snapshot", reader), patch.dict(sys.modules,
                    {"open_webui.utils.session_pool": module(get_session=AsyncMock(return_value=object()))}):
                result = await self.filter.outlet(body, __user__=self.actor,
                    __metadata__=self.metadata, __event_emitter__=emitter)
            self.assertIs(result, body)
            self.assertEqual(body, original)
            self.assertEqual(self.metadata, metadata)
            event = emitter.call_args.args[0]
            expected = ("Стоимость ещё не подтверждена."
                        if code == "spend_api_unavailable" else "Расход неизвестен. Обратитесь к администратору.")
            self.assertEqual(event, {"type": "status", "data": {
                "action": "employee_budget_cost", "description": expected, "done": True,
                "position": "after_content"}})
            self.assertNotIn("$", event["data"]["description"])
            self.assertNotIn("блок", event["data"]["description"].lower())
        self.actor["valves"] = self.filter.UserValves(enabled=False)
        emitter = AsyncMock()
        reader = AsyncMock(side_effect=real_reader.CostReadError("accounting_unavailable"))
        with patch.object(real_reader, "read_cost_snapshot", reader):
            self.assertIs(await self.filter.outlet(body, __user__=self.actor,
                __metadata__=self.metadata, __event_emitter__=emitter), body)
        reader.assert_not_called()
        emitter.assert_not_called()
        self.assertFalse(self.actor["valves"].enabled)
        self.assertEqual(body, original)
        self.assertEqual(self.metadata, metadata)


if __name__ == "__main__":
    unittest.main()
