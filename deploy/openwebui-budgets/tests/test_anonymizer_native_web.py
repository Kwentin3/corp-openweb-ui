"""Projection and actor binding at the native retrieval boundary.

The actual patched loader/helper bodies are exercised by
verify_anonymizer_native_loader.py; these checks cover the small adapter.
"""
from importlib.util import find_spec, module_from_spec, spec_from_file_location
from pathlib import Path
import sys
import asyncio
import hashlib
import json
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch


HERE = Path(__file__).parents[1]


def candidate(name, path):
    spec = spec_from_file_location(name, path)
    result = module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


class NativeWebBoundTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.issuer = candidate("candidate_anonymizer_native", HERE / "anonymizer_native.py")
        self.user = SimpleNamespace(id="employee-1")
        self.request = object()
        self.config = ModuleType("open_webui.models.config")
        self.config.Config = SimpleNamespace(get=AsyncMock(return_value=0))
        self.retrieval = ModuleType("open_webui.retrieval.utils")
        self.retrieval.get_content_from_url = AsyncMock()
        self.modules = patch.dict(sys.modules, {
            self.config.__name__: self.config, self.retrieval.__name__: self.retrieval,
            "employee_budget_provenance": candidate("employee_budget_provenance", HERE / "provenance.py"),
        })
        self.modules.start()
        self.addCleanup(self.modules.stop)

    async def fetch(self, documents, content="Native complete content", **kwargs):
        self.retrieval.get_content_from_url.return_value = (content, documents)
        result = await self.issuer.native_fetch_with_links(self.request, "https://example.org/start", self.user, **kwargs)
        self.retrieval.get_content_from_url.assert_awaited_once_with(
            self.request, "https://example.org/start", user=self.user)
        return result

    async def test_same_actor_and_source_specific_native_file_ids_survive_projection(self):
        docs = [SimpleNamespace(metadata={"source": "https://example.org/one.pdf", "file_id": "file-1"}),
                SimpleNamespace(metadata={"source": "https://example.org/two.pdf", "file_id": "file-2"})]
        result = await self.fetch(docs)
        self.assertEqual(result["sources"], [doc.metadata for doc in docs])
        self.assertEqual(result["content"], "Native complete content")
        self.assertEqual(result["links"], [])

    async def test_native_dom_links_are_validated_without_scanning_prose(self):
        result = await self.fetch([SimpleNamespace(metadata={"final_source": "https://example.org/final",
            "links": ["https://example.org/report.pdf", "javascript:alert(1)", "https://a:b@example.org/",
                      "https://example.org/report.pdf"]})], content="https://not-a-link.example/")
        self.assertEqual(result["links"], ["https://example.org/report.pdf"])
        self.assertEqual(result["final_source"], "https://example.org/final")

    async def test_overflow_keeps_content_pdf_and_later_source_specific_files(self):
        links = ["https://example.org/report.pdf"] + ["https://example.org/" + str(n) for n in range(600)]
        documents = [SimpleNamespace(metadata={"links": links, "source": "https://example.org/one.pdf", "file_id": "file-1"}),
                     SimpleNamespace(metadata={"source": "https://example.org/two.pdf", "file_id": "file-2"})]
        result = await self.fetch(documents)
        self.assertEqual(result["links"], links)
        self.assertNotIn("links_truncated", result)
        self.assertNotIn("link_discovery_error", result)
        self.assertEqual(result["content"], "Native complete content")
        self.assertEqual(result["sources"], [{"source": doc.metadata["source"], "file_id": doc.metadata["file_id"]}
                                            for doc in documents])

    async def test_exactly_512_distinct_links_is_complete(self):
        links = ["https://example.org/" + str(n) for n in range(512)]
        result = await self.fetch([SimpleNamespace(metadata={"links": links + links[:2]})])
        self.assertEqual(result["links"], links)
        self.assertNotIn("links_truncated", result)

    async def test_new_pdf_after_1626_native_hrefs_is_retained_without_suffix_priority(self):
        pdf = "https://example.org/document?id=brand-new"
        links = ["https://example.org/navigation/" + str(n) for n in range(1626)] + [pdf]
        result = await self.fetch([SimpleNamespace(metadata={"links": links + [pdf]})])
        self.assertEqual(result["links"], links)
        self.assertEqual(result["links"][1626], pdf)
        self.assertEqual(result["content"], "Native complete content")
        self.assertNotIn("links_truncated", result)

    async def test_truncation_changes_only_returned_content_and_missing_user_cannot_load(self):
        self.config.Config.get.return_value = 6
        result = await self.fetch([SimpleNamespace(metadata={"source": "https://example.org/a.pdf", "file_id": "file-1"})])
        self.assertEqual(result["content"], "Native\n\n[Content truncated...]")
        self.assertEqual(result["sources"][0]["file_id"], "file-1")
        self.retrieval.get_content_from_url.reset_mock()
        with self.assertRaisesRegex(ValueError, "anonymizer_fetch_user"):
            await self.issuer.native_fetch_with_links(self.request, "https://example.org/a.pdf", None)
        self.retrieval.get_content_from_url.assert_not_awaited()


@unittest.skipUnless(find_spec("litellm"), "Pinned LiteLLM runtime required for the native provider boundary")
class NativeGuardrailWebBoundTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        from datetime import datetime
        paths = patch.object(sys, "path", [str(HERE.parent / "litellm-anonymizer"), *sys.path])
        paths.start()
        self.addCleanup(paths.stop)
        from litellm.litellm_core_utils.litellm_logging import Logging
        from litellm.proxy import proxy_server
        from guardrail import CorporateAnonymizer
        from proxy_fixture import fixture_auth, fixture_detector_spans

        self.auth_owner = fixture_auth
        self.auth_patch = patch.object(proxy_server, "user_custom_auth", fixture_auth)
        self.auth_patch.start()
        self.addCleanup(self.auth_patch.stop)
        self.guard = CorporateAnonymizer("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes",
            detector_token="synthetic-detector-token-at-least-32-bytes", allow_http_loopback=True)
        self.guard.detect_many = AsyncMock(side_effect=lambda texts, **kwargs: [
            fixture_detector_spans(text, ad_hoc_recognizers=kwargs.get("ad_hoc_recognizers", ()),
                                   context=kwargs.get("context", ())) for text in texts])
        self.owner = lambda: Logging(model="test", messages=[], stream=False, call_type="acompletion",
            start_time=datetime.now(), litellm_call_id="test", function_id="test")

    async def test_ordinary_new_native_tool_needs_no_operation_exception(self):
        from copy import deepcopy
        from litellm.caching.caching import DualCache
        from litellm.proxy._types import UserAPIKeyAuth
        from guardrail import _release
        from proxy_fixture import PERSON, stamp_fixture_scope

        name = "summarize_vendor_records"
        spec = {"name": name, "description": "Native administrative tool contract", "parameters": {
            "type": "object", "properties": {"counterparty": {"type": "string"},
                "mode": {"type": "string", "enum": ["summary"]}}}}
        for api in ("chat", "responses"):
            with self.subTest(api=api):
                auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
                tool = {"type": "function", "function": spec} if api == "chat" else {"type": "function", **spec}
                digest = self.auth_owner.anonymizer_tool_digest(tool)
                auth._fixture_anonymizer_scope.update(operations={}, schema_roles={name: {
                    "name": True, "public_schema": True, "schema_digest": digest}})
                data = {"model": "test", "tools": [deepcopy(tool)], "litellm_logging_obj": self.owner(),
                    "messages" if api == "chat" else "input": [{"role": "user", "content": PERSON}]}
                await self.guard.async_pre_call_hook(auth, DualCache(), data, "acompletion" if api == "chat" else "aresponses")
                try:
                    self.assertEqual(data["tools"], [tool])
                    state = data["litellm_logging_obj"]._corp_anonymizer_request
                    arguments = json.loads(self.guard._arguments(json.dumps({"counterparty": PERSON, "mode": "summary"}),
                        state, name=name))
                    self.assertNotEqual(arguments["counterparty"], PERSON)
                    self.assertEqual(state.restore(arguments["counterparty"]), PERSON)
                    self.assertEqual(arguments["mode"], "summary")
                    self.assertEqual(state.scope["operations"], {})
                finally:
                    _release(data)

    async def test_unknown_local_guide_selector_is_masked_after_cold_history_restore(self):
        from litellm.caching.caching import DualCache
        from litellm.proxy._types import UserAPIKeyAuth
        from anonymizer_context import Session
        from guardrail import CorporateAnonymizer, _release
        from proxy_fixture import stamp_fixture_scope

        for key, value in (("anonymizer_opaque_bindings", lambda _: []),
                           ("anonymizer_arguments_digest", Session._arguments_digest)):
            owner = patch.object(self.auth_owner, key, value, create=True)
            owner.start()
            self.addCleanup(owner.stop)
        name, selector = "load_officecli_skill", "Иванов Иван Иванович"
        tool = {"type": "function", "name": name, "parameters": {"type": "object",
            "properties": {"skill": {"type": "string"}, "path": {"type": "string"}}}}
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        scope = auth._fixture_anonymizer_scope
        digest = self.auth_owner.anonymizer_tool_digest(tool)
        scope.update(chat_id=scope["context_id"], message_id="answer", call_id="dispatch", model="test",
            saved_checkpoint=True, continuity="new", schema_roles={name: {
                "name": True, "public_schema": True, "schema_digest": digest}},
            operations={name: {"operation": "office_skill", "tool_id": "server:officecli", "schema_digest": digest}})
        data = {"model": "test", "store": False, "tools": [tool], "litellm_logging_obj": self.owner(),
            "input": [{"role": "user", "content": "Read the local guide."}]}
        await self.guard.async_pre_call_hook(auth, DualCache(), data, "aresponses")
        try:
            state = data["litellm_logging_obj"]._corp_anonymizer_request
            marker = state.token(selector, "PER")
            raw = json.dumps({"skill": selector})
            served = self.guard._arguments(raw, state, name=name)
            self.assertEqual(json.loads(served), {"skill": selector})  # Local dispatch only.
            self.guard._record_protocol(state, "call", name, raw)
            saved, = state.session.raw_calls.values()
            self.assertEqual(json.loads(saved["raw_arguments"]), {"skill": marker})
            checkpoint = state.session.checkpoint(state.checkpoint_producer, inventory=state.active_inventory)
            scope.update(message_id="next", call_id="next", continuity="existing", inventory=[marker],
                protocol_calls=state.protocol_calls, operations={}, schema_roles={},
                checkpoints=[{"receipt": {"producer": state.checkpoint_producer}, "checkpoint": checkpoint}])
        finally:
            _release(data)
        cold = CorporateAnonymizer("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes",
            detector_token="synthetic-detector-token-at-least-32-bytes", allow_http_loopback=True)
        cold.detect_many = self.guard.detect_many
        replay = {"model": "test", "store": False, "litellm_logging_obj": self.owner(), "input": [
            {"type": "function_call", "name": name, "call_id": "call", "arguments": served},
            {"type": "function_call_output", "call_id": "call", "output": "Unknown native guide: " + selector}]}
        await cold.async_pre_call_hook(auth, DualCache(), replay, "aresponses")
        try:
            self.assertEqual(replay["input"][0]["arguments"], saved["raw_arguments"])
            self.assertEqual(replay["input"][1]["output"], "Unknown native guide: " + marker)
        finally:
            _release(replay)

    async def test_retained_research_packet_uses_complete_native_result_mapping(self):
        import os
        from copy import deepcopy
        from guardrail import ResponsesInputHandler

        path = os.environ.get("GOAL623_FROZEN_ROUTER")
        if not path:
            self.skipTest("Retained private Research packet supplied only for offline acceptance")
        raw = Path(path).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), "b23d0f3959617090b809451ce68453a28b3f0c60f30766bc2a47218faba87e40")
        packet = json.loads(raw)
        before = deepcopy(packet)
        self.assertEqual((len(packet["input"]), len(packet["tools"])), (19, 42))
        output = next(item for item in reversed(packet["input"]) if item.get("type") == "function_call_output")
        permission = {"kind": "research_fetch", "text_sha256": hashlib.sha256(output["output"].encode()).hexdigest()}
        state = SimpleNamespace(api="responses", scope={"trusted_inputs": {output["call_id"]: permission}, "protocol_calls": {}})
        extracted = ResponsesInputHandler()._extract_guardrail_inputs(packet, packet["input"], ())
        trusted = self.guard._native_result_text_permissions(extracted.inputs, packet, state)
        self.assertEqual(list(trusted.values()), [permission])
        self.assertEqual(state.native_results, (("research_fetch", json.loads(output["output"])),))
        self.assertTrue(packet == before, "Native result admission must retain the complete packet and all controls")

    async def test_complete_native_fetch_qualifies_unknown_late_url_and_masks_all_values(self):
        from urllib.parse import quote, unquote
        from litellm.caching.caching import DualCache
        from litellm.proxy._types import UserAPIKeyAuth
        from anonymizer_context import ContextUnavailable, MARKER
        from guardrail import _release
        from proxy_fixture import COMPANY, PERSON, stamp_fixture_scope

        for api in ("chat", "responses"):
            with self.subTest(api=api):
                auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
                scope = auth._fixture_anonymizer_scope
                pdf = "https://example.test/download?name=" + quote(COMPANY + "_policy") + "&document=17"
                decoy = "https://example.test/private/" + quote(COMPANY + "_not-a-native-link")
                links = ["https://example.test/navigation/" + str(index) for index in range(1626)] + [pdf]
                source = {"content": "Useful policy section. " * 4000 + COMPANY + " / " + PERSON + " / " + decoy,
                          "links": links, "final_source": "https://example.test/disclosure"}
                text = json.dumps(source, ensure_ascii=False)
                spec = {"name": "fetch_url", "parameters": {"type": "object", "properties": {"url": {"type": "string"}}}}
                tool = {"type": "function", "function": spec} if api == "chat" else {"type": "function", **spec}
                digest = self.auth_owner.anonymizer_tool_digest(tool)
                legacy = [hashlib.sha256(("https://prior.test/" + str(n)).encode()).hexdigest() for n in range(512)]
                operation = {"operation": "research_fetch", "schema_digest": digest}
                scope.update(url_hashes=legacy, trusted_inputs={"native-read": {"kind": "research_fetch",
                    "text_sha256": hashlib.sha256(text.encode()).hexdigest()}}, operations={"fetch_url": operation},
                    schema_roles={"fetch_url": {"name": True, "public_schema": True, "schema_digest": digest}})
                field = "content" if api == "chat" else "output"
                message = ({"role": "tool", "tool_call_id": "native-read"} if api == "chat"
                           else {"type": "function_call_output", "call_id": "native-read"})
                def request(body):
                    return {"model": "test", "tools": [tool], "litellm_logging_obj": self.owner(),
                            "messages" if api == "chat" else "input": [{**message, field: body}]}
                call = "acompletion" if api == "chat" else "aresponses"
                data = request(text)
                await self.guard.async_pre_call_hook(auth, DualCache(), data, call)
                try:
                    result = json.loads(data.get("messages", data.get("input"))[0][field])
                    state = data["litellm_logging_obj"]._corp_anonymizer_request
                    self.assertEqual(result["content"].count("Useful policy section."), 4000)
                    self.assertEqual(len(result["links"]), 1627)
                    self.assertEqual(result["links"][:1626], links[:1626])
                    self.assertNotIn(COMPANY, unquote(json.dumps(result, ensure_ascii=False)))
                    self.assertNotIn(PERSON, result["content"])
                    masked = result["links"][1626]
                    self.assertNotEqual(masked, pdf)
                    self.assertIsNotNone(MARKER.search(masked))
                    self.assertEqual(json.loads(self.guard._arguments(json.dumps({"url": masked}), state,
                        name="fetch_url")), {"url": pdf})
                    self.assertEqual(state.scope["url_hashes"], legacy)
                    for guessed in (masked + "&extra=1", state.session.mask_known(decoy)):
                        with self.assertRaises(ContextUnavailable):
                            self.guard._arguments(json.dumps({"url": guessed}), state, name="fetch_url")
                    state.scope["operations"] = {}
                    self.assertNotIn(pdf, self.guard._arguments(json.dumps({"url": masked}), state, name="fetch_url"))
                finally:
                    _release(data)
                for changed in (text + " ", text.replace("document=17", "document=18"),
                                text.replace("Useful policy", "Altered policy", 1)):
                    with self.assertRaisesRegex(ContextUnavailable, "результат чтения файла изменён"):
                        await self.guard.async_pre_call_hook(auth, DualCache(), request(changed), call)
                scope["trusted_inputs"] = {}
                scope["operations"] = {"fetch_url": operation}
                plain = request(text)
                await self.guard.async_pre_call_hook(auth, DualCache(), plain, call)
                try:
                    state = plain["litellm_logging_obj"]._corp_anonymizer_request
                    masked = json.loads(plain.get("messages", plain.get("input"))[0][field])["links"][1626]
                    with self.assertRaises(ContextUnavailable):
                        self.guard._arguments(json.dumps({"url": masked}), state, name="fetch_url")
                finally:
                    _release(plain)


if __name__ == "__main__":
    unittest.main()
