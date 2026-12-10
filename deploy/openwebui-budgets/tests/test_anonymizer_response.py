"""Response adapter admission; storage IO doubled here, native SQL proof separate."""
import copy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from test_cost_filter import extension, protocol, USER, CHAT, ANSWER, SECRET, MODEL, load, HERE

issuer = load("employee_budget_anonymizer_response_under_test", HERE / "anonymizer_native.py")


class ResponseAdmissionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.filter = extension.Filter()
        self.metadata = {}
        self.request = SimpleNamespace(state=SimpleNamespace())
        self.user = SimpleNamespace(id=USER)
        self.body = {"model": MODEL}

    def bind(self):
        token = protocol.encode_call(SECRET, user_id=USER, chat_id=CHAT, answer_id=ANSWER,
            root_chat_id=CHAT, root_answer_id=ANSWER, model=MODEL)
        claims = protocol.decode_call(token, SECRET, user_id=USER, model=MODEL)
        self.metadata[extension.ISSUED_SCOPE] = {"call_id": claims["jti"]}
        self.body["litellm_metadata"] = {"owui_budget_provenance": token}
        setattr(self.request.state, extension.RESPONSE_SCOPES, {id(self.metadata): {
            "metadata": self.metadata, "protected": True,
            "scope": self.metadata[extension.ISSUED_SCOPE], "token": token}})
        issuer.bind_native_anonymizer_producer(self.request, self.metadata, claims, SECRET, self.user)
        self.filter.valves.anonymizer_response_barrier = True
        return claims

    async def enabled(self):
        return await self.filter.provider_response_enabled(self.body, self.metadata, self.request, __provider_response_streaming__=False, __provider_response_completion__=None)

    async def test_default_off_does_not_require_or_create_a_binding(self):
        self.assertFalse(await self.enabled())
        self.assertFalse(hasattr(self.request.state, extension.RESPONSE_SCOPES))
        self.filter.valves.anonymizer_operations = True
        self.assertFalse(await self.enabled())

    async def test_on_requires_private_round_scope_and_producer(self):
        self.filter.valves.anonymizer_response_barrier = True
        self.metadata[extension.SKIPPED_SCOPE] = True
        with self.assertRaisesRegex(ValueError, "scope_missing"):
            await self.enabled()
        self.bind()
        self.assertTrue(await self.enabled())
        self.metadata[extension.ISSUED_SCOPE] = copy.deepcopy(self.metadata[extension.ISSUED_SCOPE])
        with self.assertRaisesRegex(ValueError, "scope_binding"):
            await self.enabled()
        self.bind()
        self.request.state._corp_anonymizer_native_producers.clear()
        with self.assertRaisesRegex(ValueError, "producer_missing"):
            await self.enabled()

    async def test_only_explicit_private_inapplicable_decision_exempts_on(self):
        self.filter.valves.anonymizer_response_barrier = True
        setattr(self.request.state, extension.RESPONSE_SCOPES, {id(self.metadata): {
            "metadata": self.metadata, "protected": False}})
        self.assertFalse(await self.enabled())
        forged = dict(self.metadata)
        with self.assertRaisesRegex(ValueError, "scope_missing"):
            await self.filter.provider_response_enabled(self.body, forged, self.request, __provider_response_streaming__=False, __provider_response_completion__=None)

    async def test_missing_late_or_failed_receipt_stops_output_and_does_not_accept_round(self):
        self.bind()
        event = {"choices": [{"delta": {"content": "safe"}}]}
        with self.assertRaisesRegex(ValueError, "receipt_required"):
            await issuer.accept_native_anonymizer_receipt(event, self.metadata, self.request, required=True)
        carrier = {"provider_specific_fields": {"corporate_anonymizer_receipt": {"synthetic": True}}}
        persist = AsyncMock(side_effect=ValueError("native SQL write/readback failed"))
        with patch.object(issuer, "persist_native_anonymizer_receipt", persist):
            with self.assertRaisesRegex(ValueError, "SQL"):
                await issuer.accept_native_anonymizer_receipt(carrier, self.metadata, self.request, required=True)
        self.assertIn("corporate_anonymizer_receipt", carrier["provider_specific_fields"])
        context = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]
        self.assertNotIn("response_accepted", context)

    async def test_accepted_receipt_releases_this_round_only_and_is_removed_after_readback(self):
        self.bind()
        carrier = {"provider_specific_fields": {"corporate_anonymizer_receipt": {"synthetic": True}},
                   "choices": [{"delta": {"content": "safe"}}]}
        with patch.object(issuer, "persist_native_anonymizer_receipt", AsyncMock(return_value={})):
            accepted = await issuer.accept_native_anonymizer_receipt(carrier, self.metadata, self.request, required=True)
        self.assertEqual(accepted["provider_specific_fields"], {})
        output = {"choices": [{"delta": {"content": "next"}}]}
        self.assertIs(await issuer.accept_native_anonymizer_receipt(output, self.metadata, self.request, required=True), output)
        self.bind()
        with self.assertRaisesRegex(ValueError, "receipt_required"):
            await issuer.accept_native_anonymizer_receipt(output, self.metadata, self.request, required=True)

    def test_native_error_forms_do_not_exempt_mixed_output(self):
        for pure in ({"error": {"message": "budget exceeded"}},
                     {"type": "error", "error": {"message": "provider failed"}},
                     {"type": "response.failed", "response": {
                         "id": "resp-fixed", "status": "failed", "error": {"message": "failed"}, "output": []}}):
            self.assertTrue(issuer.pure_native_provider_error(pure))
            for key, value in (("choices", [{"delta": {"content": "leak"}}]),
                               ("output", [{"type": "function_call", "name": "effect"}]),
                               ("delta", "leak")):
                self.assertFalse(issuer.pure_native_provider_error({**pure, key: value}))


if __name__ == '__main__':
    unittest.main()
