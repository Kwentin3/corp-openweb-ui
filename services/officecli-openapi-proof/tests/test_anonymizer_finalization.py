"""Snapshot and text checks at the existing authorized Office API boundary."""

from hashlib import sha256
from types import SimpleNamespace
from zipfile import ZipFile
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest

from officecli_openapi_proof.app import create_app, _check_finalized_copy, _check_finalization_source, _native_batch_commands
from officecli_openapi_proof.officecli import OfficeCliFailure
from test_guidance_routes import RecordingOfficeCli, RecordingOpenWebUi, settings, office_output

# The optional privacy deployment mounts this same stdlib-only contract at /app.
# Tests use its repository source, never a second marker grammar.
sys.path.insert(0, str(Path(__file__).parents[3] / "deploy/litellm-anonymizer"))


HEADERS = {"Authorization": "Bearer synthetic", "X-OpenWebUI-Chat-Id": "chat",
           "X-OpenWebUI-Message-Id": "message"}
MARKER = "[[PER:J:AAAAAAAAAAAAA]]"
SECOND = "[[PER:B:BBBBBBBBBBBBB]]"


@pytest.mark.parametrize("format,path,key", [
    ("xlsx", "/Sheet1/A1", "value"),
    ("pptx", "/slide[1]/shape[1]/p[1]/r[1]", "text"),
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
