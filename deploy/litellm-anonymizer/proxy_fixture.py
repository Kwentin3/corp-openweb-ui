"""Synthetic external HTTP boundaries and native custom_auth for test_proxy.

No production credentials, financial authority or paid destination. The test
supervisor owns all processes; this module does not start a proxy or service.
"""

import copy
import importlib.util
import json
import re
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from fastapi import HTTPException, Request
from litellm.proxy._types import UserAPIKeyAuth


PERSON = "Иван Петров"
COMPANY = 'ООО "Ромашка"'
KEY = "sk-goal623-synthetic-key"
TOKEN = "goal623-synthetic-detector-token-32bytes"
SECRET = "goal623-synthetic-hmac-secret-at-least32bytes"


async def fixture_auth(request: Request, api_key: str) -> UserAPIKeyAuth:
    if api_key != KEY:
        raise HTTPException(status_code=401, detail="Synthetic fixture key required")
    return UserAPIKeyAuth(api_key=KEY, user_id="goal623-synthetic-user",
                          models=["*"], request_route=request.url.path)


_helper = Path(__file__).resolve().parents[2] / "scripts/goal584-budget-proof/mock_provider.py"
_spec = importlib.util.spec_from_file_location("goal623_existing_provider_shapes", _helper)
_shapes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_shapes)


class FixtureHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, status, payload):
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= 512 * 1024:
            return self.send_json(413, {"error": "Synthetic input bound"})
        payload = json.loads(self.rfile.read(size))
        if self.path == "/analyze":
            if self.headers.get("Authorization") != "Bearer " + TOKEN:
                return self.send_json(401, {"error": "Synthetic bearer required"})
            if self.server.detector_failed:
                return self.send_json(503, {"error": "Synthetic detector failure"})
            text = payload["text"]
            spans = []
            for entity, value in (("PERSON", PERSON), ("ORGANIZATION", COMPANY)):
                start = 0
                while (start := text.find(value, start)) >= 0:
                    spans.append(dict(start=start, end=start + len(value), entity_type=entity, score=1.0))
                    start += len(value)
            return self.send_json(200, spans)
        if self.path not in ("/v1/chat/completions", "/v1/responses"):
            return self.send_json(404, {"error": "Unknown synthetic endpoint"})
        self.server.provider_requests.append(copy.deepcopy(payload))
        self.server.provider_paths.append(self.path)
        tokens = list(dict.fromkeys(re.findall(r"__ANON_[0-9a-f]{64}__", json.dumps(payload))))
        if len(tokens) != 2:
            return self.send_json(400, {"error": "Expected two masked synthetic entities"})
        text = "Начало " + tokens[0]
        arguments = json.dumps({"q": tokens[1]})
        if self.path == "/v1/chat/completions":
            base = {"id": "chatcmpl-synthetic", "model": payload["model"], "created": 1}
            result = {**base, "object": "chat.completion", "choices": [{"index": 0,
                "message": {"role": "assistant", "content": text, "tool_calls": [{"id": "call1", "type": "function", "function": {"name": "lookup", "arguments": arguments}}]}, "finish_reason": "tool_calls"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}}
            events = [{**base, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"content": "Начало "}, "finish_reason": None}]}]
            events += [{**base, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"content": character}, "finish_reason": None}]} for character in tokens[0]]
            events += [{**base, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"tool_calls": [{"index": 0, "id": "call1" if index == 0 else None, "type": "function", "function": {"name": "lookup" if index == 0 else None, "arguments": character}}]}, "finish_reason": None}]} for index, character in enumerate(arguments)]
            events += [{**base, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}], "usage": result["usage"]}]
        else:
            result = {"id": "resp_synthetic", "object": "response", "created_at": 1, "status": "completed", "model": payload["model"], "error": None, "incomplete_details": None,
                "output": [{"id": "msg1", "type": "message", "status": "completed", "role": "assistant", "content": [{"type": "output_text", "text": text, "annotations": []}]},
                           {"id": "fc1", "type": "function_call", "status": "completed", "call_id": "call1", "name": "lookup", "arguments": arguments}],
                "usage": {"input_tokens": 10, "output_tokens": 10, "total_tokens": 20}}
            result.update(instructions=payload.get("instructions"), max_output_tokens=128,
                          parallel_tool_calls=True, tool_choice="auto", tools=payload.get("tools", []),
                          reasoning=None, store=False, previous_response_id=None, metadata={},
                          temperature=1.0, top_p=1.0, text={"format": {"type": "text"}},
                          truncation="disabled", user=None)
            # Reuse established native event shapes; split only external deltas.
            events = []
            for event in _shapes.responses_events(result):
                if event["type"] == "response.output_text.delta":
                    events += [{**event, "delta": part} for part in ["Начало ", *tokens[0]]]
                elif event["type"] == "response.function_call_arguments.delta":
                    events += [{**event, "delta": part} for part in arguments]
                else:
                    events.append(event)
            events = [{**event, "sequence_number": index} for index, event in enumerate(events)]
        if not payload.get("stream"):
            self.server.provider_responses.append(copy.deepcopy(result))
            return self.send_json(200, result)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            for event in events:
                event_name = "event: " + event["type"] + "\n" if "type" in event else ""
                self.wfile.write((event_name + "data: " + json.dumps(event, ensure_ascii=False) + "\n\n").encode("utf-8"))
                self.wfile.flush()
                is_first = (event.get("type") == "response.output_text.delta" and event["delta"] == "Начало ") or (
                    event.get("choices") and event["choices"][0]["delta"].get("content") == "Начало ")
                if is_first and not self.server.release.wait(8):
                    return
            if self.path.endswith("chat/completions"):
                self.wfile.write(b"data: [DONE]\n\n")
            self.server.provider_completed = True
        except (BrokenPipeError, ConnectionResetError):
            pass
