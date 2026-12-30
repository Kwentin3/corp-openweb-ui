"""Finite response-contract units; native SQL/HTTP acceptance runs separately.

The receipt functions below are the actual source with only the unused JWT
import omitted. These cases exercise real receipt HMAC, not token/JWT admission.
No WebUI application, gateway, detector, model or network is started.
"""
import ast
import asyncio
from contextlib import asynccontextmanager
import copy
import hashlib
import importlib.util
import json
import logging
import math
import os
import time
import re
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch
from uuid import uuid4

SOURCE = Path(__file__).resolve().parents[1]


def load_source(name, path, *, without_jwt=False):
    module = types.ModuleType(name)
    module.__file__ = str(path)
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    if without_jwt:
        tree.body = [node for node in tree.body if not (
            isinstance(node, ast.Import) and any(alias.name == "jwt" for alias in node.names))]
        module.jwt = None  # Any unexpected token path fails; no fake token verifier.
    exec(compile(tree, str(path), "exec"), module.__dict__)
    return module


provenance = load_source("receipt_contract_source", SOURCE / "provenance.py", without_jwt=True)
native = load_source("native_contract_source", SOURCE / "anonymizer_native.py")
cost = load_source("cost_contract_source", SOURCE / "cost_filter.py")


class CompletionContract(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.secret = "receipt-unit-secret-" + "x" * 32
        self.metadata = {}
        self.user = types.SimpleNamespace(id=str(uuid4()))
        self.claims = {key: str(uuid4()) for key in ("jti", "root_chat_id", "root_answer_id", "chat_id", "answer_id")}
        self.claims.update(sub=self.user.id, model="gpt-6-luna")
        self.request = types.SimpleNamespace(state=types.SimpleNamespace())
        native.bind_native_anonymizer_producer(self.request, self.metadata, self.claims, self.secret, self.user)
        self.context = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]
        self.value = copy.deepcopy(self.context["receipt"])
        self.terminal = {"native_api": "aresponses", "id": "resp_contract", "status": "completed"}
        self.event = {"type": "response.completed", "response": {
            "object": "response", "id": "resp_contract", "status": "completed", "error": None, "output": []}}
        owner = self
        class Chats:
            calls = []
            message = {"role": "assistant", "meta": {}, "user_id": owner.user.id}
            @staticmethod
            async def get_chat_by_id_and_user_id(*args):
                Chats.calls.append("owner")
                return object()
            @staticmethod
            @asynccontextmanager
            async def edit_message_output(*args):
                Chats.calls.append("edit")
                yield Chats.message
            @staticmethod
            async def get_message_by_id_and_message_id(*args):
                Chats.calls.append("readback")
                return Chats.message
        self.Chats = Chats
        self.fake_chats = types.ModuleType("open_webui.models.chats")
        self.fake_chats.Chats = Chats
        self.modules = patch.dict(sys.modules, {"employee_budget_provenance": provenance,
            "employee_budget_anonymizer_native": native, "open_webui.models.chats": self.fake_chats})
        self.modules.start()
        self.addCleanup(self.modules.stop)

    def signed(self, **updates):
        return provenance.sign_anonymizer_receipt(self.secret, {**self.value, **updates})

    def frame(self, **terminal_changes):
        return {**copy.deepcopy(self.event), "provider_specific_fields": {
            "corporate_anonymizer_receipt": self.signed(response_terminal={**self.terminal, **terminal_changes})}}

    def selected_filter(self):
        module = cost.Filter()
        module.valves.anonymizer_response_barrier = True
        scope = {"call_id": self.claims["jti"]}
        self.metadata[cost.ISSUED_SCOPE] = scope
        setattr(self.request.state, cost.RESPONSE_SCOPES, {id(self.metadata): {
            "metadata": self.metadata, "protected": True, "scope": scope, "token": "native-scope-token"}})
        return module, {"litellm_metadata": {"owui_budget_provenance": "native-scope-token"}}

    def args(self, body):
        return {"__body__": body, "__metadata__": self.metadata, "__request__": self.request,
                "__provider_response_streaming__": True, "__provider_response_completion__": "server-tools-v1"}

    async def test_issued_checkpoint_obligation_cannot_be_removed_by_response_omission(self):
        self.claims["anonymizer"] = {"saved_checkpoint": True}
        native.bind_native_anonymizer_producer(self.request, self.metadata, self.claims, self.secret, self.user)
        self.context = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]
        self.value = copy.deepcopy(self.context["receipt"])
        self.Chats.message["meta"]["prior_admitted_progress"] = {"native": "kept"}
        before = copy.deepcopy(self.Chats.message)
        with self.assertRaisesRegex(ValueError, "anonymizer_checkpoint_required"):
            await native.accept_native_anonymizer_receipt(self.frame(), self.metadata,
                                                         self.request, required=True, streaming=True)
        self.assertEqual(self.Chats.message, before)
        self.assertEqual(self.Chats.calls, [])
        self.assertFalse(self.context.get("response_accepted", False))
        # A fresh producer first admits a real Session checkpoint. Its later
        # native execution receipt need not repeat the already stored packet.
        self.claims["jti"] = str(uuid4())
        self.claims.update(chat_id=self.claims["root_chat_id"], answer_id=self.claims["root_answer_id"])
        self.metadata.update(chat_id=self.claims["chat_id"], message_id=self.claims["answer_id"],
                             tool_approval={"stock": "kept"})
        native.bind_native_anonymizer_producer(self.request, self.metadata, self.claims, self.secret, self.user)
        self.context = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]
        self.value = copy.deepcopy(self.context["receipt"])
        session_source = load_source("checkpoint_progress_session",
            SOURCE.parent / "litellm-anonymizer/anonymizer_context.py")
        session = session_source.Session(self.secret.encode(), self.user.id, self.claims["root_chat_id"])
        session.token("Native unit owner", "PERSON")
        packet = session.checkpoint(self.value["producer"])
        frame = self.frame()
        frame["provider_specific_fields"] = {
            "corporate_anonymizer_checkpoint": packet,
            "corporate_anonymizer_receipt": self.signed(
                response_terminal=self.terminal, checkpoint_sha256=hashlib.sha256(packet.encode()).hexdigest(),
                request_sha256="a" * 64, native_api="aresponses", opaque_protocol=[])}
        await native.accept_native_anonymizer_receipt(frame, self.metadata, self.request,
                                                     required=True, streaming=True)
        self.assertTrue(self.context["terminal_accepted"])
        stored_packets = copy.deepcopy(self.Chats.message["meta"][native.CHECKPOINT_META_KEY])
        self.assertTrue(stored_packets)
        # The native ask_user pause keeps only the metadata projected through tool_approval.
        pause_meta = self.metadata["tool_approval"]
        self.assertEqual(pause_meta, {
            "stock": "kept",
            native.RECEIPT_META_KEY: self.Chats.message["meta"][native.RECEIPT_META_KEY],
            native.CHECKPOINT_META_KEY: stored_packets,
        })
        self.assertEqual(frame["provider_specific_fields"], {})
        execution = {str(uuid4()): {"name": "search_web", "kind": "research_search",
            "arguments_sha256": "1" * 64, "text_sha256": "2" * 64, "url_hashes": []}}
        await native.persist_native_anonymizer_receipt(self.request, self.metadata,
                                                       self.signed(executions=execution))
        self.assertEqual(self.Chats.message["meta"][native.CHECKPOINT_META_KEY], stored_packets)
        self.assertEqual(self.Chats.message["meta"]["prior_admitted_progress"], {"native": "kept"})
        self.assertTrue(any(row["executions"] == execution
            for row in self.Chats.message["meta"][native.RECEIPT_META_KEY]))

        self.assertEqual(self.metadata["tool_approval"][native.RECEIPT_META_KEY],
                         self.Chats.message["meta"][native.RECEIPT_META_KEY])
        self.assertEqual(self.metadata["tool_approval"][native.CHECKPOINT_META_KEY], stored_packets)

        child = {"chat_id": str(uuid4()), "message_id": str(uuid4())}
        child_claims = {**self.claims, "jti": str(uuid4()), "chat_id": child["chat_id"],
                        "answer_id": child["message_id"]}
        native.bind_native_anonymizer_producer(self.request, child, child_claims, self.secret, self.user)
        child_value = self.request.state._corp_anonymizer_native_producers[id(child)]["receipt"]
        child_packet = session.checkpoint(child_value["producer"])
        child_frame = self.frame()
        child_frame["provider_specific_fields"] = {
            "corporate_anonymizer_checkpoint": child_packet,
            "corporate_anonymizer_receipt": provenance.sign_anonymizer_receipt(self.secret, {
                **child_value, "response_terminal": self.terminal,
                "checkpoint_sha256": hashlib.sha256(child_packet.encode()).hexdigest(),
                "request_sha256": "a" * 64, "native_api": "aresponses", "opaque_protocol": [],
            }),
        }
        await native.accept_native_anonymizer_receipt(child_frame, child, self.request,
                                                     required=True, streaming=True)
        self.assertNotIn("tool_approval", child)

    async def test_unissued_checkpoint_obligation_keeps_existing_native_terminal_contract(self):
        self.assertFalse(self.context.get("saved_checkpoint_required", False))
        await native.accept_native_anonymizer_receipt(self.frame(), self.metadata,
                                                     self.request, required=True, streaming=True)
        self.assertTrue(self.context["terminal_accepted"])

    async def test_verified_terminal_bound_before_store_and_repeat_is_not_admitted(self):
        with self.assertRaises(ValueError):
            await native.accept_native_anonymizer_receipt(self.frame(id="resp_other"), self.metadata,
                                                         self.request, required=True, streaming=True)
        self.assertEqual(self.Chats.calls, [])
        frame = self.frame()
        await native.accept_native_anonymizer_receipt(frame, self.metadata, self.request,
                                                     required=True, streaming=True)
        self.assertTrue(self.context["terminal_accepted"])
        self.assertEqual(self.Chats.calls, ["owner", "edit", "readback"])
        with self.assertRaises(ValueError):
            await native.accept_native_anonymizer_receipt(self.frame(), self.metadata, self.request,
                                                         required=True, streaming=True)
        self.assertEqual(self.Chats.calls, ["owner", "edit", "readback"])

    async def test_merged_history_terminal_is_data_and_new_producer_cannot_reuse_it(self):
        terminal = self.signed(response_terminal=self.terminal)
        progress = self.signed(executions={str(uuid4()): {"name": "search_web", "kind": "research_search",
            "arguments_sha256": "1" * 64, "text_sha256": "2" * 64, "url_hashes": []}})
        merged = provenance.merge_anonymizer_receipts(self.secret, terminal, progress)
        self.assertEqual(merged["response_terminal"], self.terminal)
        self.assertTrue(merged["executions"])
        await native.persist_native_anonymizer_receipt(self.request, self.metadata, merged)
        self.assertFalse(self.context["terminal_accepted"])
        self.assertFalse(self.context["terminal_seen"])
        self.claims["jti"] = str(uuid4())
        native.bind_native_anonymizer_producer(self.request, self.metadata, self.claims, self.secret, self.user)
        before = list(self.Chats.calls)
        with self.assertRaises(ValueError):
            await native.persist_native_anonymizer_receipt(self.request, self.metadata, merged)
        self.assertEqual(self.Chats.calls, before)

    def test_signed_terminal_shape_conflicts_and_tampering(self):
        for terminal in ({**self.terminal, "status": "incomplete"}, {**self.terminal, "extra": True},
                         {"native_api": "acompletion", "id": "chat_contract", "index": True, "finish_reason": "stop"}):
            with self.assertRaises(ValueError):
                self.signed(response_terminal=terminal)
        first = self.signed(response_terminal=self.terminal)
        with self.assertRaises(ValueError):
            provenance.merge_anonymizer_receipts(self.secret, first,
                self.signed(response_terminal={**self.terminal, "id": "resp_other"}))
        first["response_terminal"]["id"] = "resp_tampered"
        with self.assertRaises(ValueError):
            provenance.verify_anonymizer_receipt(self.secret, first, actor_id=self.user.id,
                                                 root_chat_id=self.claims["root_chat_id"])

    async def test_actual_mode_missing_refuses_both_modes_and_known_false_remains_nonstream(self):
        module, body = self.selected_filter()
        for request_stream in (None, False, True):
            body["stream"] = request_stream
            with self.assertRaises(ValueError):
                await module.provider_response_enabled(body, self.metadata, self.request)
        self.assertTrue(await module.provider_response_enabled(body, self.metadata, self.request,
                                                               __provider_response_streaming__=False))
        with self.assertRaises(ValueError):
            await module.provider_response_enabled(body, self.metadata, self.request,
                                                    __provider_response_streaming__=True)

    async def test_explicit_partial_only_without_pending_effects(self):
        module, body = self.selected_filter()
        self.context["native_incomplete"] = "length"
        self.assertEqual(await module.provider_response_complete({}, **self.args(body),
                            __provider_response_pending_effects__=False), {})
        with self.assertRaises(cost.HTTPException):
            await module.provider_response_complete({}, **self.args(body), __provider_response_pending_effects__=True)
        self.context["native_incomplete"] = None
        with self.assertRaises(cost.HTTPException):
            await module.provider_response_complete({}, **self.args(body), __provider_response_pending_effects__=False)

    async def test_client_stream_requires_current_terminal_receipt_and_native_capability(self):
        module, body = self.selected_filter()
        operation = str(uuid4())
        self.claims["operation_id"] = operation
        native.bind_native_anonymizer_producer(self.request, self.metadata, self.claims, self.secret, self.user)
        self.context = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]
        self.value = copy.deepcopy(self.context["receipt"])
        self.metadata[cost.ISSUED_SCOPE].update(category="api", user_id=self.user.id, operation_id=operation)
        self.metadata["user_id"] = self.user.id
        self.request.state.metadata = self.metadata
        self.request.state.auth_type = "jwt"
        self.request.state.user = self.user
        setattr(self.request.state, cost.API_OPERATION, operation)
        args = {**self.args(body), "__provider_response_completion__": "client-tools-v1"}
        with self.assertRaises(cost.HTTPException):
            await module.provider_response_complete({}, **args, __provider_response_pending_effects__=False)
        await module.provider_response(self.frame(), **args)
        self.assertTrue(self.context["terminal_accepted"])
        self.assertEqual(await module.provider_response_complete({}, **args,
                             __provider_response_pending_effects__=False), {})
        self.assertEqual(self.Chats.calls, [])
        with self.assertRaises(ValueError):
            await module.provider_response_complete({}, **args, __provider_response_pending_effects__=True)
        with self.assertRaises(ValueError):
            await module.provider_response_complete({}, **{**args, "__provider_response_completion__": "caller-value"},
                                                    __provider_response_pending_effects__=False)
        for name, value in (("tools", {"native_executor": {}}), ("chat_id", str(uuid4()))):
            self.metadata[name] = value
            with self.assertRaises(ValueError):
                await module.provider_response_enabled(body, self.metadata, self.request,
                    __provider_response_streaming__=True, __provider_response_completion__="client-tools-v1")
            del self.metadata[name]
        self.metadata[cost.ISSUED_SCOPE]["category"] = "saved"
        with self.assertRaises(ValueError):
            await module.provider_response_enabled(body, self.metadata, self.request,
                __provider_response_streaming__=True, __provider_response_completion__="client-tools-v1")
        self.metadata[cost.ISSUED_SCOPE]["category"] = "api"
        error = {"error": {"message": "native provider failure", "code": "native_error"}}
        self.assertIs(await module.provider_response(error, **args), error)
        with self.assertRaises(cost.HTTPException) as caught:
            await module.provider_response_complete({}, **args, __provider_response_pending_effects__=False)
        self.assertIs(caught.exception.detail, error["error"])

    async def test_after_incomplete_unknown_data_rejected_before_accept(self):
        module, body = self.selected_filter()
        first = {"type": "response.incomplete", "response": {"object": "response", "id": "resp_contract",
            "status": "incomplete", "output": []}, "provider_specific_fields": {
                "corporate_anonymizer_receipt": self.signed()}}
        await module.provider_response(first, **self.args(body))
        before = list(self.Chats.calls)
        with self.assertRaises(ValueError):
            await module.provider_response({"object": "chat.completion.chunk", "choices": [],
                "usage": {"total_tokens": 5}, "annotations": [{"text": "late data"}]}, **self.args(body))
        self.assertEqual(self.Chats.calls, before)
        self.assertTrue(self.context["round_rejected"])
        with self.assertRaises(ValueError):
            await module.provider_response_complete({}, **self.args(body), __provider_response_pending_effects__=False)

    async def test_late_error_preserves_original_object_and_cannot_reopen_terminal(self):
        module, body = self.selected_filter()
        await module.provider_response(self.frame(), **self.args(body))
        error = {"error": {"message": "native provider failure", "code": "native_error"}}
        self.assertIs(await module.provider_response(error, **self.args(body)), error)
        with self.assertRaises(cost.HTTPException) as caught:
            await module.provider_response_complete({}, **self.args(body), __provider_response_pending_effects__=False)
        self.assertIs(caught.exception.detail, error["error"])
        self.assertFalse(self.context["terminal_accepted"])
        with self.assertRaises(ValueError):
            await module.provider_response(self.frame(), **self.args(body))

    def test_numeric_usage_only_not_empty_choices_or_unknown_fields(self):
        value = {"object": "chat.completion.chunk", "choices": [], "usage": {"total_tokens": 5}}
        self.assertTrue(native.native_usage_only_tail(value))
        for changed in ({**value, "annotations": []}, {**value, "usage": {"total_tokens": True}},
                        {**value, "usage": {"vendor_text": "late"}},
                        {**value, "provider_specific_fields": {"opaque": "late"}}, {"choices": []}):
            self.assertFalse(native.native_usage_only_tail(changed))

    def test_full_responses_conversion_requires_known_nonstream_shape(self):
        frame = {"id": "resp_contract", "object": "chat.completion", "choices": [
            {"index": 0, "finish_reason": "stop", "message": {"content": "admitted native text"}}]}
        self.assertEqual(native._native_response_terminal(frame, "aresponses", streaming=False), self.terminal)
        self.assertIsNone(native._native_response_terminal(frame, "aresponses", streaming=True))
        frame["choices"][0]["message"]["refusal"] = "native refusal"
        self.assertIsNone(native._native_response_terminal(frame, "aresponses", streaming=False))

    def guardrail(self, api="chat"):
        """Use actual callback/state code; plain-text fixture makes no NER claim."""
        path = SOURCE.parent / "litellm-anonymizer/guardrail.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        context_tree = ast.parse((SOURCE.parent / "litellm-anonymizer/anonymizer_context.py").read_text(encoding="utf-8"))
        kinds = next(node for node in context_tree.body if isinstance(node, ast.Assign)
                     and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "KINDS")
        markers = [node for node in context_tree.body if isinstance(node, ast.Assign)
                   and isinstance(node.targets[0], ast.Name) and node.targets[0].id in ("MARKER", "MARKER_LIKE")]
        unavailable = next(node for node in context_tree.body if isinstance(node, ast.ClassDef)
                           and node.name == "ContextUnavailable")
        selected = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))
                    and node.name in ("_get", "_set", "_RequestState", "_PendingToken")]
        owner = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "CorporateAnonymizer")
        methods = [node for node in owner.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                   and node.name in ("_attach_receipt", "_response_terminal", "_record_protocol", "_arguments", "_usage_only_tail",
                                    "async_post_call_streaming_iterator_hook", "_restore_item", "_public_command_values")]
        sliced = ast.ClassDef(name="ActualGuardrail", bases=[], keywords=[], body=methods, decorator_list=[])
        released = []
        namespace = dict(copy=copy, hashlib=hashlib, json=json, math=math, re=re,
                         _state=lambda data: data["state"], _release=lambda data: released.append(data))
        module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
                                  kinds, *markers, unavailable, *selected, sliced], type_ignores=[])
        exec(compile(ast.fix_missing_locations(module), str(path), "exec"), namespace)
        session = types.SimpleNamespace(inventory=lambda: [], revision=0, values={},
                                        restore=lambda text, **kwargs: text, mask_known=lambda text, **kwargs: text)
        auth_owner = types.SimpleNamespace(anonymizer_receipt_signer=lambda auth, **options: self.signed(**options),
            anonymizer_arguments_digest=provenance.execution_arguments_digest)
        scope = dict(category="personal", root_chat_id=self.claims["root_chat_id"], chat_id=self.claims["chat_id"],
                     message_id=self.claims["answer_id"], call_id=self.claims["jti"], model=self.claims["model"])
        state = namespace["_RequestState"](session, scope, {}, object(), auth_owner=auth_owner)
        state.api = api
        guard = namespace["ActualGuardrail"]()
        guard._record_opaque = lambda event, state: None  # No opaque payloads in these finite control-flow cases.
        return guard, state, namespace, released

    def sdk_usage_footer(self):
        # Captured native ModelResponseStream after finish_reason=tool_calls,
        # before the former guard rejection (760 SDK2.33; CI SDK2.54 separate).
        return {"id": "chat_contract", "object": "chat.completion.chunk", "created": 1796652895,
                "model": self.claims["model"], "choices": [{"index": 0, "delta": {}}],
                "usage": {"completion_tokens": 10, "prompt_tokens": 10, "total_tokens": 20, "cost": 7.5e-6}}

    def sdk_deepseek_usage_footer(self):
        # Actual protected R2 adapter capture 3b8bec83 (760/LiteLLM1.105.1).
        # Only id/model are rebound to this test's existing signed round.
        value = self.sdk_usage_footer()
        value["choices"][0].update(finish_reason=None, logprobs=None)
        value["choices"][0]["delta"] = dict.fromkeys(
            ("provider_specific_fields", "content", "role", "function_call", "tool_calls", "audio"))
        value["usage"] = {"completion_tokens": 5, "prompt_tokens": 10, "total_tokens": 15,
            "completion_tokens_details": {"accepted_prediction_tokens": None, "audio_tokens": None,
                "reasoning_tokens": 0, "rejected_prediction_tokens": None, "text_tokens": 5,
                "image_tokens": None, "video_tokens": None}, "prompt_tokens_details": None, "cost": 4.5e-6}
        return value

    def sdk_declared_usage_footer(self):
        # Exact pinned Usage/PromptTokensDetailsWrapper schema, including the
        # native cached_tokens=0 case that materializes nullable modality keys.
        value = self.sdk_deepseek_usage_footer()
        value["usage"]["prompt_tokens_details"] = {
            "cached_tokens": 0, "audio_tokens": None, "text_tokens": None,
            "image_tokens": None, "video_tokens": None, "web_search_requests": 0,
            "google_maps_grounding_requests": 0, "tool_use_tokens": 0,
            "character_count": 0, "image_count": 0, "query_count": 0,
            "cache_write_tokens": 2, "cache_creation_tokens": 2,
            "video_length_seconds": 0.5, "audio_length_seconds": 0.0,
            "cache_creation_token_details": {"ephemeral_5m_input_tokens": 2, "ephemeral_1h_input_tokens": None},
            "cached_tokens_details": {"text_tokens": 0, "audio_tokens": None, "image_tokens": 0}}
        value["usage"]["server_tool_use"] = {
            "web_search_requests": 0, "tool_search_requests": None, "browser_open_requests": 0}
        return value

    def test_observed_sdk_usage_footer_is_finite_in_guard_and_consumer(self):
        guard, _, _, _ = self.guardrail()
        footer = self.sdk_usage_footer()
        nullable = copy.deepcopy(footer)
        nullable.update(system_fingerprint=None, provider_specific_fields=None)
        nullable["choices"][0].update(finish_reason=None, logprobs=None)
        nullable["choices"][0]["delta"] = dict.fromkeys(
            ("provider_specific_fields", "content", "role", "function_call", "tool_calls", "audio"))
        nullable["usage"].update(completion_tokens_details=None, prompt_tokens_details=None)
        captured = self.sdk_deepseek_usage_footer()
        nullable_details = copy.deepcopy(captured)
        nullable_details["usage"]["completion_tokens_details"] = dict.fromkeys(
            captured["usage"]["completion_tokens_details"])
        nullable_details["usage"]["prompt_tokens_details"] = {"cached_tokens": None, "audio_tokens": None}
        declared = self.sdk_declared_usage_footer()
        null_cost = copy.deepcopy(declared)
        null_cost["usage"]["cost"] = None  # Declared Usage.cost is Optional[float].
        for value in (footer, nullable, captured, nullable_details, declared, null_cost, {**footer, "choices": []}):
            self.assertTrue(native.native_usage_only_tail(value))
            self.assertTrue(guard._usage_only_tail(value))
        rejected = []
        rejected.extend(({**footer, "usage": None}, {**footer, "usage": {"cost": None}}))
        for counter in ("prompt_tokens", "completion_tokens", "total_tokens"):
            for bad in (None, True, False, -1, 0.5, "0", float("nan"), float("inf")):
                value = copy.deepcopy(footer)
                value["usage"][counter] = bad
                rejected.append(value)
        for field, names in (("completion_tokens_details", captured["usage"]["completion_tokens_details"]),
                             ("prompt_tokens_details", ("cached_tokens", "audio_tokens"))):
            for name in names:
                for bad in (True, False, -1, 0.0, "0", float("nan"), float("inf")):
                    value = copy.deepcopy(footer)
                    value["usage"][field] = {name: bad}
                    rejected.append(value)
            value = copy.deepcopy(footer)
            value["usage"][field] = {"unknown_nullable": None}
            rejected.append(value)
        prompt = declared["usage"]["prompt_tokens_details"]
        for name in ("text_tokens", "image_tokens", "video_tokens", "web_search_requests",
                     "google_maps_grounding_requests", "tool_use_tokens", "character_count",
                     "image_count", "query_count", "cache_write_tokens", "cache_creation_tokens",
                     "audio_length_seconds", "video_length_seconds"):
            for bad in (True, False, -1, "0", float("nan"), float("inf"), -float("inf")):
                value = copy.deepcopy(declared)
                value["usage"]["prompt_tokens_details"][name] = bad
                rejected.append(value)
        for path, names in ((('server_tool_use',), ("web_search_requests", "tool_search_requests", "browser_open_requests")),
                            (('prompt_tokens_details', 'cache_creation_token_details'), ("ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens")),
                            (('prompt_tokens_details', 'cached_tokens_details'), ("text_tokens", "audio_tokens", "image_tokens"))):
            for name in (*names, "unknown_nullable"):
                for bad in ((None,) if name == "unknown_nullable" else (True, False, -1, 0.5, "0", float("nan"), float("inf"))):
                    value = copy.deepcopy(declared)
                    container = value["usage"]
                    for key in path:
                        container = container[key]
                    container[name] = bad
                    rejected.append(value)
            value = copy.deepcopy(declared)
            container = value["usage"]
            for key in path[:-1]:
                container = container[key]
            container[path[-1]] = "not a counter object"
            rejected.append(value)
        for cost_value in (True, False, float("nan"), float("inf"), -float("inf"), -1):
            value = copy.deepcopy(footer)
            value["usage"]["cost"] = cost_value
            rejected.append(value)
        for delta in ({"content": ""}, {"tool_calls": []}, {"function_call": {}}, {"annotations": None}):
            value = copy.deepcopy(footer)
            value["choices"][0]["delta"] = delta
            rejected.append(value)
        for index in (True, 1):
            value = copy.deepcopy(footer)
            value["choices"][0]["index"] = index
            rejected.append(value)
        for changes in ({"finish_reason": "stop"}, {"annotations": []}):
            value = copy.deepcopy(footer)
            value["choices"][0].update(changes)
            rejected.append(value)
        rejected.extend(({**footer, "choices": footer["choices"] * 2}, {**footer, "annotations": []},
                         {**footer, "usage": {**footer["usage"], "vendor_number": 1}}, {**footer, "usage": {}}))
        for value in rejected:
            with self.subTest(value=value):
                self.assertFalse(native.native_usage_only_tail(value))
                self.assertFalse(guard._usage_only_tail(value))

    async def test_cost_accepts_observed_usage_footer_without_new_terminal_or_write(self):
        module, body = self.selected_filter()
        terminal = {"native_api": "acompletion", "id": "chat_contract", "index": 0, "finish_reason": "stop"}
        frame = {"id": "chat_contract", "object": "chat.completion.chunk",
                 "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                 "provider_specific_fields": {"corporate_anonymizer_receipt": self.signed(response_terminal=terminal)}}
        await module.provider_response(frame, **self.args(body))
        before = list(self.Chats.calls)
        footer = self.sdk_declared_usage_footer()
        self.assertIs(await module.provider_response(footer, **self.args(body)), footer)
        self.assertEqual(self.Chats.calls, before)
        self.assertTrue(self.context["terminal_accepted"])
        self.assertEqual(await module.provider_response_complete({}, **self.args(body),
            __provider_response_pending_effects__=False), {})
        with self.assertRaises(ValueError):
            await module.provider_response({**footer, "annotations": []}, **self.args(body))
        self.assertTrue(self.context["round_rejected"])
        self.assertFalse(self.context["terminal_accepted"])
        self.assertEqual(self.Chats.calls, before)
        with self.assertRaises(ValueError):
            await module.provider_response_complete({}, **self.args(body), __provider_response_pending_effects__=False)

    def test_pinned_native_usage_constructor_matches_finite_contract(self):
        try:
            from litellm.types.utils import Usage
        except ImportError:
            self.skipTest("Actual Usage interop belongs to the pinned gateway SDK qualification")
        from importlib.metadata import version
        self.assertEqual(version("litellm"), "1.105.1")
        guard, _, _, _ = self.guardrail()
        for usage in (Usage(prompt_tokens=10, completion_tokens=5, total_tokens=15,
                            prompt_tokens_details={"cached_tokens": 0}),
                      Usage(**self.sdk_declared_usage_footer()["usage"])):
            for exclude_none in (False, True):
                footer = self.sdk_deepseek_usage_footer()
                footer["usage"] = usage.model_dump(mode="json", exclude_none=exclude_none)
                self.assertTrue(guard._usage_only_tail(footer), footer["usage"])
                self.assertTrue(native.native_usage_only_tail(footer), footer["usage"])

    def test_actual_guardrail_full_cc_refusal_and_unchanged_snapshot_terminal(self):
        guard, state, _, _ = self.guardrail()
        full = {"id": "chat_contract", "choices": [{"index": 0, "finish_reason": "stop",
                                                   "message": {"refusal": "native refusal"}}]}
        self.assertIsNone(guard._response_terminal(full, state))
        self.assertTrue(state.refusal_seen)
        guard, state, _, _ = self.guardrail()
        intermediate = {"id": "chat_contract", "choices": [{"index": 0, "delta": {"content": "admitted"}, "finish_reason": None}]}
        first = guard._attach_receipt(intermediate, state)
        self.assertIn("corporate_anonymizer_receipt", first["provider_specific_fields"])
        self.assertIs(guard._attach_receipt(intermediate, state), intermediate)
        full["choices"][0]["message"] = {"content": "admitted"}
        terminal = guard._response_terminal(full, state)
        final = guard._attach_receipt(full, state, response_terminal=terminal)
        receipt = final["provider_specific_fields"]["corporate_anonymizer_receipt"]
        self.assertEqual(receipt["response_terminal"], terminal)
        provenance.verify_anonymizer_receipt(self.secret, receipt, actor_id=self.user.id,
                                             root_chat_id=self.claims["root_chat_id"])

    async def test_actual_guardrail_cc_refusal_sticky_through_empty_terminal_delta(self):
        guard, state, _, released = self.guardrail()
        def cc(refusal=None, reason=None):
            return types.SimpleNamespace(id="chat_contract", choices=[types.SimpleNamespace(index=0,
                finish_reason=reason, delta=types.SimpleNamespace(content=None, refusal=refusal, tool_calls=[]))])
        async def source():
            yield cc("native refusal")
            yield cc(reason="stop")
        result = [event async for event in guard.async_post_call_streaming_iterator_hook(None, source(), {"state": state})]
        self.assertTrue(state.refusal_seen and state.native_end_seen)
        self.assertEqual(len(released), 1)
        self.assertTrue(all("response_terminal" not in getattr(event, "provider_specific_fields", {}).get(
            "corporate_anonymizer_receipt", {}) for event in result))

    async def test_actual_guardrail_refusal_done_is_not_response_end(self):
        guard, state, _, released = self.guardrail("responses")
        async def source():
            yield {"type": "response.refusal.delta", "output_index": 0, "content_index": 0, "delta": "native refusal"}
            yield {"type": "response.refusal.done", "output_index": 0, "content_index": 0, "refusal": "native refusal"}
            yield {"type": "response.completed", "response": {"object": "response", "id": "resp_contract",
                                                               "status": "completed", "output": []}}
        result = [event async for event in guard.async_post_call_streaming_iterator_hook(None, source(), {"state": state})]
        self.assertEqual([event["type"] for event in result if event["type"] != "response.refusal.delta"],
                         ["response.refusal.done", "response.completed"])
        self.assertEqual("".join(event["delta"] for event in result if event["type"] == "response.refusal.delta"),
                         "native refusal")
        self.assertTrue(state.native_end_seen and state.refusal_seen)
        self.assertEqual(len(released), 1)
        self.assertTrue(all("response_terminal" not in event.get("provider_specific_fields", {}).get(
            "corporate_anonymizer_receipt", {}) for event in result))

    async def test_actual_guardrail_incomplete_rejects_late_content(self):
        guard, state, namespace, released = self.guardrail("responses")
        async def source():
            yield {"type": "response.incomplete", "response": {"object": "response", "id": "resp_contract",
                                                                "status": "incomplete", "output": []}}
            yield {"type": "response.output_text.delta", "output_index": 0, "content_index": 0, "delta": "late content"}
        with self.assertRaises(namespace["ContextUnavailable"]):
            async for event in guard.async_post_call_streaming_iterator_hook(None, source(), {"state": state}):
                pass
        self.assertTrue(state.round_rejected)
        self.assertEqual(len(released), 1)


    @unittest.skipUnless(os.environ.get("GOAL630_NATIVE_MIDDLEWARE"), "requires pinned native middleware source; no app import")
    async def test_actual_open_call_terminal_and_native_eof_cost_integration(self):
        # The existing native harvest/assertion code decides pending effects;
        # no test-supplied approved flag substitutes for signed admission.
        path = Path(os.environ["GOAL630_NATIVE_MIDDLEWARE"])
        tree = ast.parse(path.read_text(encoding="utf-8"))
        def find(name):
            return next(node for node in ast.walk(tree)
                        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name)
        from fastapi import HTTPException
        from starlette.responses import StreamingResponse
        for api, arguments, reason in (("chat", None, "stop"), ("chat", "{}", "tool_calls"),
                                       ("responses", None, "completed")):
            with self.subTest(api=api, arguments=arguments):
                # Every case has its own real current producer/receipt.
                self.setUp()
                module, body = self.selected_filter()
                guard, state, _, released = self.guardrail(api)
                name, call_id = "optional_args_tool", "call_open"
                if api == "chat":
                    def cc(calls, finish=None):
                        return types.SimpleNamespace(id="chat_contract", object="chat.completion.chunk",
                            choices=[types.SimpleNamespace(index=0, finish_reason=finish,
                                delta=types.SimpleNamespace(content=None, tool_calls=calls))])
                    initial = cc([types.SimpleNamespace(index=0, id=call_id,
                        function=types.SimpleNamespace(name=name, arguments=arguments))])
                    terminal = cc([], reason)
                else:
                    initial = {"type": "response.output_item.added", "output_index": 0,
                               "item": {"type": "function_call", "id": "fc_open", "call_id": call_id, "name": name,
                                        "arguments": None, "status": "in_progress"}}
                    terminal = {"type": "response.completed", "response": {"id": "resp_contract", "object": "response",
                                "status": "completed", "output": []}}
                async def source():
                    yield initial
                    yield terminal
                def plain(value):
                    if isinstance(value, types.SimpleNamespace):
                        return {key: plain(item) for key, item in vars(value).items()}
                    if isinstance(value, dict): return {key: plain(item) for key, item in value.items()}
                    if isinstance(value, list): return [plain(item) for item in value]
                    return value
                frames = [plain(event) async for event in guard.async_post_call_streaming_iterator_hook(
                    None, source(), {"state": state})]
                for event in frames:
                    await module.provider_response(event, **self.args(body))
                valid = arguments == "{}"
                self.assertEqual(bool(self.context["terminal_accepted"]), valid)
                self.assertEqual(call_id in state.protocol_calls, valid)
                self.assertEqual(len(released), 1)
                effects, events = [], []
                async def dispatch(**kwargs):
                    extra = kwargs["extra_params"]
                    events.append(("assert", extra["__provider_response_pending_effects__"]))
                    result = await module.provider_response_complete(kwargs["form_data"], **self.args(body),
                        __provider_response_pending_effects__=extra["__provider_response_pending_effects__"])
                    return result, {}
                async def flush(): events.append(("flush",))
                async def emit(value): events.append(("emit",))
                response = StreamingResponse(iter(()))
                async def close(): pass
                response.body_iterator = types.SimpleNamespace(aclose=close)
                namespace = dict(HTTPException=HTTPException, StreamingResponse=StreamingResponse, json=json,
                    JSONCodec=json, time=time, process_filter_functions=dispatch,
                    log=logging.getLogger("native-open-call-unit"), flush_pending_delta_data=flush,
                    emit_response_completion_event=emit, request=self.request, filter_context=None,
                    response=response, barrier_functions=[module], filter_extra_params={},
                    DETECT_CODE_INTERPRETER=False, continuing=False, response_usage={}, normalize_usage=lambda value: value,
                    prior_output=[], tool_calls=[], response_tool_calls=[],
                    output=[{"type": "function_call", "id": "fc_open", "call_id": call_id, "name": name,
                             "arguments": arguments or "", "status": "in_progress"}])
                stream = find("stream_body_handler").body
                last_loop = max(i for i,node in enumerate(stream) if isinstance(node,ast.AsyncFor))
                eof = ast.AsyncFunctionDef(name="actual_eof", args=ast.arguments(posonlyargs=[], args=[],
                    kwonlyargs=[], kw_defaults=[], defaults=[]), body=copy.deepcopy(stream[last_loop+1:]), decorator_list=[])
                nodes = [ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
                         find("ProviderResponseFilterError"), find("provider_response_filter_handler"), find("_split_tool_calls"), eof]
                exec(compile(ast.fix_missing_locations(ast.Module(body=copy.deepcopy(nodes), type_ignores=[])),
                             str(path), "exec"), namespace)
                async def through_native_eof():
                    await namespace["actual_eof"]()
                    # This stands for the existing outer executor, beyond the
                    # actual native pre-effects assertion under test.
                    effects.append(call_id)
                if valid:
                    await through_native_eof()
                    self.assertEqual(effects, [call_id])
                else:
                    with self.assertRaises(namespace["ProviderResponseFilterError"]):
                        await through_native_eof()
                    self.assertEqual(effects, [])
                    self.assertEqual(namespace["output"][0]["status"], "in_progress")
                self.assertEqual(events[:2], [("flush",), ("assert", True)])


if __name__ == "__main__":
    unittest.main()
