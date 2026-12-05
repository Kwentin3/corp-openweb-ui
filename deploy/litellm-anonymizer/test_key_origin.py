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
        known = {value for entry in body.get("ad_hoc_recognizers", []) for value in entry["deny_list"]}
        return httpx.Response(200, json=[
            [{"start": 0, "end": len(text), "entity_type": "ORGANIZATION", "score": .85}]
            if text in known or (text == "same_identifier" and body.get("source_kind", "text") == "text") else []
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
        private = "Cedar Components Ltd"
        data["litellm_logging_obj"]._corp_anonymizer_request.session.token(private, "ORGANIZATION")
        with self.assertRaisesRegex(ContextUnavailable, "машинном ключе"):
            await self.guard.apply_guardrail({"texts": [json.dumps({private: "ordinary"})]}, data, "request")
        key_request = next(body for body in self.sent if body.get("source_kind") == "json_key")
        self.assertTrue(any(private in entry["deny_list"] for entry in key_request["ad_hoc_recognizers"]))


if __name__ == "__main__":
    unittest.main()
