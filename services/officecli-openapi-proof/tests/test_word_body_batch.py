"""Public native Word body batch contract; no app, CLI, Files, or NER."""
import ast
from copy import deepcopy
from enum import StrEnum
import json
from pathlib import Path
import re
from typing import Annotated, Any, Literal
import unittest

from pydantic import (
    BaseModel, ConfigDict, Field, SerializeAsAny, StrictStr, ValidationError,
    WrapValidator, field_validator, model_validator,
)


def http_models():
    source = Path(__file__).parents[1] / "officecli_openapi_proof/app.py"
    names = {"NativeDocxReference", "WordBodyFindReplaceProps",
             "WordBodyFindReplaceCommand", "ApplyOfficeBatchRequest",
             "NativeBatchVerb", "NativeBatchCommand",
             "_retain_batch_item_json", "_translate_official_prop_alias"}
    nodes = [node for node in ast.parse(source.read_text(encoding="utf-8")).body
             if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name in names
             or isinstance(node, ast.Assign) and any(
                 isinstance(target, ast.Name) and target.id == "NativeWordBatchItem"
                 for target in node.targets)]
    namespace = dict(globals())
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), namespace)
    return namespace["ApplyOfficeBatchRequest"], namespace["WordBodyFindReplaceCommand"]


class WordBodyBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request, cls.typed = http_models()

    def test_actual_masked_batch_shape_keeps_exact_json(self):
        payload = {"file_id": "62100000-0000-4000-8000-000000000001",
            "expected_source_sha256": "a" * 64, "output_name": "masked.docx",
            "commands": [{"command": "set", "path": "/body", "props": {
                "find": "Физическое лицо (родительный)",
                "replace": "[[PER:B:AAAAAAAAAAAAA|gent]]"}},
                {"command": "set", "path": "/body", "props": {
                    "find": "Юридическое наименование", "replace": "[[ORG:9:BBBBBBBBBBBBB]]"}}]}
        before = deepcopy(payload)
        result = self.request.model_validate(payload)
        self.assertEqual(result.model_dump(exclude_unset=True), before)
        self.assertEqual(json.loads(result.model_dump_json(exclude_unset=True)), before)
        self.assertEqual(payload, before)
        self.assertIs(result.commands[0], payload["commands"][0])

    def test_legacy_batch_and_unknown_data_stay_unchanged(self):
        for item in (
            {"command": "set", "path": "/body", "props": {
                "find": "ООО Пример", "replace": "Иван Петров", "Иванов": "ООО Данные"}},
            {"command": "set", "path": "/body/p[1]", "props": {"text": "Иванов"}},
            {"command": "add", "parent": "/body", "type": "paragraph", "props": {"text": "Иванов"}},
            {"command": "SET", "path": "/body", "props": {"find": "A", "replace": "B"}},
            {"command": "set", "path": "/body", "props": {"find": 13, "replace": False}},
        ):
            with self.subTest(item=item):
                original = deepcopy(item)
                request = self.request.model_validate({"output_name": "result.docx", "commands": [item]})
                self.assertEqual(request.model_dump(exclude_unset=True)["commands"], [original])
                self.assertEqual(item, original)
        for item in (
            {"command": "set", "path": "/body/p[1]", "props": {"find": "A", "replace": "B"}},
            {"command": "SET", "path": "/body", "props": {"find": "A", "replace": "B"}},
            {"command": "set", "path": "/body", "props": {"find": 13, "replace": False}},
        ):
            with self.assertRaises(ValidationError):
                self.typed.model_validate(item)
        # Existing official singular prop alias retains its existing owner.
        request = self.request.model_validate({"output_name": "result.docx", "commands": [
            {"command": "set", "path": "/body", "prop": {"find": "A", "replace": "B"}}]})
        self.assertEqual(request.commands[0], {
            "command": "set", "path": "/body", "props": {"find": "A", "replace": "B"}})
        with self.assertRaises(ValidationError):
            self.request.model_validate({"output_name": "result.docx", "commands": ["set"]})

    def test_only_versioned_structural_constants_are_declared(self):
        schema = self.request.model_json_schema()
        command = schema["$defs"]["WordBodyFindReplaceCommand"]
        self.assertEqual(command["$id"], "urn:officecli:1.0.152:word:set:body:find-replace")
        self.assertEqual(command["properties"]["command"]["const"], "set")
        self.assertEqual(command["properties"]["path"]["const"], "/body")
        self.assertEqual(command["properties"]["command"]["enum"], ["set"])
        self.assertEqual(command["properties"]["path"]["enum"], ["/body"])
        props = schema["$defs"]["WordBodyFindReplaceProps"]
        for field in ("find", "replace"):
            self.assertEqual(props["properties"][field]["type"], "string")
            self.assertNotIn("const", props["properties"][field])
            self.assertNotIn("enum", props["properties"][field])
        self.assertTrue(props["additionalProperties"])
        self.assertNotIn("Иванов", props["properties"])
        self.assertEqual(schema["properties"]["commands"]["minItems"], 1)
        self.assertEqual(schema["properties"]["commands"]["maxItems"], 64)
        native = schema["$defs"]["NativeBatchCommand"]
        self.assertEqual(native["$id"], "urn:officecli:1.0.152:batch:item")
        self.assertEqual(native["anyOf"], [{"required": ["command"]}, {"required": ["op"]}])
        self.assertTrue(native["additionalProperties"])
        self.assertEqual(set(native["properties"]), {"command", "op"})
        self.assertEqual(schema["$defs"]["NativeBatchVerb"]["enum"], [
            "meta", "get", "query", "set", "add", "import", "remove",
            "move", "swap", "view", "raw", "raw-set", "add-part", "validate"])

    def test_complete_native_verb_vocabulary_aliases_case_and_extra_data_are_retained(self):
        schema = self.request.model_json_schema()
        for verb in schema["$defs"]["NativeBatchVerb"]["enum"]:
            for key in ("command", "op"):
                item = {key: verb.upper(), "path": "/Иванов", "xml": "ООО Пример",
                        "props": {"text": "Иван Петров", "number": 13}, "future": [False, None]}
                before = deepcopy(item)
                result = self.request.model_validate({"output_name": "result.docx", "commands": [item]})
                self.assertIs(result.commands[0], item)
                self.assertEqual(result.model_dump(exclude_unset=True)["commands"], [before])
        both = {"op": "RAW-SET", "command": "SeT", "props": {"text": "Иванов"}}
        result = self.request.model_validate({"output_name": "result.docx", "commands": [both]})
        self.assertEqual(list(result.commands[0]), list(both))

    def test_unknown_or_missing_native_verbs_are_refused_without_coercing_source(self):
        for item in ({"command": "Иванов"}, {"op": "future-verb"}, {"xml": "raw-set"},
                     {"command": None}, {"command": 13}):
            before = deepcopy(item)
            with self.assertRaises(ValidationError):
                self.request.model_validate({"output_name": "result.docx", "commands": [item]})
            self.assertEqual(item, before)


if __name__ == "__main__":
    unittest.main()
