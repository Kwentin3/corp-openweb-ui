"""Typed Office owner -> signed durable native history -> JSON-key selection.

No CLI/model/app is launched. Storage executes the already-qualified native
ChatTable method; SQL/Files are fixture leaves. Final native route remains QA.
"""
import ast
import asyncio
from copy import deepcopy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
from typing import Any

from pydantic import BaseModel
import test_anonymizer_context as source_owner
import test_anonymizer_receipts as storage_owner
from test_provenance import protocol, SECRET, USER, OTHER, CHAT, ANSWER, ROOT_CHAT

HERE = Path(__file__).parents[1]
ROOT = HERE.parents[1]
OFFICE = ROOT / "services/officecli-openapi-proof"
sys.path.insert(0, str(OFFICE))
from officecli_openapi_proof.word_text_response import OfficeCliDocumentResult


def public_schema():
    # Execute the actual HTTP models, not a second field/type definition.
    module = ast.parse((OFFICE / "officecli_openapi_proof/app.py").read_text(encoding="utf-8"))
    nodes = [node for node in module.body if isinstance(node, ast.ClassDef)
             and node.name in {"InspectionResponse", "DocumentInspectionResponse"}]
    namespace = {"BaseModel": BaseModel, "Any": Any, "OfficeCliDocumentResult": OfficeCliDocumentResult}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<actual HTTP owner models>", "exec"), namespace)
    schema = namespace["DocumentInspectionResponse"].model_json_schema(ref_template="#/components/schemas/{model}")
    definitions = schema.pop("$defs", {})
    return {"$ref": "#/components/schemas/DocumentInspectionResponse"}, {
        "schemas": {**definitions, "DocumentInspectionResponse": schema}}


def native_resolver():
    source = Path(os.environ.get("GOAL623_NATIVE_TOOLS_SOURCE", ""))
    if not source.is_file():
        raise unittest.SkipTest("Qualified native utils/tools.py source required")
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != "7f1ab18422adbd1443bbb47bcc9f25433503cd0e91d7f0ee7d212bf1e4022f1b":
        raise AssertionError("Native schema resolver artifact drift")
    node = next(node for node in ast.parse(raw).body if isinstance(node, ast.FunctionDef)
                and node.name == "resolve_schema")
    namespace = {"copy": __import__("copy")}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), "exec"), namespace)
    return namespace["resolve_schema"]


def consumer():
    path = HERE.parent / "litellm-anonymizer/guardrail.py"
    module = ast.parse(path.read_text(encoding="utf-8"))
    get = next(node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == "_get")
    owner = next(node for node in module.body if isinstance(node, ast.ClassDef) and node.name == "CorporateAnonymizer")
    methods = [node for node in owner.body if isinstance(node, ast.FunctionDef)
               and node.name in {"_strings", "_response_key_roles"}]
    owner.body = methods
    owner.bases = []
    namespace = {"ContextUnavailable": storage_owner.grammar_owner().ContextUnavailable}
    exec(compile(ast.Module(body=[get, owner], type_ignores=[]), str(path), "exec"), namespace)
    return namespace["CorporateAnonymizer"]


def result_body():
    return {"source": "officecli v1.0.152", "file_id": ROOT_CHAT,
        "source_sha256": "a" * 64, "officecli_result_sha256": "b" * 64,
        "auto_resident_disabled": True, "officecli_result": {"success": True, "data": {
            "totalElements": 2, "elements": [{"path": "/body/p[1]", "type": "paragraph",
            "text": "ООО Пример", "sdt": "Иванов", "formFields": [
                {"name": "Иванов", "type": "text", "value": "ООО Пример"}]}]}}}


class OfficeResponseRoleTests(unittest.TestCase):
    def setUp(self):
        self.base = source_owner.NativeSchemaRoleTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        c = self.base
        # The reused native seam fixture installs its owner modules only inside
        # roles(). This test calls the result-contract owner directly instead.
        modules = patch.dict(sys.modules, c.modules)
        modules.start()
        self.addCleanup(modules.stop)
        c.spec["name"] = "inspect_office_document"
        schema, components = public_schema()
        operation = c.openapi["paths"]["/run"]["post"]
        operation["operationId"] = "inspect_office_document"
        operation["responses"] = {"200": {"content": {"application/json": {"schema": schema}}}}
        c.openapi["components"] = components
        c.native.resolve_schema = native_resolver()
        c.function = c.native.get_tools(c.request, c.user, c.metadata, c.server, "inspect_office_document", "officecli")
        c.tool["callable"] = c.function
        c.tool["spec"] = deepcopy(c.spec)
        c.advertised = {"inspect_office_document": {"type": "function", "function": deepcopy(c.spec)}}
        self.contract = source_owner.issuer._office_response_contract(c.tool, "inspect_office_document", c.advertised,
            c.request, c.user, c.metadata)
        self.assertIsNotNone(self.contract)
        self.assertEqual(self.contract["schema_id"], "urn:officecli:1.0.152:word:view:text")

    def test_office_response_actual_source_not_caller_schema_picture(self):
        c = self.base
        c.tool["callable"] = lambda **kwargs: None
        self.assertIsNone(source_owner.issuer._office_response_contract(c.tool, "inspect_office_document", c.advertised,
            c.request, c.user, c.metadata))
        c.tool["callable"] = c.function
        c.tool["spec"]["description"] = "mutated caller picture"
        self.assertIsNone(source_owner.issuer._office_response_contract(c.tool, "inspect_office_document", c.advertised,
            c.request, c.user, c.metadata))

    def test_office_response_other_command_mode_or_producer_cannot_inherit_roles(self):
        native = result_body()
        applicable = source_owner.issuer._office_response_applicable
        self.assertTrue(applicable(self.contract, native, {"command": "view", "mode": "text"}))
        for payload in ({"command": "get", "mode": "text"}, {"command": "view", "mode": "outline"}, {}):
            self.assertFalse(applicable(self.contract, native, payload))
        for source in ("officecli v1.0.153", "xlsx caller picture", "pptx caller picture"):
            self.assertFalse(applicable(self.contract, {**native, "source": source}, {"command": "view", "mode": "text"}))

    def test_office_response_unknown_keys_and_all_human_values_still_enter_ner(self):
        body = result_body()
        body["officecli_result"]["data"]["Иванов"] = {"ООО Пример": "Иванов"}
        descriptor = source_owner.issuer._office_response_roles(self.contract)
        protocol._anonymizer_response_roles(descriptor)
        guard = consumer()
        slots = []
        guard._strings([body], 0, slots, json_context=True,
            schema_roles=guard._response_key_roles(body, descriptor))
        machine = [slot[2] for slot in slots if slot[5] == "json_key"]
        values = [slot[2] for slot in slots if slot[5] == "text"]
        self.assertNotIn("totalElements", machine)
        self.assertNotIn("formFields", machine)
        self.assertIn("Иванов", machine)
        self.assertIn("ООО Пример", machine)
        self.assertGreaterEqual(values.count("ООО Пример"), 2)
        self.assertGreaterEqual(values.count("Иванов"), 3)
        # Same-shaped JSON without native result authority gets no key roles.
        ordinary = []
        guard._strings([deepcopy(body)], 0, ordinary, json_context=True)
        self.assertIn("totalElements", [slot[2] for slot in ordinary if slot[5] == "json_key"])

    def test_office_response_retained_actual_load_and_inspect(self):
        path = Path(os.environ.get("GOAL623_OFFICE_RESULT_FIXTURE", ""))
        if not path.is_file():
            self.skipTest("Actual retained Office result fixture required")
        report = json.loads(path.read_text(encoding="utf-8"))
        load, inspect = report["office_effects"][:2]
        self.assertEqual(load["name"], "load_officecli_skill")
        self.assertNotIn("officecli_result", load["data"])
        self.assertEqual(inspect["name"], "inspect_office_document")
        body = deepcopy(inspect["data"])
        roles = source_owner.issuer._office_response_roles(self.contract)
        guard = consumer()
        slots = []
        guard._strings([body], 0, slots, json_context=True, schema_roles=guard._response_key_roles(body, roles))
        machine = [slot[2] for slot in slots if slot[5] == "json_key"]
        self.assertNotIn("totalElements", machine)
        self.assertNotIn("formFields", machine)
        self.assertIn("totalElements", roles["projection"]["properties"]["officecli_result"]["properties"]["data"]["properties"])

    def test_office_response_300_elements_do_not_grow_persisted_projection(self):
        descriptor = source_owner.issuer._office_response_roles(self.contract)
        encoded = json.dumps(protocol._anonymizer_response_roles(descriptor), sort_keys=True)
        body = result_body()
        element = body["officecli_result"]["data"]["elements"][0]
        body["officecli_result"]["data"]["elements"] = [deepcopy(element) for _ in range(300)]
        body["officecli_result"]["data"]["totalElements"] = 300
        # A known spelling at an unknown document-derived position is NOT public.
        body["officecli_result"]["data"]["custom"] = {"totalElements": "ООО Пример"}
        self.assertEqual(encoded, json.dumps(source_owner.issuer._office_response_roles(self.contract), sort_keys=True))
        self.assertLess(len(encoded), 4096)
        self.assertNotIn("Иванов", encoded)
        guard = consumer()
        slots = []
        guard._strings([body], 0, slots, json_context=True,
            schema_roles=guard._response_key_roles(body, descriptor))
        machine = [slot[2] for slot in slots if slot[5] == "json_key"]
        self.assertEqual(machine.count("totalElements"), 1)
        self.assertNotIn("formFields", machine)
        self.assertGreaterEqual([slot[2] for slot in slots if slot[5] == "text"].count("ООО Пример"), 600)

    def test_office_response_empty_union_alternative_grants_no_keys(self):
        guard = consumer()
        value = {"machine": "ООО Пример"}
        for keyword in ("anyOf", "oneOf"):
            contract = {"schema_id": "urn:synthetic", "schema_sha256": "a" * 64,
                "schema": {keyword: [{"properties": {"machine": {}}}, {}]}}
            descriptor = source_owner.issuer._office_response_roles(contract)
            self.assertEqual(descriptor["projection"][keyword][1], {})
            self.assertEqual(guard._response_key_roles(value, descriptor), {})
        # Empty allOf is neutral; the declared property still belongs to it.
        contract["schema"] = {"allOf": [{"properties": {"machine": {}}}, {}]}
        descriptor = source_owner.issuer._office_response_roles(contract)
        self.assertEqual(guard._response_key_roles(value, descriptor)[id(value)]["keys"], {"machine"})

    def test_office_response_actual_native_mapping_rejects_changed_or_foreign_text_slot(self):
        path = Path(os.environ.get("GOAL623_OFFICE_RESULT_FIXTURE", ""))
        if not path.is_file():
            self.skipTest("Actual retained Office request required")
        report = json.loads(path.read_text(encoding="utf-8"))
        data = deepcopy(report["final_native_observation"]["contexts"][3]["before"])
        sys.path.insert(0, str(HERE.parent / "litellm-anonymizer"))
        name = "qualified_office_guardrail"
        spec = importlib.util.spec_from_file_location(name, HERE.parent / "litellm-anonymizer/guardrail.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        self.addCleanup(sys.modules.pop, name, None)
        spec.loader.exec_module(module)
        calls = [item for item in data["input"] if item.get("type") == "function_call"
                 and item.get("name") == "inspect_office_document"]
        self.assertEqual(len(calls), 1)
        identifier = calls[0]["call_id"]
        result = next(item for item in data["input"] if item.get("type") == "function_call_output"
                      and item.get("call_id") == identifier)
        self.assertIsInstance(result["output"], str)
        permission = {"kind": "office_response", "text_sha256": hashlib.sha256(result["output"].encode()).hexdigest(),
            "file_id": ROOT_CHAT, "source_sha256": "a" * 64,
            "response_roles": source_owner.issuer._office_response_roles(self.contract)}
        state = SimpleNamespace(api="responses", scope={"trusted_inputs": {identifier: permission}})
        def selected(value):
            inputs = module.ResponsesInputHandler()._extract_guardrail_inputs(value, value["input"], ()).inputs
            return module.CorporateAnonymizer._native_result_text_permissions(inputs, value, state)
        self.assertEqual(len(selected(data)), 1)
        changed = deepcopy(data)
        next(item for item in changed["input"] if item.get("type") == "function_call_output"
             and item.get("call_id") == identifier)["output"] += " "
        with self.assertRaises(module.ContextUnavailable):
            selected(changed)
        foreign = deepcopy(data)
        item = next(item for item in foreign["input"] if item.get("type") == "function_call_output"
                    and item.get("call_id") == identifier)
        item.clear()
        item.update(type="message", role="user", tool_call_id=identifier,
                    content=[{"type": "input_text", "text": result["output"]}])
        with self.assertRaises(module.ContextUnavailable):
            selected(foreign)


class OfficeResponseHistoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await storage_owner.NativeStorageTests.asyncSetUp(self)
        c = OfficeResponseRoleTests()
        c.setUp()
        self.addCleanup(c.doCleanups)
        self.contract = c.contract
        self.body = result_body()
        self.params = {"file_id": ROOT_CHAT, "command_payload": {"command": "view", "mode": "text"}}
        self.text = source_owner.issuer._native_tool_text(self.body)
        self.roles = source_owner.issuer._office_response_roles(self.contract)

    async def saved_inspection(self):
        # Reuse the one existing Session checkpoint/receipt transaction.
        mapping_secret = b"synthetic-mapping-secret-at-least-32-bytes"
        source = storage_owner.grammar_owner().Session(mapping_secret, USER, CHAT)
        self.marker = source.token("ООО Пример", "ORG")
        own = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]["receipt"]
        self.checkpoint = source.checkpoint(own["producer"])
        signed = protocol.sign_anonymizer_receipt(SECRET, {**own, "inventory": [self.marker],
            "checkpoint_sha256": protocol.anonymizer_checkpoint_digest(self.checkpoint)})
        await source_owner.issuer.accept_native_anonymizer_receipt({"choices": [], "provider_specific_fields": {
            "corporate_anonymizer_receipt": signed, protocol.ANONYMIZER_CHECKPOINT_FIELD: self.checkpoint}},
            self.metadata, self.request, required=True)
        await source_owner.issuer._record_native_execution(self.request, self.metadata, "inspect_office_document", self.params,
            self.body, "office_response", file_id=ROOT_CHAT, source_sha256="a" * 64, response_roles=self.roles)
        self.normalized[(CHAT, ANSWER)]["output"] = [
            {"type": "function_call", "call_id": "inspect-call", "name": "inspect_office_document", "arguments": json.dumps(self.params)},
            {"type": "function_call_output", "call_id": "inspect-call", "status": "completed", "output": self.text}]
        return {"messages": [
            {"role": "assistant", "tool_calls": [{"id": "inspect-call", "function": {
                "name": "inspect_office_document", "arguments": json.dumps(self.params)}}]},
            {"role": "tool", "tool_call_id": "inspect-call", "content": self.text}]}

    async def test_office_response_next_turn_fresh_owner_recovers_only_matching_result(self):
        body = await self.saved_inspection()
        fresh = SimpleNamespace(state=SimpleNamespace())
        file = AsyncMock(return_value=(None, "a" * 64, None))
        with patch.object(source_owner.issuer, "_office_file", file):
            resumed = await source_owner.issuer.native_history_context(body, fresh, self.user, CHAT, SECRET)
            permission = resumed["trusted_inputs"]["inspect-call"]
            self.assertEqual(permission["response_roles"], self.roles)
            self.assertEqual(permission["kind"], "office_response")
            packet = body["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT][0]
            self.assertEqual(packet["checkpoint"], self.checkpoint)
            restarted = storage_owner.grammar_owner().Session(b"synthetic-mapping-secret-at-least-32-bytes", USER, CHAT)
            restarted.import_checkpoint(packet["checkpoint"], packet["receipt"]["producer"])
            self.assertEqual(restarted.restore(self.marker), "ООО Пример")
            file.assert_awaited_with(ROOT_CHAT, self.user, CHAT, SECRET, require_classified=False)
            # Mutation of actual body + its self-declared digest is not authority.
            changed = deepcopy(self.body)
            changed["officecli_result"]["data"]["elements"][0]["text"] = "ООО Другая"
            changed["officecli_result_sha256"] = hashlib.sha256(json.dumps(changed["officecli_result"]).encode()).hexdigest()
            body["messages"][1]["content"] = source_owner.issuer._native_tool_text(changed)
            rejected = await source_owner.issuer.native_history_context(body, fresh, self.user, CHAT, SECRET)
            self.assertEqual(rejected["trusted_inputs"], {})
            # Late mutation of saved source AND current body cannot recompute HMAC.
            self.normalized[(CHAT, ANSWER)]["output"][1]["output"] = body["messages"][1]["content"]
            rejected = await source_owner.issuer.native_history_context(body, fresh, self.user, CHAT, SECRET)
            self.assertEqual(rejected["trusted_inputs"], {})

    async def test_office_response_foreign_actor_root_and_file_snapshot_cannot_reuse_roles(self):
        body = await self.saved_inspection()
        fresh = SimpleNamespace(state=SimpleNamespace())
        with patch.object(source_owner.issuer, "_office_file", AsyncMock(return_value=(None, "b" * 64, None))):
            result = await source_owner.issuer.native_history_context(body, fresh, self.user, CHAT, SECRET)
            self.assertEqual(result["trusted_inputs"], {})
        signed = self.normalized[(CHAT, ANSWER)]["meta"][source_owner.issuer.RECEIPT_META_KEY][0]
        for actor, root in ((OTHER, CHAT), (USER, ROOT_CHAT)):
            with self.assertRaises(protocol.ProtocolError):
                protocol.verify_anonymizer_receipt(SECRET, signed, actor_id=actor, root_chat_id=root)
        forged = deepcopy(signed)
        execution = next(iter(forged["executions"].values()))
        execution["response_roles"]["projection"]["properties"]["Иванов"] = {}
        with self.assertRaises(protocol.ProtocolError):
            protocol.verify_anonymizer_receipt(SECRET, forged, actor_id=USER, root_chat_id=CHAT)
