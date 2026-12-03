"""Actual native HTTP -> guardrail -> Logging serializer; synthetic boundaries."""
import json
import time

import httpx
import pytest

from proxy_fixture import COMPANY, KEY, KEY_DOCUMENT_OCR, PERSON
from test_proxy import native_proxy


def contains_fixture_original(text):
    for original in (PERSON, COMPANY):
        escaped = json.dumps(original, ensure_ascii=True)[1:-1]
        if any(value in text for value in (original, escaped, json.dumps(escaped)[1:-1])):
            return True
    return False


@pytest.mark.parametrize("native_proxy", [{"logging_capture": True}], indirect=True)
@pytest.mark.parametrize("optout", [None, "dynamic", "header", "debug"])
@pytest.mark.parametrize("service", [None, "document_ocr"])
def test_native_logging_privacy_with_candidate_config(native_proxy, optout, service):
    url, server = native_proxy
    server.echo_original_service = bool(service)
    payload = {"model": "synthetic-chat", "stream": False,
               "messages": [{"role": "user", "content": PERSON + " " + COMPANY}]}
    if optout == "dynamic":
        payload["turn_off_message_logging"] = False
    if optout == "debug":
        payload["litellm_request_debug"] = True
    headers = {"Authorization": "Bearer " + (KEY_DOCUMENT_OCR if service else KEY)}
    if optout == "header":
        headers["litellm-disable-message-redaction"] = "true"
    path = server.native_logging_path
    before = len(path.read_text(encoding="utf-8").splitlines()) if path.exists() else 0
    before_provider = len(server.provider_requests)
    cli_offset = server.native_cli_log_path.stat().st_size
    server.release.set()
    with httpx.Client(timeout=20, trust_env=False) as client:
        response = client.post(url + "/v1/chat/completions", headers=headers, json=payload)
    # Native auth may refuse logging controls before the Logging owner exists.
    if optout and response.status_code in (401, 403):
        assert len(server.provider_requests) == before_provider, "Denied opt-out reached provider"
        return
    assert response.status_code == 200
    delivered = response.json()["choices"][0]["message"]["content"]
    contains_original = PERSON in delivered
    assert contains_original is True, "Ordinary client delivery must retain originals"
    deadline = time.monotonic() + 8
    rows = []
    while time.monotonic() < deadline:
        rows = path.read_text(encoding="utf-8").splitlines()[before:] if path.exists() else []
        if rows:
            break
        time.sleep(.05)
    assert len(rows) == 1, "Native logging callback did not finish exactly once"
    logged = rows[0]
    with server.native_cli_log_path.open(encoding="utf-8") as cli:
        cli.seek(cli_offset)
        ordinary_stdout = cli.read(256 * 1024)
    contains_original_stdout = contains_fixture_original(ordinary_stdout)
    assert contains_original_stdout is False, "Original entered ordinary native CLI log"
    contains_original = contains_fixture_original(logged)
    assert contains_original is False, "Original entered ordinary native logging payload"
    entry = json.loads(logged)
    assert entry["status"] == "success"
    if not service:
        assert bool(entry["guardrail_information"]), "Native guardrail accounting must remain present"
    if optout == "debug":
        assert response.status_code == 403, "Managed raw-debug opt-in was admitted"