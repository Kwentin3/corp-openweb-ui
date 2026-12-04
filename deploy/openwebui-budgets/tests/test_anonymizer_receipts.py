"""One receipt codec, real native storage body and fresh-HTTP source admission.

The selected installed ChatTable method executes unchanged. SQL sessions/rows
are fixture leaves; these tests do not claim an actual database or model E2E.
"""

import ast
import asyncio
from contextlib import asynccontextmanager
from copy import deepcopy
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import unittest
from unittest.mock import AsyncMock, patch

from test_provenance import protocol, auth, SECRET, USER, OTHER, CHAT, ANSWER, ROOT_CHAT, ROOT_ANSWER, MODEL
from test_anonymizer_context import issuer


HERE = Path(__file__).parents[1]
MARKER = "[[PER:B:AAAAAAAAAAAAA]]"


def grammar_owner():
    path = HERE.parent / "litellm-anonymizer/anonymizer_context.py"
    spec = spec_from_file_location("anonymizer_context", path)
    module = module_from_spec(spec)
    sys.modules["anonymizer_context"] = module
    spec.loader.exec_module(module)
    return module


def receipt_payload():
    return {"schema": 1, "actor_id": USER, "root_chat_id": CHAT, "context_id": CHAT,
        "producer": {"call_id": ROOT_ANSWER, "model": MODEL, "chat_id": CHAT, "message_id": ANSWER},
        "inventory": [], "url_hashes": [], "protocol_calls": {}, "executions": {}}


class ReceiptCodecTests(unittest.TestCase):
    def setUp(self):
        self.modules = patch.dict(sys.modules)
        self.modules.start()
        self.addCleanup(self.modules.stop)
        grammar_owner()

    def test_receipt_is_bound_to_actor_root_producer_and_has_no_original_map(self):
        payload = receipt_payload()
        payload["inventory"] = [MARKER, MARKER[:-2] + "|datv]]"]
        signed = protocol.sign_anonymizer_receipt(SECRET, payload)
        self.assertEqual(protocol.verify_anonymizer_receipt(SECRET, signed, actor_id=USER, root_chat_id=CHAT), signed)
        for changes in ({"actor_id": OTHER}, {"root_chat_id": ROOT_CHAT}, {"inventory": []}):
            with self.assertRaises(protocol.ProtocolError):
                protocol.verify_anonymizer_receipt(SECRET, {**signed, **changes}, actor_id=USER, root_chat_id=CHAT)
        self.assertNotIn("original", json.dumps(signed))
        with self.assertRaises(protocol.ProtocolError):
            protocol.sign_anonymizer_receipt(SECRET, {**payload, "inventory": ["forged marker"]})

    def test_same_producer_merge_preserves_inventory_and_immutable_execution_evidence(self):
        first = receipt_payload()
        first["inventory"] = [MARKER]
        second = receipt_payload()
        second["executions"] = {ROOT_CHAT: {"name": "inspect_office_document", "kind": "masked_office",
            "arguments_sha256": protocol.execution_arguments_digest({"file_id": CHAT}), "text_sha256": "a" * 64,
            "file_id": CHAT, "source_sha256": "b" * 64}}
        merged = protocol.merge_anonymizer_receipts(SECRET,
            protocol.sign_anonymizer_receipt(SECRET, first), protocol.sign_anonymizer_receipt(SECRET, second))
        self.assertEqual(merged["inventory"], [MARKER])
        self.assertEqual(merged["executions"], second["executions"])
        second["executions"][ROOT_CHAT]["source_sha256"] = "c" * 64
        with self.assertRaises(protocol.ProtocolError):
            protocol.merge_anonymizer_receipts(SECRET, merged, protocol.sign_anonymizer_receipt(SECRET, second))
        self.assertEqual(protocol.execution_arguments_digest({"a": "Пример", "b": 1}),
                         protocol.execution_arguments_digest(json.loads('{"b":1,"a":"\\u041fример"}')))

    def test_service_receipt_has_real_task_scope_and_preserves_strict_personal_identity(self):
        payload = receipt_payload()
        payload["producer"] = {**payload["producer"], "message_id": None, "service_task": "query_generation"}
        signed = protocol.sign_anonymizer_receipt(SECRET, payload)
        self.assertEqual(protocol.verify_anonymizer_receipt(SECRET, signed, actor_id=USER, root_chat_id=CHAT), signed)
        invalid = [
            {**payload, "producer": {key: value for key, value in payload["producer"].items() if key != "service_task"}},
            {**payload, "producer": {**payload["producer"], "message_id": ANSWER}},
            {**payload, "producer": {**payload["producer"], "service_task": "document_ocr"}},
            {**payload, "context_id": ROOT_CHAT},
            {**payload, "producer": {**payload["producer"], "chat_id": ROOT_CHAT}},
            {**payload, "protocol_calls": {"unexpected": {"name": "execute", "arguments_sha256": "a" * 64}}},
        ]
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(protocol.ProtocolError):
                protocol.sign_anonymizer_receipt(SECRET, value)

    def test_public_auth_service_signer_uses_actor_not_service_payer(self):
        token = protocol.encode_service_call(SECRET, user_id=USER, payer_id=OTHER, chat_id=CHAT,
            model=MODEL, task="title_generation", anonymizer={"operations": {}, "url_hashes": [], "continuity": "new"})
        claims = protocol.decode_service_call(token, SECRET, user_id=USER, model=MODEL, task="title_generation")
        scope = auth._anonymizer_context(claims, {}, validate=protocol.validate_anonymizer_context,
            digest=protocol.tool_schema_digest)
        principal = SimpleNamespace(authenticated_by_custom_auth=True)
        principal._corp_anonymizer_verified = (auth._ANONYMIZER_MARKER, scope)
        loader = ModuleType("litellm.proxy.types_utils.utils")
        loader.get_instance_fn = lambda name, **kwargs: getattr(protocol, name.split(".")[-1])
        with patch.dict(sys.modules, {"litellm.proxy.types_utils.utils": loader}), \
                patch.dict(auth.os.environ, {"OWUI_BUDGET_GATEWAY_SECRET": SECRET}):
            signed = auth.gateway_auth.anonymizer_receipt_signer(principal, inventory=[MARKER])
        self.assertEqual(signed["actor_id"], USER)
        self.assertEqual(signed["producer"], {"call_id": claims["jti"], "chat_id": CHAT, "model": MODEL,
            "message_id": None, "service_task": "title_generation"})
        self.assertEqual(claims["payer_id"], OTHER)

    def test_service_off_cannot_gain_receipt_from_client_continuity_metadata(self):
        loader = ModuleType("litellm.proxy.types_utils.utils")
        loader.get_instance_fn = lambda name, **kwargs: getattr(protocol, name.split(".")[-1])
        for permissions in (None, {"operations": {}, "url_hashes": []}):
            token = protocol.encode_service_call(SECRET, user_id=USER, payer_id=OTHER, chat_id=CHAT,
                model=MODEL, task="title_generation", anonymizer=permissions)
            claims = protocol.decode_service_call(token, SECRET, user_id=USER, model=MODEL, task="title_generation")
            scope = auth._anonymizer_context(claims, {"metadata": {"continuity": "new"},
                "litellm_metadata": {"anonymizer": {"continuity": "existing"}}},
                validate=protocol.validate_anonymizer_context, digest=protocol.tool_schema_digest)
            self.assertEqual(scope["service_task"], "title_generation")
            principal = SimpleNamespace(authenticated_by_custom_auth=True)
            principal._corp_anonymizer_verified = (auth._ANONYMIZER_MARKER, scope)
            with patch.dict(sys.modules, {"litellm.proxy.types_utils.utils": loader}):
                self.assertIsNone(auth.gateway_auth.anonymizer_receipt_signer(principal, inventory=[]))

    def test_public_auth_signer_uses_private_scope_and_cannot_mint_executor_proofs(self):
        source = receipt_payload()
        scope = {"actor_id": USER, "root_chat_id": CHAT, "context_id": CHAT, "call_id": ROOT_ANSWER,
                 "model": MODEL, "chat_id": CHAT, "message_id": ANSWER, "url_hashes": []}
        principal = SimpleNamespace(authenticated_by_custom_auth=True)
        principal._corp_anonymizer_verified = (auth._ANONYMIZER_MARKER, scope)
        loader = ModuleType("litellm.proxy.types_utils.utils")
        loader.get_instance_fn = lambda name, **kwargs: getattr(protocol, name.split(".")[-1])
        with patch.dict(sys.modules, {"litellm.proxy.types_utils.utils": loader}), \
                patch.dict(auth.os.environ, {"OWUI_BUDGET_GATEWAY_SECRET": SECRET}):
            signed = auth.gateway_auth.anonymizer_receipt_signer(principal, inventory=[MARKER])
            self.assertEqual(signed["producer"], source["producer"])
            self.assertEqual(signed["executions"], {})
            self.assertEqual(auth.gateway_auth.anonymizer_receipt_verifier(principal, signed), signed)
            self.assertIsNone(auth.gateway_auth.anonymizer_receipt_signer(
                SimpleNamespace(authenticated_by_custom_auth=True, metadata=scope), inventory=[MARKER]))


class NativeApiReceiptTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.modules = patch.dict(sys.modules, {"employee_budget_provenance": protocol})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        grammar_owner()
        self.user = SimpleNamespace(id=USER, role="user")
        self.metadata = {"user_id": USER}
        self.request = SimpleNamespace(state=SimpleNamespace(metadata=self.metadata, auth_type="api_key", user=self.user))
        token = protocol.encode_api_call(SECRET, user_id=USER, operation_id=CHAT, model=MODEL,
            anonymizer={"operations": {}, "url_hashes": [], "continuity": "new"})
        self.claims = protocol.decode_api_call(token, SECRET, user_id=USER, model=MODEL)
        issuer.bind_native_anonymizer_producer(self.request, self.metadata, self.claims, SECRET, self.user)
        self.payload = deepcopy(self.request.state._corp_anonymizer_native_producers[id(self.metadata)]["receipt"])

    async def test_api_exact_binding_strips_carrier_without_importing_native_storage(self):
        # No open_webui.models.chats module is installed by this test.
        scope = auth._anonymizer_context(self.claims, {}, validate=protocol.validate_anonymizer_context,
            digest=protocol.tool_schema_digest)
        principal = SimpleNamespace(authenticated_by_custom_auth=True,
            _corp_anonymizer_verified=(auth._ANONYMIZER_MARKER, scope))
        loader = ModuleType("litellm.proxy.types_utils.utils")
        loader.get_instance_fn = lambda name, **kwargs: getattr(protocol, name.split(".")[-1])
        with patch.dict(sys.modules, {"litellm.proxy.types_utils.utils": loader}), \
                patch.dict(auth.os.environ, {"OWUI_BUDGET_GATEWAY_SECRET": SECRET}):
            signed = auth.gateway_auth.anonymizer_receipt_signer(principal, inventory=[MARKER],
                protocol_calls={"call-1": {"name": "client_tool", "arguments_sha256": "a" * 64}})
            self.assertEqual(auth.gateway_auth.anonymizer_receipt_verifier(principal, signed), signed)
            foreign = {key: deepcopy(value) for key, value in signed.items() if key != "signature"}
            foreign["context_id"] = foreign["producer"]["operation_id"] = ROOT_CHAT
            from fastapi import HTTPException
            with self.assertRaises(HTTPException):
                auth.gateway_auth.anonymizer_receipt_verifier(principal, protocol.sign_anonymizer_receipt(SECRET, foreign))
        self.assertEqual(signed["context_id"], CHAT)
        self.assertIsNone(signed["root_chat_id"])
        self.assertEqual(signed["producer"], self.payload["producer"])
        event = {"choices": [{"delta": {"content": "accepted"}}],
            "provider_specific_fields": {"corporate_anonymizer_receipt": signed, "other": "keep"}}
        admitted = await issuer.accept_native_anonymizer_receipt(event, self.metadata, self.request, required=True)
        self.assertEqual(admitted["provider_specific_fields"], {"other": "keep"})
        self.assertEqual(admitted["choices"][0]["delta"]["content"], "accepted")
        await issuer.accept_native_anonymizer_receipt({"choices": [{"delta": {"content": "next"}}]},
            self.metadata, self.request, required=True)

    async def test_changed_gateway_emitter_selects_verified_api_and_copies_only_served_event(self):
        # Execute the changed class and existing emitter bodies, without importing
        # an unavailable LiteLLM runtime or replacing their selection/signing logic.
        source = HERE.parent / "litellm-anonymizer/guardrail.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        nodes = [node for node in tree.body if getattr(node, "name", None) in {"_get", "_set", "_RequestState"}]
        owner = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "CorporateAnonymizer")
        nodes.append(next(node for node in owner.body if getattr(node, "name", None) == "_attach_receipt"))
        grammar = grammar_owner()
        namespace = {"copy": SimpleNamespace(deepcopy=deepcopy), "ContextUnavailable": grammar.ContextUnavailable}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), namespace)
        scope = auth._anonymizer_context(self.claims, {}, validate=protocol.validate_anonymizer_context,
            digest=protocol.tool_schema_digest)
        principal = SimpleNamespace(authenticated_by_custom_auth=True,
            _corp_anonymizer_verified=(auth._ANONYMIZER_MARKER, scope))
        session = grammar.Session(SECRET.encode(), USER, CHAT)
        marker = session.token("Synthetic private value", "PERSON")
        state = namespace["_RequestState"](session, scope, None, object(), auth_owner=auth.gateway_auth, auth=principal)
        self.assertTrue(state.saved_receipt)
        raw = {"choices": [{"delta": {"content": marker}}]}
        loader = ModuleType("litellm.proxy.types_utils.utils")
        loader.get_instance_fn = lambda name, **kwargs: getattr(protocol, name.split(".")[-1])
        with patch.dict(sys.modules, {"litellm.proxy.types_utils.utils": loader}), \
                patch.dict(auth.os.environ, {"OWUI_BUDGET_GATEWAY_SECRET": SECRET}):
            served = namespace["_attach_receipt"](raw, state)
        self.assertIsNot(served, raw)
        self.assertNotIn("provider_specific_fields", raw)
        admitted = await issuer.accept_native_anonymizer_receipt(served, self.metadata, self.request, required=True)
        self.assertNotIn("corporate_anonymizer_receipt", admitted["provider_specific_fields"])
        for changes in ({"continuity": None}, {"operation_id": ROOT_CHAT}, {"chat_id": CHAT}):
            unqualified = namespace["_RequestState"](session, {**scope, **changes}, None, object())
            self.assertFalse(unqualified.saved_receipt)

    async def test_api_opaque_input_rejection_uses_existing_typed_walk_and_never_rewrites_payload(self):
        source = HERE.parent / "litellm-anonymizer/guardrail.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        owner = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "CorporateAnonymizer")
        methods = [node for node in owner.body if getattr(node, "name", None) in {"_strings", "_extra_strings"}]
        walk = ast.ClassDef(name="CorporateAnonymizer", bases=[], keywords=[], body=methods, decorator_list=[])
        helpers = [node for node in tree.body if getattr(node, "name", None) == "_get"]
        grammar = grammar_owner()
        namespace = {"ContextUnavailable": grammar.ContextUnavailable}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[*helpers, walk], type_ignores=[])), str(source), "exec"), namespace)
        native = namespace["CorporateAnonymizer"]()
        cases = [
            {"input": [{"type": "reasoning", "encrypted_content": "opaque-exact-bytes"}]},
            {"messages": [{"role": "assistant", "reasoning_items": [{"type": "reasoning", "encrypted_content": "opaque-exact-bytes"}]}]},
            {"messages": [{"role": "assistant", "thinking_blocks": [{"type": "thinking", "thinking": "keep", "signature": "opaque-exact-bytes"}]}]},
            {"messages": [{"role": "assistant", "provider_specific_fields": {"server_side_tool_invocations": [{"args": {}, "thought_signature": "opaque-exact-bytes"}]}}]},
        ]
        for value in cases:
            before = deepcopy(value)
            with self.subTest(value=value), self.assertRaises(grammar.ContextUnavailable):
                native._extra_strings(value, [], reject_opaque=True)
            self.assertEqual(value, before)
            native._extra_strings(value, [])  # Other/native output paths preserve opaque fields.
            self.assertEqual(value, before)
        ordinary = {"input": [{"type": "message", "signature": "ordinary data", "content": []}],
            "metadata": {"signature": "ordinary JSON"},
            "messages": [{"role": "user", "content": '{"signature":"ordinary JSON"}'}]}
        before = deepcopy(ordinary)
        native._extra_strings(ordinary, [], reject_opaque=True)
        self.assertEqual(ordinary, before)

    async def test_api_rejects_signed_foreign_actor_operation_call_model_and_forged_signature(self):
        variants = []
        for field, value in (("actor_id", OTHER), ("context_id", ROOT_CHAT)):
            payload = deepcopy(self.payload)
            payload[field] = value
            if field == "context_id":
                payload["producer"]["operation_id"] = value
            variants.append(protocol.sign_anonymizer_receipt(SECRET, payload))
        for field, value in (("call_id", ROOT_ANSWER), ("model", "other-model")):
            payload = deepcopy(self.payload)
            payload["producer"][field] = value
            variants.append(protocol.sign_anonymizer_receipt(SECRET, payload))
        variants.append({**protocol.sign_anonymizer_receipt(SECRET, self.payload), "signature": "0" * 64})
        for signed in variants:
            with self.subTest(producer=signed["producer"]), self.assertRaises(ValueError):
                await issuer.accept_native_anonymizer_receipt({"choices": [{"message": {"content": "withheld"}}],
                    "provider_specific_fields": {"corporate_anonymizer_receipt": signed}},
                    self.metadata, self.request, required=True)
        with self.assertRaisesRegex(ValueError, "anonymizer_response_receipt_required"):
            await issuer.accept_native_anonymizer_receipt({"choices": []}, self.metadata, self.request, required=True)

    async def test_api_cannot_claim_history_or_executor_evidence_and_off_cannot_sign(self):
        for changes in ({"root_chat_id": CHAT}, {"context_id": ROOT_CHAT},
                {"producer": {**self.payload["producer"], "chat_id": CHAT}},
                {"executions": {ROOT_CHAT: {"kind": "masked_office"}}}):
            with self.subTest(changes=changes), self.assertRaises(protocol.ProtocolError):
                protocol.sign_anonymizer_receipt(SECRET, {**self.payload, **changes})
        loader = ModuleType("litellm.proxy.types_utils.utils")
        loader.get_instance_fn = lambda name, **kwargs: getattr(protocol, name.split(".")[-1])
        for permissions in (None, {"operations": {}, "url_hashes": []}):
            claims = {key: value for key, value in self.claims.items() if key != "anonymizer"}
            if permissions is not None:
                claims["anonymizer"] = permissions
            scope = auth._anonymizer_context(claims, {"metadata": {"continuity": "new"}},
                validate=protocol.validate_anonymizer_context, digest=protocol.tool_schema_digest)
            principal = SimpleNamespace(authenticated_by_custom_auth=True,
                _corp_anonymizer_verified=(auth._ANONYMIZER_MARKER, scope))
            with patch.dict(sys.modules, {"litellm.proxy.types_utils.utils": loader}):
                self.assertIsNone(auth.gateway_auth.anonymizer_receipt_signer(principal, inventory=[]))



class NativeStorageTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.modules = patch.dict(sys.modules)
        self.modules.start()
        self.addCleanup(self.modules.stop)
        grammar_owner()
        root = Path(os.environ.get("GOAL584_NATIVE_SOURCE_ROOT", str(HERE.parents[1] / "local/goal584/cost-display/open-webui/backend/open_webui")))
        source = root / "models/chats.py"
        if not source.is_file():
            self.skipTest("Exact native models/chats.py source required for the storage-method proof")
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),
            "b784d932eb521cc0d20f1ce753285d4f7951e32232578feccbb07d4e86305faa")
        table = next(node for node in ast.parse(source.read_text(encoding="utf-8")).body
                     if isinstance(node, ast.ClassDef) and node.name == "ChatTable")
        native = next(node for node in table.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "edit_message_output")
        records = {(CHAT, ANSWER): {"id": ANSWER, "role": "assistant", "user_id": USER, "meta": {"voice": "keep"}, "output": []}}
        normalized = {}
        chat = SimpleNamespace(user_id=USER, chat={"history": {"messages": {ANSWER: deepcopy(records[(CHAT, ANSWER)])}}})
        async def write(mid, cid, uid, value, **kwargs):
            normalized[(cid, mid)] = deepcopy(value)
        namespace = {"asynccontextmanager": asynccontextmanager, "deepcopy": deepcopy, "ChatMessage": object,
            "ChatMessages": SimpleNamespace(upsert_message=write), "flag_modified": lambda *args: None}
        exec(compile(ast.Module(body=[native], type_ignores=[]), str(source), "exec"), namespace)
        class Store:
            @asynccontextmanager
            async def _chat_transaction(self, cid):
                self.assert_chat(cid)
                yield SimpleNamespace(get=AsyncMock(return_value=None)), chat
            def assert_chat(self, cid):
                if cid != CHAT:
                    raise AssertionError("Unexpected native chat")
            def _clean_null_bytes(self, value):
                return value
            async def get_chat_by_id_and_user_id(self, cid, uid):
                return chat if cid == CHAT and uid == USER else None
            async def get_message_by_id_and_message_id(self, cid, mid):
                return deepcopy(normalized.get((cid, mid), chat.chat["history"]["messages"].get(mid)))
            async def get_messages_map_by_chat_id(self, cid):
                self.assert_chat(cid)
                return {mid: deepcopy(value) for (stored_chat, mid), value in normalized.items() if stored_chat == cid}
        Store.edit_message_output = namespace["edit_message_output"]
        self.store, self.chat, self.normalized = Store(), chat, normalized
        native_chats = ModuleType("open_webui.models.chats")
        native_chats.Chats = self.store
        sys.modules.update({"employee_budget_provenance": protocol, "open_webui.models.chats": native_chats})
        self.user = SimpleNamespace(id=USER, role="user")
        self.metadata = {}
        self.request = SimpleNamespace(state=SimpleNamespace(metadata=self.metadata))
        token = protocol.encode_call(SECRET, user_id=USER, chat_id=CHAT, answer_id=ANSWER,
            root_chat_id=CHAT, root_answer_id=ANSWER, model=MODEL)
        claims = protocol.decode_call(token, SECRET, user_id=USER, model=MODEL)
        issuer.bind_native_anonymizer_producer(self.request, self.metadata, claims, SECRET, self.user)

    async def test_service_acceptance_cannot_enter_personal_message_history(self):
        payload = receipt_payload()
        payload["producer"] = {**payload["producer"], "message_id": None, "service_task": "title_generation"}
        signed = protocol.sign_anonymizer_receipt(SECRET, payload)
        with self.assertRaisesRegex(ValueError, "anonymizer_receipt_producer"):
            await issuer.persist_native_anonymizer_receipt(self.request, self.metadata, signed)
        self.assertEqual(self.normalized, {})
        self.assertNotIn(issuer.RECEIPT_META_KEY, self.chat.chat["history"]["messages"][ANSWER]["meta"])

    async def test_source_checkpoint_survives_cancel_and_a_fresh_http_request(self):
        params = {"file_id": ROOT_CHAT, "command_payload": {"command": "get", "path": "/body"}}
        office = {"file_id": ROOT_CHAT, "source_sha256": "a" * 64, "officecli_result": {"text": MARKER}}
        office_text = json.dumps(office, indent=2, ensure_ascii=False)
        url = "https://example.org/company"
        url_hash = hashlib.sha256(url.encode()).hexdigest()
        search_text = json.dumps([{"link": url}])
        async def checkpoint_then_cancel():
            await issuer._record_native_execution(self.request, self.metadata, "inspect_office_document", params,
                office, "masked_office", file_id=ROOT_CHAT, source_sha256="a" * 64)
            await issuer._record_native_execution(self.request, self.metadata, "search_web", {"query": "example"},
                search_text, "research_search", urls={url_hash})
            raise asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await checkpoint_then_cancel()
        saved = self.normalized[(CHAT, ANSWER)]["meta"][issuer.RECEIPT_META_KEY]
        self.assertEqual(len(saved), 1)
        self.assertEqual(len(saved[0]["executions"]), 2)
        self.assertEqual(self.chat.chat["history"]["messages"][ANSWER]["meta"][issuer.RECEIPT_META_KEY], saved)
        self.assertEqual(self.normalized[(CHAT, ANSWER)]["meta"]["voice"], "keep")
        # Source evidence has committed before the caller can cancel or the
        # native loop appends its tool outputs. No slot is trusted prematurely.
        fresh = SimpleNamespace(state=SimpleNamespace())
        empty = await issuer.native_history_context({"messages": []}, fresh, self.user, CHAT, SECRET)
        self.assertEqual(empty["url_hashes"], set())
        outputs = []
        body = {"messages": []}
        for call_id, name, args, text in (("office-call", "inspect_office_document", params, office_text),
                                         ("search-call", "search_web", {"query": "example"}, search_text)):
            outputs.extend([{"type": "function_call", "call_id": call_id, "name": name, "arguments": json.dumps(args)},
                            {"type": "function_call_output", "call_id": call_id, "status": "completed",
                             "output": [{"type": "input_text", "text": text}]}])
            body["messages"].extend([{"role": "assistant", "tool_calls": [{"id": call_id, "function": {"name": name, "arguments": json.dumps(args)}}]},
                                     {"role": "tool", "tool_call_id": call_id, "content": text}])
        self.normalized[(CHAT, ANSWER)]["output"] = outputs
        classified = AsyncMock(return_value=(None, "a" * 64, {"stage": "masked"}))
        with patch.object(issuer, "_office_file", classified):
            resumed = await issuer.native_history_context(body, fresh, self.user, CHAT, SECRET)
            self.assertEqual(resumed["url_hashes"], {url_hash})
            self.assertEqual(resumed["trusted_inputs"]["office-call"]["file_id"], ROOT_CHAT)
            body["messages"][1]["content"] += "mutated"
            rejected = await issuer.native_history_context(body, fresh, self.user, CHAT, SECRET)
            self.assertEqual(rejected["trusted_inputs"], {})
            self.assertEqual(rejected["continuity"], "existing")
            body["messages"][1]["content"] = office_text
            body["messages"][0]["tool_calls"][0]["function"]["name"] = "fetch_url"
            foreign = await issuer.native_history_context(body, fresh, self.user, CHAT, SECRET)
            self.assertEqual(foreign["trusted_inputs"], {})
            body["messages"][0]["tool_calls"][0]["function"]["name"] = "inspect_office_document"
            classified.return_value = (None, "b" * 64, {"stage": "masked"})
            changed = await issuer.native_history_context(body, fresh, self.user, CHAT, SECRET)
            self.assertEqual(changed["trusted_inputs"], {})


class NativeBaselineTests(unittest.IsolatedAsyncioTestCase):
    async def test_approved_static_file_keeps_native_acl_exact_bytes_and_media_binding(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "approved.docx"
            media = {"word/media/one.png": b"synthetic raster one", "word/media/two.png": b"synthetic raster two"}
            with ZipFile(source, "w") as archive:
                archive.writestr("word/document.xml", "<document><t>Approved static text</t></document>")
                for name, raw in media.items():
                    archive.writestr(name, raw)
            original = source.read_bytes()
            digest = hashlib.sha256(original).hexdigest()
            hashes = {name: hashlib.sha256(raw).hexdigest() for name, raw in media.items()}
            record = SimpleNamespace(id=ROOT_CHAT, user_id=USER, path=str(source), meta={"keep": "existing"})
            async def update(file_id, values):
                self.assertEqual(file_id, ROOT_CHAT)
                record.meta.update(values)
                return record
            files = ModuleType("open_webui.models.files")
            files.Files = SimpleNamespace(get_file_by_id=AsyncMock(return_value=record),
                update_file_metadata_by_id=AsyncMock(side_effect=update))
            storage = ModuleType("open_webui.storage.provider")
            storage.Storage = SimpleNamespace(get_file=lambda path: path)
            access = ModuleType("open_webui.utils.access_control.files")
            access.has_access_to_file = AsyncMock(return_value=True)
            with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.models.files": files,
                    "open_webui.storage.provider": storage, "open_webui.utils.access_control.files": access}):
                approved = await issuer.approve_native_office_baseline(ROOT_CHAT, digest, hashes,
                    SimpleNamespace(id=USER, role="admin"), SECRET)
                self.assertEqual(source.read_bytes(), original)
                self.assertEqual(record.meta["keep"], "existing")
                self.assertEqual(approved["stage"], "approved_baseline")
                other = SimpleNamespace(id=OTHER, role="user")
                _, actual, classification = await issuer._office_file(ROOT_CHAT, other, CHAT, SECRET)
                self.assertEqual((actual, classification["stage"]), (digest, "approved_baseline"))
                access.has_access_to_file.assert_awaited_once_with(ROOT_CHAT, "read", other)
                access.has_access_to_file.return_value = False
                with self.assertRaises(ValueError):
                    await issuer._office_file(ROOT_CHAT, other, CHAT, SECRET)
                access.has_access_to_file.return_value = True
                source.write_bytes(original + b"changed")
                with self.assertRaises(protocol.ProtocolError):
                    await issuer._office_file(ROOT_CHAT, other, CHAT, SECRET)
                with self.assertRaises(ValueError):
                    await issuer.approve_native_office_baseline(ROOT_CHAT, digest, hashes, other, SECRET)
