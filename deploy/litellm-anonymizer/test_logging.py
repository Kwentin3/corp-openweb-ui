"""Actual native HTTP -> guardrail -> Logging serializer; synthetic boundaries."""
import hashlib
import json
import time

import httpx
import pytest

from logging_fixture import contains_fixture_original
from proxy_fixture import COMPANY, KEY, KEY_DOCUMENT_OCR, PERSON
from test_proxy import native_proxy


@pytest.mark.parametrize("native_proxy", [{"logging_capture": True}], indirect=True)
@pytest.mark.parametrize("optout", [None, "dynamic", "header", "debug", "metadata_header", "litellm_metadata_header"])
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
    if optout in ("metadata_header", "litellm_metadata_header"):
        field = "metadata" if optout == "metadata_header" else "litellm_metadata"
        payload[field] = {"headers": {"litellm-disable-message-redaction": "true"}}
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
    # CLI privacy for denied requests is checked after native process shutdown
    # and flush in native_proxy. A denied request needs no success callback.
    if optout and response.status_code in (401, 403):
        assert len(server.provider_requests) == before_provider, "Denied opt-out reached provider"
        return
    if response.status_code != 200:
        diagnostic = {"status": response.status_code, "body": response.text[:65536],
                      "cli_tail": server.native_cli_log_path.read_text(encoding="utf-8", errors="replace")[-131072:]}
        raw = json.dumps(diagnostic, ensure_ascii=False).encode("utf-8")
        destination = path.parent / ("logging-failure-" + str(service) + "-" + str(optout) + ".json")
        destination.write_bytes(raw)
        pytest.fail("Unexpected native HTTP status " + str(response.status_code)
                    + "; private diagnostic " + destination.name
                    + "; sha256=" + hashlib.sha256(raw).hexdigest(), pytrace=False)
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
