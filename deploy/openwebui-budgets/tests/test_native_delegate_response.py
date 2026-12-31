"""Changed native Tool send -> Cost -> signed receipt/checkpoint writer units.

Needs the exact rebuilt private Tool via GOAL623_DELEGATE_SOURCE and the
qualified WebUI UserModel. No app, detector, provider or network starts.
Chats storage is the existing CompletionContract fixture: SQL runtime acceptance
is separate; these cases execute the actual admission/writer/HMAC functions.
"""
import ast
import asyncio
import copy
import importlib.util
import inspect
import json
import logging
import os
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse

from test_provider_response_completion import CompletionContract, cost, native, provenance, load_source

SOURCE = Path(__file__).resolve().parents[1]
TOOL_SOURCE = os.environ.get("GOAL623_DELEGATE_SOURCE")


@unittest.skipUnless(TOOL_SOURCE, "requires exact rebuilt maintained Tool; native NoNN command supplies it")
class NativeDelegateResponse(unittest.IsolatedAsyncioTestCase):
    signed = CompletionContract.signed

    async def asyncSetUp(self):
        from open_webui.models.users import UserModel
        from open_webui.models.functions import Functions
        from open_webui.utils import plugin

        # Initialize the actual native Tool/config owner before the existing
        # SQL-leaf fixture replaces models.chats. Its migrations need real Chat.
        if self._testMethodName == "test_actual_cached_server_tool_schema_is_static_and_user_picture_cannot_grant_it":
            from open_webui.utils import tools as native_tools
        CompletionContract.setUp(self)
        self.user = UserModel(id=self.user.id, email="delegate-unit@example.invalid", name="Unit",
            role="user", profile_image_url="/user.png", last_active_at=1, updated_at=1, created_at=1)
        self.request = Request({"type": "http", "method": "POST", "path": "/api/chat/completions",
            "headers": [], "app": types.SimpleNamespace(state=types.SimpleNamespace()), "state": {}})
        self.metadata.update(user_id=self.user.id, chat_id=self.claims["chat_id"],
            message_id=self.claims["answer_id"], task="sub_agent", sub_agent_iteration=1)
        self.claims["chat_id"] = self.claims["root_chat_id"]
        self.claims["answer_id"] = self.claims["root_answer_id"]
        self.metadata.update(chat_id=self.claims["chat_id"], message_id=self.claims["answer_id"])
        self.claims["anonymizer"] = {"saved_checkpoint": True}
        self.request.state.metadata = self.metadata
        native.bind_native_anonymizer_producer(self.request, self.metadata, self.claims, self.secret, self.user)
        self.context = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]
        self.value = copy.deepcopy(self.context["receipt"])
        self.filter = cost.Filter()
        self.filter.valves.anonymizer_response_barrier = True
        self.scope = {"call_id": self.claims["jti"], "root_chat_id": self.claims["root_chat_id"]}
        self.metadata[cost.ISSUED_SCOPE] = self.scope
        self.decision = {"metadata": self.metadata, "protected": True, "scope": self.scope, "token": "initial-token"}
        setattr(self.request.state, cost.RESPONSE_SCOPES, {id(self.metadata): self.decision})
        from open_webui.models.tools import Tools as NativeTools
        # Use the actual native loader and its cached Python owner.
        with patch.object(NativeTools, "get_tool_by_id", AsyncMock(
                return_value=types.SimpleNamespace(content=Path(TOOL_SOURCE).read_text(encoding="utf-8")))):
            self.owner, _, self.tool = await plugin.load_tool_module_by_id("corporate_document_delegation")
        self.cached_owners = {"corporate_document_delegation": self.owner}
        self.request.app.state.TOOLS = self.cached_owners
        self.patches = [
            patch.object(Functions, "get_function_valves_by_id",
                AsyncMock(return_value={"anonymizer_response_barrier": True})),
            patch.object(plugin, "get_tools_cache",
                lambda request: self.cached_owners),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)
        # The unchanged #630 helper source is already maintained in this patch.
        raw = (SOURCE.parent / "openwebui-patches/provider-response-v0.12.2/middleware.patch").read_text(encoding="utf-8")
        start = raw.index("+class ProviderResponseFilterError")
        end = raw.index("\n async def non_streaming_chat_response_handler", start)
        added = "\n".join(line[1:] for line in raw[start:end].splitlines() if line.startswith("+"))
        self.middleware = types.ModuleType("open_webui.utils.middleware")
        self.middleware.__dict__.update(HTTPException=HTTPException, StreamingResponse=StreamingResponse,
            log=logging.getLogger("delegate-route-unit"), get_function_module=self.get_module,
            process_filter_functions=self.process)
        exec(compile(added, "actual-maintained-provider-response-helpers", "exec"), self.middleware.__dict__)
        self.middleware.get_response_data = lambda response: (response, response if isinstance(response, dict) else None)
        self.modules2 = patch.dict(sys.modules, {"open_webui.utils.middleware": self.middleware})
        self.modules2.start()
        self.addCleanup(self.modules2.stop)
        import open_webui.utils as utils
        self.patches.append(patch.object(utils, "middleware", self.middleware, create=True))
        self.patches[-1].start()
        self.addCleanup(self.patches[-1].stop)
        self.pipeline = {"model": {"id": "worker"}, "model_id": "worker",
            "functions": [types.SimpleNamespace(id="employee_budget_cost")], "context": None,
            "supports_request": True, "supports_context": True, "process": self.process}
        self.body = {"model": "worker", "stream": False,
            "litellm_metadata": {"owui_budget_provenance": "initial-token"}, "temperature": .2,
            "tools": [{"type": "function", "function": {"name": "inspect_office_document",
                "parameters": {"type": "object", "properties": {"file_id": {"type": "string"}}}}}]}
        self.messages = [{"role": "system", "content": "Keep the complete native guide and all sources."},
            {"role": "user", "content": "Whole request " + json.dumps({str(i): "/w:p[" + str(i) + "]"
                for i in range(1, 72)}, ensure_ascii=False)}]
        self.agent = self.tool.AgentRequests({}, {"__user__": self.user.model_dump()})
        self.agent.base = copy.deepcopy(self.body)
        self.agent.metadata = self.metadata
        self.agent.chat_request = self.request
        self.agent.extra_params = {"__user__": self.user.model_dump()}
        self.run = self.tool._LoopRunState(compaction=self.tool.LoopCompactionOptions(enabled=False),
            large_results=self.tool.LargeToolResultOptions(mode="raw"),
            encoder=None, encoder_ready=False, filter_identity=None)
        self.result = self.frame()
        self.provider_seen = []
        self.effects = 0

    async def get_module(self, *args, **kwargs):
        return self.filter

    async def process(self, request, filter_context, filter_functions, filter_type, form_data, extra_params):
        self.assertIs(extra_params.get("__metadata__"), self.metadata)
        if filter_type == "request":
            return form_data, {}
        method = getattr(self.filter, filter_type)
        params = {key: value for key, value in extra_params.items() if key in inspect.signature(method).parameters}
        return await method(form_data, **params), {}

    def frame(self, *, terminal=True, checkpoint=True):
        args = {"file_id": "source-id"}
        calls = {"call_worker": {"name": "inspect_office_document",
            "arguments_sha256": provenance.execution_arguments_digest(args)}}
        updates = {"protocol_calls": calls}
        fields = {}
        if checkpoint:
            session_module = load_source("delegate_unit_session", SOURCE.parent / "litellm-anonymizer/anonymizer_context.py")
            session = session_module.Session(self.secret.encode(), self.user.id, self.claims["root_chat_id"])
            session.token("Unit person", "PERSON")
            packet = session.checkpoint(self.value["producer"])
            import hashlib
            updates.update(checkpoint_sha256=hashlib.sha256(packet.encode()).hexdigest(),
                request_sha256="a" * 64, native_api="aresponses", opaque_protocol=[])
            fields["corporate_anonymizer_checkpoint"] = packet
        if terminal:
            updates["response_terminal"] = {"native_api": "aresponses", "id": "resp_contract", "status": "completed"}
        fields["corporate_anonymizer_receipt"] = self.signed(**updates)
        return {"id": "resp_contract", "object": "chat.completion", "choices": [{"index": 0,
            "finish_reason": "tool_calls", "message": {"role": "assistant", "content": None,
                "tool_calls": [{"id": "call_worker", "type": "function", "function": {
                    "name": "inspect_office_document", "arguments": json.dumps(args)}}]}}],
            "provider_specific_fields": fields}

    async def provider(self, *, request, form_data, user, **kwargs):
        self.assertIs(request, self.request)
        self.assertTrue(native.native_delegate_response_qualified(request, self.tool._send_loop_request))
        foreign = Request({**request.scope, "state": dict(request.scope["state"])})
        self.assertFalse(native.native_delegate_response_qualified(foreign))
        actual_metadata = request.state.metadata
        request.state.metadata = dict(actual_metadata)
        try:
            self.assertFalse(native.native_delegate_response_qualified(request))
        finally:
            request.state.metadata = actual_metadata
        self.assertIs(user, self.user)
        self.assertEqual(kwargs, {"bypass_filter": True})
        self.assertIs(form_data["metadata"], self.metadata)
        self.assertEqual(form_data["messages"], self.messages)
        self.assertEqual(form_data["tools"], self.body["tools"])
        form_data["litellm_metadata"]["owui_budget_provenance"] = "actual-dispatched-mutated-token"
        self.decision["token"] = "actual-dispatched-mutated-token"
        self.provider_seen.append(form_data)
        return self.result

    async def send(self):
        error, response, form, fingerprint = await self.tool._send_loop_request(
            self.run, generate_chat_completion=self.provider, request=self.request, user_obj=self.user,
            model_id="worker", agent_requests=self.agent, filter_pipeline=self.pipeline,
            current_messages=self.messages, trailing_message=None, merge_trailing_into_last_user=False,
            metadata={}, check_reader=False, neutralize_tool_choice=False)
        if error is None:
            self.effects += 1  # Represents the loop's first possible effect, AFTER real admission.
        return error, response

    async def test_actual_send_admits_signed_checkpoint_before_effect_and_preserves_full_input(self):
        # The qualified Tool's presence alone never grants a foreign send.
        self.assertFalse(native.native_delegate_response_qualified(self.request))
        self.assertEqual(self.provider_seen, [])
        original = copy.deepcopy(self.messages)
        error, response = await self.send()
        self.assertIsNone(error)
        self.assertEqual(self.effects, 1)
        self.assertTrue(self.context["terminal_accepted"])
        self.assertEqual(self.Chats.calls, ["owner", "edit", "readback"])
        self.assertEqual(self.messages, original)
        self.assertIs(self.request.state.metadata, self.metadata)
        self.assertFalse(native.native_delegate_response_qualified(self.request))
        self.assertFalse(hasattr(self.request.state, "_corp_anonymizer_delegate_consumer"))
        self.assertNotIn("corporate_anonymizer_receipt", response["provider_specific_fields"])
        self.assertEqual(self.agent.base["litellm_metadata"]["owui_budget_provenance"], "initial-token")
        before_negative = (self.effects, list(self.provider_seen))
        self.assertFalse(native.native_delegate_response_qualified(self.request))
        send = self.tool._send_loop_request
        with native.native_delegate_response_context(self.request, self.metadata, send):
            self.assertTrue(native.native_delegate_response_qualified(self.request, send))
        spec = importlib.util.spec_from_file_location("file_import_is_not_native_plugin", TOOL_SOURCE)
        imported = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = imported
        try:
            spec.loader.exec_module(imported)
            from open_webui.utils import plugin
            owner = imported.Tools()
            with patch.object(plugin, "get_tools_cache",
                              lambda request: {"corporate_document_delegation": owner}):
                with native.native_delegate_response_context(
                        self.request, self.metadata, imported._send_loop_request):
                    self.assertTrue(native.native_delegate_response_qualified(self.request))
                    self.assertFalse(native.native_delegate_response_qualified(
                        self.request, self.tool._send_loop_request))
        finally:
            sys.modules.pop(spec.name, None)
        self.assertEqual((self.effects, self.provider_seen), before_negative)


    async def test_actual_cached_server_tool_schema_is_static_and_user_picture_cannot_grant_it(self):
        from open_webui.models.tools import Tools as NativeTools
        from open_webui.models.groups import Groups
        from open_webui.utils import plugin, tools as native_tools
        fixture = Path(os.environ.get("GOAL623_ADMIN_SCHEMA_FIXTURE", ""))
        if not fixture.is_file():
            self.skipTest("Retained data-free native admin schemas required")
        schemas = json.loads(fixture.read_text(encoding="utf-8"))
        budget_source = (SOURCE / "user_tools.py").read_text(encoding="utf-8")
        with patch.object(NativeTools, "get_tool_by_id", AsyncMock(
                return_value=types.SimpleNamespace(content=budget_source))):
            budget, _, _ = await plugin.load_tool_module_by_id("employee_budget_user")
        self.cached_owners["employee_budget_user"] = budget
        contents = {"corporate_document_delegation": Path(TOOL_SOURCE).read_text(encoding="utf-8"),
                    "employee_budget_user": budget_source}
        self.request.app.state.TOOL_CONTENTS = contents
        models = {}
        # These are the existing deployed Tool IDs from the native installation
        # contract. Admission below uses native cache/method identity, not names.
        for tool_id, names in (("corporate_document_delegation", {"run_sub_agent"}),
                               ("employee_budget_user", {"current_chat_cost", "my_budget"})):
            specs = [{key: copy.deepcopy(value) for key, value in spec.items() if key != "type"}
                     for spec in schemas if spec["name"] in names]
            models[tool_id] = types.SimpleNamespace(id=tool_id, user_id=self.user.id,
                content=contents[tool_id], specs=specs)
        with patch.object(NativeTools, "get_tools_by_ids", AsyncMock(return_value=models)), \
                patch.object(NativeTools, "get_tool_valves_by_id", AsyncMock(return_value={})), \
                patch.object(NativeTools, "get_user_valves_by_id_and_user_id", AsyncMock(return_value={})), \
                patch.object(Groups, "get_groups_by_member_id", AsyncMock(return_value=[])):
            resolved = await native_tools.get_tools(self.request, list(models), self.user,
                {"__user__": self.user.model_dump(), "__metadata__": self.metadata})
        self.assertEqual(set(resolved), {spec["name"] for spec in schemas})
        self.metadata["tools"] = resolved
        # The captured caller uses this existing administrative composition
        # after get_tools; replay its owner rather than copying its strings.
        composition = load_source("native_admin_schema_composition",
            SOURCE.parent / "openwebui-functions/officecli_auto_attach_filter.py")
        body = {"tools": copy.deepcopy(schemas)}
        composition._scope_corporate_delegation_schema(body, resolved)
        self.assertEqual(body["tools"], schemas)
        advertised = {spec["name"]: spec for spec in body["tools"]}
        roles = native._native_schema_roles(resolved, advertised, self.request, self.user, self.metadata)
        self.assertEqual(set(roles), set(resolved))
        facts = []
        for name, tool in resolved.items():
            original = native._executor_original(tool["callable"])
            self.assertIs(original.__self__, self.cached_owners[tool["tool_id"]])
            self.assertIs(original.__func__, getattr(type(original.__self__), name))
            self.assertTrue(roles[name]["public_schema"])
            facts.append({"name": name, "tool_id": tool["tool_id"], "native_cached_owner": True,
                          "public_schema": True, "schema_digest": roles[name]["schema_digest"]})
        print("NATIVE_ADMIN_SCHEMA_OWNERS " + json.dumps(facts, sort_keys=True))
        resolved["run_sub_agent"]["callable"] = self.tool.Tools().run_sub_agent
        self.assertNotIn("run_sub_agent", native._native_schema_roles(resolved, advertised,
            self.request, self.user, self.metadata))
        resolved["run_sub_agent"]["callable"] = self.owner.run_sub_agent
        changed = copy.deepcopy(advertised)
        changed["run_sub_agent"]["description"] = "User-provided override"
        self.assertNotIn("run_sub_agent", native._native_schema_roles(resolved, changed,
            self.request, self.user, self.metadata))

    async def test_actual_wrong_consumer_and_foreign_request_task_deny_before_effect(self):
        send = self.tool._send_loop_request
        params = {"__metadata__": self.metadata, "__user__": self.user.model_dump()}
        async def admit(request=self.request, consumer=send):
            return await native.admit_native_delegate_response(
                self.result, request=request, metadata=self.metadata, body=self.body, user=self.user,
                consumer=consumer, pipeline=self.pipeline, extra_params=params)
        with native.native_delegate_response_context(self.request, self.metadata, send):
            self.assertTrue(native.native_delegate_response_qualified(self.request, send))
            # An actual callable of the same native Tool is a different consumer.
            wrong = self.owner.run_sub_agent.__func__
            self.assertFalse(native.native_delegate_response_qualified(self.request, wrong))
            with self.assertRaisesRegex(ValueError, "anonymizer_delegate_response_owner"):
                await admit(consumer=wrong)
            foreign = Request({**self.request.scope, "state": dict(self.request.scope["state"])})
            with self.assertRaisesRegex(ValueError, "anonymizer_delegate_response_owner"):
                await admit(request=foreign)
            async def foreign_task():
                self.assertFalse(native.native_delegate_response_qualified(self.request, send))
                with self.assertRaisesRegex(ValueError, "anonymizer_delegate_response_owner"):
                    await admit()
            await asyncio.create_task(foreign_task())
            self.assertTrue(native.native_delegate_response_qualified(self.request, send))
            self.metadata["task"] = "title_generation"
            try:
                with self.assertRaisesRegex(ValueError, "anonymizer_delegate_response_context"):
                    await admit()
            finally:
                self.metadata["task"] = "sub_agent"
        self.assertEqual(self.effects, 0)
        self.assertEqual(self.Chats.calls, [])
        self.assertFalse(self.context["terminal_accepted"])

    async def test_protected_partial_tool_response_cannot_publish_or_reach_effect(self):
        self.result["choices"][0]["finish_reason"] = "length"
        original = copy.deepcopy(self.Chats.message)
        error, _ = await self.send()
        self.assertIsNotNone(error)
        self.assertEqual(self.effects, 0)
        self.assertEqual(self.Chats.calls, [])
        self.assertEqual(self.Chats.message, original)
        self.assertFalse(self.context["terminal_accepted"])

    async def test_jsonresponse_preserves_same_type_status_headers_background(self):
        marker = object()
        self.result = JSONResponse(self.result, status_code=201, headers={"x-native": "same"}, background=marker)
        original = self.result
        error, response = await self.send()
        self.assertIsNone(error)
        self.assertIs(response, original)
        self.assertEqual((response.status_code, response.headers["x-native"], response.background), (201, "same", marker))
        self.assertEqual(int(response.headers["content-length"]), len(response.body))

    async def test_global_off_and_native_issued_false_return_same_object(self):
        self.decision["protected"] = False
        original = self.result
        error, response = await self.send()
        self.assertIsNone(error)
        self.assertIs(response, original)
        self.assertEqual(self.Chats.calls, [])
        from open_webui.models.functions import Functions
        delattr(self.request.state, cost.RESPONSE_SCOPES)
        with patch.object(Functions, "get_function_valves_by_id",
                          AsyncMock(return_value={"anonymizer_response_barrier": False})):
            error, response = await self.send()
        self.assertIsNone(error)
        self.assertIs(response, original)
        self.assertEqual(self.Chats.calls, [])

    async def test_missing_required_filter_and_missing_decision_deny_before_effect(self):
        self.pipeline["functions"] = []
        error, response = await self.send()
        self.assertIsNotNone(error)
        self.assertEqual(self.effects, 0)
        self.assertEqual(self.Chats.calls, [])
        delattr(self.request.state, cost.RESPONSE_SCOPES)
        error, response = await self.send()
        self.assertIsNotNone(error)
        self.assertEqual(self.effects, 0)

    async def test_actor_root_call_terminal_checkpoint_failure_never_reaches_effect(self):
        for field in ("actor", "root", "call", "terminal", "checkpoint", "checkpoint_absent"):
            with self.subTest(field=field):
                self.result = self.frame()
                if field == "actor":
                    self.metadata["user_id"] = "foreign"
                elif field == "root":
                    self.scope["root_chat_id"] = "foreign"
                elif field == "call":
                    self.scope["call_id"] = "foreign"
                elif field == "terminal":
                    self.result = self.frame(terminal=False)
                elif field == "checkpoint_absent":
                    self.result = self.frame(checkpoint=False)
                else:
                    self.result["provider_specific_fields"]["corporate_anonymizer_checkpoint"] += "x"
                error, _ = await self.send()
                self.assertIsNotNone(error)
                self.assertEqual(self.effects, 0)
                self.metadata["user_id"] = self.user.id
                self.scope.update(call_id=self.claims["jti"], root_chat_id=self.claims["root_chat_id"])
                native.bind_native_anonymizer_producer(self.request, self.metadata, self.claims, self.secret, self.user)
                self.context = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]

    async def test_sql_failure_preserves_prior_committed_progress_and_no_effect(self):
        self.Chats.message["meta"]["prior_admitted_progress"] = {"native": "retained"}
        prior = copy.deepcopy(self.Chats.message)
        from contextlib import asynccontextmanager
        @asynccontextmanager
        async def fail(*args, **kwargs):
            raise RuntimeError("fixed SQL write failure")
            yield
        with patch.object(self.Chats, "edit_message_output", fail):
            error, response = await self.send()
        self.assertIsNotNone(error)
        self.assertEqual(self.effects, 0)
        self.assertEqual(self.Chats.message, prior)
