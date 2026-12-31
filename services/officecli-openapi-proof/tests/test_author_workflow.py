"""Expose the upstream lazy skill workflow without executing arbitrary CLI input."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from threading import BoundedSemaphore, Event, Lock

import pytest
from PIL import Image
from fastapi.testclient import TestClient

from officecli_openapi_proof.app import create_app
from test_guidance_routes import RecordingOfficeCli, RecordingOpenWebUi, office_output, settings


HEADERS = {"Authorization": "Bearer session"}


@pytest.mark.parametrize("payload,args", [
    ({}, ("load_skill",)),
    ({"skill": "word-form"}, ("load_skill", "word-form")),
    ({"skill": "financial-model"}, ("load_skill", "financial-model")),
    ({"skill": "morph-ppt", "path": "reference/INDEX.md"},
     ("load_skill", "morph-ppt", "--path", "reference/INDEX.md")),
])
def test_catalog_specialized_guide_and_reference_are_official(payload, args):
    cli = RecordingOfficeCli()
    files = RecordingOpenWebUi()
    response = TestClient(create_app(cli, files, settings())).post(
        "/v1/officecli/skills/load", headers=HEADERS, json=payload)
    assert response.status_code == 200
    assert response.json()["content"] == "official " + " ".join(args) + " output"
    assert cli.calls == [args]
    assert files.calls == []


@pytest.mark.parametrize("payload", [
    {"skill": "--help"}, {"skill": "word\n--path /etc/passwd"},
    {"skill": "word", "path": "../SKILL.md"},
    {"skill": "word", "path": "/etc/passwd"},
    {"skill": "word", "path": "reference/../SKILL.md"},
    {"skill": "word", "path": "reference\\SKILL.md"},
    {"path": "reference/INDEX.md"},
])
def test_invalid_skill_access_never_reaches_cli(payload):
    cli = RecordingOfficeCli()
    response = TestClient(create_app(cli, RecordingOpenWebUi(), settings())).post(
        "/v1/officecli/skills/load", headers=HEADERS, json=payload)
    assert response.status_code == 422
    assert cli.calls == []


@pytest.mark.parametrize("topic,args", [
    ("help", ("help",)), ("xlsx /", ("help", "xlsx", "/")),
    ("raw-set", ("raw-set", "--help")), ("load_skill", ("load_skill", "--help")),
    ("xlsx set /", ("help", "xlsx", "set", "/")),
    ("future-command", ("help", "future-command")),
])
def test_root_and_fallback_help_are_discoverable(topic, args):
    cli = RecordingOfficeCli()
    response = TestClient(create_app(cli, RecordingOpenWebUi(), settings())).post(
        "/v1/officecli/help", headers=HEADERS, json={"topic": topic})
    assert response.status_code == 200
    assert cli.calls == [args]


@pytest.mark.parametrize("kind", ["documents", "spreadsheets", "presentations"])
@pytest.mark.parametrize("payload,args", [
    ({"command": "view", "mode": "issues"}, ("view", "issues", "--json")),
    ({"command": "view", "mode": "stats"}, ("view", "stats", "--json")),
    ({"command": "validate"}, ("validate", "--json")),
])
def test_authors_readonly_delivery_checks_do_not_publish(kind, payload, args):
    cli = RecordingOfficeCli()
    files = RecordingOpenWebUi()
    response = TestClient(create_app(cli, files, settings())).post(
        f"/v1/officecli/{kind}/inspect",
        headers={**HEADERS, "X-OpenWebUI-Chat-Id": "chat", "X-OpenWebUI-Message-Id": "message"},
        json={"file_id": "final-result", "command_payload": payload})
    assert response.status_code == 200
    assert response.json()["file_id"] == "final-result"
    assert response.json()["officecli_result"]["data"]["operation"] == args[0]
    assert cli.calls[0][0] == args[0]
    assert cli.calls[0][2:] == args[1:]
    assert files.calls == [("download", "final-result")]


def test_screenshot_returns_native_image_without_publishing_another_document():
    class ScreenshotCli(RecordingOfficeCli):
        def run(self, *args, input_text=None):
            if args[0] == "view":
                assert args[2] == "screenshot"
                assert args[-2:] == ("--page", "2")
                Image.new("RGB", (16, 16), "blue").save(Path(args[4]))
            return super().run(*args, input_text=input_text)

    files = RecordingOpenWebUi()
    response = TestClient(create_app(ScreenshotCli(), files, settings())).post(
        "/v1/officecli/render", headers=HEADERS,
        json={"file_id": "result-id", "format": "pptx", "page": 2})
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    with Image.open(BytesIO(response.content)) as image:
        assert image.getpixel((0, 0)) == (0, 0, 255)
    assert files.calls == [("download", "result-id")]


@pytest.mark.parametrize("expired", [False, True], ids=["waits-for-render", "slot-timeout"])
def test_concurrent_screenshots_share_one_render_slot(monkeypatch, expired):
    first_started, waiting, release = Event(), Event(), Event()
    rendering = Lock()
    slot_timeout = 1 if expired else 5

    class ObservedSlot(BoundedSemaphore):
        def acquire(self, blocking=True, timeout=None):
            if first_started.is_set() and not release.is_set():
                waiting.set()
                assert blocking and timeout == slot_timeout
            return super().acquire(blocking=blocking, timeout=timeout)

    class ScreenshotCli(RecordingOfficeCli):
        def run(self, *args, input_text=None):
            assert rendering.acquire(blocking=False), "two screenshots reached the renderer together"
            try:
                output = super().run(*args, input_text=input_text)
                if len(self.calls) == 1:
                    first_started.set()
                    assert release.wait(8)
                Image.new("RGB", (16, 16), "blue").save(Path(args[4]))
                return output
            finally:
                rendering.release()

    monkeypatch.setattr("officecli_openapi_proof.app.BoundedSemaphore", ObservedSlot)
    cli, files = ScreenshotCli(), RecordingOpenWebUi()
    client = TestClient(create_app(cli, files, replace(settings(), timeout_seconds=slot_timeout)))

    def render(file_id):
        return client.post("/v1/officecli/render", headers=HEADERS,
                           json={"file_id": file_id, "format": "docx"})

    with ThreadPoolExecutor(max_workers=2) as threads:
        first = threads.submit(render, "first")
        try:
            assert first_started.wait(5)
            second = threads.submit(render, "second")
            assert waiting.wait(5)
            if expired:
                response = second.result(timeout=5)
                assert response.status_code == 409
                assert response.json() == {"detail": "A screenshot is already running; retry after it finishes"}
            else:
                assert not second.done()
            assert files.calls == [("download", "first")]
            assert len(cli.calls) == 1
        finally:
            release.set()
        assert first.result(timeout=5).status_code == 200
        assert (render("after-timeout") if expired else second.result(timeout=5)).status_code == 200

    assert files.calls == [("download", "first"), ("download", "after-timeout" if expired else "second")]
    assert len(cli.calls) == 2


def test_missing_screenshot_is_not_a_success_and_releases_the_slot():
    files = RecordingOpenWebUi()
    client = TestClient(create_app(RecordingOfficeCli(), files, settings()))
    for _ in range(2):
        response = client.post("/v1/officecli/render", headers=HEADERS,
            json={"file_id": "result-id", "format": "docx"})
        assert response.status_code == 502
        assert "not visually verified" in response.json()["detail"]
    assert files.calls == [("download", "result-id")] * 2


@pytest.mark.parametrize("kind", ["docx", "pptx"])
def test_contact_sheet_uses_native_grid_without_single_page_filter_or_publication(kind):
    class GridCli(RecordingOfficeCli):
        def run(self, *args, input_text=None):
            if args[0] == "view":
                assert args[-2:] == ("--grid", "2")
                assert "--page" not in args
                Image.new("RGB", (32, 16), "blue").save(Path(args[4]))
            return super().run(*args, input_text=input_text)

    files = RecordingOpenWebUi()
    response = TestClient(create_app(GridCli(), files, settings())).post(
        "/v1/officecli/render", headers=HEADERS,
        json={"file_id": "result-id", "format": kind, "grid": 2})
    assert response.status_code == 200
    with Image.open(BytesIO(response.content)) as image:
        assert image.size == (32, 16)
    assert files.calls == [("download", "result-id")]


@pytest.mark.parametrize("extra", [{"format": "xlsx"}, {"page": 2}, {"range": "/body/tbl[1]"}, {"grid": 0}, {"grid": 7}])
def test_grid_rejects_unsupported_or_ambiguous_scope_before_file_access(extra):
    files, cli = RecordingOpenWebUi(), RecordingOfficeCli()
    response = TestClient(create_app(cli, files, settings())).post(
        "/v1/officecli/render", headers=HEADERS,
        json={"file_id": "result-id", "format": "docx", "grid": 2, **extra})
    assert response.status_code == 422
    assert files.calls == cli.calls == []


def test_xlsx_page_is_not_falsely_treated_as_a_sheet_selector():
    files = RecordingOpenWebUi()
    cli = RecordingOfficeCli()
    response = TestClient(create_app(cli, files, settings())).post(
        "/v1/officecli/render", headers=HEADERS,
        json={"file_id": "result-id", "format": "xlsx", "page": 2})
    assert response.status_code == 422
    assert files.calls == cli.calls == []


@pytest.mark.parametrize("kind", ["documents", "spreadsheets", "presentations"])
def test_raw_reads_the_official_part_without_publishing(kind):
    class RawCli(RecordingOfficeCli):
        def run(self, *args, input_text=None):
            self.calls.append(args)
            return office_output(*args, payload={"success": True, "data": {"xml": "<root/>"}})

    cli = RawCli()
    files = RecordingOpenWebUi()
    response = TestClient(create_app(cli, files, settings())).post(
        f"/v1/officecli/{kind}/inspect",
        headers={**HEADERS, "X-OpenWebUI-Chat-Id": "chat", "X-OpenWebUI-Message-Id": "message"},
        json={"file_id": "source", "command_payload": {"command": "raw", "path": "/document"}})
    assert response.status_code == 200
    assert response.json()["officecli_result"]["data"]["xml"] == "<root/>"
    assert cli.calls[0][0] == "raw"
    assert cli.calls[0][2:] == ("/document", "--json")
    assert files.calls == [("download", "source")]


def test_scenario_composition_is_not_exposed():
    app = create_app(RecordingOfficeCli(), RecordingOpenWebUi(), settings())
    schema = app.openapi()
    assert "/v1/officecli/spreadsheets/compose" not in schema["paths"]
    assert TestClient(app).post("/v1/officecli/spreadsheets/compose", json={}).status_code == 404


@pytest.mark.parametrize("kind", ["documents", "spreadsheets", "presentations"])
@pytest.mark.parametrize("operation", ["create", "apply-batch"])
def test_published_result_provides_native_download_for_its_actual_attachment(kind, operation):
    files = RecordingOpenWebUi()
    payload = {"output_name": "result." + {"documents": "docx", "spreadsheets": "xlsx", "presentations": "pptx"}[kind],
               "commands": [{"command": "set", "path": "/", "props": {"title": "review"}}]}
    response = TestClient(create_app(RecordingOfficeCli(), files, settings())).post(
        f"/v1/officecli/{kind}/{operation}",
        headers={**HEADERS, "X-OpenWebUI-Chat-Id": "chat", "X-OpenWebUI-Message-Id": "message"},
        json=payload)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["result_file_id"] == files.uploaded["id"]
    assert result["download_url"] == f"/api/v1/files/{files.uploaded['id']}/content"
    assert files.uploaded_bytes == b"changed DOCX bytes"
