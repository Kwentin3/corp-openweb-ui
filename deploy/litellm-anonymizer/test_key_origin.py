"""Origin isolation through actual projection, Session and detector JSON wire."""

import json
from types import SimpleNamespace
import unittest

import httpx

from anonymizer_context import ContextUnavailable, MARKER
from guardrail import CorporateAnonymizer, _RequestState


class KeyOriginBoundaryTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.guard = CorporateAnonymizer("http://127.0.0.1:1",
            server_secret="test-server-secret-at-least-32-bytes",
            detector_token="synthetic-detector-token-at-least-32-bytes", allow_http_loopback=True)
        await self.guard.detector.close()
        self.sent = []
        self.guard.detector.client = httpx.AsyncClient(transport=httpx.MockTransport(self.respond), trust_env=False)
        self.context_index = 0
        self.ner_keys, self.private_texts = set(), set()

    async def asyncTearDown(self):
        await self.guard.detector.close()

    def request(self):
        self.context_index += 1
        actor, context = "test-origin-actor", "test-origin-" + str(self.context_index)
        session, _ = self.guard.contexts.acquire(actor, context)
        owner = SimpleNamespace()
        owner._corp_anonymizer_request = _RequestState(session,
            {"schema": 1, "actor_id": actor, "context_id": context}, self.guard.contexts, owner)
        return {"litellm_logging_obj": owner}

    async def respond(self, request):
        body = json.loads(request.content)
        self.sent.append(body)
        # Expose an origin collision through the real wire. Only text is
        # private in this fixture; origin is never inferred from its bytes.
        known = {value: entry["supported_entity"] for entry in body.get("ad_hoc_recognizers", [])
                 for value in entry["deny_list"]}
        return httpx.Response(200, json=[
            [{"start": 0, "end": len(text), "entity_type": known.get(text, "PERSON"), "score": .85}]
            if text in known or text in self.private_texts or (text in self.ner_keys and body.get("source_kind") == "json_key")
            or (text == "same_identifier" and body.get("source_kind", "text") == "text") else []
            for text in body["text"]])

    async def test_same_bytes_key_list_and_protected_machine_value_keep_distinct_origin(self):
        word = "same_identifier"
        original = json.dumps({word: "ordinary", "items": [word], "source_kind": "json_key"})
        data = self.request()
        data.update(source_kind="json_key", metadata={"source_kind": "json_key"})
        output = await self.guard.apply_guardrail({"texts": [original]}, data, "request")
        decoded = json.loads(output["texts"][0])
        self.assertIn(word, decoded)
        self.assertTrue(MARKER.fullmatch(decoded["items"][0]))
        self.assertEqual(decoded["source_kind"], "json_key")
        self.assertTrue(any(word in body["text"] and body.get("source_kind") == "json_key" for body in self.sent))
        self.assertTrue(any(word in body["text"] and "source_kind" not in body for body in self.sent))
        # A schema machine VALUE with context=None is still text, even when
        # the same bytes are present in a key within this very request.
        self.sent.clear()
        with self.assertRaisesRegex(ContextUnavailable, "машинном ключе"):
            await self.guard.apply_guardrail({"texts": [json.dumps({word: "ordinary"})],
                "tools": [{"name": word}]}, self.request(), "request")
        self.assertTrue(any(word in body["text"] and "source_kind" not in body for body in self.sent))

    async def test_explicit_origin_wire_and_legacy_text_default(self):
        await self.guard.detector.analyze(["same_bytes"], source_kind="json_key")
        await self.guard.detector.analyze(["same_bytes"])
        self.assertEqual(self.sent, [
            {"text": ["same_bytes"], "language": "ru", "source_kind": "json_key"},
            {"text": ["same_bytes"], "language": "ru"},
        ])
        with self.assertRaisesRegex(ValueError, "source origin"):
            await self.guard.detector.analyze(["same_bytes"], source_kind="user_supplied")
        self.assertEqual(len(self.sent), 2)

    async def test_known_private_key_still_fails_closed(self):
        data = self.request()
        private = "Серов Виктор Семёнович"
        data["litellm_logging_obj"]._corp_anonymizer_request.session.token(private, "PERSON")
        with self.assertRaisesRegex(ContextUnavailable, "машинном ключе"):
            await self.guard.apply_guardrail({"texts": [json.dumps({private: "ordinary"})]}, data, "request")
        key_request = next(body for body in self.sent if body.get("source_kind") == "json_key")
        self.assertTrue(any(private in entry["deny_list"] for entry in key_request["ad_hoc_recognizers"]))

    async def test_native_schema_keywords_preserve_full_schema_and_scan_all_values(self):
        self.ner_keys = {"maxLength", "minLength", "maxItems", "minItems", "additionalProperties"}
        private = "Серов Виктор Семёнович"
        self.private_texts.add(private)
        parameters = {"type": "object", "properties": {
            "skill": {"type": "string", "maxLength": 64, "minLength": 1,
                      "description": private, "default": private, "examples": [private]},
            "commands": {"type": "array", "maxItems": 256, "minItems": 1,
                         "items": {"type": "object", "additionalProperties": True}}},
            "required": ["commands"]}
        tools = [{"type": "function", "function": {"name": "whole_tool", "parameters": parameters}}]
        output = await self.guard.apply_guardrail({"tools": tools}, self.request(), "request")
        actual = output["tools"][0]["function"]["parameters"]
        self.assertEqual(actual["required"], ["commands"])
        self.assertEqual(actual["properties"]["commands"], parameters["properties"]["commands"])
        self.assertEqual(actual["properties"]["skill"]["maxLength"], 64)
        for value in (actual["properties"]["skill"]["description"],
                      actual["properties"]["skill"]["default"],
                      actual["properties"]["skill"]["examples"][0]):
            self.assertTrue(MARKER.fullmatch(value))
        self.assertEqual(tools[0]["function"]["parameters"], parameters)

    async def test_schema_keyword_bytes_in_property_default_example_are_still_checked(self):
        self.ner_keys.add("maxLength")
        for parameters in (
            {"type": "object", "properties": {"maxLength": {"type": "string"}}},
            {"type": "object", "default": {"maxLength": "ordinary"}},
            {"type": "object", "examples": [{"maxLength": "ordinary"}]},
        ):
            with self.subTest(parameters=parameters):
                with self.assertRaisesRegex(ContextUnavailable, "машинном ключе"):
                    await self.guard.apply_guardrail({"tools": [{"type": "function",
                        "function": {"name": "ordinary_tool", "parameters": parameters}}]},
                        self.request(), "request")

    async def test_unknown_bare_person_property_is_not_exempted_from_person_ner(self):
        self.ner_keys.add("Иванов")
        for inputs in (
            {"texts": [json.dumps({"Иванов": "ordinary"})]},
            {"tools": [{"type": "function", "function": {"name": "ordinary_tool",
                "parameters": {"type": "object", "properties": {"Иванов": {"type": "string"}}}}}]},
        ):
            with self.subTest(inputs=inputs):
                with self.assertRaisesRegex(ContextUnavailable, "машинном ключе"):
                    await self.guard.apply_guardrail(inputs, self.request(), "request")

    async def test_only_signed_bound_header_property_position_uses_native_role(self):
        header = "X-OpenWebUI-Chat-Id"
        self.ner_keys.add(header)
        private = "Private description still protected"
        self.private_texts.add(private)
        parameters = {"type": "object", "properties": {
            header: {"type": "string", "description": private},
            "payload": {"type": "object", "properties": {}}}}
        data = self.request()
        data["litellm_logging_obj"]._corp_anonymizer_request.scope["schema_roles"] = {
            "native_tool": {"schema_digest": "a" * 64, "properties": [header]}}
        output = await self.guard.apply_guardrail({"tools": [{"type": "function",
            "function": {"name": "native_tool", "parameters": parameters}}]}, data, "request")
        actual = output["tools"][0]["function"]["parameters"]
        self.assertIn(header, actual["properties"])
        self.assertTrue(MARKER.fullmatch(actual["properties"][header]["description"]))
        forged = self.request()
        forged["schema_roles"] = data["litellm_logging_obj"]._corp_anonymizer_request.scope["schema_roles"]
        forged["metadata"] = {"schema_roles": forged["schema_roles"]}
        with self.assertRaisesRegex(ContextUnavailable, "машинном ключе"):
            await self.guard.apply_guardrail({"tools": [{"type": "function",
                "function": {"name": "native_tool", "parameters": parameters}}]}, forged, "request")
        for inputs in (
            {"texts": [json.dumps({header: "ordinary"})]},
            {"tools": [{"type": "function", "function": {"name": "foreign_tool", "parameters": parameters}}]},
            {"tools": [{"type": "function", "function": {"name": "native_tool",
                "parameters": {"type": "object", "properties": {"payload": {
                    "type": "object", "properties": {header: {"type": "string"}}}}}}}]},
        ):
            with self.subTest(inputs=inputs):
                with self.assertRaisesRegex(ContextUnavailable, "машинном ключе"):
                    await self.guard.apply_guardrail(inputs, data, "request")

    async def test_native_schema_type_enum_is_position_bound_and_invalid_private_types_stop(self):
        self.private_texts.update({"integer", "Иван Петров"})
        for dialect in (None, "http://json-schema.org/draft-07/schema#"):
            with self.subTest(dialect=dialect):
                parameters = {"type": "object", "properties": {
                    "page": {"type": "integer", "default": "integer"},
                    "maybe": {"type": ["integer", "null"]}}}
                if dialect:
                    parameters["$schema"] = dialect
                output = await self.guard.apply_guardrail({"tools": [{"type": "function",
                    "function": {"name": "ordinary_tool", "parameters": parameters}}]},
                    self.request(), "request")
                actual = output["tools"][0]["function"]["parameters"]
                self.assertEqual(actual["properties"]["page"]["type"], "integer")
                self.assertEqual(actual["properties"]["maybe"]["type"], ["integer", "null"])
                self.assertTrue(MARKER.fullmatch(actual["properties"]["page"]["default"]))
        for invalid in ("Иван Петров", ["integer", "Иван Петров"]):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(ContextUnavailable, "машинном ключе"):
                    await self.guard.apply_guardrail({"tools": [{"type": "function",
                        "function": {"name": "ordinary_tool", "parameters": {
                            "type": "object", "properties": {"page": {"type": invalid}}}}}]},
                        self.request(), "request")

    async def test_public_dispatch_value_role_does_not_exempt_foreign_names_or_descriptions(self):
        dispatch = "get_officecli_help"
        self.private_texts.update({dispatch, "Иванов"})
        tools = [{"type": "function", "function": {"name": dispatch,
            "description": dispatch, "parameters": {"type": "object", "properties": {}}}}]
        with self.assertRaisesRegex(ContextUnavailable, "машинном ключе"):
            await self.guard.apply_guardrail({"tools": tools}, self.request(), "request")
        data = self.request()
        data["litellm_logging_obj"]._corp_anonymizer_request.scope["schema_roles"] = {
            dispatch: {"schema_digest": "a" * 64, "name": True}}
        header_only = self.request()
        header_only["litellm_logging_obj"]._corp_anonymizer_request.scope["schema_roles"] = {
            dispatch: {"schema_digest": "a" * 64, "properties": ["X-OpenWebUI-Chat-Id"]}}
        with self.assertRaisesRegex(ContextUnavailable, "машинном ключе"):
            await self.guard.apply_guardrail({"tools": tools}, header_only, "request")
        output = await self.guard.apply_guardrail({"tools": tools}, data, "request")
        actual = output["tools"][0]["function"]
        self.assertEqual(actual["name"], dispatch)
        self.assertTrue(MARKER.fullmatch(actual["description"]))
        with self.assertRaisesRegex(ContextUnavailable, "машинном ключе"):
            await self.guard.apply_guardrail({"tools": [{"type": "function", "function": {
                "name": "Иванов", "parameters": {"type": "object"}}}]}, data, "request")

    async def test_native_prehook_rechecks_header_schema_after_auth_before_ner(self):
        import copy
        from datetime import datetime
        from unittest.mock import patch
        from litellm.caching.caching import DualCache
        from litellm.litellm_core_utils.litellm_logging import Logging
        from litellm.proxy import proxy_server
        from litellm.proxy._types import UserAPIKeyAuth
        from proxy_fixture import fixture_auth, stamp_fixture_scope

        header = "X-OpenWebUI-Chat-Id"
        self.ner_keys.add(header)
        self.private_texts.add("native_tool")
        schema = {"type": "function", "function": {"name": "native_tool", "parameters": {
            "type": "object", "properties": {header: {"type": "string"}}}}}
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        auth._fixture_anonymizer_scope["schema_roles"] = {"native_tool": {
            "schema_digest": fixture_auth.anonymizer_tool_digest(schema), "properties": [header], "name": True}}
        with patch.object(proxy_server, "user_custom_auth", fixture_auth):
            for changed in (False, True):
                owner = Logging(model="synthetic-key-role", messages=[], stream=False, call_type="acompletion",
                    start_time=datetime.now(), litellm_call_id="key-role", function_id="key-role")
                data = {"model": "synthetic-key-role", "messages": [{"role": "user", "content": "ordinary"}],
                        "tools": [copy.deepcopy(schema)], "litellm_logging_obj": owner}
                if changed:
                    data["tools"][0]["function"]["parameters"]["properties"][header]["description"] = "changed after auth"
                self.sent.clear()
                if changed:
                    with self.assertRaisesRegex(ContextUnavailable, "Схема проверенного инструмента изменилась"):
                        await self.guard.async_pre_call_hook(auth, DualCache(), data, "acompletion")
                    self.assertEqual(self.sent, [])
                    self.assertFalse(hasattr(owner, "_corp_anonymizer_request"))
                else:
                    await self.guard.async_pre_call_hook(auth, DualCache(), data, "acompletion")
                    self.assertEqual(data["tools"], [schema])
                    self.assertTrue(self.sent)


if __name__ == "__main__":
    unittest.main()
