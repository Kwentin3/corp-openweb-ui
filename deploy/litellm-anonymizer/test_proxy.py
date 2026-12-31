"""Small complete native CLI/HTTP probe. Run only in the bounded Linux test unit."""

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer

import httpx
import pytest

from proxy_fixture import (COMPANY, PERSON, KNOWN_INN, KEY, KEY_OPTOUT, TEAM_OPTOUT, KEY_USER_IMAGE,
                           KEY_MASKED_IMAGE, IMAGE_URL, SECRET, TOKEN, FixtureHandler,
                           one_c_payload, one_c_command, ONE_C_COMPANY, ONE_C_SOURCE, ONE_C_HASH, ONE_C_STANDARD)
from anonymizer_context import MARKER


@pytest.fixture(scope="module")
def native_proxy(tmp_path_factory, request):
    if sys.platform != "linux":
        pytest.skip("Native CLI probe belongs to the bounded Linux test unit")
    temp = tmp_path_factory.mktemp("goal623-native-proxy")
    server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
    server.daemon_threads = True
    server.provider_requests = []
    server.provider_responses = []
    server.provider_paths = []
    server.detector_failed = False
    server.detector_batches = []
    server.get_paths = []
    server.retry_counts = {}
    server.provider_completed = False
    server.release = threading.Event()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        proxy_port = reservation.getsockname()[1]
    boundary = f"http://127.0.0.1:{server.server_port}"
    config = {
        # Mode is registered on the shared backend in native LiteLLM. Distinct
        # backends keep this a CC + Responses probe rather than two bridges.
        "model_list": [{"model_name": name, "litellm_params": {"model": backend, "api_key": "synthetic-provider-key", "api_base": boundary + "/v1", "store": False}, "model_info": {"mode": mode, **({"supports_native_streaming": False} if name == "synthetic-buffered" else {})}} for name, mode, backend in (
            ("synthetic-chat", "chat", "openai/gpt-4o-mini"),
            ("synthetic-new", "chat", "openai/gpt-4o-mini"),
            ("synthetic-responses", "responses", "openai/gpt-4.1-mini"),
            ("synthetic-buffered", "responses", "openai/gpt-4.1-nano"),
            ("synthetic-failing", "chat", "openai/gpt-4o"),
            ("synthetic-retry", "chat", "openai/gpt-4o-2024-08-06"))],
        "guardrails": [{"guardrail_name": "corporate-anonymizer", "litellm_params": {"guardrail": "guardrail.CorporateAnonymizer", "mode": ["pre_call", "post_call"], "default_on": True, "detector_url": boundary, "detector_token": TOKEN, "server_secret": SECRET, "allow_http_loopback": True}}],
        "general_settings": {"custom_auth": "proxy_fixture.fixture_auth", "master_key": "sk-synthetic-master-unused"},
        "litellm_settings": {"num_retries": 0, "request_timeout": 20, "set_verbose": False},
        "router_settings": {"num_retries": 1, "fallbacks": [{"synthetic-failing": ["synthetic-chat"]}]},
    }
    logging_capture = getattr(request, "param", {}).get("logging_capture", False)
    if logging_capture:
        config["litellm_settings"].update(
            turn_off_message_logging=True, callbacks=["logging_fixture.capture"])
        config["general_settings"]["store_prompts_in_spend_logs"] = False
        server.native_logging_path = temp / "native-standard-logging.jsonl"
    if os.environ.get("GOAL623_REAL_DETECTOR") == "1":
        # Explicit qualification opt-in only. Production URL/token/CA stay in
        # the existing protected environment, never in this synthetic config.
        loopback = os.environ.get("GOAL623_REAL_DETECTOR_LOOPBACK") == "1"
        for name in ("ANONYMIZER_API_URL", "ANONYMIZER_API_TOKEN") + (() if loopback else ("ANONYMIZER_CA_FILE",)):
            if not os.environ.get(name):
                pytest.fail("Real-detector qualification requires " + name)
        params = config["guardrails"][0]["litellm_params"]
        for name in ("detector_url", "detector_token", "allow_http_loopback"):
            del params[name]
        if loopback:
            # Only an isolated same-host native Gunicorn fixture. The actual
            # DetectorClient still enforces an HTTP loopback hostname/address.
            params["allow_http_loopback"] = True
    config_path = temp / "config.yaml"
    # JSON is valid YAML; all values are synthetic, with no shell interpolation.
    config_path.write_text(json.dumps(config), encoding="utf-8")
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parent) + os.pathsep + environment.get("PYTHONPATH", "")
    environment["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    environment.pop("DATABASE_URL", None)
    if logging_capture:
        environment["GOAL623_NATIVE_LOG_CAPTURE"] = str(server.native_logging_path)
    log_path = temp / "native-cli.log"
    if logging_capture:
        server.native_cli_log_path = log_path
    startup_path = temp / "native-startup.json"
    started_at = datetime.now(timezone.utc).isoformat()
    startup_started = time.monotonic()
    with log_path.open("wb") as log:
        process = subprocess.Popen([str(Path(sys.executable).with_name("litellm")), "--config", str(config_path), "--host", "127.0.0.1", "--port", str(proxy_port), "--num_workers", "1", "--telemetry", "False"],
                                   cwd=Path(__file__).resolve().parent, env=environment, stdout=log, stderr=subprocess.STDOUT)
        url = f"http://127.0.0.1:{proxy_port}"
        def record_startup(status):
            diagnostic = {"status": status, "started_at": started_at,
                          "observed_at": datetime.now(timezone.utc).isoformat(),
                          "elapsed_seconds": round(time.monotonic() - startup_started, 3),
                          "deadline_seconds": 60, "cli_exit": process.poll(),
                          "provider_get_paths": server.get_paths}
            startup_path.write_text(json.dumps(diagnostic), encoding="utf-8")
            return diagnostic
        try:
            # Match compose/openwebui.release-0122.google.compose.yml:28.
            # Exact-image evidence showed cold CLI imports exceed 35s at 1 CPU;
            # this readiness budget does not change model request timeouts.
            deadline = startup_started + 60
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    diagnostic = record_startup("exited")
                    pytest.fail("Native CLI exited: " + repr(diagnostic) + log_path.read_text(errors="replace")[-12000:])
                try:
                    if httpx.get(url + "/health/liveliness", timeout=1, trust_env=False).is_success:
                        server.proxy_startup = record_startup("ready")
                        break
                except httpx.RequestError:
                    pass
                time.sleep(0.1)
            else:
                diagnostic = record_startup("deadline")
                pytest.fail("Native CLI startup deadline; " + repr(diagnostic)
                            + ": " + log_path.read_text(errors="replace")[-12000:])
            yield url, server
        finally:
            server.release.set()
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
            if logging_capture:
                # The CLI has exited and flushed: includes denied requests,
                # which legitimately produce no successful callback record.
                from logging_fixture import contains_fixture_original
                contains_original = contains_fixture_original(log_path.read_text(encoding="utf-8", errors="replace"))
                assert contains_original is False, "Original entered ordinary native CLI log after shutdown"


@pytest.mark.parametrize("api", ["chat", "responses", "buffered"])
@pytest.mark.parametrize("stream", [False, True])
def test_complete_native_proxy_http(native_proxy, api, stream):
    url, server = native_proxy
    server.release.clear()
    server.provider_completed = False
    if api == "chat":
        endpoint = "/v1/chat/completions"
        payload = {"model": "synthetic-chat", "messages": [{"role": "system", "content": PERSON}, {"role": "user", "content": PERSON + " " + COMPANY}], "tools": [{"type": "function", "function": {"name": "lookup", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}}]}
    else:
        endpoint = "/v1/responses"
        payload = {"model": "synthetic-buffered" if api == "buffered" else "synthetic-responses", "instructions": PERSON, "input": [{"role": "user", "content": PERSON + " " + COMPANY}], "store": False, "tools": [{"type": "function", "name": "lookup", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}]}
    payload["stream"] = stream
    before = len(server.provider_requests)
    with httpx.Client(timeout=15, trust_env=False, headers={"Authorization": "Bearer " + KEY}) as client:
        if stream:
            events = []
            with client.stream("POST", url + endpoint, json=payload) as response:
                assert response.status_code == 200, response.read().decode()
                for line in response.iter_lines():
                    if not line.startswith("data: ") or line == "data: [DONE]":
                        continue
                    event = json.loads(line[6:])
                    assert "error" not in event, event
                    events.append(event)
                    content = (event.get("choices", [{}])[0].get("delta", {}).get("content") if api == "chat"
                               else event.get("delta") if event.get("type") == "response.output_text.delta" else None)
                    if content and not server.release.is_set():
                        assert server.provider_completed if api == "buffered" else not server.provider_completed
                        server.release.set()
            assert server.release.is_set(), "No live text before provider completion"
            if api == "chat":
                text = "".join(choice.get("delta", {}).get("content") or "" for event in events for choice in event.get("choices", []))
                arguments = "".join(call.get("function", {}).get("arguments") or "" for event in events for choice in event.get("choices", []) for call in choice.get("delta", {}).get("tool_calls", []))
            else:
                text = "".join(event["delta"] for event in events if event.get("type") == "response.output_text.delta")
                arguments = "".join(event["delta"] for event in events if event.get("type") == "response.function_call_arguments.delta")
                assert any(event.get("type") == "response.completed" for event in events)
        else:
            response = client.post(url + endpoint, json=payload)
            assert response.status_code == 200, response.text
            body = response.json()
            if api == "chat":
                text = body["choices"][0]["message"]["content"]
                assert body["choices"][0]["message"].get("tool_calls"), {
                    "proxy_response": body, "provider_response": server.provider_responses[-1]}
                arguments = body["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"]
            else:
                text = body["output"][0]["content"][0]["text"]
                arguments = body["output"][1]["arguments"]
    assert len(server.provider_requests) == before + 1
    assert server.provider_paths[-1] == endpoint, "Native provider route differs from the API under test"
    assert server.provider_requests[-1].get("stream", False) is (stream and api != "buffered")
    outbound = json.dumps(server.provider_requests[-1], ensure_ascii=False)
    assert PERSON not in outbound
    assert "Ромашка" not in outbound
    assert text == "Начало " + PERSON
    assert json.loads(arguments) == {"query": COMPANY}


# The detector's failure pause belongs to the proxy process. Give each outage
# case its own process so each model encounters a fresh transport failure.
@pytest.mark.parametrize(
    ("model", "native_proxy"),
    [pytest.param(model, {"outage_model": model}, id=model)
     for model in ("synthetic-chat", "synthetic-retry", "synthetic-failing")],
    indirect=["native_proxy"],
    scope="module",
)
def test_native_proxy_detector_error_never_reaches_provider(native_proxy, model):
    url, server = native_proxy
    before = len(server.provider_requests)
    server.detector_failed = True
    try:
        response = httpx.post(url + "/v1/chat/completions", headers={"Authorization": "Bearer " + KEY},
                              json={"model": model, "messages": [{"role": "user", "content": PERSON + " новый контекст"}]}, timeout=15, trust_env=False)
        assert response.status_code >= 400, response.text
        assert len(server.provider_requests) == before
    finally:
        server.detector_failed = False


@pytest.mark.parametrize("api", ["chat", "responses"])
@pytest.mark.parametrize("key", [KEY_USER_IMAGE, KEY_MASKED_IMAGE, KEY])
def test_native_proxy_image_source_grants_and_final_office_denial(native_proxy, api, key):
    url, server = native_proxy
    payload = _chat_payload()
    endpoint = "/v1/chat/completions"
    image = {"type": "image_url", "image_url": {"url": IMAGE_URL}}
    text = {"type": "text", "text": PERSON + " " + COMPANY}
    if api == "responses":
        endpoint = "/v1/responses"
        payload = {"model": "synthetic-responses", "store": False, "input": [],
                   "tools": [{"type": "function", "name": "lookup", "parameters": {
                       "type": "object", "properties": {"query": {"type": "string"}}}}]}
        image = {"type": "input_image", "image_url": IMAGE_URL}
        text = {"type": "input_text", "text": PERSON + " " + COMPANY}
    payload["messages" if api == "chat" else "input"] = [{"role": "user", "content": [text, image]}]
    before = len(server.provider_requests)
    response = httpx.post(url + endpoint, json=payload, headers={"Authorization": "Bearer " + key},
                          timeout=15, trust_env=False)
    if key == KEY:
        # A finalized Office render receives no user-original grant. That
        # source-owner decision is simulated by the fixed principal, not by
        # trusting a caller's role/metadata declaration.
        assert response.status_code >= 400, response.text
        assert len(server.provider_requests) == before
    else:
        assert response.status_code == 200, response.text
        assert len(server.provider_requests) == before + 1
        actual = json.dumps(server.provider_requests[-1], ensure_ascii=False)
        assert IMAGE_URL in actual and PERSON not in actual and "Ромашка" not in actual


def _chat_payload(model="synthetic-chat"):
    return {"model": model, "messages": [{"role": "user", "content": PERSON + " " + COMPANY}],
            "tools": [{"type": "function", "function": {"name": "lookup", "parameters": {
                "type": "object", "properties": {"query": {"type": "string"}}}}}]}


@pytest.mark.parametrize("standards", [False, True])
def test_one_c_native_proxy_json_content_replay(native_proxy, tmp_path, standards):
    """Provider-boundary contract replay; no portal/1C source or DB execution."""
    url, server = native_proxy
    receipts, markers, previous_command = [], [], None
    try:
        with httpx.Client(timeout=20, trust_env=False, headers={"Authorization": "Bearer " + KEY}) as client:
            for attempt, form in enumerate(("request", "request", "requests", "answer"), 1):
                portal = one_c_payload(standards=standards, attempt=attempt, with_evidence=attempt > 2)
                if attempt > 2:
                    prefix, raw_context = portal["messages"][0]["content"].split("Данные:\n", 1)
                    context = json.loads(raw_context)
                    context["evidence"][0]["request"] = (previous_command["request"] if attempt == 3 else
                                                           previous_command["requests"][-1])
                    if attempt == 3:
                        standard = context["evidence"][0]["result"]["standards"][0]
                        standard.pop("source")
                        standard.pop("source_hash")
                    portal["messages"][0]["content"] = prefix + "Данные:\n" + json.dumps(context, ensure_ascii=False)
                assert portal["messages"][-1]["content"] == portal["user_message"]["content"]
                # Pinned OWUI pops id/chat_id/user_message before fanout and
                # removes metadata in the OpenAI router. Replay that provider
                # body, not the raw /api/chat/completions portal envelope.
                payload = {key: portal[key] for key in
                           ("model", "messages", "stream", "tools", "tool_choice", "max_completion_tokens") if key in portal}
                server.one_c_form, server.one_c_fenced = form, attempt == 2
                before = len(server.provider_requests)
                response = client.post(url + "/v1/chat/completions", json=payload)
                assert response.status_code == 200, response.text
                assert len(server.provider_requests) == before + 1
                outbound = server.provider_requests[-1]
                wire = json.dumps(outbound, ensure_ascii=False)
                assert "Лунный Тест" not in wire and PERSON not in wire
                if attempt > 2:
                    assert ONE_C_STANDARD in wire
                if attempt > 3:
                    assert ONE_C_HASH in wire
                assert not {"chat_id", "id", "user_message", "session_id", "message_id", "response_format"} & outbound.keys()
                if standards:
                    assert payload["tool_choice"] == "none" and payload["tools"] == []
                    # The pinned native SDK omits tool_choice with no tools.
                    # Preserve/inspect that actual provider representation.
                    assert "tool_choice" not in outbound
                    assert outbound.get("max_completion_tokens") == 8192
                    assert outbound.get("tools", []) == []
                else:
                    assert not {"tools", "tool_choice", "max_completion_tokens"} & outbound.keys()
                markers.append({match.group() for match in MARKER.finditer(wire)})
                message = response.json()["choices"][0]["message"]
                assert not message.get("tool_calls") and not message.get("function_call")
                content = message["content"]
                if attempt == 2:
                    assert content.startswith("```json\n") and content.endswith("\n```")
                    content = content[8:-4]
                previous_command = json.loads(content)
                assert previous_command == one_c_command(portal, form)
                assert response.json()["usage"]["total_tokens"] == 20
                receipts.append({"portal_source": portal, "outbound": outbound,
                                 "masked_response": server.provider_responses[-1], "delivered": response.json()})
            assert markers[0] == markers[1] == markers[2] == markers[3]
            assert receipts[0]["outbound"]["messages"] == receipts[1]["outbound"]["messages"]
            assert len({receipt["portal_source"]["chat_id"] for receipt in receipts}) == 1
            assert len({receipt["portal_source"]["id"] for receipt in receipts}) == 4
            assert len({receipt["portal_source"]["user_message"]["id"] for receipt in receipts}) == 4
        (tmp_path / "one-c-contract-replay.json").write_text(json.dumps(receipts, ensure_ascii=False, indent=2), encoding="utf-8")
    finally:
        server.one_c_form = None
        server.one_c_fenced = False


@pytest.mark.parametrize("numeric", [False, True])
def test_native_proxy_known_number_next_turn_uses_detector_field_owner(native_proxy, numeric):
    url, server = native_proxy
    first = _chat_payload()
    first["messages"][0]["content"] += "\nИНН: " + KNOWN_INN
    with httpx.Client(timeout=20, trust_env=False, headers={"Authorization": "Bearer " + KEY}) as client:
        response = client.post(url + "/v1/chat/completions", json=first)
        assert response.status_code == 200, response.text
        first_outbound = json.dumps(server.provider_requests[-1], ensure_ascii=False)
        first_marker = next(match.group() for match in MARKER.finditer(first_outbound) if match["kind"] == "INN")
        value = int(KNOWN_INN) if numeric else KNOWN_INN
        raw = json.dumps({"Код заказа": value, "order_id": value, "ИНН": value, "company": COMPANY}, ensure_ascii=True)
        followup = _chat_payload()
        followup["messages"].extend([
            {"role": "assistant", "content": None, "tool_calls": [{"id": "call_next", "type": "function",
                "function": {"name": "lookup", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": "call_next", "content": raw}])
        response = client.post(url + "/v1/chat/completions", json=followup)
        assert response.status_code == 200, response.text
        actual = next(message for message in server.provider_requests[-1]["messages"] if message["role"] == "tool")
        actual = json.loads(actual["content"])
        assert actual["Код заказа"] == actual["order_id"] == actual["ИНН"]
        assert KNOWN_INN not in json.dumps(server.provider_requests[-1])
        issued, base = MARKER.fullmatch(actual["ИНН"]), MARKER.fullmatch(first_marker)
        assert issued and base
        assert base["json_type"] is None and base["case"] is None
        assert tuple(issued[key] for key in ("kind", "size", "proof")) == tuple(base[key] for key in ("kind", "size", "proof"))
        assert issued["json_type"] == ("jint" if numeric else None) and issued["case"] is None
        if not numeric:
            assert actual["ИНН"] == first_marker
        assert MARKER.fullmatch(actual["company"])
        assert "Ромашка" not in json.dumps(server.provider_requests[-1], ensure_ascii=False)
    if os.environ.get("GOAL623_REAL_DETECTOR") != "1":
        assert any(batch.get("context") == ["Код заказа"] and any(
            entry["supported_entity"] == "INN" and KNOWN_INN in entry["deny_list"]
            for entry in batch.get("ad_hoc_recognizers", [])) for batch in server.detector_batches)


def test_native_proxy_first_ocr_json_scalar_positive_context_roundtrip(native_proxy, tmp_path):
    url, server = native_proxy
    source = "77ОО 1234 56"  # Cyrillic О is preserved; this is not digit repair.
    payload = _chat_payload()
    raw = json.dumps({"ИНН": source}, ensure_ascii=True)
    payload["messages"].extend([
        {"role": "assistant", "content": None, "tool_calls": [{"id": "call_ocr", "type": "function",
            "function": {"name": "lookup", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "call_ocr", "content": raw}])
    before = len(server.provider_requests)
    server.echo_inn = True
    try:
        response = httpx.post(url + "/v1/chat/completions", json=payload,
                              headers={"Authorization": "Bearer " + KEY}, timeout=20, trust_env=False)
        assert response.status_code == 200, response.text
    finally:
        server.echo_inn = False
    assert len(server.provider_requests) == before + 1
    actual = next(message["content"] for message in server.provider_requests[-1]["messages"] if message["role"] == "tool")
    marker = json.loads(actual)["ИНН"]
    parsed = MARKER.fullmatch(marker)
    assert parsed and parsed["kind"] == "INN" and int(parsed["size"], 36) == len(source)
    assert source not in json.dumps(server.provider_requests[-1], ensure_ascii=False)
    assert server.provider_responses[-1]["choices"][0]["message"]["content"] == marker
    delivered = response.json()["choices"][0]["message"]["content"]
    assert delivered == source
    (tmp_path / "positive-context-outbound.json").write_text(json.dumps({
        "source_tool_json": raw, "provider_tool_json": actual,
        "provider_response": marker, "delivered": delivered}, ensure_ascii=False, indent=2), encoding="utf-8")
    if os.environ.get("GOAL623_REAL_DETECTOR") != "1":
        assert any(batch.get("context") == ["ИНН"] and source in batch["text"] and
                   not batch.get("ad_hoc_recognizers") for batch in server.detector_batches)


@pytest.mark.parametrize("modification", [
    {"guardrails": []}, {"guardrails": ["other"]},
    {"disable_global_guardrails": True}, {"disable_global_guardrail": True},
    {"opted_out_global_guardrails": ["corporate-anonymizer"]},
    {"metadata": {"disable_global_guardrails": True}},
    {"metadata": json.dumps({"guardrails": []})},
])
def test_native_auth_owner_rejects_client_optout_before_provider(native_proxy, modification):
    # Actual production policy helper + native engine; identity/DB remains the
    # declared synthetic external boundary, not production SQL acceptance.
    url, server = native_proxy
    before = len(server.provider_requests)
    response = httpx.post(url + "/v1/chat/completions", json={**_chat_payload(), **modification},
                          headers={"Authorization": "Bearer " + KEY}, timeout=15, trust_env=False)
    assert response.status_code == 403, response.text
    assert len(server.provider_requests) == before


@pytest.mark.parametrize("key", [KEY_OPTOUT, TEAM_OPTOUT])
def test_native_auth_owner_rejects_key_team_optout(native_proxy, key):
    url, server = native_proxy
    before = len(server.provider_requests)
    response = httpx.post(url + "/v1/chat/completions", json=_chat_payload(),
                          headers={"Authorization": "Bearer " + key}, timeout=15, trust_env=False)
    assert response.status_code == 403, response.text
    assert len(server.provider_requests) == before


@pytest.mark.parametrize("model", ["synthetic-new", "synthetic-retry", "synthetic-failing"])
def test_native_default_on_new_alias_retry_fallback_and_forged_headers(native_proxy, model):
    url, server = native_proxy
    before = len(server.provider_requests)
    payload = _chat_payload(model)
    payload["messages"].insert(0, {"role": "system", "content": "Keep context for " + PERSON})
    payload["metadata"] = {"user_api_key_metadata": {"disable_global_guardrails": True}}
    response = httpx.post(url + "/v1/chat/completions", json=payload,
                          headers={"Authorization": "Bearer " + KEY,
                                   "x-litellm-disable-guardrails": "true",
                                   "x-litellm-guardrails": "[]"}, timeout=25, trust_env=False)
    assert response.status_code == 200, response.text
    requests = server.provider_requests[before:]
    assert requests
    backends = [request["model"] for request in requests]
    if model == "synthetic-failing":
        assert backends[-1] == "gpt-4o-mini" and set(backends[:-1]) == {"gpt-4o"}
    elif model == "synthetic-retry":
        assert backends == ["gpt-4o-2024-08-06"] * 2
    else:
        assert backends == ["gpt-4o-mini"]
    assert server.provider_paths[before:] == ["/v1/chat/completions"] * len(requests)
    for request in requests:
        actual = json.dumps(request, ensure_ascii=False)
        assert PERSON not in actual and "Ромашка" not in actual
        assert request["messages"] == requests[0]["messages"]
        assert request["tools"] == payload["tools"]
    system, user, hint = requests[0]["messages"]
    person, company = user["content"].split()
    assert user["role"] == "user" and MARKER.fullmatch(person)["kind"] == "PER"
    assert MARKER.fullmatch(company)["kind"] == "ORG"
    assert system["role"] == "system" and system["content"] == "Keep context for " + person
    assert hint["role"] == "system" and hint["content"]
    body = response.json()
    assert body["usage"]["total_tokens"] == 20
    assert body["choices"][0]["finish_reason"] == "tool_calls"
    message = body["choices"][0]["message"]
    assert message["tool_calls"][0]["function"]["name"] == "lookup"
    assert message["content"] == "Начало " + PERSON
    assert json.loads(message["tool_calls"][0]["function"]["arguments"]) == {"query": COMPANY}
