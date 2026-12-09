"""Fixed external leaves for the isolated saved-chat receipt qualification.

Run in the pinned gateway artifact; never load this module in production.
Native HTTP routes, configured gateway_auth, native key policy and guardrail
callbacks remain real. Only financial row reads and external HTTP IO are fixed.
The Docker supervisor owns process/network/memory limits and final cleanup.
"""
from __future__ import annotations

import argparse
import asyncio
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, quote, urlsplit

PERSON = "Иван Петров"
PERSON_DATV = "Ивану Петрову"
COMPANY = 'ООО "Ромашка"'
COMPANY_GUILLEMETS = 'ООО «Ромашка»'
OPAQUE = "synthetic-issued-reasoning-on-protected-input-623"
SECRET = "goal623-isolated-saved-chat-secret-at-least32bytes"
MAPPING_SECRET = "goal623-isolated-distinct-mapping-secret-at-least32bytes"
TOKEN = "goal623-isolated-detector-token-at-least32bytes"
USER = "62100000-0000-4000-8000-000000000001"
SERVICE_PAYER = "62100000-0000-4000-8000-000000000004"
MODELS = ("saved-chat-cc", "saved-chat-responses")
TOOL_NAME = "receipt_artifact"
ARTIFACT_TEXT = "Accepted native artifact 623630."
RESEARCH_COMPANY = "ООО «Тестовый Партнёр»"
RESEARCH_RECIPIENT = "Ольга Смирнова"
RESEARCH_HOST = "research-source.example.invalid"
RESEARCH_URL = "https://" + RESEARCH_HOST + "/publication?person=" + quote(PERSON, safe="") + "&company=" + quote(RESEARCH_COMPANY, safe="")
RESEARCH_DETAIL_URL = "https://" + RESEARCH_HOST + "/detail?recipient=" + quote(RESEARCH_RECIPIENT, safe="")
RESEARCH_FACT = "Договор поставки РК-204; Иван Петров — поставщик, Ольга Смирнова — получатель. Срок поставки 12.05.2027."


def office_protocol_bindings(sessions):
    """Digest-only projection from the gateway's existing Session authority."""
    from employee_budget_provenance import execution_arguments_digest
    rows = []
    for session in list(sessions):
        for call in list(session.raw_calls.values()):
            if len(rows) >= 64:
                raise AssertionError("Bounded Office protocol projection exceeded")
            rows.append({"actor_id": session.actor, "root_chat_id": session.context,
                "producer": copy.deepcopy(call["producer"]), "call_id": call["call_id"], "name": call["name"],
                "raw_arguments_sha256": execution_arguments_digest(json.loads(call["raw_arguments"])),
                "served_arguments_sha256": call["served_arguments_sha256"]})
    return rows


def contains_native_fixture_original(value):
    """Read actual JSON string values, including nested JSON tool arguments."""
    if isinstance(value, str):
        if any(original in value for original in (PERSON, COMPANY, COMPANY_GUILLEMETS)):
            return True
        try:
            decoded = json.loads(value)
        except (ValueError, TypeError):
            return False
        return decoded != value and contains_native_fixture_original(decoded)
    if isinstance(value, dict):
        return any(contains_native_fixture_original(key) or contains_native_fixture_original(item) for key, item in value.items())
    if isinstance(value, list):
        return any(contains_native_fixture_original(item) for item in value)
    return False

if os.environ.get("GOAL623_NATIVE_LOG_CAPTURE"):
    from litellm.integrations.custom_logger import CustomLogger

    class NativeCapture(CustomLogger):
        """Observe native logger inputs; never transform a served SDK object."""
        message_logging = True

        async def async_log_success_event(self, kwargs, response_obj, start_time, end_time):
            value = response_obj.model_dump() if hasattr(response_obj, "model_dump") else response_obj
            with Path(os.environ["GOAL623_NATIVE_LOG_CAPTURE"]).open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"raw_sdk": value, "standard_logging_object": kwargs.get("standard_logging_object")},
                                        ensure_ascii=False, default=str) + "\n")

    capture = NativeCapture()


class Boundary(BaseHTTPRequestHandler):
    """No real credentials, discovery, paid destination or model inference."""
    def log_message(self, *args):
        pass

    def send_json(self, value, status=200):
        raw = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/observation":
            logging_path = Path(os.environ["GOAL623_NATIVE_LOG_CAPTURE"])
            observation = {"requests": self.server.requests,
                                   "detector_batches": self.server.detector_batches,
                                   "auth_reads": self.server.auth_reads,
                                   "raw_sdk": self.server.raw_sdk,
                                   "research_queries": self.server.research_queries,
                                   "research_decisions": self.server.research_decisions,
                                   "protection_observations": self.server.protection_observations,
                                   "metadata_shapes": self.server.metadata_shapes,
                                   "pid": os.getpid(), "process_start_ticks": Path("/proc/self/stat").read_text().split()[21],
                                   "contexts": self.server.context_observations,
                                   "removals": self.server.context_removals, "crypto": self.server.crypto,
                                   "resource_peaks": {name: (Path("/sys/fs/cgroup") / name).read_text().strip()
                                       for name in ("memory.peak", "pids.peak") if (Path("/sys/fs/cgroup") / name).exists()},
                                   "native_logging": [json.loads(line) for line in logging_path.read_text(encoding="utf-8").splitlines()]
                                       if logging_path.exists() else []}
            if getattr(self.server, "native_office", False):
                observation["office_protocol_bindings"] = self.server.office_protocol_bindings()
                (self.server.evidence.parent / "office-protocol-bindings.safe.json").write_text(
                    json.dumps(observation["office_protocol_bindings"], indent=2), encoding="utf-8")
            return self.send_json(observation)
        if urlsplit(self.path).path == "/research/search":
            if len(self.server.research_queries) >= 3:
                return self.send_json({"error": "Search leaf call bound exceeded"}, 503)
            query = parse_qs(urlsplit(self.path).query).get("q", [""])[0]
            self.server.research_queries.append(query)
            return self.send_json({"results": [{"title": PERSON + " — " + RESEARCH_COMPANY,
                "url": RESEARCH_URL, "content": "NATIVE_RESEARCH_SEARCH_RESULT " + RESEARCH_FACT,
                "score": 1.0}]})
        return self.send_json({"error": "Unknown isolated boundary"}, 404)

    def do_POST(self):
        size = int(self.headers.get("Content-Length", 0))
        office_response = getattr(self.server, "native_office", False) and self.path == "/v1/responses"
        # One checked 8 MiB Office PNG takes <= 11,184,812 base64 bytes;
        # the selected native context/schema envelope has 1,398,100 bytes left.
        limit = 12 * 1024 * 1024 if office_response else 512 * 1024
        if getattr(self.server, "native_office", False) and self.path.startswith("/v1/"):
            if len(self.server.admissions) < 32:
                self.server.admissions.append({"path": self.path, "content_length": size,
                    "limit": limit, "admitted": 0 < size <= limit})
                (self.server.evidence.parent / "request-admissions.safe.json").write_text(
                    json.dumps(self.server.admissions, indent=2), encoding="utf-8")
        if not 0 < size <= limit:
            return self.send_json({"error": "Bounded input required"}, 413)
        raw_body = self.rfile.read(size)
        value = json.loads(raw_body)
        if self.path == "/recovery-control" and self.server.recovery:
            if value.get("action") == "miss_company":
                self.server.miss_company = True
                (self.server.evidence.parent / "recovery-leaf.json").write_text('{"miss_company":true}')
                return self.send_json({"miss_company": True, "pid": os.getpid()})
            if value.get("action") == "restart":
                (self.server.evidence.parent / "restart.request").write_text(str(os.getpid()))
                return self.send_json({"restarting": True, "pid": os.getpid(),
                    "process_start_ticks": Path("/proc/self/stat").read_text().split()[21]})
            return self.send_json({"error": "Unknown isolated recovery control"}, 400)
        if self.path == "/analyze":
            if self.headers.get("Authorization") != "Bearer " + TOKEN:
                return self.send_json({"error": "Fixed detector bearer required"}, 401)
            limits = (getattr(self.server, "catalog", None) or {}).get("detector_limits")
            if limits:
                batches = [*self.server.detector_batches, value]
                characters = sum(len(text) for batch in batches for text in
                    (batch["text"] if isinstance(batch["text"], list) else [batch["text"]]))
                if len(batches) > limits["http_calls"] or characters > limits["text_characters"]:
                    return self.send_json({"error": "Fixed detector case bound exceeded"}, 413)
            self.server.detector_batches.append(copy.deepcopy(value))
            def analyze(text):
                candidates = {("PERSON", PERSON)}
                if getattr(self.server, "native_office", False) and "NATIVE_CHILD_OFFICE_FORMATS" in text:
                    from prove_native_office_delegate import FORMAT_FACTS
                    candidates.update((kind, original) for _, kind, original in FORMAT_FACTS)
                if self.server.native_child is None:
                    candidates.update((("PERSON", RESEARCH_RECIPIENT), ("ORGANIZATION", RESEARCH_COMPANY)))
                else:
                    candidates.update({("ORGANIZATION", COMPANY), ("ORGANIZATION", COMPANY_GUILLEMETS)})
                if getattr(self.server, "catalog", None):
                    candidates.update({("ORGANIZATION", COMPANY), ("ORGANIZATION", COMPANY_GUILLEMETS)})
                if self.server.recovery:
                    candidates.add(("PERSON", PERSON_DATV))
                    if not self.server.miss_company:
                        candidates.add(("ORGANIZATION", COMPANY))
                if self.server.recovery or getattr(self.server, "native_office", False):
                    candidates.update((entry["supported_entity"], original)
                        for entry in value.get("ad_hoc_recognizers") or [] for original in entry["deny_list"])
                return [{"start": match.start(), "end": match.end(), "entity_type": kind, "score": 1.0}
                        for kind, original in sorted(candidates) for match in re.finditer(re.escape(original), text)]
            texts = value["text"]
            return self.send_json([analyze(text) for text in texts] if isinstance(texts, list) else analyze(texts))
        catalog = getattr(self.server, "catalog", None)
        catalog_wire = catalog_provider_wire(self.path) if catalog else None
        if self.path not in ("/v1/chat/completions", "/v1/responses") and not catalog_wire:
            return self.send_json({"error": "Unknown isolated provider route"}, 404)
        research = "RESEARCH_NATIVE_" in json.dumps(value, ensure_ascii=False)
        if len(self.server.requests) >= (catalog["provider_call_cap"] if catalog else 12 if research else 24):
            return self.send_json({"error": "Provider call bound exceeded"}, 503)
        self.server.requests.append({"path": self.path, "body": copy.deepcopy(value)})
        self.server.evidence.write_text(json.dumps(self.server.requests, ensure_ascii=False, indent=2), encoding="utf-8")
        raw = json.dumps(value, ensure_ascii=False)
        # The provider copies the actual marker from its actual protected input.
        marker = re.search(r"\[\[[^\[\]\n]+\]\]", raw)
        if PERSON in raw or marker is None or self.server.recovery and any(original in raw for original in (COMPANY, PERSON_DATV)):
            return self.send_json({"error": "Actual protected provider input absent"}, 400)
        if catalog:
            # Only the HTTP provider leaf is fixed. Native provider-specific
            # LiteLLM transforms, gateway auth, guardrail and codec still run.
            text = "CATALOG_RESULT " + marker.group() + " CATALOG_TAIL_623"
            latest_user = next((message.get("content", "") for message in reversed(value.get("messages", []))
                                if message.get("role") == "user"), "")
            warmup = "CATALOG_WARMUP_623" in str(latest_user) and "CATALOG_CONTEXT_623" not in str(latest_user)
            tool = None
            if warmup:
                text = "CATALOG_HISTORY_ASSISTANT_623 " + marker.group()
                if not any(message.get("role") == "tool" for message in value.get("messages", [])):
                    advertised = {item.get("function", item).get("name") for item in value.get("tools", [])}
                    if "my_budget" not in advertised:
                        return self.send_json({"error": "Actual configured warmup Tool schema absent"}, 400)
                    tool = "my_budget"
            # This catalogue phase is sequential; native middleware awaits
            # follow-up/title/tags in order. The verified service scope, never
            # prompt wording or a caller flag, selects the fixed response shape.
            scope = self.server.protection_observations[-1].get("scope", {}) if self.server.protection_observations else {}
            if scope.get("category") == "api":
                # Reuse the API leaf only for this actual signed same-caller scope.
                text = "Принято: " + marker.group()
                advertised = {item.get("function", item).get("name") for item in value.get("tools", [])}
                if (scope.get("operations", {}).get("api_command", {}).get("operation") == "client_return"
                        and "api_command" in advertised):
                    messages = value.get("messages", value.get("input", []))
                    last = next((message for message in reversed(messages)
                                 if message.get("role") in ("user", "assistant", "tool")
                                 or message.get("type") in ("function_call", "function_call_output")), {})
                    caller_result = (last.get("content") if last.get("role") == "tool" else
                                     last.get("output") if last.get("type") == "function_call_output" else None)
                    if caller_result is None:
                        tool = "api_command"
                    else:
                        # Echo the actual protected caller result, not an original/map oracle.
                        json.loads(caller_result)
                        if "REJECT_ROUND2" in caller_result:
                            return self.send_json({"error": {"message": "Fixed isolated second-round refusal",
                                "type": "server_error"}}, 503)
                        text = caller_result
            task = scope.get("service_task")
            result_field = {"title_generation": "title", "tags_generation": "tags",
                            "follow_up_generation": "follow_ups", "query_generation": "queries"}.get(task)
            if result_field:
                text = json.dumps({result_field: text if task == "title_generation" else [text]}, ensure_ascii=False)
            if contains_native_fixture_original(value):
                return self.send_json({"error": "Catalog input contains an original fixture entity"}, 400)
            if catalog_wire == "anthropic":
                return self.catalog_anthropic(value, text)
            if catalog_wire == "gemini":
                return self.catalog_gemini(value, text)
            if self.path == "/v1/responses":
                return self.send_responses(value, text, tool)
            return self.chat(value, text, tool)
        if self.server.native_child is not None:
            if self.path != "/v1/responses" or contains_native_fixture_original(value):
                return self.send_json({"error": "Native child fixed provider requires protected Responses input"}, 400)
            if office_response:
                (self.server.evidence.parent / f"provider-request-{len(self.server.requests):02}.json").write_bytes(raw_body)
            response = asyncio.run(self.server.native_child.request("POST", "http://fixed.invalid/v1/responses", json.dumps(value)))
            self.send_response(response.status)
            self.send_header("Content-Type", response.headers["Content-Type"])
            self.send_header("Content-Length", str(len(response.raw)))
            self.end_headers()
            self.wfile.write(response.raw)
            return
        text = "Принято: " + marker.group()
        tools = value.get("tools") or []
        messages = value.get("messages", value.get("input", []))
        mode = json.dumps(next((message.get("content") for message in reversed(messages)
            if message.get("role") == "user"), ""), ensure_ascii=False)
        tool_result = any(m.get("role") == "tool" or m.get("type") == "function_call_output" for m in messages)
        tool_name = None
        if tools and not tool_result:
            spec = tools[0].get("function", tools[0])
            tool_name = spec["name"]
        if "RESEARCH_NATIVE_" in raw:
            text, tool_name = self.research_reply(value)
            self.server.research_decisions.append({"path": self.path, "decision": copy.deepcopy(tool_name), "text": text})
        if self.server.recovery:
            if any(flag in mode for flag in ("RECOVERY_TOOL_SEED", "RECOVERY_AMBIGUOUS_SEED")):
                assert any(tool.get("name", tool.get("function", {}).get("name")) == "search_web" for tool in tools)
                tool_name = "search_web"
            else:
                tool_name = None
        # First native Tool round is accepted. A later provider transport error
        # gives a real terminal round2 failure without inventing bad receipts.
        if tool_result and "REJECT_ROUND2" in raw:
            return self.send_json({"error": {"message": "Fixed isolated second-round refusal", "type": "server_error"}}, 503)
        if self.path == "/v1/chat/completions":
            return self.chat(value, text, tool_name)
        return self.send_responses(value, text, tool_name, mode)

    def catalog_anthropic(self, payload, text):
        result = {"id": "msg_catalog_623", "type": "message", "role": "assistant",
                  "model": payload["model"], "content": [{"type": "text", "text": text}],
                  "stop_reason": "end_turn", "stop_sequence": None,
                  "usage": {"input_tokens": 10, "output_tokens": 5}}
        if not payload.get("stream"):
            return self.send_json(result)
        return self.sse([
            {"type": "message_start", "message": {**result, "content": [], "stop_reason": None,
                "usage": {"input_tokens": 10, "output_tokens": 0}}},
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
            {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                "usage": {"output_tokens": 5}},
            {"type": "message_stop"}])

    def catalog_gemini(self, payload, text):
        result = {"candidates": [{"content": {"role": "model", "parts": [{"text": text}]},
                    "finishReason": "STOP", "index": 0, "safetyRatings": []}],
                  "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5,
                    "totalTokenCount": 15}, "modelVersion": "fixed-catalog-http-leaf"}
        if ":streamGenerateContent" in self.path:
            return self.sse([result])
        return self.send_json(result)

    def research_reply(self, payload):
        """Fixed model leaf chooses only from its actual protected input/tools."""
        strings, objects = [], []
        def walk(value):
            if isinstance(value, dict):
                objects.append(value)
                for child in value.values():
                    walk(child)
            elif isinstance(value, list):
                for child in value:
                    walk(child)
            elif isinstance(value, str):
                strings.append(value)
                if value.startswith(("{", "[")):
                    try:
                        decoded = json.loads(value)
                    except ValueError:
                        return
                    if not isinstance(decoded, str):
                        walk(decoded)
        walk(payload.get("messages", payload.get("input", [])))
        raw = "\n".join(strings)
        persons = list(dict.fromkeys(re.findall(r"\[\[PER:[^\[\]\n]+\]\]", raw)))
        companies = list(dict.fromkeys(re.findall(r"\[\[ORG:[^\[\]\n]+\]\]", raw)))
        suppliers = re.findall(r"поставщике\s+(\[\[PER:[^\[\]\n]+\]\])", raw)
        recipients = re.findall(r"получатель\s+(\[\[PER:[^\[\]\n]+\]\])", raw)
        if len(persons) < 2 or not companies or not suppliers or not recipients or suppliers[-1] == recipients[-1]:
            return "ERROR: complete protected research participants absent", None
        persons = [suppliers[-1], recipients[-1]]
        query = f"Публикации {persons[0]} о {companies[0]}; договор поставки РК-204, получатель {persons[1]}, срок 12.05.2027"
        legacy = "RESEARCH_NATIVE_LEGACY" in raw
        if legacy and "NATIVE_RESEARCH_" not in raw:
            return json.dumps({"queries": [query]}, ensure_ascii=False), None
        advertised = {item.get("function", item).get("name") for item in payload.get("tools", [])}
        url_markers = list(dict.fromkeys(re.findall(r"\[\[DAT:[^\[\]\n]+\]\]", raw)))
        search_links = [item["link"] for item in objects if isinstance(item.get("link"), str)
                        and "NATIVE_RESEARCH_SEARCH_RESULT" in json.dumps(item, ensure_ascii=False)]
        page_links = [url for item in objects if "NATIVE_RESEARCH_PAGE_PRIMARY" in str(item.get("content", ""))
                      for url in item.get("links", []) if isinstance(url, str)]
        if "RESEARCH_NATIVE_DIRECT_NEGATIVE" in raw:
            if "fetch_url" not in advertised:
                return "ERROR: actual native fetch schema absent", None
            if "NATIVE_RESEARCH_PAGE_DETAIL" in raw:
                return "", ("fetch_url", {"url": "https://" + RESEARCH_HOST + "/unapproved?person=" + persons[0]})
            selected = next(iter(page_links if "NATIVE_RESEARCH_PAGE_PRIMARY" in raw else url_markers), None)
            return ("", ("fetch_url", {"url": selected})) if selected else ("ERROR: source URL absent", None)
        if not legacy and "NATIVE_RESEARCH_SEARCH_RESULT" not in raw:
            if "search_web" not in advertised:
                return "ERROR: actual native search schema absent", None
            return "", ("search_web", {"query": query})
        if not legacy and "NATIVE_RESEARCH_PAGE_PRIMARY" not in raw:
            selected = next(iter(search_links), None)
            if "fetch_url" not in advertised or selected is None:
                return "ERROR: actual native fetch schema/source absent", None
            return "", ("fetch_url", {"url": selected})
        return (f"Итог РК-204: поставщик {persons[0]}, получатель {persons[1]}, организация {companies[0]}. "
                "Проверенный срок поставки 12.05.2027.", None)

    def sse(self, events):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for event in events:
            self.wfile.write(("data: " + (event if isinstance(event, str) else json.dumps(event, ensure_ascii=False)) + "\n\n").encode())
            self.wfile.flush()

    def chat(self, payload, text, tool):
        if isinstance(tool, tuple):
            tool, arguments = tool[0], json.dumps(tool[1], ensure_ascii=False)
        else:
            arguments = json.dumps({"command": text + ' "quoted" \\folder\nline'}, ensure_ascii=False) if tool == "api_command" else "{}"
        research = "RESEARCH_NATIVE_" in json.dumps(payload, ensure_ascii=False)
        suffix = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
        if getattr(self.server, "catalog", None):
            suffix += "_" + str(len(self.server.requests))
        call = {"id": "call_research_" + suffix if research else "call_saved_623", "type": "function", "function": {"name": tool, "arguments": arguments}}
        message = {"role": "assistant", "content": text, **({"tool_calls": [call]} if tool else {})}
        result = {"id": "chatcmpl-research-" + suffix if research or getattr(self.server, "catalog", None) else "chatcmpl-saved-623", "object": "chat.completion", "created": 1,
                  "model": payload["model"], "choices": [{"index": 0, "message": message,
                  "finish_reason": "tool_calls" if tool else "stop"}],
                  "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}
        if not payload.get("stream"):
            return self.send_json(result)
        base = {key: result[key] for key in ("id", "created", "model")}
        def chunk(delta, finish=None):
            return {**base, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
        events = [chunk({"role": "assistant"}), chunk({"content": text})]
        if tool:
            events.append(chunk({"tool_calls": [{"index": 0, **call}]}))
        events += [chunk({}, "tool_calls" if tool else "stop"), {**chunk({}), "choices": [], "usage": result["usage"]}, "[DONE]"]
        return self.sse(events)

    def send_responses(self, payload, text, tool, mode=""):
        if isinstance(tool, tuple):
            tool, arguments = tool[0], json.dumps(tool[1], ensure_ascii=False)
        else:
            arguments = json.dumps({"command": text + ' "quoted" \\folder\nline'}, ensure_ascii=False) if tool == "api_command" else "{}"
        research = "RESEARCH_NATIVE_" in json.dumps(payload, ensure_ascii=False)
        suffix = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
        if getattr(self.server, "catalog", None):
            suffix += "_" + str(len(self.server.requests))
        message = {"type": "message", "id": "msg_research_" + suffix if research or getattr(self.server, "catalog", None) else "msg_saved_623", "role": "assistant", "status": "completed",
                   "content": [{"type": "output_text", "text": text, "annotations": []}]}
        output = [message]
        if tool:
            output.append({"type": "function_call", "id": "fc_research_" + suffix if research else "fc_saved_623", "call_id": "call_research_" + suffix if research else "call_saved_623",
                           "name": tool, "arguments": arguments, "status": "completed"})
        raw = json.dumps(payload, ensure_ascii=False)
        if self.server.recovery and tool == "search_web":
            markers = re.findall(r"\[\[PER:[^\[\]]+\]\]", raw)
            org = re.search(r"\[\[ORG:[^\[\]]+\]\]", raw).group()
            nominal = next(marker for marker in markers if marker.split(":")[1] == "B")
            person = (next(marker for marker in markers if marker.split(":")[1] == "D")
                      if "RECOVERY_AMBIGUOUS_SEED" in mode else nominal[:-2] + "|datv]]")
            output[1]["call_id"] = "call_recovery_seed"
            output[1]["arguments"] = json.dumps({"query": "Покупатель " + person + "; компания " + org},
                                                  ensure_ascii=False, indent=2)
        catalog_reasoning = bool(getattr(self.server, "catalog", None)) and "CATALOG_TASK_SOURCE_623" not in raw
        if (self.server.recovery and "RECOVERY_REASONING_SEED" in mode) or catalog_reasoning:
            output.insert(0, {"type": "reasoning", "id": "rs_catalog_" + suffix if catalog_reasoning else "rs_recovery_623",
                "summary": [], "encrypted_content": OPAQUE + "-" + payload["model"] + "-" + suffix if catalog_reasoning else OPAQUE})
        result = {"id": "resp_research_" + suffix if research or catalog_reasoning else "resp_saved_623", "object": "response", "created_at": 1, "model": payload["model"],
                  "status": "completed", "output": output, "parallel_tool_calls": False,
                  "tool_choice": "auto", "tools": payload.get("tools", []),
                  "usage": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}}
        # Explicit nonstream provider terminals for the composition regression.
        # These are external HTTP leaves, never fabricated gateway receipts.
        if not payload.get("stream"):
            if "RESPONSE_INCOMPLETE" in raw:
                result["status"] = message["status"] = "incomplete"
                result["incomplete_details"] = {"reason": "max_output_tokens"}
            elif "RESPONSE_FAILED" in raw:
                result["status"] = "failed"
                result["error"] = {"code": "server_error", "message": text}
            elif "RESPONSE_ERROR" in raw:
                result["error"] = {"code": "server_error", "message": text}
            elif "RESPONSE_REFUSAL" in raw:
                message["content"] = [{"type": "refusal", "refusal": text}]
        if not payload.get("stream"):
            return self.send_json(result)
        events = [{"type": "response.created", "response": {**result, "status": "in_progress", "output": []}},
                  {"type": "response.output_item.added", "output_index": 0, "item": {**message, "status": "in_progress", "content": []}},
                  {"type": "response.content_part.added", "item_id": message["id"], "output_index": 0, "content_index": 0,
                   "part": {"type": "output_text", "text": "", "annotations": []}},
                  {"type": "response.output_text.delta", "item_id": message["id"], "output_index": 0, "content_index": 0, "delta": text},
                  {"type": "response.output_text.done", "item_id": message["id"], "output_index": 0, "content_index": 0, "text": text},
                  {"type": "response.content_part.done", "item_id": message["id"], "output_index": 0, "content_index": 0, "part": message["content"][0]},
                  {"type": "response.output_item.done", "output_index": 0, "item": message}]
        if (self.server.recovery and "RECOVERY_REASONING_SEED" in mode) or catalog_reasoning:
            reasoning = output[0]
            for event in events:
                if event.get("output_index") == 0:
                    event["output_index"] = 1
            events.insert(1, {"type": "response.output_item.added", "output_index": 0, "item": reasoning})
            events.append({"type": "response.output_item.done", "output_index": 0, "item": reasoning})
        if tool:
            call_index, call = next((index, item) for index, item in enumerate(output)
                                    if item.get("type") == "function_call")
            events += [{"type": "response.output_item.added", "output_index": call_index, "item": {**call, "status": "in_progress", "arguments": ""}},
                       {"type": "response.function_call_arguments.delta", "output_index": call_index, "item_id": call["id"], "delta": call["arguments"]},
                       {"type": "response.function_call_arguments.done", "output_index": call_index, "item_id": call["id"], "arguments": call["arguments"]},
                       {"type": "response.output_item.done", "output_index": call_index, "item": call}]
        events.append({"type": "response.completed", "response": result})
        for number, event in enumerate(events):
            event["sequence_number"] = number
        return self.sse(events)


CATALOG_ADMIN = "62100000-0000-4000-8000-000000000099"


def catalog_provider_wire(path):
    """Recognize only real provider HTTP paths on the existing isolated leaf."""
    path = urlsplit(path).path
    if path == "/v1/messages":
        return "anthropic"
    if re.fullmatch(r"/v1(?:alpha|beta)/models/[^/:]+:(?:streamGenerateContent|generateContent)", path):
        return "gemini"
    if path in ("/v1/chat/completions", "/v1/responses"):
        return "openai"
    return None


def load_catalog_fixture(path):
    """Private pinned input; full native rows, not a second runtime registry."""
    value = json.loads(path.read_text(encoding="utf-8"))
    assert value["version"] == 1 and value["scope"] == "engineering-fixed-http-leaves"
    assert 0 < value["provider_call_cap"] <= 128
    assert value.get("catalog_mode", "legacy") in {"legacy", "current"}
    for kind in ("models", "functions", "tools", "skills"):
        rows = value[kind]
        assert len(rows) <= 64 and len({row["id"] for row in rows}) == len(rows), kind
    aliases = value["gateway_models"]
    assert 0 < len(aliases) <= 32 and len({row["model_name"] for row in aliases}) == len(aliases)
    allowed = {"openai", "anthropic", "deepseek", "gemini"}
    for row in aliases:
        params = row["litellm_params"]
        assert params["model"].split("/", 1)[0] in allowed
        assert not {"api_key", "api_base", "base_url", "headers"}.intersection(params)
    return value


def catalog_gateway_models(catalog, local):
    """Supported api_base override retains every native provider adapter."""
    rows = copy.deepcopy(catalog["gateway_models"])
    for row in rows:
        row.pop("redacted_param_names", None)
        params = row["litellm_params"]
        provider = params["model"].split("/", 1)[0]
        params.update(api_key="synthetic-provider-key", api_base=local + "/v1beta" if provider == "gemini"
                      else local if provider == "anthropic" else local + "/v1")
        # Explicit fixed financial data, not removal of native price admission.
        row.setdefault("model_info", {}).update(input_cost_per_token=0.000001,
                                                output_cost_per_token=0.000001)
    return rows


async def serve_gateway(output, port, boundary_port, recovery=False, native_child=False, native_office=False, catalog=None):
    """Use native initialization and HTTP app; retain real auth decision code."""
    import litellm
    from litellm.proxy import proxy_server
    from litellm.proxy._types import UserAPIKeyAuth, LiteLLM_UserTable
    from litellm.proxy.auth import auth_checks, user_api_key_auth
    from litellm.repositories.verification_token_repository import VerificationTokenRepository
    from litellm.proxy.types_utils.utils import get_instance_fn
    import uvicorn
    import cryptography
    from cryptography.fernet import Fernet
    if catalog:
        provider_root = Path(litellm.__file__).parent
        expected = catalog["source_pins"]["provider_sources"]
        actual = {name: hashlib.sha256((provider_root / name).read_bytes()).hexdigest() for name in expected}
        (output / "catalog-provider-pins.safe.json").write_text(json.dumps({"expected": expected,
            "actual": actual, "matches": actual == expected}, indent=2), encoding="utf-8")
        if actual != expected:
            raise RuntimeError("Catalog provider owner differs from pinned source; no HTTP/model leaf started")
    primitive = Fernet(Fernet.generate_key())
    assert primitive.decrypt(primitive.encrypt(b"native-dependency")) == b"native-dependency"

    boundary = ThreadingHTTPServer(("0.0.0.0", boundary_port), Boundary)
    boundary.daemon_threads = True
    boundary.requests, boundary.detector_batches, boundary.auth_reads, boundary.raw_sdk = [], [], [], []
    boundary.research_queries = []
    boundary.research_decisions = []
    boundary.protection_observations = []
    boundary.metadata_shapes = []
    boundary.evidence = output / "provider-requests.json"
    if recovery and boundary.evidence.exists():
        boundary.requests = json.loads(boundary.evidence.read_text())
    boundary.recovery = recovery
    boundary.catalog = catalog
    boundary.native_child = None
    boundary.native_office, boundary.admissions = native_office, []
    if native_child:
        from prove_native_office_delegate import Proof
        boundary.native_child = Proof(SimpleNamespace(native_child=True))
    boundary.context_observations, boundary.context_removals = [], []
    boundary.crypto = {"version": cryptography.__version__, "native_fernet": True,
                       "mapping_key_distinct": MAPPING_SECRET != SECRET}
    boundary.miss_company = (output / "recovery-leaf.json").exists()
    thread = threading.Thread(target=boundary.serve_forever, daemon=True)
    thread.start()
    local = f"http://127.0.0.1:{boundary.server_port}"
    os.environ["OWUI_BUDGET_GATEWAY_SECRET"] = SECRET
    os.environ["OWUI_BUDGET_REQUIRE_PROVENANCE"] = "true"
    os.environ["GOAL623_NATIVE_LOG_CAPTURE"] = str(output / "native-logging.jsonl")
    model_rows = [(MODELS[0], "gpt-4o-mini", "chat"), (MODELS[1], "gpt-4.1-mini", "responses")]
    if native_child:
        model_rows += [("synthetic-office-lead", "gpt-4.1-mini", "responses"),
                       ("synthetic-generic-lead", "gpt-4o-mini", "responses"),
                       ("gpt-6.1-terra", "gpt-4.1", "responses")]
    config = {
        "model_list": [{"model_name": name, "litellm_params": {"model": "openai/" + backend,
            "api_key": "synthetic-provider-key", "api_base": local + "/v1", "store": False},
            "model_info": {"mode": mode}} for name, backend, mode in
            model_rows],
        "guardrails": [{"guardrail_name": "corporate-anonymizer", "litellm_params": {
            "guardrail": "guardrail.CorporateAnonymizer", "mode": ["pre_call", "post_call"], "default_on": True,
            "detector_url": local, "detector_token": TOKEN, "server_secret": MAPPING_SECRET, "allow_http_loopback": True}}],
        "general_settings": {"custom_auth": "litellm_auth.gateway_auth", "master_key": "sk-isolated-unused-master",
            "custom_auth_run_common_checks": True, "fail_closed_budget_enforcement": True,
            "store_prompts_in_spend_logs": False},
        "litellm_settings": {"num_retries": 0, "request_timeout": 15, "turn_off_message_logging": True,
            "block_requests_for_models_without_pricing": True, "callbacks": ["saved_chat_receipt_fixture.capture"]},
    }
    if catalog:
        config["model_list"] = catalog_gateway_models(catalog, local)
    if recovery:
        config["guardrails"][0]["litellm_params"].update(context_ttl=5, context_max_items=1)
    config_path = output / "gateway-config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    await proxy_server.initialize(config=str(config_path))
    guardrail_class = get_instance_fn("guardrail.CorporateAnonymizer", config_file_path=str(config_path))
    boundary.office_protocol_bindings = lambda: []
    original_success = guardrail_class.async_post_call_success_hook
    original_pre = guardrail_class.async_pre_call_hook
    original_stream = guardrail_class.async_post_call_streaming_iterator_hook
    def snapshot(value):
        return copy.deepcopy(value.model_dump() if hasattr(value, "model_dump") else value)

    async def observed_recovery_pre(self, user_api_key_dict, cache, data, call_type):
        if native_office:
            boundary.office_protocol_bindings = lambda: office_protocol_bindings(self.contexts.entries.values())
        scope = proxy_server.user_custom_auth.anonymizer_context(user_api_key_dict)
        key = (scope["actor_id"], scope["context_id"])
        event = {"pid": os.getpid(), "actor": key[0], "context": key[1], "present_before": key in self.contexts.entries}
        if native_child:
            event["payer"] = user_api_key_dict.user_id
            event["scope"] = scope
            event["before"] = {field: copy.deepcopy(data[field]) for field in ("messages", "input", "instructions", "tools") if field in data}
        boundary.context_observations.append(event)
        result = await original_pre(self, user_api_key_dict, cache, data, call_type)
        event.update(inventory_after=len(self.contexts.entries[key].values), opaque_after=len(self.contexts.entries[key].opaque_protocol))
        if native_child:
            event["after"] = {field: copy.deepcopy(result[field]) for field in ("messages", "input", "instructions", "tools") if field in result}
        return result

    async def observed_pre(self, user_api_key_dict, cache, data, call_type):
        from guardrail import MODEL_HINT
        fields = ("messages", "input", "instructions", "tools")
        before = {key: copy.deepcopy(data[key]) for key in fields if key in data}
        # Specific failed input-digest seam: retain key/type paths before await,
        # never metadata values, so a failed hook still has bounded diagnostics.
        shape = []
        def metadata_types(value, path="metadata", depth=0):
            if len(shape) >= 128 or depth > 5:
                return
            shape.append({"path": path, "type": type(value).__name__})
            if isinstance(value, dict):
                for key, child in value.items():
                    metadata_types(child, path + "." + str(key)[:64], depth + 1)
            elif isinstance(value, (tuple, list)):
                for index, child in enumerate(value[:8]):
                    metadata_types(child, path + "." + str(index), depth + 1)
        metadata_types(data.get("metadata"))
        boundary.metadata_shapes.append({"call_type": call_type, "fields": shape})
        result = await original_pre(self, user_api_key_dict, cache, data, call_type)
        protected = result if isinstance(result, dict) else data
        state = getattr(data.get("litellm_logging_obj"), "_corp_anonymizer_request", None)
        # Diagnostic reconstruction uses the real Session owner, never a second
        # mapping. Compare every field/role/order; allow only the native advisory
        # and JSON serialization of the same structured value.
        def reconstructed(value):
            if isinstance(value, dict):
                return {key: reconstructed(child) for key, child in value.items()}
            if isinstance(value, list):
                return [reconstructed(child) for child in value]
            if isinstance(value, str):
                restored = self._restore_text(value, state)
                if MODEL_HINT in restored:
                    restored = restored.replace(MODEL_HINT, "").strip()
                try:
                    decoded = json.loads(restored)
                except ValueError:
                    return restored
                return reconstructed(decoded) if isinstance(decoded, (dict, list)) else restored
            return value
        after = {key: copy.deepcopy(protected[key]) for key in fields if key in protected}
        source_context, restored_context = reconstructed(before), reconstructed(after)
        if "instructions" not in before and restored_context.get("instructions") == "":
            del restored_context["instructions"]
        for field in ("messages", "input"):
            if isinstance(restored_context.get(field), list):
                restored_context[field] = [item for item in restored_context[field] if not (
                    isinstance(item, dict) and item.get("role") in ("system", "developer") and item.get("content") == "")]
        boundary.protection_observations.append({"call_type": call_type, "before": before,
            "after": after, "reconstructed_before": source_context, "reconstructed_after": restored_context,
            "full_context_equal": source_context == restored_context,
            "scope": copy.deepcopy(state.scope) if state is not None else None,
            "session_values": copy.deepcopy(state.session.values) if state is not None else None,
            "session_urls": copy.deepcopy(state.session.urls) if state is not None else None})
        return result

    if recovery:
        from anonymizer_context import ContextCache
        original_remove = ContextCache._remove
        def observed_remove(self, key):
            session = self.entries[key]
            boundary.context_removals.append({"actor": key[0], "context": key[1],
                "age": self.clock() - session.touched, "ttl": self.ttl, "users": session.users})
            return original_remove(self, key)
        ContextCache._remove = observed_remove

    async def observed_success(self, data, user_api_key_dict, response):
        before = snapshot(response)
        served = await original_success(self, data, user_api_key_dict, response)
        boundary.raw_sdk.append({"kind": "nonstream", "before": before, "after": snapshot(response),
                                 "served_is_raw": served is response})
        return served

    async def observed_stream(self, user_api_key_dict, response, request_data):
        seen = []
        async def observed_input():
            async for item in response:
                seen.append((item, snapshot(item)))
                yield item
        source = original_stream(self, user_api_key_dict, observed_input(), request_data)
        try:
            async for item in source:
                yield item
        finally:
            await source.aclose()
            boundary.raw_sdk.append({"kind": "stream", "before": [value for _, value in seen],
                                     "after": [snapshot(item) for item, _ in seen]})

    async def route_pre(self, user_api_key_dict, cache, data, call_type):
        # Fixture routing only: retain the qualified Research observer body and
        # recovery/child observer, without changing the actual pre-hook.
        fields = ("messages", "input", "instructions", "tools")
        research = "RESEARCH_NATIVE_" in json.dumps({key: data[key] for key in fields if key in data},
                                                   ensure_ascii=False, default=str)
        selected = observed_pre if research or catalog else observed_recovery_pre if recovery or native_child else original_pre
        return await selected(self, user_api_key_dict, cache, data, call_type)

    guardrail_class.async_pre_call_hook = route_pre
    guardrail_class.async_post_call_success_hook = observed_success
    guardrail_class.async_post_call_streaming_iterator_hook = observed_stream
    assignment = get_instance_fn("assignment.assignment_alias", config_file_path=str(config_path))
    metadata = get_instance_fn("assignment.assignment_metadata", config_file_path=str(config_path))
    model_names = [row["model_name"] for row in config["model_list"]]
    rows = {(payer, name): UserAPIKeyAuth(token=hashlib.sha256(("fixed-" + payer + name).encode()).hexdigest(),
        user_id=payer, key_alias=assignment(payer, name), metadata=metadata(name), models=[name],
        team_id=None, max_budget=None, spend=0) for payer in ((USER, SERVICE_PAYER, CATALOG_ADMIN) if catalog else (USER, SERVICE_PAYER)) for name in model_names}
    user_rows = {payer: LiteLLM_UserTable(user_id=payer, max_budget=None, spend=0, models=model_names)
                 for payer in ((USER, SERVICE_PAYER, CATALOG_ADMIN) if catalog else (USER, SERVICE_PAYER))}

    async def find_many(**kwargs):
        boundary.auth_reads.append({"leaf": "assignment_rows", "query": kwargs})
        where = kwargs["where"]
        return [row.model_copy(deep=True) for row in rows.values()
                if row.user_id == where["user_id"] and row.key_alias == where["key_alias"]]

    async def key_object(**kwargs):
        boundary.auth_reads.append({"leaf": "key_row", "fresh": kwargs["check_db_only"]})
        return next((row.model_copy(deep=True) for row in rows.values() if row.token == kwargs["hashed_token"]), None)

    async def user_object(*args, **kwargs):
        payer = kwargs.get("user_id", USER)
        if payer not in user_rows:
            raise AssertionError("Foreign fixed financial user requested")
        boundary.auth_reads.append({"leaf": "user_row", "payer": payer})
        return user_rows[payer].model_copy(deep=True)

    # Explicit external data leaves only. validate_resolved_virtual_key,
    # common_checks, reservation decision and gateway_auth are never replaced.
    proxy_server.prisma_client = SimpleNamespace()
    with patch.object(VerificationTokenRepository, "__init__", lambda self, db: None), \
         patch.object(VerificationTokenRepository, "table", new=property(lambda self: SimpleNamespace(find_many=find_many))), \
         patch.object(auth_checks, "get_key_object", key_object), \
         patch.object(auth_checks, "get_user_object", user_object), \
         patch.object(user_api_key_auth, "get_user_object", user_object):
        server = uvicorn.Server(uvicorn.Config(proxy_server.app, host="0.0.0.0", port=port,
            log_level="warning", lifespan="off", access_log=False))
        try:
            await server.serve()
        finally:
            (output / "gateway-boundaries.json").write_text(json.dumps({"requests": boundary.requests,
                "auth_reads": boundary.auth_reads, "contexts": boundary.context_observations}, ensure_ascii=False, indent=2), encoding="utf-8")
            boundary.shutdown()
            boundary.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--port", type=int, default=4000)
    parser.add_argument("--boundary-port", type=int, default=4001)
    parser.add_argument("--recovery", action="store_true")
    parser.add_argument("--native-child", action="store_true")
    parser.add_argument("--native-office", action="store_true")
    parser.add_argument("--catalog-fixture", type=Path)
    args = parser.parse_args()
    if args.native_office and not args.native_child:
        parser.error("--native-office requires --native-child")
    args.output.mkdir(parents=True, exist_ok=True)
    if args.catalog_fixture and (args.recovery or args.native_child or args.native_office):
        parser.error("catalog is a separate bounded phase")
    asyncio.run(serve_gateway(args.output, args.port, args.boundary_port, args.recovery, args.native_child, args.native_office,
                              load_catalog_fixture(args.catalog_fixture) if args.catalog_fixture else None))
