"""Offline artifact qualification using the installed CLI and actual finalize API.

Run in the declared Office image with the shared marker module mounted at /app.
Only the public caller-authorized File transport is doubled with real temporary
files. This proves API/snapshot/grammar/native artifact behavior, not portal ACL
or a real model's tool selection; those need the portal acceptance route.
"""

from hashlib import sha256
from copy import deepcopy
from argparse import ArgumentParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from xml.etree import ElementTree
from zipfile import ZipFile

from fastapi.testclient import TestClient

import anonymizer_context
from officecli_openapi_proof.app import create_app
from officecli_openapi_proof.config import load_settings
from officecli_openapi_proof.officecli import SubprocessOfficeCliExecutor


class OwnedFiles:
    def __init__(self):
        self.sources = {}
        self.publications = []

    def verify_session(self, authorization):
        assert authorization == "Bearer synthetic-qualification"

    def download(self, file_id, authorization, destination):
        self.verify_session(authorization)
        destination.write_bytes(self.sources[file_id])

    def upload(self, source, output_name, authorization, content_type=None):
        self.verify_session(authorization)
        file_id = str(uuid4())
        self.sources[file_id] = source.read_bytes()
        return {"id": file_id, "filename": output_name}

    def attach(self, chat_id, message_id, native_file, authorization, *args):
        self.verify_session(authorization)
        assert chat_id == "synthetic-chat" and message_id == "synthetic-answer"
        assert native_file["id"] in self.sources
        self.publications.append(native_file["id"])

    def delete(self, file_id, authorization):
        self.verify_session(authorization)
        self.sources.pop(file_id)


def xml_text(raw, path):
    path.write_bytes(raw)
    with ZipFile(path) as archive:
        return "".join("".join(ElementTree.fromstring(archive.read(name)).itertext())
                       for name in archive.namelist() if name.endswith(".xml"))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts-dir", type=Path, help="Retain the six synthetic masked/final Office files for product inspection.")
    options = parser.parse_args()
    if options.artifacts_dir is not None:
        options.artifacts_dir.mkdir(parents=True, exist_ok=True)
    assert Path(anonymizer_context.__file__).resolve() == Path("/app/anonymizer_context.py")
    marker = "[[PER:B:AAAAAAAAAAAAA]]"
    second = "[[PER:C:BBBBBBBBBBBBB]]"
    assert anonymizer_context.MARKER.fullmatch(marker)
    original = "Иван Петров"
    other = "Пётр Сидоров"
    files = OwnedFiles()
    cli = SubprocessOfficeCliExecutor(load_settings())
    client = TestClient(create_app(cli, files, load_settings()))
    headers = {"Authorization": "Bearer synthetic-qualification", "X-OpenWebUI-Chat-Id": "synthetic-chat",
               "X-OpenWebUI-Message-Id": "synthetic-answer"}
    rows = []
    with TemporaryDirectory(prefix="goal623-finalize-qualification-") as directory:
        workspace = Path(directory)
        for format, kind in (("docx", "documents"), ("xlsx", "spreadsheets"), ("pptx", "presentations")):
            source = workspace / ("masked." + format)
            cli.run("create", str(source), "--json")
            if format == "docx":
                draft = [{"command": "add", "parent": "/body", "type": "paragraph",
                          "props": {"text": marker, "bold": "true"}},
                         {"command": "add", "parent": "/body", "type": "paragraph", "props": {"text": second}}]
                final = [{"command": "set", "path": "/body", "props": {"find": marker, "replace": original}},
                         {"command": "set", "path": "/body", "props": {"find": second, "replace": other}}]
            elif format == "xlsx":
                draft = [{"command": "set", "path": "/Sheet1/A1", "props": {"value": marker, "type": "string"}},
                         {"command": "set", "path": "/Sheet1/B1", "props": {"value": second, "type": "string"}},
                         {"command": "set", "path": "/Sheet1/C1", "props": {"value": "CONTROL-42"}}]
                final = [{"command": "set", "path": "/Sheet1/A1", "props": {"value": original, "type": "string"}, "expected_masked_value": marker},
                         {"command": "set", "path": "/Sheet1/B1", "props": {"value": other, "type": "string"}, "expected_masked_value": second}]
            else:
                draft = [{"command": "add", "parent": "/", "type": "slide"},
                         {"command": "add", "parent": "/slide[1]", "type": "shape",
                          "props": {"text": marker, "x": "1cm", "y": "1cm", "width": "20cm", "height": "3cm"}}]
                draft.append({"command": "add", "parent": "/slide[1]", "type": "shape",
                              "props": {"text": second, "x": "1cm", "y": "5cm", "width": "20cm", "height": "3cm"}})
                final = None
            cli.run("batch", str(source), "--stop-on-error", "--json", input_text=json.dumps(draft))
            if final is None:
                actual_runs = json.loads(cli.run("query", str(source), "run", "--json").text)["data"]["results"]
                path = next(item["path"] for item in actual_runs if item.get("text") == marker)
                other_path = next(item["path"] for item in actual_runs if item.get("text") == second)
                final = [{"command": "set", "path": path, "props": {"text": original}, "expected_masked_value": marker},
                         {"command": "set", "path": other_path, "props": {"text": other}, "expected_masked_value": second}]
            source_id = str(uuid4())
            files.sources[source_id] = source.read_bytes()
            source_hash = sha256(files.sources[source_id]).hexdigest()
            request = {"file_id": source_id, "output_name": "final." + format, "commands": final,
                       "anonymizer_finalize": True, "expected_source_sha256": source_hash}
            before = len(files.publications)
            refused = client.post(f"/v1/officecli/{kind}/apply-batch", headers=headers,
                                  json={**request, "expected_source_sha256": "0" * 64})
            assert refused.status_code >= 400 and len(files.publications) == before
            if format != "docx":
                swapped = deepcopy(request)
                swapped["commands"][0]["expected_masked_value"] = second
                swapped["commands"][0]["props"]["value" if format == "xlsx" else "text"] = other
                refused = client.post(f"/v1/officecli/{kind}/apply-batch", headers=headers, json=swapped)
                assert refused.status_code >= 400 and len(files.publications) == before
            response = client.post(f"/v1/officecli/{kind}/apply-batch", headers=headers, json=request)
            assert response.status_code == 200, response.text
            receipt = response.json()
            result_id = receipt["result_file_id"]
            assert result_id != source_id and receipt["result_file"]["id"] == result_id
            assert receipt["source_sha256"] == source_hash and receipt["source_bytes_preserved"]
            assert sha256(files.sources[source_id]).hexdigest() == source_hash
            actual = xml_text(files.sources[result_id], workspace / ("checked." + format))
            assert original in actual and other in actual and not anonymizer_context.MARKER_LIKE.search(actual)
            if format == "xlsx":
                assert "CONTROL-42" in actual
            if options.artifacts_dir is not None:
                (options.artifacts_dir / ("masked." + format)).write_bytes(files.sources[source_id])
                (options.artifacts_dir / ("final." + format)).write_bytes(files.sources[result_id])
            rows.append({"format": format, "privacy_finalize_api": "PASS", "source_snapshot": "PASS",
                         "native_file_copy": "PASS", "local_xml_text": "PASS",
                         "two_participants": "PASS", "swapped_target_refused": "PASS" if format != "docx" else "gateway_identity_owner"})
    print(json.dumps({"marker_owner": anonymizer_context.__file__, "formats": rows,
        "synthetic_artifacts_dir": str(options.artifacts_dir) if options.artifacts_dir is not None else None}, ensure_ascii=False))


if __name__ == "__main__":
    main()
