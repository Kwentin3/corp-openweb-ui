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
from test_provenance import auth, protocol, request as native_request, SECRET, USER, OTHER, CHAT, MODEL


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
        owners = {"get_message_list", "get_provider_function"}
        native_functions = [node for node in ast.parse(source.read_text(encoding="utf-8")).body
                            if isinstance(node, ast.FunctionDef) and node.name in owners]
        self.assertEqual({node.name for node in native_functions}, owners)
        misc = ModuleType("open_webui.utils.misc")
        misc.JSONCodec = json
        exec(compile(ast.Module(body=native_functions, type_ignores=[]), str(source), "exec"), misc.__dict__)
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

    def save(self, parent, *, model=MODEL):
        answer = str(uuid4())
        producer = {"call_id": str(uuid4()), "model": model, "chat_id": CHAT, "message_id": answer}
        checkpoint = self.session.checkpoint(producer)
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

    async def test_missing_on_receipt_is_not_ordinary_history(self):
        head, _ = self.save(None)
        del self.messages[head]["meta"][issuer.RECEIPT_META_KEY]
        with self.assertRaisesRegex(ValueError, "anonymizer_checkpoint_without_receipt"):
            await self.history(head)

    async def test_ordinary_office_execution_binds_only_its_exact_pair_and_file(self):
        head, _ = self.save(None)
        message = self.messages[head]
        metadata = {"chat_id": CHAT, "message_id": head}
        claims = {"jti": str(uuid4()), "model": MODEL, "sub": USER, "root_chat_id": CHAT,
                  "root_answer_id": head, "chat_id": CHAT, "answer_id": head}
        issuer.bind_native_anonymizer_producer(self.request, metadata, claims, SECRET, self.user)
        await issuer.bind_native_off_history({}, metadata, self.request, self.user, CHAT, SECRET)
        name, call_id, snapshot = "apply_office_batch", "saved-apply", "a" * 64
        args = {"file_id": CHAT, "commands": [{"text": "Example"}]}
        result = {"result_file_id": head, "result_sha256": snapshot}
        text = json.dumps(result)
        roles = {"schema_id": "officecli:" + name, "schema_sha256": "b" * 64,
                 "projection": {"properties": {"result_file_id": {}}}}
        formatter = SimpleNamespace(process_tool_result=AsyncMock(return_value=(text, [], [])))
        with patch.dict(sys.modules, {"open_webui.env": SimpleNamespace(VERSION="0.14.0"),
                                     "open_webui.utils.middleware": formatter}), \
                patch.object(issuer, "persist_native_anonymizer_receipt", AsyncMock()) as persist:
            await issuer._record_native_execution(self.request, metadata, name, args, result, "office_response",
                file_id=head, source_sha256=snapshot, response_roles=roles, ordinary=True)
            message["meta"] = {issuer.RECEIPT_META_KEY: [persist.await_args.args[2]]}
        function = {"name": name, "arguments": json.dumps(args)}
        message["output"] = [{"type": "function_call", "call_id": call_id, **function},
                             {"type": "function_call_output", "call_id": call_id, "output": text}]
        body = {"messages": [{"role": "assistant", "tool_calls": [{"id": call_id, "function": function}]},
                             {"role": "tool", "tool_call_id": call_id, "content": text}]}
        issuer.bind_native_anonymizer_producer(self.request, metadata, {**claims, "jti": str(uuid4())}, SECRET, self.user)
        with patch.object(issuer, "persist_native_anonymizer_receipt", AsyncMock()) as persist:
            await issuer.bind_native_off_history(body, metadata, self.request, self.user, CHAT, SECRET)
            persist.assert_not_awaited()  # No second data-only proof can bypass the Files check.
        with patch.object(issuer, "_office_file", AsyncMock(return_value=(None, snapshot, None))) as file:
            history, _ = await self.history(head, deepcopy(body))
            proof = protocol.validate_anonymizer_context({"operations": {}, "url_hashes": [],
                "protocol_calls": history["protocol_calls"]})["protocol_calls"][call_id]
            self.assertEqual(proof, {"name": name, "origin": "office_history",
                "arguments_sha256": protocol.execution_arguments_digest(args),
                "result_sha256": hashlib.sha256(text.encode()).hexdigest()})
            changed = deepcopy(body)
            changed["messages"][-1]["content"] += " "
            self.assertFalse((await self.history(head, changed))[0]["protocol_calls"])
            file.return_value = (None, "c" * 64, None)
            self.assertFalse((await self.history(head, deepcopy(body)))[0]["protocol_calls"])
            file.return_value = (None, snapshot, None)
            message["meta"].clear()
            self.assertFalse((await self.history(head, deepcopy(body)))[0]["protocol_calls"])

    async def test_linear_document_history_sends_one_complete_snapshot_and_keeps_model_context(self):
        question, parent = str(uuid4()), str(uuid4())
        self.messages[question] = {"id": question, "role": "user", "content": "Earlier question"}
        self.messages[parent] = {"id": parent, "role": "assistant", "parentId": question, "content": "Earlier answer"}
        body = {"model": MODEL, "messages": [{"role": "system", "content": "Keep exact task priorities"},
                deepcopy(self.messages[question]), deepcopy(self.messages[parent])],
            "tools": [{"type": "function", "function": {"name": "research", "parameters": {"type": "object"}}}]}
        saved = deepcopy(self.messages)
        first_input = deepcopy(body["messages"])
        ordinary, body = await self.history(parent, body)
        self.assertEqual(ordinary["continuity"], "new")
        self.assertNotIn(protocol.ANONYMIZER_CHECKPOINT_INPUT, body.get("litellm_metadata", {}))
        self.assertEqual(body["messages"], first_input)
        self.assertEqual(self.messages, saved)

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

    async def test_six_cold_child_rounds_keep_one_snapshot_and_exact_sources(self):
        parent, _ = self.save(None)
        child_chat, child_answer = str(uuid4()), str(uuid4())
        metadata = {"chat_id": child_chat, "message_id": child_answer, "internal": True}
        self.request.state.internal = True
        self.store.get_chat_by_id_and_user_id.side_effect = lambda cid, uid: (
            self.chat if uid == USER and cid in {CHAT, child_chat} else None)
        meta = self.messages[parent]["meta"]
        body = {"messages": [{"role": "user", "content": "Complete the approved Office document"}]}
        names = ("_RequestState", "_get", "_set", "_release")
        path = Path(__file__).parents[2] / "litellm-anonymizer/guardrail.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        guard = next(node for node in tree.body if getattr(node, "name", None) == "CorporateAnonymizer")
        nodes = [node for node in tree.body if getattr(node, "name", None) in names]
        nodes += [node for node in guard.body if getattr(node, "name", None) in {"async_pre_call_hook", "_attach_receipt"}]
        native = {"copy": SimpleNamespace(deepcopy=deepcopy), "hashlib": hashlib, "json": json,
                  "ContextUnavailable": self.context.ContextUnavailable}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), native)
        loader = ModuleType("litellm.proxy.types_utils.utils")
        loader.get_instance_fn = lambda name, **kwargs: getattr(protocol, name.split(".")[-1])
        proxy = ModuleType("litellm.proxy")
        proxy.proxy_server = SimpleNamespace(user_custom_auth=auth.gateway_auth)
        utilities = ModuleType("litellm.proxy.utils")
        utilities.unified_guardrail = SimpleNamespace(
            async_pre_call_hook=AsyncMock(side_effect=lambda **kwargs: kwargs["data"]))
        proxies = {"litellm.proxy": proxy, "litellm.proxy.types_utils.utils": loader, "litellm.proxy.utils": utilities}
        with patch.dict(sys.modules, proxies), patch.dict(auth.os.environ, {"OWUI_BUDGET_GATEWAY_SECRET": SECRET}):
            async def enter(bundle, history):
                request = native_request()
                scope_anonymizer = {"operations": {}, "url_hashes": [], "saved_checkpoint": True}
                if bundle:
                    scope_anonymizer.update(checkpoint_sha256=history["checkpoint_sha256"],
                                            inventory=sorted(history["inventory"]), protocol_calls=history["protocol_calls"])
                transport = {"litellm_metadata": {auth.PROVENANCE_FIELD: protocol.encode_call(SECRET,
                    user_id=USER, chat_id=child_chat, answer_id=child_answer, root_chat_id=CHAT,
                    root_answer_id=parent, model=MODEL, anonymizer=scope_anonymizer)}}
                if bundle:
                    transport["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT] = bundle
                auth._apply_provenance(request, transport, shared_gateway=True, required=True,
                    secret=SECRET, user_id=USER, model=MODEL, decoder=protocol.decode_call,
                    chain_id=None, metadata_slot="metadata", metadata_session_id=None)
                _, claims = request.state._corp_anonymizer_claims
                scope = auth._anonymizer_context(claims, transport, validate=protocol.validate_anonymizer_context,
                                                digest=protocol.tool_schema_digest)
                scope["checkpoints"] = request.state._corp_anonymizer_checkpoints or []
                principal = SimpleNamespace(authenticated_by_custom_auth=True,
                    _corp_anonymizer_verified=(auth._ANONYMIZER_MARKER, scope))
                owner = SimpleNamespace()
                boundary = SimpleNamespace(contexts=self.context.ContextCache(MAPPING_SECRET, ttl=1800,
                    max_contexts=1, max_bytes=32 * 1024 * 1024), _images=lambda data: (),
                    _opaque_bindings=lambda data, state: (), _saved_call_slots=lambda data, state: (),
                    _finish_input=lambda data, state, replay: setattr(state, "input_sha256", "f" * 64))
                await native["async_pre_call_hook"](boundary, principal, None, {"litellm_logging_obj": owner}, "acompletion")
                return owner._corp_anonymizer_request

            def save_calls(state, calls):
                for call_id, raw, served in calls:
                    state.session.record_call(state.checkpoint_producer, call_id, "apply_office_batch", raw, served)
                    state.protocol_calls[call_id] = {"name": "apply_office_batch",
                        "arguments_sha256": protocol.execution_arguments_digest(json.loads(served))}
                    body["messages"].append({"role": "assistant", "tool_calls": [{"id": call_id,
                        "function": {"name": "apply_office_batch", "arguments": served}}]})
                output = native["_attach_receipt"]({"choices": []}, state)["provider_specific_fields"]
                receipt, checkpoint = output["corporate_anonymizer_receipt"], output[protocol.ANONYMIZER_CHECKPOINT_FIELD]
                meta[issuer.RECEIPT_META_KEY].append(receipt)
                meta[issuer.CHECKPOINT_META_KEY][receipt["producer"]["call_id"]] = checkpoint
                self.request.state._corp_anonymizer_native_producers = {
                    id(metadata): {"root_message_id": parent, "receipt": receipt}}

            expected = [(f"start-{i}", '{"contents":"' + "x" * 79985 + '"}', '{"contents":"' + "x" * 79985 + '"}')
                        for i in range(10)]
            self.assertTrue(all(len(raw.encode()) == 80000 for _, raw, _ in expected))
            save_calls(await enter([], {}), expected)
            bundle_sizes = []
            for index in range(6):
                before = deepcopy(body["messages"])
                history = await issuer.native_history_context(body, self.request, self.user, CHAT, SECRET, metadata=metadata)
                bundle = body["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT]
                bundle_sizes.append((len(bundle), sum(len(packet["checkpoint"]) for packet in bundle)))
                self.assertEqual(body["messages"], before)
                state = await enter(bundle, history)
                for call_id, raw, served in expected:
                    self.assertEqual(state.session.replay_arguments(call_id, "apply_office_batch", served,
                                                                    sources=state.replay_sources), raw)
                if index < 5:
                    call = (f"next-{index}", '{ "stage" : "synthetic" }', '{"stage":"synthetic"}')
                    save_calls(state, [call])
                    expected.append(call)
            self.assertTrue(all(count == 1 and size < 1200000 for count, size in bundle_sizes))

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
        # The lead imported the later child snapshot, which did not contain
        # the earlier worker source despite both being saved in one answer.
        lead_session = self.context.Session(MAPPING_SECRET, USER, CHAT)
        later_receipt = later_child["receipt"]
        lead_sources = lead_session.import_checkpoint(later_child["checkpoint"], later_receipt["producer"])
        lead_producer = lead["receipt"]["producer"]
        lead_call_id, lead_name = "call_lead", "inspect_office_document"
        lead_raw, lead_served = '{ "mode" : "text" }', '{"mode":"text"}'
        lead_session.record_call(lead_producer, lead_call_id, lead_name, lead_raw, lead_served)
        lead_checkpoint = lead_session.checkpoint(lead_producer, sources=lead_sources)
        lead_descriptor = {"name": lead_name, "arguments_sha256": protocol.execution_arguments_digest(json.loads(lead_served))}
        lead_receipt = {key: value for key, value in lead["receipt"].items() if key != "signature"}
        lead_receipt.update(protocol_calls={lead_call_id: lead_descriptor},
            checkpoint_sha256=protocol.anonymizer_checkpoint_digest(lead_checkpoint),
            request_sha256="a" * 64, native_api="acompletion",
            checkpoint_inputs=[later_receipt["checkpoint_sha256"]])
        lead = {"receipt": protocol.sign_anonymizer_receipt(SECRET, lead_receipt), "checkpoint": lead_checkpoint}
        meta = self.messages[parent]["meta"]
        for packet in (owner, later_child, sibling, lead):
            meta[issuer.CHECKPOINT_META_KEY][packet["receipt"]["producer"]["call_id"]] = packet["checkpoint"]
        meta[issuer.RECEIPT_META_KEY] = [packet["receipt"] for packet in (owner, later_child, sibling, lead)]
        self.store.get_chat_by_id_and_user_id.side_effect = lambda cid, uid: (
            self.chat if uid == USER and cid in {CHAT, child_chat, sibling_chat} else None)
        body = {"messages": [{"role": "assistant", "tool_calls": [{"id": call_id,
            "function": {"name": name, "arguments": arguments}}]},
            {"role": "tool", "tool_call_id": call_id, "content": "Loaded"},
            {"role": "assistant", "tool_calls": [{"id": lead_call_id,
                "function": {"name": lead_name, "arguments": lead_served}}]}]}
        child_metadata = {"chat_id": child_chat, "message_id": child_answer, "internal": True}
        self.request.state.internal = True
        self.request.state._corp_anonymizer_native_producers = {
            id(child_metadata): {"root_message_id": parent, "receipt": owner["receipt"]}}

        result = await issuer.native_history_context(body, self.request, self.user, CHAT, SECRET, metadata=child_metadata)

        bundle = body["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT]
        self.assertEqual(bundle, [lead, owner])
        self.assertEqual(result["protocol_calls"], {call_id: descriptor, lead_call_id: lead_descriptor})
        self.assertEqual(result["checkpoint_sha256"], protocol.anonymizer_checkpoint_bundle_digest(bundle))
        cold = self.context.Session(MAPPING_SECRET, USER, CHAT)
        sources = set()
        for packet in bundle:
            receipt = protocol.verify_anonymizer_receipt(SECRET, packet["receipt"], actor_id=USER, root_chat_id=CHAT)
            sources.update(cold.import_checkpoint(packet["checkpoint"], receipt["producer"]))
        self.assertEqual(cold.replay_arguments(call_id, name, arguments, sources=sources), arguments)
        self.assertEqual(cold.replay_arguments(lead_call_id, lead_name, lead_served, sources=sources), lead_raw)
        _, parent_body = await self.history(parent, deepcopy(body))
        self.assertEqual(parent_body["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT], [lead])

        meta[issuer.RECEIPT_META_KEY] = [lead["receipt"], owner["receipt"]]
        body["messages"].pop()
        await issuer.native_history_context(body, self.request, self.user, CHAT, SECRET, metadata=child_metadata)
        self.assertEqual(body["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT], [owner])

    async def test_resumed_parent_keeps_late_worker_inventory_after_an_interposed_turn(self):
        contract = self.session.token("Fictional signed contract", "ORG")
        parent, parent_packet = self.save(None)

        ordinary_user = str(uuid4())
        self.messages[ordinary_user] = {"id": ordinary_user, "role": "user", "parentId": parent,
                                        "content": "What is the status?"}
        ordinary_value = self.session.token("status@example.test", "EMAIL_ADDRESS")
        ordinary_answer, ordinary = self.save(ordinary_user)
        self.chat.chat["history"]["currentId"] = ordinary_answer

        # The worker started from the parent before the independent turn. Its
        # final packet arrives later but is saved against that earlier answer.
        child_chat, child_answer = str(uuid4()), str(uuid4())
        self.store.get_chat_by_id_and_user_id.side_effect = lambda cid, uid: (
            self.chat if uid == USER and cid in {CHAT, child_chat} else None)
        child = self.context.Session(MAPPING_SECRET, USER, CHAT)
        child.import_checkpoint(parent_packet["checkpoint"], parent_packet["receipt"]["producer"])
        worker_value = child.token("Fictional Word signatory", "ORG")
        producer = {"call_id": str(uuid4()), "model": MODEL, "chat_id": child_chat, "message_id": child_answer}
        raw, served = '{ "stage" : "final" }', '{"stage":"final"}'
        child.record_call(producer, "apply-final", "apply_office_batch", raw, served)
        checkpoint = child.checkpoint(producer)
        receipt = protocol.sign_anonymizer_receipt(SECRET, {
            "schema": 1, "actor_id": USER, "root_chat_id": CHAT, "context_id": CHAT, "producer": producer,
            "inventory": child.inventory(), "url_hashes": [], "executions": {},
            "protocol_calls": {"apply-final": {"name": "apply_office_batch",
                "arguments_sha256": protocol.execution_arguments_digest(json.loads(served))}},
            "checkpoint_sha256": protocol.anonymizer_checkpoint_digest(checkpoint),
        })
        meta = self.messages[parent]["meta"]
        meta[issuer.RECEIPT_META_KEY].append(receipt)
        meta[issuer.CHECKPOINT_META_KEY][producer["call_id"]] = checkpoint

        sibling_value = self.session.token("another-branch@example.test", "EMAIL_ADDRESS")
        self.save(parent)
        report = str(uuid4())
        link = "[Final Word](/api/v1/files/synthetic-final/content)"
        self.messages[report] = {"id": report, "role": "user", "parentId": ordinary_answer, "content": link}
        pending = str(uuid4())
        self.messages[pending] = {"id": pending, "role": "assistant", "parentId": report}
        body = {"messages": [{"role": "system", "content": "Deliver the finished document"},
            {"id": ordinary_user, "role": "user", "content": "What is the status?"},
            {"id": ordinary_answer, "role": "assistant", "content": "It is being prepared."},
            {"id": report, "role": "user", "content": link}]}
        before = deepcopy(body["messages"])

        result, body = await self.history(pending, body)

        bundle = body["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT]
        cold = self.context.Session(MAPPING_SECRET, USER, CHAT)
        restored, sources = set(), set()
        for packet in bundle:
            sources.update(cold.import_checkpoint(packet["checkpoint"], packet["receipt"]["producer"], inventory=restored))
        self.assertEqual(result["inventory"], {contract, ordinary_value, worker_value})
        self.assertEqual(restored, result["inventory"])
        self.assertNotIn(sibling_value, restored)
        self.assertEqual(cold.replay_arguments("apply-final", "apply_office_batch", served, sources=sources), raw)
        self.assertEqual(bundle, [ordinary, {"receipt": receipt, "checkpoint": checkpoint}])
        self.assertEqual(body["messages"], before)
        self.assertEqual(protocol.anonymizer_checkpoint_bundle_digest(bundle), result["checkpoint_sha256"])

    async def test_interposed_answer_keeps_exact_root_call_with_same_marker_inventory(self):
        await self.check_interposed_root_replay(opaque=False)

    async def test_interposed_answer_keeps_root_opaque_source_with_same_marker_inventory(self):
        await self.check_interposed_root_replay(opaque=True)

    async def check_interposed_root_replay(self, *, opaque):
        self.session.token("Fictional signed contract", "ORG")
        parent, _ = self.save(None)
        user = str(uuid4())
        self.messages[user] = {"id": user, "role": "user", "parentId": parent, "content": "Office progress?"}
        descendant, ordinary = self.save(user)

        call_id, name = "late-inspection", "inspect_office_document"
        raw, served = '{ "mode": "text" }', '{"mode":"text"}'
        reasoning = {"type": "reasoning", "id": "rs_late",
                     "encrypted_content": "synthetic-opaque", "status": "completed"}
        messages = [{"role": "assistant", "content": "", "output": [reasoning]},
                    {"role": "assistant", "tool_calls": [
                        {"id": call_id, "function": {"name": name, "arguments": served}}]},
                    {"role": "tool", "tool_call_id": call_id, "content": "Inspected"},
                    {"role": "user", "content": "Continue"}]
        if opaque:
            messages = [messages[0], messages[-1]]
        else:
            messages = messages[1:]
        bindings = protocol.anonymizer_opaque_bindings({"messages": messages})
        self.assertEqual(bool(bindings), opaque)
        producer = {"call_id": str(uuid4()), "model": MODEL, "chat_id": CHAT, "message_id": parent}
        request_digest = "a" * 64
        if opaque:
            self.session.record_opaque(bindings, producer, MODEL, "responses", request_digest)
        else:
            self.session.record_call(producer, call_id, name, raw, served)
        checkpoint = self.session.checkpoint(producer)
        receipt = protocol.sign_anonymizer_receipt(SECRET, {
            "schema": 1, "actor_id": USER, "root_chat_id": CHAT, "context_id": CHAT, "producer": producer,
            "inventory": self.session.inventory(), "url_hashes": [], "executions": {},
            "protocol_calls": {call_id: {"name": name,
                "arguments_sha256": protocol.execution_arguments_digest(json.loads(served))}} if not opaque else {},
            "checkpoint_sha256": protocol.anonymizer_checkpoint_digest(checkpoint),
            "request_sha256": request_digest, "native_api": "aresponses", "opaque_protocol": bindings,
        })
        self.assertEqual(receipt["inventory"], ordinary["receipt"]["inventory"])
        meta = self.messages[parent]["meta"]
        meta[issuer.RECEIPT_META_KEY].append(receipt)
        meta[issuer.CHECKPOINT_META_KEY][producer["call_id"]] = checkpoint
        self.messages[parent]["output"] = [
            reasoning,
            {"type": "function_call", "status": "completed", "call_id": call_id, "name": "resolved_executor",
             "arguments": '{"operation":"inspect"}', "provider_function": {"name": name, "arguments": served}},
            {"type": "function_call_output", "status": "failed", "call_id": call_id, "output":
             [{"type": "input_text", "text": "Inspected"}]},
        ]

        self.messages[parent]["output"] = self.messages[parent]["output"][:1] if opaque else self.messages[parent]["output"][1:]

        _, body = await self.history(descendant, {"model": MODEL, "messages": messages})
        bundle = body["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT]
        cold = self.context.Session(MAPPING_SECRET, USER, CHAT)
        sources = set()
        for packet in bundle:
            sources.update(cold.import_checkpoint(packet["checkpoint"], packet["receipt"]["producer"]))
        if opaque:
            cold.admit_opaque(bindings, MODEL, "responses", sources)
        else:
            self.assertEqual(cold.replay_arguments(call_id, name, served, sources=sources), raw)
        self.assertEqual(bundle, [ordinary, {"receipt": receipt, "checkpoint": checkpoint}])
        self.assertEqual(body["messages"], messages)

    async def test_checkpoint_input_proof_respects_signed_receipt_limit_and_stays_with_its_snapshot(self):
        _, checkpoint = self.save(None)
        prior_digest = checkpoint["receipt"]["checkpoint_sha256"]
        producer = checkpoint["receipt"]["producer"]
        scope = {"category": "personal", "actor_id": USER, "context_id": CHAT, "root_chat_id": CHAT,
                 "call_id": producer["call_id"], "chat_id": CHAT, "message_id": producer["message_id"],
                 "model": MODEL, "url_hashes": [], "saved_checkpoint": True, "checkpoints": [checkpoint]}
        principal = SimpleNamespace(authenticated_by_custom_auth=True,
            _corp_anonymizer_verified=(auth._ANONYMIZER_MARKER, scope))
        loader = ModuleType("litellm.proxy.types_utils.utils")
        loader.get_instance_fn = lambda name, **kwargs: getattr(protocol, name.split(".")[-1])

        def sign(call_id):
            return auth.gateway_auth.anonymizer_receipt_signer(principal, inventory=[],
                protocol_calls={call_id: {"name": "inspect_office_document", "arguments_sha256": "b" * 64}},
                request_sha256="c" * 64, native_api="acompletion", checkpoint_sha256="d" * 64)

        with patch.dict(sys.modules, {"litellm.proxy.types_utils.utils": loader}), \
                patch.dict(auth.os.environ, {"OWUI_BUDGET_GATEWAY_SECRET": SECRET}):
            small = sign("x")
            size = len(json.dumps(small, ensure_ascii=False, separators=(",", ":")).encode())
            largest_id = "x" * (1 + protocol.MAX_PROVENANCE_TOKEN_BYTES - size)
            exact = sign(largest_id)
            fallback = sign(largest_id + "x")
        self.assertEqual(len(json.dumps(exact, separators=(",", ":")).encode()), protocol.MAX_PROVENANCE_TOKEN_BYTES)
        self.assertEqual(exact["checkpoint_inputs"], [prior_digest])
        self.assertNotIn("checkpoint_inputs", fallback)
        self.assertEqual(fallback["checkpoint_sha256"], exact["checkpoint_sha256"])
        self.assertEqual(protocol.verify_anonymizer_receipt(SECRET, fallback, actor_id=USER, root_chat_id=CHAT), fallback)
        execution = {key: value for key, value in exact.items() if key not in {"signature", "checkpoint_inputs"}}
        update = protocol.sign_anonymizer_receipt(SECRET, {**execution, "protocol_calls": {}, "url_hashes": ["a" * 64]})
        merged = protocol.merge_anonymizer_receipts(SECRET, exact, update)
        self.assertNotIn("checkpoint_inputs", merged)
        self.assertEqual(merged["url_hashes"], update["url_hashes"])
        self.assertEqual(merged["checkpoint_sha256"], exact["checkpoint_sha256"])

        later = {key: value for key, value in small.items() if key not in {"signature", "checkpoint_inputs"}}
        same = protocol.sign_anonymizer_receipt(SECRET, later)
        self.assertEqual(protocol.merge_anonymizer_receipts(SECRET, small, same)["checkpoint_inputs"], [prior_digest])
        changed = protocol.sign_anonymizer_receipt(SECRET, {**later, "checkpoint_sha256": "e" * 64})
        self.assertNotIn("checkpoint_inputs", protocol.merge_anonymizer_receipts(SECRET, small, changed))
        conflicting = protocol.sign_anonymizer_receipt(SECRET, {**later, "checkpoint_inputs": ["f" * 64]})
        with self.assertRaises(ValueError):
            protocol.merge_anonymizer_receipts(SECRET, small, conflicting)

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

    async def test_oversized_active_bundle_refuses_without_changing_model_context_or_saved_history(self):
        self.session.token("First worker value", "PER")
        first, first_packet = self.save(None)
        self.session = self.context.Session(MAPPING_SECRET, USER, CHAT)
        self.session.token("Second worker value", "PER")
        parent, second_packet = self.save(first)
        one_packet_limit = max(len(json.dumps([packet]).encode()) for packet in (first_packet, second_packet))
        body = {"messages": [{"role": "system", "content": "Keep the full contract context"},
            {"role": "user", "content": "Continue from all documents"}]}
        before, saved = deepcopy(body), deepcopy(self.messages)
        with patch.object(protocol, "ANONYMIZER_CHECKPOINT_MAX_BYTES", one_packet_limit):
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
