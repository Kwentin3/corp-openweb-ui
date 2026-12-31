"""Native connection binding shared by cost signing, administration and budget reads.

Check existing server model/cache/config owners; no independent catalog or inference calls.
Callers retain their guards and receive the selected native key/wire model.
"""

import os
from uuid import UUID

from fastapi import HTTPException


def staff_anonymizer_mode():
    """Read the server profile. Unset preserves the pre-profile deployment."""
    mode = os.environ.get("OWUI_ANONYMIZER_MODE")
    if mode not in (None, "on", "off"):
        raise HTTPException(503, "Staff protection mode is unavailable")
    return mode


async def service_configuration(user_id, *, require):
    """Common platform payer settings owned by employee_budget_cost Valves."""
    from open_webui.models.functions import Functions
    from open_webui.models.users import Users

    common = await Functions.get_function_valves_by_id("employee_budget_cost")
    require(isinstance(common, dict), "configuration_unavailable")
    url, payer = common.get("ledger_base_url"), common.get("service_payer_id")
    require(isinstance(url, str) and bool(url) and url == url.strip(), "invalid_configuration")
    try:
        valid = isinstance(payer, str) and str(UUID(payer)) == payer
    except (ValueError, TypeError, AttributeError):
        valid = False
    require(valid and payer != user_id, "invalid_configuration")
    # Absence is authoritative only when native Users succeeds. Another WebUI
    # employee must never become the platform service counter.
    require(await Users.get_user_by_id(payer) is None, "personal_payer_forbidden")
    return url, payer


async def native_connection(body, model, request, ledger_base_url, *, require,
                            allow_other_gateway=False, catalog_lookup=False, user=None):
    from open_webui.models.models import Models
    from open_webui.routers.openai import get_openai_connection
    from open_webui.utils.model_ids import strip_provider_model_prefix

    require(isinstance(model, dict) and model.get("owned_by") == "openai"
            and model.get("id") == body.get("model"), "model_owner")
    record = await Models.get_model_by_id(body["model"])
    base_id = body["model"]
    if record is not None and record.base_model_id:
        # Catalog lookups resolve the model's own record, while inference must
        # preserve the router's request-level override.
        base_id = record.base_model_id if catalog_lookup else getattr(request, "base_model_id", record.base_model_id)
    # Native router uses this same model record and existing cached connection row.
    entry = getattr(request.app.state, "OPENAI_MODELS", {}).get(base_id)
    if entry is None and catalog_lookup:
        # A native base-model cache hit can leave a cold worker without its
        # in-process OpenAI connection map.
        from open_webui.routers.openai import get_all_models as get_openai_models
        await get_openai_models(request, user=user)
        entry = getattr(request.app.state, "OPENAI_MODELS", {}).get(base_id)
    require(isinstance(entry, dict) and type(entry.get("urlIdx")) is int, "native_connection")
    url, key, config = await get_openai_connection(entry["urlIdx"])
    expected = ledger_base_url.rstrip("/")
    require(bool(expected), "gateway_configuration")
    if allow_other_gateway and isinstance(url, str) and url.rstrip("/") not in (expected, expected + "/v1"):
        return None
    require(bool(expected) and url.rstrip("/") in (expected, expected + "/v1")
            and config.get("auth_type", "bearer") == "bearer"
            and isinstance(key, str) and bool(key), "gateway_configuration")
    require(not config.get("azure") and config.get("provider", "") not in ("azure", "anthropic"),
            "unsupported_provider")
    return key, strip_provider_model_prefix(base_id, config.get("prefix_id"))


async def native_model_catalog(request, ledger_base_url, *, require, user=None):
    """Resolve the current model registry through the native WebUI cache owner."""
    from open_webui.utils.models import get_all_models

    if user is None:
        user = getattr(getattr(request, "state", None), "user", None)
    # Native /api/models deduplicates IDs last-wins to match execution.
    models = await get_all_models(request, user=user)
    require(isinstance(models, list) and all(isinstance(model, dict) and isinstance(model.get("id"), str)
            for model in models), "model_catalog_unavailable")
    effective = {model["id"]: model for model in models}
    bindings, labels, secrets = [], {}, {}
    for model_id, model in sorted(effective.items()):
        if not isinstance(model, dict) or model.get("owned_by") != "openai" or model.get("pipe"):
            continue
        binding = await native_connection({"model": model_id}, model, request, ledger_base_url,
                                          require=require, allow_other_gateway=True, catalog_lookup=True, user=user)
        if binding is None:
            continue
        secret, wire = binding
        require(wire not in secrets or secrets[wire] == secret, "ambiguous_managed_model")
        if wire not in labels or model_id == wire:
            labels[wire] = model.get("name") if isinstance(model.get("name"), str) else model_id
        secrets[wire] = secret
        bindings.append((model, wire))
    require(len(labels) <= 100, "invalid_configuration")
    return bindings, labels, secrets


async def allowed_models(employee, bindings, *, require):
    """Use the pinned WebUI ACL path, including base-model and inherited access."""
    from open_webui.utils.models import check_model_access

    allowed = []
    for model, wire in bindings:
        try:
            await check_model_access(employee, model)
        except Exception as error:
            # The pinned WebUI path uses this exact exception for denied access.
            if type(error) is Exception and str(error) == "Model not found":
                continue
            require(False, "model_access_unavailable")
        if wire not in allowed:
            allowed.append(wire)
    return tuple(allowed)
