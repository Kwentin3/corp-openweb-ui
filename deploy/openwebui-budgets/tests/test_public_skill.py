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
            "public_skill": piece,
            "office_instruction": [{key: piece[key] for key in ("content_sha256", "offset", "length")} for _ in range(2)],
            "schema_roles": {f"native_{index}": {"name": True, "public_schema": True,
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


class NativeOfficeInstructionTests(unittest.TestCase):
    def qualify(self, *, active=True, native_id="officecli_auto_attach_filter",
                native_type="filter", workflow=True, role="system", duplicate=None,
                changed_source=False, prefix="private profile\n", content=None, protected=False):
        office = load("native_office_instruction_fixture",
                     HERE.parent / "openwebui-functions/officecli_auto_attach_filter.py")
        module = office.Filter()
        text = office.OFFICECLI_INSTRUCTION if content is None else content
        module.officecli_instruction = text + "changed" if changed_source else text
        owner = SimpleNamespace(id=native_id, type=native_type, is_active=active)
        calls = []
        async def get_function(identifier):
            self.assertEqual(identifier, "officecli_auto_attach_filter")
            return owner
        request = object()
        async def cached(actual_request, identifier, *, function):
            self.assertIs(actual_request, request)
            self.assertIs(function, owner)
            calls.append(identifier)
            return module, None, None
        functions = ModuleType("open_webui.models.functions")
        functions.Functions = SimpleNamespace(get_function_by_id=get_function)
        plugin = ModuleType("open_webui.utils.plugin")
        plugin.get_function_module_from_cache = cached
        headers = text + ("\n\n" + module.anonymizer_office_instruction if protected else "")
        body = {"messages": [{"role": role, "content": prefix + headers + "\nprivate wrapper"}]}
        if duplicate:
            body["messages"].append({"role": duplicate, "content": text})
        with patch.dict(sys.modules, {"open_webui.models.functions": functions,
                                     "open_webui.utils.plugin": plugin}):
            result = asyncio.run(issuer._native_office_instruction(
                body, {"officecli_native_workflow": workflow}, request))
        return result, body, calls

    def test_native_active_filter_value_and_signed_codec(self):
        spans, body, calls = self.qualify(protected=True)
        self.assertEqual(len(spans), 2)
        span = spans[0]
        self.assertEqual(calls, ["officecli_auto_attach_filter"])
        self.assertEqual(set(span), {"content_sha256", "offset", "length"})
        context = {"operations": {}, "url_hashes": [], "office_instruction": spans}
        secret = "synthetic-office-instruction-secret32"
        token = protocol.encode_call(secret, user_id=VERSION, chat_id=VERSION,
            answer_id=VERSION, root_chat_id=VERSION, root_answer_id=VERSION,
            model="native-test", anonymizer=context)
        self.assertEqual(protocol.decode_call(token, secret, user_id=VERSION,
            model="native-test")["anonymizer"], context)
        for changes in ({"offset": True}, {"offset": -1}, {"length": 0},
                        {"length": 65537}, {"content_sha256": "caller"}):
            with self.subTest(changes=changes), self.assertRaises(protocol.ProtocolError):
                protocol.validate_anonymizer_context({**context, "office_instruction": [{**span, **changes}]})

    def test_missing_inactive_foreign_changed_and_copied_source_stays_protected(self):
        for changes in ({"active": False}, {"native_id": "foreign-filter"},
                        {"native_type": "pipe"}, {"workflow": False},
                        {"changed_source": True}, {"role": "user"}, {"role": "tool"},
                        {"duplicate": "system"}, {"duplicate": "user"}):
            with self.subTest(changes=changes):
                self.assertIsNone(self.qualify(**changes)[0])

    def test_native_owner_update_and_private_wrapper_need_no_source_pin(self):
        original, _, _ = self.qualify()
        moved, _, _ = self.qualify(prefix="private updated wrapper\n")
        changed, _, _ = self.qualify(content="Updated administrative protocol")
        self.assertEqual(original[0]["content_sha256"], moved[0]["content_sha256"])
        self.assertNotEqual(original[0]["offset"], moved[0]["offset"])
        self.assertNotEqual(original[0]["content_sha256"], changed[0]["content_sha256"])

    def test_each_header_qualifies_independently(self):
        both, _, _ = self.qualify(protected=True)
        for changes in ({"changed_source": True}, {"duplicate": "user"}):
            with self.subTest(changes=changes):
                remaining, _, _ = self.qualify(protected=True, **changes)
                self.assertEqual(len(remaining), 1)
                self.assertEqual(remaining[0]["content_sha256"], both[1]["content_sha256"])
        context = {"operations": {}, "url_hashes": []}
        for invalid in ([], both * 2, both[0]):
            with self.subTest(invalid=type(invalid).__name__), self.assertRaises(protocol.ProtocolError):
                protocol.validate_anonymizer_context({**context, "office_instruction": invalid})

    def test_protected_inlet_adds_missing_headers_independently_and_once(self):
        office = load("native_office_protected_inlet_fixture",
                     HERE.parent / "openwebui-functions/officecli_auto_attach_filter.py")
        for first_present, final_present in ((False, False), (True, False), (False, True), (True, True)):
            with self.subTest(first=first_present, final=final_present):
                owner = office.Filter()
                owner.valves.anonymizer_workflow = True
                prefix = "private model profile"
                before = prefix
                if first_present:
                    before += "\\n\\n" + owner.officecli_instruction
                if final_present:
                    before += "\\n\\n" + owner.anonymizer_office_instruction
                body = {"model": owner.valves.target_model_ids.split(",")[0],
                        "messages": [{"role": "system", "content": before},
                                     {"role": "user", "content": "private work data"}]}
                metadata = {}
                asyncio.run(owner.inlet(body, metadata))
                asyncio.run(owner.inlet(body, metadata))
                header = body["messages"][0]["content"]
                self.assertTrue(header.startswith(prefix))
                self.assertEqual(header.count(owner.officecli_instruction), 1)
                self.assertEqual(header.count(owner.anonymizer_office_instruction), 1)
                self.assertEqual(body["messages"][1], {"role": "user", "content": "private work data"})

    def test_inlet_uses_the_same_direct_native_value(self):
        office = load("native_office_inlet_fixture",
                     HERE.parent / "openwebui-functions/officecli_auto_attach_filter.py")
        owner = office.Filter()
        owner.officecli_instruction = "Updated native administrative protocol"
        body = {"model": owner.valves.target_model_ids.split(",")[0],
                "messages": [{"role": "system", "content": "private profile"}]}
        metadata = {}
        asyncio.run(owner.inlet(body, metadata))
        self.assertIn(owner.officecli_instruction, body["messages"][0]["content"])
        self.assertNotIn(office.OFFICECLI_INSTRUCTION, body["messages"][0]["content"])
        self.assertTrue(metadata["officecli_native_workflow"])


if __name__ == "__main__":
    unittest.main()
