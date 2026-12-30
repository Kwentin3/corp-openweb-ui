"""Snapshot and text checks at the existing authorized Office API boundary."""

from hashlib import sha256
from copy import deepcopy
from io import BytesIO
import json
from types import SimpleNamespace
from xml.sax.saxutils import escape
from zipfile import ZipFile
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest

from officecli_openapi_proof.app import (ApplyOfficeBatchRequest, create_app, _check_finalized_copy,
    _check_finalization_source, _native_batch_commands, _resolve_formfield_values)
from officecli_openapi_proof.officecli import OfficeCliFailure
from officecli_openapi_proof.docx_text import synchronize_formtext_defaults
from test_guidance_routes import RecordingOfficeCli, RecordingOpenWebUi, settings, office_output

# The optional privacy deployment mounts this same stdlib-only contract at /app.
# Tests use its repository source, never a second marker grammar.
sys.path.insert(0, str(Path(__file__).parents[3] / "deploy/litellm-anonymizer"))


HEADERS = {"Authorization": "Bearer synthetic", "X-OpenWebUI-Chat-Id": "chat",
           "X-OpenWebUI-Message-Id": "message"}
MARKER = "[[PER:J:AAAAAAAAAAAAA]]"
SECOND = "[[PER:B:BBBBBBBBBBBBB]]"


def test_whole_field_references_read_native_source_once_without_retyping_or_repair(tmp_path):
    source_id, digest = "source", "a" * 64
    # The source owns every byte, including a malformed-looking suffix and an
    # intentional empty value. This operation neither repairs nor infers roles.
    values = {"/formfield[1]": MARKER + " tail]", "/formfield[2]": "", "/formfield[3]": "old"}
    commands = [{"command": "set", "path": "/formfield[3]", "value_ref": path}
        for path in ("/formfield[1]", "/formfield[2]")]
    commands.append({"command": "set", "path": "/formfield[3]", "props": {"text": "Public text"}})
    payload = {"file_id": source_id, "expected_source_sha256": digest,
               "output_name": "draft.docx", "commands": commands}
    before = deepcopy(payload)
    calls = []
    class NativeQuery:
        def run(self, *args):
            calls.append(args)
            return office_output(*args, payload={"success": True, "data": {"matches": 3,
                "results": [{"path": path, "type": "formfield", "format": {"type": "text"}, "text": text}
                            for path, text in values.items()]}})
    request = ApplyOfficeBatchRequest.model_validate(payload)
    native = _resolve_formfield_values(request, tmp_path / "source.docx", NativeQuery())
    assert [item["props"]["text"] for item in native] == [MARKER + " tail]", "", "Public text"]
    assert calls == [("query", str(tmp_path / "source.docx"), "formfield", "--json")]
    assert payload == before and request.model_dump(exclude_unset=True) == before


@pytest.mark.parametrize("reference", [
    {"file_id": "foreign", "source_sha256": "b" * 64, "path": "/formfield[1]"},
    {"path": "/formfield[1]"}, "/formfield[0]",
])
def test_reference_extra_source_fields_or_bad_selector_fail_before_native_query(reference, tmp_path):
    request = ApplyOfficeBatchRequest.model_validate({"file_id": "source", "expected_source_sha256": "a" * 64,
        "output_name": "draft.docx", "commands": [{"command": "set", "path": "/formfield[2]", "value_ref": reference}]})
    cli = RecordingOfficeCli()
    with pytest.raises(OfficeCliFailure):
        _resolve_formfield_values(request, tmp_path / "source.docx", cli)
    assert cli.calls == []


@pytest.mark.parametrize("batch", [{}, {"file_id": "source"}, {"expected_source_sha256": "a" * 64}])
def test_reference_requires_explicit_batch_file_and_sha_before_native_query(batch, tmp_path):
    request = ApplyOfficeBatchRequest.model_validate(batch | {"output_name": "draft.docx",
        "commands": [{"command": "set", "path": "/formfield[2]", "value_ref": "/formfield[1]"}]})
    cli = RecordingOfficeCli()
    with pytest.raises(OfficeCliFailure):
        _resolve_formfield_values(request, tmp_path / "source.docx", cli)
    assert cli.calls == []


@pytest.mark.parametrize("source", ["invalid", "marker", "marker_in_default"])
def test_direct_office_http_refuses_zero_marker_issuance_for_unqualified_source(source):
    if source == "invalid":
        contents = b"invalid DOCX bytes"
    elif source == "marker":
        contents = formtext_package()
    else:
        contents = formtext_package("Current value", default=MARKER)
    cli, files = RecordingOfficeCli(), RecordingOpenWebUi(source=contents)
    client = TestClient(create_app(cli, files, settings()))
    response = client.post("/v1/officecli/documents/apply-batch", headers=HEADERS, json={
        "file_id": "source", "expected_source_sha256": sha256(files.source).hexdigest(),
        "output_name": "final.docx", "anonymizer_finalize": True})
    assert response.status_code >= 400 and cli.calls == [] and files.uploaded is None
    for extra in ({}, {"anonymizer_finalize": True}, {"commands": []}):
        assert client.post("/v1/officecli/documents/apply-batch", headers=HEADERS,
            json={"output_name": "draft.docx"} | extra).status_code == 422


@pytest.mark.parametrize("format,path,key", [
    ("xlsx", "/Sheet1/A1", "value"),
    ("pptx", "/slide[1]/shape[1]/p[1]/r[1]", "text"),
    ("pptx", "/slide[1]/shape[@id=100000]", "text"),
])
def test_native_target_value_prevents_swapping_two_participants(format, path, key, tmp_path):
    class NativeGet:
        def run(self, *args, **kwargs):
            assert args == ("get", str(tmp_path / ("source." + format)), path, "--depth", "0", "--json")
            return office_output(*args, payload={"success": True, "data": {"results": [{"path": path, "text": MARKER}]}})
    command = {"command": "set", "path": path, "props": {key: "Person A"}, "expected_masked_value": SECOND}
    request = SimpleNamespace(file_id="actual-source", anonymizer_finalize=True,
        expected_source_sha256="a" * 64, commands=[command])
    with pytest.raises(OfficeCliFailure, match="participant"):
        _check_finalization_source(request, "a" * 64, format, tmp_path / ("source." + format), NativeGet())
    command["expected_masked_value"] = MARKER
    _check_finalization_source(request, "a" * 64, format, tmp_path / ("source." + format), NativeGet())
    assert "expected_masked_value" not in _native_batch_commands(request)[0]
    assert request.commands[0]["expected_masked_value"] == MARKER


@pytest.mark.parametrize("path,text,accepted", [
    ('/slide[1]/shape[@id=100000]', 'ООО "Маяк"\nфилиал "Восток"', True),
    ('/slide[1]/shape[1]/paragraph[1]/run[1]', 'ООО "Маяк"', True),
    ('/slide[1]/shape[1]/paragraph[1]/run[1]', 'ООО "Маяк"\nфилиал', False),
    ('/slide[1]/shape[1]/p[1]/r[1]', 'ООО\tМаяк', False),
    ('/slide[1]/shape[1]/p[1]', 'ООО Маяк', False),
    ('/slide[0]/shape[1]', 'ООО Маяк', False),
    ('/slide[1]/shape[1]/p[1]/r[1]/text', 'ООО Маяк', False),
])
def test_pptx_finalization_source_refuses_unsafe_targets_before_cli(path, text, accepted, tmp_path):
    calls = []
    class NativeGet:
        def run(self, *args, **kwargs):
            calls.append(args)
            return office_output(*args, payload={'success': True, 'data': {'results': [{'path': path, 'text': MARKER}]}})
    request = SimpleNamespace(file_id='actual-source', anonymizer_finalize=True,
        expected_source_sha256='a' * 64, commands=[{'command': 'set', 'path': path,
        'props': {'text': text}, 'expected_masked_value': MARKER}])
    if accepted:
        _check_finalization_source(request, 'a' * 64, 'pptx', tmp_path / 'source.pptx', NativeGet())
        assert len(calls) == 1 and calls[0][0] == 'get'
    else:
        with pytest.raises(OfficeCliFailure):
            _check_finalization_source(request, 'a' * 64, 'pptx', tmp_path / 'source.pptx', NativeGet())
        assert calls == []


def test_pptx_final_copy_uses_native_paragraph_lf_and_still_checks_global_markers(tmp_path):
    path = '/slide[1]/shape[@id=100000]'
    value = 'ООО "Маяк"\nфилиал "Восток"'
    request = SimpleNamespace(anonymizer_finalize=True, commands=[{'command': 'set', 'path': path,
        'props': {'text': value}, 'expected_masked_value': MARKER}])
    package = tmp_path / 'final.pptx'
    returned = value
    calls = []
    class NativeGet:
        def run(self, *args, **kwargs):
            calls.append(args)
            assert args == ('get', str(package), path, '--depth', '0', '--json')
            return office_output(*args, payload={'success': True, 'data': {'results': [{'path': path, 'text': returned}]}})
    # A unit XML fixture: actual OfficeCLI output is retained separately by the CLI experiment.
    def fixture(extra=''):
        with ZipFile(package, 'w') as archive:
            archive.writestr('ppt/slides/slide1.xml', '<slide><p><t>ООО "Маяк"</t></p>'
                '<p><t>филиал "Восток"</t></p><other>' + extra + '</other></slide>')
    fixture()
    _check_finalized_copy(request, package, 'pptx', officecli=NativeGet())
    assert len(calls) == 1
    returned = 'ООО "Маяк"филиал "Восток"'
    with pytest.raises(OfficeCliFailure, match='selected participant'):
        _check_finalized_copy(request, package, 'pptx', officecli=NativeGet())
    calls.clear()
    fixture(SECOND)
    with pytest.raises(OfficeCliFailure, match='unresolved markers'):
        _check_finalized_copy(request, package, 'pptx', officecli=NativeGet())
    assert calls == []


@pytest.mark.parametrize("kind,extension,path,props", [
    ("documents", "docx", "/body", {"find": MARKER, "replace": "Иванов Иван Иванович"}),
    ("spreadsheets", "xlsx", "/Sheet1/A1", {"value": "0001234567"}),
    ("presentations", "pptx", "/slide[1]/shape[1]/p[1]/r[1]", {"text": "ООО Альфа"}),
])
def test_finalization_rejects_changed_actual_source_before_any_batch(kind, extension, path, props):
    cli, files = RecordingOfficeCli(), RecordingOpenWebUi()
    response = TestClient(create_app(cli, files, settings())).post(f"/v1/officecli/{kind}/apply-batch",
        headers=HEADERS, json={"file_id": "source", "output_name": "final." + extension,
            "anonymizer_finalize": True, "expected_source_sha256": "f" * 64,
            "commands": [{"command": "set", "path": path, "props": props}]})
    assert response.status_code >= 400
    assert cli.calls == []
    assert files.calls == [("download", "source")]
    assert files.uploaded is None


@pytest.mark.parametrize("kind,extension", [("documents", "docx"), ("spreadsheets", "xlsx"), ("presentations", "pptx")])
def test_finalization_does_not_authorize_raw_xml_or_network_commands(kind, extension):
    cli, files = RecordingOfficeCli(), RecordingOpenWebUi()
    response = TestClient(create_app(cli, files, settings())).post(f"/v1/officecli/{kind}/apply-batch",
        headers=HEADERS, json={"file_id": "source", "output_name": "final." + extension,
            "anonymizer_finalize": True, "expected_source_sha256": sha256(files.source).hexdigest(),
            "commands": [{"command": "raw-set", "path": "/document", "props": {"src": "https://example.org"}}]})
    assert response.status_code >= 400
    assert cli.calls == []
    assert files.uploaded is None


def test_final_copy_checker_reads_real_xml_and_rejects_remaining_markers(tmp_path):
    request = SimpleNamespace(anonymizer_finalize=True,
        commands=[{"command": "set", "path": "/body", "props": {"find": MARKER, "replace": 'ООО "Альфа"'}}])
    package = tmp_path / "final.docx"
    for text, good in [("ООО &quot;Альфа&quot;", True), (MARKER, False), ("ООО Другая", False)]:
        with ZipFile(package, "w") as archive:
            archive.writestr("word/document.xml", '<document><t>' + text + '</t></document>')
        if good:
            _check_finalized_copy(request, package, "docx")
        else:
            with pytest.raises(OfficeCliFailure):
                _check_finalized_copy(request, package, "docx")


def test_final_checker_allows_only_the_count_of_explicit_literal_restorations(tmp_path):
    literal = "[[LIT:J:AAAAAAAAAAAAA]]"
    request = SimpleNamespace(anonymizer_finalize=True,
        commands=[{"command": "set", "path": "/body", "props": {"find": literal, "replace": MARKER}}])
    source, result = tmp_path / "source.docx", tmp_path / "final.docx"
    with ZipFile(source, "w") as archive:
        archive.writestr("word/document.xml", '<document><t>' + literal + '</t></document>')
    for count in (1, 2):
        with ZipFile(result, "w") as archive:
            archive.writestr("word/document.xml", '<document><t>' + MARKER * count + '</t></document>')
        if count == 1:
            _check_finalized_copy(request, result, "docx", source=source)
        else:
            with pytest.raises(OfficeCliFailure, match="unresolved"):
                _check_finalized_copy(request, result, "docx", source=source)


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def formtext_package(current=MARKER, *, default="Original role"):
    xml = (f'<w:document xmlns:w="{W}" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
           'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" mc:Ignorable="w14"><w:body>'
           '<w:p w14:paraId="12345678"><w:r><w:fldChar w:fldCharType="begin"><w:ffData>'
           '<w:name w:val="party"/><w:textInput><w:default w:val="'+escape(default)+'"/></w:textInput>'
           '</w:ffData></w:fldChar></w:r><w:r><w:instrText> FORMTEXT </w:instrText></w:r>'
           '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>'+escape(current)+'</w:t></w:r>'
           '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:body></w:document>')
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        archive.writestr("word/document.xml", xml)
        archive.writestr("word/styles.xml", b"<styles>retained byte for byte</styles>")
        archive.writestr("word/media/image1.png", b"opaque approved image")
    return stream.getvalue()


def native_formfield_rows(text):
    return [{"path": "/formfield[1]", "type": "formfield", "text": text,
             "format": {"type": "text", "name": "party", "default": "Original role"}}]


@pytest.mark.parametrize("current", ["Original role", "Completed text"])
def test_marker_free_docx_issues_new_file_without_batch_and_keeps_formtext_durable(current):
    class NativeCli(RecordingOfficeCli):
        def run(self, *args, input_text=None):
            if args[0] == "query":
                self.calls.append(args)
                return office_output(*args, payload={"success": True, "data": {
                    "matches": 1, "results": native_formfield_rows(current),
                }})
            return super().run(*args, input_text=input_text)

    original = formtext_package(current)
    cli, files = NativeCli(), RecordingOpenWebUi(source=original)
    client = TestClient(create_app(cli, files, settings()))
    payload = {"file_id": "source", "output_name": "issued.docx", "anonymizer_finalize": True,
               "expected_source_sha256": sha256(original).hexdigest()}
    route = "/v1/officecli/documents/apply-batch"
    for commands in (None, []):
        assert client.post(route, headers=HEADERS, json={**payload, "commands": commands}).status_code == 422
    assert cli.calls == [] and files.uploaded is None

    response = client.post(route, headers=HEADERS, json=payload)
    assert response.status_code == 200, response.text
    issued = response.json()
    assert [command[0] for command in cli.calls] == ["query", "validate"]
    assert issued["batch_result"]["data"]["results"] == []
    assert issued["result_file_id"] != issued["source_file_id"]
    assert issued["result_sha256"] == sha256(files.uploaded_bytes).hexdigest()
    assert (issued["result_sha256"] == issued["source_sha256"]) is (current == "Original role")
    assert "ordinary_docx_ready" not in issued
    assert issued["source_bytes_preserved"] and files.source == original
    assert [operation for operation, _ in files.calls] == ["download", "download", "upload", "attach"]
    with ZipFile(BytesIO(files.uploaded_bytes)) as result, ZipFile(BytesIO(original)) as source:
        for part in ("word/styles.xml", "word/media/image1.png"):
            assert result.read(part) == source.read(part)
        assert f'w:default w:val="{current}"'.encode() in result.read("word/document.xml")


@pytest.mark.parametrize("case", ["ready", "ordinary", "stale", "wrong_text", "attach_failed"])
def test_ordinary_docx_completion_issues_only_the_validated_attached_copy(case):
    from xml.dom import minidom
    from officecli_openapi_proof.openwebui_client import OpenWebUiFailure

    draft = BytesIO()
    with ZipFile(BytesIO(formtext_package("5", default="5"))) as original, ZipFile(draft, "w") as package:
        document = minidom.parseString(original.read("word/document.xml"))
        term = document.getElementsByTagNameNS(W, "p")[0]
        for role, signer in [("principal", "Signer A"), ("contractor", "Signer B")]:
            paragraph = term.cloneNode(deep=True)
            paragraph.getElementsByTagNameNS(W, "name")[0].setAttributeNS(W, "w:val", role)
            paragraph.getElementsByTagNameNS(W, "default")[0].setAttributeNS(W, "w:val", "Old prompt")
            paragraph.getElementsByTagNameNS(W, "t")[0].firstChild.data = signer
            term.parentNode.appendChild(paragraph)
        for item in original.infolist():
            data = document.toxml(encoding="utf-8") if item.filename == "word/document.xml" else original.read(item)
            package.writestr(item, data)
    source = draft.getvalue()
    edit = {"command": "set", "path": "/formfield[1]", "props": {"text": "7"}}

    class NativeCli(RecordingOfficeCli):
        def run(self, *args, input_text=None):
            path = Path(args[1])
            with ZipFile(path) as package:
                document = minidom.parseString(package.read("word/document.xml"))
                texts = document.getElementsByTagNameNS(W, "t")
                defaults = document.getElementsByTagNameNS(W, "default")
                if args[0] == "batch":
                    self.calls.append(args)
                    assert json.loads(input_text) == [edit]
                    if case != "wrong_text":
                        texts[0].firstChild.data = edit["props"]["text"]
                    output = BytesIO()
                    with ZipFile(output, "w") as result:
                        for item in package.infolist():
                            data = document.toxml(encoding="utf-8") if item.filename == "word/document.xml" else package.read(item)
                            result.writestr(item, data)
                elif args[0] == "query":
                    self.calls.append(args)
                    assert args[2:] == ("formfield", "--json")
                    names = document.getElementsByTagNameNS(W, "name")
                    rows = [{"path": f"/formfield[{index}]", "type": "formfield", "text": text.firstChild.data,
                             "format": {"type": "text", "name": name.getAttributeNS(W, "val"),
                                        "default": default.getAttributeNS(W, "val")}}
                            for index, (text, name, default) in enumerate(zip(texts, names, defaults), 1)]
                    return office_output(*args, payload={"success": True, "data": {"matches": len(rows), "results": rows}})
                elif args[0] == "validate":
                    expected_defaults = ["7", "Old prompt", "Old prompt"] if case == "ordinary" else ["7", "Signer A", "Signer B"]
                    assert [node.getAttributeNS(W, "val") for node in defaults] == expected_defaults
                    assert [node.firstChild.data for node in texts] == ["7", "Signer A", "Signer B"]
            if args[0] == "batch":
                path.write_bytes(output.getvalue())
                return office_output(*args, payload={"success": True})
            return super().run(*args, input_text=input_text)

    class Files(RecordingOpenWebUi):
        def attach(self, *args, **kwargs):
            if case == "attach_failed":
                raise OpenWebUiFailure("test native attachment failed")
            return super().attach(*args, **kwargs)

    files, cli = Files(source=source), NativeCli()
    source_hash = sha256(source).hexdigest()
    request = {"file_id": "source", "output_name": "updated.docx", "commands": [edit],
               "expected_source_sha256": "a" * 64 if case == "stale" else source_hash}
    if case != "ordinary":
        request["complete_ordinary_docx"] = True
    reply = TestClient(create_app(cli, files, settings())).post(
        "/v1/officecli/documents/apply-batch", headers=HEADERS, json=request)
    assert files.source == source
    if case in {"stale", "wrong_text", "attach_failed"}:
        assert reply.status_code >= 400, reply.text
        assert "ordinary_docx_ready" not in reply.json()
        assert [call[0] for call in cli.calls] == {
            "stale": [], "wrong_text": ["batch", "query"], "attach_failed": ["batch", "query", "validate"],
        }[case]
        assert [call[0] for call in files.calls] == {
            "stale": ["download"], "wrong_text": ["download"],
            "attach_failed": ["download", "download", "upload", "delete"],
        }[case]
        return

    assert reply.status_code == 200, reply.text
    receipt = reply.json()
    if case == "ready":
        assert receipt["ordinary_docx_ready"] is True
    else:
        assert "ordinary_docx_ready" not in receipt
    assert receipt["cached_text_only"] is False and "anonymizer_stage" not in receipt
    assert receipt["download_url"] == "/api/v1/files/result-file-id/content"
    assert receipt["result_file_id"] != receipt["source_file_id"] == "source"
    assert receipt["source_sha256"] == source_hash and receipt["source_bytes_preserved"]
    assert receipt["result_sha256"] == sha256(files.uploaded_bytes).hexdigest() != source_hash
    assert [call[0] for call in files.calls] == ["download", "download", "upload", "attach"]
    with ZipFile(BytesIO(files.uploaded_bytes)) as result, ZipFile(BytesIO(source)) as original:
        for part in ("word/styles.xml", "word/media/image1.png"):
            assert result.read(part) == original.read(part)


@pytest.mark.parametrize("invalid", [{"file_id": None}, {"expected_source_sha256": None},
    {"anonymizer_finalize": True}, {"commands": None},
    {"commands": [{"command": "set", "path": "/body", "props": {"find": "5", "replace": "7"}}]}])
def test_ordinary_docx_completion_refuses_unbound_or_generic_edits(invalid):
    files, cli = RecordingOpenWebUi(), RecordingOfficeCli()
    request = {"file_id": "source", "expected_source_sha256": sha256(files.source).hexdigest(),
               "output_name": "updated.docx", "complete_ordinary_docx": True,
               "commands": [{"command": "set", "path": "/formfield[1]", "props": {"text": "7"}}]}
    reply = TestClient(create_app(cli, files, settings())).post(
        "/v1/officecli/documents/apply-batch", headers=HEADERS, json={**request, **invalid})
    assert reply.status_code == 422, reply.text
    assert not cli.calls and not files.calls


@pytest.mark.parametrize("value", ['Person & "Company"', ""])
def test_formtext_defaults_use_native_current_value_and_preserve_namespace_and_other_parts(tmp_path, value):
    from xml.dom import minidom
    path = tmp_path / "final.docx"
    original = formtext_package(value)
    path.write_bytes(original)
    class NativeQuery:
        def run(self, *args):
            assert args == ("query", str(path), "formfield", "--json")
            return office_output(*args, payload={"success": True, "data": {"matches": 1, "results": native_formfield_rows(value)}})
    synchronize_formtext_defaults(path, NativeQuery())
    with ZipFile(BytesIO(original)) as source, ZipFile(path) as result:
        doc = minidom.parseString(result.read("word/document.xml"))
        assert doc.getElementsByTagNameNS(W, "default")[0].getAttributeNS(W, "val") == value
        assert doc.documentElement.getAttribute("mc:Ignorable") == "w14"
        assert doc.documentElement.getAttribute("xmlns:w14") == "http://schemas.microsoft.com/office/word/2010/wordml"
        for name in source.namelist():
            if name != "word/document.xml":
                assert result.read(name) == source.read(name)


@pytest.mark.parametrize("mismatch", ["count", "path", "type", "name", "default"])
def test_formtext_defaults_refuse_conflicting_native_binding_without_writing(tmp_path, mismatch):
    path = tmp_path / "final.docx"
    original = formtext_package()
    path.write_bytes(original)
    rows = native_formfield_rows("Person")
    if mismatch == "count":
        rows = []
    elif mismatch == "path":
        rows[0]["path"] = "/formfield[2]"
    else:
        rows[0]["format"][mismatch] = "different"
    cli = SimpleNamespace(run=lambda *args: office_output(*args, payload={"success": True, "data": {"matches": len(rows), "results": rows}}))
    with pytest.raises(OfficeCliFailure, match="unambiguous"):
        synchronize_formtext_defaults(path, cli)
    assert path.read_bytes() == original
    assert not list(tmp_path.glob("formtext-final-*"))


def test_plain_docx_finalization_does_not_add_field_metadata_or_invoke_query(tmp_path):
    path = tmp_path / "plain.docx"
    with ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>Plain</w:t></w:r></w:p></w:body></w:document>')
    before = path.read_bytes()
    cli = SimpleNamespace(run=lambda *args: pytest.fail("plain document needs no formfield query"))
    synchronize_formtext_defaults(path, cli)
    assert path.read_bytes() == before


@pytest.mark.parametrize("shape", ["nested", "header"])
def test_formtext_defaults_refuse_unsupported_structure_before_query(tmp_path, shape):
    path = tmp_path / "final.docx"
    with ZipFile(BytesIO(formtext_package())) as source, ZipFile(path, "w") as result:
        for item in source.infolist():
            data = source.read(item.filename)
            if shape == "nested" and item.filename == "word/document.xml":
                data = data.replace(b'<w:r><w:t>', b'<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:t>')
            result.writestr(item, data)
        if shape == "header":
            result.writestr("word/header1.xml", f'<w:hdr xmlns:w="{W}"><w:p><w:r><w:fldChar w:fldCharType="begin"><w:ffData/></w:fldChar></w:r></w:p></w:hdr>')
    before = path.read_bytes()
    cli = SimpleNamespace(run=lambda *args: pytest.fail("unsupported structure must not be bound by ordinal"))
    with pytest.raises(OfficeCliFailure, match="unambiguous"):
        synchronize_formtext_defaults(path, cli)
    assert path.read_bytes() == before


def test_formtext_defaults_leave_checkbox_and_dropdown_defaults_unchanged(tmp_path):
    from xml.dom import minidom
    path = tmp_path / "final.docx"
    def field(name, kind, current):
        return (f'<w:p><w:r><w:fldChar w:fldCharType="begin"><w:ffData><w:name w:val="{name}"/>'
                f'{kind}</w:ffData></w:fldChar></w:r><w:r><w:instrText> FORM{name.upper()} </w:instrText></w:r>'
                f'<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>{current}</w:t></w:r>'
                '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>')
    extra = field('checkbox', '<w:checkBox><w:default w:val="true"/></w:checkBox>', '☒') + field(
        'dropdown', '<w:ddList><w:default w:val="0"/><w:listEntry w:val="A"/><w:listEntry w:val="B"/></w:ddList>', 'B')
    with ZipFile(BytesIO(formtext_package('Person'))) as source, ZipFile(path, 'w') as result:
        for item in source.infolist():
            data=source.read(item.filename)
            if item.filename=='word/document.xml':
                data=data.replace(b'</w:body>', extra.encode()+b'</w:body>')
            result.writestr(item,data)
    rows=native_formfield_rows('Person')+[
        {'path':'/formfield[2]','type':'formfield','text':'true','format':{'type':'checkbox','name':'checkbox','default':True}},
        {'path':'/formfield[3]','type':'formfield','text':'B','format':{'type':'dropdown','name':'dropdown','default':0}}]
    with ZipFile(path) as archive:
        before=minidom.parseString(archive.read('word/document.xml')).getElementsByTagNameNS(W,'p')
        preserved=[item.toxml() for item in before[1:]]
    cli=SimpleNamespace(run=lambda *args: office_output(*args,payload={'success':True,'data':{'matches':3,'results':rows}}))
    synchronize_formtext_defaults(path,cli)
    with ZipFile(path) as archive:
        after=minidom.parseString(archive.read('word/document.xml')).getElementsByTagNameNS(W,'p')
    assert [item.toxml() for item in after[1:]]==preserved


@pytest.mark.parametrize("wrong_marker", [False, True])
def test_docx_finalize_synchronizes_before_validate_and_hash_without_bypassing_marker_guards(wrong_marker):
    from xml.dom import minidom
    class CacheOnlyNativeCli(RecordingOfficeCli):
        before_sync_sha = None
        def run(self, *args, input_text=None):
            if args[0] == "batch":
                self.calls.append(args)
                path = Path(args[1])
                output = BytesIO()
                with ZipFile(path) as source, ZipFile(output, "w") as target:
                    for item in source.infolist():
                        data = source.read(item.filename)
                        if item.filename == "word/document.xml":
                            data = data.replace((SECOND if wrong_marker else MARKER).encode(), b"Person A")
                        target.writestr(item, data)
                data = output.getvalue()
                path.write_bytes(data)
                self.before_sync_sha = sha256(data).hexdigest()
                return office_output(*args, payload={"success": True})
            if args[0] == "query":
                self.calls.append(args)
                return office_output(*args, payload={"success": True, "data": {"matches": 1, "results": native_formfield_rows(MARKER if wrong_marker else "Person A")}})
            if args[0] == "validate":
                with ZipFile(args[1]) as archive:
                    dom = minidom.parseString(archive.read("word/document.xml"))
                assert dom.getElementsByTagNameNS(W, "default")[0].getAttributeNS(W, "val") == (MARKER if wrong_marker else "Person A")
            return super().run(*args, input_text=input_text)
    cli, files = CacheOnlyNativeCli(), RecordingOpenWebUi(source=formtext_package())
    original = files.source
    response = TestClient(create_app(cli, files, settings())).post("/v1/officecli/documents/apply-batch", headers=HEADERS,
        json={"file_id": "source", "output_name": "final.docx", "anonymizer_finalize": True,
              "expected_source_sha256": sha256(files.source).hexdigest(),
              "commands": [{"command": "set", "path": "/body", "props": {"find": SECOND if wrong_marker else MARKER, "replace": "Person A"}}]})
    if wrong_marker:
        assert response.status_code >= 400 and files.uploaded is None
    else:
        assert response.status_code == 200, response.text
        assert response.json()["result_sha256"] == sha256(files.uploaded_bytes).hexdigest() != cli.before_sync_sha
        assert files.source == original
        assert response.json()["source_bytes_preserved"]


@pytest.mark.parametrize("prop", ["text", "value"])
def test_ordinary_formfield_edit_synchronizes_only_edited_default_before_publish(prop):
    from xml.dom import minidom
    original = formtext_package("Before")
    checkbox = (f'<w:p><w:r><w:fldChar w:fldCharType="begin"><w:ffData><w:name w:val="check"/>'
                '<w:checkBox><w:default/></w:checkBox></w:ffData></w:fldChar></w:r>'
                '<w:r><w:instrText> FORMCHECKBOX </w:instrText></w:r>'
                '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r>'
                '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>').encode()
    source = BytesIO()
    with ZipFile(BytesIO(original)) as package, ZipFile(source, "w") as target:
        for item in package.infolist():
            data = package.read(item.filename)
            if item.filename == "word/document.xml":
                data = data.replace(b'w:fldCharType="begin"', b'w:fldCharType="begin" w:fldLock="true"')
                paragraph = data[data.index(b'<w:p '):data.index(b'</w:p>') + len(b'</w:p>')]
                other = paragraph.replace(b'party', b'untouched').replace(
                    b'Original role', b'Keep default').replace(b'Before', b'Keep current')
                header = paragraph.replace(b'party', b'header').replace(
                    b'Original role', b'Header default').replace(b'Before', b'Header current').replace(
                    b' w14:paraId="12345678"', b'')
                data = data.replace(b'<w:document ', b'<w:document xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" ')
                section = b'<w:sectPr><w:headerReference w:type="default" r:id="rIdHeader"/></w:sectPr>'
                data = data.replace(b'</w:body>', other + checkbox + section + b'</w:body>')
            target.writestr(item, data)
        # A complete, connected HeaderPart is included after the body by native query.
        target.writestr("word/header1.xml", f'<w:hdr xmlns:w="{W}">'.encode() + header + b'</w:hdr>')
        target.writestr("word/_rels/document.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rIdHeader" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/></Relationships>')
        target.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rIdDocument" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        target.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="png" ContentType="image/png"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/></Types>')
    original = source.getvalue()
    commands = [{"command": "set", "path": "/formfield[1]", "props": {prop: "After"}}]
    class CacheOnlyNativeCli(RecordingOfficeCli):
        before_sync_sha = None
        def run(self, *args, input_text=None):
            if args[0] == "batch":
                self.calls.append(args)
                self.inputs.append(input_text)
                assert json.loads(input_text) == commands
                path, output = Path(args[1]), BytesIO()
                with ZipFile(path) as package, ZipFile(output, "w") as target:
                    for item in package.infolist():
                        data = package.read(item.filename)
                        if item.filename == "word/document.xml":
                            data = data.replace(b'<w:t>Before</w:t>', b'<w:t>After</w:t>')
                        target.writestr(item, data)
                path.write_bytes(output.getvalue())
                self.before_sync_sha = sha256(path.read_bytes()).hexdigest()
                return office_output(*args, payload={"success": True})
            if args[0] == "query":
                self.calls.append(args)
                rows = native_formfield_rows("After") + [
                    {"path": "/formfield[2]", "type": "formfield", "text": "Keep current",
                     "format": {"type": "text", "name": "untouched", "default": "Keep default"}},
                    {"path": "/formfield[3]", "type": "formfield", "text": "true",
                     "format": {"type": "checkbox", "name": "check", "default": True}},
                    {"path": "/formfield[4]", "type": "formfield", "text": "Header current",
                     "format": {"type": "text", "name": "header", "default": "Header default"}}]
                return office_output(*args, payload={"success": True, "data": {"matches": 4, "results": rows}})
            if args[0] == "validate":
                with ZipFile(args[1]) as package:
                    dom = minidom.parseString(package.read("word/document.xml"))
                assert [node.getElementsByTagNameNS(W, "default")[0].getAttributeNS(W, "val")
                        for node in dom.getElementsByTagNameNS(W, "textInput")] == ["After", "Keep default"]
            return super().run(*args, input_text=input_text)
    cli, files = CacheOnlyNativeCli(), RecordingOpenWebUi(source=original)
    response = TestClient(create_app(cli, files, settings())).post(
        "/v1/officecli/documents/apply-batch", headers=HEADERS,
        json={"file_id": "source", "output_name": "edited.docx",
              "expected_source_sha256": sha256(original).hexdigest(), "commands": commands})
    assert response.status_code == 200, response.text
    assert files.source == original
    assert response.json()["source_bytes_preserved"]
    assert response.json()["result_sha256"] == sha256(files.uploaded_bytes).hexdigest() != cli.before_sync_sha
    assert [call[0] for call in cli.calls] == ["batch", "query", "validate"]
    with ZipFile(BytesIO(original)) as source, ZipFile(BytesIO(files.uploaded_bytes)) as result:
        before = minidom.parseString(source.read("word/document.xml"))
        after = minidom.parseString(result.read("word/document.xml"))
        assert [node.toxml() for node in before.getElementsByTagNameNS(W, "p")[1:]] == [
            node.toxml() for node in after.getElementsByTagNameNS(W, "p")[1:]]
        assert all(node.parentNode.getAttributeNS(W, "fldLock") == "true" for node in after.getElementsByTagNameNS(W, "ffData")[:2])
        for name in source.namelist():
            if name != "word/document.xml":
                assert result.read(name) == source.read(name)


def test_mixed_structural_batch_keeps_native_behavior_without_rebinding_default_ordinals():
    from xml.dom import minidom
    commands = [{"command": "set", "path": "/formfield[1]", "props": {"text": "7"}},
                {"command": "add", "parent": "/body", "type": "formfield", "index": 0,
                 "props": {"name": "inserted", "text": "New current", "default": "Keep new default"}}]
    class StructuralNativeCli(RecordingOfficeCli):
        def run(self, *args, input_text=None):
            if args[0] == "query":
                pytest.fail("mixed structural batches keep their native behavior without ordinal synchronization")
            if args[0] == "batch":
                self.calls.append(args)
                self.inputs.append(input_text)
                assert json.loads(input_text) == commands
                output = BytesIO()
                with ZipFile(args[1]) as package, ZipFile(output, "w") as target:
                    for item in package.infolist():
                        data = package.read(item.filename)
                        if item.filename == "word/document.xml":
                            data = data.replace(b'<w:t>5</w:t>', b'<w:t>7</w:t>')
                            paragraph = data[data.index(b'<w:p '):data.index(b'</w:p>') + len(b'</w:p>')]
                            inserted = paragraph.replace(b'party', b'inserted').replace(
                                b'Original role', b'Keep new default').replace(b'<w:t>7</w:t>', b'<w:t>New current</w:t>')
                            data = data.replace(b'<w:body>', b'<w:body>' + inserted)
                        target.writestr(item, data)
                Path(args[1]).write_bytes(output.getvalue())
                return office_output(*args, payload={"success": True})
            return super().run(*args, input_text=input_text)
    original = formtext_package("5")
    cli, files = StructuralNativeCli(), RecordingOpenWebUi(source=original)
    response = TestClient(create_app(cli, files, settings())).post(
        "/v1/officecli/documents/apply-batch", headers=HEADERS,
        json={"file_id": "source", "output_name": "mixed.docx", "commands": commands})
    assert response.status_code == 200, response.text
    assert files.source == original
    assert [call[0] for call in cli.calls] == ["batch", "validate"]
    with ZipFile(BytesIO(files.uploaded_bytes)) as package:
        dom = minidom.parseString(package.read("word/document.xml"))
    assert [node.firstChild.data for node in dom.getElementsByTagNameNS(W, "t")] == ["New current", "7"]
    assert [node.getAttributeNS(W, "val") for node in dom.getElementsByTagNameNS(W, "default")] == [
        "Keep new default", "Original role"]

LOCK = {"command": "raw-set", "part": "/document",
        "xpath": "/w:document/w:body//w:fldChar[w:ffData]",
        "action": "setattr", "xml": "w:fldLock=true"}


@pytest.mark.parametrize("changed", [
    {"xml": "w:dirty=true"}, {"xml": "w:fldLock=false"}, {"xml": "w:fldLock=1"},
    {"part": "/header1"}, {"xpath": "/w:document//w:fldChar"},
    {"action": "replace"}, {"extra": "forbidden"},
])
def test_finalization_lock_cannot_expand_xml_authority(changed):
    cli, files = RecordingOfficeCli(), RecordingOpenWebUi(source=formtext_package())
    response = TestClient(create_app(cli, files, settings())).post(
        "/v1/officecli/documents/apply-batch", headers=HEADERS,
        json={"file_id": "source", "output_name": "final.docx", "anonymizer_finalize": True,
              "expected_source_sha256": sha256(files.source).hexdigest(), "commands": [{**LOCK, **changed}]})
    assert response.status_code >= 400 and files.uploaded is None
    assert cli.calls == []


@pytest.mark.parametrize("commands", [
    [LOCK, {"command": "set", "path": "/body", "props": {"find": MARKER, "replace": "Person A"}}],
    [LOCK, LOCK],
])
def test_finalization_lock_must_be_the_only_metadata_operation_and_last(commands):
    cli, files = RecordingOfficeCli(), RecordingOpenWebUi(source=formtext_package())
    response = TestClient(create_app(cli, files, settings())).post(
        "/v1/officecli/documents/apply-batch", headers=HEADERS,
        json={"file_id": "source", "output_name": "final.docx", "anonymizer_finalize": True,
              "expected_source_sha256": sha256(files.source).hexdigest(), "commands": commands})
    assert response.status_code >= 400 and files.uploaded is None and cli.calls == []


@pytest.mark.parametrize("kind,extension", [("spreadsheets", "xlsx"), ("presentations", "pptx")])
def test_formtext_lock_is_not_foreign_format_authority(kind, extension):
    cli, files = RecordingOfficeCli(), RecordingOpenWebUi()
    response = TestClient(create_app(cli, files, settings())).post(
        f"/v1/officecli/{kind}/apply-batch", headers=HEADERS,
        json={"file_id": "source", "output_name": "final." + extension, "anonymizer_finalize": True,
              "expected_source_sha256": sha256(files.source).hexdigest(), "commands": [LOCK]})
    assert response.status_code >= 400 and files.uploaded is None and cli.calls == []


def locked_formtext_source(count=1, value=MARKER):
    page = ('<w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r>'
            '<w:r><w:instrText> PAGE </w:instrText></w:r>'
            '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>7</w:t></w:r>'
            '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>')
    output = BytesIO()
    with ZipFile(BytesIO(formtext_package(value))) as source, ZipFile(output, "w") as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename == "word/document.xml":
                text = data.decode()
                field = text[text.index('<w:p '):text.index('</w:p>') + len('</w:p>')]
                data = text.replace(field, field * count).replace('</w:body>', page + '</w:body>').encode()
            target.writestr(item, data)
        target.writestr("word/footer1.xml", f'<w:ftr xmlns:w="{W}">{page}</w:ftr>')
    return output.getvalue()


@pytest.mark.parametrize("count,mutation", [
    (1, None), (3, None), (1, "missing_lock"), (3, "partial_lock"),
    (1, "default"), (1, "name"), (1, "cached"), (1, "PAGE"), (1, "footer"),
])
def test_locked_finalization_checks_actual_fields_cache_and_metadata_before_publish(count, mutation):
    from xml.dom import minidom
    class LockingNativeCli(RecordingOfficeCli):
        def run(self, *args, input_text=None):
            if args[0] == "query":
                pytest.fail("locked native path must preserve defaults without synchronization/query")
            if args[0] == "batch":
                self.calls.append(args)
                self.inputs.append(input_text)
                commands = json.loads(input_text)
                assert commands[-1] == LOCK and len(commands) == 2
                path, output = Path(args[1]), BytesIO()
                with ZipFile(path) as source, ZipFile(output, "w") as target:
                    for item in source.infolist():
                        data = source.read(item.filename)
                        if item.filename == "word/document.xml":
                            data = data.replace(MARKER.encode(), b"Person A")
                            if mutation != "missing_lock":
                                data = data.replace(b'w:fldCharType="begin"><w:ffData>',
                                    b'w:fldCharType="begin" w:fldLock="true"><w:ffData>',
                                    1 if mutation == "partial_lock" else -1)
                            if mutation == "default":
                                data = data.replace(b"Original role", b"Overwritten default")
                            elif mutation == "name":
                                data = data.replace(b'w:val="party"', b'w:val="foreign"')
                            elif mutation == "cached":
                                data = data.replace(b"Person A", b"Wrong participant")
                            elif mutation == "PAGE":
                                data = data.replace(b'<w:t>7</w:t>', b'<w:t>8</w:t>')
                        elif item.filename == "word/footer1.xml" and mutation == "footer":
                            data = data.replace(b'<w:t>7</w:t>', b'<w:t>8</w:t>')
                        target.writestr(item, data)
                path.write_bytes(output.getvalue())
                return office_output(*args, payload={"success": True})
            return super().run(*args, input_text=input_text)
    cli, files = LockingNativeCli(), RecordingOpenWebUi(source=locked_formtext_source(count))
    original = files.source
    response = TestClient(create_app(cli, files, settings())).post(
        "/v1/officecli/documents/apply-batch", headers=HEADERS,
        json={"file_id": "source", "output_name": "locked-final.docx", "anonymizer_finalize": True,
              "expected_source_sha256": sha256(original).hexdigest(), "commands": [
                  {"command": "set", "path": "/body", "props": {"find": MARKER, "replace": "Person A"}}, LOCK]})
    assert files.source == original
    if mutation:
        assert response.status_code >= 400 and files.uploaded is None
        return
    assert response.status_code == 200, response.text
    assert response.json()["source_bytes_preserved"]
    with ZipFile(BytesIO(files.uploaded_bytes)) as result, ZipFile(BytesIO(original)) as source:
        document = minidom.parseString(result.read("word/document.xml"))
        fields = document.getElementsByTagNameNS(W, "ffData")
        assert len(fields) == count
        assert all(field.parentNode.getAttributeNS(W, "fldLock") == "true" for field in fields)
        assert all(item.getAttributeNS(W, "val") == "Original role"
                   for item in document.getElementsByTagNameNS(W, "default"))
        assert result.read("word/footer1.xml") == source.read("word/footer1.xml")
    assert not any(call[0] == "query" for call in cli.calls)


def cached_replacement(path='/w:document/w:body/w:p[1]/w:r[4]/w:t', value='Person & Company'):
    return {'command': 'raw-set', 'part': '/document', 'xpath': path, 'action': 'replace',
            'xml': f'<w:t xmlns:w="{W}" xml:space="preserve">{escape(value)}</w:t>'}


@pytest.mark.parametrize('target', [
    '/w:document/w:body/w:p[3]/w:r[4]/w:t',  # Actual PAGE result, not FORMTEXT.
    '/w:document/w:body/w:p[1]/w:r[2]/w:t',  # No cached text at this actual path.
])
def test_cached_raw_draft_refuses_noncache_source_before_cli(target):
    cli, files = RecordingOfficeCli(), RecordingOpenWebUi(source=locked_formtext_source(2))
    response = TestClient(create_app(cli, files, settings())).post(
        '/v1/officecli/documents/apply-batch', headers=HEADERS,
        json={'file_id': 'source', 'output_name': 'masked.docx',
              'expected_source_sha256': sha256(files.source).hexdigest(),
              'commands': [cached_replacement(target)]})
    assert response.status_code >= 400 and cli.calls == [] and files.uploaded is None


@pytest.mark.parametrize('mutation', [None, 'default', 'PAGE', 'style', 'other_part', 'wrong_cache'])
def test_cached_raw_draft_checks_real_zip_and_preserves_unrequested_content(mutation):
    from xml.etree import ElementTree as ET
    word = '{' + W + '}'
    class NativeRawSet(RecordingOfficeCli):
        def run(self, *args, input_text=None):
            if args[0] == 'batch':
                self.calls.append(args)
                self.inputs.append(input_text)
                output, path = BytesIO(), Path(args[1])
                with ZipFile(path) as source, ZipFile(output, 'w') as target:
                    for item in source.infolist():
                        data = source.read(item.filename)
                        if item.filename == 'word/document.xml':
                            from xml.dom import minidom
                            doc = minidom.parseString(data)
                            originals = list(doc.getElementsByTagNameNS(W, 't'))
                            for index, command in enumerate(json.loads(input_text)):
                                assert command['xpath'] == f'/w:document/w:body/w:p[{index + 1}]/w:r[4]/w:t'
                                node = originals[index]
                                replacement = doc.importNode(minidom.parseString(command['xml']).documentElement, deep=True)
                                node.parentNode.replaceChild(replacement, node)
                            if mutation == 'default':
                                doc.getElementsByTagNameNS(W, 'default')[0].setAttributeNS(W, 'w:val', 'changed')
                            elif mutation == 'PAGE':
                                doc.getElementsByTagNameNS(W, 't')[2].firstChild.data = '8'
                            elif mutation == 'style':
                                doc.getElementsByTagNameNS(W, 'p')[0].setAttributeNS(W, 'w:rsidR', 'changed')
                            elif mutation == 'wrong_cache':
                                doc.getElementsByTagNameNS(W, 't')[1].appendChild(doc.createTextNode('foreign'))
                            data = doc.toxml(encoding='utf-8')
                        elif item.filename == 'word/footer1.xml' and mutation == 'other_part':
                            data = data.replace(b'>7<', b'>8<')
                        target.writestr(item, data)
                path.write_bytes(output.getvalue())
                return office_output(*args, payload={'success': True})
            return super().run(*args, input_text=input_text)
    cli, files = NativeRawSet(), RecordingOpenWebUi(source=locked_formtext_source(2))
    original = files.source
    commands = [cached_replacement(), cached_replacement(
        '/w:document/w:body/w:p[2]/w:r[4]/w:t', '')]
    response = TestClient(create_app(cli, files, settings())).post(
        '/v1/officecli/documents/apply-batch', headers=HEADERS,
        json={'file_id': 'source', 'output_name': 'masked.docx',
              'expected_source_sha256': sha256(original).hexdigest(), 'commands': commands})
    assert files.source == original
    if mutation:
        assert response.status_code >= 400 and files.uploaded is None
    else:
        assert response.status_code == 200, response.text
        assert response.json()["cached_text_only"] is True
        with ZipFile(BytesIO(files.uploaded_bytes)) as result:
            doc = ET.fromstring(result.read('word/document.xml'))
            assert next(doc.iter(word + 'default')).get(word + 'val') == 'Original role'
            assert 'Person & Company' in ''.join(doc.itertext())
            assert MARKER not in ''.join(doc.itertext())


@pytest.mark.parametrize('change', [
    {'part': '/header1'}, {'action': 'setattr'}, {'xpath': '//w:t'},
    {'xml': '<!DOCTYPE t [<!ENTITY x "data">]><w:t xmlns:w="' + W + '" xml:space="preserve">&x;</w:t>'},
    {'xml': '<w:t xmlns:w="' + W + '" xml:space="preserve" w:other="x">text</w:t>'},
    {'xml': '<w:t xmlns:w="' + W + '" xml:space="preserve"><w:r/></w:t>'},
    {'xml': '<w:t xmlns:w="' + W + '">text</w:t>'},
    {'extra': 'not the cache-only shape'},
])
def test_foreign_raw_shapes_do_not_enter_cache_only_contract(change):
    from officecli_openapi_proof.docx_text import is_cached_text_replacement
    assert not is_cached_text_replacement(cached_replacement() | change)


def test_other_generic_raw_set_still_uses_the_native_api():
    cli, files = RecordingOfficeCli(), RecordingOpenWebUi()
    command = {'command': 'raw-set', 'part': '/document', 'xpath': '//w:p',
               'action': 'replace', 'xml': '<w:p/>'}
    response = TestClient(create_app(cli, files, settings())).post(
        '/v1/officecli/documents/apply-batch', headers=HEADERS,
        json={'file_id': 'source', 'output_name': 'ordinary.docx', 'commands': [command]})
    assert response.status_code == 200, response.text
    assert json.loads(cli.inputs[0]) == [command]


def cached_table_source(ambiguous=False):
    from xml.dom import minidom
    output = BytesIO()
    with ZipFile(BytesIO(locked_formtext_source(1))) as source, ZipFile(output, 'w') as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename == 'word/document.xml':
                document = minidom.parseString(data)
                paragraph = document.getElementsByTagNameNS(W, 'p')[0]
                table, row, cell = [document.createElementNS(W, 'w:' + name) for name in ('tbl', 'tr', 'tc')]
                paragraph.parentNode.insertBefore(table, paragraph)
                table.appendChild(row); row.appendChild(cell); cell.appendChild(paragraph)
                if ambiguous:
                    cell.appendChild(paragraph.cloneNode(deep=True))
                data = document.toxml(encoding='utf-8')
            target.writestr(item, data)
    return output.getvalue()


def test_cached_unique_omissions_and_alias_duplicates_share_the_live_node():
    from xml.dom import minidom
    canonical = '/w:document/w:body/w:tbl[1]/w:tr[1]/w:tc[1]/w:p[1]/w:r[4]/w:t'
    omitted = '/w:document/w:body/w:tbl/w:tr/w:tc/w:p/w:r[4]/w:t'
    class ActualBatchBytes(RecordingOfficeCli):
        def run(self, *args, input_text=None):
            if args[0] == 'batch':
                self.calls.append(args)
                commands = json.loads(input_text)
                assert [item['xpath'] for item in commands] == [canonical, omitted]
                output, path = BytesIO(), Path(args[1])
                with ZipFile(path) as source, ZipFile(output, 'w') as target:
                    for item in source.infolist():
                        data = source.read(item.filename)
                        if item.filename == 'word/document.xml':
                            doc = minidom.parseString(data)
                            for command in commands:
                                node = doc.getElementsByTagNameNS(W, 't')[0]
                                node.parentNode.replaceChild(doc.importNode(minidom.parseString(command['xml']).documentElement, deep=True), node)
                            data = doc.toxml(encoding='utf-8')
                        target.writestr(item, data)
                path.write_bytes(output.getvalue())
                return office_output(*args, payload={'success': True})
            return super().run(*args, input_text=input_text)
    cli, files = ActualBatchBytes(), RecordingOpenWebUi(source=cached_table_source())
    response = TestClient(create_app(cli, files, settings())).post('/v1/officecli/documents/apply-batch',
        headers=HEADERS, json={'file_id': 'source', 'output_name': 'masked.docx',
            'expected_source_sha256': sha256(files.source).hexdigest(),
            'commands': [cached_replacement(canonical, 'first'), cached_replacement(omitted, 'last')]})
    assert response.status_code == 200, response.text
    with ZipFile(BytesIO(files.uploaded_bytes)) as archive:
        doc = minidom.parseString(archive.read('word/document.xml'))
    assert doc.getElementsByTagNameNS(W, 't')[0].firstChild.data == 'last'
    assert doc.getElementsByTagNameNS(W, 'default')[0].getAttributeNS(W, 'val') == 'Original role'
    assert doc.getElementsByTagNameNS(W, 't')[1].firstChild.data == '7'  # PAGE stays unchanged.


def test_cached_ambiguous_omission_is_refused_before_native_batch():
    cli, files = RecordingOfficeCli(), RecordingOpenWebUi(source=cached_table_source(ambiguous=True))
    response = TestClient(create_app(cli, files, settings())).post('/v1/officecli/documents/apply-batch',
        headers=HEADERS, json={'file_id': 'source', 'output_name': 'masked.docx',
            'expected_source_sha256': sha256(files.source).hexdigest(),
            'commands': [cached_replacement('/w:document/w:body/w:tbl[1]/w:tr/w:tc/w:p/w:r[4]/w:t')]})
    assert response.status_code >= 400 and cli.calls == [] and files.uploaded is None


@pytest.mark.parametrize('change', [
    {'part': '/header1'},
    {'xml': '<w:t xmlns:w="urn:foreign" xml:space="preserve">text</w:t>'},
    {'xpath': '/w:document/w:body/w:tbl/w:tr/w:tc/w:tbl/w:tr/w:tc/w:p/w:r/w:t'},
])
def test_cached_omission_keeps_namespace_part_and_simple_grammar_boundaries(change, tmp_path):
    from officecli_openapi_proof.docx_text import is_cached_text_replacement, require_cached_text_replacements
    from officecli_openapi_proof.officecli import OfficeCliFailure
    command = cached_replacement('/w:document/w:body/w:tbl/w:tr/w:tc/w:p/w:r[4]/w:t') | change
    source = tmp_path / 'source.docx'; source.write_bytes(cached_table_source())
    assert not is_cached_text_replacement(command)
    with pytest.raises(OfficeCliFailure):
        require_cached_text_replacements(source, [command])



@pytest.mark.parametrize('mutation', [None, 'contradiction', 'known_bit', 'unknown_bit', 'unknown_attr', 'partial', 'invalid'])
def test_cached_tablelook_native_representation_preserves_style_meaning(mutation, tmp_path):
    from xml.dom import minidom
    from officecli_openapi_proof.docx_text import require_cached_text_replacements
    from officecli_openapi_proof.officecli import OfficeCliFailure
    bits = {'firstRow': '1', 'lastRow': '0', 'firstColumn': '1',
            'lastColumn': '0', 'noHBand': '0', 'noVBand': '1'}
    def package(data, native):
        output = BytesIO()
        with ZipFile(BytesIO(data)) as source, ZipFile(output, 'w') as target:
            for item in source.infolist():
                raw = source.read(item.filename)
                if item.filename == 'word/document.xml':
                    doc = minidom.parseString(raw)
                    table = doc.getElementsByTagNameNS(W, 'tbl')[0]
                    props = doc.createElementNS(W, 'w:tblPr')
                    table.insertBefore(props, table.firstChild)
                    look = doc.createElementNS(W, 'w:tblLook'); props.appendChild(look)
                    look.setAttributeNS(W, 'w:val', '84a0' if native else ('bad' if mutation == 'invalid' else '84A0'))
                    look.setAttributeNS('http://www.w3.org/2000/xmlns/', 'xmlns:meta', 'urn:preserved-custom')
                    look.setAttributeNS('urn:preserved-custom', 'meta:stamp', 'changed' if native and mutation == 'unknown_attr' else 'unchanged')
                    if not native:
                        for name, value in bits.items():
                            if mutation == 'partial' and name != 'firstRow':
                                continue
                            look.setAttributeNS(W, 'w:' + name, '0' if mutation == 'contradiction' and name == 'firstRow' else value)
                    else:
                        if mutation == 'known_bit': look.setAttributeNS(W, 'w:val', '80a0')
                        if mutation == 'unknown_bit': look.setAttributeNS(W, 'w:val', '04a0')
                        text = doc.getElementsByTagNameNS(W, 't')[0]
                        text.firstChild.data = 'completed cache'
                        text.setAttributeNS('http://www.w3.org/XML/1998/namespace', 'xml:space', 'preserve')
                    raw = doc.toxml(encoding='utf-8')
                target.writestr(item, raw)
        return output.getvalue()
    original = cached_table_source()
    before, after = tmp_path / 'source.docx', tmp_path / 'result.docx'
    before.write_bytes(package(original, False)); after.write_bytes(package(original, True))
    commands = [cached_replacement('/w:document/w:body/w:tbl/w:tr/w:tc/w:p/w:r[4]/w:t', 'completed cache')]
    if mutation == 'contradiction':
        with pytest.raises(OfficeCliFailure):
            require_cached_text_replacements(before, commands)  # Before any CLI effect.
    elif mutation:
        with pytest.raises(OfficeCliFailure):
            require_cached_text_replacements(before, commands, after)
    else:
        require_cached_text_replacements(before, commands, after)
