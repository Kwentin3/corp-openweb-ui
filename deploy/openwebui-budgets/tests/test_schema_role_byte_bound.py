"""Public role descriptors use the existing wire-byte bound, not tool count."""
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import unittest


SOURCE = Path(__file__).parents[1] / "provenance.py"
spec = spec_from_file_location("canonical_schema_role_byte_bound", SOURCE)
canonical = module_from_spec(spec)
spec.loader.exec_module(canonical)

SECRET = "synthetic-schema-role-bound-secret-at-least32"
USER = "62100000-0000-4000-8000-000000000001"
CHAT = "62100000-0000-4000-8000-000000000002"
ANSWER = "62100000-0000-4000-8000-000000000003"


class SchemaRoleByteBoundTests(unittest.TestCase):
    def test_schema_roles_39_sign_verify_and_existing_wire_byte_bound(self):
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
        def signed(values):
            return canonical.encode_call(SECRET, user_id=USER, chat_id=CHAT, answer_id=ANSWER,
                root_chat_id=CHAT, root_answer_id=ANSWER, model="native-test",
                anonymizer={"operations": {}, "url_hashes": [], "schema_roles": values})
        token = signed(roles)
        self.assertLessEqual(len(token), canonical.MAX_PROVENANCE_TOKEN_BYTES)
        self.assertEqual(canonical.decode_call(token, SECRET, user_id=USER,
            model="native-test")["anonymizer"]["schema_roles"], roles)
        # Exercise the unchanged receiving byte bound, before JWT decoding.
        large = {f"native_tool_{index}": {"schema_digest": "a" * 64, "name": True} for index in range(1000)}
        oversized = signed(large)
        self.assertGreater(len(oversized), canonical.MAX_PROVENANCE_TOKEN_BYTES)
        with self.assertRaises(canonical.ProtocolError):
            canonical.decode_call(oversized, SECRET, user_id=USER, model="native-test")


if __name__ == "__main__":
    unittest.main()
