"""Small complete native CLI/HTTP probe. Run only in the bounded Linux test unit."""

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
from http.server import ThreadingHTTPServer

import httpx
import pytest

from proxy_fixture import COMPANY, PERSON, KEY, SECRET, TOKEN, FixtureHandler


@pytest.fixture(scope="module")
def native_proxy(tmp_path_factory):
    if sys.platform != "linux":
        pytest.skip("Native CLI probe belongs to the bounded Linux test unit")
    temp = tmp_path_factory.mktemp("goal623-native-proxy")
    server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
    server.daemon_threads = True
    server.provider_requests = []
    server.provider_responses = []
    server.provider_paths = []
    server.detector_failed = False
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
        "model_list": [{"model_name": name, "litellm_params": {"model": backend, "api_key": "synthetic-provider-key", "api_base": boundary + "/v1", "store": False}, "model_info": {"mode": mode}} for name, mode, backend in (("synthetic-chat", "chat", "openai/gpt-4o-mini"), ("synthetic-responses", "responses", "openai/gpt-4.1-mini"))],
        "guardrails": [{"guardrail_name": "corporate-anonymizer", "litellm_params": {"guardrail": "guardrail.CorporateAnonymizer", "mode": ["pre_call", "post_call"], "default_on": True, "detector_url": boundary, "detector_token": TOKEN, "server_secret": SECRET}}],
        "general_settings": {"custom_auth": "proxy_fixture.fixture_auth", "master_key": "sk-synthetic-master-unused"},
        "litellm_settings": {"num_retries": 0, "request_timeout": 20, "set_verbose": False},
    }
    config_path = temp / "config.yaml"
    # JSON is valid YAML; all values are synthetic, with no shell interpolation.
    config_path.write_text(json.dumps(config), encoding="utf-8")
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parent) + os.pathsep + environment.get("PYTHONPATH", "")
    environment["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    environment.pop("DATABASE_URL", None)
    log_path = temp / "native-cli.log"
    with log_path.open("wb") as log:
        process = subprocess.Popen([str(Path(sys.executable).with_name("litellm")), "--config", str(config_path), "--host", "127.0.0.1", "--port", str(proxy_port), "--num_workers", "1"],
                                   cwd=Path(__file__).resolve().parent, env=environment, stdout=log, stderr=subprocess.STDOUT)
        url = f"http://127.0.0.1:{proxy_port}"
        try:
            deadline = time.monotonic() + 35
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    pytest.fail("Native CLI exited: " + log_path.read_text(errors="replace")[-12000:])
                try:
                    if httpx.get(url + "/health/liveliness", timeout=1).is_success:
                        break
                except httpx.RequestError:
                    pass
                time.sleep(0.1)
            else:
                pytest.fail("Native CLI startup deadline: " + log_path.read_text(errors="replace")[-12000:])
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


@pytest.mark.parametrize("api", ["chat", "responses"])
@pytest.mark.parametrize("stream", [False, True])
def test_complete_native_proxy_http(native_proxy, api, stream):
    url, server = native_proxy
    server.release.clear()
    server.provider_completed = False
    if api == "chat":
        endpoint = "/v1/chat/completions"
        payload = {"model": "synthetic-chat", "messages": [{"role": "system", "content": PERSON}, {"role": "user", "content": PERSON + " " + COMPANY}], "tools": [{"type": "function", "function": {"name": "lookup", "parameters": {"type": "object", "properties": {"q": {"type": "string"}}}}}]}
    else:
        endpoint = "/v1/responses"
        payload = {"model": "synthetic-responses", "instructions": PERSON, "input": [{"role": "user", "content": PERSON + " " + COMPANY}], "store": False, "tools": [{"type": "function", "name": "lookup", "parameters": {"type": "object", "properties": {"q": {"type": "string"}}}}]}
    payload["stream"] = stream
    before = len(server.provider_requests)
    with httpx.Client(timeout=15, headers={"Authorization": "Bearer " + KEY}) as client:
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
                        assert not server.provider_completed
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
    outbound = json.dumps(server.provider_requests[-1], ensure_ascii=False)
    assert PERSON not in outbound
    assert "Ромашка" not in outbound
    assert text == "Начало " + PERSON
    assert json.loads(arguments) == {"q": COMPANY}


def test_native_proxy_detector_error_never_reaches_provider(native_proxy):
    url, server = native_proxy
    before = len(server.provider_requests)
    server.detector_failed = True
    try:
        response = httpx.post(url + "/v1/chat/completions", headers={"Authorization": "Bearer " + KEY},
                              json={"model": "synthetic-chat", "messages": [{"role": "user", "content": PERSON}]}, timeout=15)
        assert response.status_code >= 400, response.text
        assert len(server.provider_requests) == before
    finally:
        server.detector_failed = False
