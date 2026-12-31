"""Exact LiteLLM 1.105.1 adapter; mount beside config.yaml and configure
``general_settings.custom_auth: litellm_auth.gateway_auth``.

Boundary: OpenWebUI authenticates USER_ID and expands native {{TASK}} and
{{USER_ROLE}} connection headers. The distinct server-held gateway
secret authenticates the transport; it does not prove task/chat provenance.
On the shared bearer, TASK selects USER_ID's personal assignment or a signed
chat service call; sub_agent requires signed personal scope for its worker model.
A signed document_ocr file operation may omit TASK at the native Responses boundary
and selects its verified platform payer before assignment lookup.
Other nonempty TASK requires a separate signed service-call audience
binding the verified actor, native model, task and payer before assignment lookup.
Native virtual keys cannot authorize a nonempty TASK. Model-less discovery is
unsupported. OWUI_BUDGET_REQUIRE_PROVENANCE=true additionally requires signed
personal scope. The shared provenance module authenticates representation;
this adapter projects native log fields and consumes tokens before downstream reads.
Bare API inference uses a distinct signed account/operation audience, the same
native account/model assignment, and no invented saved-chat or employee identity.

Assignment state belongs to existing native virtual keys: canonical
assignment_alias(user_id, model), assignment_metadata(model), models=[model],
user_id exact, team_id=None. Provision through native management APIs; duplicate
canonical aliases fail closed. No balances, tariffs, caps, or provider calls live
here. Native IdentityStore -> validate_resolved_virtual_key owns identity and key
policy; the outer native common-check gate owns the sole reservation lifecycle.
The existing pre-call callback verifies the final native user-budget snapshot
for shared gateway requests. Only an authenticated, signed personal/API admin
may have a null user cap.

Other actual sk- virtual-key secrets use the same native validation. Operator
keys should carry native management/info allowed_routes. Bootstrap them before
enabling this hook. Stock master authentication requires restoring stock config;
this adapter never synthesizes an admin identity or falls back to the master.
The internal symbols below require actual-image qualification on every upgrade.
"""

from __future__ import annotations

from datetime import datetime, timezone
import copy
from functools import lru_cache
from importlib.metadata import version
import json
import os
import re
import secrets
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from fastapi import HTTPException, Request

if TYPE_CHECKING:
    from litellm import Router
    from litellm.proxy._types import UserAPIKeyAuth


REQUIRED_VERSION = "1.105.1"
USER_ID_HEADER = "X-OpenWebUI-User-Id"
TASK_HEADER = "X-OpenWebUI-Task"
USER_ROLE_HEADER = "X-OpenWebUI-User-Role"
# Both auth and the existing callback read this request-local identity metadata.
USER_SCOPE_FIELD = "owui_budget_required_user_scope"
PROVENANCE_FIELD = "owui_budget_provenance"
CHECKPOINT_INPUT = "owui_anonymizer_checkpoints"
_PERSONAL_DENIAL_MARKER = object()
_ANONYMIZER_MARKER = object()
CORPORATE_GUARD = "corporate-anonymizer"
_RAW_TEXT_ROUTES = {
    "/chat/completions", "/v1/chat/completions", "/responses", "/v1/responses", "/openai/v1/responses",
}
_RAW_DESTINATION_OVERRIDES = {
    "api_base", "base_url", "api_version", "client", "custom_llm_provider",
    "extra_headers", "headers", "extra_query", "query_params",
    "litellm_credential_name", "workload_identity_config", "silent_model", "use_chat_completions_api",
    "fallbacks", "default_fallbacks", "context_window_fallbacks", "content_policy_fallbacks",
    "model_list", "prompt_id",
}
_RAW_REQUEST_OVERRIDES = _RAW_DESTINATION_OVERRIDES | {
    "allow_original_text_to", "raw_destination", "api_key", "model_info", "litellm_params",
    "user_config", "router_settings_override", "specific_deployment", "disable_fallbacks", "ssl_verify",
}


def verified_anonymizer_context(auth) -> dict | None:
    """Read only this configured callback's receipt after native authentication.

    Guardrails call gateway_auth.anonymizer_context on the actual configured
    callback. They must not import a second module instance or trust body metadata.
    This context contains identities/hashes and opaque Fernet checkpoints,
    never plaintext originals or mappings.
    """
    value = getattr(auth, "_corp_anonymizer_verified", None)
    if (getattr(auth, "authenticated_by_custom_auth", False) is not True
            or not isinstance(value, tuple) or len(value) != 2 or value[0] is not _ANONYMIZER_MARKER):
        return None
    return copy.deepcopy(value[1])


def anonymizer_tool_digest(schema: dict) -> str:
    from litellm.proxy.types_utils.utils import get_instance_fn
    return get_instance_fn("provenance.tool_schema_digest", config_file_path=__file__)(schema)


def anonymizer_arguments_digest(arguments: dict) -> str:
    """Reuse the neutral codec for finalized raw provider argument bindings."""
    from litellm.proxy.types_utils.utils import get_instance_fn

    return get_instance_fn("provenance.execution_arguments_digest", config_file_path=__file__)(arguments)


def anonymizer_opaque_bindings(value: dict) -> list:
    from litellm.proxy.types_utils.utils import get_instance_fn
    return get_instance_fn("provenance.anonymizer_opaque_bindings", config_file_path=__file__)(value)


def anonymizer_receipt_signer(auth, *, inventory: list, protocol_calls: dict | None = None,
                              request_sha256: str | None = None, native_api: str | None = None,
                              checkpoint_sha256: str | None = None, opaque_protocol: list | None = None,
                              response_terminal: dict | None = None,
                              text_mode: str | None = None) -> dict | None:
    """Sign model evidence only from this callback's verified native principal.

    File/executor evidence is issued by the portal's actual native executor, not
    by a provider response. Service tasks use their real chat/call/task scope;
    unsaved API and file operations do not acquire invented saved-history IDs.
    """
    from litellm.proxy.types_utils.utils import get_instance_fn

    scope = verified_anonymizer_context(auth)
    if not scope:
        return None
    api = scope.get("category") == "api"
    if api:
        if (scope.get("continuity") not in ("new", "existing")
                or scope.get("operation_id") != scope.get("context_id")
                or not scope.get("operation_id")
                or any(scope.get(key) is not None for key in ("root_chat_id", "chat_id", "message_id", "root_message_id"))):
            return None
    elif not all(scope.get(key) for key in ("root_chat_id", "chat_id")):
        return None
    service = scope.get("category") == "service" and bool(scope.get("service_task"))
    # Only the ON Pipe issues this history contract inside signed provenance.
    # Client metadata never grants receipt emission; OFF keeps its native wire.
    if service and scope.get("continuity") not in ("new", "existing"):
        return None
    if not service and not api and not scope.get("message_id"):
        return None
    value = {"schema": 1, "actor_id": scope["actor_id"], "root_chat_id": scope["root_chat_id"],
        "context_id": scope["context_id"], "producer": {"call_id": scope["call_id"], "model": scope["model"],
            "chat_id": scope["chat_id"], "message_id": scope["message_id"]},
        "inventory": inventory, "url_hashes": scope["url_hashes"], "protocol_calls": protocol_calls or {}, "executions": {}}
    if api:
        value["producer"] = {"call_id": scope["call_id"], "model": scope["model"],
                             "operation_id": scope["operation_id"]}
    elif service:
        value["producer"]["service_task"] = scope["service_task"]
    if request_sha256 is not None or native_api is not None:
        value.update(request_sha256=request_sha256, native_api=native_api)
    if checkpoint_sha256 is not None:
        _require(not api and not service and scope.get("saved_checkpoint") is True,
                 403, "Saved checkpoints require a selected personal response consumer")
        value["checkpoint_sha256"] = checkpoint_sha256
        # The Guard emits this snapshot only after importing every verified
        # input packet, and projects their source keys into the new snapshot.
        inputs = sorted({item["receipt"]["checkpoint_sha256"] for item in (scope.get("checkpoints") or ())})
        if inputs:
            value["checkpoint_inputs"] = inputs
    if opaque_protocol:
        value["opaque_protocol"] = opaque_protocol
    if response_terminal is not None:
        value["response_terminal"] = response_terminal
    if text_mode is not None:
        _require(text_mode == "original" and bool(scope.get("raw_destination")), 403,
                 "Original text receipt requires its verified native destination")
        value["text_mode"] = text_mode
    secret = os.environ.get("OWUI_BUDGET_GATEWAY_SECRET", "")
    _require(bool(secret), 503, "Anonymizer receipt signing secret unavailable")
    if "checkpoint_inputs" in value:
        fits = get_instance_fn("provenance.anonymizer_receipt_fits", config_file_path=__file__)
        if not fits(value):
            # Keep the snapshot and every predecessor if a coverage proof
            # would exceed the existing receipt envelope.
            del value["checkpoint_inputs"]
    return get_instance_fn("provenance.sign_anonymizer_receipt", config_file_path=__file__)(secret, value)


def anonymizer_receipt_verifier(auth, receipt: dict) -> dict | None:
    from litellm.proxy.types_utils.utils import get_instance_fn

    scope = verified_anonymizer_context(auth)
    if not scope or not (scope.get("root_chat_id") or scope.get("category") == "api" and scope.get("operation_id")):
        return None
    secret = os.environ.get("OWUI_BUDGET_GATEWAY_SECRET", "")
    _require(bool(secret), 503, "Anonymizer receipt signing secret unavailable")
    verified = get_instance_fn("provenance.verify_anonymizer_receipt", config_file_path=__file__)(
        secret, receipt, actor_id=scope["actor_id"], root_chat_id=scope["root_chat_id"])
    if scope.get("category") == "api":
        _require(verified["context_id"] == scope["operation_id"] and verified["producer"] == {
            "call_id": scope["call_id"], "model": scope["model"], "operation_id": scope["operation_id"]},
            403, "Anonymizer API receipt scope mismatch")
    return verified


def _require_managed_guardrails(data: dict, auth) -> None:
    """Native 1.105.1 admin opt-outs cannot disable a mandatory managed route.

    The stock body permission check allows modification to privileged keys.
    Managed portal scope instead requires global processing for every call;
    operation exceptions remain inside the guardrail's verified context.
    """
    modification_keys = {"guardrails", "disable_global_guardrails", "disable_global_guardrail", "opted_out_global_guardrails"}
    for value in (data, *_metadata_maps(data)):
        _require(not modification_keys.intersection(value), 403, "Managed requests cannot modify mandatory guardrails")
        # Native request debugging prints the raw provider request/response at
        # WARNING before message redaction, including the accepted OCR exception.
        _require(not value.get("litellm_request_debug"), 403,
                 "Managed requests cannot enable raw provider logging")
    for metadata in (getattr(auth, "metadata", None), getattr(auth, "team_metadata", None)):
        if isinstance(metadata, dict):
            _require(not metadata.get("disable_global_guardrails") and not metadata.get("opted_out_global_guardrails"),
                     403, "Managed assignments cannot opt out of global guardrails")
    # Native Gemini 1.105.1 merges extra_body into the provider request AFTER
    # converting checked messages. A root contents/system/tools replacement
    # would therefore bypass both anonymization and the signed schema/image
    # grants. Keep ordinary provider generation options on their native path.
    extra = data.get("extra_body")
    if isinstance(extra, dict):
        overrides = {"messages", "input", "prompt", "contents", "instructions", "system",
                     "system_instruction", "systemInstruction", "tools", "cached_content", "cachedContent"}
        _require(not overrides.intersection(extra), 403, "Managed requests cannot override protected provider input")


def _require_staff_anonymizer_mode(request: Request, claims: dict, task: str) -> None:
    mode = os.environ.get("OWUI_ANONYMIZER_MODE")
    if claims.get("one_c") is True:
        _require(mode in ("on", "off"), 503, "Staff protection mode is unavailable")
        _require(not task and not _header(request, TASK_HEADER, required=False)
                 and request.method == "POST" and request.url.path in _RAW_TEXT_ROUTES
                 and claims["sub"] == os.environ.get("OWUI_1C_API_OWNER_ID")
                 and claims.get("chat_id") == claims.get("root_chat_id")
                 and claims.get("answer_id") == claims.get("root_answer_id"),
                 403, "Invalid integration provenance")
        return
    if mode is None:
        return
    _require(mode in ("on", "off"), 503, "Staff protection mode is unavailable")
    permissions = claims.get("anonymizer")
    if task != "document_ocr":
        if task or "operation_id" in claims:
            protected = isinstance(permissions, dict) and permissions.get("continuity") is not None
        else:
            protected = isinstance(permissions, dict) and permissions.get("saved_checkpoint") is True
        _require(protected if mode == "on" else permissions is None, 503,
                 "Staff protection mode does not match the gateway")

    import litellm
    from litellm.integrations.custom_guardrail import CustomGuardrail

    # LiteLLM registers initialized custom guardrails in its native callback list.
    guards = [callback for callback in litellm.callbacks
              if isinstance(callback, CustomGuardrail) and callback.guardrail_name == CORPORATE_GUARD]
    message = "Staff protection guard does not match the gateway mode"
    if mode == "off":
        _require(not guards, 503, message)
        return
    _require(len(guards) == 1, 503, message)
    guard = guards[0]
    _require(guard.default_on is True and isinstance(guard.event_hook, list)
             and "pre_call" in guard.event_hook and "post_call" in guard.event_hook, 503, message)


def _anonymizer_context(claims: dict, data: dict, *, validate, digest) -> dict:
    """Bind signed native executor permissions to the actual advertised schema."""
    permissions = claims.get("anonymizer", {"operations": {}, "url_hashes": []})
    permissions = validate(permissions)
    schemas = {}
    for schema in data.get("tools") or []:
        if not isinstance(schema, dict) or schema.get("type") != "function":
            continue
        spec = schema.get("function", schema)
        name = spec.get("name") if isinstance(spec, dict) else None
        _require(isinstance(name, str) and name not in schemas, 403, "Ambiguous native tool schema")
        schemas[name] = schema
    for name, descriptor in permissions["operations"].items():
        _require(name in schemas and digest(schemas[name]) == descriptor["schema_digest"],
                 403, "Signed native tool schema changed")
    for name, descriptor in permissions.get("schema_roles", {}).items():
        _require(name in schemas and digest(schemas[name]) == descriptor["schema_digest"],
                 403, "Signed native header schema changed")
    chat = claims.get("root_chat_id", claims.get("chat_id"))
    context = chat or claims.get("operation_id") or claims.get("file_id")
    _require(isinstance(context, str) and bool(context), 403, "Verified anonymizer context unavailable")
    category = "service" if "payer_id" in claims else "api" if "operation_id" in claims else "personal"
    _require(not permissions.get("saved_checkpoint") or category == "personal" and bool(claims.get("answer_id")),
             403, "Saved checkpoints require a selected personal response consumer")
    for descriptor in permissions["operations"].values():
        if descriptor["operation"] == "client_return":
            _require(category == "api" and chat is None and descriptor["tool_id"] == "api:client_return",
                     403, "Client return requires a verified unsaved API operation")
    return {"schema": 1, "actor_id": claims["sub"], "context_id": context, "root_chat_id": chat,
            "call_id": claims["jti"], "model": claims["model"],
            "chat_id": claims.get("chat_id"), "message_id": claims.get("answer_id"),
            "root_message_id": claims.get("root_answer_id"),
            "category": category, **({"operation_id": claims["operation_id"]} if category == "api" else {}),
            "service_task": claims.get("task"),
            "service_operation": "document_ocr" if claims.get("task") == "document_ocr" else None,
            **permissions}


def personal_key_budget_denial(request: Request, error: BaseException) -> dict | None:
    """Read this request's native rejection receipt; never a successful identity."""
    value = getattr(request.state, '_owui_budget_personal_denial', None)
    if not (isinstance(value, tuple) and len(value) == 4
            and value[0] is _PERSONAL_DENIAL_MARKER and value[1] is error):
        return None
    return {'kind': 'native_personal_key_budget_denial', 'entity_type': 'key',
            'key_hash': value[2], 'scope': value[3].copy()}


@lru_cache(maxsize=4)
def _assignment_symbol(name: str):
    from litellm.proxy.types_utils.utils import get_instance_fn

    return get_instance_fn("employee_budget_assignment." + name, config_file_path=__file__)


def __getattr__(name: str):
    if name == "ASSIGNMENT_NAMESPACE":
        return _assignment_symbol(name)
    raise AttributeError(name)


def assignment_alias(user_id: str, model: str) -> str:
    """Compatibility shim; the shared assignment contract owns this representation."""
    return _assignment_symbol("assignment_alias")(user_id, model)


def assignment_metadata(model: str) -> dict[str, str]:
    return _assignment_symbol("assignment_metadata")(model)


def _require(condition: bool, status: int, detail: str) -> None:
    if not condition:
        raise HTTPException(status_code=status, detail=detail)


def _same_secret(left: str, right: str) -> bool:
    return secrets.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


def _header(request: Request, name: str, *, required: bool) -> str | None:
    values = request.headers.getlist(name)
    _require(len(values) <= 1 and (not required or len(values) == 1), 403,
             "Missing or ambiguous budget identity/task header")
    return values[0] if values else None


def _assignment_matches(record: object, user_id: str, model: str) -> bool:
    return _assignment_symbol("assignment_matches")(record, user_id, model)


def _provenance_required() -> bool:
    value = os.environ.get("OWUI_BUDGET_REQUIRE_PROVENANCE", "false").lower()
    _require(value in ("true", "false"), 503, "Invalid budget provenance configuration")
    return value == "true"


def _metadata_maps(data: dict) -> list[dict]:
    maps = []
    for name in ("metadata", "litellm_metadata"):
        value = data.get(name)
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                _require(False, 403, "Invalid budget metadata")
            data[name] = value
        _require(value is None or isinstance(value, dict), 403, "Invalid budget metadata")
        if isinstance(value, dict):
            maps.append(value)
    return maps


def _static_https_base(value: object) -> bool:
    if not isinstance(value, str) or not value.startswith("https://") or not value.isascii():
        return False
    if any(not char.isprintable() or char.isspace() or char in "\\?#%" for char in value):
        return False
    try:
        url = urlsplit(value)
        return (bool(url.hostname) and url.username is None and url.port != 0
                and not url.netloc.endswith(":")
                and re.fullmatch(r"(?:/[a-zA-Z0-9._~-]+)*/?", url.path) is not None
                and not {".", ".."}.intersection(url.path.split("/")))
    except ValueError:
        return False


def _static_raw_destination(router: Router, model: str) -> dict | None:
    if any(char in model for char in ("*", ",")) or model in router.model_group_alias:
        return None
    rows = router.get_model_list(model_name=model, team_id=None) or ()
    if len(rows) != 1:
        return None
    row = rows[0]
    info, params = row["model_info"], row["litellm_params"]
    model_id = info.get("id")
    endpoint = info.get("allow_original_text_to")
    provider_model = params.get("model")
    if (row["model_name"] != model or info.get("team_id") is not None
            or not isinstance(model_id, str) or not model_id
            or not _static_https_base(endpoint) or endpoint != params.get("api_base")
            or not isinstance(provider_model, str)
            or re.fullmatch(r"openai/[a-zA-Z0-9][a-zA-Z0-9._:-]*", provider_model) is None):
        return None
    # Alias, wildcard and routing-group lookups may materialize rows under
    # the requested name. Require the same unique row from the config owner.
    static = [item for item in router.config_deployments() if item["model_info"].get("id") == model_id]
    if (static != [row] or router.has_model_id(model)
            or router.get_candidate_model_ids_for_route(model) != {model_id}
            or any(params.get(name) is not None for name in _RAW_DESTINATION_OVERRIDES - {"api_base"})
            or any(router.default_litellm_params.get(name) is not None for name in _RAW_DESTINATION_OVERRIDES)
            or any(values.get("ssl_verify") not in (None, True) for values in (params, router.default_litellm_params))):
        return None
    return {"model_id": model_id, "api_base": endpoint, "provider_model": provider_model}


def anonymizer_raw_destination(model: str) -> dict | None:
    """Read the live native destination for admission and the selected-attempt check."""
    import litellm
    from litellm.integrations.custom_guardrail import CustomGuardrail
    from litellm.proxy import proxy_server
    from litellm.proxy.hooks.sensitive_data_routing import _PROXY_SensitiveDataRoutingHandler

    # DB reconciliation can replace a deployment before the Router's deployment
    # hook, and the native shadow call happens before that hook. Pin both model
    # mutation surfaces to the config file for original text.
    router = proxy_server.llm_router
    settings = proxy_server.proxy_config.settings
    if (router is None or proxy_server.store_model_in_db is not False
            or settings.config_value("store_model_in_db") is not False
            or not settings.owned_by_config("supported_db_objects")
            or proxy_server.should_load_db_object("models")
            or proxy_server.general_settings.get("completion_model")
            or proxy_server.user_model or proxy_server.user_api_base or litellm.model_fallbacks is not None
            or model in litellm.model_alias_map):
        return None
    destination = _static_raw_destination(router, model)
    if destination is None or destination["provider_model"] in litellm.model_alias_map:
        return None
    # Native rerouting can run after proxy guardrails. A shadow on any live
    # deployment starts before the selected-attempt guard can stop it.
    default_sticky_hook = proxy_server.proxy_logging_obj.get_proxy_hook("sensitive_data_routing")
    if (any(row["litellm_params"].get("silent_model") is not None for row in router.model_list)
            or any((isinstance(callback, CustomGuardrail) and callback.should_route_on_sensitive_data())
                   or (isinstance(callback, _PROXY_SensitiveDataRoutingHandler) and callback is not default_sticky_hook)
                   for callback in litellm.callbacks)):
        return None
    return destination


def _admit_raw_destination(request: Request, data: dict, auth: UserAPIKeyAuth,
                           route: str, context: dict, router: Router) -> dict | None:
    model = context["model"]
    if (context["category"] != "personal" or context.get("protected_content")
            or request.method != "POST" or route not in _RAW_TEXT_ROUTES
            or data.get("model") != model or not isinstance(model, str)
            or getattr(auth, "team_id", None) is not None
            or any(model in (getattr(auth, slot, None) or {}) for slot in ("aliases", "team_model_aliases"))
            or getattr(auth, "router_settings", None)):
        return None
    destination = anonymizer_raw_destination(model)
    if destination is None:
        return None
    if data.get("stream") is True:
        from litellm.proxy.common_request_processing import ttft_keepalive_interval

        if ttft_keepalive_interval(data, router) is not None:
            return None
    extra = data.get("extra_body")
    _require(not any(_RAW_REQUEST_OVERRIDES.intersection(value) for value in (data, *_metadata_maps(data)))
             and not (isinstance(extra, dict) and "model" in extra),
             403, "Original text route forbids client routing and destination overrides")
    # Native key controls can replace this flag after custom-auth validation.
    key_metadata = getattr(auth, "metadata", None)
    if isinstance(key_metadata, dict) and key_metadata.get("disable_fallbacks") is False:
        return None
    data["disable_fallbacks"] = True
    return destination


def _require_declared_buffered_profile(request: Request, data: dict, identity: UserAPIKeyAuth,
                                      router: Router | None, route: str) -> None:
    """Constrain only a native-declared buffered validated canonical assignment.

    Native request-body safety owns credentials/endpoint overrides. This read
    uses the same router's complete alias expansion, not caller model_info.
    """
    models = getattr(identity, "models", None)
    user_id = getattr(identity, "user_id", None)
    if (router is None or not isinstance(models, list) or len(models) != 1
            or not isinstance(models[0], str) or not isinstance(user_id, str)
            or not _assignment_matches(identity, user_id, models[0])):
        return
    model = models[0]
    deployments = router.get_model_list(model_name=model, team_id=identity.team_id) or []
    if not any(isinstance(row, dict) and isinstance(row.get("model_info"), dict)
               and row["model_info"].get("supports_native_streaming") is False for row in deployments):
        return  # Undeclared profiles retain the existing native route semantics.
    _require(all(isinstance(row, dict)
                 and isinstance(row.get("model_info"), dict)
                 and row["model_info"].get("supports_native_streaming") is False
                 and row["model_info"].get("mode") == "responses"
                 and isinstance(row["model_info"].get("id"), str) and bool(row["model_info"]["id"])
                 and isinstance(row.get("litellm_params"), dict)
                 and isinstance(row["litellm_params"].get("model"), str) and bool(row["litellm_params"]["model"])
                 for row in deployments), 503, "Native buffered model descriptors disagree")
    _require(request.method == "POST" and route in ("/responses", "/v1/responses", "/openai/v1/responses")
             and data.get("model") == model and type(data.get("stream", False)) is bool,
             403, "Declared buffered model requires a canonical Responses POST and boolean stream")
    _require(not any(name in data for name in (
        "user_config", "router_settings_override", "specific_deployment", "fallbacks",
        "context_window_fallbacks", "content_policy_fallbacks",
    )), 403, "Client routing overrides are unavailable for the declared buffered model")


def _apply_provenance(request: Request, data: dict, *, shared_gateway: bool,
                      required: bool, secret: str, user_id: str | None,
                      model: str | None, decoder, chain_id: str | None,
                      metadata_slot: str, metadata_session_id: str | None,
                      task: str = "") -> dict | None:
    """Change log-only fields in place; native cached-body setter follows this.

    Both aliases are cleaned because native normalization merges them later.
    Native key/legacy calls never acquire our trusted namespace from client data.
    """
    maps = _metadata_maps(data)
    request.state._corp_anonymizer_checkpoints = None
    carrier = data.get("litellm_metadata")
    token = carrier.get(PROVENANCE_FIELD) if isinstance(carrier, dict) else None
    bulk = carrier.get(CHECKPOINT_INPUT) if isinstance(carrier, dict) else None
    invalid_checkpoint_slot = any(CHECKPOINT_INPUT in value and value is not carrier for value in [data, *maps])
    for value in [data, *maps]:
        value.pop("_corp_anonymizer_verified", None)
        value.pop("owui_anonymizer", None)
        value.pop(PROVENANCE_FIELD, None)
        value.pop(CHECKPOINT_INPUT, None)
        value.pop("owui_budget_root", None)
        value.pop("owui_budget", None)
        context = value.get("chat_context")
        if isinstance(context, dict):
            context.pop("owui_budget_root", None)
        spend = value.get("spend_logs_metadata")
        _require(spend is None or isinstance(spend, dict), 403, "Invalid budget spend metadata")
        if isinstance(spend, dict):
            spend.pop("owui_budget", None)
            spend.pop(PROVENANCE_FIELD, None)
            spend.pop("owui_budget_root", None)
    _require(not invalid_checkpoint_slot, 403, "Checkpoint bulk requires its internal metadata slot")

    header_metadata = _header(request, "x-litellm-spend-logs-metadata", required=False)
    if header_metadata is not None:
        try:
            header_value = json.loads(header_metadata)
        except ValueError:
            _require(False, 403, "Invalid budget metadata header")
        _require(not isinstance(header_value, dict) or not any(
            key in header_value for key in ("owui_budget", PROVENANCE_FIELD, "owui_budget_root")
        ), 403, "Client budget attribution header is forbidden")

    if not shared_gateway:
        _require(bulk is None, 403, "Native keys cannot supply saved checkpoint state")
        _require(not task, 403, "Native virtual keys cannot authorize service tasks")
        return
    _require(not (required or task) or token is not None, 403, "Signed budget provenance required")
    if token is None:
        _require(bulk is None, 403, "Saved checkpoint requires signed provenance")
        return
    try:
        scope_args = {"user_id": user_id, "model": model}
        if task:
            scope_args["task"] = task
        claims = decoder(token, secret, **scope_args)
    except ValueError:
        _require(False, 403, "Invalid signed budget provenance")
    _require_staff_anonymizer_mode(request, claims, task)
    expected_checkpoint = (claims.get("anonymizer") or {}).get("checkpoint_sha256")
    _require((bulk is None) == (expected_checkpoint is None), 403, "Saved checkpoint binding is missing")
    request.state._corp_anonymizer_checkpoints = None
    if bulk is not None:
        from litellm.proxy.types_utils.utils import get_instance_fn
        _require("operation_id" not in claims and "payer_id" not in claims
                 and (claims.get("anonymizer") or {}).get("saved_checkpoint") is True
                 and bool(claims.get("root_chat_id")),
                 403, "Unsaved API cannot acquire saved checkpoint state")
        try:
            actual = get_instance_fn("provenance.anonymizer_checkpoint_bundle_digest", config_file_path=__file__)(bulk)
            _require(actual == expected_checkpoint, 403, "Saved checkpoint bytes changed")
            verifier = get_instance_fn("provenance.verify_anonymizer_receipt", config_file_path=__file__)
            root = claims.get("root_chat_id", claims.get("chat_id"))
            for item in bulk:
                receipt = verifier(secret, item["receipt"], actor_id=claims["sub"], root_chat_id=root)
                _require(receipt["context_id"] == root, 403, "Saved checkpoint context changed")
        except ValueError:
            _require(False, 403, "Invalid saved checkpoint binding")
        request.state._corp_anonymizer_checkpoints = copy.deepcopy(bulk)
    request.state._corp_anonymizer_claims = (_ANONYMIZER_MARKER, copy.deepcopy(claims))
    # Header processing runs after custom_auth and would overwrite our fields.
    _require(header_metadata is None and chain_id is None
             and "traceparent" not in request.headers and "baggage" not in request.headers,
             403, "Competing budget correlation headers are forbidden")
    # Native normalization also derives session correlation from metadata.user_id
    # after auth, including on Responses' otherwise provider-owned metadata slot.
    api_call = not task and "operation_id" in claims
    resource = "file_id" if task == "document_ocr" else "chat_id"
    service_prefix = "owui-service:file:" if resource == "file_id" else "owui-service:"
    session_id = ("owui-api:" + claims["operation_id"] if api_call else
                  service_prefix + claims[resource] if task else claims["root_chat_id"])
    trace_id = claims["operation_id"] if api_call else claims["jti"] if task else claims["root_answer_id"]
    _require(metadata_session_id is None or metadata_session_id == session_id,
             403, "Competing budget metadata session is forbidden")
    if task:
        scope = {"schema": 1, "user_id": claims["payer_id"], "actor_id": claims["sub"],
                 resource: claims[resource], "call_id": claims["jti"],
                 "model": claims["model"], "category": "service", "task": claims["task"]}
    elif api_call:
        scope = {"schema": 1, "user_id": claims["sub"], "operation_id": claims["operation_id"],
                 "call_id": claims["jti"], "model": claims["model"], "category": "api"}
    else:
        scope = {"schema": 1, "user_id": claims["sub"], "chat_id": claims["chat_id"],
                 "answer_id": claims["answer_id"], "root_chat_id": claims["root_chat_id"],
                 "root_answer_id": claims["root_answer_id"], "model": claims["model"],
                 "call_id": claims["jti"], "category": "personal"}
    # Only the native route-selected logging slot may acquire scope. Responses
    # keeps body.metadata as provider metadata, which must remain independent.
    _require(metadata_slot in ("metadata", "litellm_metadata"), 503,
             "Native budget metadata route is unavailable")
    value = data.setdefault(metadata_slot, {})
    if value is None:
        value = data[metadata_slot] = {}
    value["session_id"] = session_id
    value["trace_id"] = trace_id
    spend = value.get("spend_logs_metadata")
    if spend is None:
        spend = value["spend_logs_metadata"] = {}
    spend["owui_budget"] = scope
    data["litellm_session_id"] = session_id
    data["litellm_trace_id"] = trace_id
    # Return the locally decoded representation independently of mutable body
    # metadata. Callers may observe a later native rejection without redecoding.
    return scope.copy()


async def gateway_auth(request: Request, api_key: str) -> UserAPIKeyAuth:
    """Return stock validated identity before the outer native reservation gate."""
    # A reused request cannot carry a prior call's denial into this invocation.
    request.state._owui_budget_personal_denial = None
    # Lazy imports preserve the native config-file loader's initialization order.
    import litellm
    from litellm.proxy import proxy_server
    from litellm.proxy._types import LiteLLMRoutes
    from litellm.proxy.auth.auth_utils import get_model_from_request, get_request_route
    from litellm.proxy.auth.auth_checks import get_key_object
    from litellm.proxy.auth.resolvers.store import IdentityStore
    from litellm.proxy.auth.route_checks import RouteChecks
    from litellm.proxy.auth.user_api_key_auth import validate_resolved_virtual_key
    from litellm.proxy.common_utils.http_parsing_utils import _read_request_body, _safe_set_request_parsed_body
    from litellm.proxy.litellm_pre_call_utils import (
        _get_anthropic_session_id_from_metadata, _key_or_team_allows_client_pricing_override,
        get_chain_id_from_headers, metadata_variable_name_for_route,
    )
    from litellm.proxy.types_utils.utils import get_instance_fn
    from litellm.proxy.db.exception_handler import PrismaDBExceptionHandler
    from litellm.proxy.utils import hash_token
    from litellm.repositories.verification_token_repository import VerificationTokenRepository

    settings = proxy_server.general_settings
    _require(version("litellm") == REQUIRED_VERSION and proxy_server.version == REQUIRED_VERSION,
             503, "Budget adapter requires exact LiteLLM 1.105.1")
    _require(settings.get("custom_auth_run_common_checks") is True,
             503, "Budget adapter requires native common checks")
    _require(not getattr(litellm, "enable_post_custom_auth_checks", False),
             503, "Budget adapter requires a single native validation phase")
    _require(settings.get("disable_budget_reservation") is not True
             and settings.get("fail_closed_budget_enforcement") is True
             and not PrismaDBExceptionHandler.should_allow_request_on_db_unavailable()
             and getattr(litellm, "block_requests_for_models_without_pricing", False) is True,
             503, "Budget adapter requires native fail-closed budget configuration")
    _require(proxy_server.prisma_client is not None, 503, "Budget adapter requires the native database")
    gateway_secret = os.environ.get("OWUI_BUDGET_GATEWAY_SECRET", "")
    master_key = proxy_server.master_key
    _require(bool(gateway_secret) and isinstance(master_key, str) and bool(master_key)
             and not _same_secret(gateway_secret, master_key),
             503, "A distinct budget gateway secret and control-plane master are required")
    _require(isinstance(api_key, str) and bool(api_key), 401, "Native virtual-key authentication required")

    route = get_request_route(request)
    # Reuse the authoritative native definition: custom_auth precedes this stock guard.
    _require(route not in LiteLLMRoutes.master_key_only_routes.value, 403,
             "Master-only routes are unavailable through the budget adapter")
    task = _header(request, TASK_HEADER, required=False)
    request_data = await _read_request_body(request)
    shared_gateway = _same_secret(api_key, gateway_secret)
    _require(shared_gateway or not task, 403, "Native virtual keys cannot authorize service tasks")
    # The community Office worker is user work, not auxiliary service generation.
    # Keep its native header/body intact; use the existing personal proof/payer.
    worker_call = task == "sub_agent"
    if worker_call:
        task = ""
    user_id = None
    actor_id = None
    model = None
    service_operation = False

    if shared_gateway:
        user_id = _header(request, USER_ID_HEADER, required=True)
        actor_id = user_id
        _require(bool(user_id), 403, "Authenticated OpenWebUI user identity required")
        _require(RouteChecks.is_llm_api_route(route), 403,
                 "Shared budget bearer only supports qualified model inference")
        model = get_model_from_request(
            request_data, route, request_headers=request.headers,
            request_query_params=request.query_params, llm_router=proxy_server.llm_router, request=request,
        )
        _require(isinstance(model, str) and bool(model), 403,
                 "Exactly one explicit native model is required for budget routing")
        _require(request_data.get("model") == model, 403,
                 "Exactly one explicit wire model is required for budget provenance")
        # Raw native Responses omits TASK metadata. Only a fully verified file
        # operation may select a platform payer without that header.
        claims = None
        if task == "document_ocr" or (not task and not worker_call):
            _metadata_maps(request_data)
            carrier = request_data.get("litellm_metadata")
            token = carrier.get(PROVENANCE_FIELD) if isinstance(carrier, dict) else None
            try:
                claims = get_instance_fn("provenance.decode_service_operation", config_file_path=__file__)(
                    token, gateway_secret, user_id=actor_id, model=model,
                )
            except ValueError:
                _require(task != "document_ocr", 403, "Invalid signed budget provenance")
            if claims is not None:
                service_operation = True
                task = "document_ocr"
                _require(request_data.get("stream", False) is False, 403,
                         "Document OCR requires nonstream inference")
        if not service_operation:
            _header(request, TASK_HEADER, required=True)
            if task:
                _metadata_maps(request_data)
                carrier = request_data.get("litellm_metadata")
                token = carrier.get(PROVENANCE_FIELD) if isinstance(carrier, dict) else None
                try:
                    claims = get_instance_fn("provenance.decode_service_call", config_file_path=__file__)(
                        token, gateway_secret, user_id=actor_id, model=model, task=task,
                    )
                except ValueError:
                    _require(False, 403, "Invalid signed budget provenance")
        if claims is not None:
            user_id = claims["payer_id"]
        candidates = await VerificationTokenRepository(proxy_server.prisma_client).table.find_many(
            take=2, where={"user_id": user_id, "key_alias": assignment_alias(user_id, model)},
        )
        _require(len(candidates) == 1, 403, "Exactly one native user/model assignment is required")
        selected = candidates[0]
        _require(_assignment_matches(selected, user_id, model), 403, "Invalid native user/model assignment")
        key_hash = selected.token
    else:
        _require(not _same_secret(api_key, master_key), 403,
                 "Stock master authentication requires stock proxy configuration")
        _require(api_key.startswith("sk-") and len(api_key) > 3, 401,
                 "An actual native virtual-key secret is required")
        key_hash = hash_token(api_key)

    # Match the native string-to-object normalization before invoking its
    # session extractor; otherwise JSON-string metadata could evade this check.
    _metadata_maps(request_data)
    try:
        validated_scope = _apply_provenance(
            request, request_data, shared_gateway=shared_gateway,
            required=_provenance_required() or worker_call or os.environ.get("OWUI_ANONYMIZER_MODE") is not None,
            secret=gateway_secret, user_id=actor_id, model=model,
            # Keep unsigned legacy/native-key paths independent of this optional
            # mount. Strict shared calls fail closed before routing without a token.
            decoder=(lambda token, secret, **scope: get_instance_fn(
                "provenance.decode_service_operation", config_file_path=__file__
            )(token, secret, user_id=scope["user_id"], model=scope["model"])) if service_operation else (
                lambda token, secret, **scope: get_instance_fn(
                    "provenance.decode_service_call" if task else
                    "provenance.decode_call" if worker_call else "provenance.decode_inference_call", config_file_path=__file__
                )(token, secret, **scope)),
            chain_id=get_chain_id_from_headers(dict(request.headers)),
            metadata_slot=metadata_variable_name_for_route(route),
            metadata_session_id=_get_anthropic_session_id_from_metadata(request_data.get("metadata")),
            task=task or "",
        )
    finally:
        _safe_set_request_parsed_body(request=request, parsed_body=request_data)

    if RouteChecks.is_llm_api_route(route):
        # Native writer-fresh identity observes committed key blocks/settings;
        # peer cache invalidation is best-effort. Validation/reservation remain
        # in their existing native owners below and in the outer auth wrapper.
        identity = await get_key_object(
            hashed_token=key_hash, prisma_client=proxy_server.prisma_client,
            user_api_key_cache=proxy_server.user_api_key_cache,
            parent_otel_span=getattr(request.state, "parent_otel_span", None),
            proxy_logging_obj=proxy_server.proxy_logging_obj, check_db_only=True,
        )
    else:
        identity = IdentityStore.key_from_principal(
            await IdentityStore(
                proxy_server.prisma_client, proxy_server.user_api_key_cache,
                parent_otel_span=getattr(request.state, "parent_otel_span", None),
                proxy_logging_obj=proxy_server.proxy_logging_obj,
            ).resolve(hashed_token=key_hash)
        )
    if shared_gateway:
        _require(_assignment_matches(identity, user_id, model), 403,
                 "Resolved native identity does not match its user/model assignment")
    try:
        auth = await validate_resolved_virtual_key(
            request=request, request_data=request_data, valid_token=identity,
            api_key=key_hash, route=route,
            start_time=getattr(request.state, "litellm_received_at", None) or datetime.now(timezone.utc),
            parent_otel_span=getattr(request.state, "parent_otel_span", None),
            end_user_id=None, end_user_params={}, _end_user_object=None,
        )
    except litellm.BudgetExceededError as error:
        if (shared_gateway and not task and isinstance(validated_scope, dict)
                and validated_scope.get('category') == 'personal'
                and getattr(identity, 'token', None) == key_hash
                and isinstance(key_hash, str) and len(key_hash) == 64
                and all(c in '0123456789abcdef' for c in key_hash)
                and getattr(error, 'entity_type', None) == 'key'
                and getattr(error, 'entity_id', None) == key_hash):
            request.state._owui_budget_personal_denial = (
                _PERSONAL_DENIAL_MARKER, error, key_hash, validated_scope.copy())
        raise
    _require(auth.budget_reservation is None, 503, "Native validation unexpectedly reserved budget")
    if shared_gateway:
        _require(auth.user_id == user_id, 403, "Validated native payer does not match its assignment")
        # The final native common checks read the payer after custom auth.
        # Annotate only the returned auth object so the pre-call callback can
        # require that lookup's snapshot. Body metadata cannot grant unlimited.
        role = _header(request, USER_ROLE_HEADER, required=False)
        unlimited = (role == "admin" and validated_scope is not None
                     and validated_scope.get("category") in ("personal", "api"))
        auth.metadata = {**(auth.metadata or {}), USER_SCOPE_FIELD: {
            "payer_id": user_id, "unlimited": unlimited, "service": bool(task),
        }}
        auth.user_budget_snapshot = None
    elif USER_SCOPE_FIELD in (auth.metadata or {}):
        auth.metadata = {key: value for key, value in auth.metadata.items()
                         if key != USER_SCOPE_FIELD}
    # Managed calls use server-owned prices and native-written guardrail receipts.
    # Reuse the same final key/team eligibility decision as native pre-call setup.
    if validated_scope is not None:
        _require(not _key_or_team_allows_client_pricing_override(auth), 403,
                 "Managed budget scopes require server-owned pricing")
        _require_managed_guardrails(request_data, auth)
    if (not task or service_operation) and RouteChecks.is_llm_api_route(route):
        _require_declared_buffered_profile(request, request_data, auth, proxy_server.llm_router, route)
    if shared_gateway and isinstance(validated_scope, dict):
        # Consume the private request-local decode, never persisted/log-only scope.
        verified = getattr(request.state, "_corp_anonymizer_claims", None)
        if isinstance(verified, tuple) and verified[0] is _ANONYMIZER_MARKER:
            context = _anonymizer_context(verified[1], request_data,
                validate=get_instance_fn("provenance.validate_anonymizer_context", config_file_path=__file__),
                digest=get_instance_fn("provenance.tool_schema_digest", config_file_path=__file__))
            bulk = getattr(request.state, "_corp_anonymizer_checkpoints", None)
            if bulk is not None:
                context["checkpoints"] = bulk
            if proxy_server.llm_router is not None and not worker_call:
                destination = _admit_raw_destination(
                    request, request_data, auth, route, context, proxy_server.llm_router)
                if destination is not None:
                    context["raw_destination"] = destination
                    _safe_set_request_parsed_body(request=request, parsed_body=request_data)
            if verified[1].get("one_c") is True:
                # Native pre-call metadata uses this returned key object. Do not
                # attach an opt-out to the cached or persisted native identity.
                integration_auth = copy.copy(auth)
                integration_auth.metadata = {**(auth.metadata or {}),
                                             "opted_out_global_guardrails": [CORPORATE_GUARD]}
                return integration_auth
            object.__setattr__(auth, "_corp_anonymizer_verified", (_ANONYMIZER_MARKER, context))
    return auth


# The actual configured callable is the public seam. Dynamic module loaders can
# create multiple module instances; private marker identity stays with this one.
gateway_auth.anonymizer_context = verified_anonymizer_context
gateway_auth.anonymizer_raw_destination = anonymizer_raw_destination
gateway_auth.anonymizer_tool_digest = anonymizer_tool_digest
gateway_auth.anonymizer_arguments_digest = anonymizer_arguments_digest
gateway_auth.anonymizer_opaque_bindings = anonymizer_opaque_bindings
gateway_auth.anonymizer_require_guardrails = _require_managed_guardrails
gateway_auth.anonymizer_receipt_signer = anonymizer_receipt_signer
gateway_auth.anonymizer_receipt_verifier = anonymizer_receipt_verifier
