"""Source/ACL/version qualification of the actual reviewed Skill artifact.

The native database owner is substituted here; the consumer tests separately
exercise the actual pinned LiteLLM extractor and Session without external NER.
"""
import asyncio
import copy
import hashlib
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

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
                active=True, readable=True, version=VERSION, native_version=VERSION, native_id="artifact-workflow"):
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
        text = "private profile\n" + content + "\nprivate wrapper"
        body = {"messages": [{"role": role, "content": text}]}
        if duplicate is not None:
            body["messages"].append({"role": duplicate, "content": text})
        metadata = {"chat_context": {"mentioned_skill_ids": ["artifact-workflow"],
            "skill_versions": {"artifact-workflow": version}}}
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol,
                                     "open_webui.models.skills": owner}):
            result = asyncio.run(issuer._native_public_skill(body, metadata, SimpleNamespace(id="reader"),
                SimpleNamespace(state=SimpleNamespace(bypass_system_prompt=True))))
        self.assertEqual(calls, [{"user_id": "reader", "ids": ["artifact-workflow"]}])
        return result, body

    def test_current_native_snapshot_binds_whole_instruction_and_signed_codec(self):
        self.assertEqual(hashlib.sha256(CONTENT.encode()).hexdigest(), protocol.PUBLIC_SKILL_CONTENT_SHA256)
        result, body = self.qualify()
        self.assertEqual(result["message_sha256"], hashlib.sha256(body["messages"][0]["content"].encode()).hexdigest())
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

    def test_actual_content_mutation_cannot_gain_disclosure_with_recomputed_hash(self):
        result, _ = self.qualify(content=CONTENT + "\nИван Петров")
        self.assertIsNone(result)
        changed = {"id": "artifact-workflow", "content_sha256": hashlib.sha256((CONTENT + "changed").encode()).hexdigest()}
        self.assertFalse(protocol.public_skill_release(changed))
        self.assertFalse(protocol.public_skill_release({"id": "foreign-skill", "content_sha256": protocol.PUBLIC_SKILL_CONTENT_SHA256}))

    def test_inaccessible_disabled_stale_and_untrusted_or_duplicate_positions_fall_back(self):
        for changes in ({"readable": False}, {"active": False}, {"native_id": "foreign-skill"},
                {"version": "62100000-0000-4000-8000-000000000001"},
                {"role": "user"}, {"role": "tool"},
                {"duplicate": "system"}, {"duplicate": "user"},
                {"content": CONTENT + CONTENT}):
            with self.subTest(changes=list(changes)):
                self.assertIsNone(self.qualify(**changes)[0])


class NativePublicSkillProjectionTests(unittest.TestCase):
    def project(self, *, bypass=False, model_id="native-profile", lookup_error=False, projection_error=False):
        user = SimpleNamespace(id="reader")
        metadata = {"chat_context": {"mentioned_skill_ids": ["artifact-workflow"],
            "skill_versions": {"artifact-workflow": VERSION}}, "variables": {"private": "Иван Петров"}}
        body = {"model": "native-profile", "messages": [
            {"role": "system", "content": "native wrapper\n" + CONTENT},
            {"role": "user", "content": "unchanged history"}], "tools": []}
        original = copy.deepcopy(body)
        system = 'Иван Петров / ООО "Ромашка"'
        # A coordinator test supplies the owner's result, not another renderer.
        # The actual native helper/Models implementation is qualified by UI NoNN.
        projected = copy.deepcopy(body)
        projected["messages"][0]["content"] = system + "\n" + projected["messages"][0]["content"]
        native_apply = AsyncMock(return_value=projected)
        if projection_error:
            native_apply.side_effect = RuntimeError("native template unavailable")
        row = SimpleNamespace(id=model_id, params=SimpleNamespace(model_dump=lambda: {"system": system}))
        lookup = AsyncMock(return_value=row)
        if lookup_error:
            lookup.side_effect = RuntimeError("native Model unavailable")
        skill = SimpleNamespace(id="artifact-workflow", is_active=True, version_id=VERSION)
        skills = ModuleType("open_webui.models.skills")
        skills.Skills = SimpleNamespace(get_skills=AsyncMock(return_value=[skill]))
        skills.get_skill_snapshot = AsyncMock(return_value={"content": CONTENT})
        models = ModuleType("open_webui.models.models")
        models.Models = SimpleNamespace(get_model_by_id=lookup)
        payload = ModuleType("open_webui.utils.payload")
        payload.apply_system_prompt_to_body = native_apply
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol,
                "open_webui.models.skills": skills, "open_webui.models.models": models,
                "open_webui.utils.payload": payload}):
            result = asyncio.run(issuer._native_public_skill(body, metadata, user,
                SimpleNamespace(state=SimpleNamespace(bypass_system_prompt=bypass))))
        self.assertEqual(body, original)
        if not bypass and not lookup_error and model_id == body["model"]:
            args = native_apply.call_args.args
            self.assertEqual(args[0], system)
            self.assertIsNot(args[1], body)
            self.assertEqual(args[1], original)
            self.assertIs(args[2], metadata)
            self.assertIs(args[3], user)
        return result, original, projected, lookup, native_apply

    def test_native_model_and_helper_own_projection_without_mutating_input(self):
        piece, original, projected, lookup, apply = self.project()
        lookup.assert_awaited_once_with("native-profile")
        apply.assert_awaited_once()
        self.assertEqual(piece["message_sha256"], hashlib.sha256(projected["messages"][0]["content"].encode()).hexdigest())
        self.assertNotEqual(piece["message_sha256"], hashlib.sha256(original["messages"][0]["content"].encode()).hexdigest())
        self.assertEqual(piece["content_sha256"], protocol.PUBLIC_SKILL_CONTENT_SHA256)

    def test_native_bypass_keeps_original_binding_and_does_not_render(self):
        piece, original, _, lookup, apply = self.project(bypass=True)
        lookup.assert_not_awaited()
        apply.assert_not_awaited()
        self.assertEqual(piece["message_sha256"], hashlib.sha256(original["messages"][0]["content"].encode()).hexdigest())

    def test_foreign_or_unavailable_model_and_projection_failures_keep_ner(self):
        for changes in ({"model_id": "foreign-profile"}, {"lookup_error": True}, {"projection_error": True}):
            with self.subTest(changes=changes):
                self.assertIsNone(self.project(**changes)[0])


if __name__ == "__main__":
    unittest.main()
