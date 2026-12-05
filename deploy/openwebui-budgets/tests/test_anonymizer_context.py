"""Behavior at the native executor -> signed context -> gateway boundary."""

import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

from test_provenance import protocol, auth, SECRET, USER, OTHER, CHAT, ANSWER, ROOT_CHAT, ROOT_ANSWER, MODEL


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


issuer = load("employee_budget_anonymizer_native", Path(__file__).parents[1] / "anonymizer_native.py")


class SignedExecutorTests(unittest.TestCase):
    def test_plain_office_wrap_is_only_a_boolean_cell_style(self):
        command = {"command": "set", "path": "/Sheet1/B2",
            "props": {"value": "[[PER:B:AAAAAAAAAAAAA]]", "type": "string", "wrap": "true"}}
        for value in (True, False, "true", "false"):
            with self.subTest(wrap=value):
                candidate = copy.deepcopy(command)
                candidate["props"]["wrap"] = value
                self.assertTrue(issuer._plain_office_creation({"commands": [candidate]}))
        for value in (None, 0, 1, [], {}, "TRUE", "=IMPORTDATA()", "original content", "https://example.org/image.png"):
            with self.subTest(unsafe_wrap=value):
                candidate = copy.deepcopy(command)
                candidate["props"]["wrap"] = value
                self.assertFalse(issuer._plain_office_creation({"commands": [candidate]}))
        for change in ({"command": "import"}, {"command": "raw-set"}, {"type": "picture"},
                {"props": {"wrap": True, "src": "https://example.org/image.png"}},
                {"props": {"wrap": True, "type": "formula", "value": "=1+1"}}):
            with self.subTest(unsafe_command=change):
                self.assertFalse(issuer._plain_office_creation({"commands": [command | change]}))

    def test_research_url_bound_uses_body_proof_with_existing_64k_decoder_limit(self):
        permission = {"operations": {}, "url_hashes": [hashlib.sha256(str(n).encode()).hexdigest() for n in range(512)]}
        token = protocol.encode_call(SECRET, user_id=USER, chat_id=CHAT, answer_id=ANSWER,
            root_chat_id=ROOT_CHAT, root_answer_id=ROOT_ANSWER, model=MODEL, anonymizer=permission)
        self.assertGreater(len(token), 32768)
        self.assertLessEqual(len(token), 65536)
        claims = protocol.decode_call(token, SECRET, user_id=USER, model=MODEL)
        self.assertEqual(len(claims["anonymizer"]["url_hashes"]), 512)
        permission["url_hashes"].append("f" * 64)
        with self.assertRaises(protocol.ProtocolError):
            protocol.validate_anonymizer_context(permission)
        with self.assertRaises(protocol.ProtocolError):
            protocol.decode_call("x" * 65537, SECRET, user_id=USER, model=MODEL)

    def test_native_admin_optouts_cannot_disable_a_managed_guardrail(self):
        for key in ("guardrails", "disable_global_guardrails", "disable_global_guardrail", "opted_out_global_guardrails"):
            for carrier in (None, "metadata", "litellm_metadata"):
                data = {key: True} if carrier is None else {carrier: {key: True}}
                with self.assertRaises(Exception):
                    auth._require_managed_guardrails(data, SimpleNamespace(metadata={}, team_metadata={}))
                if carrier is not None:
                    with self.assertRaises(Exception):
                        auth._require_managed_guardrails({carrier: json.dumps({key: True})},
                            SimpleNamespace(metadata={}, team_metadata={}))
        for key in ("disable_global_guardrails", "opted_out_global_guardrails"):
            for slot in ("metadata", "team_metadata"):
                value = SimpleNamespace(metadata={}, team_metadata={})
                setattr(value, slot, {key: True})
                with self.assertRaises(Exception):
                    auth._require_managed_guardrails({}, value)
        auth._require_managed_guardrails({}, SimpleNamespace(metadata={"can_modify_guardrails": True}, team_metadata={}))

    def test_late_provider_extra_body_cannot_replace_protected_input(self):
        principal = SimpleNamespace(metadata={}, team_metadata={})
        for field in ("messages", "input", "prompt", "contents", "instructions", "system",
                      "system_instruction", "systemInstruction", "tools", "cached_content", "cachedContent"):
            with self.assertRaises(Exception):
                auth._require_managed_guardrails({"extra_body": {field: []}}, principal)
        legitimate = {"store": False, "reasoning": {"effort": "high"}, "verbosity": "low",
                      "generationConfig": {"thinkingConfig": {"thinkingBudget": 256}}, "safetySettings": []}
        auth._require_managed_guardrails({"extra_body": legitimate, "messages": [], "input": [], "tools": []}, principal)

    def test_native_file_classification_is_bound_to_actor_chat_bytes_and_stage(self):
        value = protocol.office_artifact_binding(SECRET, actor_id=USER, root_chat_id=ROOT_CHAT,
            file_id=CHAT, sha256="a" * 64, format="docx", stage="masked")
        arguments = dict(actor_id=USER, root_chat_id=ROOT_CHAT, file_id=CHAT, sha256="a" * 64)
        self.assertEqual(protocol.verify_office_artifact(SECRET, value, **arguments)["stage"], "masked")
        for changes in ({"actor_id": OTHER}, {"root_chat_id": CHAT}, {"file_id": ANSWER}, {"sha256": "b" * 64}):
            with self.assertRaises(protocol.ProtocolError):
                protocol.verify_office_artifact(SECRET, value, **(arguments | changes))
        with self.assertRaises(protocol.ProtocolError):
            protocol.verify_office_artifact(SECRET, value | {"stage": "final"}, **arguments)
        with self.assertRaises(protocol.ProtocolError):
            protocol.verify_office_artifact(SECRET, value | {"schema": True}, **arguments)
        inherited = protocol.office_artifact_binding(SECRET, actor_id=USER, root_chat_id=ROOT_CHAT,
            file_id=CHAT, sha256="a" * 64, format="docx", stage="masked",
            baseline={"file_id": ANSWER, "sha256": "b" * 64})
        self.assertEqual(protocol.verify_office_artifact(SECRET, inherited, **arguments)["baseline"]["file_id"], ANSWER)
        with self.assertRaises(protocol.ProtocolError):
            protocol.verify_office_artifact(SECRET, inherited | {"baseline": {"file_id": ANSWER, "sha256": "c" * 64}}, **arguments)

    def test_native_auth_receipt_stays_out_of_dump_and_is_callback_instance_bound(self):
        try:
            from litellm.proxy._types import UserAPIKeyAuth
        except ImportError:
            self.skipTest("Actual LiteLLM SDK required for native auth serialization")
        native = UserAPIKeyAuth()
        object.__setattr__(native, "_corp_anonymizer_verified", (auth._ANONYMIZER_MARKER,
            {"actor_id": USER, "operations": {}}))
        self.assertIsNone(auth.verified_anonymizer_context(native))
        # Exact native custom-auth handoff in 1.105.1: model_validate the return,
        # then stamp the server-only field. Constructor input is stripped.
        validated = UserAPIKeyAuth.model_validate(native)
        validated.authenticated_by_custom_auth = True
        self.assertEqual(auth.verified_anonymizer_context(validated)["actor_id"], USER)
        self.assertNotIn("_corp_anonymizer_verified", validated.model_dump())

    def test_signed_schema_binds_actual_arguments_and_both_api_representations(self):
        function = {"name": "search_web", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}
        schema = {"type": "function", "function": function}
        descriptor = {"operation": "research_search", "tool_id": "builtin:search_web",
                      "schema_digest": protocol.tool_schema_digest(schema)}
        permission = {"operations": {"search_web": descriptor}, "url_hashes": []}
        token = protocol.encode_call(SECRET, user_id=USER, chat_id=CHAT, answer_id=ANSWER,
            root_chat_id=ROOT_CHAT, root_answer_id=ROOT_ANSWER, model=MODEL, anonymizer=permission)
        claims = protocol.decode_call(token, SECRET, user_id=USER, model=MODEL)
        for actual in (schema, {"type": "function", **function, "strict": False}):
            value = auth._anonymizer_context(claims, {"tools": [actual]},
                validate=protocol.validate_anonymizer_context, digest=protocol.tool_schema_digest)
            self.assertEqual((value["actor_id"], value["root_chat_id"]), (USER, ROOT_CHAT))
            self.assertEqual(value["operations"], permission["operations"])
        altered = copy.deepcopy(schema)
        altered["function"]["parameters"]["properties"]["query"]["type"] = "array"
        for tools in ([altered], [], [schema, schema]):
            with self.assertRaises(Exception):
                auth._anonymizer_context(claims, {"tools": tools},
                    validate=protocol.validate_anonymizer_context, digest=protocol.tool_schema_digest)

    def test_service_actor_is_not_payer_and_only_ocr_has_operation_bypass(self):
        for task in ("title_generation", "query_generation", "document_ocr"):
            args = dict(user_id=USER, payer_id=OTHER, model=MODEL)
            token = (protocol.encode_service_operation(SECRET, file_id=CHAT, **args) if task == "document_ocr"
                     else protocol.encode_service_call(SECRET, chat_id=CHAT, task=task, **args))
            claims = (protocol.decode_service_operation(token, SECRET, user_id=USER, model=MODEL)
                      if task == "document_ocr" else protocol.decode_service_call(token, SECRET,
                          user_id=USER, model=MODEL, task=task))
            value = auth._anonymizer_context(claims, {}, validate=protocol.validate_anonymizer_context,
                                            digest=protocol.tool_schema_digest)
            self.assertEqual(value["actor_id"], USER)
            self.assertNotEqual(value["actor_id"], OTHER)
            self.assertEqual(value["service_operation"], "document_ocr" if task == "document_ocr" else None)
            self.assertEqual(value["root_chat_id"], None if task == "document_ocr" else CHAT)
            self.assertEqual(value["operations"], {})

    def test_getter_rejects_serialized_metadata_and_does_not_expose_mutable_receipt(self):
        forged = SimpleNamespace(authenticated_by_custom_auth=True, metadata={"_corp_anonymizer_verified": {"actor_id": USER}})
        self.assertIsNone(auth.verified_anonymizer_context(forged))
        forged._corp_anonymizer_verified = (object(), {"actor_id": USER})
        self.assertIsNone(auth.verified_anonymizer_context(forged))
        forged._corp_anonymizer_verified = (auth._ANONYMIZER_MARKER, {"actor_id": USER, "operations": {}})
        returned = auth.verified_anonymizer_context(forged)
        returned["operations"]["forged"] = {}
        self.assertEqual(auth.verified_anonymizer_context(forged)["operations"], {})


class NativeRegistryTests(unittest.IsolatedAsyncioTestCase):
    async def test_overflow_keeps_native_fetch_content_then_stops_model_continuation(self):
        async def fetch_url(url):
            return "native"
        tools = ModuleType("open_webui.tools")
        tools.builtin = SimpleNamespace(search_web=lambda: None, fetch_url=fetch_url)
        spec = {"name": "fetch_url", "parameters": {"type": "object"}}
        metadata = {"tools": {"fetch_url": {"tool_id": "builtin:fetch_url", "type": "builtin", "callable": fetch_url, "spec": spec}}}
        request = SimpleNamespace(state=SimpleNamespace(metadata=metadata))
        body = {"messages": [], "tools": [{"type": "function", "function": spec}]}
        content = {"content": "FULL native page text", "links": ["https://example.org/" + str(n) for n in range(513)],
                   "link_discovery_error": "too many links"}
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.tools": tools}), \
                patch.object(issuer, "native_fetch_with_links", AsyncMock(return_value=content)):
            await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
            result = await metadata["tools"]["fetch_url"]["callable"](url="https://example.org/")
            self.assertEqual(json.loads(result)["content"], "FULL native page text")
            with self.assertRaisesRegex(ValueError, "native tool content is retained"):
                await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)

    async def test_raw_apply_cannot_inherit_masked_preview_classification(self):
        spec = {"name": "apply_office_batch", "parameters": {"type": "object"}}
        async def native_apply(**kwargs):
            return {"result_file_id": ANSWER, "result_sha256": "b" * 64}, {}
        native_apply.__module__ = "open_webui.utils.tools"
        metadata = {"tools": {"apply_office_batch": {"tool_id": "server:officecli", "type": "external",
            "callable": native_apply, "spec": spec}}}
        request = SimpleNamespace(state=SimpleNamespace())
        chats = ModuleType("open_webui.models.chats")
        chats.Chats = SimpleNamespace(get_chat_by_id_and_user_id=AsyncMock(
            return_value=SimpleNamespace(chat={"history": {"messages": {}}})))
        source = AsyncMock(return_value=(None, "a" * 64, {"stage": "masked", "format": "docx", "sha256": "a" * 64}))
        classification = AsyncMock()
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.models.chats": chats}), \
                patch.object(issuer, "_office_file", source), patch.object(issuer, "_classify_office_file", classification):
            await issuer._office_permissions({}, metadata, request, SimpleNamespace(id=USER), ROOT_CHAT,
                SECRET, {"apply_office_batch": spec})
            execute = metadata["tools"]["apply_office_batch"]["callable"]
            raw = await execute(file_id=CHAT, commands=[{"command": "raw-set", "path": "/document", "props": {"xml": "raw"}}])
            self.assertNotIn("anonymizer_stage", raw[0])
            classification.assert_not_awaited()
            text = await execute(file_id=CHAT, commands=[{"command": "set", "path": "/body", "props": {"find": "A", "replace": "B"}}])
            self.assertEqual(text[0]["anonymizer_stage"], "masked")
            classification.assert_awaited_once()
            source.return_value = (None, "a" * 64, {"stage": "approved_baseline", "format": "docx", "file_id": CHAT, "sha256": "a" * 64})
            classification.reset_mock()
            inherited = await execute(file_id=CHAT, commands=[{"command": "set", "path": "/body", "props": {"text": "masked entry"}}])
            self.assertEqual(inherited[0]["anonymizer_stage"], "masked_with_approved_baseline")
            self.assertEqual(classification.await_args.kwargs["baseline"], {"file_id": CHAT, "sha256": "a" * 64})
            with self.assertRaises(ValueError):
                await execute(file_id=CHAT, anonymizer_finalize=True, expected_source_sha256="a" * 64,
                    commands=[{"command": "set", "path": "/body", "props": {"find": "A", "replace": "A"}}])

    async def test_actual_masked_office_read_passes_snapshot_to_one_receipt_owner(self):
        spec = {"name": "inspect_office_document", "parameters": {"type": "object"}}
        data = {"file_id": CHAT, "source_sha256": "a" * 64, "officecli_result": {"text": "[[PER:B:AAAAAAAAAAAAA]]"}}
        async def native_read(**kwargs):
            return data, {}
        native_read.__module__ = "open_webui.utils.tools"
        metadata = {"tools": {"inspect_office_document": {"tool_id": "server:officecli", "type": "external",
            "callable": native_read, "spec": spec}}}
        request = SimpleNamespace(state=SimpleNamespace())
        chats = ModuleType("open_webui.models.chats")
        chats.Chats = SimpleNamespace(get_chat_by_id_and_user_id=AsyncMock(
            return_value=SimpleNamespace(chat={"history": {"messages": {}}})))
        classified = AsyncMock(return_value=(None, "a" * 64, {"stage": "masked", "format": "docx", "sha256": "a" * 64}))
        params = {"file_id": CHAT, "command_payload": {"command": "get", "path": "/body"}}
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.models.chats": chats}), \
                patch.object(issuer, "_office_file", classified), \
                patch.object(issuer, "_record_native_execution", AsyncMock()) as checkpoint:
            await issuer._office_permissions({}, metadata, request, SimpleNamespace(id=USER), ROOT_CHAT,
                SECRET, {"inspect_office_document": spec})
            returned = await metadata["tools"]["inspect_office_document"]["callable"](**params)
            checkpoint.assert_awaited_once_with(request, metadata, "inspect_office_document", params, returned,
                "masked_office", file_id=CHAT, source_sha256="a" * 64)

    async def test_user_shaped_tool_text_cannot_authorize_an_original_url(self):
        address = "https://example.org/user-selected"
        hidden = "https://example.org/hidden-personal-data"
        records = {"user": {"role": "user", "content": address},
                   "tool": {"role": "assistant", "content": hidden}}
        chats = ModuleType("open_webui.models.chats")
        chats.Chats = SimpleNamespace(get_chat_by_id_and_user_id=AsyncMock(
            return_value=SimpleNamespace(chat={"history": {"messages": records}})))
        body = {"messages": [{"role": "user", "content": address}, {"role": "user", "content": hidden}]}
        with patch.dict(sys.modules, {"open_webui.models.chats": chats}):
            actual = await issuer.native_user_url_hashes(body, SimpleNamespace(id=USER), ROOT_CHAT)
        self.assertEqual(actual, {hashlib.sha256(address.encode()).hexdigest()})

    async def test_client_return_requires_native_identity_no_chat_and_exact_signed_schema(self):
        metadata = {}
        user = SimpleNamespace(id=USER)
        request = SimpleNamespace(state=SimpleNamespace(metadata=metadata, auth_type="api_key", user=user))
        schema = {"type": "function", "function": {"name": "client_operation", "parameters": {"type": "object"}}}
        config = ModuleType("open_webui.models.config")
        config.Config = SimpleNamespace(get=AsyncMock(return_value=False))
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.models.config": config}):
            permissions = await issuer.native_api_return_permissions({"tools": [schema]}, metadata, request, user)
            token = protocol.encode_api_call(SECRET, user_id=USER, operation_id=CHAT, model=MODEL, anonymizer=permissions)
            claims = protocol.decode_api_call(token, SECRET, user_id=USER, model=MODEL)
            scope = auth._anonymizer_context(claims, {"tools": [schema]}, validate=protocol.validate_anonymizer_context,
                digest=protocol.tool_schema_digest)
            self.assertEqual((scope["category"], scope["actor_id"], scope["root_chat_id"]), ("api", USER, None))
            for field in ("chat_id", "message_id", "session_id"):
                metadata[field] = CHAT
                with self.assertRaises(ValueError):
                    await issuer.native_api_return_permissions({"tools": [schema]}, metadata, request, user)
                del metadata[field]
            callback = AsyncMock()
            self.assertEqual(await issuer.native_api_return_permissions({"tools": [schema]}, metadata, request, user, callback), permissions)
            callback.assert_not_called()
            config.Config.get.return_value = True
            with self.assertRaisesRegex(ValueError, "deferred_dispatch"):
                await issuer.native_api_return_permissions({"tools": [schema]}, metadata, request, user)
            config.Config.get.return_value = False
            request.state.user = SimpleNamespace(id=OTHER)
            with self.assertRaises(ValueError):
                await issuer.native_api_return_permissions({"tools": [schema]}, metadata, request, user)
        claims = {**claims, "root_chat_id": ROOT_CHAT}
        with self.assertRaises(Exception):
            auth._anonymizer_context(claims, {"tools": [schema]}, validate=protocol.validate_anonymizer_context,
                digest=protocol.tool_schema_digest)

    async def test_child_attachment_is_discovered_in_the_next_parent_round(self):
        records = {}
        chats = ModuleType("open_webui.models.chats")
        chats.Chats = SimpleNamespace(get_chat_by_id_and_user_id=AsyncMock(
            side_effect=lambda *args: SimpleNamespace(chat={"history": {"messages": records}})))
        spec = {"name": "apply_office_batch", "parameters": {"type": "object"}}
        async def native_external(**kwargs):
            return {}
        native_external.__module__ = "open_webui.utils.tools"
        tool = {"tool_id": "server:officecli", "type": "external", "callable": native_external, "spec": spec}
        metadata = {"tools": {"apply_office_batch": tool}}
        request = SimpleNamespace(state=SimpleNamespace())
        digest = "a" * 64
        classified = AsyncMock(return_value=(None, digest, {"stage": "masked", "format": "docx", "sha256": digest}))
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.models.chats": chats}), \
                patch.object(issuer, "_office_file", classified):
            first = await issuer._office_permissions({}, metadata, request, SimpleNamespace(id=USER), ROOT_CHAT,
                SECRET, {"apply_office_batch": spec})
            self.assertEqual(first["apply_office_batch"]["files"], {})
            records["child"] = {"role": "assistant", "files": [{"id": CHAT}]}
            second = await issuer._office_permissions({}, metadata, request, SimpleNamespace(id=USER), ROOT_CHAT,
                SECRET, {"apply_office_batch": spec})
            self.assertEqual(second["apply_office_batch"]["files"], {CHAT: digest})
            classified.assert_awaited_once_with(CHAT, SimpleNamespace(id=USER), ROOT_CHAT, SECRET)

    async def test_corporate_delegation_is_the_actual_cached_bound_method(self):
        class ToolOwner:
            async def run_sub_agent(self, prompt):
                return "worker"
            async def run_parallel_sub_agents(self, tasks):
                return "workers"
        owner, other = ToolOwner(), ToolOwner()
        tools = ModuleType("open_webui.tools")
        tools.builtin = SimpleNamespace(search_web=lambda: None, fetch_url=lambda: None)
        plugin = ModuleType("open_webui.utils.plugin")
        plugin.get_tools_cache = lambda request: {"corporate_document_delegation": owner}
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.tools": tools,
                                      "open_webui.utils.plugin": plugin}):
            for name in ("run_sub_agent", "run_parallel_sub_agents"):
                spec = {"name": name, "parameters": {"type": "object", "properties": {"prompt": {"type": "string"}}}}
                tool = {"tool_id": "corporate_document_delegation", "callable": getattr(other, name), "spec": spec}
                metadata = {"tools": {name: tool}}
                request = SimpleNamespace(state=SimpleNamespace(metadata=metadata))
                body = {"messages": [], "tools": [{"type": "function", "function": spec}]}
                rejected = await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
                self.assertEqual(rejected["operations"], {})
                async def native_guard():
                    return "guarded"
                native_guard._office_guard_original = getattr(owner, name)
                tool["callable"] = native_guard
                accepted = await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
                self.assertEqual(accepted["operations"][name]["operation"], "delegate")

    async def test_office_classification_checks_actual_file_bytes_and_native_owner(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "masked.docx"
            path.write_bytes(b"actual masked source bytes")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            binding = protocol.office_artifact_binding(SECRET, actor_id=USER, root_chat_id=ROOT_CHAT,
                file_id=CHAT, sha256=digest, format="docx", stage="masked")
            record = SimpleNamespace(user_id=USER, path=str(path), meta={"owui_anonymizer_office": binding})
            files = ModuleType("open_webui.models.files")
            files.Files = SimpleNamespace(get_file_by_id=AsyncMock(return_value=record))
            storage = ModuleType("open_webui.storage.provider")
            storage.Storage = SimpleNamespace(get_file=lambda source: source)
            with patch.dict(sys.modules, {"employee_budget_provenance": protocol,
                    "open_webui.models.files": files, "open_webui.storage.provider": storage}):
                _, actual, classified = await issuer._office_file(CHAT, SimpleNamespace(id=USER), ROOT_CHAT, SECRET)
                self.assertEqual((actual, classified["stage"]), (digest, "masked"))
                path.write_bytes(b"changed actual source bytes")
                with self.assertRaises(protocol.ProtocolError):
                    await issuer._office_file(CHAT, SimpleNamespace(id=USER), ROOT_CHAT, SECRET)
                record.meta["owui_anonymizer_office"] = {**binding, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                with self.assertRaises(protocol.ProtocolError):
                    await issuer._office_file(CHAT, SimpleNamespace(id=USER), ROOT_CHAT, SECRET)

    async def test_shadowed_name_is_not_builtin_and_only_structured_search_urls_are_admitted(self):
        address = "https://example.org/company/Иванов?source=search"
        async def search_web(query, count=None):
            return json.dumps([{"link": address, "snippet": "https://untrusted.example/model-url"}])
        async def fetch_url(url):
            return "page"
        async def shadow(query):
            return "custom tool"
        builtin = SimpleNamespace(search_web=search_web, fetch_url=fetch_url)
        parent = ModuleType("open_webui.tools")
        parent.builtin = builtin
        metadata = {"tools": {}}
        request = SimpleNamespace(state=SimpleNamespace(metadata=metadata))
        schema = {"name": "search_web", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}
        body = {"messages": [{"role": "user", "content": "Find a company"}],
                "tools": [{"type": "function", "function": schema}]}
        tool = {"tool_id": "builtin:search_web", "type": "builtin", "callable": search_web, "spec": schema}
        metadata["tools"]["search_web"] = tool
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.tools": parent}):
            admitted = await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
            self.assertEqual(admitted["operations"]["search_web"]["operation"], "research_search")
            self.assertEqual(admitted["url_hashes"], [])
            await tool["callable"](query="person")
            next_round = await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
            self.assertEqual(next_round["url_hashes"], [hashlib.sha256(address.encode()).hexdigest()])
            tool["callable"] = shadow
            rejected = await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
            self.assertEqual(rejected["operations"], {})

    async def test_prepared_user_role_does_not_turn_tool_preview_into_original_image(self):
        original = "data:image/png;base64,USER"
        office = "data:image/png;base64,OFFICE"
        records = {"user": {"role": "user", "content": "Inspect", "files": [{"type": "image", "url": original}]},
                   "tool": {"role": "assistant", "files": [{"type": "image", "url": office}]}}
        chats = ModuleType("open_webui.models.chats")
        chats.Chats = SimpleNamespace(get_chat_by_id_and_user_id=AsyncMock(
            return_value=SimpleNamespace(chat={"history": {"messages": records}})))
        middleware = ModuleType("open_webui.utils.middleware")
        middleware.convert_url_images_to_base64 = AsyncMock(side_effect=lambda body, **_: body)
        request = SimpleNamespace(state=SimpleNamespace())
        body = {"messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": original}},
                    {"type": "image_url", "image_url": {"url": office}}]}]}
        with patch.dict(sys.modules, {"open_webui.models.chats": chats, "open_webui.utils.middleware": middleware}):
            actual = await issuer.native_user_image_hashes(body, request, SimpleNamespace(id=USER), CHAT)
        self.assertEqual(actual, [hashlib.sha256(original.encode()).hexdigest()])


if __name__ == "__main__":
    unittest.main()
