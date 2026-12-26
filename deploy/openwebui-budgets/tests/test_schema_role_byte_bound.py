"""Native call JWT size bounds preserve full permissions and legacy carriers."""
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import jwt


SOURCE = Path(__file__).parents[1] / "provenance.py"
spec = spec_from_file_location("canonical_schema_role_byte_bound", SOURCE)
canonical = module_from_spec(spec)
spec.loader.exec_module(canonical)
spec = spec_from_file_location("anonymizer_context", SOURCE.parents[1] / "litellm-anonymizer/anonymizer_context.py")
context = module_from_spec(spec)
spec.loader.exec_module(context)

SECRET = "synthetic-schema-role-bound-secret-at-least32"
USER = "62100000-0000-4000-8000-000000000001"
CHAT = "62100000-0000-4000-8000-000000000002"
ANSWER = "62100000-0000-4000-8000-000000000003"
OTHER = "62100000-0000-4000-8000-000000000004"
MODEL = "native-test"


def signed(scope):
    return canonical.encode_call(SECRET, user_id=USER, chat_id=CHAT, answer_id=ANSWER,
        root_chat_id=CHAT, root_answer_id=ANSWER, model=MODEL, anonymizer=scope)


def full_permissions():
    session = context.Session(SECRET.encode(), USER, CHAT)
    inventory = [session.token(f"synthetic-value-{index}", "ORG") for index in range(4096)]
    response_roles = {"schema_id": "SyntheticOfficeResult", "schema_sha256": "b" * 64,
        "projection": {"properties": {"success": {}, "data": {"properties": {
            "count": {}, "fields": {"items": {"properties": {
                name: {} for name in ("name", "type", "value", "default", "status", "path", "index", "instruction")
            }}}, "snapshot": {}, "notice": {}}}}}}
    return {"operations": {"apply_office_batch": {"operation": "office_finalize_docx",
                "tool_id": "server:officecli", "schema_digest": "a" * 64,
                "files": {CHAT: "c" * 64}, "markers": {CHAT: inventory[:430]}}},
        "url_hashes": [f"{index:064x}" for index in range(512)],
        "schema_roles": {f"native_tool_{index}": {
            "schema_digest": "a" * 64, "name": True, "public_schema": True} for index in range(38)},
        "trusted_inputs": {f"office-call-{index}": {"kind": "office_response",
            "file_id": CHAT, "source_sha256": "c" * 64, "text_sha256": "d" * 64,
            "response_roles": response_roles} for index in range(64)},
        "inventory": inventory,
        "protocol_calls": {f"native-call-{index}": {"name": "inspect_office_document",
            "arguments_sha256": "e" * 64} for index in range(64)},
        "continuity": "existing", "checkpoint_sha256": "f" * 64, "saved_checkpoint": True,
        "images": {"user_original_sha256": ["a" * 64], "masked_office_sha256": ["b" * 64]},
        "public_skill": {"id": "artifact-workflow", "version_id": OTHER,
            "content_sha256": "c" * 64, "offset": 0, "length": 16000},
        "native_preloads": [{"origin": "native_preload", "name": "view_skill",
            "arguments_sha256": "d" * 64, "result_sha256": "e" * 64}],
        "office_instruction": [{"content_sha256": "f" * 64, "offset": 0, "length": 1000}]}


class SchemaRoleByteBoundTests(unittest.TestCase):
    def setUp(self):
        modules = patch.dict(sys.modules, {"anonymizer_context": context})
        modules.start()
        self.addCleanup(modules.stop)

    def test_schema_roles_39_sign_verify_with_call_wire_byte_bound(self):
        roles = {f"native_tool_{index}": {"schema_digest": "a" * 64, "name": True, "public_schema": True}
                 for index in range(39)}
        fixture = os.environ.get("GOAL623_RESEARCH_ROLE_FIXTURE")
        if fixture:
            rows = [json.loads(line) for line in Path(fixture).read_text(encoding="utf-8").splitlines() if line]
            roles = rows[0]["roles"]["schema_roles"]
            self.assertEqual(len(roles), 39)
            for descriptor in roles.values():
                if descriptor.get("name") is True:
                    descriptor["public_schema"] = True
        token = signed({"operations": {}, "url_hashes": [], "schema_roles": roles})
        self.assertLessEqual(len(token), canonical.MAX_CALL_PROVENANCE_TOKEN_BYTES)
        self.assertEqual(canonical.decode_call(token, SECRET, user_id=USER,
            model=MODEL)["anonymizer"]["schema_roles"], roles)

    def test_full_native_history_permissions_above_64k_roundtrip_without_loss(self):
        scope = full_permissions()
        original = json.dumps(scope, ensure_ascii=False, separators=(",", ":"))
        token = signed(scope)
        self.assertGreater(len(token), canonical.MAX_PROVENANCE_TOKEN_BYTES)
        self.assertLessEqual(len(token), canonical.MAX_CALL_PROVENANCE_TOKEN_BYTES)
        claims = canonical.decode_call(token, SECRET, user_id=USER, model=MODEL)
        self.assertEqual(json.dumps(claims["anonymizer"], ensure_ascii=False, separators=(",", ":")), original)
        self.assertEqual(json.dumps(scope, ensure_ascii=False, separators=(",", ":")), original)

    def test_call_over_512k_is_refused_by_encoder_and_decoder(self):
        scope = full_permissions()
        scope["schema_roles"] = {f"native_tool_{index}": {
            "schema_digest": "a" * 64, "name": True} for index in range(6000)}
        claims = canonical.decode_call(signed({"operations": {}, "url_hashes": []}),
            SECRET, user_id=USER, model=MODEL)
        claims["anonymizer"] = scope
        canonical.validate_anonymizer_context(scope)
        oversized = jwt.encode(claims, SECRET, algorithm="HS256")
        self.assertGreater(len(oversized), canonical.MAX_CALL_PROVENANCE_TOKEN_BYTES)
        with self.assertRaises(canonical.ProtocolError):
            signed(scope)
        with self.assertRaises(canonical.ProtocolError):
            canonical.decode_call(oversized, SECRET, user_id=USER, model=MODEL)

    def test_expected_api_and_service_audiences_keep_64k_in_both_directions(self):
        scope = full_permissions()
        for audience in ("api", "service"):
            with self.subTest(audience=audience):
                if audience == "api":
                    def emit(permissions):
                        return canonical.encode_api_call(SECRET, user_id=USER,
                            operation_id=CHAT, model=MODEL, anonymizer=permissions)
                    def decode(token):
                        return canonical.decode_api_call(token, SECRET, user_id=USER, model=MODEL)
                else:
                    def emit(permissions):
                        return canonical.encode_service_call(SECRET, user_id=USER, payer_id=OTHER,
                            chat_id=CHAT, model=MODEL, task="title_generation", anonymizer=permissions)
                    def decode(token):
                        return canonical.decode_service_call(token, SECRET,
                            user_id=USER, model=MODEL, task="title_generation")
                claims = decode(emit(None))
                claims["anonymizer"] = scope
                oversized = jwt.encode(claims, SECRET, algorithm="HS256")
                self.assertGreater(len(oversized), canonical.MAX_PROVENANCE_TOKEN_BYTES)
                self.assertLessEqual(len(oversized), canonical.MAX_CALL_PROVENANCE_TOKEN_BYTES)
                with self.assertRaises(canonical.ProtocolError):
                    emit(scope)
                with self.assertRaises(canonical.ProtocolError):
                    decode(oversized)
                with self.assertRaises(canonical.ProtocolError):
                    decode(signed(scope))
                with self.assertRaises(canonical.ProtocolError):
                    canonical.decode_call(oversized, SECRET, user_id=USER, model=MODEL)
        with self.assertRaises(canonical.ProtocolError):
            canonical.decode_root(signed(scope), SECRET)

    def test_receipt_and_opaque_call_ids_keep_their_64k_bound(self):
        scope = full_permissions()
        payload = {"schema": 1, "actor_id": USER, "root_chat_id": CHAT, "context_id": CHAT,
            "producer": {"call_id": OTHER, "model": MODEL, "chat_id": CHAT, "message_id": ANSWER},
            "inventory": scope["inventory"], "url_hashes": [], "protocol_calls": {}, "executions": {}}
        self.assertGreater(len(json.dumps(payload).encode()), canonical.MAX_PROVENANCE_TOKEN_BYTES)
        with self.assertRaises(canonical.ProtocolError):
            canonical.sign_anonymizer_receipt(SECRET, payload)
        payload["inventory"] = scope["inventory"][:1]
        receipt = canonical.sign_anonymizer_receipt(SECRET, payload)
        self.assertEqual(canonical.verify_anonymizer_receipt(SECRET, receipt,
            actor_id=USER, root_chat_id=CHAT), receipt)
        descriptor = {"name": "inspect_office_document", "arguments_sha256": "a" * 64}
        scope = {"operations": {}, "url_hashes": [],
            "protocol_calls": {"x" * canonical.MAX_PROVENANCE_TOKEN_BYTES: descriptor}}
        self.assertEqual(canonical.decode_call(signed(scope), SECRET,
            user_id=USER, model=MODEL)["anonymizer"], scope)
        scope["protocol_calls"] = {"x" * (canonical.MAX_PROVENANCE_TOKEN_BYTES + 1): descriptor}
        with self.assertRaises(canonical.ProtocolError):
            canonical.validate_anonymizer_context(scope)


if __name__ == "__main__":
    unittest.main()