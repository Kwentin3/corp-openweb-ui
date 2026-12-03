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
from functools import lru_cache

from fastapi import HTTPException, Request
from litellm.proxy._types import UserAPIKeyAuth
import hashlib
from anonymizer_context import MARKER


PERSON = "Иван Петров"
COMPANY = 'ООО "Ромашка"'
ONE_C_COMPANY = 'ООО "Лунный Тест"\\Папка\nСтрока'
ONE_C_STANDARD = "44444444-4444-4444-8444-444444444444"
ONE_C_SOURCE = ONE_C_COMPANY + "\nОтветственный: " + PERSON
ONE_C_HASH = hashlib.sha256(ONE_C_SOURCE.encode("utf-8")).hexdigest()
KNOWN_INN = "7701234560"  # Synthetic checksum-valid format, not an identity.
KEY = "sk-goal623-synthetic-key"
KEY_OPTOUT = "sk-goal623-synthetic-key-optout"
TEAM_OPTOUT = "sk-goal623-synthetic-team-optout"
KEY_USER_IMAGE = "sk-goal623-synthetic-user-image"
KEY_MASKED_IMAGE = "sk-goal623-synthetic-masked-office-image"
KEY_DOCUMENT_OCR = "sk-goal623-synthetic-document-ocr"
IMAGE_URL = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII="
TOKEN = "goal623-synthetic-detector-token-32bytes"
SECRET = "goal623-synthetic-hmac-secret-at-least32bytes"


def fixture_detector_spans(text, *, ad_hoc_recognizers=(), context=(), base_ner=True):
    """Fixed external-detector contract examples, not a production field parser."""
    candidates = [("PERSON", PERSON), ("ORGANIZATION", COMPANY), ("ORGANIZATION", ONE_C_COMPANY), ("INN_RU", KNOWN_INN)] if base_ner else []
    if base_ner and list(context) == ["ИНН"] and text == "77ОО 1234 56":
        candidates.append(("INN_RU", text))  # Exact positive-context API regression example.
    candidates += [(entry["supported_entity"], value) for entry in ad_hoc_recognizers for value in entry["deny_list"]]
    spans = []
    for entity, value in set(candidates):
        # Two exact golden inputs represent the detector owner's negative case.
        # PERSON/ORG are never exempted by the numeric field context.
        if entity in ("INN", "INN_RU") and value == KNOWN_INN and (
            (list(context) == ["Код заказа"] and text == KNOWN_INN)
            or text == "Код заказа: " + KNOWN_INN
        ):
            continue
        start = 0
        while (start := text.find(value, start)) >= 0:
            spans.append(dict(start=start, end=start + len(value), entity_type=entity, score=1.0))
            start += len(value)
    return spans


async def fixture_auth(request: Request, api_key: str) -> UserAPIKeyAuth:
    if api_key not in (KEY, KEY_OPTOUT, TEAM_OPTOUT, KEY_USER_IMAGE, KEY_MASKED_IMAGE, KEY_DOCUMENT_OCR):
        raise HTTPException(status_code=401, detail="Synthetic fixture key required")
    auth = UserAPIKeyAuth(api_key=KEY, user_id="shared-synthetic-payer",
                         models=["*"], request_route=request.url.path)
    body = await request.json() if request.method == "POST" else {}
    if api_key == KEY_OPTOUT:
        auth.metadata = {"disable_global_guardrails": True}
    if api_key == TEAM_OPTOUT:
        auth.team_metadata = {"opted_out_global_guardrails": ["corporate-anonymizer"]}
    _managed_policy()(body, auth)
    stamp_fixture_scope(auth, body.get("tools", []))
    if api_key == KEY_DOCUMENT_OCR:
        # Fixed server-authenticated service exception; never from caller data.
        auth._fixture_anonymizer_scope["service_operation"] = "document_ocr"
    if api_key in (KEY_USER_IMAGE, KEY_MASKED_IMAGE):
        # Fixed authenticated fixture principals substitute the source-owner
        # boundary. Never grant a hash read from caller metadata/body.
        bucket = "user_original_sha256" if api_key == KEY_USER_IMAGE else "masked_office_sha256"
        auth._fixture_anonymizer_scope["images"] = {bucket: [hashlib.sha256(IMAGE_URL.encode()).hexdigest()]}
    return auth


def fixture_digest(schema):
    spec = schema.get("function", schema)
    normalized = {"name": spec["name"], "description": spec.get("description", ""),
                  "parameters": spec.get("parameters", {}), "strict": spec.get("strict", False)}
    return hashlib.sha256(json.dumps(normalized, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def stamp_fixture_scope(auth, tools=(), *, actor="native-test-user", context="native-test-root"):
    operations = {}
    for schema in tools:
        spec = schema.get("function", schema)
        if spec.get("name") in ("research", "lookup"):
            operations[spec["name"]] = {"operation": "research_search", "tool_id": "builtin:search_web",
                                        "schema_digest": fixture_digest(schema)}
    auth._fixture_anonymizer_scope = {"schema": 1, "actor_id": actor, "context_id": context,
        "root_chat_id": context, "category": "personal", "service_operation": None,
        "operations": operations, "url_hashes": []}
    auth.authenticated_by_custom_auth = True
    return auth


fixture_auth.anonymizer_context = lambda auth: copy.deepcopy(getattr(auth, "_fixture_anonymizer_scope", None))
fixture_auth.anonymizer_tool_digest = fixture_digest


def one_c_payload(*, standards=False, cycle="33333333-3333-4333-8333-333333333333", attempt=1, with_evidence=True):
    """Author snapshot #629 replay, not imported/verified middleware source."""
    question = "Найди стандарт для " + ONE_C_COMPANY
    context = {"history": [{"role": "user", "content": PERSON + " проверяет " + ONE_C_COMPANY}],
               "evidence": [{"request": {"operation": "skill_read", "skill": "skynet-standards", "action": "search", "search": ONE_C_COMPANY},
                             "result": {"standards": [{"id": ONE_C_STANDARD, "title": ONE_C_COMPANY,
                                                       "source_hash": ONE_C_HASH, "source": ONE_C_SOURCE}], "limited": False}}]}
    if not with_evidence:
        context["evidence"] = []
    response_id = f"22222222-2222-4222-8222-{attempt:012d}"
    user_id = f"11111111-1111-4111-8111-{attempt:012d}"
    payload = {"model": "synthetic-chat", "messages": [
        {"role": "system", "content": "Верни JSON answer, request или requests. Данные:\n" + json.dumps(context, ensure_ascii=False)},
        {"role": "user", "content": question}], "stream": False, "chat_id": cycle, "id": response_id,
        "user_message": {"id": user_id, "parentId": None, "childrenIds": [response_id], "role": "user",
                         "content": question, "timestamp": 1800000000, "models": ["synthetic-chat"]},
        "background_tasks": {"title_generation": False, "tags_generation": False, "follow_up_generation": False}}
    if standards:
        payload.update(tools=[], tool_ids=[], tool_choice="none", max_completion_tokens=8192)
    return payload


def one_c_command(payload, form):
    system = next(message["content"] for message in payload["messages"] if "Данные:\n" in (message.get("content") or ""))
    context, _ = json.JSONDecoder().raw_decode(system.split("Данные:\n", 1)[1])
    standard = (context["evidence"][0]["result"]["standards"][0] if context["evidence"] else
                {"title": next(message["content"] for message in payload["messages"] if message["role"] == "user").split("Найди стандарт для ", 1)[1]})
    if form == "answer":
        return {"answer": standard["source"]}
    request = {"operation": "skill_read", "skill": "skynet-standards", "action": "search", "search": standard["title"]}
    if form == "request":
        return {"request": request}
    return {"requests": [request, {"operation": "skill_read", "skill": "skynet-standards", "action": "read", "id": standard["id"]}]}


@lru_cache(maxsize=1)
def _managed_policy():
    # Reuse the production auth owner's decision; this fixture still substitutes
    # the external identity/DB boundary and is not a production-DB E2E claim.
    from litellm.proxy.types_utils.utils import get_instance_fn
    config = Path(__file__).resolve().parents[2] / "deploy/openwebui-budgets/config.yaml"
    return get_instance_fn("litellm_auth.gateway_auth", config_file_path=str(config)).anonymizer_require_guardrails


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

    def do_GET(self):
        if len(self.server.get_paths) >= 32:
            return self.send_json(503, {"error": "Synthetic discovery request limit"})
        self.server.get_paths.append(self.path)
        if self.path == "/v1/models":
            return self.send_json(200, {"object": "list", "data": [
                {"id": name, "object": "model", "created": 1, "owned_by": "synthetic"}
                for name in ("gpt-4o-mini", "gpt-4.1-mini", "gpt-4.1-nano", "gpt-4o", "gpt-4o-2024-08-06")
            ]})
        return self.send_json(404, {"error": "Unknown synthetic discovery endpoint"})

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
            self.server.detector_batches.append(copy.deepcopy(payload))
            def analyze(text):
                return fixture_detector_spans(text, ad_hoc_recognizers=payload.get("ad_hoc_recognizers", []),
                                              context=payload.get("context", []))
            texts = payload["text"]
            return self.send_json(200, [analyze(text) for text in texts] if isinstance(texts, list) else analyze(texts))
        if self.path not in ("/v1/chat/completions", "/v1/responses"):
            return self.send_json(404, {"error": "Unknown synthetic endpoint"})
        self.server.provider_requests.append(copy.deepcopy(payload))
        self.server.provider_paths.append(self.path)
        model = payload.get("model")
        if getattr(self.server, "one_c_form", None):
            content = json.dumps(one_c_command(payload, self.server.one_c_form), ensure_ascii=False)
            if getattr(self.server, "one_c_fenced", False):
                content = "```json\n" + content + "\n```"
            result = {"id": "chatcmpl-synthetic-1c", "object": "chat.completion", "created": 1, "model": model,
                      "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
                      "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}}
            self.server.provider_responses.append(copy.deepcopy(result))
            return self.send_json(200, result)
        if model == "gpt-4o" or (model == "gpt-4o-2024-08-06" and self.server.retry_counts.get(model, 0) == 0):
            self.server.retry_counts[model] = self.server.retry_counts.get(model, 0) + 1
            return self.send_json(503, {"error": {"message": "Synthetic retry/fallback failure", "type": "server_error"}})
        if getattr(self.server, "echo_original_service", False):
            result = {"id": "chatcmpl-synthetic-ocr", "object": "chat.completion", "created": 1,
                      "model": model, "choices": [{"index": 0,
                          "message": {"role": "assistant", "content": PERSON + " " + COMPANY},
                          "finish_reason": "stop"}],
                      "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}}
            self.server.provider_responses.append(copy.deepcopy(result))
            return self.send_json(200, result)
        tokens = list(dict.fromkeys(match.group() for match in MARKER.finditer(json.dumps(payload))
                                    if match["kind"] in ("PER", "ORG")))
        if len(tokens) != 2:
            return self.send_json(400, {"error": "Expected two masked synthetic entities"})
        text = "Начало " + tokens[0]
        arguments = json.dumps({"query": tokens[1]})
        if getattr(self.server, "echo_inn", False):
            # This synthetic model echoes the actual masked provider input,
            # allowing the native post-hook to prove exact OCR restoration.
            inn = {match.group() for match in MARKER.finditer(json.dumps(payload)) if match["kind"] == "INN"}
            if len(inn) != 1:
                return self.send_json(400, {"error": "Expected one completely masked INN"})
            text = inn.pop()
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
            self.server.provider_completed = True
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
