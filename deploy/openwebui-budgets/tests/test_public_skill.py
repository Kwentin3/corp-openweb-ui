"""Source/ACL/version qualification of the actual reviewed Skill artifact.

The native database owner is substituted here; the consumer tests separately
exercise the actual pinned LiteLLM extractor and Session without external NER.
"""
import asyncio
import hashlib
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


protocol = load("public_skill_protocol", HERE / "provenance.py")
issuer = load("public_skill_issuer", HERE / "anonymizer_native.py")
CONTENT = (HERE.parent / "openwebui-skills/artifact-workflow.md").read_text(encoding="utf-8")
VERSION = "3c00e6d8-de84-40b9-9c24-6288c43d44a1"


class NativePublicSkillTests(unittest.TestCase):
    def qualify(self, *, content=CONTENT, role="system", duplicate=None,
                active=True, readable=True, version=VERSION, native_version=VERSION,
                native_id="artifact-workflow", prefix="private profile\n"):
        skill = SimpleNamespace(id=native_id, is_active=active, version_id=native_version)
        calls = []
        async def get_skills(**kwargs):
            calls.append(kwargs)
            return [skill] if readable else []
        async def snapshot(row, selected):
            self.assertIs(row, skill)
            self.assertEqual(selected, native_version)
            # Metadata is deliberately private. It is never disclosure-approved.
            return {"content": content, "name": "Иван Петров", "meta": {"private": "ООО Ромашка"}}
        owner = ModuleType("open_webui.models.skills")
        owner.Skills = SimpleNamespace(get_skills=get_skills)
        owner.get_skill_snapshot = snapshot
        text = prefix + content + "\nprivate wrapper"
        body = {"messages": [{"role": role, "content": text}]}
        if duplicate is not None:
            body["messages"].append({"role": duplicate, "content": text})
        metadata = {"chat_context": {"mentioned_skill_ids": ["artifact-workflow"],
            "skill_versions": {"artifact-workflow": version}}}
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol,
                                     "open_webui.models.skills": owner}):
            result = asyncio.run(issuer._native_public_skill(body, metadata, SimpleNamespace(id="reader")))
        self.assertEqual(calls, [{"user_id": "reader", "ids": ["artifact-workflow"]}])
        return result, body

    def test_current_native_snapshot_binds_reviewed_body_and_signed_codec(self):
        result, body = self.qualify()
        self.assertEqual(set(result), {"id", "version_id", "content_sha256", "offset", "length"})
        context = {"operations": {}, "url_hashes": [], "public_skill": result}
        self.assertEqual(protocol.validate_anonymizer_context(context), context)
        secret = "synthetic-public-skill-secret-at-least32"
        token = protocol.encode_call(secret, user_id=VERSION, chat_id=VERSION,
            answer_id=VERSION, root_chat_id=VERSION, root_answer_id=VERSION,
            model="native-test", anonymizer=context)
        self.assertEqual(protocol.decode_call(token, secret, user_id=VERSION,
            model="native-test")["anonymizer"], context)
        with self.assertRaises(protocol.ProtocolError):
            protocol.decode_call(token, secret, user_id="62100000-0000-4000-8000-000000000001", model="native-test")

    def test_full_research_url_scope_keeps_the_existing_token_budget(self):
        piece, _ = self.qualify()
        scope = {"operations": {}, "url_hashes": [f"{index:064x}" for index in range(protocol.ANONYMIZER_MAX_URL_HASHES)],
            "public_skill": piece, "schema_roles": {f"native_{index}": {"name": True, "public_schema": True,
                "schema_digest": "a" * 64} for index in range(14)}}
        secret = "synthetic-public-skill-secret-at-least32"
        token = protocol.encode_call(secret, user_id=VERSION, chat_id=VERSION, answer_id=VERSION,
            root_chat_id=VERSION, root_answer_id=VERSION, model="native-test", anonymizer=scope)
        self.assertLess(len(token), protocol.MAX_PROVENANCE_TOKEN_BYTES)
        self.assertEqual(protocol.decode_call(token, secret, user_id=VERSION, model="native-test")["anonymizer"], scope)

    def test_administrative_snapshot_update_needs_no_source_release_pin(self):
        changed = CONTENT + "\nUpdated administrative guidance"
        result, _ = self.qualify(content=changed)
        self.assertEqual(result["content_sha256"], hashlib.sha256(changed.encode()).hexdigest())

    def test_inaccessible_disabled_stale_and_untrusted_or_duplicate_positions_fall_back(self):
        for changes in ({"readable": False}, {"active": False}, {"native_id": "foreign-skill"},
                {"version": "62100000-0000-4000-8000-000000000001"},
                {"role": "user"}, {"role": "tool"},
                {"duplicate": "system"}, {"duplicate": "user"}):
            with self.subTest(changes=list(changes)):
                self.assertIsNone(self.qualify(**changes)[0])


    def test_dynamic_profile_does_not_change_body_permission(self):
        original, _ = self.qualify()
        changed, _ = self.qualify(prefix='Иван Петров / ООО "Ромашка"\n')
        self.assertEqual(changed["content_sha256"], original["content_sha256"])
        self.assertNotEqual(changed["offset"], original["offset"])


if __name__ == "__main__":
    unittest.main()
