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
from test_anonymizer_context import issuer, native_builtin_modules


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

    def test_original_receipt_cannot_claim_protected_checkpoint_or_merge_with_protected_receipt(self):
        raw = {**receipt_payload(), "text_mode": "original"}
        signed = protocol.sign_anonymizer_receipt(SECRET, raw)
        self.assertEqual(protocol.verify_anonymizer_receipt(SECRET, signed, actor_id=USER, root_chat_id=CHAT), signed)
        self.assertEqual(protocol.merge_anonymizer_receipts(SECRET, signed, signed), signed)
        for fields in ({"checkpoint_sha256": "a" * 64}, {"inventory": [MARKER]}, {"text_mode": "protected"}):
            with self.subTest(fields=fields), self.assertRaises(protocol.ProtocolError):
                protocol.sign_anonymizer_receipt(SECRET, {**raw, **fields})
        for value in (receipt_payload(), {**signed, "text_mode": None}):
            with self.assertRaises(protocol.ProtocolError):
                other = protocol.sign_anonymizer_receipt(SECRET, value) if "signature" not in value else value
                protocol.merge_anonymizer_receipts(SECRET, signed, other)

    def checkpoint_packet(self):
        session = grammar_owner().Session(b"synthetic-mapping-secret-at-least-32-bytes", USER, CHAT)
        marker = session.token('ООО "Ромашка"', "ORG")
        payload = receipt_payload()
        token = session.checkpoint(payload["producer"])
        payload.update(inventory=[marker], checkpoint_sha256=protocol.anonymizer_checkpoint_digest(token))
        return {"receipt": protocol.sign_anonymizer_receipt(SECRET, payload), "checkpoint": token}

    def test_checkpoint_is_opaque_and_only_digest_enters_receipt_and_call_token(self):
        packet = self.checkpoint_packet()
        digest = protocol.anonymizer_checkpoint_bundle_digest([packet])
        token = protocol.encode_call(SECRET, user_id=USER, chat_id=CHAT, answer_id=ANSWER,
            root_chat_id=CHAT, root_answer_id=ANSWER, model=MODEL,
            anonymizer={"operations": {}, "url_hashes": [], "checkpoint_sha256": digest, "saved_checkpoint": True})
        self.assertLessEqual(len(token), 65536)
        self.assertNotIn('ООО', json.dumps(packet, ensure_ascii=False))
        self.assertNotIn(packet["checkpoint"], json.dumps(packet["receipt"]))
        self.assertNotIn(packet["checkpoint"], json.dumps(protocol.decode_call(token, SECRET, user_id=USER, model=MODEL)))
        with self.assertRaises(protocol.ProtocolError):
            protocol.anonymizer_checkpoint_digest("v2:" + "x" * (6 * 1024 * 1024))
        with self.assertRaises(protocol.ProtocolError):
            protocol.anonymizer_checkpoint_digest("v2:" + "x" * (protocol.ANONYMIZER_CHECKPOINT_TOKEN_MAX_BYTES - 2))
        for producer in ({"call_id": ROOT_ANSWER, "model": MODEL, "operation_id": CHAT},
                         {**packet["receipt"]["producer"], "message_id": None, "service_task": "query_generation"}):
            with self.subTest(producer=producer), self.assertRaises(protocol.ProtocolError):
                protocol.sign_anonymizer_receipt(SECRET,
                    {**receipt_payload(), "producer": producer, "checkpoint_sha256": digest})

    def test_typed_opaque_binding_changes_with_handle_signature_or_signed_text(self):
        item = {"type": "reasoning", "id": "rs1", "encrypted_content": "opaque-exact-bytes", "summary": []}
        binding = protocol.anonymizer_opaque_bindings({"messages": [{"role": "assistant", "output": [item]}]})
        self.assertEqual(len(binding), 1)
        for changes in ({"id": "foreign"}, {"encrypted_content": "mutated"}):
            self.assertNotEqual(protocol.anonymizer_opaque_bindings({"input": [{**item, **changes}]}), binding)
        thinking = {"type": "thinking", "thinking": "masked text", "signature": "opaque-signature"}
        bound = protocol.anonymizer_opaque_bindings({"messages": [{"role": "assistant", "thinking_blocks": [thinking]}]})
        for changes in ({"signature": "changed"}, {"thinking": "changed"}):
            self.assertNotEqual(protocol.anonymizer_opaque_bindings({"messages": [{"thinking_blocks": [{**thinking, **changes}]}]}), bound)
        self.assertEqual(protocol.anonymizer_opaque_bindings({"messages": [{"role": "user",
            "content": json.dumps({"type": "reasoning", "encrypted_content": "ordinary source JSON"})}]}), [])

    def test_auth_consumes_exact_bulk_binding_before_native_logging_body(self):
        from starlette.datastructures import Headers
        packet = self.checkpoint_packet()
        loader = ModuleType("litellm.proxy.types_utils.utils")
        loader.get_instance_fn = lambda name, **kwargs: getattr(protocol, name.split(".")[-1])
        for mutation in (None, "cipher", "actor", "root"):
            candidate = deepcopy(packet)
            if mutation in {"actor", "root"}:
                field, value = ("actor_id", OTHER) if mutation == "actor" else ("root_chat_id", ROOT_CHAT)
                payload = {key: value for key, value in candidate["receipt"].items() if key != "signature"}
                payload[field] = value
                candidate["receipt"] = protocol.sign_anonymizer_receipt(SECRET, payload)
            digest = protocol.anonymizer_checkpoint_bundle_digest([candidate])
            token = protocol.encode_call(SECRET, user_id=USER, chat_id=CHAT, answer_id=ANSWER,
                root_chat_id=CHAT, root_answer_id=ANSWER, model=MODEL,
                anonymizer={"operations": {}, "url_hashes": [], "checkpoint_sha256": digest, "saved_checkpoint": True})
            if mutation == "cipher":
                candidate["checkpoint"] = candidate["checkpoint"][:-8] + "mutated!"
            data = {"model": MODEL, "messages": [], "litellm_metadata": {
                "owui_budget_provenance": token, protocol.ANONYMIZER_CHECKPOINT_INPUT: [candidate]}}
            request = SimpleNamespace(state=SimpleNamespace(), headers=Headers())
            with patch.dict(sys.modules, {"litellm.proxy.types_utils.utils": loader}):
                if mutation is not None:
                    with self.assertRaises(auth.HTTPException):
                        auth._apply_provenance(request, data, shared_gateway=True, required=True, secret=SECRET,
                            user_id=USER, model=MODEL, decoder=protocol.decode_call, chain_id=None,
                            metadata_slot="metadata", metadata_session_id=None)
                else:
                    auth._apply_provenance(request, data, shared_gateway=True, required=True, secret=SECRET,
                        user_id=USER, model=MODEL, decoder=protocol.decode_call, chain_id=None,
                        metadata_slot="metadata", metadata_session_id=None)
                    self.assertEqual(request.state._corp_anonymizer_checkpoints, [packet])
            self.assertNotIn(protocol.ANONYMIZER_CHECKPOINT_INPUT, json.dumps(data))
            self.assertNotIn(candidate["checkpoint"], json.dumps(data))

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

    def api_http_request(self, payload=None, *, raw=None):
        from starlette.requests import Request
        if raw is None and payload is not None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        async def receive():
            return {"type": "http.request", "body": raw, "more_body": False}
        scope = {"type": "http", "method": "POST", "path": "/api/chat/completions",
                 "headers": [(b"content-type", b"application/json")]}
        request = Request(scope, receive) if raw is not None else Request(scope)
        request.state.metadata = self.metadata
        request.state.auth_type = self.request.state.auth_type
        request.state.user = self.user
        return request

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
        for auth_type in ("api_key", "jwt"):
            self.request.state.auth_type = auth_type
            admitted = await issuer.accept_native_anonymizer_receipt(deepcopy(event), self.metadata, self.request, required=True)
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
        namespace = {"copy": SimpleNamespace(deepcopy=deepcopy), "ContextUnavailable": grammar.ContextUnavailable,
                     "hashlib": hashlib}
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
        self.assertNotIn(protocol.ANONYMIZER_CHECKPOINT_FIELD, served["provider_specific_fields"])
        # Full personal IDs alone (OFF or a community loop without this native
        # consumer) keep their old receipt wire and never acquire opaque bulk.
        for selected in (False, True):
            claims = protocol.decode_call(protocol.encode_call(SECRET, user_id=USER, chat_id=CHAT,
                answer_id=ANSWER, root_chat_id=CHAT, root_answer_id=ANSWER, model=MODEL,
                anonymizer={"operations": {}, "url_hashes": [], **({"saved_checkpoint": True} if selected else {})}),
                SECRET, user_id=USER, model=MODEL)
            personal_scope = auth._anonymizer_context(claims, {}, validate=protocol.validate_anonymizer_context,
                digest=protocol.tool_schema_digest)
            personal_auth = SimpleNamespace(authenticated_by_custom_auth=True,
                _corp_anonymizer_verified=(auth._ANONYMIZER_MARKER, personal_scope))
            state = namespace["_RequestState"](session, personal_scope, None, object(), auth_owner=auth.gateway_auth, auth=personal_auth)
            state.input_sha256, state.api = "a" * 64, "chat"
            with patch.dict(sys.modules, {"litellm.proxy.types_utils.utils": loader}), \
                    patch.dict(auth.os.environ, {"OWUI_BUDGET_GATEWAY_SECRET": SECRET}):
                event = namespace["_attach_receipt"](raw, state)
            fields = event["provider_specific_fields"]
            self.assertEqual(protocol.ANONYMIZER_CHECKPOINT_FIELD in fields, selected)
            self.assertEqual("checkpoint_sha256" in fields["corporate_anonymizer_receipt"], selected)
        with self.assertRaises(auth.HTTPException):
            auth._anonymizer_context({**self.claims, "anonymizer": {"operations": {}, "url_hashes": [], "saved_checkpoint": True}},
                {}, validate=protocol.validate_anonymizer_context, digest=protocol.tool_schema_digest)
        for changes in ({"continuity": None}, {"operation_id": ROOT_CHAT}, {"chat_id": CHAT}):
            unqualified = namespace["_RequestState"](session, {**scope, **changes}, None, object())
            self.assertFalse(unqualified.saved_receipt)

    async def test_api_opaque_input_admission_precedes_conversion_and_preserves_payload(self):
        config = ModuleType("open_webui.models.config")
        config.Config = SimpleNamespace(get=AsyncMock(return_value=False))
        cases = [
            {"input": [{"type": "reasoning", "encrypted_content": "opaque-exact-bytes"}]},
            {"messages": [{"role": "assistant", "output": [{"type": "reasoning", "id": "rs-native",
                "summary": [], "encrypted_content": "opaque-exact-bytes", "status": "completed"}]}]},
            {"messages": [{"role": "assistant", "reasoning_items": [{"type": "reasoning", "encrypted_content": "opaque-exact-bytes"}]}]},
            {"messages": [{"role": "assistant", "thinking_blocks": [{"type": "thinking", "thinking": "keep", "signature": "opaque-exact-bytes"}]}]},
            {"messages": [{"role": "assistant", "provider_specific_fields": {"server_side_tool_invocations": [{"args": {}, "thought_signature": "opaque-exact-bytes"}]}}]},
        ]
        with patch.dict(sys.modules, {"open_webui.models.config": config}):
            for value in cases:
                before = deepcopy(value)
                with self.subTest(value=value), self.assertRaisesRegex(ValueError, "anonymizer_api_opaque_history") as rejected:
                    await issuer.native_api_return_permissions(value, self.metadata, self.api_http_request(value), self.user, response_barrier=True)
                self.assertIn("полная исходная история", str(rejected.exception))
                self.assertEqual(value, before)
                # Neither client metadata nor the request callback enables ON.
                self.metadata["anonymizer_response_barrier"] = True
                await issuer.native_api_return_permissions(value, self.metadata, self.request, self.user, lambda: None)
                self.assertEqual(value, before)
            ordinary = {"input": [{"type": "message", "signature": "ordinary data", "content": []}],
                "metadata": {"signature": "ordinary JSON"},
                "messages": [{"role": "user", "content": '{"signature":"ordinary JSON"}'},
                    {"role": "assistant", "reasoning_content": "Plain prior reasoning", "output": [
                        {"type": "reasoning", "summary": [{"type": "summary_text", "text": "Plain prior reasoning"}]},
                        {"type": "message", "role": "assistant", "content": [
                            {"type": "refusal", "refusal": "Plain prior refusal"}]}]}]}
            before = deepcopy(ordinary)
            await issuer.native_api_return_permissions(ordinary, self.metadata, self.api_http_request(ordinary), self.user, response_barrier=True)
            self.assertEqual(ordinary, before)

    async def test_api_original_http_opaque_rejects_after_normalized_history_lost_it(self):
        config = ModuleType("open_webui.models.config")
        config.Config = SimpleNamespace(get=AsyncMock(return_value=False))
        self.request.state.auth_type = "jwt"
        with patch.dict(sys.modules, {"open_webui.models.config": config}):
            for source_model in (None, MODEL, "other-model"):
                original = {"model": MODEL, "messages": [{"role": "assistant", "output": [
                    {"type": "reasoning", "summary": [], "encrypted_content": "opaque-exact-bytes"},
                    {"type": "message", "role": "assistant", "content": [
                        {"type": "output_text", "text": "Visible prior answer"}]},
                    {"type": "function_call", "call_id": "returned-call", "name": "client_tool",
                     "arguments": "{}"}]},
                    {"role": "tool", "tool_call_id": "returned-call", "content": '{"count":623,"ok":true}'}]}
                if source_model is not None:
                    original["messages"][0]["model"] = source_model
                request = self.api_http_request(original)
                cached_json = await request.json()
                normalized = {"model": MODEL, "messages": [{"role": "assistant", "content": "Visible prior answer"}]}
                # Native normalization may mutate the same parsed JSON object.
                cached_json["messages"] = deepcopy(normalized["messages"])
                before = deepcopy(normalized)
                original_bytes = await request.body()
                with self.subTest(source_model=source_model), self.assertRaisesRegex(
                        ValueError, "anonymizer_api_opaque_history"):
                    await issuer.native_api_return_permissions(normalized, self.metadata, request, self.user,
                                                               response_barrier=True)
                self.assertEqual(normalized, before)
                self.assertEqual(await request.body(), original_bytes)
                self.assertEqual(json.loads(original_bytes), original)

    async def test_api_original_http_nonopaque_and_effective_payload_are_preserved(self):
        config = ModuleType("open_webui.models.config")
        config.Config = SimpleNamespace(get=AsyncMock(return_value=False))
        original = {"messages": [{"role": "user", "content": '{"signature":"ordinary JSON"}'},
            {"role": "assistant", "reasoning_content": "Plain prior reasoning", "output": [
                {"type": "reasoning", "summary": [{"type": "summary_text", "text": "Plain reasoning"}]},
                {"type": "message", "content": [{"type": "refusal", "refusal": "Plain refusal"}]}]}]}
        request = self.api_http_request(original)
        effective = {"messages": [{"role": "assistant", "content": "Native normalized visible answer"}]}
        before = deepcopy(effective)
        with patch.dict(sys.modules, {"open_webui.models.config": config}):
            await issuer.native_api_return_permissions(effective, self.metadata, request, self.user,
                                                       response_barrier=True)
            self.assertEqual(effective, before)
            self.assertEqual(json.loads(await request.body()), original)
            effective["messages"][0]["reasoning_items"] = [
                {"type": "reasoning", "encrypted_content": "effective-opaque"}]
            with self.assertRaisesRegex(ValueError, "anonymizer_api_opaque_history"):
                await issuer.native_api_return_permissions(effective, self.metadata, request, self.user,
                                                           response_barrier=True)

    async def test_api_original_http_source_unavailable_or_invalid_fails_closed(self):
        config = ModuleType("open_webui.models.config")
        config.Config = SimpleNamespace(get=AsyncMock(return_value=False))
        body = {"messages": [{"role": "user", "content": "Ordinary visible request"}]}
        before = deepcopy(body)
        with patch.dict(sys.modules, {"open_webui.models.config": config}):
            for raw in (None, b"not-json", b"[]"):
                request = self.api_http_request(raw=raw)
                with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "anonymizer_api_return_context"):
                    await issuer.native_api_return_permissions(body, self.metadata, request, self.user,
                                                               response_barrier=True)
                self.assertEqual(body, before)

    async def test_api_privacy_off_does_not_read_original_http_body(self):
        config = ModuleType("open_webui.models.config")
        config.Config = SimpleNamespace(get=AsyncMock(return_value=False))
        request = self.api_http_request()  # Real Request without a receive channel.
        body = {"messages": [{"role": "assistant", "output": [
            {"type": "reasoning", "encrypted_content": "opaque-exact-bytes"}]}]}
        before = deepcopy(body)
        self.metadata["anonymizer_response_barrier"] = True  # Caller metadata cannot enable ON.
        with patch.dict(sys.modules, {"open_webui.models.config": config}):
            await issuer.native_api_return_permissions(body, self.metadata, request, self.user)
        self.assertFalse(hasattr(request, "_body"))
        self.assertEqual(body, before)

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
        misc_source = root / "utils/misc.py"
        misc = ModuleType("open_webui.utils.misc")
        owners = {"get_message_list", "get_provider_function", "convert_output_to_messages",
                  "reconcile_tool_pairs", "get_paired_tool_call_ids"}
        native_functions = [node for node in ast.parse(misc_source.read_text(encoding="utf-8")).body
            if isinstance(node, ast.FunctionDef) and node.name in owners]
        misc.JSONCodec = json
        exec(compile(ast.Module(body=native_functions, type_ignores=[]), str(misc_source), "exec"), misc.__dict__)
        sys.modules["open_webui.utils.misc"] = misc
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),
            "b784d932eb521cc0d20f1ce753285d4f7951e32232578feccbb07d4e86305faa")
        # Recording and model history must share the actual stock formatter.
        # Import here to reuse its qualified owner without a module import cycle.
        from test_office_response_roles import native_formatter
        native_formatter("0.12.2")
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

    async def _dispatch_off(self, request, metadata, body, model=MODEL):
        token = protocol.encode_call(SECRET, user_id=USER, chat_id=CHAT, answer_id=ANSWER,
            root_chat_id=CHAT, root_answer_id=ANSWER, model=model)
        claims = protocol.decode_call(token, SECRET, user_id=USER, model=model)
        issuer.bind_native_anonymizer_producer(request, metadata, claims, SECRET, self.user)
        await issuer.bind_native_off_history(body, metadata, request, self.user, CHAT, SECRET)

    async def test_saved_off_native_pairs_survive_on_as_data_without_replaying_preview(self):
        for flatten in (False, True):
            with self.subTest(flatten=flatten):
                await self._saved_off_pairs(flatten)

    async def _saved_off_pairs(self, flatten):
        from open_webui.utils.misc import convert_output_to_messages

        self.metadata = {"chat_id": CHAT, "message_id": ANSWER}
        self.normalized.clear()
        self.chat.chat["history"]["messages"][ANSWER]["meta"] = {}
        self.chat.chat["history"]["currentId"] = ANSWER
        output = []
        names = ("search_web", "fetch_url", "inspect_office_spreadsheet", "inspect_office_presentation",
                 "load_officecli_skill", "render_office_file")
        def project():
            return {"messages": convert_output_to_messages(output, raw=True, flatten_tool_images=flatten)}

        await self._dispatch_off(self.request, self.metadata, project())
        for name in names:
            parts = [{"type": "input_text", "text": json.dumps({"content": "Test Recipient"})}]
            if name == "render_office_file":
                parts.append({"type": "input_image", "image_url": "data:image/png;base64,bmF0aXZl"})
            output.extend([{"type": "function_call", "call_id": name, "status": "completed",
                            "name": name, "arguments": json.dumps({"query": "Test Recipient"})},
                           {"type": "function_call_output", "call_id": name, "status": "completed", "output": parts}])
            await self._dispatch_off(self.request, self.metadata, project())
        # The native streaming loop persists output after the last tool round.
        self.normalized[CHAT, ANSWER]["output"] = deepcopy(output)
        body = project()
        upload = {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64,b3du"}}]}
        body["messages"].append(upload)
        fresh = SimpleNamespace(state=SimpleNamespace())
        history = await issuer.native_history_context(body, fresh, self.user, CHAT, SECRET)
        self.assertEqual(set(history["protocol_calls"]), set(names))
        self.assertFalse(history["trusted_inputs"])
        self.assertFalse(history["url_hashes"])
        self.assertFalse(hasattr(fresh.state, "_corp_anonymizer_masked_office_images"))
        text_only = convert_output_to_messages(output, raw=True, flatten_tool_images=True)[:-1]
        self.assertEqual(body["messages"], text_only + [upload])
        self.assertEqual(self.normalized[CHAT, ANSWER]["output"], output)
        changed = project()
        image = changed["messages"][-1]["content"][-1]
        if flatten:
            image["image_url"]["url"] += "changed"
        else:
            image["image_url"] += "changed"
        with self.assertRaisesRegex(ValueError, "off_history_preview"):
            await issuer.native_history_context(changed, fresh, self.user, CHAT, SECRET)
        self.normalized[CHAT, ANSWER]["output"][1]["output"][0]["text"] += "changed"
        with self.assertRaisesRegex(ValueError, "off_history_pair"):
            await issuer.native_history_context(project(), fresh, self.user, CHAT, SECRET)

        # No new request, metadata object or model can sign a prior turn.
        with patch.object(issuer, "persist_native_anonymizer_receipt", AsyncMock()) as persist:
            request = SimpleNamespace(state=SimpleNamespace())
            await self._dispatch_off(request, self.metadata, project())
            await self._dispatch_off(request, dict(self.metadata), project())
            await self._dispatch_off(request, self.metadata, project(), "other-model")
            persist.assert_not_awaited()

    async def test_off_preview_follows_the_native_tool_group_in_either_order(self):
        from open_webui.utils.misc import convert_output_to_messages
        from open_webui.utils.middleware import process_tool_result

        render, apply = "render_office_file", "apply_office_batch"
        snapshot = "a" * 64
        args = {"file_id": CHAT}
        result = {"result_file_id": ROOT_CHAT, "result_sha256": snapshot}
        text, _, _ = await process_tool_result(self.request, apply, result, "external", metadata=self.metadata)
        parts = {render: [{"type": "input_text", "text": "Preview"},
                          {"type": "input_image", "image_url": "data:image/png;base64,bmF0aXZl"}],
                 apply: [{"type": "input_text", "text": text}]}
        for order in ((render, apply), (apply, render)):
            with self.subTest(order=order):
                self.normalized.clear()
                self.chat.chat["history"]["messages"][ANSWER]["meta"] = {}
                metadata = {"chat_id": CHAT, "message_id": ANSWER}
                request = SimpleNamespace(state=SimpleNamespace(metadata=metadata))
                await self._dispatch_off(request, metadata, {"messages": []})
                await issuer._record_native_execution(request, metadata, apply, args, result, "office_response",
                    file_id=ROOT_CHAT, source_sha256=snapshot, ordinary=True, response_roles={
                        "schema_id": "officecli:" + apply, "schema_sha256": "b" * 64,
                        "projection": {"properties": {"result_file_id": {}}}})
                output = [{"type": "function_call", "call_id": name, "name": name, "status": "completed",
                           "arguments": json.dumps(args)} for name in order]
                output.extend({"type": "function_call_output", "call_id": name, "status": "completed",
                               "output": parts[name]} for name in order)
                messages = convert_output_to_messages(output, raw=True, flatten_tool_images=True)
                await self._dispatch_off(request, metadata, {"messages": messages})
                self.normalized[CHAT, ANSWER]["output"] = deepcopy(output)
                upload = deepcopy(messages[-1])
                upload["content"][0]["text"] = "My attachment"
                upload["content"][1]["image_url"]["url"] = "data:image/png;base64,b3du"
                body = {"messages": messages + [upload]}
                with patch.object(issuer, "_office_file", AsyncMock(return_value=(None, snapshot, None))):
                    history = await issuer.native_history_context(body, SimpleNamespace(state=SimpleNamespace()),
                                                                  self.user, CHAT, SECRET)
                self.assertEqual(history["protocol_calls"][render]["origin"], "off_history")
                self.assertEqual(history["protocol_calls"][apply]["origin"], "office_history")
                self.assertEqual(set(history["trusted_inputs"]), {apply})
                self.assertEqual(body["messages"], messages[:-1] + [upload])
                self.assertEqual(self.normalized[CHAT, ANSWER]["output"], output)

    async def test_reviewed_cold_off_pair_is_only_history_not_file_authority(self):
        # Operator evidence from the frozen, pre-activation OFF snapshot.
        # No live request is allowed to infer this fact from missing metadata.
        with TemporaryDirectory() as directory:
            source = Path(directory) / "ready.docx"
            with ZipFile(source, "w") as archive:
                archive.writestr("word/document.xml", "<document><t>Reviewed text</t></document>")
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            record = SimpleNamespace(id=ROOT_CHAT, user_id=USER, path=str(source), meta={})
            sys.modules["open_webui.models.files"] = SimpleNamespace(
                Files=SimpleNamespace(get_file_by_id=AsyncMock(return_value=record)))
            sys.modules["open_webui.storage.provider"] = SimpleNamespace(Storage=SimpleNamespace(get_file=lambda path: path))
            name, cid = "apply_office_batch", "reviewed-off"
            args = {"file_id": CHAT, "commands": []}
            text = json.dumps({"result_file_id": ROOT_CHAT, "result_sha256": digest})
            pair = name, protocol.execution_arguments_digest(args), hashlib.sha256(text.encode()).hexdigest()
            output = [{"type": "function_call", "call_id": cid, "name": name, "arguments": json.dumps(args),
                       "status": "completed"}, {"type": "function_call_output", "call_id": cid, "status": "completed",
                       "output": [{"type": "input_text", "text": text}]}]
            message = self.chat.chat["history"]["messages"][ANSWER]
            message["output"] = deepcopy(output)
            self.normalized[CHAT, ANSWER] = deepcopy(message)
            body = {"messages": [{"role": "assistant", "tool_calls": [{"id": cid,
                "function": {"name": name, "arguments": json.dumps(args)}}]},
                {"role": "tool", "tool_call_id": cid, "content": text}]}
            async def reload_history():
                return await issuer.native_history_context(body, SimpleNamespace(state=SimpleNamespace()),
                    self.user, CHAT, SECRET, metadata={"chat_id": CHAT, "message_id": ANSWER})
            self.assertFalse((await reload_history())["protocol_calls"])
            saved = await self.store.get_message_by_id_and_message_id(CHAT, ANSWER)
            self.assertFalse({issuer.RECEIPT_META_KEY, issuer.CHECKPOINT_META_KEY} & saved["meta"].keys())
            self.assertEqual(issuer._native_output_slots(saved), {cid: pair})
            file, actual, binding = await issuer._office_file(ROOT_CHAT, self.user, CHAT, SECRET, require_classified=False)
            self.assertEqual((file.id, actual, binding), (ROOT_CHAT, digest, None))
            self.assertFalse(issuer._office_marker_inventory(file, digest))
            own = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]["receipt"]
            calls = {cid: {"origin": "office_history", "name": name, "arguments_sha256": pair[1], "result_sha256": pair[2]}}
            await issuer.persist_native_anonymizer_receipt(self.request, self.metadata,
                protocol.sign_anonymizer_receipt(SECRET, {**own, "protocol_calls": calls}))
            history = await reload_history()
            self.assertEqual(history["protocol_calls"], calls)
            self.assertFalse(history["trusted_inputs"])
            self.assertEqual(self.normalized[CHAT, ANSWER]["output"], output)
            self.assertEqual(record.meta, {})

    async def test_office_selection_survives_template_review_native_next_turn_and_7r(self):
        # Reuse the installed-profile converter fixture, not a second replay
        # implementation. Only Files/SQL/Office IO are fixture leaves.
        sys.path.insert(0, str(HERE.parents[1] / "scripts/goal584-budget-proof"))
        from test_office_compatibility import deployed_context_owner, NATIVE
        from typing import Optional
        native = deployed_context_owner()
        namespace = {"Chats": self.store, "Optional": Optional,
            "get_message_list": sys.modules["open_webui.utils.misc"].get_message_list}
        tree = ast.parse((NATIVE / "utils/middleware.py").read_text(encoding="utf-8"))
        selected = [node for node in tree.body
            if getattr(node, "name", None) == "load_messages_from_db"
            or isinstance(node, ast.Assign) and any(getattr(target, "id", None) == "MESSAGE_REPLAY_KEYS" for target in node.targets)]
        self.assertEqual(len(selected), 2)
        exec(compile(ast.Module(body=selected, type_ignores=[]), str(NATIVE / "utils/middleware.py"), "exec"), namespace)
        template, draft, final, foreign = [f"62300000-0000-4000-8000-{n:012d}" for n in range(1, 5)]
        head = "62300000-0000-4000-8000-000000000005"
        revised_final = "62300000-0000-4000-8000-000000000006"
        revised_draft = "62300000-0000-4000-8000-000000000007"
        spec = {"name": "apply_office_batch", "parameters": {"type": "object",
            "properties": {"file_id": {"type": "string"}, "commands": {"type": "array", "items": {"type": "object"}},
                           "expected_source_sha256": {"type": "string"}, "anonymizer_finalize": {"type": "boolean"}}}}
        schema = {"type": "function", "function": spec}
        inspect_spec = {"name": "inspect_office_document", "parameters": {"type": "object"}}
        inspect_schema = {"type": "function", "function": inspect_spec}
        contract = {"schema_id": "officecli:apply_office_batch", "schema_sha256": "a" * 64,
            "schema": {"properties": {key: {} for key in (
                "source_file_id", "source_sha256", "result_file_id", "result_sha256")}}}
        self.office_selection_evidence = []
        with TemporaryDirectory() as directory:
            rows, hashes = {}, {}
            for identifier, content in ((template, b"approved native template bytes"), (draft, b"masked draft version one"),
                                         (final, b"final local restored copy"), (foreign, b"unrelated older masked document"),
                                         (revised_final, b"revised final local restored copy"),
                                         (revised_draft, b"masked revised version 7R with current edits")):
                path = Path(directory) / (identifier + ".docx")
                path.write_bytes(content)
                hashes[identifier] = hashlib.sha256(content).hexdigest()
                rows[identifier] = SimpleNamespace(id=identifier, user_id=USER, path=str(path), meta={})
            rows[template].meta["owui_anonymizer_office"] = protocol.office_approved_baseline_binding(
                SECRET, file_id=template, sha256=hashes[template], media_sha256={})
            rows[foreign].meta["owui_anonymizer_office"] = protocol.office_artifact_binding(SECRET,
                actor_id=USER, root_chat_id=CHAT, file_id=foreign, sha256=hashes[foreign], format="docx", stage="masked")
            files, storage = ModuleType("open_webui.models.files"), ModuleType("open_webui.storage.provider")
            async def update(identifier, values):
                rows[identifier].meta.update(deepcopy(values))
                return rows[identifier]
            files.Files = SimpleNamespace(get_file_by_id=AsyncMock(side_effect=lambda identifier: rows.get(identifier)),
                                          update_file_metadata_by_id=update)
            storage.Storage = SimpleNamespace(get_file=lambda path: path)
            final_count = 0
            async def apply(**kwargs):
                nonlocal final_count
                identifier = draft
                if kwargs.get("anonymizer_finalize"):
                    identifier = (final, revised_final)[final_count]
                    final_count += 1
                elif kwargs["file_id"] == draft:
                    identifier = revised_draft
                return {"source_file_id": kwargs["file_id"], "source_sha256": hashes[kwargs["file_id"]],
                        "result_file_id": identifier, "result_sha256": hashes[identifier]}, {}
            def tool_context():
                return {"chat_id": CHAT, "message_id": head, "tools": {"apply_office_batch": {"tool_id": "server:officecli", "type": "external",
                                                       "callable": apply, "spec": deepcopy(spec)},
                    "inspect_office_document": {"tool_id": "server:officecli", "type": "external",
                                               "callable": apply, "spec": deepcopy(inspect_spec)}}}
            outputs = []
            def record(name, args, result):
                call_id = "office-" + str(len(outputs))
                outputs.extend([{"type": "function_call", "call_id": call_id, "name": name,
                                 "arguments": json.dumps(args), "status": "completed"},
                    {"type": "function_call_output", "call_id": call_id, "status": "completed",
                     "output": [{"type": "input_text", "text": json.dumps(result, indent=2, ensure_ascii=False)}]}])
            async def body(api):
                # The DB is authoritative on a new native turn. Include the
                # selected parent chain and an unrelated sibling; no RAM file ID.
                retained_meta = deepcopy(self.normalized.get((CHAT, ANSWER), {}).get("meta") or {})
                self.normalized.clear()
                self.normalized[(CHAT, ANSWER)] = {"id": ANSWER, "role": "assistant", "parentId": None,
                    "content": "Existing answer, sources and native outputs are retained.", "output": deepcopy(outputs),
                    "meta": retained_meta}
                self.normalized[(CHAT, head)] = {"id": head, "role": "user", "parentId": ANSWER,
                    "content": "Continue this exact contract. Preserve parties, payment amounts and due dates."}
                self.normalized[(CHAT, "sibling")] = {"id": "sibling", "role": "assistant", "parentId": ANSWER,
                    "output": [{"type": "function_call_output", "call_id": "unrelated",
                                "output": [{"type": "input_text", "text": json.dumps({"result_file_id": foreign})}]}]}
                self.chat.chat["history"]["messages"] = {mid: deepcopy(value)
                    for (cid, mid), value in self.normalized.items() if cid == CHAT}
                saved = await namespace["load_messages_from_db"](CHAT, head)
                self.assertEqual(len(saved), 2)
                prepared = native["sanitize_tool_pairs"](native["process_messages_with_output"](saved, reasoning_format="responses"))
                value = {"messages": [{"role": "system", "content": "Full native model administrative protocol."}, *prepared],
                         "tools": [deepcopy(schema), deepcopy(inspect_schema)], "temperature": .2, "max_tokens": 4096}
                return value if api == "chat" else native["convert_to_responses_payload"](value)
            async def permission(api, label, expected, *, changed_result=None):
                value = await body(api)
                if changed_result:
                    for message in value.get("messages", value.get("input", [])):
                        field = "content" if message.get("role") == "tool" else "output" if message.get("type") == "function_call_output" else None
                        if field and isinstance(message.get(field), str):
                            try:
                                result = json.loads(message[field])
                            except ValueError:
                                continue
                            if isinstance(result, dict) and result.get("result_file_id") == final:
                                result.update(changed_result)
                                message[field] = json.dumps(result, indent=2, ensure_ascii=False)
                unchanged = deepcopy(value)
                metadata = tool_context()
                request = SimpleNamespace(state=SimpleNamespace(metadata=metadata))
                request.state._corp_anonymizer_native_producers = self.request.state._corp_anonymizer_native_producers
                request.state._corp_anonymizer_native_producers[id(metadata)] = deepcopy(
                    self.request.state._corp_anonymizer_native_producers[id(self.metadata)])
                native_body = value if api == "chat" else await body("chat")
                history = await issuer.native_history_context(native_body, request, self.user, CHAT, SECRET, checkpoints_enabled=False)
                result = await issuer._office_permissions(value, metadata, request, self.user, CHAT, SECRET,
                    {"apply_office_batch": schema, "inspect_office_document": inspect_schema}, history=history)
                self.assertEqual(value, unchanged)
                actual = result["apply_office_batch"]["files"]
                self.office_selection_evidence.append({"api": api, "step": label, "body": unchanged,
                                                       "actual": actual, "expected": expected})
                with self.subTest(api=api, step=label):
                    self.assertEqual(actual, expected)
                return metadata["tools"]["apply_office_batch"]["callable"]
            commands = [{"command": "set", "path": "/body", "props": {"find": MARKER, "replace": MARKER}}]
            with patch.dict(sys.modules, {"open_webui.models.files": files, "open_webui.storage.provider": storage}), \
                    patch.object(issuer, "_office_response_contract", return_value=contract), \
                    patch.object(issuer, "_office_marker_inventory", return_value=[MARKER]):
                for api in ("chat", "responses"):
                    outputs.clear()
                    self.normalized.clear()
                    final_count = 0
                    record("inspect_office_document", {"file_id": template}, {"file_id": template, "source_sha256": hashes[template]})
                    execute = await permission(api, "template", {})
                    args = {"file_id": template, "commands": commands}
                    returned = await execute(**args)
                    self.assertEqual(returned[0]["anonymizer_stage"], "masked_with_approved_baseline")
                    record("apply_office_batch", args, returned[0])
                    await permission(api, "draft", {draft: hashes[draft]})
                    record("inspect_office_document", {"file_id": template}, {"file_id": template, "source_sha256": hashes[template]})
                    execute = await permission(api, "template-reviewed-next-turn-cold", {draft: hashes[draft]})
                    with self.assertRaisesRegex(ValueError, "anonymizer_office_final_source"):
                        await execute(file_id=template, commands=commands, anonymizer_finalize=True,
                                      expected_source_sha256=hashes[template])
                    record("apply_office_batch", {"file_id": template, "anonymizer_finalize": True},
                           {"error": "Finalization requires the exact masked source."})
                    await permission(api, "explicit-template-mutation-is-not-old-draft", {})
                    del outputs[-2:]
                    # A newer selected invalid source must not fall back to the
                    # old valid draft (or to the unrelated sibling document).
                    for change in ("actor", "chat", "stage", "bytes"):
                        original = deepcopy(rows[foreign].meta)
                        original_bytes = Path(rows[foreign].path).read_bytes()
                        if change == "actor":
                            rows[foreign].user_id = OTHER
                        elif change == "chat":
                            rows[foreign].meta["owui_anonymizer_office"] = protocol.office_artifact_binding(SECRET,
                                actor_id=USER, root_chat_id=ROOT_CHAT, file_id=foreign, sha256=hashes[foreign], format="docx", stage="masked")
                        elif change == "stage":
                            rows[foreign].meta["owui_anonymizer_office"]["stage"] = "approved_baseline"
                        else:
                            Path(rows[foreign].path).write_bytes(b"changed source bytes without reclassification")
                        record("apply_office_batch", {"file_id": foreign}, {"error": "Invalid mutation source"})
                        await permission(api, "explicit-stale-or-foreign-" + change, {})
                        del outputs[-2:]
                        rows[foreign].user_id = USER
                        rows[foreign].meta = original
                        Path(rows[foreign].path).write_bytes(original_bytes)
                    args = {"file_id": draft, "commands": commands, "anonymizer_finalize": True,
                            "expected_source_sha256": hashes[draft]}
                    returned = await execute(**args)
                    self.assertEqual(returned[0]["anonymizer_stage"], "final")
                    record("apply_office_batch", args, returned[0])
                    issued = deepcopy(returned[0])
                    for name, identifier in (("fetch_url", foreign), ("query_knowledge", "not-a-uuid"),
                                             ("ordinary_new_tool", OTHER)):
                        record(name, {}, {"file_id": identifier, "result_file_id": identifier})
                    execute = await permission(api, "issued-final-exact-native-source-with-unrelated-files", {draft: hashes[draft]})
                    for label, changed in (
                        ("source-id", {"source_file_id": foreign}),
                        ("source-sha", {"source_sha256": hashes[foreign]}),
                        ("result-id-old-draft", {"result_file_id": foreign, "result_sha256": hashes[foreign]}),
                        ("extra-body", {"unverified": "changed"}),
                    ):
                        await permission(api, "issued-final-tampered-" + label, {}, changed_result=changed)
                    for change in ("actor", "chat", "stage", "bytes"):
                        original_meta = deepcopy(rows[draft].meta)
                        original_bytes = Path(rows[draft].path).read_bytes()
                        if change == "actor":
                            rows[draft].user_id = OTHER
                        elif change == "chat":
                            rows[draft].meta["owui_anonymizer_office"] = protocol.office_artifact_binding(SECRET,
                                actor_id=USER, root_chat_id=ROOT_CHAT, file_id=draft, sha256=hashes[draft], format="docx", stage="masked")
                        elif change == "stage":
                            rows[draft].meta["owui_anonymizer_office"]["stage"] = "final"
                        else:
                            Path(rows[draft].path).write_bytes(b"changed current masked version")
                        await permission(api, "issued-final-source-changed-" + change, {})
                        rows[draft].user_id = USER
                        rows[draft].meta = original_meta
                        Path(rows[draft].path).write_bytes(original_bytes)
                    with self.assertRaisesRegex(ValueError, "anonymizer_office_final_source"):
                        await execute(file_id=final, commands=commands, anonymizer_finalize=True,
                                      expected_source_sha256=hashes[final])
                    # The next edit takes its source from the actual signed
                    # ApplyResponse, without an out-of-band masked UUID/inspection.
                    revision_args = {"file_id": issued["source_file_id"], "expected_source_sha256": issued["source_sha256"],
                        "commands": [{"command": "set", "path": "/body", "props": {"find": "version 7", "replace": "version 7R"}}]}
                    revised = await execute(**revision_args)
                    self.assertEqual(revised[0]["result_file_id"], revised_draft)
                    self.assertEqual(revised[0]["anonymizer_stage"], "masked_with_approved_baseline")
                    record("apply_office_batch", revision_args, revised[0])
                    execute = await permission(api, "7R-new-masked-bytes-before-final", {revised_draft: hashes[revised_draft]})
                    with self.assertRaisesRegex(ValueError, "anonymizer_office_final_source"):
                        await execute(file_id=revised_draft, commands=commands, anonymizer_finalize=True,
                                      expected_source_sha256=hashes[final])
                    args = {"file_id": revised[0]["result_file_id"], "commands": commands, "anonymizer_finalize": True,
                            "expected_source_sha256": revised[0]["result_sha256"]}
                    returned = await execute(**args)
                    self.assertEqual(returned[0]["result_file_id"], revised_final)
                    self.assertEqual(returned[0]["anonymizer_stage"], "final")
                    self.assertEqual(rows[revised_final].meta["owui_anonymizer_office"]["baseline"],
                                     {"file_id": template, "sha256": hashes[template]})
                    record("apply_office_batch", args, returned[0])
                    await permission(api, "7R-new-final-keeps-exact-revised-masked-source", {revised_draft: hashes[revised_draft]})

    async def test_native_session_metadata_copy_uses_existing_signed_root(self):
        # main.py fan-out copies chat_context, changes task_id/message_id and
        # leaves request.state.metadata at the original server metadata.
        for session_fields in ({"session_id": "native-session"}, {"session_id": None}, {}):
            native = {"user_id": USER, "chat_id": CHAT, "message_id": ANSWER,
                      "chat_context": {}, **session_fields}
            metadata = {**native, "chat_context": deepcopy(native["chat_context"]), "task_id": "native-task"}
            capsule = protocol.encode_root(SECRET, user_id=USER, root_chat_id=CHAT, root_answer_id=ANSWER)
            metadata["chat_context"]["owui_budget_root"] = capsule
            request = SimpleNamespace(state=SimpleNamespace(metadata=native, _owui_budget_root=capsule))
            tools = ModuleType("open_webui.tools")
            tools.builtin = SimpleNamespace()
            body = {"model": MODEL, "messages": [{"role": "user", "content": "Continue"}]}
            with patch.dict(sys.modules, {"open_webui.tools": tools}):
                result = await issuer.native_anonymizer_permissions(body, metadata, request, self.user, CHAT, secret=SECRET)
                self.assertEqual(result["operations"], {})
                self.assertIsNot(metadata, native)
                for field, value in (("user_id", OTHER), ("chat_id", OTHER), ("message_id", OTHER),
                                     ("session_id", "foreign-session"), ("task", "sub_agent")):
                    with self.subTest(field=field), self.assertRaisesRegex(ValueError, "anonymizer_native_context"):
                        await issuer.native_anonymizer_permissions(body, {**metadata, field: value}, request,
                            self.user, CHAT, secret=SECRET)
                for user_id, chat_id, answer_id in ((OTHER, CHAT, ANSWER), (USER, OTHER, ANSWER), (USER, CHAT, OTHER)):
                    foreign = protocol.encode_root(SECRET, user_id=user_id, root_chat_id=chat_id, root_answer_id=answer_id)
                    request.state._owui_budget_root = foreign
                    with self.assertRaisesRegex(ValueError, "anonymizer_native_context"):
                        await issuer.native_anonymizer_permissions(body,
                            {**metadata, "chat_context": {"owui_budget_root": foreign}}, request, self.user, CHAT, secret=SECRET)
                request.state._owui_budget_root = None
                with self.assertRaisesRegex(ValueError, "anonymizer_native_context"):
                    await issuer.native_anonymizer_permissions(body, metadata, request, self.user, CHAT, secret=SECRET)

    async def test_native_internal_child_copy_keeps_verified_parent_root(self):
        capsule = protocol.encode_root(SECRET, user_id=USER, root_chat_id=CHAT, root_answer_id=ANSWER)
        native = {"user_id": USER, "chat_id": OTHER, "message_id": OTHER,
                  "session_id": "native-child-session", "internal": True, "chat_context": {}}
        metadata = {**native, "chat_context": {"owui_budget_root": capsule}, "task_id": "native-child-task"}
        request = SimpleNamespace(state=SimpleNamespace(metadata=native, internal=True, _owui_budget_root=capsule))
        tools = ModuleType("open_webui.tools")
        tools.builtin = SimpleNamespace()
        body = {"model": MODEL, "messages": [{"role": "user", "content": "Continue"}]}
        with patch.dict(sys.modules, {"open_webui.tools": tools}):
            result = await issuer.native_anonymizer_permissions(body, metadata, request, self.user, CHAT, secret=SECRET)
            self.assertEqual(result["operations"], {})
            request.state.internal = False
            with self.assertRaisesRegex(ValueError, "anonymizer_native_context"):
                await issuer.native_anonymizer_permissions(body, metadata, request, self.user, CHAT, secret=SECRET)
            request.state.internal = True
            with self.assertRaisesRegex(ValueError, "anonymizer_native_context"):
                await issuer.native_anonymizer_permissions(body, {**metadata, "internal": False}, request,
                    self.user, CHAT, secret=SECRET)

    async def test_service_acceptance_cannot_enter_personal_message_history(self):
        payload = receipt_payload()
        payload["producer"] = {**payload["producer"], "message_id": None, "service_task": "title_generation"}
        signed = protocol.sign_anonymizer_receipt(SECRET, payload)
        with self.assertRaisesRegex(ValueError, "anonymizer_receipt_producer"):
            await issuer.persist_native_anonymizer_receipt(self.request, self.metadata, signed)
        self.assertEqual(self.normalized, {})
        self.assertNotIn(issuer.RECEIPT_META_KEY, self.chat.chat["history"]["messages"][ANSWER]["meta"])

    async def test_original_terminal_is_saved_without_a_protected_checkpoint(self):
        producer = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]
        producer["saved_checkpoint_required"] = True
        terminal = {"native_api": "acompletion", "id": "chatcmpl-raw", "index": 0, "finish_reason": "stop"}
        payload = {**producer["receipt"], "response_terminal": terminal}
        event = {"id": terminal["id"], "choices": [{"index": 0, "finish_reason": "stop",
                 "message": {"role": "assistant", "content": "Петров отвечает за приёмку."}}]}
        protected = protocol.sign_anonymizer_receipt(SECRET, payload)
        with self.assertRaisesRegex(ValueError, "anonymizer_checkpoint_required"):
            await issuer.persist_native_anonymizer_receipt(self.request, self.metadata, protected,
                response_event=event, streaming=False)
        raw = protocol.sign_anonymizer_receipt(SECRET, {**payload, "text_mode": "original"})
        with self.assertRaisesRegex(ValueError, "anonymizer_response_terminal_binding"):
            await issuer.persist_native_anonymizer_receipt(self.request, self.metadata, raw,
                response_event={**event, "id": "another"}, streaming=False)
        event["provider_specific_fields"] = {"corporate_anonymizer_receipt": raw}
        self.assertEqual(await issuer.accept_native_anonymizer_receipt(
            event, self.metadata, self.request, required=True, streaming=False), event)
        self.assertTrue(producer["terminal_accepted"])
        self.assertEqual(event["choices"][0]["message"]["content"], "Петров отвечает за приёмку.")
        meta = self.normalized[(CHAT, ANSWER)]["meta"]
        self.assertEqual(meta[issuer.RECEIPT_META_KEY], [raw])
        self.assertNotIn(issuer.CHECKPOINT_META_KEY, meta)
        prepared = {"messages": [event["choices"][0]["message"]]}
        history = await issuer.native_history_context(prepared, self.request, self.user, CHAT, SECRET)
        self.assertEqual(history["inventory"], set())
        self.assertNotIn(protocol.ANONYMIZER_CHECKPOINT_INPUT, prepared["litellm_metadata"])

    async def test_checkpoint_and_receipt_share_native_transaction_and_fresh_acl_source(self):
        source = grammar_owner().Session(b"synthetic-mapping-secret-at-least-32-bytes", USER, CHAT)
        marker = source.token('ООО "Ромашка"', "ORG")
        own = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]["receipt"]
        checkpoint = source.checkpoint(own["producer"])
        payload = {**own, "inventory": [marker], "checkpoint_sha256": protocol.anonymizer_checkpoint_digest(checkpoint)}
        receipt = protocol.sign_anonymizer_receipt(SECRET, payload)
        event = {"choices": [], "provider_specific_fields": {"corporate_anonymizer_receipt": receipt,
            protocol.ANONYMIZER_CHECKPOINT_FIELD: checkpoint}}
        corrupted = deepcopy(event)
        corrupted["provider_specific_fields"][protocol.ANONYMIZER_CHECKPOINT_FIELD] += "changed"
        with self.assertRaises(ValueError):
            await issuer.accept_native_anonymizer_receipt(corrupted, self.metadata, self.request, required=True)
        self.assertEqual(self.normalized, {})
        self.assertNotIn(issuer.CHECKPOINT_META_KEY, self.chat.chat["history"]["messages"][ANSWER]["meta"])
        await issuer.accept_native_anonymizer_receipt(event, self.metadata, self.request, required=True)
        self.assertEqual(event["provider_specific_fields"], {})
        saved = self.normalized[(CHAT, ANSWER)]
        self.assertEqual(saved["meta"][issuer.CHECKPOINT_META_KEY][own["producer"]["call_id"]], checkpoint)
        self.assertEqual(saved["meta"]["voice"], "keep")
        prepared = {"messages": [{"role": "user", "content": "Продолжай."}],
            "litellm_metadata": {"native_unrelated": "preserve",
                protocol.ANONYMIZER_CHECKPOINT_INPUT: ["untrusted caller state"]}}
        history = await issuer.native_history_context(prepared, SimpleNamespace(state=SimpleNamespace()), self.user, CHAT, SECRET)
        packet = prepared["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT][0]
        self.assertEqual(packet, {"receipt": receipt, "checkpoint": checkpoint})
        self.assertEqual(prepared["litellm_metadata"]["native_unrelated"], "preserve")
        self.assertEqual(history["checkpoint_sha256"], protocol.anonymizer_checkpoint_bundle_digest([packet]))
        self.assertEqual(history["inventory"], {marker})
        self.assertEqual(prepared["messages"], [{"role": "user", "content": "Продолжай."}])
        self.assertNotIn('ООО', json.dumps(prepared, ensure_ascii=False))

    async def test_saved_opaque_origin_requires_issued_proof_before_conversion(self):
        opaque = {"type": "reasoning", "id": "rs-source", "summary": [], "encrypted_content": "opaque-original-bytes"}
        body = {"messages": [{"role": "assistant", "output": [opaque]}, {"role": "user", "content": "Continue"}]}
        before = deepcopy(body)
        with self.assertRaisesRegex(ValueError, "anonymizer_history_opaque_origin"):
            await issuer.native_history_context(body, self.request, self.user, CHAT, SECRET, model=MODEL)
        self.assertEqual(body["messages"], before["messages"])
        source = grammar_owner().Session(b"synthetic-mapping-secret-at-least-32-bytes", USER, CHAT)
        own = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]["receipt"]
        bindings = protocol.anonymizer_opaque_bindings(body)
        source.record_opaque(bindings, own["producer"], MODEL, "responses", "a" * 64)
        checkpoint = source.checkpoint(own["producer"])
        receipt = protocol.sign_anonymizer_receipt(SECRET, {**own, "request_sha256": "a" * 64,
            "native_api": "aresponses", "checkpoint_sha256": protocol.anonymizer_checkpoint_digest(checkpoint),
            "opaque_protocol": bindings})
        await issuer.persist_native_anonymizer_receipt(self.request, self.metadata, receipt, checkpoint)
        await issuer.native_history_context(body, self.request, self.user, CHAT, SECRET, model=MODEL)
        self.assertEqual(body["messages"], before["messages"])
        for changed in ("opaque-mutated-bytes",):
            body["messages"][0]["output"][0]["encrypted_content"] = changed
            with self.assertRaisesRegex(ValueError, "anonymizer_history_opaque_origin"):
                await issuer.native_history_context(body, self.request, self.user, CHAT, SECRET, model=MODEL)
        body["messages"] = before["messages"]
        with self.assertRaisesRegex(ValueError, "anonymizer_history_opaque_origin"):
            await issuer.native_history_context(body, self.request, self.user, CHAT, SECRET, model="foreign-model")

    async def test_complete_native_research_results_survive_cold_history_and_legacy_512(self):
        async def fetch_url(url):
            return "native"
        rows = [{"title": "Native " + str(n), "link": "https://example.org/search/" + str(n),
                 "snippet": "Full native search snippet"} for n in range(5)]
        async def search_web(query):
            return json.dumps(rows)
        tools = ModuleType("open_webui.tools")
        tools.builtin = SimpleNamespace(search_web=search_web, fetch_url=fetch_url)
        specs = [{"name": name, "parameters": {"type": "object"}} for name in ("search_web", "fetch_url")]
        self.metadata["tools"] = {spec["name"]: {"tool_id": "builtin:" + spec["name"], "type": "builtin",
            "callable": getattr(tools.builtin, spec["name"]), "spec": spec} for spec in specs}
        schemas = [{"type": "function", "function": spec} for spec in specs]
        schemas += [{"type": "function", "function": {"name": "unchanged_" + str(n), "parameters": {"type": "object"}}} for n in range(38)]
        body = {"messages": [{"role": "system", "content": "All administrative instructions remain."},
                             {"role": "developer", "content": "Preserve priority and full document context."},
                             {"role": "user", "content": "Full document contents " + "x" * 20000}],
                "tools": schemas, "max_tokens": 4096, "parallel_tool_calls": False}
        before = deepcopy(body)
        oversized = {"content": "FULL oversized page " + "y" * 30000,
            "links": ["https://example.org/large/" + str(n) for n in range(1626)] + ["https://example.org/new-policy.pdf"],
            "final_source": "https://example.org/large-final"}
        normal = {"content": "FULL useful policy page " + "z" * 30000,
            "links": ["https://example.org/policy.pdf"] + ["https://example.org/docs/" + str(n) for n in range(272)],
            "final_source": "https://example.org/docs-final",
            "sources": [{"source": "https://example.org/read.pdf", "file_id": ROOT_CHAT}]}
        outputs = []
        def retain(name, args, text):
            call_id = "research-" + str(len(outputs))
            outputs.extend([{"type": "function_call", "call_id": call_id, "name": name,
                             "arguments": json.dumps(args), "status": "completed"},
                            {"type": "function_call_output", "call_id": call_id, "status": "completed",
                             "output": [{"type": "input_text", "text": text}]}])
        with patch.dict(sys.modules, native_builtin_modules(tools,
                {getattr(tools.builtin, spec["name"]): spec for spec in specs})), \
                patch.object(issuer, "native_user_url_hashes", AsyncMock(return_value=set())), \
                patch.object(issuer, "native_fetch_with_links", AsyncMock(side_effect=[
                    deepcopy(oversized), deepcopy(normal), deepcopy(normal)])):
            await issuer.native_anonymizer_permissions(body, self.metadata, self.request, self.user, CHAT)
            fetch, search = (self.metadata["tools"][name]["callable"] for name in ("fetch_url", "search_web"))
            large = await fetch(url="https://example.org/large")
            actual = json.loads(large)
            self.assertEqual(actual["content"], oversized["content"])
            self.assertEqual(actual["links"], oversized["links"])
            self.assertEqual(actual["links"][1626], "https://example.org/new-policy.pdf")
            self.assertNotIn("final_source_fetch_allowed", actual)
            self.assertNotIn("link_discovery_note", actual)
            self.assertEqual(self.request.state._corp_anonymizer_urls, set())
            retain("fetch_url", {"url": "https://example.org/large"}, large)
            searched = await search(query="complete model-chosen query")
            self.assertEqual(json.loads(searched), rows)
            retain("search_web", {"query": "complete model-chosen query"}, searched)
            fetched = await fetch(url=rows[0]["link"])
            actual = json.loads(fetched)
            self.assertEqual(actual, normal)
            self.assertIn("https://example.org/policy.pdf", actual["links"])
            retain("fetch_url", {"url": rows[0]["link"]}, fetched)
            # The same producer may repeat known destinations without another
            # URL batch. The actual result still receives a native receipt.
            repeated = await fetch(url=rows[0]["link"])
            self.assertEqual(json.loads(repeated), normal)
            retain("fetch_url", {"url": rows[0]["link"]}, repeated)
            self.assertFalse(getattr(self.request.state, "_corp_anonymizer_source_error", False))
            self.assertEqual(body, before)

        saved = self.normalized[(CHAT, ANSWER)]["meta"][issuer.RECEIPT_META_KEY]
        self.assertEqual(len(saved), 1)
        verified = protocol.verify_anonymizer_receipt(SECRET, saved[0], actor_id=USER, root_chat_id=CHAT)
        executions = list(verified["executions"].values())
        self.assertEqual(len(executions), 4)
        self.assertEqual(sum(not item["url_hashes"] for item in executions), 4)
        for text in (large, searched, fetched, repeated):
            self.assertIn(hashlib.sha256(text.encode()).hexdigest(), {item["text_sha256"] for item in executions})
        self.normalized[(CHAT, ANSWER)]["output"] = outputs
        # Use the existing pinned native output-to-model converter. This is
        # the changed Research receipt seam, not another state/SDK acceptance.
        sys.path.insert(0, str(HERE.parents[1] / "scripts/goal584-budget-proof"))
        import test_office_compatibility as native_profile
        source = Path(os.environ.get("GOAL584_NATIVE_SOURCE_ROOT", str(native_profile.NATIVE)))
        with patch.object(native_profile, "NATIVE", source):
            native = native_profile.deployed_context_owner()
        prepared = native["sanitize_tool_pairs"](native["process_messages_with_output"](
            [self.normalized[(CHAT, ANSWER)]], reasoning_format="responses"))
        replay = {"messages": [*before["messages"], *prepared], "tools": deepcopy(schemas), "max_tokens": 4096,
                  "parallel_tool_calls": False, "litellm_metadata": {}}
        unchanged = deepcopy(replay)
        cold = SimpleNamespace(state=SimpleNamespace())
        resumed = await issuer.native_history_context(replay, cold, self.user, CHAT, SECRET)
        self.assertEqual(replay, unchanged)
        self.assertEqual(resumed["continuity"], "existing")
        self.assertEqual(resumed["url_hashes"], self.request.state._corp_anonymizer_urls)
        self.assertEqual(len(resumed["trusted_inputs"]), 4)
        for change in ("links", "body", "operation", "arguments", "duplicate-call", "duplicate-result"):
            altered = deepcopy(replay)
            calls = altered["messages"]
            function = next(message for message in calls if message.get("role") == "assistant"
                and any(call.get("id") == "research-0" for call in message.get("tool_calls") or []))
            output = next(message for message in calls if message.get("role") == "tool" and message.get("tool_call_id") == "research-0")
            if change in {"links", "body"}:
                source = json.loads(output["content"])
                if change == "links":
                    source["links"][-1] = "https://example.net/forged.pdf"
                else:
                    source["content"] += "changed"
                output["content"] = json.dumps(source, ensure_ascii=False)
            elif change == "operation":
                function["tool_calls"][0]["function"]["name"] = "ordinary_shadow_fetch"
            elif change == "arguments":
                function["tool_calls"][0]["function"]["arguments"] = '{}'
            else:
                calls.append(deepcopy(function if change == "duplicate-call" else output))
            rejected = await issuer.native_history_context(altered, SimpleNamespace(state=SimpleNamespace()), self.user, CHAT, SECRET)
            self.assertNotIn("research-0", rejected["trusted_inputs"])
        for user, chat_id in ((SimpleNamespace(id=OTHER), CHAT), (self.user, ROOT_CHAT)):
            with self.assertRaisesRegex(ValueError, "anonymizer_history_owner"):
                await issuer.native_history_context(deepcopy(replay), SimpleNamespace(state=SimpleNamespace()), user, chat_id, SECRET)
        self.assertEqual(len(replay["tools"]), 40)
        self.assertTrue(all(text in json.dumps(replay, ensure_ascii=False) for text in
                            ("FULL oversized page", "FULL useful policy page", "Full native search snippet")))

        # Corrupt previous authority and DB failures must not masquerade as a
        # harmless link limit, even when the incoming page itself is useful.
        original = deepcopy(self.normalized[(CHAT, ANSWER)]["meta"])
        self.normalized[(CHAT, ANSWER)]["meta"][issuer.RECEIPT_META_KEY][0]["signature"] = "0" * 64
        self.chat.chat["history"]["messages"][ANSWER]["meta"] = deepcopy(self.normalized[(CHAT, ANSWER)]["meta"])
        new_page = {"content": "Retained native source", "links": ["https://example.org/brand-new"]}
        original_scope = set(self.request.state._corp_anonymizer_urls)
        with patch.object(issuer, "native_fetch_with_links", AsyncMock(return_value=deepcopy(new_page))):
            retained = json.loads(await fetch(url=rows[0]["link"]))
        self.assertEqual(retained["content"], new_page["content"])
        self.assertEqual(retained["links"], new_page["links"])
        self.assertTrue(self.request.state._corp_anonymizer_source_error)
        self.assertEqual(self.request.state._corp_anonymizer_urls, original_scope)
        with patch.dict(sys.modules, {"open_webui.tools": tools}):
            with self.assertRaisesRegex(ValueError, "native source context could not be saved"):
                await issuer.native_anonymizer_permissions(body, self.metadata, self.request, self.user, CHAT)
        # Repair the fixture authority before the independent DB-failure case.
        self.normalized[(CHAT, ANSWER)]["meta"] = original
        self.chat.chat["history"]["messages"][ANSWER]["meta"] = deepcopy(original)
        self.request.state._corp_anonymizer_source_error = False
        rows.append({"title": "New native result", "link": "https://example.org/brand-new", "snippet": "Full new source snippet"})
        expected_rows = deepcopy(rows)
        with patch.object(self.store, "get_message_by_id_and_message_id", AsyncMock(side_effect=OSError("native DB unavailable"))):
            retained = json.loads(await search(query="new complete model-chosen query"))
        self.assertEqual([{key: row[key] for key in ("title", "link", "snippet")} for row in retained], expected_rows)
        self.assertNotIn("fetch_allowed", retained[-1])
        rows.pop()
        self.assertTrue(self.request.state._corp_anonymizer_source_error)
        self.assertEqual(self.request.state._corp_anonymizer_urls, original_scope)
        with patch.dict(sys.modules, {"open_webui.tools": tools}):
            with self.assertRaisesRegex(ValueError, "native source context could not be saved"):
                await issuer.native_anonymizer_permissions(body, self.metadata, self.request, self.user, CHAT)
        self.request.state._corp_anonymizer_source_error = False

        # Fill the remaining scope with a separate valid historical producer:
        # each existing receipt stays under its unchanged 64 KiB cap.
        current_urls = set(self.request.state._corp_anonymizer_urls)
        own = deepcopy(self.request.state._corp_anonymizer_native_producers[id(self.metadata)]["receipt"])
        for batch, producer_id in enumerate((ROOT_CHAT, OTHER)):
            prior_rows = [{"link": "https://example.net/prior/" + str(n)} for n in range(batch * 256, (batch + 1) * 256)]
            prior_text = json.dumps(prior_rows)
            prior_hashes = {hashlib.sha256(row["link"].encode()).hexdigest() for row in prior_rows}
            own["producer"]["call_id"] = producer_id
            args = {"query": "previous native query " + str(batch)}
            prior = protocol.sign_anonymizer_receipt(SECRET, {**own, "url_hashes": sorted(prior_hashes),
                "executions": {producer_id: {"name": "search_web", "kind": "research_search",
                    "arguments_sha256": protocol.execution_arguments_digest(args),
                    "text_sha256": hashlib.sha256(prior_text.encode()).hexdigest(), "url_hashes": sorted(prior_hashes)}}})
            retain("search_web", args, prior_text)
            async with self.store.edit_message_output(CHAT, ANSWER) as message:
                message["meta"][issuer.RECEIPT_META_KEY].append(prior)
                message["output"] = deepcopy(outputs)
        replay["messages"] = [*before["messages"], *native["sanitize_tool_pairs"](
            native["process_messages_with_output"]([self.normalized[(CHAT, ANSWER)]], reasoning_format="responses"))]
        full = await issuer.native_history_context(replay, SimpleNamespace(state=SimpleNamespace()), self.user, CHAT, SECRET)
        self.assertEqual(len(full["url_hashes"]), 512)
        self.request.state._corp_anonymizer_urls.update(full["url_hashes"])
        new_page = {"content": "FULL page at existing 512-origin scope", "links": ["https://example.net/not-granted.pdf"],
                    "final_source": "https://example.net/not-granted-final"}
        with patch.object(issuer, "native_fetch_with_links", AsyncMock(return_value=deepcopy(new_page))):
            last = await fetch(url=rows[0]["link"])
        self.assertEqual(json.loads(last)["content"], new_page["content"])
        self.assertEqual(json.loads(last)["links"], new_page["links"])
        self.assertFalse(getattr(self.request.state, "_corp_anonymizer_source_error", False))
        retain("fetch_url", {"url": rows[0]["link"]}, last)
        async with self.store.edit_message_output(CHAT, ANSWER) as message:
            message["output"] = deepcopy(outputs)
        replay["messages"] = [*before["messages"], *native["sanitize_tool_pairs"](
            native["process_messages_with_output"]([self.normalized[(CHAT, ANSWER)]], reasoning_format="responses"))]
        unchanged = deepcopy(replay)
        final = await issuer.native_history_context(replay, SimpleNamespace(state=SimpleNamespace()), self.user, CHAT, SECRET)
        self.assertTrue(final["url_hashes"] == full["url_hashes"], "All 512 source-backed URL hashes must survive cold replay")
        self.assertEqual(replay, unchanged)
        receipts = self.normalized[(CHAT, ANSWER)]["meta"][issuer.RECEIPT_META_KEY]
        stored = next(item for item in receipts if item["producer"]["call_id"] not in {ROOT_CHAT, OTHER})
        self.assertIn(hashlib.sha256(last.encode()).hexdigest(), {item["text_sha256"] for item in stored["executions"].values()})

    async def test_source_checkpoint_survives_cancel_and_a_fresh_http_request(self):
        params = {"file_id": ROOT_CHAT, "command_payload": {"command": "get", "path": "/body"}}
        office = {"file_id": ROOT_CHAT, "source_sha256": "a" * 64, "officecli_result": {"text": MARKER}}
        office_text = json.dumps(office, indent=2, ensure_ascii=False)
        url = "https://example.org/company"
        url_hash = hashlib.sha256(url.encode()).hexdigest()
        search_text = json.dumps([{"title": "Example", "link": url, "snippet": "Native result"}])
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
        classified = AsyncMock(return_value=(None, "a" * 64, {"stage": "masked", "format": "docx"}))
        with patch.object(issuer, "_office_file", classified):
            resumed = await issuer.native_history_context(body, fresh, self.user, CHAT, SECRET)
            self.assertEqual(resumed["url_hashes"], {url_hash})
            self.assertEqual(resumed["trusted_inputs"]["office-call"]["file_id"], ROOT_CHAT)
            search = {"search-call": {"kind": "research_search", "text_sha256": hashlib.sha256(search_text.encode()).hexdigest()}}
            self.assertEqual(resumed["trusted_inputs"]["search-call"], search["search-call"])
            # A subsequent model may have neither web tools nor an Office workflow.
            tools = ModuleType("open_webui.tools")
            tools.builtin = SimpleNamespace()
            fresh.state.metadata = {}
            with patch.dict(sys.modules, {"open_webui.tools": tools}):
                for office in (False, True):
                    context = await issuer.native_anonymizer_permissions(body, fresh.state.metadata, fresh, self.user,
                        CHAT, secret=SECRET, office_workflow=office)
                    self.assertEqual(context["trusted_inputs"], resumed["trusted_inputs"] if office else search)
                    self.assertEqual(context["url_hashes"], [url_hash])
            for change in ("args", "text", "duplicate-call", "duplicate-result"):
                altered = deepcopy(body)
                messages = altered["messages"]
                if change == "args":
                    messages[2]["tool_calls"][0]["function"]["arguments"] = "{}"
                elif change == "text":
                    messages[3]["content"] += " "
                else:
                    messages.append(messages[2 if change == "duplicate-call" else 3])
                invalid = await issuer.native_history_context(altered, fresh, self.user, CHAT, SECRET)
                self.assertNotIn("search-call", invalid["trusted_inputs"])
                self.assertEqual(invalid["url_hashes"], {url_hash})
            body["messages"][1]["content"] += "mutated"
            rejected = await issuer.native_history_context(body, fresh, self.user, CHAT, SECRET)
            self.assertEqual(rejected["trusted_inputs"], search)
            self.assertEqual(rejected["continuity"], "existing")
            body["messages"][1]["content"] = office_text
            body["messages"][0]["tool_calls"][0]["function"]["name"] = "fetch_url"
            foreign = await issuer.native_history_context(body, fresh, self.user, CHAT, SECRET)
            self.assertEqual(foreign["trusted_inputs"], search)
            body["messages"][0]["tool_calls"][0]["function"]["name"] = "inspect_office_document"
            classified.return_value = (None, "b" * 64, {"stage": "masked"})
            changed = await issuer.native_history_context(body, fresh, self.user, CHAT, SECRET)
            self.assertEqual(changed["trusted_inputs"], search)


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
