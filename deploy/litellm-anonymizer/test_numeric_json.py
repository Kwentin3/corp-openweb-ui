"""Numeric JSON types through actual guardrail/Session and fixed detector DTOs."""
import json
from types import SimpleNamespace
import unittest

import httpx

from anonymizer_context import ContextUnavailable, MARKER, Session
from guardrail import CorporateAnonymizer, _PendingToken, _RequestState


class NumericJsonBoundaryTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.secret = "numeric-test-secret-at-least-32-bytes"
        self.token = "numeric-test-detector-token-at-least-32-bytes"
        self.guard = CorporateAnonymizer("http://127.0.0.1:1", server_secret=self.secret,
            detector_token=self.token, allow_http_loopback=True)
        await self.guard.detector.close()
        self.guard.detector.client = httpx.AsyncClient(transport=httpx.MockTransport(self.respond),
            trust_env=False, headers={"Authorization": "Bearer " + self.token})
        self.sent, self.detected = [], {}
        self.session, _ = self.guard.contexts.acquire("actor", "numeric-root")
        self.owner = SimpleNamespace()
        self.scope = {"schema": 1, "actor_id": "actor", "context_id": "numeric-root"}
        self.owner._corp_anonymizer_request = _RequestState(self.session, self.scope, self.guard.contexts, self.owner)
        self.request = {"litellm_logging_obj": self.owner}

    async def asyncTearDown(self):
        await self.guard.detector.close()
        if hasattr(self.owner, "_corp_anonymizer_request"):
            self.guard.contexts.release("actor", "numeric-root", self.session)

    def sensitive(self, value, context=(), *, start=0, end=None):
        text = str(value)
        self.detected[(text, tuple(context))] = [{"start": start, "end": len(text) if end is None else end,
            "entity_type": "INN_RU", "score": 1.0}]

    def respond(self, request):
        self.assertEqual(request.headers["authorization"], "Bearer " + self.token)
        body = json.loads(request.content)
        self.sent.append(body)
        context = tuple(body.get("context", ()))
        return httpx.Response(200, json=[self.detected.get((text, context), [])
            if body.get("source_kind", "text") == "text" else [] for text in body["text"]], request=request)

    async def mask(self, value, *, ascii=False):
        original = json.dumps(value, ensure_ascii=ascii)
        output = await self.guard.apply_guardrail({"texts": [original]}, self.request, "request")
        return original, output["texts"][0]

    async def restore(self, text):
        output = await self.guard.apply_guardrail({"texts": [text]}, self.request, "response")
        return json.loads(output["texts"][0])

    async def test_same_values_int_float_and_strings_keep_base_and_occurrence_type(self):
        original = {"inn": 1234567890, "inn_string": "1234567890", "floating": 1234567890.0,
            "float_string": "1234567890.0", "price": 185.5, "amount": 44520, "bool": True, "null": None}
        for key in ("inn", "inn_string", "floating", "float_string"):
            self.sensitive(original[key], [key])
        _, text = await self.mask(original)
        hidden = json.loads(text)
        self.assertEqual(hidden["inn"], hidden["inn_string"][:-2] + "|jint]]")
        self.assertEqual(hidden["floating"], hidden["float_string"][:-2] + "|jfloat]]")
        after = await self.restore(text)
        self.assertEqual(after, original)
        for key in original:
            self.assertIs(type(after[key]), type(original[key]))
        wire = next(body for body in self.sent if body.get("context") == ["inn"])
        self.assertEqual(wire, {"text": ["1234567890"], "language": "ru", "context": ["inn"], "public_occurrences": True})

    async def test_partial_number_is_atomic_without_orphan_partial_markers(self):
        self.sensitive(1234567890, ["inn"], start=2, end=8)
        _, text = await self.mask({"inn": 1234567890})
        marker = json.loads(text)["inn"]
        self.assertEqual(MARKER.fullmatch(marker)["json_type"], "jint")
        self.assertEqual(set(self.session.values.values()), {"1234567890"})
        self.assertEqual(len(self.session.values), 1)
        self.assertEqual(await self.restore(text), {"inn": 1234567890})

    async def test_no_spans_preserve_ordinary_numbers_and_do_not_issue_markers(self):
        value = {"order_id": 1234567890, "date": "2026-12-14", "price": 185.5, "amount": 44520, "bool": True, "null": None}
        original, text = await self.mask(value)
        self.assertEqual(text, original)
        self.assertEqual(self.session.values, {})
        after = await self.restore(text)
        self.assertEqual(after, value)
        for key in value:
            self.assertIs(type(after[key]), type(value[key]))

    async def test_nested_array_unicode_key_and_escaped_source_roundtrip(self):
        value = {"nested": [1234567890, {"инн": 1234567890, "text": "Иван 😀 \\\""}, [False, None, 42], "1234567890"]}
        self.sensitive(1234567890)
        self.sensitive(1234567890, ["инн"])
        original, text = await self.mask(value, ascii=True)
        self.assertIn("\\u0438", original)
        after = await self.restore(text)
        self.assertIs(type(after["nested"][0]), int)
        self.assertIs(type(after["nested"][1]["инн"]), int)
        self.assertIs(type(after["nested"][3]), str)
        self.assertEqual(after, value)

    async def test_known_numeric_repetition_keeps_plain_base_and_protects_order_id(self):
        self.sensitive(1234567890, ["inn"])
        await self.mask({"inn": 1234567890})
        self.sent.clear()
        self.sensitive(1234567890, ["order_id"])
        _, text = await self.mask({"inn": 1234567890, "order_id": 1234567890})
        hidden = json.loads(text)
        self.assertTrue(hidden["inn"].endswith("|jint]]"))
        self.assertEqual(hidden["order_id"], hidden["inn"])
        wire = next(body for body in self.sent if body.get("context") == ["order_id"])
        self.assertIn({"supported_entity": "INN", "supported_language": "ru", "deny_list": ["1234567890"]},
                      wire["ad_hoc_recognizers"])
        restored = await self.restore(text)
        self.assertIs(type(restored["order_id"]), int)
        self.assertEqual(restored["order_id"], 1234567890)
        base = self.session.token("1234567890", "INN_RU")
        self.assertEqual(self.session.mask_known("1234567890"), base)

    async def test_same_pass_closes_dynamic_strings_without_changing_numeric_field_decision(self):
        company, phone = '\u041e\u041e\u041e "\u0420\u043e\u043c\u0430\u0448\u043a\u0430"', '+7 (495) 123-45-67'
        first = company + " / " + phone
        self.detected[(first, ("party",))] = [
            {"start": len(company) + 3, "end": len(first), "entity_type": "PHONE_NUMBER", "score": 1.0},
        ]
        self.sensitive(1234567890, ["inn"])
        value = {"party": first, "xml": "<w:t>" + first + "</w:t>",
            "inn": 1234567890, "order_id": 1234567890, "amount": 60_000, "active": True, "optional": None}
        _, text = await self.mask(value)
        hidden = json.loads(text)
        self.assertIn(company, hidden["xml"])
        self.assertNotIn(phone, hidden["xml"])
        self.assertTrue(hidden["xml"].startswith("<w:t>"))
        self.assertTrue(hidden["xml"].endswith("</w:t>"))
        self.assertEqual(hidden["xml"], "<w:t>" + hidden["party"] + "</w:t>")
        self.assertEqual(hidden["order_id"], value["order_id"])
        self.assertIs(type(hidden["order_id"]), int)
        self.assertEqual(hidden["amount"], value["amount"])
        self.assertIs(hidden["active"], True)
        self.assertIsNone(hidden["optional"])
        self.assertEqual(await self.restore(text), value)
        self.assertEqual(len(self.sent), 6)  # Existing contexts, no closure NER call.

    async def test_same_pass_closes_exact_phone_repeats_in_numeric_fields(self):
        phone = "79001234567"
        for field, entity in (("Телефон", "PHONE_RF"), ("Сумма", "PUBLIC_AMOUNT")):
            self.detected[(phone, (field,))] = [
                {"start": 0, "end": len(phone), "entity_type": entity, "score": 1.0}]
        value = {"number": int(phone), "number_string": phone, "Сумма": int(phone), "Телефон": phone}
        _, text = await self.mask(value)
        hidden = json.loads(text)
        marker = hidden["Телефон"]
        self.assertEqual(MARKER.fullmatch(marker)["kind"], "TEL")
        self.assertEqual(hidden["number"], marker[:-2] + "|jint]]")
        self.assertEqual(hidden["number_string"], marker)
        self.assertEqual(hidden["Сумма"], hidden["number"])
        self.assertEqual(await self.restore(text), value)

    async def test_late_account_repeat_keeps_only_typed_amount_open(self):
        number = 60000
        for context, entity in (("Л/с", "BANK_ACCOUNT_RF"), ("Сумма", "PUBLIC_AMOUNT"),
                                ("Сумма к оплате", "PUBLIC_AMOUNT")):
            self.detected[(str(number), (context,))] = [
                {"start": 0, "end": 5, "entity_type": entity, "score": 1.0}]
        value = {"Сумма": number, "Сумма к оплате": str(number), "Другой реквизит": number,
                 "Повтор": str(number), "Л/с": number}
        _, text = await self.mask(value)
        hidden = json.loads(text)
        marker = hidden["Л/с"]
        self.assertEqual(MARKER.fullmatch(marker)["kind"], "ACC")
        self.assertEqual(MARKER.fullmatch(marker)["json_type"], "jint")
        self.assertEqual(hidden["Другой реквизит"], marker)
        self.assertEqual(hidden["Повтор"], marker[:-len("|jint]]")] + "]]")
        self.assertEqual(hidden["Сумма"], number)
        self.assertIs(type(hidden["Сумма"]), int)
        self.assertEqual(hidden["Сумма к оплате"], str(number))
        self.assertEqual(await self.restore(text), value)

    async def test_same_pass_closes_percent_encoded_uri_through_existing_url_owner(self):
        from urllib.parse import quote
        person = "Иван Петров"
        self.detected[(person, ("party",))] = [
            {"start": 0, "end": len(person), "entity_type": "PERSON", "score": 1.0}]
        value = {"party": person, "url": "https://example.org/source/" + quote(person)}
        _, text = await self.mask(value)
        hidden = json.loads(text)
        self.assertIsNotNone(MARKER.fullmatch(hidden["url"]))
        self.assertNotIn(quote(person), hidden["url"])
        self.assertEqual(await self.restore(text), value)
        self.assertEqual(len(self.sent), 3)

    async def test_checkpoint_resume_and_unissued_variants_fail_closed(self):
        self.sensitive(1234567890, ["inn"])
        _, text = await self.mask({"inn": 1234567890, "string": "1234567890"})
        marker = json.loads(text)["inn"]
        with self.assertRaises(ContextUnavailable):
            await self.restore(text.replace("|jint", "|jfloat"))
        producer = {"call_id": "typed", "model": "test", "chat_id": "numeric-root", "message_id": "answer"}
        resumed = Session(self.secret.encode(), "actor", "numeric-root")
        resumed.import_checkpoint(self.session.checkpoint(producer), producer)
        after = json.loads(self.guard._restore_text(text, resumed))
        self.assertIs(type(after["inn"]), int)
        self.assertIs(type(after["string"]), str)
        self.assertEqual(resumed.restore(marker), "1234567890")

    async def test_source_lookalike_is_literal_and_owned_data_keys_restore(self):
        self.sensitive(1234567890, ["inn"])
        _, text = await self.mask({"inn": 1234567890})
        marker = json.loads(text)["inn"]
        _, literal = await self.mask({"literal": marker})
        self.assertEqual(await self.restore(literal), {"literal": marker})
        self.assertEqual(await self.restore(json.dumps({marker: "ordinary"})),
                         {"1234567890": "ordinary"})

    async def test_text_interpolation_stream_fragments_and_verified_client_json_types(self):
        self.sensitive(1234567890, ["inn"])
        _, text = await self.mask({"inn": 1234567890})
        marker = json.loads(text)["inn"]
        after = await self.restore(json.dumps({"sentence": "INN " + marker}))
        self.assertEqual(after, {"sentence": "INN 1234567890"})
        for split in range(len(marker) + 1):
            pending = _PendingToken(self.owner._corp_anonymizer_request)
            self.assertEqual(pending.feed(marker[:split]) + pending.feed(marker[split:], final=True), "1234567890")
        self.scope.update(category="api", root_chat_id=None, operations={"return_result": {"operation": "client_return"}})
        returned = json.loads(self.guard._arguments(text, self.owner._corp_anonymizer_request, name="return_result"))
        self.assertIs(type(returned["inn"]), int)
        before = dict(self.session.values)
        raw_numeric = self.guard._arguments('{"inn":1234567890}', self.owner._corp_anonymizer_request, name="return_result")
        self.assertIs(type(json.loads(raw_numeric)["inn"]), int)
        self.assertEqual(self.session.values, before)

    async def test_complete_responses_snapshots_restore_types_while_text_deltas_stay_text(self):
        self.sensitive(1234567890, ["inn"])
        _, text = await self.mask({"inn": 1234567890})
        async def events():
            yield {"type": "response.output_text.delta", "output_index": 0, "content_index": 0, "delta": text}
            yield {"type": "response.output_text.done", "output_index": 0, "content_index": 0, "text": text}
            yield {"type": "response.content_part.done", "part": {"type": "output_text", "text": text}}
            yield {"type": "response.completed", "response": {"output": [
                {"type": "message", "content": [{"type": "output_text", "text": text}]}]}}
        output = [event async for event in self.guard.async_post_call_streaming_iterator_hook(None, events(), self.request)]
        self.assertIs(type(json.loads(output[0]["delta"])["inn"]), str)
        for snapshot in (output[1]["text"], output[2]["part"]["text"], output[3]["response"]["output"][0]["content"][0]["text"]):
            self.assertIs(type(json.loads(snapshot)["inn"]), int)

    async def test_reassembled_function_arguments_restore_json_type_before_release(self):
        self.sensitive(1234567890, ["inn"])
        _, text = await self.mask({"inn": 1234567890})
        self.scope.update(category="api", root_chat_id=None, operations={"return_result": {"operation": "client_return"}})
        async def events():
            yield {"type": "response.output_item.added", "output_index": 0, "item": {
                "type": "function_call", "call_id": "numeric-call", "name": "return_result", "arguments": ""}}
            yield {"type": "response.function_call_arguments.delta", "output_index": 0, "delta": text[:12]}
            yield {"type": "response.function_call_arguments.delta", "output_index": 0, "delta": text[12:]}
            yield {"type": "response.function_call_arguments.done", "output_index": 0, "name": "return_result", "arguments": text}
        output = [event async for event in self.guard.async_post_call_streaming_iterator_hook(None, events(), self.request)]
        self.assertEqual([event["delta"] for event in output if event["type"] == "response.function_call_arguments.delta"][:2], ["", ""])
        flushed = next(event["delta"] for event in output if event["type"] == "response.function_call_arguments.delta" and event["delta"])
        done = next(event["arguments"] for event in output if event["type"] == "response.function_call_arguments.done")
        self.assertIs(type(json.loads(flushed)["inn"]), int)
        self.assertIs(type(json.loads(done)["inn"]), int)


if __name__ == "__main__":
    unittest.main()
