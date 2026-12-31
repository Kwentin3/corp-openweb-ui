"""Native protection permissions issued from the existing OpenWebUI owners.

Resolved executor identity -> native tools registry -> signed operation grants.
File bytes/classification -> Files/Storage -> exact masked preview/final copy.
User images -> saved user records/native loader -> hashes and visible notice.
Research URLs -> literal user input/structured native search -> whole-URL hashes.

No provider client, financial policy, PII map, or second receipt registry lives here.
"""

import asyncio
import copy
from contextlib import contextmanager
import hashlib
import inspect
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit
from uuid import uuid4


RECEIPT_META_KEY = "owui_anonymizer"
CHECKPOINT_META_KEY = "owui_anonymizer_checkpoints"
OFFICE_SERVER_ID = "officecli"
OFFICE_TOOL_ID = "server:" + OFFICE_SERVER_ID
CORPORATE_DELEGATION_TOOL = "corporate_document_delegation"
CORPORATE_DELEGATION_METHODS = {"run_sub_agent", "run_parallel_sub_agents"}
NATIVE_SKILL_PICKER = "_corp_anonymizer_native_skill_picker"


def bind_native_anonymizer_producer(request, metadata, claims, secret, user):
    """Keep verified principal context on this native request, never in JSON."""
    producers = getattr(request.state, "_corp_anonymizer_native_producers", None)
    if producers is None:
        producers = {}
        request.state._corp_anonymizer_native_producers = producers
    outcome = {"refusal_seen": False, "native_end_seen": False, "native_incomplete": None,
               "provider_error": None, "terminal_seen": False, "terminal_accepted": False,
               "round_rejected": False}
    if "operation_id" in claims:
        producers[id(metadata)] = {"secret": secret, "user": user, **outcome,
            "receipt": {"schema": 1, "actor_id": claims["sub"], "root_chat_id": None,
                "context_id": claims["operation_id"], "producer": {"call_id": claims["jti"], "model": claims["model"],
                    "operation_id": claims["operation_id"]},
                "inventory": [], "url_hashes": [], "protocol_calls": {}, "executions": {}}}
        return
    prior = producers.get(id(metadata), {}).get("off_turn")
    producers[id(metadata)] = {"secret": secret, "user": user, **outcome, "root_message_id": claims["root_answer_id"],
        "off_turn": prior,
        "saved_checkpoint_required": (claims.get("anonymizer") or {}).get("saved_checkpoint") is True,
        "receipt": {"schema": 1, "actor_id": claims["sub"], "root_chat_id": claims["root_chat_id"],
            "context_id": claims["root_chat_id"], "producer": {"call_id": claims["jti"], "model": claims["model"],
                "chat_id": claims["chat_id"], "message_id": claims["answer_id"]},
            "inventory": [], "url_hashes": [], "protocol_calls": {}, "executions": {}}}


def _native_local_executor(request, tool_id, name, function):
    from open_webui.utils.plugin import get_tools_cache

    cached = get_tools_cache(request).get(tool_id)
    registered = getattr(cached, name, None)
    original = _executor_original(function)
    if not inspect.ismethod(registered) or not inspect.ismethod(original):
        return None
    owner = original.__self__
    method = original.__func__
    is_delegate = tool_id == CORPORATE_DELEGATION_TOOL and name in CORPORATE_DELEGATION_METHODS
    if is_delegate and (method is not getattr(type(owner), name, None)
                        or registered.__func__ is not getattr(type(cached), name, None)):
        return None
    if owner is cached and method is registered.__func__:
        return owner
    if not is_delegate:
        return None

    # A concurrent native load can replace the cache after this request
    # bound its executor. Keep the request's own native wrapper and verify
    # that its bound method is the same registered Tool implementation.
    params = getattr(function, "__extra_params__", None)
    if (isinstance(params, dict) and params.get("__request__") is request
            and re.fullmatch(rf"tool_{tool_id}_[0-9a-f]{{32}}", method.__module__ or "")
            and method.__code__ == registered.__func__.__code__):
        return owner
    return None


def _community_delegate_executor(request, function, name):
    if name not in CORPORATE_DELEGATION_METHODS:
        return None
    return _native_local_executor(request, CORPORATE_DELEGATION_TOOL, name, function)


@contextmanager
def native_delegate_response_context(request, metadata, consumer):
    """Bind only the currently executing server Python send, for this task."""
    task = asyncio.current_task()
    previous = getattr(request.state, "_corp_anonymizer_delegate_consumer", None)
    binding = (request, metadata, consumer, task)
    request.state._corp_anonymizer_delegate_consumer = binding
    try:
        yield
    finally:
        if (isinstance(previous, tuple) and len(previous) == 4
                and previous[0] is request and previous[3] is task):
            request.state._corp_anonymizer_delegate_consumer = previous
        else:
            delattr(request.state, "_corp_anonymizer_delegate_consumer")


def native_provider_response_available():
    try:
        from open_webui.utils.middleware import (
            get_provider_response_filters, provider_response_filter_handler,
        )
    except ImportError:
        return False
    return callable(get_provider_response_filters) and callable(provider_response_filter_handler)


def native_delegate_response_qualified(request, consumer=None):
    binding = getattr(request.state, "_corp_anonymizer_delegate_consumer", None)
    if (not isinstance(binding, tuple) or len(binding) != 4
            or binding[0] is not request
            or binding[1] is not getattr(request.state, "metadata", None)
            or binding[3] is not asyncio.current_task()):
        return False
    from open_webui.utils.plugin import get_tools_cache

    owner = get_tools_cache(request).get(CORPORATE_DELEGATION_TOOL)
    original = getattr(owner, "run_sub_agent", None)
    if _community_delegate_executor(request, original, "run_sub_agent") is None:
        return False
    globals_ = original.__func__.__globals__
    send = globals_.get("_send_loop_request")
    if (not inspect.isfunction(send) or send.__globals__ is not globals_
            or binding[2] is not send or consumer is not None and consumer is not send
            or not native_provider_response_available()):
        return False
    return True


async def admit_native_delegate_response(response, *, request, metadata, body, user,
                                         consumer, pipeline, extra_params):
    """Use the existing native nonstream barrier before the stock loop consumes."""
    from open_webui.models.functions import Functions
    from open_webui.models.users import UserModel
    from open_webui.utils.middleware import (
        get_provider_response_filters, provider_response_filter_handler, get_response_data,
    )
    from starlette.responses import JSONResponse, StreamingResponse

    decisions = getattr(request.state, "_corp_anonymizer_response_scopes", {})
    decision = decisions.get(id(metadata))
    if (isinstance(decision, dict) and decision.get("metadata") is metadata
            and decision.get("protected") is False):
        return response  # The actual native request owner explicitly skipped this route.
    valves = await Functions.get_function_valves_by_id("employee_budget_cost") or {}
    required = valves.get("anonymizer_response_barrier") is True or (
        isinstance(decision, dict) and decision.get("protected") is True)
    if not required:
        return response  # OFF preserves the original object, headers and kwargs.
    require(isinstance(decision, dict) and decision.get("metadata") is metadata
            and decision.get("protected") is True, "anonymizer_delegate_response_scope")
    require(native_delegate_response_qualified(request, consumer),
            "anonymizer_delegate_response_owner")
    require(isinstance(user, UserModel) and isinstance(body, dict)
            and body.get("stream") is False and not isinstance(response, StreamingResponse)
            and getattr(request.state, "metadata", None) is metadata
            and extra_params.get("__metadata__") is metadata
            and metadata.get("task") == "sub_agent"
            and metadata.get("user_id") == user.id, "anonymizer_delegate_response_context")
    context = getattr(request.state, "_corp_anonymizer_native_producers", {}).get(id(metadata))
    scope = metadata.get("_owui_budget_current_scope")
    require(isinstance(context, dict) and isinstance(scope, dict)
            and context["user"].id == user.id
            and context["receipt"]["producer"]["call_id"] == scope.get("call_id")
            and context["receipt"]["root_chat_id"] == scope.get("root_chat_id") == metadata.get("chat_id")
            and context["receipt"]["producer"]["message_id"] == metadata.get("message_id"),
            "anonymizer_delegate_response_producer")
    require(isinstance(pipeline, dict), "anonymizer_delegate_response_filters")
    params = {**extra_params, "__body__": body, "__metadata__": metadata,
              "__request__": request, "__model__": pipeline["model"],
              "__response_status__": getattr(response, "status_code", 200)}
    barriers = await get_provider_response_filters(
        response, request, pipeline["functions"], pipeline["context"], params)
    require(bool(barriers), "anonymizer_delegate_response_filter_required")
    original, data = get_response_data(response)
    if isinstance(original, JSONResponse):
        data = json.loads(original.body)
    admitted = await provider_response_filter_handler(
        original, data, request, barriers, pipeline["context"], params)
    # This is a complete nonstream response, not a synthetic streaming EOF.
    # The existing consumer validates signed terminal/checkpoint and commits SQL.
    require(context.get("response_accepted") is True and context.get("terminal_accepted") is True
            and not context.get("round_rejected") and context.get("provider_error") is None,
            "anonymizer_delegate_response_terminal")
    if isinstance(original, JSONResponse):
        original.body = original.render(admitted)
        original.headers["content-length"] = str(len(original.body))
        return original
    return admitted


async def persist_native_anonymizer_receipt(request, metadata, receipt, checkpoint=None, *,
                                            response_event=None, streaming=None):
    """Retain API acceptance locally or merge under the native Chats owner."""
    from employee_budget_provenance import verify_anonymizer_receipt, merge_anonymizer_receipts, anonymizer_checkpoint_digest
    context = getattr(request.state, "_corp_anonymizer_native_producers", {}).get(id(metadata))
    require(context is not None, "anonymizer_receipt_producer")
    own = context["receipt"]
    secret, user = context["secret"], context["user"]
    verified = verify_anonymizer_receipt(secret, receipt, actor_id=user.id, root_chat_id=own["root_chat_id"])
    require(verified["producer"] == own["producer"] and verified["context_id"] == own["context_id"],
            "anonymizer_receipt_producer")
    incoming = verified
    if (response_event is not None and context.get("saved_checkpoint_required") is True
            and verified.get("text_mode") != "original"):
        # The verified request owner imposes this obligation. An incoming
        # receipt cannot remove it by omitting BOTH packet and signed digest.
        require(checkpoint is not None and "checkpoint_sha256" in verified,
                "anonymizer_checkpoint_required")
    if response_event is not None and "response_terminal" in verified:
        require(type(streaming) is bool, "anonymizer_response_actual_mode")
        require(not context["terminal_seen"] and not context["round_rejected"]
                and context["provider_error"] is None, "anonymizer_response_terminal_repeated")
        terminal = verified["response_terminal"]
        require(terminal == _native_response_terminal(response_event, terminal["native_api"], streaming=streaming),
                "anonymizer_response_terminal_binding")
        # Mark the incoming event before any merge. SQL failure never permits
        # a hidden retry or a historical merged terminal to reopen this round.
        context["terminal_seen"] = True
        context["terminal_accepted"] = False
    if "operation_id" in own["producer"]:
        require(checkpoint is None, "anonymizer_api_checkpoint_forbidden")
        # The API consumer owns this HTTP request only; no chat/history is invented.
        require(getattr(request.state, "metadata", None) is metadata
                and getattr(request.state, "auth_type", None) in {"api_key", "jwt"}
                and getattr(getattr(request.state, "user", None), "id", None) == user.id,
                "anonymizer_api_return_context")
        previous = context.get("accepted_receipt")
        context["accepted_receipt"] = merge_anonymizer_receipts(secret, previous, verified) if previous else verified
        return incoming
    from open_webui.models.chats import Chats

    require(await Chats.get_chat_by_id_and_user_id(own["root_chat_id"], user.id) is not None,
            "anonymizer_receipt_chat_owner")
    async with Chats.edit_message_output(own["root_chat_id"], context["root_message_id"]) as message:
        require(isinstance(message, dict) and message.get("role") == "assistant"
                and message.get("user_id", user.id) == user.id, "anonymizer_receipt_message_owner")
        meta = message.get("meta") or {}
        require(isinstance(meta, dict), "anonymizer_receipt_metadata")
        saved = meta.get(RECEIPT_META_KEY) or []
        require(isinstance(saved, list), "anonymizer_receipt_metadata")
        require(isinstance(meta.get(CHECKPOINT_META_KEY, {}), dict), "anonymizer_checkpoint_metadata")
        checkpoints = dict(meta.get(CHECKPOINT_META_KEY) or {})
        combined, replaced = [], False
        for existing in saved:
            existing = verify_anonymizer_receipt(secret, existing, actor_id=user.id, root_chat_id=own["root_chat_id"])
            if existing["producer"]["call_id"] == verified["producer"]["call_id"]:
                require(not replaced, "anonymizer_duplicate_receipt_producer")
                verified = merge_anonymizer_receipts(secret, existing, verified)
                combined.append(verified)
                replaced = True
            else:
                combined.append(existing)
        if not replaced:
            combined.append(verified)
        if "checkpoint_sha256" in verified:
            stored = checkpoint if checkpoint is not None else checkpoints.get(verified["producer"]["call_id"])
            require(anonymizer_checkpoint_digest(stored) == verified["checkpoint_sha256"], "anonymizer_checkpoint_binding")
            checkpoints[verified["producer"]["call_id"]] = stored
        else:
            require(checkpoint is None, "anonymizer_checkpoint_without_receipt")
        message["meta"] = {**meta, RECEIPT_META_KEY: combined,
            **({CHECKPOINT_META_KEY: checkpoints} if checkpoints else {})}
    readback = await Chats.get_message_by_id_and_message_id(own["root_chat_id"], context["root_message_id"])
    require(isinstance(readback, dict) and verified in (readback.get("meta") or {}).get(RECEIPT_META_KEY, []),
            "anonymizer_receipt_not_saved")
    if "checkpoint_sha256" in verified:
        require((readback.get("meta") or {}).get(CHECKPOINT_META_KEY, {}).get(verified["producer"]["call_id"]) == stored,
                "anonymizer_checkpoint_not_saved")
    if ("checkpoint_sha256" in verified and "response_terminal" in verified
            and context.get("saved_checkpoint_required") is True
            and (metadata.get("chat_id"), metadata.get("message_id"))
                == (own["root_chat_id"], context["root_message_id"])
                == (own["producer"]["chat_id"], own["producer"]["message_id"])):
        # Native tool approval replaces message metadata with this server-owned projection.
        saved_meta = readback["meta"]
        metadata["tool_approval"] = {
            **(metadata.get("tool_approval") or {}),
            RECEIPT_META_KEY: saved_meta[RECEIPT_META_KEY],
            CHECKPOINT_META_KEY: saved_meta[CHECKPOINT_META_KEY],
        }
    return incoming


def _native_response_terminal(event, native_api, *, streaming):
    """Match the finite signed terminal against this native frame, before merge."""
    if not isinstance(event, dict):
        return None
    response = event.get("response") if event.get("type") == "response.completed" else event
    if native_api == "aresponses" and isinstance(response, dict) and response.get("object") == "response":
        if (response.get("status") == "completed" and response.get("error") is None
                and not any(part.get("type") == "refusal" for item in response.get("output") or []
                            if isinstance(item, dict) for part in item.get("content") or [] if isinstance(part, dict))):
            return {"native_api": "aresponses", "id": response.get("id"), "status": "completed"}
        return None
    choices = event.get("choices")
    if (not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict)
            or type(choices[0].get("index")) is not int or choices[0]["index"] != 0
            or event.get("error") is not None):
        return None
    choice = choices[0]
    if (choice.get("finish_reason") not in ("stop", "tool_calls")
            or (choice.get("message") or {}).get("refusal") or (choice.get("delta") or {}).get("refusal")):
        return None
    if native_api == "acompletion":
        return {"native_api": native_api, "id": event.get("id"), "index": 0,
                "finish_reason": choice["finish_reason"]}
    # Existing routers.openai.convert_responses_result drops status while
    # preserving id and the signed extension. Only its known nonstream shape
    # can project the upstream signed aresponses completed terminal.
    if native_api == "aresponses" and streaming is False and event.get("object") == "chat.completion":
        return {"native_api": native_api, "id": event.get("id"), "status": "completed"}
    return None


def native_response_incomplete(event):
    """Read native outcome fields; human response text is never a classifier."""
    kind = event.get("type")
    if kind in ("response.refusal.delta", "response.refusal.done"):
        return "refusal"
    response = event.get("response") if kind in ("response.completed", "response.incomplete") else event
    if isinstance(response, dict):
        if any(part.get("type") == "refusal" for item in response.get("output") or [] if isinstance(item, dict)
               for part in item.get("content") or [] if isinstance(part, dict)):
            return "refusal"
        if kind == "response.incomplete" or response.get("object") == "response" and response.get("status") == "incomplete":
            return "response.incomplete"
    for choice in event.get("choices") or []:
        if (choice.get("delta") or {}).get("refusal") or (choice.get("message") or {}).get("refusal"):
            return "refusal"
        if choice.get("finish_reason") in ("length", "content_filter"):
            return choice["finish_reason"]
    return None


def native_usage_only_tail(event):
    """Finite native CC usage footer; a nonempty choice carries only null/absent fields."""
    if not isinstance(event, dict):
        return False
    usage = event.get("usage")
    if (set(event) - {"id", "object", "created", "model", "system_fingerprint", "service_tier",
                      "choices", "usage", "provider_specific_fields"}
            or event.get("object") != "chat.completion.chunk"
            or event.get("provider_specific_fields") not in (None, {}) or not isinstance(usage, dict)
            or set(usage) - {"prompt_tokens", "completion_tokens", "total_tokens", "prompt_tokens_details", "completion_tokens_details", "server_tool_use", "cost"}
            or not any(key in usage for key in ("prompt_tokens", "completion_tokens", "total_tokens"))
            or any(type(usage[key]) is not int or usage[key] < 0
                   for key in ("prompt_tokens", "completion_tokens", "total_tokens") if key in usage)):
        return False
    choices = event.get("choices")
    if choices != []:
        if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
            return False
        choice = choices[0]
        delta = choice.get("delta")
        if (set(choice) - {"index", "delta", "finish_reason", "logprobs"}
                or type(choice.get("index")) is not int or choice["index"] != 0
                or choice.get("finish_reason") is not None or choice.get("logprobs") is not None
                or not isinstance(delta, dict)
                or set(delta) - {"provider_specific_fields", "content", "role", "function_call", "tool_calls", "audio"}
                or any(value is not None for value in delta.values())):
            return False
    if usage.get("cost") is not None:
        cost = usage["cost"]
        if type(cost) not in (int, float) or cost < 0 or (type(cost) is float and not math.isfinite(cost)):
            return False
    # Pinned LiteLLM1.105.1 Usage fields, not arbitrary SDK **params.
    # Unknown fields remain visible and denied even when their value is None.
    prompt = usage.get("prompt_tokens_details")
    prompt_ints = {"cached_tokens", "audio_tokens", "text_tokens", "image_tokens", "video_tokens",
                   "web_search_requests", "google_maps_grounding_requests", "tool_use_tokens",
                   "character_count", "image_count", "query_count", "cache_write_tokens", "cache_creation_tokens"}
    prompt_seconds = {"video_length_seconds", "audio_length_seconds"}
    if prompt is not None:
        if (not isinstance(prompt, dict)
                or set(prompt) - (prompt_ints | prompt_seconds | {"cache_creation_token_details", "cached_tokens_details"})
                or any(value is not None and (type(value) is not int or value < 0)
                       for key, value in prompt.items() if key in prompt_ints)):
            return False
        for key in prompt_seconds:
            value = prompt.get(key)
            if value is not None and (type(value) not in (int, float) or value < 0
                                      or (type(value) is float and not math.isfinite(value))):
                return False
    for details, allowed in (
        (usage.get("completion_tokens_details"), {"reasoning_tokens", "audio_tokens", "accepted_prediction_tokens",
             "rejected_prediction_tokens", "text_tokens", "image_tokens", "video_tokens"}),
        (usage.get("server_tool_use"), {"web_search_requests", "tool_search_requests", "browser_open_requests"}),
        ((prompt or {}).get("cache_creation_token_details"), {"ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens"}),
        ((prompt or {}).get("cached_tokens_details"), {"text_tokens", "audio_tokens", "image_tokens"}),
    ):
        if details is not None and (not isinstance(details, dict) or set(details) - allowed
                                    or any(value is not None and (type(value) is not int or value < 0)
                                           for value in details.values())):
            return False
    return (all(event.get(key) is None or isinstance(event[key], str)
                for key in ("id", "model", "system_fingerprint", "service_tier"))
            and (event.get("created") is None or type(event["created"]) is int))


def pure_native_provider_error(event):
    """Only output-free native error envelopes may precede a receipt.

    Native middleware consumes error, type=error and response.failed. A mixed
    envelope must satisfy normal receipt admission, regardless of HTTP status.
    """
    if not isinstance(event, dict):
        return False
    if set(event) <= {"error", "type"} and event.get("error") is not None:
        return "type" not in event or event["type"] == "error"
    if event.get("type") == "response.failed" and set(event) <= {"type", "response", "sequence_number"}:
        response = event.get("response")
        return (isinstance(response, dict) and response.get("error") is not None
                and response.get("status") == "failed" and response.get("output", []) == []
                and set(response) <= {"id", "object", "created_at", "model", "status", "error", "output"})
    return False


async def accept_native_anonymizer_receipt(event, metadata, request, *, required=False, streaming=None):
    """Consume the signed native response extension before tool dispatch."""
    from employee_budget_provenance import ANONYMIZER_CHECKPOINT_FIELD
    fields = event.get("provider_specific_fields") if isinstance(event, dict) else None
    receipt = fields.get("corporate_anonymizer_receipt") if isinstance(fields, dict) else None
    checkpoint = fields.get(ANONYMIZER_CHECKPOINT_FIELD) if isinstance(fields, dict) else None
    require(checkpoint is None or receipt is not None, "anonymizer_checkpoint_without_receipt")
    if receipt is not None:
        incoming = await persist_native_anonymizer_receipt(request, metadata, receipt, checkpoint,
            response_event=event, streaming=streaming)
        fields.pop("corporate_anonymizer_receipt", None)
        fields.pop(ANONYMIZER_CHECKPOINT_FIELD, None)
        context = getattr(request.state, "_corp_anonymizer_native_producers", {}).get(id(metadata))
        require(context is not None, "anonymizer_receipt_producer")
        context["response_accepted"] = True
        if "response_terminal" in incoming:
            context["terminal_accepted"] = True
    if required:
        context = getattr(request.state, "_corp_anonymizer_native_producers", {}).get(id(metadata))
        require(context is not None and context.get("response_accepted") is True,
                "anonymizer_response_receipt_required")
    return event


def accept_native_service_anonymizer_receipt(event, claims, secret):
    """Admit one service result locally before the native title/query consumer.

    Tasks have no authoritative assistant message. Their acceptance never enters
    Chats output or the personal producer registry.
    """
    from employee_budget_provenance import verify_anonymizer_receipt

    fields = event.get("provider_specific_fields") if isinstance(event, dict) else None
    receipt = fields.get("corporate_anonymizer_receipt") if isinstance(fields, dict) else None
    require(receipt is not None, "anonymizer_response_receipt_required")
    receipt = verify_anonymizer_receipt(secret, receipt, actor_id=claims["sub"], root_chat_id=claims["chat_id"])
    require(receipt["context_id"] == claims["chat_id"] and receipt["producer"] == {
        "call_id": claims["jti"], "model": claims["model"], "chat_id": claims["chat_id"],
        "message_id": None, "service_task": claims["task"]}, "anonymizer_receipt_producer")
    fields.pop("corporate_anonymizer_receipt")
    return event


async def native_service_anonymizer_permissions(body, request, user, chat_id, secret):
    """Project the existing ACL-owned history for a native text-only task.

    The task template carries text, not a resolved executor. No operation/image
    exemption or client privacy metadata can grant authority on this route.
    """
    from employee_budget_provenance import validate_anonymizer_context

    messages = body.get("messages")
    require(not body.get("tools") and isinstance(messages, list) and bool(messages)
            and all(isinstance(message, dict) and message.get("role") in {"system", "user"}
                    and isinstance(message.get("content"), str) for message in messages),
            "anonymizer_service_text_task_required")
    history = await native_history_context(body, request, user, chat_id, secret, checkpoints_enabled=False)
    return validate_anonymizer_context({"operations": {}, "url_hashes": [],
        "inventory": sorted(history["inventory"]), "protocol_calls": {}, "continuity": history["continuity"],
        **({"checkpoint_sha256": history["checkpoint_sha256"]} if "checkpoint_sha256" in history else {})})


def _native_tool_text(result):
    data = result[0] if isinstance(result, tuple) and len(result) == 2 else result
    if isinstance(data, list):
        data = {"results": data}
    return json.dumps(data, indent=2, ensure_ascii=False) if isinstance(data, dict) else str(data or "")


async def _record_native_execution(request, metadata, name, arguments, result, kind, *, urls=None, file_id=None, source_sha256=None, response_roles=None, image_sha256=None, ordinary=False):
    from employee_budget_provenance import sign_anonymizer_receipt, execution_arguments_digest

    context = getattr(request.state, "_corp_anonymizer_native_producers", {}).get(id(metadata))
    if context is None:
        return  # Low-level component use has no native producer; it cannot persist authority.
    try:
        from open_webui.utils.middleware import process_tool_result

        parameters = inspect.signature(process_tool_result).parameters
        formatting = {"truncate": False} if "truncate" in parameters else {}
        # Reuse the SAME native model-context formatter, without truncation or
        # mutating the result that the actual tool framework still owns.
        # External Office results do not enter its MCP file-persistence path.
        tool = (metadata.get("tools") or {}).get(name) or {}
        # Native HTTP headers are an opaque CIMultiDictProxy, which cannot
        # be deep-copied. The stock formatter owns their read/conversion;
        # isolate only the mutable JSON data it may normalize.
        prepared = ((copy.deepcopy(result[0]), result[1])
                    if isinstance(result, tuple) and len(result) == 2 else copy.deepcopy(result))
        text, _, _ = await process_tool_result(request, name, prepared,
            tool.get("type", "external"), metadata=metadata,
            **formatting)
        require(isinstance(text, str), "anonymizer_native_tool_result_text")
        arguments = {key: value for key, value in arguments.items() if not key.startswith("__")}
        descriptor = {"name": name, "arguments_sha256": execution_arguments_digest(arguments),
            "text_sha256": hashlib.sha256(text.encode()).hexdigest(), "kind": kind}
        if kind in {"masked_office", "office_response"}:
            descriptor.update(file_id=file_id, source_sha256=source_sha256)
            if ordinary:
                descriptor["origin"] = "office_history"
            if response_roles:
                descriptor["response_roles"] = response_roles
            if image_sha256 is not None:
                descriptor["image_sha256"] = image_sha256
        else:
            descriptor["url_hashes"] = sorted(set(urls or []))
        value = {**context["receipt"], "url_hashes": sorted(set(urls or [])), "executions": {str(uuid4()): descriptor}}
        receipt = sign_anonymizer_receipt(context["secret"], value)
        await persist_native_anonymizer_receipt(request, metadata, receipt)
        if ordinary and context.get("off_turn"):
            context["off_turn"]["typed"].add((name, descriptor["arguments_sha256"], descriptor["text_sha256"]))
    except Exception:
        # Preserve the actual tool result/history even if checkpointing fails;
        # reject model continuation instead of discarding the source text.
        request.state._corp_anonymizer_source_error = True


def _native_result_text(output):
    if isinstance(output, list):
        output = "".join(part.get("text", "") for part in output if isinstance(part, dict)
            and part.get("type") in {"input_text", "output_text", "text"})
    return output if isinstance(output, str) else None


def _native_output_slots(message, *, provider_view=False):
    from employee_budget_provenance import execution_arguments_digest
    if provider_view:
        from open_webui.utils.misc import get_provider_function

    calls, results = {}, {}
    call_ids, result_ids = [], []
    for item in message.get("output") or []:
        if not isinstance(item, dict) or not isinstance(item.get("call_id"), str):
            continue
        call_id = item["call_id"]
        if item.get("type") == "function_call":
            call_ids.append(call_id)
            try:
                function = get_provider_function(item) if provider_view else item
                arguments = function.get("arguments", "{}")
                arguments = json.loads(arguments) if isinstance(arguments, str) else arguments
                calls[call_id] = (function.get("name"), execution_arguments_digest(arguments))
            except (ValueError, TypeError):
                continue
        elif item.get("type") == "function_call_output":
            result_ids.append(call_id)
            if item.get("status") == "failed" and not provider_view:
                continue
            output = _native_result_text(item.get("output"))
            if isinstance(output, str):
                results[call_id] = hashlib.sha256(output.encode()).hexdigest()
    return {call_id: (*call, results[call_id]) for call_id, call in calls.items()
            if call_id in results and call_ids.count(call_id) == result_ids.count(call_id) == 1}


def _active_history_messages(body, metadata, chat, messages, root_chat_id):
    """Use the same native parent chain as load_messages_from_db, without siblings."""
    if not messages:
        return []
    from open_webui.utils.misc import get_message_list
    metadata = metadata if isinstance(metadata, dict) else {}
    explicit = [metadata[key] for key in ("message_id", "assistant_message_id", "user_message_id")
        if metadata.get(key) and metadata.get("chat_id") in (None, root_chat_id)]
    head = next((mid for mid in explicit if mid in messages), None)
    if head is None:
        require(not explicit, "anonymizer_history_active_message_missing")
        head = next((message["id"] for message in reversed(body.get("messages") or [])
            if isinstance(message, dict) and message.get("id") in messages), None)
    if head is None:
        head = ((getattr(chat, "chat", None) or {}).get("history") or {}).get("currentId")
        require(head is None or head in messages, "anonymizer_history_active_message_missing")
    if head is None:
        parents = {message.get("parentId") for message in messages.values() if isinstance(message, dict)}
        leaves = set(messages) - parents
        require(len(leaves) == 1, "anonymizer_history_active_branch_ambiguous")
        head = leaves.pop()
    chain = get_message_list(messages, head)
    # The native walker stops at a gap/cycle. Protection must not turn that
    # partial chain into permission to continue with incomplete state.
    keys = {id(message): mid for mid, message in messages.items()}
    previous = None
    for message in chain:
        expected_parent = message.get("parentId") in (None, "") if previous is None else message.get("parentId") == previous
        require(isinstance(message, dict) and expected_parent,
            "anonymizer_history_parent_chain")
        previous = keys[id(message)]
    active_ids = {keys[id(message)] for message in chain}
    require(previous == head and all(mid in active_ids for mid in explicit if mid in messages),
        "anonymizer_history_parent_chain")
    return chain


def _has_native_file_context(body, metadata):
    return any(isinstance(source, dict) and any(source.get(key) for key in ("files", "folder_knowledge", "sources"))
               for source in (body, metadata))


def _native_input_slots(body, *, signing_off=False):
    from employee_budget_provenance import execution_arguments_digest

    prepared = {}
    call_ids = []
    previews = _tool_previews(body)
    results = [(message.get("tool_call_id"), _native_result_text(message.get("content"))
                if signing_off and previews.get(message.get("tool_call_id")) is message else message.get("content"))
        for message in body.get("messages") or [] if isinstance(message, dict) and message.get("role") == "tool"]
    result_ids = [call_id for call_id, text in results if isinstance(text, str)]
    texts = {call_id: hashlib.sha256(text.encode()).hexdigest()
        for call_id, text in results if isinstance(text, str)}
    for message in body.get("messages") or []:
        if not isinstance(message, dict) or message.get("role") != "assistant":
            continue
        for call in message.get("tool_calls") or []:
            call_ids.append(call.get("id") if isinstance(call, dict) else None)
            try:
                function = call["function"]
                prepared[call["id"]] = (function["name"], execution_arguments_digest(json.loads(function["arguments"])))
            except (KeyError, TypeError, ValueError):
                continue
    return prepared, call_ids, texts, result_ids, results, previews


def _tool_previews(body):
    # Native Responses embeds tool images. Chat Completions emits a following
    # synthetic user message. Only these exact media shapes can be projected.
    previews = {}
    detached = None
    # A single flattened carrier follows the whole run of tool results.
    # Its last call can already have a typed receipt, so keep the group.
    for carrier in reversed(body.get("messages") or []):
        role = carrier.get("role") if isinstance(carrier, dict) else None
        if role == "tool" and carrier.get("tool_call_id") and isinstance(carrier.get("content"), str):
            if detached is not None:
                previews[carrier["tool_call_id"]] = detached
            continue
        detached = None
        if role == "user":
            text, image = "text", "image_url"
        elif role == "tool" and carrier.get("tool_call_id"):
            text, image = "input_text", "input_image"
        else:
            continue
        parts = carrier.get("content")
        if (isinstance(parts, list) and len(parts) > 1 and all(isinstance(p, dict) for p in parts)
                and parts[0].get("type") == text and isinstance(parts[0].get("text"), str)
                and all(p.get("type") == image for p in parts[1:])
                and len(list(_image_urls([carrier]))) == len(parts) - 1):
            if role == "user":
                detached = carrier
            else:
                previews[carrier["tool_call_id"]] = carrier
    return previews


async def native_history_context(body, request, user, root_chat_id, secret, *, checkpoints_enabled=True, model=None,
                                 metadata=None):
    """Recover signed source/inventory evidence from native ACL-owned history."""
    from employee_budget_provenance import (verify_anonymizer_receipt, execution_arguments_digest,
        anonymizer_checkpoint_digest, anonymizer_checkpoint_bundle_digest, anonymizer_opaque_bindings,
        ANONYMIZER_CHECKPOINT_INPUT)
    from open_webui.models.chats import Chats

    chat = await Chats.get_chat_by_id_and_user_id(root_chat_id, user.id)
    require(chat is not None, "anonymizer_history_owner")
    messages = await Chats.get_messages_map_by_chat_id(root_chat_id)
    require(isinstance(messages, dict), "anonymizer_history_messages")
    metadata = metadata if metadata is not None else getattr(request.state, "metadata", None)
    child_scope = None
    if (isinstance(metadata, dict) and metadata.get("internal") is True
            and getattr(request.state, "internal", False) is True and metadata.get("chat_id") != root_chat_id):
        child_scope = metadata.get("chat_id"), metadata.get("message_id")
    producer = getattr(request.state, "_corp_anonymizer_native_producers", {}).get(id(metadata), {})
    if producer.get("root_message_id") and (producer.get("receipt", {}).get("producer") or {}).get("chat_id") != root_chat_id:
        metadata = {"chat_id": root_chat_id, "message_id": producer["root_message_id"]}
    active_messages = _active_history_messages(body, metadata, chat, messages, root_chat_id)
    protected_content = _has_native_file_context(body, metadata) or any(
        _has_native_file_context(message, message.get("meta")) for message in active_messages
        if isinstance(message, dict))
    prepared, call_ids, texts, result_ids, results, previews = _native_input_slots(body)
    image_results = [(call_id, _native_result_text(content)) for call_id, content in results]
    image_result_ids = [call_id for call_id, text in image_results if text is not None]
    image_texts = {call_id: hashlib.sha256(text.encode()).hexdigest()
        for call_id, text in image_results if text is not None}
    result = {"inventory": set(), "url_hashes": set(), "protocol_calls": {}, "trusted_inputs": {}, "continuity": "new"}
    if protected_content:
        result["protected_content"] = True
    projected = {}
    checkpoints = []
    replay_packets = {}
    required_opaque = set(anonymizer_opaque_bindings(body)) if checkpoints_enabled else set()
    opaque_origins = set()
    source_messages = {(root_chat_id, mid): message for mid, message in messages.items()}
    message_ids = {id(message): mid for mid, message in messages.items()}
    for message in active_messages:
        if not isinstance(message, dict):
            continue
        receipts = (message.get("meta") or {}).get(RECEIPT_META_KEY) or []
        require(isinstance(receipts, list), "anonymizer_history_receipts")
        if checkpoints_enabled and (message.get("meta") or {}).get(CHECKPOINT_META_KEY):
            require(receipts, "anonymizer_checkpoint_without_receipt")
        output_slots = _native_output_slots(message)
        provider_slots = None
        container_active = bool(output_slots.keys() & prepared.keys())
        for receipt in receipts:
            receipt = verify_anonymizer_receipt(secret, receipt, actor_id=user.id, root_chat_id=root_chat_id)
            producer = receipt["producer"]
            is_child = child_scope == (producer["chat_id"], producer["message_id"])
            is_root = producer["chat_id"] == root_chat_id
            if is_root:
                require(producer["message_id"] == message_ids[id(message)], "anonymizer_history_receipt_message_owner")
            result["continuity"] = "existing"
            result["inventory"].update(receipt["inventory"])
            packet = None
            if checkpoints_enabled and "checkpoint_sha256" in receipt:
                require(message.get("role") == "assistant", "anonymizer_checkpoint_message_owner")
                saved = (message.get("meta") or {}).get(CHECKPOINT_META_KEY)
                require(isinstance(saved, dict), "anonymizer_checkpoint_missing")
                checkpoint = saved.get(producer["call_id"])
                require(anonymizer_checkpoint_digest(checkpoint) == receipt["checkpoint_sha256"], "anonymizer_checkpoint_binding")
                packet = {"receipt": receipt, "checkpoint": checkpoint}
                checkpoints.append(packet)
                if model is None or receipt["producer"]["model"] == model:
                    origins = receipt.get("opaque_protocol", ())
                    opaque_origins.update(origins)
                    if is_root:
                        for binding in required_opaque.intersection(origins):
                            replay_packets["opaque", binding] = packet
            for call_id, descriptor in receipt["protocol_calls"].items():
                if call_id in prepared:
                    if descriptor.get("origin") == "off_history":
                        if not checkpoints_enabled:
                            continue
                        if provider_slots is None:
                            provider_slots = _native_output_slots(message, provider_view=True)
                        expected = descriptor["name"], descriptor["arguments_sha256"], descriptor["result_sha256"]
                        preview = previews.get(call_id)
                        inline = preview is not None and preview["role"] == "tool"
                        ids, hashes = (image_result_ids, image_texts) if inline else (result_ids, texts)
                        require(is_root and packet is None and provider_slots.get(call_id) == expected
                                and call_ids.count(call_id) == ids.count(call_id) == 1
                                and (*prepared[call_id], hashes.get(call_id)) == expected,
                                "anonymizer_off_history_pair")
                        if inline or "preview_sha256" in descriptor and preview is not None:
                            require(execution_arguments_digest(preview) == descriptor.get("preview_sha256"),
                                    "anonymizer_off_history_preview")
                            projected[id(preview)] = ({**preview, "content": _native_result_text(preview["content"])}
                                                      if inline else None)
                        descriptor = {k: v for k, v in descriptor.items() if k != "preview_sha256"}
                    require(call_id not in result["protocol_calls"] or result["protocol_calls"][call_id] == descriptor,
                            "anonymizer_conflicting_protocol_receipt")
                    result["protocol_calls"][call_id] = descriptor
                    root_call = False
                    if is_root and packet is not None:
                        if provider_slots is None:
                            provider_slots = _native_output_slots(message, provider_view=True)
                        root_call = provider_slots.get(call_id, ())[:2] == prepared[call_id]
                    if packet is not None and (is_child or root_call) and prepared[call_id][0] == descriptor["name"]:
                        # Another request can save later without this exact source.
                        replay_packets["call", call_id] = packet
            source_key = producer["chat_id"], producer["message_id"]
            if source_key not in source_messages:
                require(await Chats.get_chat_by_id_and_user_id(producer["chat_id"], user.id) is not None,
                        "anonymizer_source_chat_owner")
                source_messages[source_key] = await Chats.get_message_by_id_and_message_id(*source_key)
            source_message = source_messages[source_key]
            if not isinstance(source_message, dict):
                continue
            slots = _native_output_slots(source_message)
            for execution in receipt["executions"].values():
                execution_result_ids, execution_texts = ((image_result_ids, image_texts)
                    if "image_sha256" in execution else (result_ids, texts))
                matches = {call_id for call_id, values in slots.items() if values == (
                    execution["name"], execution["arguments_sha256"], execution["text_sha256"])}
                if (not matches and execution["kind"] in {"masked_office", "office_response"}
                        and native_delegate_response_qualified(request)):
                    # The stock utility loop retains live call/results without
                    # saving a separate child output. Only the same signed
                    # native execution can bind that exact live pair.
                    matches = {call_id for call_id, (name, arguments_sha256) in prepared.items()
                        if call_ids.count(call_id) == execution_result_ids.count(call_id) == 1
                        and (name, arguments_sha256, execution_texts.get(call_id)) == (
                            execution["name"], execution["arguments_sha256"], execution["text_sha256"])
                        and receipt["protocol_calls"].get(call_id) == {
                            "name": name, "arguments_sha256": arguments_sha256}}
                    if len(matches) != 1:
                        matches = set()
                if not matches:
                    continue
                if execution["kind"] not in {"masked_office", "office_response"}:
                    if container_active or matches.intersection(prepared):
                        result["url_hashes"].update(execution["url_hashes"])
                    if execution["kind"] in {"research_search", "research_fetch"}:
                        exact = [cid for cid in matches if call_ids.count(cid) == result_ids.count(cid) == 1
                                 and prepared.get(cid) == (execution["name"], execution["arguments_sha256"])
                                 and texts.get(cid) == execution["text_sha256"]]
                        for call_id in exact:
                            result["trusted_inputs"][call_id] = {"kind": execution["kind"],
                                "text_sha256": execution["text_sha256"]}
                    continue
                try:
                    _, actual, binding = await _office_file(execution["file_id"], user, root_chat_id, secret,
                        require_classified=execution["kind"] == "masked_office" or "image_sha256" in execution)
                except (ValueError, OSError):
                    continue
                if (actual != execution["source_sha256"] or execution["kind"] == "masked_office"
                        and binding["stage"] != "masked" or "image_sha256" in execution
                        and binding["stage"] not in {"masked", "approved_baseline"}):
                    continue
                for call_id in matches:
                    if (call_ids.count(call_id) == execution_result_ids.count(call_id) == 1
                            and prepared.get(call_id) == (execution["name"], execution["arguments_sha256"])
                            and execution_texts.get(call_id) == execution["text_sha256"]):
                        if "image_sha256" in execution:
                            if (call_ids.count(call_id) != 1 or execution_result_ids.count(call_id) != 1
                                    or receipt["protocol_calls"].get(call_id) != {
                                        "name": execution["name"], "arguments_sha256": execution["arguments_sha256"]}):
                                continue
                            request.state._corp_anonymizer_masked_office_images = getattr(
                                request.state, "_corp_anonymizer_masked_office_images", set()) | {execution["image_sha256"]}
                            continue
                        result["trusted_inputs"][call_id] = {key: execution[key]
                            for key in ("kind", "text_sha256", "file_id", "source_sha256")}
                        if execution.get("origin") == "office_history":
                            require(len(matches) == 1 and call_id not in result["protocol_calls"], "anonymizer_conflicting_protocol_receipt")
                            result["protocol_calls"][call_id] = {
                                "origin": "office_history", "name": execution["name"],
                                "arguments_sha256": execution["arguments_sha256"],
                                "result_sha256": execution["text_sha256"]}
                        if execution.get("response_roles"):
                            result["trusted_inputs"][call_id]["response_roles"] = execution["response_roles"]
    if projected:
        body["messages"] = [value for item in body["messages"] if (value := projected.get(id(item), item)) is not None]
    if checkpoints_enabled:
        carrier = body.setdefault("litellm_metadata", {})
        require(isinstance(carrier, dict), "anonymizer_checkpoint_metadata")
        carrier.pop(ANONYMIZER_CHECKPOINT_INPUT, None)
        require(not (required_opaque - opaque_origins),
                "anonymizer_history_opaque_origin: hidden state has no verified source on protected input; history is retained")
        if checkpoints:
            bundle = checkpoints[-1:]
            # A later answer can be saved from a snapshot taken before a
            # worker published its inventory on an earlier active message.
            missing_inventory = result["inventory"].difference(*(packet["receipt"]["inventory"] for packet in bundle))
            for packet in reversed(checkpoints[:-1]):
                if not missing_inventory:
                    break
                packet_inventory = packet["receipt"]["inventory"]
                if not missing_inventory.isdisjoint(packet_inventory):
                    bundle.append(packet)
                    missing_inventory.difference_update(packet_inventory)
            digests = {packet["receipt"]["checkpoint_sha256"] for packet in bundle}
            # Only signed input packets establish coverage. Later snapshots
            # from other requests may never have imported the source.
            covered = {digest for packet in (*bundle, *replay_packets.values())
                       for digest in packet["receipt"].get("checkpoint_inputs", ())}
            for packet in replay_packets.values():
                digest = packet["receipt"]["checkpoint_sha256"]
                if digest not in digests and digest not in covered:
                    bundle.append(packet)
                    digests.add(digest)
            try:
                result["checkpoint_sha256"] = anonymizer_checkpoint_bundle_digest(bundle)
            except ValueError:
                require(False, "anonymizer_history_checkpoint_limit")
            carrier[ANONYMIZER_CHECKPOINT_INPUT] = bundle
    return result


def require(condition, code):
    if not condition:
        message = "Native anonymizer operation context could not be verified"
        if code == "anonymizer_checkpoint_binding":
            message = (
                "Данные обезличивания не проверены; обработка остановлена. Переписка не удалена. "
                "Администратор должен восстановить корректное служебное состояние этого же чата "
                "из сохранённой копии. Повторите запрос только после фактического восстановления."
            )
        elif code.startswith("anonymizer_history_opaque_origin:"):
            message = (
                "Происхождение зашифрованного состояния не подтверждено; обработка остановлена. "
                "Переписка не удалена. Нужна проверка происхождения администратором. "
                "Без подтверждённого источника этот фрагмент нельзя автоматически безопасно продолжить."
            )
        elif code == "anonymizer_history_checkpoint_limit":
            message = (
                "Сохранённое состояние обезличивания превышает допустимый размер; запрос модели не отправлен. "
                "Переписка не удалена. Нужна проверка служебного состояния администратором; "
                "историю нельзя автоматически усекать или отправлять исходные значения."
            )
        raise ValueError(message + " (" + code + ").")


def _url_hash(value):
    if not isinstance(value, str) or len(value) > 8192:
        return None
    try:
        parsed = urlsplit(value)
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


async def native_fetch_with_links(request, url, user):
    """Project native Documents; retrieval owns HTTP, parsing, Files and OCR."""
    from open_webui.models.config import Config
    from open_webui.retrieval.utils import get_content_from_url
    require(user is not None and bool(user.id), "anonymizer_fetch_user")
    content, documents = await get_content_from_url(request, url, user=user)
    maximum = await Config.get("web.fetch.max_content_length")
    if content is not None and maximum and maximum > 0 and len(content) > maximum:
        content = content[:maximum] + "\n\n[Content truncated...]"
    result = {"content": content or "", "links": []}
    selected = set()
    for document in documents:
        metadata = document.metadata
        if _url_hash(metadata.get("final_source")):
            result["final_source"] = metadata["final_source"]
        for address in metadata.get("links") or []:
            digest = _url_hash(address)
            if not digest or address in selected:
                continue
            selected.add(address)
            result["links"].append(address)
        # The native handoff has already read this File under the real actor.
        # Keep each ID with its source rather than inventing a shared File ID.
        if isinstance(metadata.get("file_id"), str) and _url_hash(metadata.get("source")):
            result.setdefault("sources", []).append({"source": metadata["source"], "file_id": metadata["file_id"]})
    return result


def _executor_original(function):
    """Follow the native rebinding and our two narrow request-local guards."""
    seen = set()
    for _ in range(8):
        if id(function) in seen:
            break
        seen.add(id(function))
        original = next((getattr(function, key, None) for key in (
            "_anonymizer_builtin_original", "_anonymizer_office_original", "__function__", "_office_guard_original")
            if callable(getattr(function, key, None))), None)
        if original is None or original is function:
            break
        function = original
    return function


def _native_schema_data(source, current, path):
    """Locate runtime inserts without putting their values/keys in a grant."""
    if source == current:
        return []
    if isinstance(source, dict) and isinstance(current, dict):
        result = [piece for key in sorted(source.keys() & current.keys())
                  for piece in _native_schema_data(source[key], current[key], [*path, key])]
        if current.keys() - source.keys():
            result.append({"path": path, "static_keys": sorted(source)})
        return result
    piece = {"path": path}
    if isinstance(source, str) and isinstance(current, str) and source and current.startswith(source):
        piece["prefix_length"] = len(source)
    return [piece]


def _native_schema_roles(resolved, advertised, request, user, metadata):
    """Use ACL-resolved native schemas; runtime arguments remain protected data.

    Native get_tools/get_builtin_tools owns executor/configuration/ACL. This
    filter binds the emitted schema to that registry rather than qualifying
    trusted server source, closure bytecode or administrator configuration.
    """
    from employee_budget_provenance import tool_schema_digest

    roles = {}
    registry = metadata.get("tools") or {}
    for name, tool in resolved.items():
        if (not isinstance(tool, dict) or registry.get(name) is not tool
                or tool.get("direct") or name not in advertised
                or not callable(tool.get("callable"))):
            continue
        spec = tool.get("spec") or {}
        kind = tool.get("type")
        if kind in {"builtin", "external"}:
            prefix = "builtin:" if kind == "builtin" else "server:"
            if not str(tool.get("tool_id", "")).startswith(prefix):
                continue
        elif kind is None:
            # Stock get_tools omits "type" for local server Python Tools.
            # It has already checked their DB ACL and loaded this cache owner.
            if _native_local_executor(request, tool.get("tool_id"), spec.get("name", ""), tool["callable"]) is None:
                continue
        else:
            continue
        if (spec.get("name") != name
                or tool_schema_digest(spec) != tool_schema_digest(advertised[name])):
            continue
        role = {"schema_digest": tool_schema_digest(spec), "name": True}
        if kind == "builtin":
            # get_builtin_tools starts with this native static spec, then may
            # insert current model/configuration data. The resolved registry
            # proves execution/ACL, not that those inserted values are public.
            from open_webui.utils import tools as native
            builder = getattr(native, "get_builtin_tool_spec", None)
            original = _executor_original(tool["callable"])
            source = builder(original) if callable(builder) else None
            if not isinstance(source, dict) or source.get("name") != name:
                roles[name] = role
                continue
            data = [piece for key, default in (("name", ""), ("description", ""),
                    ("parameters", {}), ("strict", False))
                    for piece in _native_schema_data(source.get(key, default), spec.get(key, default), [key])]
            if data:
                role["schema_data"] = data
        role["public_schema"] = True
        roles[name] = role
    return roles


def _image_urls(messages):
    for message in messages:
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, list):
            continue
        for part in content:
            if not isinstance(part, dict) or part.get("type") not in {"image_url", "input_image"}:
                continue
            value = part.get("image_url")
            value = value.get("url") if isinstance(value, dict) else value
            if isinstance(value, str):
                yield value


def _user_text_url_hashes(messages):
    values = set()
    for message in messages:
        if (not isinstance(message, dict) or message.get("role") != "user"
                or (message.get("meta") or {}).get("internal") is True):
            continue
        content = message.get("content")
        texts = [content] if isinstance(content, str) else [
            part.get("text", "") for part in content or []
            if isinstance(part, dict) and part.get("type") in ("text", "input_text")]
        for text in texts:
            for address in re.findall(r'https?://[^\s<>"`]+', text):
                digest = _url_hash(address.rstrip(".,;!?)]}"))
                if digest:
                    values.add(digest)
    return values


async def native_user_url_hashes(body, user, root_chat_id):
    """Prepared user-shaped tool replay is not original user URL authority."""
    candidates = _user_text_url_hashes(body.get("messages") or [])
    if not candidates:
        return set()
    from open_webui.models.chats import Chats

    chat = await Chats.get_chat_by_id_and_user_id(root_chat_id, user.id)
    require(chat is not None, "anonymizer_url_chat_owner")
    history = (getattr(chat, "chat", None) or {}).get("history", {}).get("messages", {})
    require(isinstance(history, dict), "anonymizer_url_history")
    return candidates & _user_text_url_hashes(history.values())


async def native_user_image_hashes(body, request, user, root_chat_id):
    """Classify original images from native user records, never tool-image roles.

    Native tool replay can project images into user-shaped messages. Looking at
    role=user on the prepared model input would therefore exempt Office previews.
    Reuse the existing native file loader against the actual saved user's files.
    """
    actual = {hashlib.sha256(url.encode("utf-8")).hexdigest() for url in _image_urls(body.get("messages") or [])}
    actual -= getattr(request.state, "_corp_anonymizer_masked_office_images", set())
    if not actual:
        return []
    from open_webui.models.chats import Chats
    from open_webui.utils.middleware import convert_url_images_to_base64

    cache = getattr(request.state, "_corp_anonymizer_user_images", None)
    if cache is None:
        cache = set()
        request.state._corp_anonymizer_user_images = cache
    if actual - cache:
        chat = await Chats.get_chat_by_id_and_user_id(root_chat_id, user.id)
        require(chat is not None, "anonymizer_image_chat_owner")
        history = (getattr(chat, "chat", None) or {}).get("history", {}).get("messages", {})
        require(isinstance(history, dict), "anonymizer_image_history")
        # Resolve only active-image membership, newest user records first. A
        # long archived image history must not become a second eager image load.
        for message in reversed(list(history.values())):
            if (not isinstance(message, dict) or message.get("role") != "user"
                    or (message.get("meta") or {}).get("internal") is True):
                continue
            content = message.get("content")
            parts = [dict(part) for part in (content if isinstance(content, list) else [])
                     if isinstance(part, dict) and part.get("type") in {"image_url", "input_image"}]
            for item in message.get("files") or []:
                if (isinstance(item, dict) and item.get("url")
                        and (item.get("type") == "image" or str(item.get("content_type", "")).startswith("image/"))):
                    parts.append({"type": "image_url", "image_url": {"url": item["url"]}})
            if parts:
                loaded = {"messages": [{"role": "user", "content": parts}]}
                await convert_url_images_to_base64(loaded, user=user)
                # The native loader keeps unresolved URLs on failure (including
                # denied Files). Only its resolved image data is disclosure authority.
                cache.update(hashlib.sha256(url.encode("utf-8")).hexdigest() for url in _image_urls(loaded["messages"])
                             if url.startswith("data:image/") and hashlib.sha256(url.encode("utf-8")).hexdigest() in actual)
                if actual <= cache:
                    break
    return sorted(actual & cache)


async def _office_file(file_id, user, root_chat_id, secret, *, require_classified=True):
    from open_webui.models.files import Files
    from open_webui.storage.provider import Storage
    from employee_budget_provenance import verify_office_artifact, verify_office_approved_baseline

    file = await Files.get_file_by_id(file_id)
    require(file is not None and file.path, "anonymizer_office_file_owner")
    binding = (file.meta or {}).get("owui_anonymizer_office")
    baseline = isinstance(binding, dict) and binding.get("stage") == "approved_baseline"
    permitted = file.user_id == user.id
    if baseline and not permitted:
        from open_webui.utils.access_control.files import has_access_to_file
        permitted = getattr(user, "role", None) == "admin" or await has_access_to_file(file_id, "read", user)
    require(permitted, "anonymizer_office_file_owner")
    def digest():
        with Path(Storage.get_file(file.path)).open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()
    actual = await asyncio.to_thread(digest)
    if require_classified:
        binding = (verify_office_approved_baseline(secret, binding, file_id=file_id, sha256=actual) if baseline
            else verify_office_artifact(secret, binding, actor_id=user.id, root_chat_id=root_chat_id,
                                       file_id=file_id, sha256=actual))
    return file, actual, binding


def _office_marker_inventory(file, expected_sha256):
    """Attest only markers in the exact classified DOCX, never a PII map."""
    from io import BytesIO
    from xml.etree import ElementTree
    from zipfile import ZipFile
    from open_webui.storage.provider import Storage
    from anonymizer_context import MARKER

    raw = Path(Storage.get_file(file.path)).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == expected_sha256, "anonymizer_office_inventory_snapshot")
    with ZipFile(BytesIO(raw)) as archive:
        text = "".join("".join(ElementTree.fromstring(archive.read(name)).itertext())
            for name in archive.namelist() if name.startswith("word/") and name.endswith(".xml"))
    return sorted({found.group() for found in MARKER.finditer(text)})


async def approve_native_office_baseline(file_id, expected_sha256, media_sha256, user, secret):
    """Operator-only classification of the existing explicitly approved bytes.

    No file bytes are changed/copied/published. This helper is not a model Tool
    or API; its caller supplies the owner's private, exact-file decision.
    """
    from zipfile import ZipFile
    from open_webui.models.files import Files
    from open_webui.storage.provider import Storage
    from employee_budget_provenance import office_approved_baseline_binding

    require(getattr(user, "role", None) == "admin", "anonymizer_baseline_operator")
    file = await Files.get_file_by_id(file_id)
    require(file is not None and file.path, "anonymizer_baseline_file")
    source = Path(Storage.get_file(file.path))
    with source.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    require(actual == expected_sha256, "anonymizer_baseline_snapshot")
    with ZipFile(source) as archive:
        media = {name: hashlib.sha256(archive.read(name)).hexdigest() for name in archive.namelist()
                 if name.startswith("word/media/") and not name.endswith("/")}
    require(media == media_sha256, "anonymizer_baseline_media_snapshot")
    with source.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == actual, "anonymizer_baseline_snapshot")
    binding = office_approved_baseline_binding(secret, file_id=file_id, sha256=actual, media_sha256=media)
    changed = await Files.update_file_metadata_by_id(file_id, {"owui_anonymizer_office": binding})
    require(changed is not None and (changed.meta or {}).get("owui_anonymizer_office") == binding,
            "anonymizer_baseline_classification")
    return binding


async def _classify_office_file(file_id, expected, format, stage, user, root_chat_id, secret, *, baseline=None):
    from open_webui.models.files import Files
    from employee_budget_provenance import office_artifact_binding

    _, actual, _ = await _office_file(file_id, user, root_chat_id, secret, require_classified=False)
    require(actual == expected, "anonymizer_office_result_snapshot")
    binding = office_artifact_binding(secret, actor_id=user.id, root_chat_id=root_chat_id,
                                     file_id=file_id, sha256=actual, format=format, stage=stage, baseline=baseline)
    changed = await Files.update_file_metadata_by_id(file_id, {"owui_anonymizer_office": binding})
    require(changed is not None and (changed.meta or {}).get("owui_anonymizer_office") == binding,
            "anonymizer_office_file_classification")


def _plain_office_creation(params):
    """Only blank-document text/style batches qualify as a masked preview.

    Import/markdown/raw/media commands may bring independent original data into
    the file. They keep their native behavior but receive no preview permission.
    """
    commands = params.get("commands")
    if not isinstance(commands, list) or not commands:
        return False
    for command in commands:
        if isinstance(command, dict) and "value_ref" in command:
            if not _office_value_reference(command, params):
                return False
            continue
        if (not isinstance(command, dict) or command.get("command") not in {"add", "set"}
                or set(command) - {"command", "path", "parent", "type", "props", "prop", "index", "after", "before"}
                or command.get("type") not in (None, "paragraph", "run", "table", "table-row", "table-cell", "slide", "shape", "cell")):
            return False
        props = command.get("props") or command.get("prop") or {}
        if not isinstance(props, dict) or set(props) - {
                "text", "value", "find", "replace", "type", "name", "style", "styleId", "font", "fontName", "fontSize", "size",
                "bold", "italic", "underline", "color", "fill", "align", "alignment", "valign", "numberFormat", "wrap",
                "x", "y", "width", "height", "left", "top", "rotation", "marginTop", "marginBottom",
                "marginLeft", "marginRight", "spaceBefore", "spaceAfter", "lineSpacing", "border", "header"}:
            return False
        if "wrap" in props and not (isinstance(props["wrap"], bool)
                or isinstance(props["wrap"], str) and props["wrap"] in {"true", "false"}):
            return False
        if (isinstance(props.get("type"), str) and props["type"].lower() == "formula"
                or isinstance(props.get("value"), str) and props["value"].lstrip().startswith("=")):
            return False
    return True


def _office_value_reference(command, params):
    reference = command.get("value_ref")
    return (set(command) == {"command", "path", "value_ref"} and command.get("command") == "set"
        and isinstance(command.get("path"), str) and re.fullmatch(r"/formfield\[[1-9][0-9]*\]", command["path"]) is not None
        and isinstance(reference, str) and re.fullmatch(r"/formfield\[[1-9][0-9]*\]", reference) is not None
        and isinstance(params.get("file_id"), str) and bool(params["file_id"])
        and isinstance(params.get("expected_source_sha256"), str)
        and re.fullmatch(r"[0-9a-f]{64}", params["expected_source_sha256"]) is not None)



def _office_operation(tool, name, advertised, request, user, metadata):
    """Resolve one registered Office operation from the native server cache."""
    if not _native_schema_roles({name: tool}, {name: advertised[name]}, request, user, metadata).get(name, {}).get("name"):
        return None
    # The same native server cache is used by get_tools and execute_tool_server.
    servers = getattr(getattr(getattr(request, "app", None), "state", None), "TOOL_SERVERS", [])
    matches = [server for server in servers if server.get("id") == OFFICE_SERVER_ID]
    if len(matches) != 1:
        return None
    from open_webui.utils import tools as native
    openapi = matches[0].get("openapi") or {}
    operations = [(path, method, operation, openapi) for path, methods in openapi.get("paths", {}).items()
        if isinstance(methods, dict) for method, operation in methods.items() if method in native.OPENAPI_HTTP_METHODS
        and isinstance(operation, dict) and operation.get("operationId") == name]
    return operations[0] if len(operations) == 1 else None


def _office_response_contract(tool, name, advertised, request, user, metadata, *, mode="text", data=None):
    resolved = _office_operation(tool, name, advertised, request, user, metadata)
    if resolved is None:
        return None
    from open_webui.utils import tools as native
    _, _, operation, openapi = resolved
    response = operation.get("responses", {}).get("200", {}).get("content", {}).get("application/json", {}).get("schema", {})
    schema = native.resolve_schema(response, openapi.get("components", {}))
    if not isinstance(schema.get("properties"), dict):
        return None
    if "officecli_result" in schema["properties"]:
        result = schema["properties"]["officecli_result"]
        branches = result.get("anyOf", [result])
        # Select the actual producer model exported by the native HTTP owner.
        # The mode is the verified invocation's native command argument, never
        # a word/key allowlist or a schema supplied in caller conversation data.
        if mode not in {"text", "outline", "stats", "get", "nodes"}:
            return None
        title = "OfficeCliWord" + mode.title() + "Envelope"
        typed = [branch for branch in branches if isinstance(branch, dict)
                 and branch.get("type") == "object" and branch.get("properties")
                 and branch.get("title") == title]
        if len(typed) != 1:
            return None
        if mode == "nodes":
            from jsonschema import Draft202012Validator
            validator = Draft202012Validator(openapi)
            results = typed[0]["properties"]["data"]["properties"]["results"]
            native_result = data.get("officecli_result") if isinstance(data, dict) else None
            native_data = native_result.get("data") if isinstance(native_result, dict) else None
            actual = native_data.get("results") if isinstance(native_data, dict) else None
            selected = next((branch for branch in results.get("anyOf", [])
                             if validator.evolve(schema=branch).is_valid(actual)), None)
            if selected is None:
                return None
            results.clear()
            results.update(selected)
        if mode == "get":
            root = typed[0].get("properties", {}).get("data", {}).get("properties", {}).get(
                "results", {}).get("items", {}).get("properties", {})
            if not root.get("format", {}).get("properties"):
                return None  # Installed Word help did not supply root property positions.
        schema["properties"]["officecli_result"] = typed[0]
    return {"schema_id": "officecli:" + name, "schema_sha256": hashlib.sha256(json.dumps(schema,
        ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest(), "schema": schema}


def _office_response_roles(contract):
    """Transport a data-free property/items projection of the public schema."""
    def project(schema):
        result = {}
        if isinstance(schema.get("properties"), dict):
            result["properties"] = {key: project(child) for key, child in schema["properties"].items()}
        if isinstance(schema.get("items"), dict):
            result["items"] = project(schema["items"])
        for keyword in ("anyOf", "oneOf", "allOf"):
            branches = [project(child) for child in schema.get(keyword, []) if isinstance(child, dict)]
            if branches:
                result[keyword] = branches
        return result
    return {"schema_id": contract["schema_id"], "schema_sha256": contract["schema_sha256"],
            "projection": project(contract["schema"])}


def _office_response_applicable(contract, data, payload):
    # The native response schema owns structural keys; human values stay data.
    if contract is None:
        return False
    result = contract["schema"].get("properties", {}).get("officecli_result", {})
    mode = _office_response_mode(payload)
    if mode in {"get", "nodes", "stats"}:
        native_result = data.get("officecli_result")
        if (data.get("source") != "officecli v1.0.152" or not isinstance(native_result, dict)
                or native_result.get("success") is not True):
            return False
        if payload.get("command") == "get":
            depth = payload.get("depth", 0)
            if type(depth) is not int or not 0 <= depth <= 2:
                return False
    return mode in {"text", "outline", "stats", "get", "nodes"} and result.get("title") == "OfficeCliWord" + mode.title() + "Envelope"


def _office_response_mode(payload):
    command = payload.get("command", "view")
    if command == "get":
        path = payload.get("path")
        if not isinstance(path, str) or not path.startswith("/"):
            return None
        return "get" if path == "/" else "nodes"
    if command == "query":
        return "nodes"
    mode = payload.get("mode", "annotated")
    return mode if command == "view" and mode in {"text", "outline", "stats"} else None


def _office_current_file_ids(body, mutations, selections=None):
    """Read only paired native Office operations, never generic File metadata."""
    selections = mutations if selections is None else selections
    calls, results, ordered = {}, {}, []
    for message in body.get("messages", body.get("input", [])) or []:
        if not isinstance(message, dict):
            continue
        if message.get("type") == "function_call":
            entries = [(message.get("call_id"), message)]
        elif message.get("role") == "assistant":
            entries = [(call.get("id"), call.get("function") or {})
                for call in message.get("tool_calls") or [] if isinstance(call, dict)]
        else:
            entries = []
        for call_id, function in entries:
            if isinstance(call_id, str):
                calls.setdefault(call_id, []).append(function)
                ordered.append(("call", call_id, function))
        if message.get("role") == "tool" or message.get("type") == "function_call_output":
            call_id = message.get("tool_call_id", message.get("call_id"))
            if isinstance(call_id, str):
                results.setdefault(call_id, []).append(message)
                ordered.append(("result", call_id, message))
    for kind, call_id, value in reversed(ordered):
        if len(calls.get(call_id, [])) != 1 or len(results.get(call_id, [])) != 1:
            continue
        name = calls[call_id][0].get("name")
        if name not in selections:
            continue
        if kind == "result":
            if value.get("status") == "failed":
                continue
            data = value.get("content", value.get("output"))
            if isinstance(data, list):
                data = "".join(item.get("text", "") for item in data if isinstance(item, dict)
                    and item.get("type") in {"input_text", "output_text", "text"})
        elif name in mutations:
            data = value.get("arguments")
        else:
            continue
        text_sha256 = hashlib.sha256(_native_tool_text(data).encode()).hexdigest() if kind == "result" else None
        try:
            data = json.loads(data) if isinstance(data, str) else data
        except (ValueError, TypeError):
            continue
        if not isinstance(data, dict) or data.get("error"):
            continue
        identifier = data.get("result_file_id") if kind == "result" else None
        explicit = kind == "call" or isinstance(identifier, str)
        identifier = identifier or data.get("file_id")
        if isinstance(identifier, str):
            yield identifier, explicit, data, call_id, text_sha256


def _office_verified_source(body, mutations, selections, history):
    trusted = (history or {}).get("trusted_inputs", {})
    for file_id, explicit, data, call_id, text_sha256 in _office_current_file_ids(body, mutations, selections):
        if text_sha256 is None:
            continue
        proof = trusted.get(call_id, {})
        expected = data.get("result_sha256") if explicit else data.get("source_sha256")
        if expected and proof.get("kind") == "office_response" and proof.get("text_sha256") == text_sha256:
            # Finalization signs the masked source. The returned File has its own signed final binding.
            final = data.get("anonymizer_stage") == "final"
            target = ((data.get("source_file_id"), data.get("source_sha256")) if explicit and final
                      else (file_id, expected))
            if target == (proof.get("file_id"), proof.get("source_sha256")):
                return file_id, expected, final
        if explicit:
            break  # An unverified newer write cannot fall back to an older draft.
    return None


def _advertised_tools(body):
    advertised = {}
    for schema in body.get("tools") or []:
        if not isinstance(schema, dict) or schema.get("type") != "function":
            continue
        spec = schema.get("function", schema)
        name = spec.get("name") if isinstance(spec, dict) else None
        require(isinstance(name, str) and name not in advertised, "anonymizer_ambiguous_tools")
        advertised[name] = schema
    return advertised


async def bind_native_off_history(body, metadata, request, user, root_chat_id, secret):
    """Attest only tool pairs appended by this saved OFF request's native loop."""
    from employee_budget_provenance import execution_arguments_digest, sign_anonymizer_receipt

    context = request.state._corp_anonymizer_native_producers[id(metadata)]
    own = context["receipt"]
    producer = own["producer"]
    turn = (user.id, root_chat_id, context["root_message_id"], producer["model"])
    if (producer["chat_id"], producer["message_id"]) == turn[1:3] and not metadata.get("task"):
        prepared, calls, texts, results, _, previews = _native_input_slots(body, signing_off=True)
        previous = context["off_turn"]
        seen = set(calls)
        if (previous and previous["request"] is request and previous["metadata"] is metadata
                and previous["turn"] == turn):
            seen.update(previous["seen"])
            pairs = {}
            for cid in prepared.keys() - previous["seen"]:
                if calls.count(cid) != 1 or results.count(cid) != 1:
                    continue
                name, digest = prepared[cid]
                if (name, digest, texts[cid]) in previous["typed"]:
                    continue  # The signed execution retains the stricter Files and response-schema checks.
                pairs[cid] = {"origin": "off_history", "name": name, "arguments_sha256": digest,
                              "result_sha256": texts[cid]}
                if cid in previews:
                    pairs[cid]["preview_sha256"] = execution_arguments_digest(previews[cid])
            if pairs:
                signed = sign_anonymizer_receipt(secret, {**own, "protocol_calls": pairs})
                await persist_native_anonymizer_receipt(request, metadata, signed)
        context["off_turn"] = {"request": request, "metadata": metadata, "turn": turn, "seen": seen, "typed": set()}

    if not any(isinstance(tool, dict) and tool.get("tool_id") == OFFICE_TOOL_ID
               for tool in (metadata.get("tools") or {}).values()):
        return
    history = await native_history_context(body, request, user, root_chat_id, secret,
                                           checkpoints_enabled=False, metadata=metadata)
    await _office_permissions(body, metadata, request, user, root_chat_id, secret,
                              _advertised_tools(body), history=history, ordinary=True)


async def _office_permissions(body, metadata, request, user, root_chat_id, secret, advertised, *, history=None, ordinary=False):
    """Use the current native operation/result ID and direct Files ownership."""
    from employee_budget_provenance import tool_schema_digest

    creates = {"create_office_document": "docx", "create_office_spreadsheet": "xlsx", "create_office_presentation": "pptx"}
    applies = {"apply_office_batch": "docx", "apply_office_spreadsheet_batch": "xlsx", "apply_office_presentation_batch": "pptx"}
    inspects = {"inspect_office_document": "docx", "inspect_office_spreadsheet": "xlsx", "inspect_office_presentation": "pptx"}
    office_tools = [(name, tool) for name, tool in (metadata.get("tools") or {}).items()
                    if isinstance(tool, dict) and tool.get("tool_id") == OFFICE_TOOL_ID
                    and tool.get("type") == "external" and not tool.get("direct") and name in advertised]
    mutations = {name for name, tool in office_tools if (tool.get("spec") or {}).get("name") in applies}
    selections = {name for name, tool in office_tools
        if (tool.get("spec") or {}).get("name") in {*creates, *applies, *inspects, "render_office_file"}
        and _native_schema_roles({name: tool}, {name: advertised[name]}, request, user, metadata).get(name)}
    bindings, inventories, seen = {}, {}, set()
    inspected_final_id = None
    for file_id, explicit, data, call_id, text_sha256 in _office_current_file_ids(body, mutations, selections):
        if ordinary:
            break  # A ready document remains the source in OFF, never its masked draft.
        if inspected_final_id is not None and file_id != inspected_final_id:
            if explicit:
                break
            continue
        if (file_id, explicit) in seen:
            continue
        seen.add((file_id, explicit))
        try:
            file, actual, binding = await _office_file(file_id, user, root_chat_id, secret)
        except (ValueError, OSError):
            if explicit:
                break  # An invalid mutation/result must not select an old draft.
            continue  # A separate inspection is not a document mutation.
        expected = data.get("result_sha256") if data.get("result_file_id") else data.get("source_sha256")
        if expected is not None and expected != actual:
            break
        proof = (history or {}).get("trusted_inputs", {}).get(call_id, {})
        if history is not None and data.get("result_file_id"):
            if proof.get("kind") != "office_response" or proof.get("text_sha256") != text_sha256:
                break
            if binding["stage"] == "masked" and (proof.get("file_id") != file_id or proof.get("source_sha256") != actual):
                break
        if binding["stage"] == "approved_baseline" and not explicit:
            continue  # Inspecting the template does not select a different draft.
        if binding["stage"] == "final":
            if not explicit:
                # Only the issuance of this inspected file can select its source.
                inspected_final_id = file_id
                continue
            # A real issued result binds its exact masked source in the existing
            # execution receipt. Never search backwards for a convenient draft.
            source_id, source_sha256 = data.get("source_file_id"), data.get("source_sha256")
            if (proof.get("kind") == "office_response" and proof.get("file_id") == source_id
                    and proof.get("source_sha256") == source_sha256
                    and proof.get("text_sha256") == text_sha256
                    and data.get("result_file_id") == file_id and expected == actual):
                try:
                    source_file, source_actual, source = await _office_file(source_id, user, root_chat_id, secret)
                except (ValueError, OSError):
                    break
                if source["stage"] == "masked" and source_actual == source_sha256 and source["format"] == binding["format"]:
                    file, actual, binding = source_file, source_actual, source
        if binding["stage"] == "masked":
            bindings[binding["format"]] = binding
            if binding["format"] == "docx":
                inventories[binding["file_id"]] = await asyncio.to_thread(_office_marker_inventory, file, actual)
        break  # A final or explicitly selected non-masked file is not a draft.
    operations = {}
    for name, tool in office_tools:
        function = tool.get("callable")
        if not callable(function):
            continue
        spec = tool.get("spec") or {}
        operation = spec.get("name")
        if operation == "load_officecli_skill":
            resolved = _office_operation(tool, name, advertised, request, user, metadata)
            if resolved and resolved[:2] == ("/v1/officecli/skills/load", "post"):
                operations[name] = {"operation": "office_skill", "tool_id": tool["tool_id"],
                    "schema_digest": tool_schema_digest(spec)}
            continue
        if ordinary and operation == "render_office_file":
            continue  # Native ACL only. An OFF preview never grants masked image trust on replay.
        if operation not in creates and operation not in applies and operation not in inspects and operation != "render_office_file":
            continue
        # The registry is supplied by the authenticated native resolver.
        original = _executor_original(function)
        require(tool_schema_digest(spec) == tool_schema_digest(advertised[name]), "anonymizer_office_schema")
        if operation in applies:
            format = applies[operation]
            operations[name] = {"operation": "office_finalize_" + format, "tool_id": tool["tool_id"],
                "schema_digest": tool_schema_digest(advertised[name]),
                "files": ({bindings[format]["file_id"]: bindings[format]["sha256"]} if format in bindings else {})}
            if format == "docx":
                operations[name]["markers"] = inventories.copy()
        if hasattr(function, "_anonymizer_office_original"):
            continue
        contract = (_office_response_contract(tool, name, advertised, request, user, metadata)
                    if operation in applies or operation in creates else None)
        async def office(*args, _function=function, _operation=operation, _name=name, _contract=contract,
                         _tool=tool, **kwargs):
            format = creates.get(_operation, applies.get(_operation))
            source = None
            complete_ordinary = _operation == "apply_office_batch" and kwargs.get("complete_ordinary_docx")
            if _operation in applies or _operation == "render_office_file":
                file_id = kwargs.get("file_id")
                if ordinary:
                    require(not kwargs.get("anonymizer_finalize"), "anonymizer_office_final_source")
                if complete_ordinary:
                    from anonymizer_context import MARKER_LIKE
                    require(not MARKER_LIKE.search(json.dumps(kwargs.get("commands"), ensure_ascii=False)),
                            "anonymizer_office_ordinary_literal")
                    expected = kwargs.get("expected_source_sha256")
                    ready_field = (_contract or {}).get("schema", {}).get("properties", {}).get("ordinary_docx_ready", {})
                    require(ready_field.get("readOnly") is True, "anonymizer_office_ordinary_contract")
                    selected = _office_verified_source(body, mutations, selections, history)
                    require(selected and selected[:2] == (file_id, expected), "anonymizer_office_ordinary_source")
                    final = selected[2]
                    require(not final or ordinary, "anonymizer_office_ordinary_source")
                    _, actual, binding = await _office_file(file_id, user, root_chat_id, secret, require_classified=final)
                    require(actual == expected and (binding["stage"] == "final" if final else binding is None),
                            "anonymizer_office_ordinary_source")
                elif file_id:
                    try:
                        _, _, source = await _office_file(file_id, user, root_chat_id, secret)
                    except (ValueError, OSError):
                        source = None
                if ordinary and source is not None and _operation in applies:
                    require(source["stage"] != "masked", "anonymizer_office_ordinary_source")
                if _operation == "render_office_file":
                    require(source is not None and source["stage"] in {"masked", "approved_baseline"}, "anonymizer_office_preview_source")
                references = [command for command in kwargs.get("commands") or []
                              if isinstance(command, dict) and "value_ref" in command]
                if references:
                    require(_operation == "apply_office_batch" and not kwargs.get("anonymizer_finalize")
                            and source is not None and source["stage"] == "masked" and source["format"] == "docx"
                            and kwargs.get("expected_source_sha256") == source["sha256"]
                            and all(_office_value_reference(command, kwargs) for command in references),
                            "anonymizer_office_value_source")
                if kwargs.get("anonymizer_finalize"):
                    require(source is not None and source["stage"] == "masked"
                            and kwargs.get("expected_source_sha256") == source["sha256"], "anonymizer_office_final_source")
            result = await _function(*args, **kwargs)
            data, headers = result if isinstance(result, tuple) and len(result) == 2 else (result, {})
            if complete_ordinary and isinstance(data, dict) and data.keys() & {"ordinary_docx_ready", "result_file_id"}:
                result_file = data.get("result_file")
                result_id = data.get("result_file_id")
                require(data.get("ordinary_docx_ready") is True
                        and data.get("source_file_id") == kwargs["file_id"]
                        and data.get("source_sha256") == kwargs["expected_source_sha256"]
                        and result_id and result_id != data["source_file_id"] and data.get("result_sha256")
                        and isinstance(result_file, dict) and result_file.get("id") == result_id,
                        "anonymizer_office_ordinary_result")
            if _operation in inspects and isinstance(data, dict) and data.get("file_id"):
                file_id = data["file_id"]
                payload = kwargs.get("command_payload") or {}
                mode = _office_response_mode(payload) if _operation == "inspect_office_document" else None
                selected = (_office_response_contract(_tool, _name, advertised, request, user, metadata, mode=mode, data=data)
                            if mode is not None else None)
                typed = selected if _office_response_applicable(selected, data, payload) else None
                try:
                    _, actual, binding = await _office_file(file_id, user, root_chat_id, secret)
                except (ValueError, OSError):
                    if not typed:
                        return result  # Unclassified documents never grant issued-marker trust.
                    _, actual, _ = await _office_file(file_id, user, root_chat_id, secret, require_classified=False)
                    binding = None
                require(not kwargs.get("file_id") or kwargs["file_id"] == file_id, "anonymizer_office_read_file")
                require(data.get("source_sha256") == actual, "anonymizer_office_read_snapshot")
                if binding:
                    data["anonymizer_stage"] = ("approved_baseline" if binding["stage"] == "approved_baseline"
                        else "masked_with_approved_baseline" if binding.get("baseline") and binding["stage"] == "masked" else binding["stage"])
                masked_read = binding is not None and binding["stage"] == "masked"
                if masked_read or typed:
                    params = {key: value for key, value in kwargs.items() if not key.startswith("__")}
                    await _record_native_execution(request, metadata, _name, params, result,
                        "masked_office" if masked_read else "office_response", file_id=file_id, source_sha256=actual,
                        **({"response_roles": _office_response_roles(typed)} if typed else {}),
                        **({"ordinary": True} if ordinary and typed and not masked_read else {}))
            elif _operation == "render_office_file":
                require(isinstance(data, str) and data.startswith("data:image/png;base64,")
                        and headers.get("X-OfficeCLI-Source-SHA256") == source["sha256"], "anonymizer_office_preview_snapshot")
                image_sha256 = hashlib.sha256(data.encode()).hexdigest()
                request.state._corp_anonymizer_masked_office_images = getattr(
                    request.state, "_corp_anonymizer_masked_office_images", set()) | {image_sha256}
                await _record_native_execution(request, metadata, _name, kwargs, result,
                    "office_response", file_id=source["file_id"], source_sha256=source["sha256"], image_sha256=image_sha256)
            elif isinstance(data, dict) and data.get("result_file_id") and data.get("result_sha256"):
                cached = (_operation == "apply_office_batch" and source is not None
                          and kwargs.get("expected_source_sha256") == source["sha256"]
                          and data.get("source_sha256") == source["sha256"]
                          and data.get("cached_text_only") is True)
                masked = not ordinary and (_operation in creates or source is not None and source["stage"] in {"masked", "approved_baseline"}) and (
                    _plain_office_creation(kwargs) or cached)
                stage = "final" if kwargs.get("anonymizer_finalize") else "masked" if masked else None
                if stage:
                    baseline = ({"file_id": source["file_id"], "sha256": source["sha256"]} if source is not None
                        and source["stage"] == "approved_baseline" else source.get("baseline") if source else None)
                    await _classify_office_file(data["result_file_id"], data["result_sha256"], format, stage,
                                                user, root_chat_id, secret, baseline=baseline)
                    data["anonymizer_stage"] = "masked_with_approved_baseline" if stage == "masked" and baseline else stage
                    if stage == "final":
                        data["final_layout_check"] = "employee: names of different lengths can change wrapping"
                if _contract:
                    if stage is None:
                        # Raw results retain data privacy, but their actual HTTP
                        # owner still supplies the same fixed response positions.
                        from jsonschema import Draft202012Validator
                        require(Draft202012Validator(_contract["schema"]).is_valid(data),
                                "anonymizer_office_response_schema")
                        _, actual, _ = await _office_file(data["result_file_id"], user, root_chat_id, secret,
                                                         require_classified=False)
                        require(actual == data["result_sha256"], "anonymizer_office_result_snapshot")
                    selected = source if stage == "final" else {"file_id": data["result_file_id"], "sha256": data["result_sha256"]}
                    if (stage != "final" or data.get("source_file_id") == selected["file_id"]
                            and data.get("source_sha256") == selected["sha256"]):
                        await _record_native_execution(request, metadata, _name, kwargs, result,
                            "office_response", file_id=selected["file_id"], source_sha256=selected["sha256"],
                            response_roles=_office_response_roles(_contract), ordinary=ordinary)
            return result
        office.__signature__ = inspect.signature(function)
        office._anonymizer_office_original = original
        if operation == "apply_office_batch" and getattr(function, "_office_tasks_guard", False):
            # Next round rebinds our Tasks guard, not this prior observer.
            # Keep its immediate source/context; never expose __function__.
            office._office_guard_original = function._office_guard_original
            office.__extra_params__ = getattr(function, "__extra_params__", {})
        tool["callable"] = office
    return operations


def _reject_native_api_opaque_history(body):
    opaque_error = ("Этот API-путь не хранит историю и не может продолжить непроверенный скрытый контекст. "
                    "Для продолжения нужна полная исходная история обычных сообщений; "
                    "запрос модели не отправлен (anonymizer_api_opaque_history).")
    # Both original HTTP history and the effective native body use this rule.
    for message in body.get("messages") or []:
        for item in [*(message.get("output") or []), *(message.get("reasoning_items") or []),
                     *(message.get("thinking_blocks") or [])]:
            if (isinstance(item, dict) and item.get("type") in ("reasoning", "thinking", "redacted_thinking")
                    and any(item.get(field) for field in ("encrypted_content", "signature", "thought_signature"))):
                raise ValueError(opaque_error)
        provider = message.get("provider_specific_fields") or {}
        for invocation in provider.get("server_side_tool_invocations") or []:
            if isinstance(invocation, dict) and any(invocation.get(field)
                    for field in ("thought_signature", "response_thought_signature")):
                raise ValueError(opaque_error)
    for item in body.get("input") or [] if isinstance(body.get("input"), list) else []:
        if (isinstance(item, dict) and item.get("type") in ("reasoning", "thinking", "redacted_thinking")
                and any(item.get(field) for field in ("encrypted_content", "signature", "thought_signature"))):
            raise ValueError(opaque_error)


async def native_api_return_permissions(body, metadata, request, user, event_emitter=None, *, response_barrier=False):
    """Attest delivery to the same native API principal, never tool execution.

    In 0.12.2 caller-supplied schemas skip the native resolver. The request
    callback exists even without a chat; the response owner selects API chunks
    from absent chat/message IDs. Nonstreaming never executes these schemas.
    Keep the native no-chat/no-resolved-executor conditions for both forms.
    """
    from employee_budget_provenance import tool_schema_digest, validate_anonymizer_context
    from open_webui.models.config import Config

    require(getattr(request.state, "metadata", None) is metadata
            and getattr(request.state, "auth_type", None) in {"api_key", "jwt"}
            and getattr(getattr(request.state, "user", None), "id", None) == user.id
            and not metadata.get("tools")
            and not any(metadata.get(name) for name in (
                "chat_id", "message_id", "session_id", "user_message_id", "assistant_message_id")),
            "anonymizer_api_return_context")
    if response_barrier:
        # Native output normalization can erase opaque fields before this callback.
        # The validated Request retains the authoritative HTTP bytes; its mutable
        # json() cache can already alias the normalized form_data.
        try:
            original = json.loads(await request.body())
        except Exception:
            raise ValueError("anonymizer_api_return_context: original HTTP body unavailable; model request not sent") from None
        require(isinstance(original, dict), "anonymizer_api_return_context")
        _reject_native_api_opaque_history(original)
        _reject_native_api_opaque_history(body)
    # The ordinary API response handler does not execute these schemas. Native
    # deferred tool-search dispatch is a distinct branch; do not let a later
    # server setting silently widen the same-caller delivery permission.
    operations = {}
    schemas = body.get("tools") or []
    require(isinstance(schemas, list) and len(schemas) <= 32, "anonymizer_api_return_tools")
    if schemas:
        require(await Config.get("chat.tool_search.enable") is False, "anonymizer_api_return_deferred_dispatch")
    for schema in schemas:
        require(isinstance(schema, dict) and schema.get("type") == "function", "anonymizer_api_return_schema")
        spec = schema.get("function", schema)
        name = spec.get("name") if isinstance(spec, dict) else None
        require(isinstance(name, str) and name not in operations, "anonymizer_api_return_name")
        operations[name] = {"operation": "client_return", "tool_id": "api:client_return",
                            "schema_digest": tool_schema_digest(schema)}
    return validate_anonymizer_context({"operations": operations, "url_hashes": []})


async def _native_public_skill(body, metadata, user):
    """Qualify the current ACL-checked native snapshot, never a caller's hash.

    The native middleware already assembled the full Skill into a system text.
    That administrative snapshot is trusted static text; its wrapper remains NER input.
    A missing/stale/ambiguous source simply keeps ordinary protection.
    """
    from employee_budget_provenance import PUBLIC_SKILL_ID

    context = metadata.get("chat_context") or {}
    if not isinstance(context, dict) or not isinstance(context.get("skill_versions"), dict):
        return None
    version = (context.get("skill_versions") or {}).get(PUBLIC_SKILL_ID)
    if user is None or not version or PUBLIC_SKILL_ID not in (context.get("mentioned_skill_ids") or []):
        return None
    from open_webui.models.skills import Skills, get_skill_snapshot
    rows = await Skills.get_skills(user_id=user.id, ids=[PUBLIC_SKILL_ID])
    if len(rows) != 1:
        return None
    skill = rows[0]
    if skill.id != PUBLIC_SKILL_ID or not skill.is_active or skill.version_id != version:
        return None
    try:
        snapshot = await get_skill_snapshot(skill, version)
    except Exception:
        return None
    content = snapshot.get("content")
    if not isinstance(content, str) or not content:
        return None
    piece = {"id": skill.id, "version_id": version,
             "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest()}
    span = _native_instruction_span(body, content)
    return {**piece, **span} if span else None



def _native_skill_picker_turn(metadata, request):
    state = getattr(request, "state", None)
    actor = getattr(state, "user", None)
    if (not isinstance(metadata, dict) or getattr(state, "auth_type", None) != "jwt"
            or getattr(actor, "role", None) != "user"
            or getattr(state, "internal", False) or getattr(state, "direct", False)
            or any(metadata.get(key) for key in (
                "internal", "direct", "task", "assistant_message_id", "regeneration_message_id",
                "tool_approval_resume", "automation_id"))):
        return None

    turn = tuple(metadata.get(key) for key in ("user_id", "chat_id", "user_message_id", "message_id", "session_id"))
    user_id, chat_id, user_message_id, _, _ = turn
    if not all(isinstance(value, str) and value for value in turn) or actor.id != user_id:
        return None
    from open_webui.utils.chat_id import is_saved_chat_id

    message = metadata.get("user_message")
    if not (is_saved_chat_id(chat_id) and isinstance(message, dict)
            and message.get("id") == user_message_id and message.get("role") == "user"):
        return None
    return turn


def capture_native_skill_picker(body, metadata, request):
    """Keep the explicit inlet selection before 0.14 folds it into model defaults."""
    turn = _native_skill_picker_turn(metadata, request)
    picked = body.get("skill_ids")
    if turn is None or not isinstance(picked, list) or not all(isinstance(value, str) and value for value in picked):
        return
    selections = getattr(request.state, NATIVE_SKILL_PICKER, None)
    if selections is None:
        selections = {}
        setattr(request.state, NATIVE_SKILL_PICKER, selections)
    selections[id(metadata)] = (metadata, turn, frozenset(picked))


async def _native_preload_sources(body, metadata, request, user, resolved):
    """Attest only stock 0.14 read preloads from the current ACL/native owner.

    Native request filters run before preload_skills assigns its call IDs.
    Bind the expected arguments/result, not an ID or caller-provided hash.
    The consumer matches the exact pair and saves its native origin normally.
    """
    selections = getattr(getattr(request, "state", None), NATIVE_SKILL_PICKER, {})
    selection = selections.pop(id(metadata), None)
    if metadata.get("assistant_message_id") or user is None:
        return []
    candidates = [item for item in resolved.values() if isinstance(item, dict)
                  and item.get("type") == "builtin" and item.get("tool_id") == "builtin:view_skill"]
    if not candidates:
        return []
    try:
        from open_webui.utils.middleware import preload_skills
    except ImportError:
        return []
    if not callable(preload_skills):
        return []
    from open_webui.tools import builtin
    if not any(_executor_original(item.get("callable")) is builtin.view_skill for item in candidates):
        return []
    from open_webui.models.skills import Skills
    from open_webui.utils.middleware import hidden_tool_result, get_last_tool_result
    from employee_budget_provenance import PUBLIC_SKILL_ID, execution_arguments_digest

    context = metadata.get("chat_context") or {}
    # These are resolved native mentions, including the administrative Office
    # filter's activation. Do not turn all readable Skills into preloads.
    activated = set(context.get("mentioned_skill_ids") or [])
    if selection is not None:
        owner, turn, picked = selection
        if owner is metadata and turn[0] == user.id and turn == _native_skill_picker_turn(metadata, request):
            from open_webui.models.config import Config

            if not await Config.get("skills.lazy_loading.enable", False):
                activated.update(picked)
    activated.intersection_update(metadata.get("skill_ids") or [])
    available = sorted((row for row in await Skills.get_skills(user_id=user.id) if row.is_active),
                       key=lambda row: row.id)
    active_ids = {row.id for row in available}
    manifest = "".join(f'<skill>\n<id>{row.id}</id>\n<name>{row.name}</name>\n'
                       f'<description>{row.description or ""}</description>\n</skill>\n'
                       for row in available)
    output = []
    if manifest:
        manifest = "<available_skills>\n" + manifest + "</available_skills>"
        if get_last_tool_result(body.get("messages", []), "list_available_skills") != manifest:
            output.extend(hidden_tool_result("list_available_skills", manifest))
    local_metadata = {"chat_context": {**context,
                        "skill_versions": dict(context.get("skill_versions") or {})}}
    async def read(id):
        return await builtin.view_skill(id=id, __request__=request,
            __user__={"id": user.id, "role": getattr(user, "role", "user")},
            __metadata__=local_metadata)
    output.extend(await preload_skills(body.get("messages", []), activated & active_ids,
                                      {"callable": read}))
    result = []
    for index in range(0, len(output), 2):
        call, reply = output[index:index + 2]
        content = reply["output"][0]["text"]
        if reply.get("status") != "completed":
            continue
        descriptor = {"origin": "native_preload", "name": call["name"],
            "arguments_sha256": execution_arguments_digest(json.loads(call["arguments"])),
            "result_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest()}
        if call["name"] == "view_skill":
            value = json.loads(content)
            if value.get("id") == PUBLIC_SKILL_ID and isinstance(value.get("content"), str):
                version = local_metadata["chat_context"]["skill_versions"].get(PUBLIC_SKILL_ID)
                if version:
                    descriptor["public_skill"] = {"id": PUBLIC_SKILL_ID, "version_id": version,
                        "content_sha256": hashlib.sha256(value["content"].encode("utf-8")).hexdigest(),
                        "offset": 0, "length": len(value["content"])}
        result.append(descriptor)
    return result


def _native_instruction_span(body, content):
    """Bind only one exact native instruction, never its dynamic wrapper."""
    if not isinstance(content, str) or not content:
        return None
    candidates = []
    occurrences = 0
    def strings(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, list):
            for item in value:
                yield from strings(item)
        elif isinstance(value, dict):
            for item in value.values():
                yield from strings(item)
    for key in ("messages", "input", "instructions"):
        occurrences += sum(text.count(content) for text in strings(body.get(key)))
    if isinstance(body.get("instructions"), str):
        candidates.append(body["instructions"])
    for message in body.get("messages", body.get("input", [])) or []:
        if not isinstance(message, dict) or message.get("role") not in {"system", "developer"}:
            continue
        value = message.get("content")
        if isinstance(value, str):
            candidates.append(value)
        elif isinstance(value, list):
            candidates.extend(item["text"] for item in value if isinstance(item, dict)
                and item.get("type") in {"text", "input_text"} and isinstance(item.get("text"), str))
    matches = [text for text in candidates if text.count(content) == 1]
    if occurrences != 1 or len(matches) != 1:
        return None
    return {"content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "offset": matches[0].index(content), "length": len(content)}



async def _native_office_instruction(body, metadata, request):
    """Use the existing active administrative Filter's own instruction value."""
    if metadata.get("officecli_native_workflow") is not True:
        return None
    from open_webui.models.functions import Functions
    from open_webui.utils.plugin import get_function_module_from_cache

    identifier = "officecli_auto_attach_filter"
    owner = await Functions.get_function_by_id(identifier)
    if (owner is None or owner.id != identifier or owner.type != "filter"
            or owner.is_active is not True):
        return None
    try:
        module, _, _ = await get_function_module_from_cache(request, identifier, function=owner)
        spans = [_native_instruction_span(body, content) for content in (
            getattr(module, "officecli_instruction", None),
            getattr(module, "anonymizer_office_instruction", None))]
        return [span for span in spans if span] or None
    except Exception:
        # An unavailable optional source keeps normal protection.
        return None


async def native_anonymizer_permissions(body, metadata, request, user, root_chat_id, event_emitter=None,
                                        *, secret=None, office_workflow=False, saved_checkpoint=False, wire_model=None):
    """Adapt the actual resolved executor registry, not client tool names.

    Only the native builtin identities are admitted here. A custom Tool that
    shadows search_web stays an ordinary protected tool. Native request filters
    run after resolution, so the callable is available on this server boundary.
    """
    from employee_budget_provenance import tool_schema_digest, validate_anonymizer_context, ANONYMIZER_MAX_URL_HASHES
    from open_webui.tools import builtin

    native_metadata = getattr(request.state, "metadata", None)
    if native_metadata is not metadata:
        # Native saved-session fan-out copies metadata per model. The existing
        # cost signer has already ACL/model-checked this turn and bound its
        # signed root capsule on this request; object identity cannot bind it.
        from employee_budget_provenance import decode_root
        capsule = (metadata.get("chat_context") or {}).get("owui_budget_root")
        require(isinstance(native_metadata, dict) and user is not None and secret
                and metadata.get("task") in (None, "")
                and not metadata.get("direct")
                and all(metadata.get(key) == native_metadata.get(key)
                        for key in ("user_id", "chat_id", "session_id"))
                and isinstance(capsule, str) and bool(capsule)
                and getattr(request.state, "_owui_budget_root", None) == capsule,
                "anonymizer_native_context")
        root = decode_root(capsule, secret)
        require(root["sub"] == user.id == metadata.get("user_id")
                and root["root_chat_id"] == root_chat_id, "anonymizer_native_context")
        if metadata.get("internal") is True:
            # The native child owns its own chat/message; the existing cost
            # signer verified the signed parent's ACL/model before binding it.
            require(getattr(request.state, "internal", False) is True, "anonymizer_native_context")
        else:
            require(not metadata.get("internal")
                    and root["root_chat_id"] == metadata.get("chat_id")
                    and root["root_answer_id"] == metadata.get("message_id"), "anonymizer_native_context")
    require(not getattr(request.state, "_corp_anonymizer_source_error", False),
            "native source context could not be saved; model continuation is stopped")
    resolved = metadata.get("tools") or {}
    require(isinstance(resolved, dict), "anonymizer_native_tools")
    advertised = _advertised_tools(body)
    schema_roles = _native_schema_roles(resolved, advertised, request, user, metadata)
    public_skill = await _native_public_skill(body, metadata, user)
    native_preloads = await _native_preload_sources(body, metadata, request, user, resolved)
    office_instruction = await _native_office_instruction(body, metadata, request)
    approved = getattr(request.state, "_corp_anonymizer_urls", None)
    if approved is None:
        approved = set()
        request.state._corp_anonymizer_urls = approved
    require(isinstance(approved, set), "anonymizer_url_context")
    approved.update(await native_user_url_hashes(body, user, root_chat_id))
    history = None
    if secret and user is not None:
        history = await native_history_context(body, request, user, root_chat_id, secret,
            checkpoints_enabled=saved_checkpoint, model=wire_model, metadata=metadata)
        approved.update(history["url_hashes"])

    operations = {}
    for name, tool in resolved.items():
        if not isinstance(tool, dict) or tool.get("direct") or name not in advertised:
            continue
        function = tool.get("callable")
        original = _executor_original(function)
        if not callable(original):
            continue
        operation = None
        if tool.get("type") == "builtin" and tool.get("tool_id") == "builtin:search_web" and original is builtin.search_web:
            operation = "research_search"
        elif tool.get("type") == "builtin" and tool.get("tool_id") == "builtin:fetch_url" and original is builtin.fetch_url:
            operation = "research_fetch"
        elif (tool.get("type") == "builtin" and tool.get("tool_id") == "builtin:delegate_task"
              and original is getattr(builtin, "delegate_task", None)):
            operation = "delegate"
        elif (tool.get("type") is None and tool.get("tool_id") == CORPORATE_DELEGATION_TOOL
              and (tool.get("spec") or {}).get("name") == name):
            if _community_delegate_executor(request, function, name) is not None:
                operation = "delegate"
        if operation is None:
            continue
        require(tool_schema_digest(tool.get("spec")) == tool_schema_digest(advertised[name]),
                "anonymizer_resolved_schema")
        operations[name] = {"operation": operation, "tool_id": tool["tool_id"],
                            "schema_digest": tool_schema_digest(advertised[name])}
        if operation == "research_search" and not hasattr(function, "_anonymizer_builtin_original"):
            # The existing receipt binds the complete native result. Structured
            # result URLs qualify on demand; no second list of URL grants grows.
            async def search(*args, _function=function, _name=name, **kwargs):
                result = await _function(*args, **kwargs)
                await _record_native_execution(request, metadata, _name, kwargs, result, "research_search")
                return result
            search.__signature__ = inspect.signature(function)
            search._anonymizer_builtin_original = original
            tool["callable"] = search
        elif operation == "research_fetch" and not hasattr(function, "_anonymizer_builtin_original"):
            async def fetch(*args, _name=name, **kwargs):
                address = kwargs.get("url", args[0] if args else None)
                require(isinstance(address, str), "anonymizer_fetch_url")
                result = await native_fetch_with_links(request, address, user)
                serialized = json.dumps(result, ensure_ascii=False)
                await _record_native_execution(request, metadata, _name, kwargs, serialized, "research_fetch")
                return serialized
            fetch.__signature__ = inspect.signature(function)
            fetch._anonymizer_builtin_original = original
            tool["callable"] = fetch
    require(len(approved) <= ANONYMIZER_MAX_URL_HASHES, "anonymizer_url_limit: more than 512 destinations; native tool content is retained")
    if office_workflow:
        require(isinstance(secret, str) and bool(secret), "anonymizer_office_signer")
        operations.update(await _office_permissions(body, metadata, request, user, root_chat_id, secret, advertised, history=history))
    user_images = await native_user_image_hashes(body, request, user, root_chat_id)
    if user_images and not getattr(request.state, "_corp_anonymizer_image_notice", False):
        require(callable(event_emitter), "anonymizer_image_notice_unavailable")
        await event_emitter({"type": "status", "data": {"action": "anonymizer_image_disclosure",
            "description": "Изображения и скриншоты из вашего сообщения передаются выбранной внешней ИИ-модели в исходном виде. Обезличивание текста не скрывает сведения внутри изображения.",
            "done": True, "hidden": False}})
        request.state._corp_anonymizer_image_notice = True
    trusted_inputs = {cid: entry for cid, entry in history["trusted_inputs"].items()
                      if office_workflow or entry["kind"] in {"research_search", "research_fetch"}} if history is not None else {}
    return validate_anonymizer_context({"operations": operations, "url_hashes": sorted(approved),
        **({"schema_roles": schema_roles} if schema_roles else {}),
        **({"public_skill": public_skill} if public_skill else {}),
        **({"native_preloads": native_preloads} if native_preloads else {}),
        **({"office_instruction": office_instruction} if office_instruction else {}),
        **({"trusted_inputs": trusted_inputs} if trusted_inputs else {}),
        **({"inventory": sorted(history["inventory"]), "protocol_calls": history["protocol_calls"],
             "continuity": history["continuity"],
             **({"protected_content": True} if history.get("protected_content") else {}),
             **({"checkpoint_sha256": history["checkpoint_sha256"]} if "checkpoint_sha256" in history else {})} if history is not None else {}),
        "images": {"user_original_sha256": user_images,
                   "masked_office_sha256": sorted(getattr(request.state, "_corp_anonymizer_masked_office_images", set()))}})
