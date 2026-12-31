"""
title: Employee budget cost display
author: Corporate Open WebUI
version: 0.1.0
description: Sign native chat or authenticated API attribution; display saved-chat costs from the existing LiteLLM spend owner.
required_open_webui_version: 0.12.2

Mount provenance.py as /app/backend/employee_budget_provenance.py and
cost_readback.py as /app/backend/employee_budget_cost_readback.py. Install this
file with the native Functions API as an active global Filter. Native connection
binding scopes signing to the managed gateway; model attachments remain compatible.
It is mandatory; UserValves changes only future display, never signing/budgets.
"""

from __future__ import annotations

from decimal import Decimal
import json
import logging
import os
import uuid

from pydantic import BaseModel, Field
from fastapi import HTTPException


ROOT_CAPSULE = "owui_budget_root"
ROOT_STATE = "_owui_budget_root"
OBSERVED_IDS = "_owui_budget_observed_provider_ids"
OBSERVED_CALL_IDS = "_owui_budget_observed_call_ids"
UNBOUND_RESPONSE = "_owui_budget_unbound_response"
ISSUED_SCOPE = "_owui_budget_current_scope"
SKIPPED_SCOPE = "_owui_budget_skipped_scope"
API_OPERATION = "_owui_budget_api_operation"
RESPONSE_SCOPES = "_corp_anonymizer_response_scopes"
STAFF_OFF_NOTICES = "_corp_anonymizer_off_notices"
log = logging.getLogger(__name__)


def require(condition: bool, code: str) -> None:
    if not condition:
        raise ValueError("Budget context could not be verified (" + code + ").")


def canonical_uuid(value, code):
    try:
        parsed = str(uuid.UUID(value))
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Budget context could not be verified (" + code + ").") from None
    require(parsed == value, code)
    return parsed


def display_enabled(user):
    valves = (user or {}).get("valves")
    return valves.get("enabled", True) if isinstance(valves, dict) else getattr(valves, "enabled", True)


def replace_provenance(body, token):
    existing = body.get("litellm_metadata")
    require(existing is None or isinstance(existing, dict), "metadata_type")
    carrier = dict(existing or {})
    carrier.pop("spend_logs_metadata", None)
    carrier["owui_budget_provenance"] = token
    body["litellm_metadata"] = carrier


def money_text(amount, places=4):
    unit = Decimal(1).scaleb(-places)
    if 0 < amount < unit:
        return "<$" + format(unit, f".{places}f")
    whole, _, fraction = format(amount, f".{places}f").partition(".")
    fraction = fraction.rstrip("0").ljust(2, "0")
    return "$" + whole + "." + fraction


async def monthly_balance_text(request, actor, metadata, scope):
    """Represent the existing self-only monthly owner; never calculate a balance."""
    try:
        from open_webui.models.functions import Functions
        from open_webui.models.users import Users
        from open_webui.utils.plugin import get_function_module_from_cache

        user_id = canonical_uuid(scope.get("user_id"), "user_id")

        async def verified_user():
            require(request is not None and isinstance(actor, dict)
                    and actor.get("id") == user_id and metadata.get("user_id") == user_id
                    and metadata.get(ISSUED_SCOPE) == scope
                    and metadata.get("chat_id") == scope.get("root_chat_id")
                    and metadata.get("message_id") == scope.get("root_answer_id")
                    and metadata.get("task") in (None, "") and not metadata.get("internal")
                    and not metadata.get("direct") and not getattr(request.state, "direct", False)
                    and not getattr(request.state, "internal", False)
                    and getattr(request.state, "auth_type", None) != "api_key"
                    and getattr(getattr(request.state, "user", None), "id", user_id) == user_id,
                    "monthly_caller")
            user = await Users.get_user_by_id(user_id)
            require(user is not None and user.id == user_id and user.role in ("user", "admin"), "active_user")
            return user

        user = await verified_user()
        role = user.role
        owner = await Functions.get_function_by_id("employee_budget_monthly_view")
        require(owner is not None and owner.type == "event" and owner.is_active is True, "monthly_owner")
        module, _, _ = await get_function_module_from_cache(request, "employee_budget_monthly_view", function=owner)
        response = await module.read_monthly(request, user, None, include_models=False)
        require(response.status_code == 200, "monthly_response")
        snapshot = json.loads(response.body)
        require(isinstance(snapshot, dict)
                and {"user_id", "budget_usd", "remaining_usd", "budget_duration"} <= snapshot.keys()
                and snapshot["user_id"] == user_id and snapshot["budget_duration"] == "1mo", "monthly_snapshot")
        cap, remaining = snapshot["budget_usd"], snapshot["remaining_usd"]
        if cap is None:
            require(remaining is None and role == "admin", "monthly_unlimited")
            value = "Без лимита"
        else:
            require(isinstance(cap, str) and isinstance(remaining, str), "monthly_amount")
            cap, remaining = Decimal(cap), Decimal(remaining)
            require(cap.is_finite() and cap >= 0 and remaining.is_finite(), "monthly_amount")
            value = "Остаток: " + money_text(remaining, places=2)
        require((await verified_user()).role == role, "monthly_role_changed")
        return value
    except Exception:
        # A missing/failed optional read never removes already confirmed costs.
        return "Остаток недоступен"


async def native_answer(chat_id, answer_id, user, *, permission="write", owner_only=False):
    from open_webui.models.chats import Chats

    chat = await Chats.get_accessible_chat_by_id(chat_id, user, permission=permission)
    require(chat is not None and (not owner_only or chat.user_id == user.id), "chat_access")
    message = await Chats.get_message_by_id_and_message_id(chat_id, answer_id)
    require(isinstance(message, dict) and message.get("role") == "assistant"
            and (message.get("user_id") or chat.user_id) == user.id, "answer_owner")
    return message


def native_1c_saved_root(request, metadata, user_id):
    """Native API-key owner on the synchronous saved 1C chat route."""
    state = request.state
    initial = getattr(state, "metadata", None)
    return (
        user_id == os.environ.get("OWUI_1C_API_OWNER_ID")
        and getattr(state, "auth_type", None) == "api_key"
        and getattr(getattr(state, "user", None), "id", None) == user_id
        and request.scope.get("method") == "POST"
        and request.scope.get("path") in {"/api/chat/completions", "/api/v1/chat/completions"}
        and not getattr(state, "internal", False)
        and not getattr(state, "subagent", False)
        and isinstance(initial, dict)
        and initial.get("user_id") == user_id
        and all(initial.get(name) and initial[name] == metadata.get(name)
                for name in ("chat_id", "message_id", "user_message_id"))
        and not any(value.get(name) for value in (initial, metadata)
                    for name in ("task", "internal", "subagent", "automation_id", "session_id"))
    )


def native_arena_answer(message, body, metadata, request, model):
    """Recognize the native wrapper/selection pair without choosing a model."""
    models = getattr(request.app.state, "MODELS", {})
    original = metadata.get("model")
    server_metadata = getattr(request.state, "metadata", None)
    # main owns the wrapper object and metadata; middleware owns the selected
    # cached object. Saved-session fan-out shallow-copies the native metadata.
    return (isinstance(models, dict) and isinstance(original, dict)
            and isinstance(server_metadata, dict)
            and original.get("owned_by") == "arena"
            and models.get(original.get("id")) is original
            and server_metadata.get("model") is original
            and getattr(request.state, "model_id", None) == original.get("id")
            and all(server_metadata.get(key) == metadata.get(key) for key in ("user_id", "chat_id"))
            and message.get("model") == original.get("id")
            and isinstance(model, dict) and model.get("owned_by") != "arena"
            and models.get(body.get("model")) is model
            and metadata.get("selected_model_id") == body.get("model") == model.get("id"))


async def completed_nonstream_call(body, metadata, scope, request):
    from open_webui.models.users import Users

    user_id = canonical_uuid(scope.get("user_id"), "user_id")
    chat_id = canonical_uuid(scope.get("root_chat_id"), "chat_id")
    answer_id = canonical_uuid(scope.get("root_answer_id"), "answer_id")
    require(request is not None and metadata.get("user_id") == user_id
            and body.get("chat_id") == chat_id and body.get("id") == answer_id
            and isinstance(scope.get("model"), str) and bool(scope["model"])
            and body.get("model") == scope["model"], "completed_answer_scope")
    user = await Users.get_user_by_id(user_id)
    require(user is not None and user.id == user_id and user.role in ("user", "admin"), "active_user")
    message = await native_answer(chat_id, answer_id, user)
    require(message.get("id") == answer_id and message.get("model") == scope["model"]
            and message.get("done") is True and message.get("error") is None, "completed_answer")
    return canonical_uuid(scope.get("call_id"), "call_id")


async def native_connection(body, model, request, ledger_base_url, *, allow_other_gateway=False):
    """Check existing owner output; leave transport/model selection to the router."""
    from employee_budget_webui_model_binding import native_connection as bind

    return await bind(body, model, request, ledger_base_url, require=require,
                      allow_other_gateway=allow_other_gateway)


class Filter:
    class Valves(BaseModel):
        priority: int = Field(default=1000, description="Run after filters that prepare model context.")
        ledger_base_url: str = Field(default="", description="Existing LiteLLM root URL, without /v1.")
        # Native Functions stores Valves.model_dump() as JSON; SecretStr is not
        # JSON-serializable on that path. This admin-only value is never UserValves.
        ledger_read_key: str = Field(default="", description="Native viewer key restricted to the session spend route.",
                                     json_schema_extra={"format": "password", "writeOnly": True})
        # Functions Valves require the current admin role. Tool Valves also
        # permit their owner after demotion, so a management key cannot live there.
        ledger_admin_key: str = Field(default="", description="Native budget management key; current administrators only.",
                                      json_schema_extra={"format": "password", "writeOnly": True})
        default_budget_template: dict | None = Field(default=None,
            description="Explicit common monthly budget template for new employees; never rewrites existing budgets.")
        provider_balance_snapshots: dict = Field(default_factory=dict,
            description="Last manually checked provider balances; informational only, never spend or budget state.")
        service_payer_id: str = Field(default="",
            description="Native service budget identity; used only by qualified signed service tasks.")
        read_wait_seconds: float = Field(default=8.0, ge=0, le=10)
        anonymizer_operations: bool = Field(default=False,
            description="Attest resolved native Research operations for the common anonymizer; never a model/key bypass.")
        anonymizer_response_barrier: bool = Field(default=False,
            description="Require the qualified saved-chat provider-response barrier. Unsupported protected routes fail before dispatch.")
        anonymizer_office_workflow: bool = Field(default=False,
            description="Attest masked Office previews and bound final local restoration through the registered OfficeCLI API.")

    class UserValves(BaseModel):
        enabled: bool = Field(default=True, description="Show newly confirmed response/chat costs. Accounting and limits always apply.")

    def __init__(self):
        self.valves = self.Valves()
        self.toggle = False

    async def inlet(self, body: dict, __metadata__: dict = None, __request__=None) -> dict:
        from employee_budget_webui_model_binding import staff_anonymizer_mode

        mode = staff_anonymizer_mode()
        if (mode == "on" or mode is None and self.valves.anonymizer_operations) and body.get("skill_ids"):
            from employee_budget_anonymizer_native import capture_native_skill_picker
            capture_native_skill_picker(body, __metadata__, __request__)
        return body

    async def request(self, body: dict, __user__: dict = None, __metadata__: dict = None,
                      __request__=None, __model__: dict = None, __event_emitter__=None) -> dict:
        from employee_budget_provenance import decode_api_call, decode_call, decode_root, encode_api_call, encode_call, encode_root
        from employee_budget_webui_model_binding import staff_anonymizer_mode
        from open_webui.models.users import Users

        mode = staff_anonymizer_mode()
        response_barrier = mode == "on" if mode is not None else self.valves.anonymizer_response_barrier
        operations = mode == "on" if mode is not None else self.valves.anonymizer_operations
        office_workflow = mode == "on" if mode is not None else self.valves.anonymizer_office_workflow

        metadata = __metadata__
        require(isinstance(metadata, dict) and __request__ is not None and isinstance(__user__, dict), "server_context")
        # Browser-managed direct completions never reach the protected proxy.
        # Reject before client model fields can select a non-provider/Pipe skip.
        require(not (response_barrier or mode is not None)
                or not (metadata.get("direct") or getattr(__request__.state, "direct", False)),
                "unsupported_task_or_direct")
        # Request-local decisions are issued here after native route resolution.
        # Neither incoming metadata nor a missing receipt can exempt a round.
        response_scopes = getattr(__request__.state, RESPONSE_SCOPES, None)
        if response_scopes is None:
            response_scopes = {}
            setattr(__request__.state, RESPONSE_SCOPES, response_scopes)
        response_scopes.pop(id(metadata), None)
        metadata.pop(SKIPPED_SCOPE, None)
        require(isinstance(__model__, dict) and __model__.get("id") == body.get("model"), "model_owner")
        task = metadata.get("task")
        # Task metadata belongs to the native dispatch, never the provider body.
        # An arbitrary task name must not exempt a managed personal call.
        auxiliary = (getattr(__request__.state, "metadata", None) is metadata
                     and isinstance(task, str)
                     and task in {"title_generation", "follow_up_generation", "tags_generation",
                                  "emoji_generation", "query_generation", "image_prompt_generation",
                                  "autocomplete_generation", "function_calling", "moa_response_generation"})
        if (__model__.get("owned_by") != "openai" or __model__.get("pipe")
                or auxiliary and not response_barrier):
            response_scopes[id(metadata)] = {"metadata": metadata, "protected": False}
            metadata[SKIPPED_SCOPE] = True
            metadata.pop(ISSUED_SCOPE, None)
            return body
        binding = await native_connection(body, __model__, __request__, self.valves.ledger_base_url,
                                          allow_other_gateway=True)
        if binding is None:
            require(not response_barrier and mode is None,
                    "anonymizer_response_connection_not_qualified")
            response_scopes[id(metadata)] = {"metadata": metadata, "protected": False}
            metadata[SKIPPED_SCOPE] = True
            metadata.pop(ISSUED_SCOPE, None)
            return body
        require(not response_barrier or not auxiliary,
                "anonymizer_response_auxiliary_not_qualified")
        require(metadata.get("task") in (None, "", "sub_agent") and not metadata.get("direct")
                and not getattr(__request__.state, "direct", False), "unsupported_task_or_direct")
        user_id = canonical_uuid(__user__.get("id"), "user_id")
        require(metadata.get("user_id") == user_id, "authenticated_user")
        user = await Users.get_user_by_id(user_id)
        require(user is not None and user.role in ("user", "admin"), "active_user")
        one_c = mode is not None and native_1c_saved_root(__request__, metadata, user_id)
        if one_c:
            response_barrier = operations = office_workflow = False
        elif mode == "on":
            from employee_budget_anonymizer_native import native_provider_response_available

            if not native_provider_response_available():
                raise HTTPException(503, "Staff protection response barrier is unavailable")
        # Native auth resolves both API keys and session JWTs to this principal.
        # An unsaved operation is never a chat.
        if (getattr(__request__.state, "auth_type", None) in {"api_key", "jwt"}
                and metadata.get("chat_id") in (None, "") and metadata.get("message_id") in (None, "")):
            require(getattr(getattr(__request__.state, "user", None), "id", None) == user_id
                    and getattr(__request__.state, "metadata", None) is metadata
                    and metadata.get("task") in (None, "")
                    and metadata.get("internal") in (None, False)
                    and getattr(__request__.state, "internal", False) is False
                    and not any(metadata.get(name) for name in (
                        "user_message_id", "assistant_message_id", "automation_id", "session_id")), "api_context")
            operation = getattr(__request__.state, API_OPERATION, None)
            if operation is None:
                operation = str(uuid.uuid4())
                setattr(__request__.state, API_OPERATION, operation)
            operation = canonical_uuid(operation, "api_operation")
            secret, wire_model = binding
            permissions = None
            if operations or response_barrier:
                from employee_budget_anonymizer_native import native_api_return_permissions
                permissions = await native_api_return_permissions(body, metadata, __request__, user, __event_emitter__,
                    response_barrier=response_barrier)
            if response_barrier:
                permissions = {**permissions, "continuity": "new"}
            token = encode_api_call(secret, user_id=user_id, operation_id=operation, model=wire_model,
                                    anonymizer=permissions)
            claims = decode_api_call(token, secret, user_id=user_id, model=wire_model)
            if response_barrier:
                from employee_budget_anonymizer_native import bind_native_anonymizer_producer
                bind_native_anonymizer_producer(__request__, metadata, claims, secret, user)
            replace_provenance(body, token)
            metadata[ISSUED_SCOPE] = {"category": "api", "user_id": user_id,
                "operation_id": operation, "call_id": claims["jti"], "model": wire_model}
            response_scopes[id(metadata)] = {"metadata": metadata, "protected": response_barrier,
                "scope": metadata[ISSUED_SCOPE], "token": token}
            return body
        chat_id = canonical_uuid(metadata.get("chat_id"), "chat_id")
        answer_id = canonical_uuid(metadata.get("message_id"), "answer_id")
        message = await native_answer(chat_id, answer_id, user, owner_only=one_c)
        if one_c:
            user_message_id = canonical_uuid(metadata.get("user_message_id"), "user_message_id")
            require(message.get("parentId") == user_message_id, "integration_answer_parent")
        if metadata.get("task") != "sub_agent":
            require(message.get("model") == body.get("model")
                    or native_arena_answer(message, body, metadata, __request__, __model__), "answer_model")
        secret, wire_model = binding

        context = metadata.get("chat_context")
        require(isinstance(context, dict), "chat_context")
        if metadata.get("task") == "sub_agent":
            capsule = context.get(ROOT_CAPSULE)
            require(isinstance(capsule, str) and bool(capsule)
                    and getattr(__request__.state, ROOT_STATE, None) == capsule
                    and getattr(__request__.state, "metadata", None) is metadata,
                    "delegated_parent")
            root = decode_root(capsule, secret)
            require(root["sub"] == user_id and root["root_chat_id"] == chat_id
                    and root["root_answer_id"] == answer_id, "delegated_parent")
            # The community Tool copies the parent request. Restore the native
            # worker Model record default instead of inheriting its parent's base.
            if hasattr(__request__, "base_model_id"):
                delattr(__request__, "base_model_id")
                secret, wire_model = await native_connection(body, __model__, __request__, self.valves.ledger_base_url)
                require(decode_root(capsule, secret) == root, "delegated_connection")
            root_chat_id, root_answer_id = chat_id, answer_id
        elif metadata.get("internal") is True:
            require(getattr(__request__.state, "internal", False) is True, "internal_request")
            capsule = context.get(ROOT_CAPSULE)
            require(isinstance(capsule, str) and bool(capsule), "parent_capsule")
            root = decode_root(capsule, secret)
            require(root["sub"] == user_id, "parent_user")
            root_chat_id, root_answer_id = root["root_chat_id"], root["root_answer_id"]
            await native_answer(root_chat_id, root_answer_id, user)
        else:
            # A resumed parent/new answer owns new IDs; imported Chat.meta is not authority.
            root_chat_id, root_answer_id = chat_id, answer_id
            context[ROOT_CAPSULE] = encode_root(secret, user_id=user_id,
                root_chat_id=root_chat_id, root_answer_id=root_answer_id)
        # Native saved-session fan-out copies per-model metadata, including for
        # an internal child. Bind the already verified parent/primary capsule
        # on this request before the native permission adapter consumes it.
        setattr(__request__.state, ROOT_STATE, context[ROOT_CAPSULE])

        # Replace client-carried scope. Existing model messages/tools/params stay untouched.
        permissions = None
        saved_checkpoint = response_barrier
        if saved_checkpoint and metadata.get("task") == "sub_agent":
            from employee_budget_anonymizer_native import native_delegate_response_qualified
            require(native_delegate_response_qualified(__request__),
                    "anonymizer_delegate_response_unqualified")
        if operations:
            from employee_budget_anonymizer_native import native_anonymizer_permissions
            permissions = await native_anonymizer_permissions(body, metadata, __request__, user, root_chat_id,
                __event_emitter__, secret=secret, office_workflow=office_workflow,
                saved_checkpoint=saved_checkpoint, wire_model=wire_model)
        elif saved_checkpoint:
            from employee_budget_anonymizer_native import native_history_context
            history = await native_history_context(body, __request__, user, root_chat_id, secret, model=wire_model,
                                                   metadata=metadata)
            permissions = {"operations": {}, "url_hashes": [], "inventory": sorted(history["inventory"]),
                "protocol_calls": history["protocol_calls"], "continuity": history["continuity"],
                **({"protected_content": True} if history.get("protected_content") else {}),
                **({"checkpoint_sha256": history["checkpoint_sha256"]} if "checkpoint_sha256" in history else {})}
        if saved_checkpoint:
            permissions = {**permissions, "saved_checkpoint": True}
        token = encode_call(secret, user_id=user_id,
            chat_id=chat_id, answer_id=answer_id, root_chat_id=root_chat_id,
            root_answer_id=root_answer_id, model=wire_model, anonymizer=permissions, one_c=one_c)
        claims = decode_call(token, secret, user_id=user_id, model=wire_model)
        if operations or response_barrier or (mode == "off" and not one_c):
            from employee_budget_anonymizer_native import bind_native_anonymizer_producer

            bind_native_anonymizer_producer(__request__, metadata, claims, secret, user)
        if mode == "off" and not one_c:
            from employee_budget_anonymizer_native import bind_native_office_history

            await bind_native_office_history(body, metadata, __request__, user, root_chat_id, secret)
        replace_provenance(body, token)
        metadata[ISSUED_SCOPE] = {"user_id": user_id, "root_chat_id": root_chat_id,
                                  "root_answer_id": root_answer_id, "call_id": claims["jti"],
                                  "model": body["model"], "nonstream": body.get("stream") is False}
        response_scopes[id(metadata)] = {"metadata": metadata, "protected": response_barrier,
            "scope": metadata[ISSUED_SCOPE], "token": token}
        if (mode == "off" and not one_c and not task and metadata.get("internal") is not True
                and getattr(__request__.state, "internal", False) is not True
                and metadata.get("session_id") and callable(__event_emitter__)):
            notices = getattr(__request__.state, STAFF_OFF_NOTICES, None)
            if notices is None:
                notices = set()
                setattr(__request__.state, STAFF_OFF_NOTICES, notices)
            address = (root_chat_id, root_answer_id)
            if address not in notices:
                from open_webui.socket.main import get_event_emitter

                notices.add(address)
                emit_status = await get_event_emitter(metadata, update_db=False)
                await emit_status({"type": "status", "data": {
                    "action": "staff_anonymizer_mode", "description": "Обезличивание в этом чате выключено",
                    "done": True,
                }})
        return body

    async def provider_response_enabled(self, body: dict, __metadata__: dict = None, __request__=None,
                                        __provider_response_streaming__=None,
                                        __provider_response_completion__=None) -> bool:
        from employee_budget_webui_model_binding import staff_anonymizer_mode

        mode = staff_anonymizer_mode()
        if mode == "off" or mode is None and not self.valves.anonymizer_response_barrier:
            return False
        metadata = __metadata__
        require(__request__ is not None and isinstance(metadata, dict), "anonymizer_response_server_context")
        decision = getattr(__request__.state, RESPONSE_SCOPES, {}).get(id(metadata))
        require(isinstance(decision, dict) and decision.get("metadata") is metadata,
                "anonymizer_response_scope_missing")
        if decision.get("protected") is False:
            return False
        require(type(__provider_response_streaming__) is bool, "anonymizer_response_actual_mode_missing")
        if __provider_response_streaming__:
            require(__provider_response_completion__ in ("server-tools-v1", "client-tools-v1"),
                    "anonymizer_response_completion_unavailable")
        require(decision.get("protected") is True
                and metadata.get(ISSUED_SCOPE) is decision.get("scope")
                and isinstance(body, dict)
                and (body.get("litellm_metadata") or {}).get("owui_budget_provenance") == decision.get("token"),
                "anonymizer_response_scope_binding")
        producer = getattr(__request__.state, "_corp_anonymizer_native_producers", {}).get(id(metadata))
        require(isinstance(producer, dict)
                and producer["receipt"]["producer"]["call_id"] == decision["scope"]["call_id"],
                "anonymizer_response_producer_missing")
        if __provider_response_completion__ == "client-tools-v1":
            # The generic core branch has no executor. Admit this capability
            # only for the API scope this request owner already issued after
            # native_api_return_permissions checked the same-caller tool path.
            scope = decision["scope"]
            require(scope.get("category") == "api"
                    and getattr(__request__.state, "metadata", None) is metadata
                    and getattr(__request__.state, "auth_type", None) in {"api_key", "jwt"}
                    and getattr(getattr(__request__.state, "user", None), "id", None)
                    == metadata.get("user_id") == scope.get("user_id")
                    and getattr(__request__.state, API_OPERATION, None) == scope.get("operation_id")
                    == producer["receipt"]["producer"].get("operation_id")
                    and producer["receipt"].get("root_chat_id") is None
                    and not metadata.get("tools")
                    and metadata.get("task") in (None, "")
                    and metadata.get("internal") in (None, False)
                    and not getattr(__request__.state, "internal", False)
                    and not any(metadata.get(name) for name in (
                        "chat_id", "message_id", "session_id", "user_message_id", "assistant_message_id", "automation_id")),
                    "anonymizer_response_client_context")
        return True

    async def provider_response(self, body: dict, __body__: dict = None, __metadata__: dict = None,
                                __request__=None, __provider_response_streaming__=None,
                                __provider_response_completion__=None) -> dict:
        require(await self.provider_response_enabled(__body__, __metadata__, __request__,
                    __provider_response_streaming__=__provider_response_streaming__,
                    __provider_response_completion__=__provider_response_completion__),
                "anonymizer_response_not_selected")
        from employee_budget_anonymizer_native import (
            accept_native_anonymizer_receipt, pure_native_provider_error,
            native_response_incomplete, native_usage_only_tail,
        )
        producer = __request__.state._corp_anonymizer_native_producers[id(__metadata__)]
        if pure_native_provider_error(body):
            producer["provider_error"] = body["response"]["error"] if body.get("type") == "response.failed" else body["error"]
            producer["round_rejected"] = True
            producer["terminal_accepted"] = False
            producer["native_end_seen"] = True
            return body
        if producer.get("native_end_seen") and not native_usage_only_tail(body):
            producer["round_rejected"] = True
            producer["terminal_accepted"] = False
            require(False, "anonymizer_response_data_after_native_end")
        if isinstance(body, dict) and set(body) == {"selected_model_id"}:
            # Native utils.chat prefixes this public selection before reading
            # the provider stream. It carries no answer/tool content and must
            # never accept a receipt or unlock the following provider payload.
            scope = __metadata__[ISSUED_SCOPE]
            producer = __request__.state._corp_anonymizer_native_producers[id(__metadata__)]
            receipt = producer["receipt"]
            original = __metadata__.get("model")
            models = getattr(__request__.app.state, "MODELS", {})
            selected_id = body["selected_model_id"]
            selected = models.get(selected_id) if isinstance(models, dict) and isinstance(selected_id, str) else None
            require(__body__.get("stream") is True
                    and __metadata__.get("task") in (None, "") and __metadata__.get("internal") in (None, False)
                    and not getattr(__request__.state, "internal", False)
                    and isinstance(original, dict) and isinstance(original.get("id"), str)
                    and original.get("owned_by") == "arena" and models.get(original["id"]) is original
                    and getattr(__request__.state, "model_id", None) == original["id"]
                    and isinstance(selected, dict) and selected.get("id") == selected_id
                    and selected.get("owned_by") == "openai" and not selected.get("pipe")
                    and selected_id == scope.get("model") == __body__.get("model")
                    and __metadata__.get("user_id") == scope.get("user_id")
                    == getattr(producer.get("user"), "id", None) == receipt.get("actor_id")
                    and isinstance(scope.get("root_chat_id"), str) and bool(scope["root_chat_id"])
                    and scope["root_chat_id"] == __metadata__.get("chat_id") == receipt.get("root_chat_id")
                    and isinstance(scope.get("root_answer_id"), str) and bool(scope["root_answer_id"])
                    and scope["root_answer_id"] == __metadata__.get("message_id") == producer.get("root_message_id"),
                    "anonymizer_response_arena_control")
            return body
        try:
            body = await accept_native_anonymizer_receipt(body, __metadata__, __request__, required=True,
                                                         streaming=__provider_response_streaming__)
        except Exception:
            producer["round_rejected"] = True
            producer["terminal_accepted"] = False
            raise
        outcome = native_response_incomplete(body)
        if outcome is not None:
            producer["native_incomplete"] = outcome
        if outcome == "refusal":
            producer["refusal_seen"] = True
        if producer.get("refusal_seen"):
            producer["native_incomplete"] = "refusal"
            producer["terminal_accepted"] = False
        if (body.get("type") in ("response.completed", "response.incomplete", "response.failed")
                or any(choice.get("finish_reason") is not None for choice in body.get("choices") or [])):
            producer["native_end_seen"] = True
        return body

    async def provider_response_complete(self, body: dict, __body__=None, __metadata__=None, __request__=None,
                                         __provider_response_streaming__=None,
                                         __provider_response_completion__=None,
                                         __provider_response_pending_effects__=None) -> dict:
        require(await self.provider_response_enabled(__body__, __metadata__, __request__,
                    __provider_response_streaming__=__provider_response_streaming__,
                    __provider_response_completion__=__provider_response_completion__),
                "anonymizer_response_not_selected")
        require(__provider_response_streaming__ is True and type(__provider_response_pending_effects__) is bool,
                "anonymizer_response_completion_context")
        require(__provider_response_completion__ != "client-tools-v1" or __provider_response_pending_effects__ is False,
                "anonymizer_response_client_effects")
        producer = __request__.state._corp_anonymizer_native_producers[id(__metadata__)]
        if producer.get("provider_error") is not None:
            raise HTTPException(status_code=502, detail=producer["provider_error"])
        require(not producer.get("round_rejected"), "anonymizer_response_round_rejected")
        if producer.get("terminal_accepted"):
            return body
        if (__provider_response_pending_effects__ is False
                and producer.get("native_incomplete") in ("length", "content_filter", "response.incomplete", "refusal")):
            return body
        raise HTTPException(status_code=503, detail={
            "message": "Provider response did not complete; current-round actions were not executed.",
            **({"reason": producer["native_incomplete"]} if producer.get("native_incomplete") else {}),
        })

    async def stream(self, event: dict, __metadata__: dict = None, __request__=None) -> dict:
        metadata = __metadata__
        if (not isinstance(metadata, dict) or metadata.get(SKIPPED_SCOPE) is True or ISSUED_SCOPE not in metadata
                or isinstance(metadata[ISSUED_SCOPE], dict) and metadata[ISSUED_SCOPE].get("category") == "api"):
            return event
        identifier = None
        if event.get("object") == "chat.completion.chunk":
            identifier = event.get("id")
        elif str(event.get("type", "")).startswith("response."):
            response = event.get("response")
            if not isinstance(response, dict) or "id" not in response:
                return event
            identifier = response["id"]
            try:
                require(isinstance(identifier, str) and 0 < len(identifier) <= 1024
                        and not any(char.isspace() for char in identifier), "response_id")
                scope = metadata[ISSUED_SCOPE]
                call_id = canonical_uuid(scope.get("call_id") if isinstance(scope, dict) else None, "call_id")
            except ValueError:
                metadata[UNBOUND_RESPONSE] = True
                return event
            # Native Responses encrypts advertised IDs after detaching logging's
            # copy. Only this dispatch's server-issued nonce binds its ledger row.
            observed = metadata.setdefault(OBSERVED_CALL_IDS, [])
            if not isinstance(observed, list) or len(observed) >= 1000 and call_id not in observed:
                metadata[UNBOUND_RESPONSE] = True
            elif call_id not in observed:
                observed.append(call_id)
            return event
        if isinstance(identifier, str) and 0 < len(identifier) <= 1024 and not any(char.isspace() for char in identifier):
            observed = metadata.setdefault(OBSERVED_IDS, [])
            if identifier not in observed:
                require(len(observed) < 1000, "observed_call_bound")
                observed.append(identifier)
        return event

    async def outlet(self, body: dict, __user__: dict = None, __metadata__: dict = None,
                     __request__=None, __event_emitter__=None, __model__: dict = None) -> dict:
        if not display_enabled(__user__) or not __event_emitter__:
            return body
        metadata = __metadata__ or {}
        if metadata.get(SKIPPED_SCOPE) is True:
            return body
        if metadata.get("task") not in (None, "") or metadata.get("internal") is True:
            return body
        scope = metadata.get(ISSUED_SCOPE)
        if isinstance(scope, dict) and scope.get("category") == "api":
            return body
        # Native chat_completed builds fresh server metadata on its separate
        # outlet request. Classify that model again without inventing a scope.
        if scope is None and __request__ is not None and isinstance(__model__, dict) \
                and __model__.get("id") == body.get("model"):
            if __model__.get("owned_by") != "openai" or __model__.get("pipe"):
                return body
            try:
                if await native_connection(body, __model__, __request__, self.valves.ledger_base_url,
                                            allow_other_gateway=True) is None:
                    return body
            except Exception:
                # An unverifiable managed route retains the existing optional
                # unavailable feedback, without failing a completed answer.
                pass
        description = "Стоимость ещё не подтверждена."
        if isinstance(scope, dict):
            from employee_budget_cost_readback import CostReadError, read_cost_snapshot
            from open_webui.utils.session_pool import get_session

            if not (scope.get("user_id") == (__user__ or {}).get("id")
                    and scope.get("root_chat_id") == metadata.get("chat_id")
                    and scope.get("root_answer_id") == metadata.get("message_id")):
                # Do not query another scope or turn a completed model answer
                # into a failure because its optional display cannot be verified.
                await __event_emitter__({"type": "status", "data": {
                    "action": "employee_budget_cost", "description": description, "done": True,
                    "position": "after_content",
                }})
                return body
            try:
                observed_call_ids = metadata.get(OBSERVED_CALL_IDS, [])
                if scope.get("nonstream") is True:
                    try:
                        call_id = await completed_nonstream_call(body, metadata, scope, __request__)
                        require(isinstance(observed_call_ids, list), "observed_calls")
                        # A native saved terminal outlet confirms this logical call,
                        # not a physical provider dispatch or a settled expense.
                        observed_call_ids = [*observed_call_ids, call_id]
                    except Exception:
                        # Optional display must not fail the completed answer when
                        # its current native access/terminal state cannot be read.
                        raise CostReadError("completed_answer_unverified") from None
                snapshot = await read_cost_snapshot(await get_session(),
                    base_url=self.valves.ledger_base_url,
                    read_key=self.valves.ledger_read_key,
                    user_id=scope["user_id"], root_chat_id=scope["root_chat_id"],
                    root_answer_id=scope["root_answer_id"],
                    observed_request_ids=metadata.get(OBSERVED_IDS, []),
                    observed_call_ids=observed_call_ids,
                    wait_seconds=self.valves.read_wait_seconds)
                if snapshot.answer.spend is not None and snapshot.chat.spend is not None:
                    description = f"Ответ: {money_text(snapshot.answer.spend)} · Чат: {money_text(snapshot.chat.spend)}"
                    if snapshot.pending or metadata.get(UNBOUND_RESPONSE) is True:
                        description = "≈ " + description
                    description += " · " + await monthly_balance_text(__request__, __user__, metadata, dict(scope))
            except CostReadError as error:
                log.warning("Budget cost readback unavailable: %s", error.code)
                if error.code in ("usage_unavailable", "accounting_unavailable"):
                    description = "Расход неизвестен. Обратитесь к администратору."
        await __event_emitter__({"type": "status", "data": {
            "action": "employee_budget_cost", "description": description, "done": True,
            "position": "after_content",
        }})
        return body
