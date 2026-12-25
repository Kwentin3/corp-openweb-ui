"""Active native lineage, bounded complete state, and cold exact replay.

The stock get_message_list executes unchanged; Chats is only the storage leaf.
Synthetic document volume is a regression fixture, not live model acceptance.
"""

import ast
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from test_anonymizer_context import issuer
from test_anonymizer_receipts import grammar_owner
from test_provenance import protocol, SECRET, USER, OTHER, CHAT, MODEL


MAPPING_SECRET = b"synthetic-state-history-owner-secret-at-least-32bytes"


class NativeHistoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        root = Path(os.environ.get("GOAL584_NATIVE_SOURCE_ROOT", "local/goal584/cost-display/open-webui/backend/open_webui"))
        source = root / "utils/misc.py"
        if not source.is_file():
            self.skipTest("Pinned native utils/misc.py source required for active-lineage tests")
        self.modules = patch.dict(sys.modules)
        self.modules.start()
        self.addCleanup(self.modules.stop)
        walker = next(node for node in ast.parse(source.read_text(encoding="utf-8")).body
            if isinstance(node, ast.FunctionDef) and node.name == "get_message_list")
        misc = ModuleType("open_webui.utils.misc")
        exec(compile(ast.Module(body=[walker], type_ignores=[]), str(source), "exec"), misc.__dict__)
        self.messages = {}
        self.chat = SimpleNamespace(chat={"history": {"messages": self.messages}})
        self.store = SimpleNamespace(
            get_chat_by_id_and_user_id=AsyncMock(side_effect=lambda cid, uid: self.chat if (cid, uid) == (CHAT, USER) else None),
            get_messages_map_by_chat_id=AsyncMock(side_effect=lambda cid: self.messages),
            get_message_by_id_and_message_id=AsyncMock(side_effect=lambda cid, mid: self.messages.get(mid)))
        chats = ModuleType("open_webui.models.chats")
        chats.Chats = self.store
        sys.modules.update({"employee_budget_provenance": protocol, "open_webui.models.chats": chats,
            "open_webui.utils.misc": misc})
        self.context = grammar_owner()
        self.session = self.context.Session(MAPPING_SECRET, USER, CHAT)
        self.user = SimpleNamespace(id=USER)
        self.request = SimpleNamespace(state=SimpleNamespace())

    def save(self, parent, *, legacy=False, model=MODEL):
        answer = str(uuid4())
        producer = {"call_id": str(uuid4()), "model": model, "chat_id": CHAT, "message_id": answer}
        checkpoint = self.session.checkpoint(producer)
        if legacy:
            value = json.loads(self.session._fernet().decrypt(checkpoint[3:].encode()))
            value["schema"] = 1
            for field in ("calls", "opaque_protocol"):
                value[field] = {key: item for key, item in value[field].items() if item["producer"] == producer}
            checkpoint = self.session._fernet().encrypt(json.dumps(value).encode()).decode()
        receipt = protocol.sign_anonymizer_receipt(SECRET, {"schema": 1, "actor_id": USER,
            "root_chat_id": CHAT, "context_id": CHAT, "producer": producer,
            "inventory": self.session.inventory(), "url_hashes": [], "protocol_calls": {}, "executions": {},
            "checkpoint_sha256": protocol.anonymizer_checkpoint_digest(checkpoint)})
        self.messages[answer] = {"id": answer, "role": "assistant", "parentId": parent,
            "meta": {issuer.RECEIPT_META_KEY: [receipt], issuer.CHECKPOINT_META_KEY: {producer["call_id"]: checkpoint}}}
        return answer, {"receipt": receipt, "checkpoint": checkpoint}

    async def history(self, head, body=None):
        body = body if body is not None else {"messages": [{"role": "user", "content": "Continue"}]}
        result = await issuer.native_history_context(body, self.request, self.user, CHAT, SECRET,
            metadata={"chat_id": CHAT, "message_id": head})
        return result, body

    async def test_linear_document_history_sends_one_complete_snapshot_and_keeps_model_context(self):
        parent = None
        body = {"model": MODEL, "messages": [{"role": "system", "content": "Keep exact task priorities"}],
            "tools": [{"type": "function", "function": {"name": "research", "parameters": {"type": "object"}}}]}
        all_packets = []
        for turn in range(48):
            document = f"Fictional document {turn}: " + "x" * 2000
            marker = self.session.token(document, "ORG")
            question = str(uuid4())
            self.messages[question] = {"id": question, "role": "user", "parentId": parent, "content": document}
            parent, packet = self.save(question, model=MODEL if turn < 24 else "second-model")
            all_packets.append(packet)
            body["messages"].extend([{"id": question, "role": "user", "content": document},
                {"id": parent, "role": "assistant", "content": marker}])
        before = deepcopy(body)
        result, body = await self.history(parent, body)
        bundle = body["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT]
        self.assertEqual(bundle, [all_packets[-1]])
        self.assertLess(len(json.dumps(bundle).encode()), 256 * 1024)
        self.assertEqual(body["messages"], before["messages"])
        self.assertEqual(body["tools"], before["tools"])
        self.assertEqual(result["inventory"], set(self.session.values))
        cold = self.context.Session(MAPPING_SECRET, USER, CHAT)
        cold.import_checkpoint(bundle[0]["checkpoint"], bundle[0]["receipt"]["producer"])
        self.assertEqual(cold.values, self.session.values)
        self.assertEqual(protocol.anonymizer_checkpoint_bundle_digest(bundle), result["checkpoint_sha256"])

    async def test_concurrent_lead_snapshot_keeps_only_the_active_childs_replay_source(self):
        first, _ = self.save(None)
        parent, lead = self.save(first)
        child_chat, child_answer, sibling_chat, sibling_answer = (str(uuid4()) for _ in range(4))
        call_id, name = "call_worker", "load_officecli_skill"
        arguments = '{"skill":"word"}'
        descriptor = {"name": name, "arguments_sha256": protocol.execution_arguments_digest(json.loads(arguments))}

        def child_packet(chat_id, answer_id, *, owns_call=False):
            producer = {"call_id": str(uuid4()), "model": MODEL, "chat_id": chat_id, "message_id": answer_id}
            if owns_call:
                self.session.record_call(producer, call_id, name, arguments, arguments)
            checkpoint = self.session.checkpoint(producer, sources=set())
            receipt = protocol.sign_anonymizer_receipt(SECRET, {"schema": 1, "actor_id": USER,
                "root_chat_id": CHAT, "context_id": CHAT, "producer": producer,
                "inventory": self.session.inventory(), "url_hashes": [], "executions": {},
                "protocol_calls": {call_id: descriptor} if owns_call else {},
                "checkpoint_sha256": protocol.anonymizer_checkpoint_digest(checkpoint)})
            return {"receipt": receipt, "checkpoint": checkpoint}

        owner = child_packet(child_chat, child_answer, owns_call=True)
        later_child = child_packet(child_chat, child_answer)
        sibling = child_packet(sibling_chat, sibling_answer, owns_call=True)
        meta = self.messages[parent]["meta"]
        for packet in (owner, later_child, sibling, lead):
            meta[issuer.CHECKPOINT_META_KEY][packet["receipt"]["producer"]["call_id"]] = packet["checkpoint"]
        meta[issuer.RECEIPT_META_KEY] = [packet["receipt"] for packet in (owner, later_child, sibling, lead)]
        self.store.get_chat_by_id_and_user_id.side_effect = lambda cid, uid: (
            self.chat if uid == USER and cid in {CHAT, child_chat, sibling_chat} else None)
        body = {"messages": [{"role": "assistant", "tool_calls": [{"id": call_id,
            "function": {"name": name, "arguments": arguments}}]},
            {"role": "tool", "tool_call_id": call_id, "content": "Loaded"}]}
        child_metadata = {"chat_id": child_chat, "message_id": child_answer, "internal": True}
        self.request.state.internal = True
        self.request.state._corp_anonymizer_native_producers = {
            id(child_metadata): {"root_message_id": parent, "receipt": owner["receipt"]}}

        result = await issuer.native_history_context(body, self.request, self.user, CHAT, SECRET, metadata=child_metadata)

        bundle = body["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT]
        self.assertEqual(bundle, [lead, owner])
        self.assertEqual(result["protocol_calls"], {call_id: descriptor})
        self.assertEqual(result["checkpoint_sha256"], protocol.anonymizer_checkpoint_bundle_digest(bundle))
        _, parent_body = await self.history(parent, deepcopy(body))
        self.assertEqual(parent_body["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT], [lead])

        meta[issuer.RECEIPT_META_KEY] = [lead["receipt"], owner["receipt"]]
        await issuer.native_history_context(body, self.request, self.user, CHAT, SECRET, metadata=child_metadata)
        self.assertEqual(body["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT], [owner])

    async def test_selected_branch_ignores_sibling_receipts_and_uses_native_pending_answer_parent(self):
        original = self.session.token("Common company", "ORG")
        base, _ = self.save(None)
        self.session.token("Selected company", "ORG")
        selected, packet = self.save(base)
        sibling, _ = self.save(base)
        self.messages[sibling]["meta"][issuer.RECEIPT_META_KEY] = [{"forged": "unused sibling"}]
        pending = str(uuid4())
        self.messages[pending] = {"id": pending, "role": "assistant", "parentId": selected}
        self.chat.chat["history"]["currentId"] = sibling
        result, body = await self.history(pending)
        self.assertIn(original, result["inventory"])
        self.assertEqual(body["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT], [packet])
        self.store.get_message_by_id_and_message_id.assert_not_awaited()

    async def test_legacy_packets_are_kept_until_complete_snapshot_then_later_legacy_is_additive(self):
        self.session.token("First company", "ORG")
        first, one = self.save(None, legacy=True)
        self.session.token("Second company", "ORG")
        second, two = self.save(first, legacy=True)
        _, body = await self.history(second)
        self.assertEqual(body["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT], [one, two])
        third, three = self.save(second)
        fourth, four = self.save(third, legacy=True)
        result, body = await self.history(fourth)
        self.assertEqual(body["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT], [three, four])
        self.assertEqual(result["inventory"], set(self.session.values))

    async def test_oversized_legacy_history_refuses_without_changing_model_context_or_saved_history(self):
        parent = None
        for turn in range(20):
            self.session.token(f"Fictional document {turn}: " + "x" * 30000, "ORG")
            parent, _ = self.save(parent, legacy=True)
        body = {"messages": [{"role": "system", "content": "Keep the full contract context"},
            {"role": "user", "content": "Continue from all documents"}]}
        before, saved = deepcopy(body), deepcopy(self.messages)
        with self.assertRaisesRegex(ValueError, "Переписка не удалена.*anonymizer_history_checkpoint_limit"):
            await self.history(parent, body)
        self.assertEqual(body["messages"], before["messages"])
        self.assertEqual(self.messages, saved)
        self.assertNotIn(protocol.ANONYMIZER_CHECKPOINT_INPUT, body.get("litellm_metadata", {}))

    async def test_active_missing_tampered_foreign_state_and_broken_lineage_fail_before_dispatch(self):
        self.session.token("Protected company", "ORG")
        head, packet = self.save(None)
        original = deepcopy(self.messages[head])
        for fault in ("missing", "tampered", "foreign"):
            self.messages[head] = deepcopy(original)
            if fault == "missing":
                self.messages[head]["meta"].pop(issuer.CHECKPOINT_META_KEY)
            elif fault == "tampered":
                self.messages[head]["meta"][issuer.CHECKPOINT_META_KEY][packet["receipt"]["producer"]["call_id"]] += "mutated"
            else:
                value = {key: value for key, value in packet["receipt"].items() if key != "signature"}
                value["actor_id"] = OTHER
                self.messages[head]["meta"][issuer.RECEIPT_META_KEY] = [protocol.sign_anonymizer_receipt(SECRET, value)]
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                await self.history(head)
        self.messages[head] = deepcopy(original)
        for parent in ("missing-parent", head):
            self.messages[head]["parentId"] = parent
            with self.subTest(parent=parent), self.assertRaisesRegex(ValueError, "parent_chain"):
                await self.history(head)
        self.messages[head] = deepcopy(original)
        other, _ = self.save(None)
        with self.assertRaisesRegex(ValueError, "branch_ambiguous"):
            await issuer.native_history_context({"messages": []}, self.request, self.user, CHAT, SECRET)
        with self.assertRaisesRegex(ValueError, "active_message_missing"):
            await self.history("stale-message")

    async def test_copied_valid_old_receipt_cannot_replace_selected_message_state(self):
        self.session.token("First company", "ORG")
        first, _ = self.save(None)
        self.session.token("Second company", "ORG")
        second, _ = self.save(first)
        self.messages[second]["meta"] = deepcopy(self.messages[first]["meta"])
        with self.assertRaisesRegex(ValueError, "receipt_message_owner"):
            await self.history(second)


if __name__ == "__main__":
    unittest.main()
