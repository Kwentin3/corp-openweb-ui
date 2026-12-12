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
# Public stock docstrings/signatures qualified on the deployed a621 image.
# A different release keeps ordinary protection until its content is qualified.
# This pin grants no permission to runtime user values or rendered instructions.
PUBLIC_BUILTIN_SOURCE_SHA256 = "e090238724bb955847f7d14dfa0c27b4d91a413dc0987ae81595bd46b86747f9"
# OfficeCLI 1.0.152 / CI339 source 0bdea363, qualified image 436b500d:
# actual runtime app.openapi() export, canonical UTF-8 JSON digest below.
# Includes the pinned CLI's formal batch command/op enum and typed Word route.
# Previous approved schema for rollback: a5f90273b7ade007173df10d506f8cbf48c160a530a972712b06082b4ff62241.
# Native loader display-info edits do not identify a release;
# its converted operation must separately match the approved raw operation.
# Requalify on producer/schema updates or retain NER.
# OpenAPI info/servers and execution args/results receive no disclosure grant.
PUBLIC_OFFICE_OPENAPI_SHA256 = '54c8a4de8229b325455c119165151d2598ec1f2603bec7507fa97a5fd75f9c8b'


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
    producers[id(metadata)] = {"secret": secret, "user": user, **outcome, "root_message_id": claims["root_answer_id"],
        "saved_checkpoint_required": (claims.get("anonymizer") or {}).get("saved_checkpoint") is True,
        "receipt": {"schema": 1, "actor_id": claims["sub"], "root_chat_id": claims["root_chat_id"],
            "context_id": claims["root_chat_id"], "producer": {"call_id": claims["jti"], "model": claims["model"],
                "chat_id": claims["chat_id"], "message_id": claims["answer_id"]},
            "inventory": [], "url_hashes": [], "protocol_calls": {}, "executions": {}}}


# Exact maintained6331070 Tool send adaptation, compiled for the qualified
# Python3.11 runtime. File/line-table presentation is not executable authority.
# Native v0.12.2 plugin exec inherits its annotations compiler flag.
DELEGATE_RESPONSE_SEND_CODE_SHA256 = "50a6ec15643f8bbabc8eb9bd0858f5c5af587df35d754f90130e212efa5e38e8"


def _community_delegate_executor(request, function, name):
    from open_webui.utils.plugin import get_tools_cache

    owner = get_tools_cache(request).get("corporate_document_delegation")
    if (owner is not None and name in {"run_sub_agent", "run_parallel_sub_agents"}
            and getattr(function, "__self__", None) is owner
            and getattr(function, "__func__", None) is getattr(type(owner), name, None)):
        return owner
    return None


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


def native_delegate_response_qualified(request, consumer=None):
    binding = getattr(request.state, "_corp_anonymizer_delegate_consumer", None)
    if (not isinstance(binding, tuple) or len(binding) != 4
            or binding[0] is not request
            or binding[1] is not getattr(request.state, "metadata", None)
            or binding[3] is not asyncio.current_task()):
        return False
    from open_webui.utils.plugin import get_tools_cache
    from open_webui.utils import middleware

    owner = get_tools_cache(request).get("corporate_document_delegation")
    original = getattr(owner, "run_sub_agent", None)
    if _community_delegate_executor(request, original, "run_sub_agent") is None:
        return False
    globals_ = original.__func__.__globals__
    send = globals_.get("_send_loop_request")
    if (not inspect.isfunction(send) or send.__globals__ is not globals_
            or binding[2] is not send or consumer is not None and consumer is not send
            or not callable(getattr(middleware, "get_provider_response_filters", None))
            or not callable(getattr(middleware, "provider_response_filter_handler", None))):
        return False
    code = send.__code__
    # This qualified send has no nested executable constants. Do not silently
    # admit a changed source/compiler or normalize executable constant content.
    if any(inspect.iscode(value) for value in code.co_consts):
        return False
    fields = ("co_argcount", "co_posonlyargcount", "co_kwonlyargcount", "co_nlocals",
              "co_stacksize", "co_flags", "co_code", "co_consts", "co_names", "co_varnames",
              "co_freevars", "co_cellvars", "co_name", "co_qualname", "co_exceptiontable")
    identity = tuple(getattr(code, field) for field in fields)
    return hashlib.sha256(repr(identity).encode()).hexdigest() == DELEGATE_RESPONSE_SEND_CODE_SHA256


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
    if response_event is not None and context.get("saved_checkpoint_required") is True:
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


async def _record_native_execution(request, metadata, name, arguments, result, kind, *, urls=None, file_id=None, source_sha256=None, response_roles=None):
    from employee_budget_provenance import sign_anonymizer_receipt, execution_arguments_digest, ANONYMIZER_MAX_URL_HASHES

    context = getattr(request.state, "_corp_anonymizer_native_producers", {}).get(id(metadata))
    if context is None:
        return  # Low-level component use has no native producer; it cannot persist authority.
    if urls is not None and len(urls) > ANONYMIZER_MAX_URL_HASHES:
        return  # The native result survives; the following request rejects URL overflow.
    arguments = {key: value for key, value in arguments.items() if not key.startswith("__")}
    descriptor = {"name": name, "arguments_sha256": execution_arguments_digest(arguments),
        "text_sha256": hashlib.sha256(_native_tool_text(result).encode()).hexdigest(), "kind": kind}
    if kind in {"masked_office", "office_response"}:
        descriptor.update(file_id=file_id, source_sha256=source_sha256)
        if response_roles:
            descriptor["response_roles"] = response_roles
    else:
        descriptor["url_hashes"] = sorted(set(urls or []))
    value = {**context["receipt"], "url_hashes": sorted(set(urls or [])), "executions": {str(uuid4()): descriptor}}
    try:
        receipt = sign_anonymizer_receipt(context["secret"], value)
        await persist_native_anonymizer_receipt(request, metadata, receipt)
    except Exception:
        # Preserve the actual tool result/history even if checkpointing fails;
        # reject model continuation instead of discarding the source text.
        request.state._corp_anonymizer_source_error = True


def _native_output_slots(message):
    from employee_budget_provenance import execution_arguments_digest

    calls, results = {}, {}
    for item in message.get("output") or []:
        if not isinstance(item, dict) or not isinstance(item.get("call_id"), str):
            continue
        call_id = item["call_id"]
        if item.get("type") == "function_call":
            try:
                arguments = item.get("arguments", "{}")
                arguments = json.loads(arguments) if isinstance(arguments, str) else arguments
                calls[call_id] = (item.get("name"), execution_arguments_digest(arguments))
            except (ValueError, TypeError):
                continue
        elif item.get("type") == "function_call_output" and item.get("status") != "failed":
            output = item.get("output")
            if isinstance(output, list):
                output = "".join(part.get("text", "") for part in output if isinstance(part, dict)
                    and part.get("type") in {"input_text", "output_text", "text"})
            if isinstance(output, str):
                results[call_id] = hashlib.sha256(output.encode()).hexdigest()
    return {call_id: (*call, results[call_id]) for call_id, call in calls.items() if call_id in results}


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
    producer = getattr(request.state, "_corp_anonymizer_native_producers", {}).get(id(metadata), {})
    if producer.get("root_message_id") and (producer.get("receipt", {}).get("producer") or {}).get("chat_id") != root_chat_id:
        metadata = {"chat_id": root_chat_id, "message_id": producer["root_message_id"]}
    active_messages = _active_history_messages(body, metadata, chat, messages, root_chat_id)
    prepared = {}
    call_ids = []
    result_ids = [message.get("tool_call_id") for message in body.get("messages") or []
        if isinstance(message, dict) and message.get("role") == "tool" and isinstance(message.get("content"), str)]
    texts = {message.get("tool_call_id"): hashlib.sha256(message["content"].encode()).hexdigest()
        for message in body.get("messages") or [] if isinstance(message, dict)
        and message.get("role") == "tool" and isinstance(message.get("content"), str)}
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
    result = {"inventory": set(), "url_hashes": set(), "protocol_calls": {}, "trusted_inputs": {}, "continuity": "new"}
    checkpoints = []
    opaque_origins = set()
    source_messages = {(root_chat_id, mid): message for mid, message in messages.items()}
    message_ids = {id(message): mid for mid, message in messages.items()}
    for message in active_messages:
        if not isinstance(message, dict):
            continue
        receipts = (message.get("meta") or {}).get(RECEIPT_META_KEY) or []
        require(isinstance(receipts, list), "anonymizer_history_receipts")
        container_active = bool(set(_native_output_slots(message)) & set(prepared))
        for receipt in receipts:
            receipt = verify_anonymizer_receipt(secret, receipt, actor_id=user.id, root_chat_id=root_chat_id)
            if receipt["producer"]["chat_id"] == root_chat_id:
                require(receipt["producer"]["message_id"] == message_ids[id(message)],
                    "anonymizer_history_receipt_message_owner")
            result["continuity"] = "existing"
            result["inventory"].update(receipt["inventory"])
            if checkpoints_enabled and "checkpoint_sha256" in receipt:
                require(message.get("role") == "assistant", "anonymizer_checkpoint_message_owner")
                saved = (message.get("meta") or {}).get(CHECKPOINT_META_KEY)
                require(isinstance(saved, dict), "anonymizer_checkpoint_missing")
                checkpoint = saved.get(receipt["producer"]["call_id"])
                require(anonymizer_checkpoint_digest(checkpoint) == receipt["checkpoint_sha256"], "anonymizer_checkpoint_binding")
                # Complete snapshots retain earlier producers' raw replay and
                # opaque state. Legacy v1 packets remain additive until the
                # next complete snapshot; never discard those call-local facts.
                if checkpoint.startswith("v2:"):
                    checkpoints.clear()
                checkpoints.append({"receipt": receipt, "checkpoint": checkpoint})
                if model is None or receipt["producer"]["model"] == model:
                    opaque_origins.update(receipt.get("opaque_protocol", []))
            for call_id, descriptor in receipt["protocol_calls"].items():
                if call_id in prepared:
                    require(call_id not in result["protocol_calls"] or result["protocol_calls"][call_id] == descriptor,
                            "anonymizer_conflicting_protocol_receipt")
                    result["protocol_calls"][call_id] = descriptor
            producer = receipt["producer"]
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
                matches = {call_id for call_id, values in slots.items() if values == (
                    execution["name"], execution["arguments_sha256"], execution["text_sha256"])}
                if (not matches and execution["kind"] in {"masked_office", "office_response"}
                        and native_delegate_response_qualified(request)):
                    # The stock utility loop retains live call/results without
                    # saving a separate child output. Only the same signed
                    # native execution can bind that exact live pair.
                    matches = {call_id for call_id, (name, arguments_sha256) in prepared.items()
                        if call_ids.count(call_id) == result_ids.count(call_id) == 1
                        and (name, arguments_sha256, texts.get(call_id)) == (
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
                    continue
                try:
                    _, actual, binding = await _office_file(execution["file_id"], user, root_chat_id, secret,
                        require_classified=execution["kind"] == "masked_office")
                except (ValueError, OSError):
                    continue
                if (actual != execution["source_sha256"] or execution["kind"] == "masked_office"
                        and binding["stage"] != "masked"):
                    continue
                for call_id in matches:
                    if (prepared.get(call_id) == (execution["name"], execution["arguments_sha256"])
                            and texts.get(call_id) == execution["text_sha256"]):
                        result["trusted_inputs"][call_id] = {key: execution[key]
                            for key in ("kind", "text_sha256", "file_id", "source_sha256")}
                        if execution.get("response_roles"):
                            result["trusted_inputs"][call_id]["response_roles"] = execution["response_roles"]
    if checkpoints_enabled:
        carrier = body.setdefault("litellm_metadata", {})
        require(isinstance(carrier, dict), "anonymizer_checkpoint_metadata")
        carrier.pop(ANONYMIZER_CHECKPOINT_INPUT, None)
        require(not (set(anonymizer_opaque_bindings(body)) - opaque_origins),
                "anonymizer_history_opaque_origin: hidden state has no verified source on protected input; history is retained")
        if checkpoints:
            bundle = checkpoints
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
    from employee_budget_provenance import ANONYMIZER_MAX_URL_HASHES

    require(user is not None and bool(user.id), "anonymizer_fetch_user")
    content, documents = await get_content_from_url(request, url, user=user)
    maximum = await Config.get("web.fetch.max_content_length")
    if content is not None and maximum and maximum > 0 and len(content) > maximum:
        content = content[:maximum] + "\n\n[Content truncated...]"
    result = {"content": content or "", "links": []}
    for document in documents:
        metadata = document.metadata
        if _url_hash(metadata.get("final_source")):
            result["final_source"] = metadata["final_source"]
        for address in metadata.get("links") or []:
            if _url_hash(address) and address not in result["links"]:
                result["links"].append(address)
                if len(result["links"]) > ANONYMIZER_MAX_URL_HASHES:
                    result["link_discovery_error"] = "more than 512 distinct destinations; model continuation is stopped"
                    break
        # The native handoff has already read this File under the real actor.
        # Keep each ID with its source rather than inventing a shared File ID.
        if isinstance(metadata.get("file_id"), str) and _url_hash(metadata.get("source")):
            result.setdefault("sources", []).append({"source": metadata["source"], "file_id": metadata["file_id"]})
        if result.get("link_discovery_error"):
            break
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


def _same_native_request(source, request):
    """Accept the stock isolated-state copy of the same authenticated ASGI request."""
    if source is request:
        return True
    from starlette.requests import Request
    if type(source) is not Request or type(request) is not Request:
        return False
    origin, current = source.scope, request.scope
    # isolate_request_state shallow-copies Request and scope, replacing state.
    # All connection/auth scope objects and transport callbacks remain original;
    # matching caller IDs, header bytes or application alone is insufficient.
    return (origin.get("type") == "http"
            and {"app", "headers", "method", "path"} <= origin.keys()
            and origin.keys() == current.keys()
            and all(origin[key] is current[key] for key in origin if key != "state")
            and source._receive is request._receive
            and source._send is request._send)


def _native_schema_roles(resolved, advertised, request, user, metadata):
    """Bind dispatch/header roles and separately qualified public documentation."""
    from types import CodeType
    import sys
    from employee_budget_provenance import tool_schema_digest

    # The resolver has already loaded this owner. No owner means no role.
    native = sys.modules.get("open_webui.utils.tools")
    builtin = sys.modules.get("open_webui.tools.builtin")
    if native is None or user is None:
        return {}
    public_builtin_source = False
    if builtin is not None:
        try:
            public_builtin_source = (hashlib.sha256(Path(builtin.__file__).read_bytes()).hexdigest()
                                     == PUBLIC_BUILTIN_SOURCE_SHA256)
        except (AttributeError, OSError, TypeError, ValueError):
            pass  # Unknown source is protected; module/name alone is no grant.
    headers = set()
    if getattr(native, "ENABLE_FORWARD_USER_INFO_HEADERS", False):
        headers = {name for name, field in (
            (native.FORWARD_SESSION_INFO_HEADER_CHAT_ID, "chat_id"),
            (native.FORWARD_SESSION_INFO_HEADER_MESSAGE_ID, "message_id"),
        ) if metadata.get(field)}
    codes, pending = set(), []
    owner_code = getattr(getattr(native, "get_tools", None), "__code__", None)
    if owner_code is not None:
        pending.append(owner_code)
    while pending:
        code = pending.pop()
        codes.add(id(code))
        pending.extend(item for item in code.co_consts if isinstance(item, CodeType))
    # Pure native conversion results live only for this synchronous scope call.
    # Bind reuse to the actual loaded owner, Config connection and exact source;
    # a changed loaded document must take the ordinary converter path again.
    converted_sources, approved_sources = {}, {}
    roles = {}
    for name, tool in resolved.items():
        if not isinstance(tool, dict) or tool.get("direct") or name not in advertised:
            continue
        original = _executor_original(tool.get("callable"))
        source, public_name, public_schema = None, False, False
        if tool.get("type") == "builtin":
            identifier = getattr(original, "__name__", "")
            if (builtin is None or getattr(builtin, identifier, None) is not original
                    or tool.get("tool_id") != "builtin:" + identifier):
                continue
            spec = native.get_builtin_tool_spec(original)
            public_name = True
            # The native owner derives this fresh spec from the stock function's
            # signature/type hints/docstring only. Injected user/files/metadata
            # bind to the executor separately and never enter this pure spec.
            public_schema = public_builtin_source
        elif tool.get("type") == "external":
            if id(getattr(original, "__code__", None)) not in codes:
                continue
            bound = inspect.getclosurevars(original).nonlocals
            if (not _same_native_request(bound.get("request"), request)
                    or getattr(bound.get("user"), "id", None) != user.id):
                continue
            source_metadata = bound.get("metadata")
            if (not isinstance(source_metadata, dict)
                    or any(source_metadata.get(field) != metadata.get(field)
                           for field in ("chat_id", "message_id"))):
                continue
            server = bound.get("tool_server_data")
            operation_id = bound.get("function_name")
            if not isinstance(server, dict) or not isinstance(operation_id, str):
                continue
            openapi = server.get("openapi")
            if not isinstance(openapi, dict):
                continue
            connection = bound.get("connection")
            source_raw = connection.get("spec") if isinstance(connection, dict) else None
            source_key = ((id(server), id(connection), id(openapi), source_raw)
                if isinstance(source_raw, str) and connection.get("spec_type") == "json" else None)
            cached = converted_sources.get(source_key) if source_key is not None else None
            try:
                unchanged = cached is not None and cached[0] == openapi
            except Exception:
                unchanged = False  # Unsupported snapshot comparison is not a grant.
            if not unchanged:
                try:
                    snapshot = copy.deepcopy(openapi)
                except Exception:
                    snapshot = None  # Unsupported source retains the uncached path.
                converted = native.convert_openapi_to_tool_payload(openapi)
                if source_key is not None and snapshot is not None:
                    converted_sources[source_key] = (snapshot, converted)
            else:
                converted = cached[1]
            matches = [native.clean_openai_tool_schema(item)
                       for item in converted
                       if item.get("name") == operation_id]
            if len(matches) != 1:
                continue
            spec = matches[0]
            source = openapi, operation_id
            public_name = (tool.get("tool_id") == OFFICE_TOOL_ID
                           and bound.get("server_id") == OFFICE_SERVER_ID
                           and server.get("id") == OFFICE_SERVER_ID)
            # get_tool_servers_data overwrites loaded OpenAPI info from the
            # connection's display metadata. Qualify the original Config spec
            # retained by this exact native closure, then independently bind
            # the loaded operation. Raw source identity alone never approves
            # a changed loaded contract or any of its unconsumed extra fields.
            connection = bound.get("connection")
            raw = connection.get("spec") if isinstance(connection, dict) else None
            if public_name and isinstance(connection, dict) and connection.get("spec_type") == "url":
                # The native Tool Server resolver loaded this schema from the
                # administrator-configured Office URL for this exact operation.
                public_schema = True
            elif (public_name and isinstance(connection, dict)
                    and connection.get("spec_type") == "json" and isinstance(raw, str)):
                approved_key = (id(connection), raw)
                if approved_key not in approved_sources:
                    try:
                        approved = json.loads(raw)
                        approved_digest = hashlib.sha256(json.dumps(approved, ensure_ascii=False,
                            sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
                    except (ValueError, TypeError):
                        approved_digest = None
                    approved_sources[approved_key] = (native.convert_openapi_to_tool_payload(approved)
                        if approved_digest and approved_digest == PUBLIC_OFFICE_OPENAPI_SHA256 else [])
                approved_matches = [native.clean_openai_tool_schema(item)
                    for item in approved_sources[approved_key] if item.get("name") == operation_id]
                public_schema = (len(approved_matches) == 1
                    and tool_schema_digest(approved_matches[0]) == tool_schema_digest(spec))
        else:
            continue
        # Recomputed caller hashes cannot turn an arbitrary alias into the
        # dispatch identifier owned by the native function/OpenAPI operation.
        if (spec.get("name") != name
                or tool_schema_digest(spec) != tool_schema_digest(tool.get("spec"))
                or tool_schema_digest(spec) != tool_schema_digest(advertised[name])):
            continue
        descriptor = {"schema_digest": tool_schema_digest(advertised[name]),
                      **({"name": True} if public_name else {}),
                      **({"public_schema": True} if public_schema else {})}
        if source and headers:
            openapi, operation_id = source
            occurrences = [(path, operation)
                for path in openapi.get("paths", {}).values() if isinstance(path, dict)
                for method, operation in path.items()
                if method in native.OPENAPI_HTTP_METHODS and isinstance(operation, dict)
                and operation.get("operationId") == operation_id]
            if len(occurrences) != 1:
                continue
            path, operation = occurrences[0]
            parameters = [*path.get("parameters", []), *operation.get("parameters", [])]
            properties = spec.get("parameters", {}).get("properties", {})
            body = operation.get("requestBody") or {}
            body_properties = [native.resolve_schema(media.get("schema", {}), openapi.get("components", {})).get("properties", {})
                               for media in body.get("content", {}).values() if isinstance(media, dict)]
            approved = [header for header in headers if header in properties
                and {item.get("in") for item in parameters if isinstance(item, dict)
                     and item.get("name") == header} == {"header"}
                and not any(header in item for item in body_properties)]
            if approved:
                descriptor["properties"] = sorted(approved)
        if descriptor.get("name") is True or descriptor.get("properties"):
            roles[name] = descriptor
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
        if not isinstance(message, dict) or message.get("role") != "user":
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
            if not isinstance(message, dict) or message.get("role") != "user":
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



def _cached_word_replacements(params):
    """Only the qualified API's canonical plain-cache batch can gain preview authority."""
    from xml.dom import minidom
    from xml.parsers.expat import ExpatError
    commands = params.get("commands")
    if not isinstance(commands, list) or not commands:
        return False
    index = r"(?:\[[1-9][0-9]*\])?"
    path = (rf"/w:document/w:body/(?:w:p{index}|"
            rf"w:tbl{index}/w:tr{index}/w:tc{index}/w:p{index})/w:r{index}/w:t")
    namespace = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    for command in commands:
        if (not isinstance(command, dict)
                or set(command) != {"command", "part", "xpath", "action", "xml"}
                or command["command"] != "raw-set" or command["part"] != "/document"
                or command["action"] != "replace" or not isinstance(command["xpath"], str)
                or re.fullmatch(path, command["xpath"]) is None
                or not isinstance(command["xml"], str) or "<!" in command["xml"] or "<?" in command["xml"]):
            return False
        try:
            element = minidom.parseString(command["xml"]).documentElement
            if (element.tagName != "w:t" or element.namespaceURI != namespace
                    or dict(element.attributes.items()) != {"xmlns:w": namespace, "xml:space": "preserve"}
                    or any(node.nodeType != node.TEXT_NODE for node in element.childNodes)):
                return False
        except (ExpatError, ValueError):
            return False
    return True

def _office_response_contract(tool, name, advertised, request, user, metadata):
    """Reuse the native resolver owner; caller schemas cannot issue result roles."""
    if not _native_schema_roles({name: tool}, {name: advertised[name]}, request, user, metadata).get(name, {}).get("name"):
        return None
    original = _executor_original(tool["callable"])
    bound = inspect.getclosurevars(original).nonlocals
    native = __import__("sys").modules["open_webui.utils.tools"]
    openapi = bound["tool_server_data"]["openapi"]
    operations = [operation for path in openapi.get("paths", {}).values() if isinstance(path, dict)
        for method, operation in path.items() if method in native.OPENAPI_HTTP_METHODS
        and isinstance(operation, dict) and operation.get("operationId") == bound["function_name"]]
    if len(operations) != 1:
        return None
    response = operations[0].get("responses", {}).get("200", {}).get("content", {}).get("application/json", {}).get("schema", {})
    schema = native.resolve_schema(response, openapi.get("components", {}))
    result = schema.get("properties", {}).get("officecli_result", {})
    branches = result.get("anyOf", [result])
    typed = [branch for branch in branches if isinstance(branch, dict) and branch.get("$id")
             and branch.get("type") == "object" and branch.get("properties")]
    if len(typed) != 1:
        return None
    schema["properties"]["officecli_result"] = typed[0]
    return {"schema_id": typed[0]["$id"], "schema_sha256": hashlib.sha256(json.dumps(schema,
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
    # Match the versioned public producer contract, never an Any-body shape.
    return (contract is not None and contract["schema_id"] == "urn:officecli:1.0.152:word:view:text"
            and data.get("source") == "officecli v1.0.152"
            and payload.get("command", "view") == "view" and payload.get("mode", "annotated") == "text")


async def _office_permissions(body, metadata, request, user, root_chat_id, secret, advertised):
    """Reuse native File ownership/classification and the registered Office API."""
    from employee_budget_provenance import tool_schema_digest
    from open_webui.models.chats import Chats

    creates = {"create_office_document": "docx", "create_office_spreadsheet": "xlsx", "create_office_presentation": "pptx"}
    applies = {"apply_office_batch": "docx", "apply_office_spreadsheet_batch": "xlsx", "apply_office_presentation_batch": "pptx"}
    inspects = {"inspect_office_document": "docx", "inspect_office_spreadsheet": "xlsx", "inspect_office_presentation": "pptx"}
    candidates = getattr(request.state, "_corp_anonymizer_office_ids", None)
    if candidates is None:
        candidates = set()
        request.state._corp_anonymizer_office_ids = candidates
    # A native child can publish a file between parent model rounds. Refresh
    # the locator from the root each time; File owner, signature and bytes below
    # remain the authority for every candidate.
    chat = await Chats.get_chat_by_id_and_user_id(root_chat_id, user.id)
    require(chat is not None, "anonymizer_office_chat_owner")
    for message in ((getattr(chat, "chat", None) or {}).get("history", {}).get("messages", {}) or {}).values():
        if not isinstance(message, dict):
            continue
        for file in message.get("files") or []:
            if isinstance(file, dict) and isinstance(file.get("id"), str):
                candidates.add(file["id"])
    bindings = {}
    for file_id in sorted(candidates)[-32:]:
        try:
            _, _, binding = await _office_file(file_id, user, root_chat_id, secret)
        except (ValueError, OSError):
            continue  # An ordinary unclassified attachment never grants a bypass.
        if binding["stage"] == "masked":
            bindings[file_id] = binding
    operations = {}
    for name, tool in (metadata.get("tools") or {}).items():
        if (not isinstance(tool, dict) or tool.get("tool_id") != OFFICE_TOOL_ID
                or tool.get("type") != "external" or tool.get("direct") or name not in advertised):
            continue
        function = tool.get("callable")
        if not callable(function):
            continue
        spec = tool.get("spec") or {}
        operation = spec.get("name")
        if operation not in creates and operation not in applies and operation not in inspects and operation != "render_office_file":
            continue
        # Native resolver closures are actual Python objects; a JSON metadata
        # picture of an executor cannot satisfy this boundary.
        original = _executor_original(function)
        if getattr(original, "__module__", None) != "open_webui.utils.tools":
            continue
        require(tool_schema_digest(spec) == tool_schema_digest(advertised[name]), "anonymizer_office_schema")
        if operation in applies:
            format = applies[operation]
            operations[name] = {"operation": "office_finalize_" + format, "tool_id": tool["tool_id"],
                "schema_digest": tool_schema_digest(advertised[name]),
                "files": {fid: value["sha256"] for fid, value in bindings.items() if value["format"] == format}}
        if hasattr(function, "_anonymizer_office_original"):
            continue
        contract = (_office_response_contract(tool, name, advertised, request, user, metadata)
                    if operation == "inspect_office_document" else None)
        async def office(*args, _function=function, _operation=operation, _name=name, _contract=contract,
                         _tool=tool, **kwargs):
            format = creates.get(_operation, applies.get(_operation))
            source = None
            if _operation in applies or _operation == "render_office_file":
                file_id = kwargs.get("file_id")
                if file_id:
                    try:
                        _, _, source = await _office_file(file_id, user, root_chat_id, secret)
                    except (ValueError, OSError):
                        source = None
                if _operation == "render_office_file":
                    require(source is not None and source["stage"] in {"masked", "approved_baseline"}, "anonymizer_office_preview_source")
                if kwargs.get("anonymizer_finalize"):
                    require(source is not None and source["stage"] == "masked"
                            and kwargs.get("expected_source_sha256") == source["sha256"], "anonymizer_office_final_source")
            result = await _function(*args, **kwargs)
            data, headers = result if isinstance(result, tuple) and len(result) == 2 else (result, {})
            if _operation in inspects and isinstance(data, dict) and data.get("file_id"):
                file_id = data["file_id"]
                payload = kwargs.get("command_payload") or {}
                typed = _contract if _office_response_applicable(_contract, data, payload) else None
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
                        **({"response_roles": _office_response_roles(typed)} if typed else {}))
            elif _operation == "render_office_file":
                require(isinstance(data, str) and data.startswith("data:image/png;base64,")
                        and headers.get("X-OfficeCLI-Source-SHA256") == source["sha256"], "anonymizer_office_preview_snapshot")
                request.state._corp_anonymizer_masked_office_images = getattr(
                    request.state, "_corp_anonymizer_masked_office_images", set()) | {hashlib.sha256(data.encode()).hexdigest()}
            elif isinstance(data, dict) and data.get("result_file_id") and data.get("result_sha256"):
                cached = (_operation == "apply_office_batch" and source is not None
                          and kwargs.get("expected_source_sha256") == source["sha256"]
                          and _cached_word_replacements(kwargs))
                if cached:
                    # The fresh approved raw spec binds the API's actual cached-target
                    # validation. Generic raw-set on older/unqualified APIs grants nothing.
                    cached = _native_schema_roles({_name: _tool}, {_name: advertised[_name]},
                        request, user, metadata).get(_name, {}).get("public_schema") is True
                masked = (_operation in creates or source is not None and source["stage"] in {"masked", "approved_baseline"}) and (
                    _plain_office_creation(kwargs) or cached)
                stage = "final" if kwargs.get("anonymizer_finalize") else "masked" if masked else None
                if stage:
                    baseline = ({"file_id": source["file_id"], "sha256": source["sha256"]} if source is not None
                        and source["stage"] == "approved_baseline" else source.get("baseline") if source else None)
                    await _classify_office_file(data["result_file_id"], data["result_sha256"], format, stage,
                                                user, root_chat_id, secret, baseline=baseline)
                    candidates.add(data["result_file_id"])
                    data["anonymizer_stage"] = "masked_with_approved_baseline" if stage == "masked" and baseline else stage
                    if stage == "final":
                        data["final_layout_check"] = "employee: names of different lengths can change wrapping"
            return result
        office.__signature__ = inspect.signature(function)
        office._anonymizer_office_original = original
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
    Only that unchanged reviewed body is public; its wrapper remains NER input.
    A missing/stale/ambiguous source simply keeps ordinary protection.
    """
    from employee_budget_provenance import PUBLIC_SKILL_ID, public_skill_release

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
    if not public_skill_release(piece):
        return None
    # Permission covers these reviewed bytes, not the mutable profile/wrapper.
    # Native model rendering and its per-round bypass stay with their owners.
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
    return piece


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
    advertised = {}
    for schema in body.get("tools") or []:
        if not isinstance(schema, dict) or schema.get("type") != "function":
            continue
        spec = schema.get("function", schema)
        name = spec.get("name") if isinstance(spec, dict) else None
        require(isinstance(name, str) and name not in advertised, "anonymizer_ambiguous_tools")
        advertised[name] = schema

    schema_roles = _native_schema_roles(resolved, advertised, request, user, metadata)
    public_skill = await _native_public_skill(body, metadata, user)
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
        elif (tool.get("tool_id") == "corporate_document_delegation"
              and (tool.get("spec") or {}).get("name") in {"run_sub_agent", "run_parallel_sub_agents"}):
            if _community_delegate_executor(request, original, tool["spec"]["name"]) is not None:
                operation = "delegate"
        if operation is None:
            continue
        require(tool_schema_digest(tool.get("spec")) == tool_schema_digest(advertised[name]),
                "anonymizer_resolved_schema")
        operations[name] = {"operation": operation, "tool_id": tool["tool_id"],
                            "schema_digest": tool_schema_digest(advertised[name])}
        if operation == "research_search" and not hasattr(function, "_anonymizer_builtin_original"):
            # Preserve the existing native callable/loader and only retain hashes
            # of structured result URLs for the following model round.
            async def search(*args, _function=function, _name=name, **kwargs):
                result = await _function(*args, **kwargs)
                urls = set()
                try:
                    rows = json.loads(result) if isinstance(result, str) else result
                except (ValueError, TypeError):
                    rows = None
                if isinstance(rows, list):
                    for row in rows:
                        digest = _url_hash(row.get("link")) if isinstance(row, dict) else None
                        if digest:
                            approved.add(digest)
                            urls.add(digest)
                if urls:
                    await _record_native_execution(request, metadata, _name, kwargs, result, "research_search", urls=urls)
                return result
            search.__signature__ = inspect.signature(function)
            search._anonymizer_builtin_original = original
            tool["callable"] = search
        elif operation == "research_fetch" and not hasattr(function, "_anonymizer_builtin_original"):
            async def fetch(*args, _name=name, **kwargs):
                address = kwargs.get("url", args[0] if args else None)
                require(isinstance(address, str), "anonymizer_fetch_url")
                result = await native_fetch_with_links(request, address, user)
                for link in result["links"]:
                    approved.add(_url_hash(link))
                if result.get("final_source") and _url_hash(result["final_source"]):
                    approved.add(_url_hash(result["final_source"]))
                serialized = json.dumps(result, ensure_ascii=False)
                urls = {_url_hash(link) for link in result["links"]}
                if result.get("final_source") and _url_hash(result["final_source"]):
                    urls.add(_url_hash(result["final_source"]))
                if urls:
                    await _record_native_execution(request, metadata, _name, kwargs, serialized, "research_fetch", urls=urls)
                return serialized
            fetch.__signature__ = inspect.signature(function)
            fetch._anonymizer_builtin_original = original
            tool["callable"] = fetch
    require(len(approved) <= ANONYMIZER_MAX_URL_HASHES, "anonymizer_url_limit: more than 512 destinations; native tool content is retained")
    if office_workflow:
        require(isinstance(secret, str) and bool(secret), "anonymizer_office_signer")
        operations.update(await _office_permissions(body, metadata, request, user, root_chat_id, secret, advertised))
    user_images = await native_user_image_hashes(body, request, user, root_chat_id)
    if user_images and not getattr(request.state, "_corp_anonymizer_image_notice", False):
        require(callable(event_emitter), "anonymizer_image_notice_unavailable")
        await event_emitter({"type": "status", "data": {"action": "anonymizer_image_disclosure",
            "description": "Изображения и скриншоты из вашего сообщения передаются выбранной внешней ИИ-модели в исходном виде. Обезличивание текста не скрывает сведения внутри изображения.",
            "done": True, "hidden": False}})
        request.state._corp_anonymizer_image_notice = True
    trusted_inputs = history["trusted_inputs"] if history is not None and office_workflow else {}
    return validate_anonymizer_context({"operations": operations, "url_hashes": sorted(approved),
        **({"schema_roles": schema_roles} if schema_roles else {}),
        **({"public_skill": public_skill} if public_skill else {}),
        **({"trusted_inputs": trusted_inputs} if trusted_inputs else {}),
        **({"inventory": sorted(history["inventory"]), "protocol_calls": history["protocol_calls"],
             "continuity": history["continuity"],
             **({"checkpoint_sha256": history["checkpoint_sha256"]} if "checkpoint_sha256" in history else {})} if history is not None else {}),
        "images": {"user_original_sha256": user_images,
                   "masked_office_sha256": sorted(getattr(request.state, "_corp_anonymizer_masked_office_images", set()))}})
