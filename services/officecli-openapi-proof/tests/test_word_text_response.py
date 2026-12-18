"""No-CLI checks of the pinned Word text producer/HTTP representation."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from pydantic import BaseModel, ValidationError
from officecli_openapi_proof.word_text_response import (
    OfficeCliDocumentResult, OfficeCliWordTextEnvelope, validate_word_result,
    OfficeCliWordOutlineEnvelope, OfficeCliWordGetEnvelope,
)
from officecli_openapi_proof.officecli import OfficeCliFailure


class PublicDocumentResult(BaseModel):
    officecli_result: OfficeCliDocumentResult


class WordTextResponseTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.source = Path(directory.name) / "caller-named.docx"
        self.write_package("word/document.xml",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>')
        self.native = {
            "success": True,
            "data": {
                "totalElements": 2,
                "elements": [{
                    "path": "/body/p[1]", "type": "paragraph",
                    "text": "Иванов, ООО Пример", "sdt": "Название организации",
                    "formFields": [{"type": "text", "name": "Иванов", "value": "ООО Пример"}],
                }, {"path": "/body/sdt[1]/p[2]", "type": "paragraph", "sdt": True}],
            },
            "warnings": [{
                "message": "Иванов", "code": "native", "suggestion": "ООО Пример",
                "kind": "correction", "key": "Иванов", "value": "ООО Пример",
                "available": ["Иванов"],
            }],
        }

    def test_preserves_all_native_values_and_unknown_members(self):
        native = deepcopy(self.native)
        native["Иванов"] = {"ООО Пример": None}
        native["data"]["extra"] = [None, False, 3.5]
        native["data"]["elements"][0]["unknown"] = {"Иванов": "ООО Пример"}
        native["data"]["elements"][0]["formFields"][0]["unknown"] = "Иванов"
        before = json.dumps(native, ensure_ascii=False, separators=(",", ":"))
        result = validate_word_result(native, version="1.0.152", command="view", mode="text", source=self.source)
        self.assertIs(result, native)
        rendered = PublicDocumentResult(officecli_result=result).model_dump(mode="json", exclude_unset=True)
        self.assertEqual(json.dumps(rendered["officecli_result"], ensure_ascii=False,
                                   separators=(",", ":")), before)

    def test_body_absent_and_optional_members_remain_absent(self):
        native = {"success": True, "data": {"elements": []}}
        validated = OfficeCliWordTextEnvelope.model_validate(native, strict=True)
        self.assertEqual(validated.model_dump(exclude_unset=True), native)
        self.assertEqual(PublicDocumentResult(officecli_result=native).model_dump(
            mode="json", exclude_unset=True)["officecli_result"], native)

    def test_count_is_not_recomputed_from_filtered_elements(self):
        self.native["data"]["totalElements"] = 50
        validated = OfficeCliWordTextEnvelope.model_validate(self.native, strict=True)
        self.assertEqual(validated.data.totalElements, 50)

    def test_known_member_types_are_strict(self):
        for path, bad in (
            (("success",), 1), (("data", "totalElements"), "2"),
            (("data", "totalElements"), True),
            (("data", "elements", 0, "text"), 5),
            (("data", "elements", 0, "sdt"), False),
            (("data", "elements", 0, "sdt"), 1),
            (("data", "elements", 0, "sdt"), {"name": "Иванов"}),
            (("data", "elements", 0, "formFields", 0, "name"), None),
            (("warnings", 0, "available"), [3]),
        ):
            with self.subTest(path=path, bad=bad):
                native = deepcopy(self.native)
                slot = native
                for key in path[:-1]:
                    slot = slot[key]
                slot[path[-1]] = bad
                with self.assertRaises(ValidationError):
                    validate_word_result(native, version="1.0.152", command="view", mode="text", source=self.source)

    def test_missing_required_members_fail(self):
        for path in (("data",), ("data", "elements"),
                     ("data", "elements", 0, "path"),
                     ("data", "elements", 0, "formFields", 0, "value")):
            native = deepcopy(self.native)
            slot = native
            for key in path[:-1]:
                slot = slot[key]
            del slot[path[-1]]
            with self.subTest(path=path), self.assertRaises(ValidationError):
                OfficeCliWordTextEnvelope.model_validate(native, strict=True)

    def test_other_modes_commands_and_versions_are_opaque(self):
        help_result = {"source": "official", "content": "Иванов", "command": ["load_skill"]}
        for version, command, mode in (("1.0.152", "view", "stats"),
                                       ("1.0.152", "get", "text"),
                                       ("1.0.153", "view", "text")):
            self.assertIs(validate_word_result(help_result, version=version,
                          command=command, mode=mode, source=self.source), help_result)
        self.assertEqual(PublicDocumentResult(officecli_result=help_result).model_dump(
            mode="json", exclude_unset=True)["officecli_result"], help_result)

    def test_public_schema_identifies_contract_and_only_declared_members(self):
        for mode in ("validation", "serialization"):
            schema = PublicDocumentResult.model_json_schema(mode=mode)
            envelope = schema["$defs"]["OfficeCliWordTextEnvelope"]
            self.assertTrue(envelope["additionalProperties"])
            self.assertEqual(set(envelope["properties"]), {"success", "data", "warnings"})
            data = schema["$defs"]["OfficeCliWordTextData"]
            self.assertEqual(data["required"], ["elements"])
            field = schema["$defs"]["OfficeCliWordTextFormField"]
            self.assertEqual(set(field["properties"]), {"type", "value", "name"})
            self.assertNotIn("Иванов", field["properties"])
            self.assertNotIn("Иванов", envelope["properties"])
            self.assertEqual(schema["properties"]["officecli_result"]["anyOf"][0],
                             {"$ref": "#/$defs/OfficeCliWordTextEnvelope"})

    def write_package(self, part, content_type, document):
        with ZipFile(self.source, "w") as package:
            package.writestr("_rels/.rels",
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="main" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
                f'Target="{part}"/></Relationships>')
            package.writestr("[Content_Types].xml",
                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                f'<Override PartName="/{part}" ContentType="{content_type}"/></Types>')
            package.writestr(part, document)

    def test_foreign_format_cannot_inherit_word_roles_from_filename_or_body_shape(self):
        for part, content_type in (
            ("xl/workbook.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"),
            ("ppt/presentation.xml", "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"),
        ):
            self.write_package(part, content_type, "<foreign/>")
            with self.subTest(part=part), self.assertRaises(OfficeCliFailure):
                validate_word_result(self.native, version="1.0.152", command="view", mode="text", source=self.source)
        # A valid Word main part without Body retains the pinned empty result.
        self.write_package("word/document.xml",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')
        empty = {"success": True, "data": {"elements": []}}
        self.assertIs(validate_word_result(empty, version="1.0.152", command="view", mode="text", source=self.source), empty)


class WordOutlineResponseTests(unittest.TestCase):
    def setUp(self):
        self.base = WordTextResponseTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.source = self.base.source
        self.native = {"success": True, "data": {
            "fileName": "Иванов.docx", "paragraphs": 51, "tables": 4,
            "images": 0, "equations": 0, "formfields": 71,
            "headers": ["ООО Пример"], "footers": ["Иванов"],
            "headings": [{"line": 1, "text": "ООО Пример", "style": "Личный стиль Иванов", "level": 3}]}}

    def test_outline_preserves_native_data_unknown_members_and_absence(self):
        self.native["data"]["Иванов"] = {"ООО Пример": "Иванов"}
        before = deepcopy(self.native)
        result = validate_word_result(self.native, version="1.0.152", command="view", mode="outline", source=self.source)
        self.assertIs(result, self.native)
        self.assertEqual(PublicDocumentResult(officecli_result=result).model_dump(mode="json", exclude_unset=True)["officecli_result"], before)
        empty = {"success": True, "data": {}}
        self.assertIs(validate_word_result(empty, version="1.0.152", command="view", mode="outline", source=self.source), empty)
        self.assertEqual(OfficeCliWordOutlineEnvelope.model_validate(empty, strict=True).model_dump(exclude_unset=True), empty)
        self.assertNotIn("watermark", result["data"])

    def test_outline_rejects_malformed_native_known_members(self):
        for path, value in ((("success",), 1), (("data", "tables"), "4"),
                (("data", "images"), True), (("data", "fileName"), None),
                (("data", "footers"), [3]), (("data", "headings", 0, "text"), False),
                (("data", "headings", 0, "line"), "1")):
            body = deepcopy(self.native); target = body
            for key in path[:-1]: target = target[key]
            target[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValidationError):
                validate_word_result(body, version="1.0.152", command="view", mode="outline", source=self.source)
        del self.native["data"]["tables"]
        with self.assertRaises(ValidationError):
            validate_word_result(self.native, version="1.0.152", command="view", mode="outline", source=self.source)

    def test_outline_qualifier_requires_actual_native_command_version_and_docx(self):
        foreign = {"success": False, "data": "opaque"}
        for version, command, mode in (("1.0.153", "view", "outline"), ("1.0.152", "get", "outline"), ("1.0.152", "view", "stats")):
            self.assertIs(validate_word_result(foreign, version=version, command=command, mode=mode, source=self.source), foreign)
        self.base.write_package("xl/workbook.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml", "<foreign/>")
        with self.assertRaises(OfficeCliFailure):
            validate_word_result(self.native, version="1.0.152", command="view", mode="outline", source=self.source)

    def test_outline_public_schema_declares_structure_without_document_values(self):
        schema = PublicDocumentResult.model_json_schema()
        model = schema[chr(36) + "defs"]["OfficeCliWordOutlineData"]
        self.assertTrue({"fileName", "tables", "footers", "headings"} <= model["properties"].keys())
        self.assertTrue(model["additionalProperties"])
        heading = schema[chr(36) + "defs"]["OfficeCliWordOutlineHeading"]
        self.assertEqual(set(heading["properties"]), {"line", "text", "style", "level"})
        self.assertNotIn("Иванов", json.dumps(schema, ensure_ascii=False))


class WordRootResponseTests(unittest.TestCase):
    def test_root_get_preserves_values_and_rejects_foreign_native_shape(self):
        base = WordTextResponseTests(); base.setUp()
        self.addCleanup(base.doCleanups)
        native = {"success": True, "data": {"matches": 1, "results": [{
            "path": "/", "type": "document", "childCount": 1,
            "format": {"author": "Иванов", "lastModifiedBy": "ООО Пример", "Иванов": 42},
            "children": [{"path": "/body", "type": "body", "childCount": 0,
                          "format": {"lastModifiedBy": "Иванов"}, "children": []}]}]}}
        self.assertIs(validate_word_result(native, version="1.0.152", command="get", path="/", source=base.source), native)
        self.assertEqual(PublicDocumentResult(officecli_result=native).model_dump(
            mode="json", exclude_unset=True)["officecli_result"], native)
        for path, value in ((("data", "matches"), True), (("data", "results", 0, "childCount"), "1"),
                            (("data", "results", 0, "path"), "/body")):
            bad = deepcopy(native); target = bad
            for key in path[:-1]: target = target[key]
            target[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValidationError):
                OfficeCliWordGetEnvelope.model_validate(bad, strict=True)
        opaque = {"success": False}
        for version, command, path in (("1.0.153", "get", "/"), ("1.0.152", "get", "/body"), ("1.0.152", "query", "/")):
            self.assertIs(validate_word_result(opaque, version=version, command=command, path=path, source=base.source), opaque)
        base.write_package("xl/workbook.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml", "<foreign/>")
        with self.assertRaises(OfficeCliFailure):
            validate_word_result(native, version="1.0.152", command="get", path="/", source=base.source)


if __name__ == "__main__":
    unittest.main()
