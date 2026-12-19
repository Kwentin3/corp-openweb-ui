"""Typed Office owner -> signed durable native history -> JSON-key selection.

No CLI/model/app is launched. Storage executes the already-qualified native
ChatTable method; SQL/Files are fixture leaves. Final native route remains QA.
"""
import ast
import asyncio
from copy import deepcopy
from functools import partial, update_wrapper, wraps
import hashlib
import importlib.util
import inspect
import logging
import json
import os
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
from typing import Any, get_args, get_type_hints

from pydantic import BaseModel, Field, computed_field
import test_anonymizer_context as source_owner
import test_anonymizer_receipts as storage_owner
from test_provenance import protocol, SECRET, USER, OTHER, CHAT, ANSWER, ROOT_CHAT

HERE = Path(__file__).parents[1]
ROOT = HERE.parents[1]
OFFICE = ROOT / "services/officecli-openapi-proof"
sys.path.insert(0, str(OFFICE))
from officecli_openapi_proof.word_text_response import OfficeCliDocumentResult, OfficeCliWordOutlineEnvelope


def public_schema(model_name="DocumentInspectionResponse", *, mode="validation"):
    # Execute the actual HTTP models, not a second field/type definition.
    module = ast.parse((OFFICE / "officecli_openapi_proof/app.py").read_text(encoding="utf-8"))
    nodes = [node for node in module.body if isinstance(node, ast.ClassDef)
             and node.name in {"InspectionResponse", "DocumentInspectionResponse", "ApplyResponse"}]
    namespace = {"BaseModel": BaseModel, "Any": Any, "Field": Field, "computed_field": computed_field,
        "OfficeCliDocumentResult": OfficeCliDocumentResult}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<actual HTTP owner models>", "exec"), namespace)
    schema = namespace[model_name].model_json_schema(mode=mode, ref_template="#/components/schemas/{model}")
    definitions = schema.pop("$defs", {})
    return {"$ref": "#/components/schemas/" + model_name}, {
        "schemas": {**definitions, model_name: schema}}


def native_resolver():
    source = Path(os.environ.get("GOAL623_NATIVE_TOOLS_SOURCE", ""))
    if not source.is_file():
        raise unittest.SkipTest("Qualified native utils/tools.py source required")
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() not in {
        "7f1ab18422adbd1443bbb47bcc9f25433503cd0e91d7f0ee7d212bf1e4022f1b",  # accepted 0.12.2
        "751081fc53fb4de839e4a9cde09eec9c8b1846469f0a7747facde8eedf88b095",  # official 0.14.0
    }:
        raise AssertionError("Native schema resolver artifact drift")
    node = next(node for node in ast.parse(raw).body if isinstance(node, ast.FunctionDef)
                and node.name == "resolve_schema")
    namespace = {"copy": __import__("copy")}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), "exec"), namespace)
    return namespace["resolve_schema"]


def native_tool_factory():
    # Reuse the qualified source fixture; a mounted tools.py does not install
    # the WebUI package in the native Gateway unit image. Execute the actual
    # factory/wrappers/schema owners, just as native_formatter executes its owner.
    source = Path(native_resolver().__code__.co_filename)
    names = {"get_tools", "get_async_tool_function_and_apply_extra_params", "get_updated_tool_function",
        "guard_tool_enabled", "OPENAPI_HTTP_METHODS", "resolve_schema", "convert_openapi_to_tool_payload",
        "clean_properties", "clean_openai_tool_schema"}
    nodes = [node for node in ast.parse(source.read_bytes()).body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names
        or isinstance(node, ast.Assign) and any(getattr(target, "id", None) in names for target in node.targets)]
    if len(nodes) != len(names):
        raise AssertionError("Native tool factory owner shape changed")
    module = ModuleType("open_webui.utils.tools")
    module.__file__ = str(source)
    module.__dict__.update(copy=__import__("copy"), inspect=inspect, re=__import__("re"),
        log=logging.getLogger("native_tool_factory"), partial=partial, update_wrapper=update_wrapper, wraps=wraps,
        get_args=get_args, get_type_hints=get_type_hints,
        ENABLE_TOOLS=True, ENABLE_TOOL_SERVERS=True, BYPASS_ADMIN_ACCESS_CONTROL=False,
        Groups=None, Config=None,
        AccessGrants=SimpleNamespace(get_accessible_resource_ids=AsyncMock(return_value=set())),
        sync_tool_sandbox_engine=AsyncMock(return_value=None))
    # These are the existing fixed IO leaves patched by recorded_raw_apply;
    # an unbound leaf must fail rather than initiate app/DB/HTTP work.
    for name in ("get_tool_servers", "has_connection_access", "build_tool_server_headers", "execute_tool_server"):
        setattr(module, name, AsyncMock(side_effect=AssertionError("Unbound native IO leaf: " + name)))
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec",
        flags=__import__("__future__").annotations.compiler_flag, dont_inherit=True), module.__dict__)
    return module


def native_formatter(version):
    # Execute the qualified stock owner, including its actual image extractor;
    # external JSON results must never take MCP/storage/download branches.
    variable = "GOAL623_NATIVE_FORMATTER_SOURCE" if version == "0.14.0" else "GOAL623_NATIVE_FORMATTER_0122_SOURCE"
    source = Path(os.environ.get(variable, ""))
    if not source.is_file():
        raise unittest.SkipTest("Qualified stock tool formatter source required: " + variable)
    expected = {"0.14.0": {"fc16257360ff5216836c3bfe804f03316a6fa84a54730305a2776ddc1d9be1c1"},
                "0.12.2": {
                    "4e5586d7218a85e59dff94c779bea07c33a3f6a3202275abd838f91c9181eee5",  # retained installation
                    "a4139811ba7e75b12dc4590be69623332293a3eb724bb8b536718887d23ee52e",  # pinned official v0.12.2
                }}
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() not in expected[version]:
        raise AssertionError("Native formatter source artifact drift")
    tree = ast.parse(raw)
    nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        and n.name in {"process_tool_result", "extract_base64_images"}
        or isinstance(n, ast.Assign) and any(getattr(t, "id", None) == "BASE64_IMAGE_DATA_URI_RE" for t in n.targets)]
    if len(nodes) != 3:
        raise AssertionError("Native formatter owner shape changed")
    from starlette.responses import HTMLResponse
    module = ModuleType("open_webui.utils.middleware")
    module.__file__ = str(source)
    module.__dict__.update(json=json, re=__import__("re"), Any=Any, HTMLResponse=HTMLResponse,
        Config=SimpleNamespace(get=AsyncMock(return_value=None)),
        get_file_url_from_base64=AsyncMock(side_effect=AssertionError("Unexpected native file IO")),
        save_tool_result_to_machine=AsyncMock(side_effect=AssertionError("Unexpected truncation IO")))
    sys.modules[module.__name__] = module
    if version == "0.14.0":
        mcp = Path(os.environ.get("GOAL623_NATIVE_MCP_APPS_SOURCE", str(source.parent / "mcp/apps.py")))
        raw_mcp = mcp.read_bytes()
        if hashlib.sha256(raw_mcp).hexdigest() != "ccd1bd79ff3577db0ab16126ffda37fd8e0038f1bb2c46d3cfa48e52f4cdbdb5":
            raise AssertionError("Native MCP result marker source drift")
        node = next(n for n in ast.parse(raw_mcp).body if isinstance(n, ast.ClassDef) and n.name == "MCPAppResult")
        module.__dict__["dataclass"] = __import__("dataclasses").dataclass
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(mcp), "exec"), module.__dict__)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), module.__dict__)
    env = ModuleType("open_webui.env"); env.VERSION = version
    sys.modules["open_webui.env"] = env
    return module


def consumer():
    path = HERE.parent / "litellm-anonymizer/guardrail.py"
    module = ast.parse(path.read_text(encoding="utf-8"))
    get = next(node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == "_get")
    owner = next(node for node in module.body if isinstance(node, ast.ClassDef) and node.name == "CorporateAnonymizer")
    methods = [node for node in owner.body if isinstance(node, ast.FunctionDef)
               and node.name in {"_strings", "_response_key_roles", "_images"}]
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
        # The native Responses handler lazily uses this Pydantic type. Import
        # it before the temporary module fixture, so fixture cleanup cannot
        # remove its module while Pydantic still holds the cached RootModel.
        __import__("pydantic.root_model")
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
        c.metadata["tools"] = {"inspect_office_document": c.tool}
        c.advertised = {"inspect_office_document": {"type": "function", "function": deepcopy(c.spec)}}
        self.contract = source_owner.issuer._office_response_contract(c.tool, "inspect_office_document", c.advertised,
            c.request, c.user, c.metadata)
        self.assertIsNotNone(self.contract)
        self.assertEqual(self.contract["schema_id"], "officecli:inspect_office_document")

    def test_native_apply_response_schema_binds_ids_but_keeps_result_values_dynamic(self):
        c = self.base
        name = "apply_office_batch"
        schema, components = public_schema("ApplyResponse", mode="serialization")
        operation = c.openapi["paths"]["/run"]["post"]
        operation["operationId"] = name
        operation["responses"] = {"200": {"content": {"application/json": {"schema": schema}}}}
        c.openapi["components"] = components
        c.spec["name"] = name
        c.tool["spec"] = deepcopy(c.spec)
        c.metadata["tools"] = {name: c.tool}
        advertised = {name: {"type": "function", "function": deepcopy(c.spec)}}
        contract = source_owner.issuer._office_response_contract(c.tool, name, advertised, c.request, c.user, c.metadata)
        self.assertIsNotNone(contract)
        roles = source_owner.issuer._office_response_roles(contract)
        protocol._anonymizer_response_roles(roles)
        self.assertTrue({"source_file_id", "source_sha256", "result_file_id", "result_sha256", "download_url"}
            <= roles["projection"]["properties"].keys())
        body = {"source_file_id": ROOT_CHAT, "source_sha256": "a" * 64, "result_file_id": ANSWER,
            "result_sha256": "b" * 64, "result_file": {"filename": "ООО Пример", "output": "other"},
            "batch_result": {"success": True, "data": {"results": [
                {"index": 0, "success": True, "output": "Иван Иванов", "custom": "field"}]}}}
        guard, slots = consumer(), []
        guard._strings([body], 0, slots, json_context=True,
            schema_roles=guard._response_key_roles(body, roles))
        keys = [slot[2] for slot in slots if slot[5] == "json_key"]
        self.assertNotIn("source_file_id", keys)
        self.assertEqual(keys.count("output"), 1)  # Only the unrelated result_file key.
        self.assertIn("custom", keys)
        self.assertIn("Иван Иванов", [slot[2] for slot in slots if slot[5] == "text"])
        self.assertIn("ООО Пример", [slot[2] for slot in slots if slot[5] == "text"])

    def test_office_response_actual_source_not_caller_schema_picture(self):
        c = self.base
        c.tool["callable"] = None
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
            self.assertTrue(applicable(self.contract, {**native, "source": source}, {"command": "view", "mode": "text"}))

    def test_native_query_and_nonroot_get_share_bounded_node_positions_without_value_trust(self):
        from officecli_openapi_proof.word_text_response import OfficeCliWordNodesEnvelope
        c, guard = self.base, consumer()
        def node(kind, format, children=()):
            return {"path": "/body", "type": kind, "childCount": len(children),
                    "format": format, "children": list(children), "Иванов": "ООО Пример"}
        def result(*nodes):
            body = result_body()
            body["officecli_result"] = {"success": True, "data": {"matches": len(nodes), "results": list(nodes)},
                "pagination": {"offset": 0, "returned": len(nodes), "total": len(nodes), "complete": True, "next_offset": None}}
            return body
        def contract_for(body):
            return source_owner.issuer._office_response_contract(c.tool, "inspect_office_document", c.advertised,
                c.request, c.user, c.metadata, mode="nodes", data=body)
        def strings(body):
            roles = source_owner.issuer._office_response_roles(contract_for(body))
            protocol._anonymizer_response_roles(roles)
            slots = []
            guard._strings([body], 0, slots, json_context=True, schema_roles=guard._response_key_roles(body, roles))
            return roles, [s[2] for s in slots if s[5] == "json_key"], [s[2] for s in slots if s[5] == "text"]
        field = node("formfield", {"name": "ООО Пример", "enabled": True, "calcOnExit": True, "lastModifiedBy": "Иванов"})
        form = result(field)
        table = result(node("table", {"tblLook": "Иванов", "firstRow": True, "firstCol": True,
            "bandedRows": True, "colWidths": "10dxa", "lastModifiedBy": "Иванов"},
            [node("row", {}, [node("cell", {"hideMark": True})])]))
        for body, public in ((form, {"calcOnExit"}), (table, {"tblLook", "firstRow", "firstCol", "bandedRows", "colWidths", "hideMark"})):
            before = deepcopy(body)
            validated = OfficeCliWordNodesEnvelope.model_validate(body["officecli_result"], strict=True)
            self.assertEqual(validated.model_dump(mode="json", exclude_unset=True), before["officecli_result"])
            self.assertEqual(body, before)
            _, keys, values = strings(body)
            self.assertTrue(public.isdisjoint(keys))
            self.assertNotIn("childCount", keys)
            self.assertNotIn("next_offset", keys)
            self.assertIn("lastModifiedBy", keys)
            self.assertIn("Иванов", keys)
            self.assertIn("Иванов", values)  # Even a described string property is document data.
        self.assertIn("enabled", strings(form)[1])
        foreign = node("unseen-native-node", {"calcOnExit": "Иванов"}, [node("unseen-child", {"hideMark": "Иванов"})])
        foreign_table = deepcopy(table)
        foreign_table["officecli_result"]["data"]["results"][0]["children"][0]["type"] = "unseen-row"
        for body, private_key in ((result(foreign), "calcOnExit"), (result(field, foreign), "calcOnExit"),
                (result(node("formfield", {"calcOnExit": "Иванов"})), "calcOnExit"), (foreign_table, "hideMark")):
            before = deepcopy(body)
            OfficeCliWordNodesEnvelope.model_validate(body["officecli_result"], strict=True)
            self.assertEqual(body, before)
            _, keys, values = strings(body)
            self.assertIn(private_key, keys)
            self.assertIn("Иванов", values)
        malformed = {**form, "officecli_result": {"success": True, "data": {"results": "opaque"}}}
        self.assertIsNone(contract_for(malformed))
        contract = contract_for(form)
        self.assertTrue(source_owner.issuer._office_response_applicable(contract, form,
            {"command": "get", "path": "/formfield[1]", "depth": 2}))
        async def inspect_office_document(file_id, command_payload):
            return deepcopy(form), {}
        c.tool["callable"] = inspect_office_document
        record = AsyncMock()
        with patch.object(source_owner.issuer, "_office_file", AsyncMock(return_value=(
                None, form["source_sha256"], {"stage": "approved_baseline"}))), \
                patch.object(source_owner.issuer, "_record_native_execution", record):
            async def run():
                await source_owner.issuer._office_permissions({}, c.metadata, c.request, c.user, CHAT, SECRET, c.advertised)
                await c.tool["callable"](file_id=form["file_id"], command_payload={"command": "query", "selector": "formfield"})
            asyncio.run(run())
        record.assert_awaited_once()
        self.assertEqual(record.await_args.kwargs["response_roles"], source_owner.issuer._office_response_roles(contract))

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


    def outline_contract(self):
        c = self.base
        result = source_owner.issuer._office_response_contract(c.tool, "inspect_office_document", c.advertised,
            c.request, c.user, c.metadata, mode="outline")
        self.assertIsNotNone(result)
        self.assertNotEqual(result["schema_sha256"], self.contract["schema_sha256"])
        return result


    def test_native_stats_histogram_labels_are_masked_values_not_machine_keys(self):
        from pydantic import ValidationError
        from officecli_openapi_proof.word_text_response import OfficeCliWordStatsEnvelope

        raw = {"success": True, "data": dict(paragraphs=4, words=8, totalCharacters=50,
            emptyParagraphs=0, consecutiveSpaces=0, oleObjects=0,
            styleDistribution={"Иванов": 3, "ООО Пример": 1}, fontUsage={}, fontSizeUsage={"10pt": 4})}
        before = deepcopy(raw)
        body = result_body()
        body["officecli_result"] = OfficeCliWordStatsEnvelope.model_validate(raw).model_dump(exclude_unset=True)
        self.assertEqual(raw, before)
        data = body["officecli_result"]["data"]
        for key in ("styleDistribution", "fontUsage", "fontSizeUsage"):
            self.assertEqual(data[key], [{"label": label, "count": count} for label, count in raw["data"][key].items()])
        self.assertEqual(OfficeCliWordStatsEnvelope.model_validate(
            {"success": True, "data": {}}).model_dump(exclude_unset=True)["data"], {})
        changed = deepcopy(raw); changed["data"]["styleDistribution"]["Иванов"] = "3"
        with self.assertRaises(ValidationError):
            OfficeCliWordStatsEnvelope.model_validate(changed, strict=True)
        c = self.base
        contract = source_owner.issuer._office_response_contract(c.tool, "inspect_office_document", c.advertised,
            c.request, c.user, c.metadata, mode="stats")
        self.assertIsNotNone(contract)
        payload = {"command": "view", "mode": "stats"}
        self.assertTrue(source_owner.issuer._office_response_applicable(contract, body, payload))
        self.assertFalse(source_owner.issuer._office_response_applicable(
            contract, {**body, "source": "officecli v1.0.153"}, payload))
        roles = source_owner.issuer._office_response_roles(contract)
        protocol._anonymizer_response_roles(roles)
        guard, slots = consumer(), []
        guard._strings([body], 0, slots, json_context=True, schema_roles=guard._response_key_roles(body, roles))
        machine = [slot[2] for slot in slots if slot[5] == "json_key"]
        self.assertTrue(set(data).isdisjoint(machine))
        self.assertIn("Иванов", [slot[2] for slot in slots if slot[5] == "text"])
        masked = asyncio.run(self.mask_outline(body, roles))
        self.assertNotIn("Иванов", json.dumps(masked, ensure_ascii=False))
        self.assertIn("[[PER:", masked["officecli_result"]["data"]["styleDistribution"][0]["label"])
        foreign = deepcopy(body); foreign["officecli_result"]["data"]["extra"] = {"Иванов": 1}
        with self.assertRaisesRegex(Exception, "машинном ключе"):
            asyncio.run(self.mask_outline(foreign, roles))


    def outline_body(self):
        body = result_body()
        body["officecli_result"]["data"] = {"fileName": "Иванов.docx", "paragraphs": 51, "tables": 4,
            "images": 0, "equations": 0, "formfields": 71, "headers": ["ООО Пример"], "footers": ["Иванов"],
            "watermark": "ООО Пример", "headings": [
                {"line": 1, "text": "ООО Пример", "style": "Личный стиль Иванов", "level": 3}]}
        return body

    def test_native_outline_uses_same_file_snapshot_and_execution_receipt_owner(self):
        c, body = self.base, self.outline_body()
        expected = self.outline_contract()
        applicable = source_owner.issuer._office_response_applicable
        self.assertTrue(applicable(expected, body, {"command": "view", "mode": "outline"}))
        self.assertFalse(applicable(expected, body, {"command": "view", "mode": "text"}))
        self.assertFalse(applicable(expected, body, {"command": "get", "mode": "outline"}))
        async def inspect_office_document(file_id, command_payload):
            return body, {}
        c.tool["callable"] = inspect_office_document
        file = AsyncMock(return_value=(None, body["source_sha256"], {"stage": "approved_baseline"}))
        record = AsyncMock()
        params = {"file_id": body["file_id"], "command_payload": {"command": "view", "mode": "outline"}}
        async def run():
            with patch.object(source_owner.issuer, "_office_file", file), \
                    patch.object(source_owner.issuer, "_record_native_execution", record):
                await source_owner.issuer._office_permissions({}, c.metadata, c.request, c.user, CHAT, SECRET, c.advertised)
                await c.tool["callable"](**params)
                self.assertEqual(record.await_count, 1)
                self.assertEqual(record.await_args.args[2:4], ("inspect_office_document", params))
                self.assertEqual(record.await_args.args[5], "office_response")
                self.assertEqual(record.await_args.kwargs, {"file_id": body["file_id"],
                    "source_sha256": body["source_sha256"],
                    "response_roles": source_owner.issuer._office_response_roles(expected)})
                record.reset_mock()
                body["source_sha256"] = "c" * 64
                with self.assertRaisesRegex(ValueError, "anonymizer_office_read_snapshot"):
                    await c.tool["callable"](**params)
                record.assert_not_awaited()
        asyncio.run(run())

    def test_native_outline_structural_positions_do_not_exempt_values_or_unknown_keys(self):
        body, contract = self.outline_body(), self.outline_contract()
        body["officecli_result"]["data"]["Иванов"] = {"tables": "ООО Пример"}
        OfficeCliWordOutlineEnvelope.model_validate(body["officecli_result"], strict=True)
        roles = source_owner.issuer._office_response_roles(contract)
        protocol._anonymizer_response_roles(roles)
        guard, slots = consumer(), []
        guard._strings([body], 0, slots, json_context=True, schema_roles=guard._response_key_roles(body, roles))
        machine = [slot[2] for slot in slots if slot[5] == "json_key"]
        values = [slot[2] for slot in slots if slot[5] == "text"]
        self.assertEqual(machine.count("tables"), 1)  # unknown nested data stays protected
        self.assertNotIn("footers", machine)
        self.assertNotIn("headings", machine)
        self.assertIn("Иванов", machine)
        for value in ("Иванов.docx", "Иванов", "ООО Пример", "Личный стиль Иванов"):
            self.assertIn(value, values)
        self.assertNotIn("Иванов", json.dumps(roles, ensure_ascii=False))

    def root_body(self):
        body = result_body()
        body["officecli_result"]["data"] = {"matches": 1, "results": [{
            "path": "/", "type": "document", "childCount": 1,
            "format": {"author": "Иванов", "lastModifiedBy": "Петров", "pageWidth": "21cm"},
            "children": [{"path": "/body", "type": "body", "childCount": 0,
                          "format": {}, "children": []}]}]}
        return body

    def root_contract(self):
        c = self.base
        # Synthetic installed-help metadata for the unit fixture. The bounded
        # native run replaces public_schema with actual app.openapi() output.
        properties = c.openapi["components"]["schemas"]["OfficeCliWordRootFormat"]["properties"]
        for name in ("author", "lastModifiedBy", "pageWidth"):
            properties.setdefault(name, {})
        return source_owner.issuer._office_response_contract(c.tool, "inspect_office_document", c.advertised,
            c.request, c.user, c.metadata, mode="get")

    def test_root_get_contract_has_only_root_properties_and_requires_actual_producer(self):
        c, body, contract = self.base, self.root_body(), self.root_contract()
        self.assertIsNotNone(contract)
        applicable = source_owner.issuer._office_response_applicable
        payload = {"command": "get", "path": "/", "depth": 2}
        self.assertTrue(applicable(contract, body, payload))
        self.assertTrue(applicable(contract, body, {"command": "get", "path": "/"}))
        for changed in ({**payload, "path": "/body"}, {**payload, "depth": 3},
                        {**payload, "depth": True}, {"command": "view", "mode": "text"}):
            self.assertFalse(applicable(contract, body, changed))
        self.assertFalse(applicable(contract, {**body, "source": "officecli v1.0.153"}, payload))
        roles = source_owner.issuer._office_response_roles(contract)
        protocol._anonymizer_response_roles(roles)
        guard, slots = consumer(), []
        root = body["officecli_result"]["data"]["results"][0]
        root["format"]["Иванов"] = "ООО Пример"
        root["children"][0]["format"]["lastModifiedBy"] = "Иванов"
        guard._strings([body], 0, slots, json_context=True, schema_roles=guard._response_key_roles(body, roles))
        machine = [slot[2] for slot in slots if slot[5] == "json_key"]
        values = [slot[2] for slot in slots if slot[5] == "text"]
        self.assertNotIn("childCount", machine)
        self.assertEqual(machine.count("lastModifiedBy"), 1)  # child format is data
        self.assertIn("Иванов", machine)
        self.assertTrue(all(slot[3] is True for slot in slots
                            if slot[5] == "json_key" and slot[2] in {"Иванов", "lastModifiedBy"}))
        self.assertIn("Иванов", values); self.assertIn("ООО Пример", values)
        self.assertNotIn("Иванов", json.dumps(roles, ensure_ascii=False))
        async def inspect_office_document(file_id, command_payload):
            return body, {}
        c.tool["callable"] = inspect_office_document
        file = AsyncMock(return_value=(None, body["source_sha256"], {"stage": "approved_baseline"}))
        record = AsyncMock()
        async def run():
            with patch.object(source_owner.issuer, "_office_file", file), \
                    patch.object(source_owner.issuer, "_record_native_execution", record):
                await source_owner.issuer._office_permissions({}, c.metadata, c.request, c.user, CHAT, SECRET, c.advertised)
                await c.tool["callable"](file_id=body["file_id"], command_payload=payload)
                record.assert_awaited_once()
                self.assertEqual(record.await_args.kwargs["response_roles"], roles)
        asyncio.run(run())
        c.openapi["components"]["schemas"]["OfficeCliWordRootFormat"]["properties"] = {}
        self.assertIsNone(source_owner.issuer._office_response_contract(c.tool, "inspect_office_document", c.advertised,
            c.request, c.user, c.metadata, mode="get"))
        self.assertIsNotNone(source_owner.issuer._office_response_contract(c.tool, "inspect_office_document", c.advertised,
            c.request, c.user, c.metadata, mode="text"))

    async def mask_outline(self, value, roles=None, *, change_after_proof=False):
        # The real pinned native extraction/masking owner runs with fixed spans.
        # This is a structural contract test, not an NN/backend quality claim.
        from datetime import datetime
        import re
        directory = str(HERE.parent / "litellm-anonymizer")
        sys.path.insert(0, directory)
        try:
            from guardrail import CorporateAnonymizer, _RequestState, ResponsesInputHandler
            from anonymizer_context import ContextCache
            from litellm.litellm_core_utils.litellm_logging import Logging
        finally:
            sys.path.remove(directory)
        class Detector(CorporateAnonymizer):
            async def detect_many(self, texts, **kwargs):
                terms = [(term, row["supported_entity"]) for row in kwargs.get("ad_hoc_recognizers", [])
                         for term in row.get("deny_list", [])]
                terms.extend((("Иванов", "PERSON"), ("ООО Пример", "ORG")))
                return [[{"start": m.start(), "end": m.end(), "entity_type": kind, "score": 1.0}
                    for term, kind in terms for m in re.finditer(re.escape(term), text)] for text in texts]
        secret = b"outline-synthetic-mapping-secret-at-least32"
        cache = ContextCache(secret)
        session, _ = cache.acquire(USER, CHAT)
        session.token("tables", "ORG"); session.token("footers", "ORG")
        encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        scope = {"protocol_calls": {"outline-call": {"name": "inspect_office_document"}},
            "schema_roles": {"inspect_office_document": {"public_schema": True}}}
        if roles is not None:
            scope["trusted_inputs"] = {"outline-call": {"kind": "office_response",
                "file_id": value["file_id"], "source_sha256": value["source_sha256"],
                "text_sha256": hashlib.sha256(encoded.encode()).hexdigest(), "response_roles": roles}}
        owner = Logging(model="test", messages=[], stream=False, call_type="aresponses",
                        start_time=datetime.now(), litellm_call_id="outline-test", function_id="outline-test")
        state = _RequestState(session, scope, cache, owner)
        state.api = "responses"
        owner._corp_anonymizer_request = state
        request = {"model": "test", "input": [{"type": "function_call_output", "call_id": "outline-call",
                    "output": encoded + (" " if change_after_proof else "")}], "litellm_logging_obj": owner}
        guard = Detector("http://127.0.0.1:1", server_secret=secret.decode(),
            detector_token="synthetic-detector-token-at-least32", allow_http_loopback=True)
        try:
            result = await ResponsesInputHandler().process_input_messages(
                data=request, guardrail_to_apply=guard, litellm_logging_obj=owner)
            emitted = result["input"][0]["output"]
            self.assertEqual(json.loads(guard._restore_text(emitted, state)), value)
            return json.loads(emitted)
        finally:
            await guard.detector.client.aclose()

    def test_native_outline_responses_owner_masks_values_and_retains_machine_barrier(self):
        body = self.outline_body()
        roles = source_owner.issuer._office_response_roles(self.outline_contract())
        async def run():
            with self.assertRaisesRegex(Exception, "машинном ключе"):
                await self.mask_outline(body)  # accepted old untyped public_command path
            emitted = await self.mask_outline(body, roles)
            data = emitted["officecli_result"]["data"]
            self.assertEqual((data["tables"], data["formfields"]), (4, 71))
            for original in ("Иванов", "ООО Пример"):
                self.assertNotIn(original, json.dumps(emitted, ensure_ascii=False))
            for path in (("Иванов",), ("custom", "tables")):
                changed = deepcopy(body)
                target = changed["officecli_result"]["data"]
                for key in path[:-1]: target[key] = {}; target = target[key]
                target[path[-1]] = "Иванов"
                with self.assertRaisesRegex(Exception, "машинном ключе"):
                    await self.mask_outline(changed, roles)
            with self.assertRaisesRegex(Exception, "результат чтения файла изменён"):
                await self.mask_outline(body, roles, change_after_proof=True)
        asyncio.run(run())

    def test_retained_actual_outline_before_after_native_responses_owner(self):
        path = Path(os.environ.get("GOAL623_RETAINED_OUTLINE_RESULT", ""))
        if not path.is_file():
            self.skipTest("Actual failed outline supplied only to the bounded operator run")
        body = json.loads(path.read_text(encoding="utf-8"))
        OfficeCliWordOutlineEnvelope.model_validate(body["officecli_result"], strict=True)
        self.assertEqual(body["officecli_result"]["data"]["formfields"], 71)
        roles = source_owner.issuer._office_response_roles(self.outline_contract())
        async def run():
            with self.assertRaisesRegex(Exception, "машинном ключе"):
                await self.mask_outline(body)
            emitted = await self.mask_outline(body, roles)
            # Actual outline has no fixture PII; its keys, complete values,
            # counts, source file/digest and shape survive byte semantics.
            self.assertEqual(emitted, body)
        asyncio.run(run())



class OfficeResponseHistoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        __import__("pydantic.root_model")
        try:
            from open_webui.utils import tools as installed_tools
            self.installed_tools = installed_tools
        except ImportError:
            self.installed_tools = None
        await storage_owner.NativeStorageTests.asyncSetUp(self)
        c = OfficeResponseRoleTests()
        c.setUp()
        self.addCleanup(c.doCleanups)
        self.role_fixture = c
        self.contract = c.contract
        self.body = result_body()
        self.params = {"file_id": ROOT_CHAT, "command_payload": {"command": "view", "mode": "text"}}
        self.text = source_owner.issuer._native_tool_text(self.body)
        self.roles = source_owner.issuer._office_response_roles(self.contract)

    async def saved_inspection(self, formatter=None, *, native_call=False):
        # Reuse the one existing Session checkpoint/receipt transaction.
        formatter = formatter or native_formatter("0.12.2")
        # Exact aiohttp ClientResponse.headers representation returned by the
        # actual native execute_tool_server, not a plain-dict substitute.
        from multidict import CIMultiDict, CIMultiDictProxy
        headers = CIMultiDictProxy(CIMultiDict({"Content-Type": "application/json"}))
        original, original_headers = deepcopy(self.body), list(headers.items())
        mapping_secret = b"synthetic-mapping-secret-at-least-32-bytes"
        source = storage_owner.grammar_owner().Session(mapping_secret, USER, CHAT)
        self.marker = source.token("ООО Пример", "ORG")
        own = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]["receipt"]
        inventory = [self.marker]
        if native_call:
            inventory.extend((source.token("tables", "ORG"), source.token("footers", "ORG")))
            raw = json.dumps(self.params)
            source.record_call(own["producer"], "inspect-call", "inspect_office_document", raw, raw)
        self.checkpoint = source.checkpoint(own["producer"])
        signed = protocol.sign_anonymizer_receipt(SECRET, {**own, "inventory": inventory,
            **({"protocol_calls": {"inspect-call": {"name": "inspect_office_document",
                "arguments_sha256": protocol.execution_arguments_digest(self.params)}}} if native_call else {}),
            "checkpoint_sha256": protocol.anonymizer_checkpoint_digest(self.checkpoint)})
        await source_owner.issuer.accept_native_anonymizer_receipt({"choices": [], "provider_specific_fields": {
            "corporate_anonymizer_receipt": signed, protocol.ANONYMIZER_CHECKPOINT_FIELD: self.checkpoint}},
            self.metadata, self.request, required=True)
        self.metadata["tools"] = self.role_fixture.base.metadata["tools"]
        await source_owner.issuer._record_native_execution(self.request, self.metadata, "inspect_office_document", self.params,
            (self.body, headers), "office_response", file_id=self.body["file_id"],
            source_sha256=self.body["source_sha256"], response_roles=self.roles)
        # The framework formats AFTER the actual executor returned and recorded
        # its receipt. Persist those STOCK bytes, never producer-made test text.
        self.text, files, embeds = await formatter.process_tool_result(
            self.request, "inspect_office_document", (deepcopy(self.body), headers), "external", metadata=self.metadata)
        self.assertEqual((files, embeds), ([], []))
        self.assertEqual(self.body, original)
        self.assertEqual(list(headers.items()), original_headers)
        self.assertFalse(getattr(self.request.state, "_corp_anonymizer_source_error", False))
        self.normalized[(CHAT, ANSWER)]["output"] = [
            {"type": "function_call", "call_id": "inspect-call", "name": "inspect_office_document", "arguments": json.dumps(self.params)},
            {"type": "function_call_output", "call_id": "inspect-call", "status": "completed", "output": self.text}]
        return {"messages": [
            {"role": "assistant", "tool_calls": [{"id": "inspect-call", "function": {
                "name": "inspect_office_document", "arguments": json.dumps(self.params)}}]},
            {"role": "tool", "tool_call_id": "inspect-call", "content": self.text}]}

    async def recorded_live_inspection(self):
        """Actual guard + Core rebinding + record/HMAC/storage owners; fixed HTTP/File leaves."""
        retained = os.environ.get("GOAL623_RETAINED_INSPECT_RESULT")
        if retained:
            self.body = json.loads(Path(retained).read_text(encoding="utf-8"))
            self.params["file_id"] = self.body["file_id"]
        self.snapshot = self.body["source_sha256"]
        source = storage_owner.grammar_owner().Session(
            b"synthetic-mapping-secret-at-least-32-bytes", USER, CHAT)
        own = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]["receipt"]
        packet = source.checkpoint(own["producer"])
        signed = protocol.sign_anonymizer_receipt(SECRET, {**own,
            "checkpoint_sha256": protocol.anonymizer_checkpoint_digest(packet),
            "protocol_calls": {"inspect-call": {"name": "inspect_office_document",
                "arguments_sha256": protocol.execution_arguments_digest(self.params)}}})
        await source_owner.issuer.accept_native_anonymizer_receipt(
            {"choices": [], "provider_specific_fields": {"corporate_anonymizer_receipt": signed,
                protocol.ANONYMIZER_CHECKPOINT_FIELD: packet}},
            self.metadata, self.request, required=True)
        c = self.role_fixture.base
        native = self.installed_tools
        if native is None:
            self.skipTest("Installed native utils.tools module required for the record-owner proof")
        self.assertEqual(hashlib.sha256(Path(native.__file__).read_bytes()).hexdigest(),
            "7f1ab18422adbd1443bbb47bcc9f25433503cd0e91d7f0ee7d212bf1e4022f1b")
        server = {**c.server, "url": "http://fixed-http-leaf.invalid",
            "specs": native.convert_openapi_to_tool_payload(deepcopy(c.openapi))}
        connection = {**c.connection, "spec": json.dumps(server["openapi"], ensure_ascii=False)}
        self.metadata.update(chat_id=CHAT, message_id=ANSWER, user_id=USER)
        file = AsyncMock(return_value=(None, self.snapshot,
            {"stage": "approved_baseline", "format": "docx", "sha256": self.snapshot}))
        fixed_groups = SimpleNamespace(get_groups_by_member_id=AsyncMock(return_value=[]))
        fixed_config = SimpleNamespace(get=AsyncMock(return_value=[connection]))
        with patch.dict(sys.modules, {"open_webui.utils.tools": native}), \
                patch.object(sys.modules["open_webui.utils"], "tools", native), \
                patch.object(native, "Groups", fixed_groups), patch.object(native, "Config", fixed_config), \
                patch.object(native, "get_tool_servers", AsyncMock(return_value=[server])), \
                patch.object(native, "has_connection_access", AsyncMock(return_value=True)), \
                patch.object(native, "build_tool_server_headers", AsyncMock(return_value=({}, {}))), \
                patch.object(native, "execute_tool_server", AsyncMock(return_value=(deepcopy(self.body), {}))), \
                patch.object(source_owner.issuer, "_office_file", file):
            tools = await native.get_tools(self.request, ["server:officecli"], self.user,
                {"__metadata__": self.metadata, "__user__": {"id": USER}})
            self.metadata["tools"] = tools
            advertised = {name: {"type": "function", "function": deepcopy(tool["spec"])}
                for name, tool in tools.items()}
            await source_owner.issuer._office_permissions({}, self.metadata, self.request,
                self.user, CHAT, SECRET, advertised)
            guarded = tools["inspect_office_document"]["callable"]
            rebound = await native.get_updated_tool_function(guarded, {"__metadata__": self.metadata})
            self.assertIs(rebound, guarded)
            self.assertIs(source_owner.issuer._executor_original(rebound).__globals__, native.__dict__)
            returned = await rebound(**self.params)
        self.text = source_owner.issuer._native_tool_text(returned)
        receipts = self.normalized[(CHAT, ANSWER)]["meta"][source_owner.issuer.RECEIPT_META_KEY]
        verified = [protocol.verify_anonymizer_receipt(SECRET, value, actor_id=USER, root_chat_id=CHAT)
                    for value in receipts]
        executions = [value for receipt in verified for value in receipt["executions"].values()]
        self.assertEqual(len(executions), 1)
        self.assertEqual(executions[0]["response_roles"], self.roles)
        self.assertEqual(executions[0]["text_sha256"], hashlib.sha256(self.text.encode()).hexdigest())
        self.assertEqual(self.normalized[(CHAT, ANSWER)]["output"], [])
        return {"messages": [
            {"role": "assistant", "tool_calls": [{"id": "inspect-call", "function": {
                "name": "inspect_office_document", "arguments": json.dumps(self.params)}}]},
            {"role": "tool", "tool_call_id": "inspect-call", "content": self.text}]}

    async def recorded_raw_apply(self, *, version="0.14.0", body_change=None, file_change=None,
                                 error=None):
        # Same native executor/storage owners as live inspection, with the full
        # HTTP ApplyResponse and unclassified, actor-owned source/result leaves.
        formatter = native_formatter(version)
        self.body = {"source": "officecli v1.0.152", "source_file_id": ROOT_CHAT,
            "result_file_id": ANSWER, "source_sha256": "a" * 64, "result_sha256": "b" * 64,
            "result_file": {"id": ANSWER, "filename": "ООО Пример.docx", "output": "Иван Иванов"},
            "batch_result": {"success": True, "data": {"results": [
                {"index": 0, "success": True, "output": "ООО Пример"}]}},
            "validation_result": {"success": True}, "source_bytes_preserved": True,
            "auto_resident_disabled": True, "bounded_processes_completed": True,
            "cached_text_only": False, "download_url": "/api/v1/files/" + ANSWER + "/content"}
        self.params = {"file_id": ROOT_CHAT, "expected_source_sha256": "a" * 64,
            "commands": [{"command": "set", "path": "/formfield[12]", "props": {"text": "7"}}]}
        if body_change:
            body_change(self.body)
        self.snapshot = self.body["result_sha256"]
        own = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]["receipt"]
        source = storage_owner.grammar_owner().Session(b"synthetic-mapping-secret-at-least-32-bytes", USER, CHAT)
        self.marker = source.token("ООО Пример", "ORG")
        raw = json.dumps(self.params)
        source.record_call(own["producer"], "apply-call", "apply_office_batch", raw, raw)
        self.checkpoint = source.checkpoint(own["producer"])
        signed = protocol.sign_anonymizer_receipt(SECRET, {**own, "inventory": [self.marker],
            "checkpoint_sha256": protocol.anonymizer_checkpoint_digest(self.checkpoint),
            "protocol_calls": {"apply-call": {"name": "apply_office_batch",
                "arguments_sha256": protocol.execution_arguments_digest(self.params)}}})
        await source_owner.issuer.accept_native_anonymizer_receipt(
            {"choices": [], "provider_specific_fields": {"corporate_anonymizer_receipt": signed,
                protocol.ANONYMIZER_CHECKPOINT_FIELD: self.checkpoint}},
            self.metadata, self.request, required=True)
        self.protocol_only_receipt = deepcopy(signed)
        c, native = self.role_fixture.base, native_tool_factory()
        schema, components = public_schema("ApplyResponse", mode="serialization")
        openapi = deepcopy(c.openapi)
        operation = openapi["paths"]["/run"]["post"]
        operation.update(operationId="apply_office_batch", responses={
            "200": {"content": {"application/json": {"schema": schema}}}})
        openapi["components"] = components
        server = {**c.server, "openapi": openapi, "url": "http://fixed-http-leaf.invalid",
            "specs": native.convert_openapi_to_tool_payload(deepcopy(openapi))}
        connection = {**c.connection, "spec": json.dumps(openapi, ensure_ascii=False),
            "config": {"function_name_filter_list": []}}
        self.request.app = SimpleNamespace(state=SimpleNamespace(TOOL_SERVERS=[server]))
        self.metadata.update(chat_id=CHAT, message_id=ANSWER, user_id=USER)
        from multidict import CIMultiDict, CIMultiDictProxy
        headers = CIMultiDictProxy(CIMultiDict({"Content-Type": "application/json"}))
        async def file(identifier, *args, require_classified=True):
            if require_classified:
                raise ValueError("unclassified fixture")
            actual = {ROOT_CHAT: "a" * 64, ANSWER: "b" * 64}[identifier]
            replacement = (file_change or {}).get(identifier, actual)
            if isinstance(replacement, Exception):
                raise replacement
            return None, replacement, None
        with patch.dict(sys.modules, {"open_webui.utils.tools": native}), \
                patch.object(sys.modules["open_webui.utils"], "tools", native), \
                patch.object(native, "Groups", SimpleNamespace(get_groups_by_member_id=AsyncMock(return_value=[]))), \
                patch.object(native, "Config", SimpleNamespace(get=AsyncMock(return_value=[connection]))), \
                patch.object(native, "get_tool_servers", AsyncMock(return_value=[server])), \
                patch.object(native, "has_connection_access", AsyncMock(return_value=True)), \
                patch.object(native, "build_tool_server_headers", AsyncMock(return_value=({}, {}))), \
                patch.object(native, "execute_tool_server", AsyncMock(return_value=(deepcopy(self.body), headers))), \
                patch.object(source_owner.issuer, "_office_file", AsyncMock(side_effect=file)), \
                patch.object(source_owner.issuer, "_classify_office_file", AsyncMock()) as classify:
            tools = await native.get_tools(self.request, ["server:officecli"], self.user,
                {"__metadata__": self.metadata, "__user__": {"id": USER}})
            self.metadata["tools"] = tools
            advertised = {name: {"type": "function", "function": deepcopy(tool["spec"])}
                for name, tool in tools.items()}
            self.contract = source_owner.issuer._office_response_contract(tools["apply_office_batch"],
                "apply_office_batch", advertised, self.request, self.user, self.metadata)
            self.roles = source_owner.issuer._office_response_roles(self.contract)
            await source_owner.issuer._office_permissions({}, self.metadata, self.request,
                self.user, CHAT, SECRET, advertised)
            guarded = tools["apply_office_batch"]["callable"]
            rebound = await native.get_updated_tool_function(guarded, {"__metadata__": self.metadata})
            self.assertIs(rebound, guarded)
            if error:
                with self.assertRaisesRegex(ValueError, error):
                    await rebound(**self.params)
            else:
                returned = await rebound(**self.params)
                self.assertEqual(returned[0], self.body)
                self.assertNotIn("anonymizer_stage", returned[0])
                self.text, files, embeds = await formatter.process_tool_result(
                    self.request, "apply_office_batch", returned, "external", metadata=self.metadata)
                self.assertEqual((files, embeds), ([], []))
            classify.assert_not_awaited()
        receipts = self.normalized[(CHAT, ANSWER)]["meta"][source_owner.issuer.RECEIPT_META_KEY]
        executions = [execution for value in receipts for execution in protocol.verify_anonymizer_receipt(
            SECRET, value, actor_id=USER, root_chat_id=CHAT)["executions"].values()]
        if error:
            self.assertEqual(executions, [])
            return
        self.assertFalse(getattr(self.request.state, "_corp_anonymizer_source_error", False))
        self.assertEqual(len(executions), 1)
        self.assertEqual(executions[0], {"name": "apply_office_batch", "kind": "office_response",
            "arguments_sha256": protocol.execution_arguments_digest(self.params),
            "text_sha256": hashlib.sha256(self.text.encode()).hexdigest(), "file_id": ANSWER,
            "source_sha256": self.snapshot, "response_roles": self.roles})
        formatter.get_file_url_from_base64.assert_not_awaited()
        formatter.save_tool_result_to_machine.assert_not_awaited()
        return {"messages": [
            {"role": "assistant", "tool_calls": [{"id": "apply-call", "function": {
                "name": "apply_office_batch", "arguments": json.dumps(self.params)}}]},
            {"role": "tool", "tool_call_id": "apply-call", "content": self.text}]}
    async def live_history(self, body, *, active=True):
        if not active:
            return await source_owner.issuer.native_history_context(
                body, self.request, self.user, CHAT, SECRET)
        location = os.environ.get("GOAL623_DELEGATE_SOURCE")
        if not location:
            self.skipTest("Exact maintained Tool source required for active stock send")
        import __future__
        import types
        module = types.ModuleType("office_live_stock_test")
        sys.modules[module.__name__] = module
        self.addCleanup(sys.modules.pop, module.__name__, None)
        # Exact native plugin exec compilation mode (separately qualified).
        exec(compile(Path(location).read_text(encoding="utf-8"), str(location), "exec",
            flags=__future__.annotations.compiler_flag, dont_inherit=True), module.__dict__)
        plugin = types.ModuleType("open_webui.utils.plugin")
        owner = module.Tools()
        plugin.get_tools_cache = lambda request: {"corporate_document_delegation": owner}
        middleware = types.ModuleType("open_webui.utils.middleware")
        # Presence-only framework leaves are not response admission in this test.
        middleware.get_provider_response_filters = lambda *args: None
        middleware.provider_response_filter_handler = lambda *args: None
        class HistoryReached(BaseException):
            pass
        captured = {}
        async def next_form(*args, **kwargs):
            self.assertTrue(source_owner.issuer.native_delegate_response_qualified(self.request))
            captured["history"] = await source_owner.issuer.native_history_context(
                body, self.request, self.user, CHAT, SECRET)
            raise HistoryReached()
        agent = SimpleNamespace(chat_request=self.request, metadata=self.metadata, next_form=next_form,
            tools_param=None)
        run = module._LoopRunState(compaction=module.LoopCompactionOptions(enabled=False),
            large_results=module.LargeToolResultOptions(mode="raw"),
            encoder=None, encoder_ready=False, filter_identity=None)
        with patch.dict(sys.modules, {"employee_budget_anonymizer_native": source_owner.issuer,
                                     "open_webui.utils.plugin": plugin,
                                     "open_webui.utils.middleware": middleware}), \
                patch.object(sys.modules["open_webui.utils"], "middleware", middleware, create=True):
            with self.assertRaises(HistoryReached):
                await module._send_loop_request(run, generate_chat_completion=None, request=self.request,
                    user_obj=self.user, model_id="worker", agent_requests=agent, filter_pipeline=None,
                    current_messages=body["messages"], trailing_message=None,
                    merge_trailing_into_last_user=False, metadata={},
                    check_reader=False, neutralize_tool_choice=False)
        self.assertFalse(hasattr(self.request.state, "_corp_anonymizer_delegate_consumer"))
        return captured["history"]


    render_case = {"image": "data:image/png;base64,bmF0aXZl", "params": {"file_id": ROOT_CHAT, "format": "docx", "grid": 2},
                   "source_sha256": "a" * 64, "call_id": "render-call"}

    async def test_native_render_receipt_restores_only_exact_cold_image(self):
        formatter = native_formatter("0.14.0")
        case = self.render_case
        image, params, snapshot, call_id = case["image"], case["params"], case["source_sha256"], case["call_id"]
        digest = hashlib.sha256(image.encode()).hexdigest()
        own = self.request.state._corp_anonymizer_native_producers[id(self.metadata)]["receipt"]
        signed = protocol.sign_anonymizer_receipt(SECRET, {**own, "protocol_calls": {call_id: {
            "name": "render_office_file", "arguments_sha256": protocol.execution_arguments_digest(params)}}})
        await source_owner.issuer.persist_native_anonymizer_receipt(self.request, self.metadata, signed)
        spec = {"name": "render_office_file", "parameters": {"type": "object"}}
        async def render_office_file(**kwargs):
            return image, {"X-OfficeCLI-Source-SHA256": snapshot}
        self.metadata["tools"] = {"render_office_file": {"tool_id": "server:officecli", "type": "external",
            "callable": render_office_file, "spec": spec}}
        source = AsyncMock(return_value=(None, snapshot, {"stage": "approved_baseline", "format": "docx",
            "file_id": params["file_id"], "sha256": snapshot}))
        with patch.object(source_owner.issuer, "_office_file", source):
            await source_owner.issuer._office_permissions({}, self.metadata, self.request, self.user, CHAT, SECRET,
                {"render_office_file": spec})
            result = await self.metadata["tools"]["render_office_file"]["callable"](**params)
        self.assertIn(digest, self.request.state._corp_anonymizer_masked_office_images)
        self.assertFalse(getattr(self.request.state, "_corp_anonymizer_source_error", False))
        text, files, embeds = await formatter.process_tool_result(self.request, "render_office_file", result,
            "external", metadata=self.metadata)
        self.assertEqual(files, [{"type": "image", "url": image}])
        self.assertEqual(embeds, [])
        formatter.get_file_url_from_base64.assert_not_awaited()  # Recording cannot persist a second image.
        self.normalized[(CHAT, ANSWER)]["output"] = [
            {"type": "function_call", "call_id": call_id, "name": "render_office_file", "arguments": json.dumps(params)},
            {"type": "function_call_output", "call_id": call_id, "output": [
                {"type": "input_text", "text": text}, {"type": "input_image", "image_url": "/api/v1/files/saved/content"}]}]
        # Stock 0.14 continuation keeps the native multimodal content list;
        # its Files loader resolves the saved image URL before the gateway.
        content = deepcopy(self.normalized[(CHAT, ANSWER)]["output"][1]["output"])
        content[1]["image_url"] = image
        body = {"messages": [{"role": "assistant", "tool_calls": [{"id": call_id, "function": {
            "name": "render_office_file", "arguments": json.dumps(params)}}]},
            {"role": "tool", "tool_call_id": call_id, "content": content}]}
        fresh = SimpleNamespace(state=SimpleNamespace())
        with patch.object(source_owner.issuer, "_office_file", source):
            history = await source_owner.issuer.native_history_context(body, fresh, self.user, CHAT, SECRET)
        self.assertNotIn(call_id, history["trusted_inputs"])  # An image is never raw-text authority.
        allowed = fresh.state._corp_anonymizer_masked_office_images
        self.assertEqual(allowed, {digest})
        with patch.object(source_owner.issuer, "_office_file", source):
            legacy = deepcopy(body)
            legacy["messages"][1]["content"] = text
            legacy_request = SimpleNamespace(state=SimpleNamespace())
            await source_owner.issuer.native_history_context(legacy, legacy_request, self.user, CHAT, SECRET)
            self.assertEqual(legacy_request.state._corp_anonymizer_masked_office_images, allowed)
            for changed in ("caption", "arguments", "duplicate_call", "duplicate_result"):
                with self.subTest(changed=changed):
                    altered = deepcopy(body)
                    if changed == "caption":
                        altered["messages"][1]["content"][0]["text"] += " changed"
                    elif changed == "arguments":
                        altered["messages"][0]["tool_calls"][0]["function"]["arguments"] = json.dumps({**params, "grid": 3})
                    elif changed == "duplicate_call":
                        altered["messages"][0]["tool_calls"].append(deepcopy(altered["messages"][0]["tool_calls"][0]))
                    else:
                        altered["messages"].append(deepcopy(altered["messages"][1]))
                    denied = SimpleNamespace(state=SimpleNamespace())
                    await source_owner.issuer.native_history_context(altered, denied, self.user, CHAT, SECRET)
                    self.assertFalse(getattr(denied.state, "_corp_anonymizer_masked_office_images", set()))
            receipts = self.normalized[(CHAT, ANSWER)]["meta"][source_owner.issuer.RECEIPT_META_KEY]
            original_receipts = deepcopy(receipts)
            try:
                for index, receipt in enumerate(receipts):
                    payload = {key: deepcopy(value) for key, value in receipt.items() if key != "signature"}
                    if call_id in payload["protocol_calls"]:
                        payload["protocol_calls"][call_id]["arguments_sha256"] = "b" * 64
                        receipts[index] = protocol.sign_anonymizer_receipt(SECRET, payload)
                denied = SimpleNamespace(state=SimpleNamespace())
                await source_owner.issuer.native_history_context(body, denied, self.user, CHAT, SECRET)
                self.assertFalse(getattr(denied.state, "_corp_anonymizer_masked_office_images", set()))
            finally:
                receipts[:] = original_receipts
            for principal, root in ((SimpleNamespace(id=OTHER), CHAT), (self.user, ROOT_CHAT)):
                with self.subTest(actor=principal.id, root=root), self.assertRaisesRegex(ValueError, "anonymizer_history_owner"):
                    await source_owner.issuer.native_history_context(body, SimpleNamespace(state=SimpleNamespace()),
                        principal, root, SECRET)
        frame = {"input": [{"type": "function_call_output", "call_id": call_id, "output": [
            {"type": "input_text", "text": text}, {"type": "input_image", "image_url": image}]}]}
        hashes = {hashlib.sha256(url.encode()).hexdigest() for url in consumer()._images(frame)}
        self.assertTrue(hashes <= allowed)
        frame["input"][0]["output"][1]["image_url"] = "data:image/png;base64,Zm9yZWlnbg=="
        self.assertFalse({hashlib.sha256(url.encode()).hexdigest() for url in consumer()._images(frame)} <= allowed)
        source.return_value = (None, "b" * 64, {"stage": "approved_baseline"})
        denied = SimpleNamespace(state=SimpleNamespace())
        with patch.object(source_owner.issuer, "_office_file", source):
            await source_owner.issuer.native_history_context(body, denied, self.user, CHAT, SECRET)
        self.assertFalse(getattr(denied.state, "_corp_anonymizer_masked_office_images", set()))
        self.recovered_images = allowed

    async def test_native014_record_stock_formatter_history_and_consumer_joint(self):
        formatter = native_formatter("0.14.0")
        fixture = Path(os.environ.get("GOAL623_RETAINED_OUTLINE_RESULT", ""))
        self.body = (json.loads(fixture.read_text(encoding="utf-8")) if fixture.is_file()
                     else self.role_fixture.outline_body())
        OfficeCliWordOutlineEnvelope.model_validate(self.body["officecli_result"], strict=True)
        self.params = {"file_id": self.body["file_id"], "command_payload": {"command": "view", "mode": "outline"}}
        self.roles = source_owner.issuer._office_response_roles(self.role_fixture.outline_contract())
        original = deepcopy(self.body)
        body = await self.saved_inspection(formatter, native_call=True)
        self.assertEqual(self.body, original)
        if fixture.is_file():
            self.assertEqual(self.text, fixture.read_text(encoding="utf-8"))
            self.assertEqual((len(self.text), len(self.text.encode())), (1249, 1495))
        self.assertNotEqual(self.text, source_owner.issuer._native_tool_text(self.body))
        # Only the actual framework call reads its effective native cap None;
        # receipt formatting uses truncate=False and cannot persist a file.
        formatter.Config.get.assert_awaited_once_with("tools.output_max_chars")
        formatter.save_tool_result_to_machine.assert_not_awaited()
        formatter.get_file_url_from_base64.assert_not_awaited()
        expected = deepcopy(self.body)
        if not fixture.is_file():
            # The synthetic company is known to the source Session; values
            # remain private even though the response's structural keys are public.
            outline = expected["officecli_result"]["data"]
            outline["headers"] = [self.marker]
            outline["watermark"] = self.marker
            outline["headings"][0]["text"] = self.marker
        self.assertEqual(await self.consume_saved_inspection(body), expected)
        untyped = deepcopy(body)
        untyped["messages"][1]["content"] = [{"type": "input_text", "text": self.text}]
        with patch.object(source_owner.issuer, "_office_file",
                AsyncMock(return_value=(None, self.body["source_sha256"], None))):
            history = await source_owner.issuer.native_history_context(
                untyped, SimpleNamespace(state=SimpleNamespace()), self.user, CHAT, SECRET)
        self.assertNotIn("inspect-call", history["trusted_inputs"])

    async def test_root_get_record_history_masks_metadata_and_preserves_raw_barrier(self):
        formatter = native_formatter("0.14.0")
        self.body = self.role_fixture.root_body()
        self.params = {"file_id": self.body["file_id"], "command_payload": {"command": "get", "path": "/", "depth": 2}}
        self.roles = source_owner.issuer._office_response_roles(self.role_fixture.root_contract())
        root = self.body["officecli_result"]["data"]["results"][0]
        # Recorded fresh false-positive shape, separate from known literals.
        spans = {(key, (), "json_key"): [{"start": 0, "end": len(key), "entity_type": "ORGANIZATION", "score": 0.85}]
                 for key in ("childCount", "lastModifiedBy", "pageWidth")}
        for key in ("author", "lastModifiedBy"):
            value = root["format"][key]
            spans[(value, (key,), "text")] = [{"start": 0, "end": len(value), "entity_type": "PERSON", "score": 0.85}]
        body = await self.saved_inspection(formatter, native_call=True)
        emitted = await self.consume_saved_inspection(body, spans=spans, fail_untyped=True)
        formatted = emitted["officecli_result"]["data"]["results"][0]["format"]
        for key in ("author", "lastModifiedBy"):
            self.assertNotEqual(formatted[key], root["format"][key])
            self.assertNotIn(root["format"][key], json.dumps(emitted, ensure_ascii=False))

    async def consume_saved_inspection(self, body, *, spans=None, fail_untyped=False,
                                       name="inspect_office_document", call_id="inspect-call", snapshot=None):
        snapshot = snapshot or self.body["source_sha256"]
        fresh = SimpleNamespace(state=SimpleNamespace())
        with patch.object(source_owner.issuer, "_office_file",
                AsyncMock(return_value=(None, snapshot, None))):
            history = await source_owner.issuer.native_history_context(body, fresh, self.user, CHAT, SECRET)
        permission = history["trusted_inputs"][call_id]
        self.assertEqual(permission["response_roles"], self.roles)
        self.assertEqual(permission["text_sha256"], hashlib.sha256(self.text.encode()).hexdigest())
        # Actual stored HMAC lineage, not a fresh manually trusted scope.
        for value in self.normalized[(CHAT, ANSWER)]["meta"][source_owner.issuer.RECEIPT_META_KEY]:
            protocol.verify_anonymizer_receipt(SECRET, value, actor_id=USER, root_chat_id=CHAT)
        # Mirror the production wire builder: history keeps both as sets,
        # while the signed DTO requires ordered JSON arrays.
        token = protocol.encode_call(SECRET, user_id=USER, chat_id=CHAT, answer_id=ANSWER,
            root_chat_id=CHAT, root_answer_id=ANSWER, model="test", anonymizer={**history,
                "operations": {}, "url_hashes": sorted(history.get("url_hashes") or []),
                "inventory": sorted(history["inventory"]), "saved_checkpoint": True})
        claims = protocol.decode_call(token, SECRET, user_id=USER, model="test")
        # The existing cost filter selects saved_checkpoint before signing;
        # use the actual auth owner to build the Guard scope from those claims.
        scope = source_owner.auth._anonymizer_context(claims, {},
            validate=protocol.validate_anonymizer_context, digest=protocol.tool_schema_digest)
        sys.path.insert(0, str(HERE.parent / "litellm-anonymizer"))
        from guardrail import CorporateAnonymizer, _RequestState, ResponsesInputHandler, ContextUnavailable
        from anonymizer_context import ContextCache
        from litellm.litellm_core_utils.litellm_logging import Logging
        from datetime import datetime
        supplied = spans or {}
        class KnownDetector(CorporateAnonymizer):
            async def detect_many(self, texts, **kwargs):
                return [[*supplied.get((text, tuple(kwargs.get("context", ())), kwargs.get("source_kind", "text")), []),
                    *[{"start": m.start(), "end": m.end(), "entity_type": row["supported_entity"], "score": 1.0}
                    for row in kwargs.get("ad_hoc_recognizers", []) for term in row.get("deny_list", [])
                    for m in __import__("re").finditer(__import__("re").escape(term), text)]] for text in texts]
        cache = ContextCache(b"synthetic-mapping-secret-at-least-32-bytes")
        session, _ = cache.acquire(USER, CHAT)
        checkpoint = body["litellm_metadata"][protocol.ANONYMIZER_CHECKPOINT_INPUT][0]
        sources = session.import_checkpoint(checkpoint["checkpoint"], checkpoint["receipt"]["producer"])
        owner = Logging(model="test", messages=[], stream=False, call_type="aresponses", start_time=datetime.now(),
                        litellm_call_id="joint-formatter", function_id="joint-formatter")
        auth_owner = SimpleNamespace(anonymizer_arguments_digest=protocol.execution_arguments_digest)
        state = _RequestState(session, scope, cache, owner, auth_owner=auth_owner)
        state.api = "responses"; state.replay_sources = sources
        owner._corp_anonymizer_request = state
        request = {"model": "test", "input": [
            {"type": "function_call", "call_id": call_id, "name": name, "arguments": json.dumps(self.params)},
            {"type": "function_call_output", "call_id": call_id, "output": self.text}], "litellm_logging_obj": owner}
        guard = KnownDetector("http://127.0.0.1:1", server_secret="synthetic-mapping-secret-at-least-32-bytes",
            detector_token="synthetic-detector-token-at-least32", allow_http_loopback=True)
        try:
            if fail_untyped:
                bad_cache = ContextCache(b"synthetic-mapping-secret-at-least-32-bytes")
                bad_session, _ = bad_cache.acquire(USER, CHAT)
                bad_sources = bad_session.import_checkpoint(checkpoint["checkpoint"], checkpoint["receipt"]["producer"])
                bad = _RequestState(bad_session, {**scope, "trusted_inputs": {}}, bad_cache, owner, auth_owner=auth_owner)
                bad.api = "responses"; bad.replay_sources = bad_sources
                owner._corp_anonymizer_request = bad
                with self.assertRaisesRegex(ContextUnavailable, "машинном ключе"):
                    await ResponsesInputHandler().process_input_messages(
                        data={**request, "input": deepcopy(request["input"])}, guardrail_to_apply=guard, litellm_logging_obj=owner)
                owner._corp_anonymizer_request = state
            replay = guard._saved_call_slots(request, state)
            emitted = await ResponsesInputHandler().process_input_messages(data=request, guardrail_to_apply=guard, litellm_logging_obj=owner)
            guard._finish_input(emitted, state, replay)
            masked_text = emitted["input"][1]["output"]
            self.assertEqual(json.loads(guard._restore_text(masked_text, state)), self.body)
            # Exact-role authority does not bypass the old missing-raw barrier.
            empty_cache = ContextCache(b"synthetic-mapping-secret-at-least-32-bytes")
            empty, _ = empty_cache.acquire(USER, CHAT)
            cold = _RequestState(empty, scope, empty_cache, owner, auth_owner=auth_owner)
            cold.api = "responses"
            with self.assertRaisesRegex(ContextUnavailable, "raw"):
                guard._saved_call_slots(request, cold)
        finally:
            await guard.detector.client.aclose()
        altered = deepcopy(body); altered["messages"][1]["content"] += " "
        with patch.object(source_owner.issuer, "_office_file", AsyncMock(return_value=(None, snapshot, None))):
            self.assertEqual((await source_owner.issuer.native_history_context(altered, fresh, self.user, CHAT, SECRET))["trusted_inputs"], {})
        with patch.object(source_owner.issuer, "_office_file", AsyncMock(return_value=(None, "f" * 64, None))):
            self.assertEqual((await source_owner.issuer.native_history_context(body, fresh, self.user, CHAT, SECRET))["trusted_inputs"], {})
        return json.loads(masked_text)

    async def raw_apply_roundtrip(self, version):
        body = await self.recorded_raw_apply(version=version)
        # The stock live loop has no separately saved child output. The same
        # signed execution must qualify there before it can survive a reload.
        with patch.object(source_owner.issuer, "_office_file", AsyncMock(return_value=(None, self.snapshot, None))):
            live = await self.live_history(body)
        self.assertEqual(live["trusted_inputs"]["apply-call"]["response_roles"], self.roles)
        self.normalized[(CHAT, ANSWER)]["output"] = [
            {"type": "function_call", "call_id": "apply-call", "name": "apply_office_batch",
                "arguments": json.dumps(self.params)},
            {"type": "function_call_output", "call_id": "apply-call", "output": self.text}]
        # A deliberate structural-key detection reproduces the missing-role
        # boundary only; it does not identify the unknown live 1796 key.
        spans = {("source_file_id", (), "json_key"): [
            {"start": 0, "end": 14, "entity_type": "ORGANIZATION", "score": 0.85}],
            ("Иван Иванов", ("output",), "text"): [
                {"start": 0, "end": 11, "entity_type": "PERSON", "score": 0.85}]}
        result = await self.consume_saved_inspection(body, name="apply_office_batch", call_id="apply-call",
            snapshot=self.snapshot, spans=spans, fail_untyped=True)
        for private in ("ООО Пример", "Иван Иванов"):
            self.assertNotIn(private, json.dumps(result, ensure_ascii=False))
            self.assertNotIn(private, json.dumps(self.roles, ensure_ascii=False))
        guard, slots = consumer(), []
        guard._strings([self.body], 0, slots, json_context=True,
            schema_roles=guard._response_key_roles(self.body, self.roles))
        # Only batch_result.data.results[].output has a fixed key position.
        self.assertEqual([slot[2] for slot in slots if slot[5] == "json_key"].count("output"), 1)

    async def test_raw_apply_native014_records_roles_without_classification(self):
        await self.raw_apply_roundtrip("0.14.0")

    async def test_raw_apply_native0122_records_roles_without_classification(self):
        await self.raw_apply_roundtrip("0.12.2")

    async def test_raw_apply_history_requires_fresh_execution_and_exact_binding(self):
        body = await self.recorded_raw_apply()
        self.normalized[(CHAT, ANSWER)]["output"] = [
            {"type": "function_call", "call_id": "apply-call", "name": "apply_office_batch",
                "arguments": json.dumps(self.params)},
            {"type": "function_call_output", "call_id": "apply-call", "output": self.text}]
        saved = self.normalized[(CHAT, ANSWER)]["meta"][source_owner.issuer.RECEIPT_META_KEY]
        fresh = SimpleNamespace(state=SimpleNamespace())
        file = AsyncMock(return_value=(None, self.snapshot, None))
        with patch.object(source_owner.issuer, "_office_file", file):
            self.normalized[(CHAT, ANSWER)]["meta"][source_owner.issuer.RECEIPT_META_KEY] = [self.protocol_only_receipt]
            missing = await source_owner.issuer.native_history_context(deepcopy(body), fresh, self.user, CHAT, SECRET)
            self.assertEqual(missing["trusted_inputs"], {})
            self.assertEqual(self.protocol_only_receipt["executions"], {})
            self.normalized[(CHAT, ANSWER)]["meta"][source_owner.issuer.RECEIPT_META_KEY] = saved
            cases = []
            changed = deepcopy(body); changed["messages"][1]["content"] += " "; cases.append(changed)
            changed = deepcopy(body); changed["messages"][0]["tool_calls"][0]["function"]["arguments"] = "{}"; cases.append(changed)
            changed = deepcopy(body); changed["messages"][0]["tool_calls"][0]["function"]["name"] = "foreign"; cases.append(changed)
            changed = deepcopy(body); changed["messages"][0]["tool_calls"][0]["id"] = "foreign"
            changed["messages"][1]["tool_call_id"] = "foreign"; cases.append(changed)
            changed = deepcopy(body); changed["messages"][0]["tool_calls"] *= 2; cases.append(changed)
            changed = deepcopy(body); changed["messages"].append(deepcopy(changed["messages"][1])); cases.append(changed)
            for index, changed in enumerate(cases):
                with self.subTest(case=index):
                    rejected = await source_owner.issuer.native_history_context(changed, fresh, self.user, CHAT, SECRET)
                    self.assertEqual(rejected["trusted_inputs"], {})
            original_output = deepcopy(self.normalized[(CHAT, ANSWER)]["output"])
            for index in (0, 1):
                with self.subTest(stored_duplicate=index):
                    self.normalized[(CHAT, ANSWER)]["output"] = [
                        *deepcopy(original_output), deepcopy(original_output[index])]
                    rejected = await source_owner.issuer.native_history_context(
                        deepcopy(body), fresh, self.user, CHAT, SECRET)
                    self.assertEqual(rejected["trusted_inputs"], {})
            self.normalized[(CHAT, ANSWER)]["output"] = original_output
            for actor, root in ((SimpleNamespace(id=OTHER), CHAT), (self.user, ROOT_CHAT)):
                with self.subTest(actor=actor.id, root=root), self.assertRaisesRegex(ValueError, "anonymizer_history_owner"):
                    await source_owner.issuer.native_history_context(deepcopy(body), fresh, actor, root, SECRET)
        with patch.object(source_owner.issuer, "_office_file", AsyncMock(return_value=(None, "f" * 64, None))):
            rejected = await source_owner.issuer.native_history_context(deepcopy(body), fresh, self.user, CHAT, SECRET)
            self.assertEqual(rejected["trusted_inputs"], {})

    async def test_raw_apply_invalid_schema_foreign_result_and_snapshot_issue_no_roles(self):
        cases = [
            {"body_change": lambda body: body["batch_result"]["data"].update(results="malformed"),
             "error": "anonymizer_office_response_schema"},
            {"body_change": lambda body: body.pop("source"), "error": "anonymizer_office_response_schema"},
            {"file_change": {ANSWER: ValueError("anonymizer_office_file_owner")}, "error": "anonymizer_office_file_owner"},
            {"file_change": {ANSWER: "f" * 64}, "error": "anonymizer_office_result_snapshot"},
        ]
        for index, case in enumerate(cases):
            with self.subTest(case=index):
                self.normalized.clear()
                self.chat.chat["history"]["messages"][ANSWER]["meta"] = {"voice": "keep"}
                await self.recorded_raw_apply(**case)
    async def test_native0122_record_matches_stock_legacy_formatter(self):
        formatter = native_formatter("0.12.2")
        body = await self.saved_inspection(formatter)
        self.assertEqual(self.text, source_owner.issuer._native_tool_text(self.body))
        fresh = SimpleNamespace(state=SimpleNamespace())
        with patch.object(source_owner.issuer, "_office_file", AsyncMock(return_value=(None, "a" * 64, None))):
            history = await source_owner.issuer.native_history_context(body, fresh, self.user, CHAT, SECRET)
        self.assertEqual(history["trusted_inputs"]["inspect-call"]["text_sha256"], hashlib.sha256(self.text.encode()).hexdigest())
        self.assertEqual(history["trusted_inputs"]["inspect-call"]["response_roles"], self.roles)
        formatter.get_file_url_from_base64.assert_not_awaited()


    async def test_stock_live_typed_result_requires_real_record_and_active_consumer(self):
        body = await self.recorded_live_inspection()
        original = deepcopy(body)
        with patch.object(source_owner.issuer, "_office_file",
                          AsyncMock(return_value=(None, self.snapshot, None))):
            inactive = await self.live_history(deepcopy(body), active=False)
            self.assertEqual(inactive["trusted_inputs"], {})
            resumed = await self.live_history(body)
        self.assertEqual(resumed["trusted_inputs"]["inspect-call"]["response_roles"], self.roles)
        self.assertEqual(body["messages"], original["messages"])
        guard = consumer()
        holder, slots = [json.loads(self.text)], []
        guard._strings(holder, 0, slots, json_context=True,
            schema_roles=guard._response_key_roles(holder[0], self.roles))
        # Follow the existing key-selection owner: public keys are omitted
        # from key NER, while the original human field values still enter it.
        machine = [slot[2] for slot in slots if slot[5] == "json_key"]
        values = [slot[2] for slot in slots if slot[5] == "text"]
        self.assertNotIn("totalElements", machine)
        self.assertNotIn("formFields", machine)
        text = [item["text"] for item in holder[0]["officecli_result"]["data"]["elements"]
            if isinstance(item.get("text"), str) and item["text"]]
        self.assertTrue(text)
        self.assertTrue(all(item in values for item in text))

    async def test_stock_live_result_mutation_foreign_call_and_ambiguity_never_get_roles(self):
        body = await self.recorded_live_inspection()
        cases = []
        changed = deepcopy(body); changed["messages"][1]["content"] += " "; cases.append(changed)
        changed = deepcopy(body); changed["messages"][0]["tool_calls"][0]["function"]["name"] = "foreign"; cases.append(changed)
        changed = deepcopy(body); changed["messages"][0]["tool_calls"][0]["function"]["arguments"] = "{}"; cases.append(changed)
        changed = deepcopy(body)
        changed["messages"][0]["tool_calls"][0]["id"] = "foreign"
        changed["messages"][1]["tool_call_id"] = "foreign"; cases.append(changed)
        changed = deepcopy(body); changed["messages"][0]["tool_calls"] *= 2; cases.append(changed)
        changed = deepcopy(body); changed["messages"].append(deepcopy(changed["messages"][1])); cases.append(changed)
        for index, changed in enumerate(cases):
            with self.subTest(case=index), patch.object(source_owner.issuer, "_office_file",
                    AsyncMock(return_value=(None, self.snapshot, None))):
                self.assertEqual((await self.live_history(changed))["trusted_inputs"], {})
        with patch.object(source_owner.issuer, "_office_file", AsyncMock(return_value=(None, "f" * 64, None))):
            self.assertEqual((await self.live_history(body))["trusted_inputs"], {})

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
