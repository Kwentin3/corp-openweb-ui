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


class NativePreloadTests(unittest.TestCase):
    """Current native owner -> signed source -> real Session raw barrier."""
    def fixtures(self, *, readable=True, active=True, native_version="0.15.0", assistant=False,
                 original=True, content=CONTENT, db_rows=None, picker=None, lazy=False, has_preload=True,
                 skill_id="artifact-workflow"):
        import json
        native = ModuleType("open_webui.tools.builtin")
        skills = ModuleType("open_webui.models.skills")
        env = ModuleType("open_webui.env")
        middleware = ModuleType("open_webui.utils.middleware")
        env.VERSION = native_version
        row = SimpleNamespace(id=skill_id, name="Private Иван Петров",
                              description="Private Иван Петров", is_active=active, version_id=VERSION)
        async def get_skills(**kwargs):
            self.assertEqual(kwargs, {"user_id": "reader"})
            return (db_rows if db_rows is not None else [row]) if readable else []
        skills.Skills = SimpleNamespace(get_skills=get_skills)
        async def view_skill(id, __request__, __user__, __metadata__):
            self.assertEqual((id, __user__["id"]), (row.id, "reader"))
            __metadata__["chat_context"]["skill_versions"][id] = VERSION
            return json.dumps({"id": id, "name": row.name, "content": content,
                               "next_offset": None, "files": []}, ensure_ascii=False, separators=(",", ":"))
        native.view_skill = view_skill
        def hidden(name, text, arguments="{}"):
            return [{"type": "function_call", "call_id": "source-" + name,
                     "name": name, "arguments": arguments},
                    {"type": "function_call_output", "status": "completed",
                     "output": [{"type": "input_text", "text": text}]}]
        async def preload(messages, ids, tool):
            result = []
            for id in sorted(ids):
                result += hidden("view_skill", await tool["callable"](id=id), json.dumps({"id": id}))
            return result
        if has_preload:
            middleware.preload_skills = preload
        middleware.hidden_tool_result = hidden
        middleware.get_last_tool_result = lambda messages, name: None
        package = ModuleType("open_webui.tools")
        package.builtin = native
        modules = {"employee_budget_provenance": protocol, "open_webui.env": env,
            "open_webui.tools": package, "open_webui.tools.builtin": native,
            "open_webui.models.skills": skills, "open_webui.utils.middleware": middleware}
        metadata = {"skill_ids": [row.id], "chat_context": {"mentioned_skill_ids": [row.id]}}
        if assistant:
            metadata["assistant_message_id"] = VERSION
        tool = {"type": "builtin", "tool_id": "builtin:view_skill",
                "callable": view_skill if original else lambda: None}
        request = SimpleNamespace(state=SimpleNamespace())
        actor = SimpleNamespace(id="reader", role="user")
        if picker is not None:
            async def get_config(key, default):
                self.assertEqual((key, default), ("skills.lazy_loading.enable", False))
                return lazy

            modules.update({
                "employee_budget_anonymizer_native": issuer,
                "employee_budget_webui_model_binding": load("employee_budget_webui_model_binding",
                                                           HERE / "webui_model_binding.py"),
                "open_webui.models.config": SimpleNamespace(Config=SimpleNamespace(get=get_config)),
                "open_webui.utils.chat_id": SimpleNamespace(is_saved_chat_id=lambda chat_id: chat_id == VERSION),
            })
        with patch.dict(sys.modules, modules):
            if picker is not None:
                metadata = picker(request, metadata, row, actor)
            proofs = asyncio.run(issuer._native_preload_sources({"messages": []}, metadata,
                request, actor, {"view_skill": tool}))
        return proofs, json.loads(asyncio.run(view_skill(row.id, None, {"id": "reader"},
                                  {"chat_context": {"skill_versions": {}}})))

    def gateway(self):
        import json
        import copy
        directory = HERE.parent / "litellm-anonymizer"
        sys.path.insert(0, str(directory))
        self.addCleanup(lambda: sys.path.remove(str(directory)))
        from guardrail import CorporateAnonymizer, _RequestState
        from anonymizer_context import ContextCache
        return CorporateAnonymizer, _RequestState, ContextCache

    def state(self, proofs, body, *, historical=None):
        import json
        Guard, State, Cache = self.gateway()
        cache = Cache(b"native-preload-synthetic-secret-at-least32")
        session, _ = cache.acquire("reader", VERSION)
        producer = {"call_id": VERSION, "model": "test", "chat_id": VERSION, "message_id": VERSION}
        for item in body.get("input", []):
            if item.get("type") == "function_call" and item.get("name") not in {"view_skill", "list_available_skills"}:
                session.record_call(producer, item["call_id"], item["name"], item["arguments"], item["arguments"])
        checkpoint = session.checkpoint(producer)
        fresh = Cache(b"native-preload-synthetic-secret-at-least32")
        restored, _ = fresh.acquire("reader", VERSION)
        sources = restored.import_checkpoint(checkpoint, producer)
        scope = {"schema": 1, "category": "personal", "actor_id": "reader", "context_id": VERSION,
                 "root_chat_id": VERSION, "chat_id": VERSION, "message_id": VERSION,
                 "call_id": "new-native-request", "model": "test", "saved_checkpoint": True,
                 "native_preloads": proofs, "protocol_calls": historical or {}}
        owner = SimpleNamespace()
        state = State(restored, scope, fresh, owner,
            auth_owner=SimpleNamespace(anonymizer_arguments_digest=protocol.execution_arguments_digest))
        state.api = "responses"
        state.replay_sources = sources
        return Guard, state

    def body(self, proofs, value):
        import json
        # The private metadata wrapper remains data; only content is static.
        manifest = '<available_skills>private Иван Петров</available_skills>'
        result = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        actual = {"list_available_skills": manifest, "view_skill": result}
        body = {"input": []}
        for i, piece in enumerate(proofs):
            args = {} if piece["name"] == "list_available_skills" else {"id": "artifact-workflow"}
            text = actual[piece["name"]]
            piece["result_sha256"] = hashlib.sha256(text.encode()).hexdigest()
            body["input"] += [{"type": "function_call", "name": piece["name"],
                "call_id": "native-" + str(i), "arguments": json.dumps(args)},
                {"type": "function_call_output", "call_id": "native-" + str(i), "output": text}]
        return body

    def test_acl_factory_activation_version_and_same_signed_codec(self):
        # An updated corporate Skill comes first in DB order; native 0.14 uses sorted IDs.
        rows = [
            SimpleNamespace(id="corporate-one-off-services", name="Corporate One-Off Services",
                            description="Updated native form-field map", is_active=True),
            SimpleNamespace(id="artifact-workflow", name="Private Иван Петров",
                            description="Private Иван Петров", is_active=True),
        ]
        proofs, value = self.fixtures(db_rows=rows)
        native_manifest = (
            '<available_skills>\n<skill>\n<id>artifact-workflow</id>\n'
            '<name>Private Иван Петров</name>\n<description>Private Иван Петров</description>\n</skill>\n'
            '<skill>\n<id>corporate-one-off-services</id>\n<name>Corporate One-Off Services</name>\n'
            '<description>Updated native form-field map</description>\n</skill>\n</available_skills>'
        )
        self.assertEqual(proofs[0]["result_sha256"], hashlib.sha256(native_manifest.encode()).hexdigest())
        self.assertEqual([x["name"] for x in proofs], ["list_available_skills", "view_skill"])
        self.assertEqual(proofs[1]["public_skill"]["content_sha256"], hashlib.sha256(CONTENT.encode()).hexdigest())
        self.assertEqual(protocol.validate_anonymizer_context({"operations": {}, "url_hashes": [],
                         "native_preloads": proofs})["native_preloads"], proofs)
        context = {"operations": {}, "url_hashes": [], "native_preloads": proofs}
        secret = "synthetic-native-preload-signing-secret-at-least32"
        token = protocol.encode_call(secret, user_id=VERSION, chat_id=VERSION, answer_id=VERSION,
            root_chat_id=VERSION, root_answer_id=VERSION, model="test", anonymizer=context)
        self.assertEqual(protocol.decode_call(token, secret, user_id=VERSION, model="test")["anonymizer"], context)
        with self.assertRaises(protocol.ProtocolError):
            protocol.decode_call(token, secret, user_id="62100000-0000-4000-8000-000000000001", model="test")
        for kwargs in ({"readable": False}, {"active": False}, {"has_preload": False},
                       {"assistant": True}, {"original": False}):
            with self.subTest(kwargs=kwargs):
                self.assertEqual(self.fixtures(**kwargs)[0], [])

    def picker_turn(self, request, metadata, row, actor, *, omit=False, mutate=None, captured=None):
        cost = load("public_skill_picker_cost_filter", HERE / "cost_filter.py").Filter()
        cost.valves.anonymizer_operations = True
        request.state.user = actor
        request.state.auth_type = "jwt"
        metadata.update(user_id=actor.id, chat_id=VERSION, user_message_id="user-message",
            message_id="assistant-message", session_id="native-session",
            user_message={"id": "user-message", "role": "user"}, chat_context={})
        body = {"skill_ids": [] if omit else [row.id]}
        self.assertIs(asyncio.run(cost.inlet(body, metadata, request)), body)
        self.assertEqual(body["skill_ids"], [] if omit else [row.id])
        if captured is not None:
            captured.append(request)
        if mutate == "different_metadata":
            return dict(metadata)
        if mutate == "actor":
            request.state.user = SimpleNamespace(id="different", role="user")
        elif mutate == "admin":
            request.state.user = SimpleNamespace(id=actor.id, role="admin")
        elif mutate == "api_key":
            request.state.auth_type = "api_key"
        elif mutate == "assistant_turn":
            metadata["message_id"] = "different-message"
        elif mutate == "continuation":
            metadata["assistant_message_id"] = "already-running"
        elif mutate == "internal":
            request.state.internal = True
        return metadata

    def test_saved_picker_only_allows_exact_native_pair_once(self):
        import json

        captured = []
        skill_id = "published-office-template"
        proofs, value = self.fixtures(picker=lambda *args: self.picker_turn(*args, captured=captured),
                                      skill_id=skill_id)
        self.assertEqual([item["name"] for item in proofs], ["list_available_skills", "view_skill"])
        self.assertNotIn("public_skill", proofs[1])
        self.assertEqual(getattr(captured[0].state, issuer.NATIVE_SKILL_PICKER), {})
        call_id = "native-picker"
        body = {"input": [
            {"type": "function_call", "name": "view_skill", "call_id": call_id,
             "arguments": json.dumps({"id": skill_id})},
            {"type": "function_call_output", "call_id": call_id,
             "output": json.dumps(value, ensure_ascii=False, separators=(",", ":"))},
        ]}
        Guard, state = self.state(proofs, body)
        self.assertEqual(len(Guard._saved_call_slots(body, state)), 1)
        self.assertEqual(state.protocol_calls[call_id], proofs[1])

    def test_picker_proof_requires_active_same_turn_native_selection(self):
        for kwargs in ({"omit": True}, {}, {"mutate": "actor"}, {"mutate": "admin"},
                       {"mutate": "api_key"}, {"mutate": "different_metadata"},
                       {"mutate": "assistant_turn"}, {"mutate": "continuation"}, {"mutate": "internal"}):
            with self.subTest(**kwargs):
                proofs, _ = self.fixtures(picker=lambda *args: self.picker_turn(*args, **kwargs), lazy=not kwargs)
                self.assertNotIn("view_skill", [item["name"] for item in proofs])

        proofs, _ = self.fixtures(picker=self.picker_turn, readable=False)
        self.assertEqual(proofs, [])

    def test_exact_native_pair_records_native_origin_and_replays_both_apis(self):
        import copy
        proofs, value = self.fixtures()
        body = self.body(proofs, value)
        Guard, state = self.state(proofs, body)
        self.assertEqual(len(Guard._saved_call_slots(body, state)), 2)
        self.assertTrue(all(x["origin"] == "native_preload" for x in state.protocol_calls.values()))
        self.assertEqual(len(state.session.raw_calls), 2)
        # Historical native source uses the signed origin/result, not a new DB proof.
        replay = {"messages": []}
        for call, result in zip(body["input"][::2], body["input"][1::2]):
            replay["messages"] += [{"role": "assistant", "tool_calls": [{"id": call["call_id"],
                "type": "function", "function": {"name": call["name"], "arguments": call["arguments"]}}]},
                {"role": "tool", "tool_call_id": call["call_id"], "content": result["output"]}]
        state.scope["protocol_calls"] = copy.deepcopy(state.protocol_calls)
        state.scope["native_preloads"] = []
        self.assertEqual(len(Guard._saved_call_slots(replay, state)), 2)

    def test_unknown_mutated_stale_and_old_id_collision_keep_raw_barrier(self):
        import copy
        import json
        proofs, value = self.fixtures()
        source = self.body(proofs, value)
        cases = []
        changed = copy.deepcopy(source); changed["input"][0]["arguments"] = '{"private":true}'; cases.append((changed, proofs, {}))
        changed = copy.deepcopy(source); changed["input"][1]["output"] += " changed"; cases.append((changed, proofs, {}))
        cases.append((source, [], {}))
        stale = copy.deepcopy(proofs); stale[1]["result_sha256"] = "0" * 64; cases.append((source, stale, {}))
        for body, signed, old in cases:
            Guard, state = self.state(signed, body, historical=old)
            with self.assertRaisesRegex(Exception, "raw"):
                Guard._saved_call_slots(body, state)
        # An old Search/Fetch ID cannot become a fresh native Skill call,
        # even when the attacker copies the exact authorized result.
        for scoped in (False, True):
            body = copy.deepcopy(source)
            body["input"][0]["call_id"] = body["input"][1]["call_id"] = "old-search"
            old = {"old-search": {"name": "search_web", "arguments_sha256": protocol.execution_arguments_digest({"query": "old"})}} if scoped else {}
            Guard, state = self.state(proofs, body, historical=old)
            producer = {"call_id": VERSION, "model": "test", "chat_id": VERSION, "message_id": VERSION}
            state.session.record_call(producer, "old-search", "search_web", '{"query":"old"}', '{"query":"old"}')
            with self.assertRaisesRegex(Exception, "raw"):
                Guard._saved_call_slots(body, state)

    def test_saved_search_pair_requires_off_proof_and_is_scanned_without_provider_replay(self):
        self._ordinary_history_scan("search_web", "off_history")

    def test_signed_ordinary_office_pair_is_scanned_without_provider_replay(self):
        self._ordinary_history_scan("apply_office_batch", "office_history")

    def _ordinary_history_scan(self, name, origin):
        import json
        from datetime import datetime
        from litellm.litellm_core_utils.litellm_logging import Logging

        cid = "ordinary-call"
        args = {"query": "Test Recipient"} if name == "search_web" else {"commands": [{"text": "Test Recipient"}]}
        output = json.dumps([{"snippet": "Test Recipient"}] if name == "search_web" else {"filename": "Test Recipient"})
        proof = {"name": name, "origin": origin, "arguments_sha256": protocol.execution_arguments_digest(args),
                 "result_sha256": hashlib.sha256(output.encode()).hexdigest()}
        body = {"input": [{"type": "function_call", "call_id": cid, "name": name, "arguments": json.dumps(args)},
                          {"type": "function_call_output", "call_id": cid, "output": output}]}
        Guard, state = self.state([], {}, historical={cid: proof})
        from guardrail import ResponsesInputHandler, ContextUnavailable
        with self.assertRaises(ContextUnavailable):
            Guard._saved_call_slots(body, self.state([], {})[1])
        with self.assertRaises(ContextUnavailable):
            Guard._saved_call_slots({"input": [body["input"][0], {**body["input"][1], "output": output + " "}]}, state)

        class Detector(Guard):
            async def detect_many(self, texts, **kwargs):
                return [[{"start": 0, "end": len(text), "entity_type": "PERSON", "score": 1.0}]
                        if text == "Test Recipient" else [] for text in texts]

        async def run():
            guard = Detector("http://127.0.0.1:1", server_secret="native-preload-synthetic-secret-at-least32",
                             detector_token="synthetic-detector-token-at-least32", allow_http_loopback=True)
            owner = Logging(model="test", messages=[], stream=False, call_type="aresponses",
                            start_time=datetime.now(), litellm_call_id="test", function_id="test")
            state.owner_id = id(owner)
            owner._corp_anonymizer_request = state
            body["litellm_logging_obj"] = owner
            try:
                replay = Guard._saved_call_slots(body, state)
                self.assertEqual(replay, [])
                result = await ResponsesInputHandler().process_input_messages(
                    data=body, guardrail_to_apply=guard, litellm_logging_obj=owner)
                guard._finish_input(result, state, replay)
                call, reply = result["input"]
                for raw in (call["arguments"], reply["output"]):
                    self.assertNotIn("Test Recipient", raw)
                    self.assertIn("Test Recipient", state.session.restore(raw))
                self.assertFalse(state.session.raw_calls)
            finally:
                await guard.detector.close()
        asyncio.run(run())

    def test_native_translator_keeps_admin_content_but_masks_private_wrapper(self):
        import copy
        import json
        from datetime import datetime
        content = CONTENT + "\nИван Петров"
        proofs, value = self.fixtures(content=content)
        async def run():
            body = self.body(proofs, value)
            Guard, state = self.state(proofs, body)
            from guardrail import ResponsesInputHandler
            from litellm.litellm_core_utils.litellm_logging import Logging
            class Detector(Guard):
                async def detect_many(self, texts, **kwargs):
                    return [[{"start": match.start(), "end": match.end(),
                              "entity_type": "PERSON", "score": 1.0}
                             for match in __import__("re").finditer("Иван Петров", text)] for text in texts]
            guard = Detector("http://127.0.0.1:1", server_secret="native-preload-synthetic-secret-at-least32",
                             detector_token="synthetic-detector-token-at-least32", allow_http_loopback=True)
            owner = Logging(model="test", messages=[], stream=False, call_type="aresponses",
                            start_time=datetime.now(), litellm_call_id="test", function_id="test")
            state.owner_id = id(owner)
            owner._corp_anonymizer_request = state
            body["litellm_logging_obj"] = owner
            try:
                replay = Guard._saved_call_slots(body, state)
                result = await ResponsesInputHandler().process_input_messages(
                    data=body, guardrail_to_apply=guard, litellm_logging_obj=owner)
                guard._finish_input(result, state, replay)
                decoded = json.loads(result["input"][3]["output"])
                self.assertEqual(decoded["content"], content)
                self.assertNotIn("Иван Петров", decoded["name"])
                self.assertNotIn("Иван Петров", result["input"][1]["output"])
                self.assertEqual([x["type"] for x in result["input"]], [x["type"] for x in body["input"]])
            finally:
                await guard.detector.client.aclose()
        asyncio.run(run())

    def test_private_actual_normal_preload_pair_without_provider_or_ner(self):
        import os
        import copy
        import json
        path = os.environ.get("GOAL623_NATIVE_PRELOAD_PAIR")
        if not path:
            self.skipTest("Private actual pair is supplied only to the bounded operator run")
        body = json.loads(Path(path).read_text(encoding="utf-8"))
        proofs = []
        for call, result in zip(body["input"][20::2], body["input"][21::2]):
            value = json.loads(result["output"]) if call["name"] == "view_skill" else None
            item = {"origin": "native_preload", "name": call["name"],
                "arguments_sha256": protocol.execution_arguments_digest(json.loads(call["arguments"])),
                "result_sha256": hashlib.sha256(result["output"].encode()).hexdigest()}
            if value:
                self.assertEqual(value["content"], CONTENT)
                self.assertIsNone(value["next_offset"])
                item["public_skill"] = {"id": "artifact-workflow", "version_id": VERSION,
                    "offset": 0, "length": len(CONTENT), "content_sha256": hashlib.sha256(CONTENT.encode()).hexdigest()}
            proofs.append(item)
        before = copy.deepcopy(body)
        Guard, state = self.state(proofs, body)
        slots = Guard._saved_call_slots(body, state)
        self.assertEqual(len(slots), 5)
        self.assertEqual(body, before)
        self.assertEqual(len(body["tools"]), 40)
        self.assertEqual(len(state.native_preloads), 2)
