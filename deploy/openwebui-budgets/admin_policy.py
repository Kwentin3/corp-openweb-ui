"""Budget proposal rules; native LiteLLM remains the cap/spend state owner.

Validate the common monthly limit and explicit assignment preparation.
No tariffs, spend accounting, provider calls, database or credential storage.
The native Tool owns authorization and confirmation; this module never accepts
an LLM's rewritten business arguments or treats a revision as authorization.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
import hashlib
from html import escape
import json
import math
import re
from uuid import UUID

from employee_budget_admin_contract import BudgetAdminError, EmployeeBudget


def require(condition, code):
    if not condition:
        raise BudgetAdminError(code)


def number(value):
    """Plain exact decimal input; reject bool/numeric JSON, exponents and NaN."""
    require(type(value) is str and len(value) <= 32
            and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value) is not None, "invalid_amount")
    result = Decimal(value)
    require(result.is_finite() and result >= 0, "invalid_amount")
    return result


def native_cap(value):
    native = float(value)
    # Native cap fields are Float. Do not silently discard a user's precision
    # or accept a nonzero readback for a requested hard zero.
    require(math.isfinite(native) and Decimal(str(native)) == value,
            "unsupported_amount_precision")
    return Decimal(str(native))


def period_known(state):
    return state.budget_duration in {"1mo", "30d", "monthly"} and state.budget_reset_at is not None


def monthly(state, *, allow_unknown_archived=False):
    require(all(not model.pending or all(value is None for value in (
        model.key_hash, model.key_alias, model.max_budget, model.spend,
        model.budget_duration, model.budget_reset_at, model.blocked)) for model in state.models),
        "invalid_pending_assignment")
    require(period_known(state)
            and all(period_known(model) for model in state.models
                    if not model.pending and (model.allowed or not allow_unknown_archived)),
            "unsupported_budget_period")


def money(value):
    if value is None:
        return None
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate_json_field")
        result[key] = value
    return result


def _json(text):
    require(type(text) is str and 0 < len(text.encode("utf-8")) <= 64 * 1024, "invalid_json")
    try:
        return json.loads(text, object_pairs_hook=_object,
                          parse_constant=lambda _: (_ for _ in ()).throw(BudgetAdminError("invalid_json")))
    except (ValueError, TypeError, RecursionError):
        raise BudgetAdminError("invalid_json") from None


@dataclass(frozen=True)
class AssignmentPreparation:
    user_id: str
    expected_revision: str


@dataclass(frozen=True)
class BudgetChange:
    user_id: str
    expected_revision: str
    budget_usd: Decimal


@dataclass(frozen=True)
class PreparedChange:
    user_id: str
    before: EmployeeBudget
    budget_usd: Decimal
    expected_revision: str


def _parse_changes(text, kind, *, cap):
    value = _json(text)
    require(isinstance(value, dict) and set(value) == {"schema", "type", "changes"}
            and type(value["schema"]) is int and value["schema"] == 2
            and value["type"] == kind, "invalid_plan")
    changes = value["changes"]
    require(isinstance(changes, list) and 1 <= len(changes) <= 100, "invalid_plan")
    result, ids = [], set()
    for item in changes:
        fields = {"user_id", "expected_revision", "budget_usd"} if cap else {"user_id", "expected_revision"}
        require(isinstance(item, dict) and set(item) == fields, "invalid_plan")
        user_id = item["user_id"]
        try:
            valid = type(user_id) is str and str(UUID(user_id)) == user_id
        except (ValueError, TypeError, AttributeError):
            valid = False
        require(valid and user_id not in ids, "invalid_employee")
        ids.add(user_id)
        rev = item["expected_revision"]
        require(type(rev) is str and re.fullmatch(r"[0-9a-f]{64}", rev) is not None, "invalid_revision")
        if cap:
            result.append(BudgetChange(user_id, rev, native_cap(number(item["budget_usd"]))))
        else:
            result.append(AssignmentPreparation(user_id, rev))
    return tuple(result)


def parse_plan(text):
    return _parse_changes(text, "employee_budget_plan", cap=True)


def parse_preparation(text):
    return _parse_changes(text, "employee_budget_prepare", cap=False)


def revision(state):
    # Spend changes during ordinary inference and is deliberately not a config
    # revision. Key identity/access/period/caps are bound to actual owner output.
    value = {"schema": 2, "user_id": state.user_id, "cap": money(state.max_budget),
             "duration": state.budget_duration, "reset_at": state.budget_reset_at,
             "native_models": sorted(state.native_models),
             "models": [{"model": model.model, "key": model.key_hash, "alias": model.key_alias,
                         "cap": money(model.max_budget), "duration": model.budget_duration,
                         "reset_at": model.budget_reset_at, "blocked": model.blocked, "pending": model.pending,
                         "allowed": model.allowed, "native_allowed": model.native_allowed}
                        for model in sorted(state.models, key=lambda item: item.model)]}
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                    separators=(",", ":")).encode()).hexdigest()


def prepare_change(change, state):
    require(change.user_id == state.user_id, "invalid_employee")
    monthly(state)
    require(change.expected_revision == revision(state), "stale_snapshot")
    models = [model.model for model in state.models]
    require(len(models) == len(set(models)), "invalid_models")
    return PreparedChange(state.user_id, state, native_cap(change.budget_usd), change.expected_revision)


def prepare_assignments(change, state):
    require(change.user_id == state.user_id, "invalid_employee")
    monthly(state)
    require(change.expected_revision == revision(state), "stale_snapshot")
    require(state.max_budget is not None, "missing_user_cap")
    models = tuple(model.model for model in state.models if model.needs_preparation)
    require(bool(models), "no_missing_assignments")
    return models


def submission_kind(text):
    value = _json(text)
    require(isinstance(value, dict) and value.get("type") in (
        "employee_budget_plan", "employee_budget_template", "employee_budget_initialize",
        "employee_budget_prepare", "provider_balance_snapshot"), "invalid_plan")
    return value["type"]


def parse_balance_plan(text):
    value = _json(text)
    require(isinstance(value, dict) and set(value) == {
        "schema", "type", "account_id", "expected_revision", "amount", "currency", "observed_at"}
        and type(value["schema"]) is int and value["schema"] == 1
        and value["type"] == "provider_balance_snapshot", "invalid_balance_plan")
    require(type(value["account_id"]) is str
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}", value["account_id"]) is not None
            and type(value["expected_revision"]) is str
            and re.fullmatch(r"[0-9a-f]{64}", value["expected_revision"]) is not None,
            "invalid_balance_plan")
    require(type(value["amount"]) is str and len(value["amount"]) <= 32
            and re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value["amount"]) is not None
            and Decimal(value["amount"]).is_finite()
            and type(value["currency"]) is str and re.fullmatch(r"[A-Z]{3}", value["currency"]) is not None,
            "invalid_balance_plan")
    require(type(value["observed_at"]) is str and 0 < len(value["observed_at"]) <= 64,
            "invalid_balance_plan")
    try:
        observed = datetime.fromisoformat(value["observed_at"].replace("Z", "+00:00"))
        require(observed.utcoffset() is not None, "invalid_balance_plan")
    except (ValueError, OverflowError):
        raise BudgetAdminError("invalid_balance_plan") from None
    return value


def parse_initialization(text):
    return _parse_changes(text, "employee_budget_initialize", cap=True)


def template_value(value, models):
    if value is None:
        return None
    require(isinstance(value, dict) and set(value) == {"budget_usd", "budget_duration"}
            and value["budget_duration"] == "1mo", "invalid_template")
    budget = native_cap(number(value["budget_usd"]))
    return {"budget_usd": money(budget), "budget_duration": "1mo"}


def template_revision(value, models):
    public = {"schema": 2, "template": template_value(value, models), "models": sorted(models)}
    return hashlib.sha256(json.dumps(public, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def parse_template_plan(text, current, models):
    value = _json(text)
    require(isinstance(value, dict) and set(value) == {
        "schema", "type", "expected_revision", "budget_usd", "budget_duration"}
        and type(value["schema"]) is int and value["schema"] == 2
        and value["type"] == "employee_budget_template", "invalid_template")
    require(value["expected_revision"] == template_revision(current, models), "stale_template")
    return template_value({key: value[key] for key in ("budget_usd", "budget_duration")}, models)


def template_public(value, labels):
    actual = template_value(value, labels)
    return {"revision": template_revision(actual, labels),
            "budget_usd": actual["budget_usd"] if actual else None, "budget_duration": "1mo"}


def absence_revision(user_id, models, template_rev):
    value = {"schema": 2, "user_id": user_id, "models": sorted(models),
             "state": "absent", "template_revision": template_rev}
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def public_pending(identity, inspection, template, labels):
    value = template_value(template, labels)
    models = identity["models"]
    return {"user_id": identity["user_id"], "name": identity["name"], "email": identity["email"],
            "revision": absence_revision(identity["user_id"], models, template_revision(value, labels)),
            "state": inspection.kind, "code": inspection.code,
            "models": [{"id": model, "label": labels[model]} for model in models],
            "suggested_budget_usd": value["budget_usd"] if value is not None and inspection.kind == "absent" else None}


def prepare_initialization(change, inspection, identity, template, labels):
    require(inspection.kind == "absent" and inspection.user_id == identity["user_id"] == change.user_id,
            "employee_not_absent")
    require(change.expected_revision == absence_revision(change.user_id, identity["models"],
                template_revision(template, labels)), "stale_snapshot")
    require(set(inspection.allowed_wire_models) == set(identity["models"]), "invalid_models")
    native_cap(change.budget_usd)
    return tuple(sorted(inspection.allowed_wire_models))


async def apply_prepared(client, prepared):
    """Change the native user cap only and verify the full configuration."""
    before = prepared.before
    allowed = tuple(model.model for model in before.models if model.allowed)
    current = await client.read_employee(prepared.user_id, allowed)
    require(revision(current) == prepared.expected_revision, "stale_snapshot")
    if before.max_budget != prepared.budget_usd:
        await client.set_user_cap(before.user_id, prepared.budget_usd)
    after = await client.read_employee(before.user_id, allowed)
    require(revision(after) == revision(replace(before, max_budget=prepared.budget_usd)), "write_unconfirmed")
    return after


def public_monthly_totals(state):
    """Project only the verified common native user budget and period."""
    require(period_known(state), "unsupported_budget_period")
    return {"user_id": state.user_id, "budget_usd": money(state.max_budget), "spend_usd": money(state.spend),
            "remaining_usd": money(state.max_budget - state.spend) if state.max_budget is not None else None,
            "budget_duration": state.budget_duration, "budget_reset_at": state.budget_reset_at}


def public_employee(identity, state, *, unknown_presence=None):
    require(identity["user_id"] == state.user_id, "invalid_employee")
    # The common budget remains authoritative if an archived key has no
    # confirmed monthly period. Mutation preparation still requires every
    # non-pending assignment to pass the strict monthly(state) guard.
    monthly(state, allow_unknown_archived=True)
    labels = identity.get("model_labels") or {}
    user_ready = state.max_budget is not None or identity.get("role") == "admin"
    allowed = [model for model in state.models if model.allowed]
    public = {**public_monthly_totals(state), "name": identity["name"], "email": identity["email"],
            "department": identity.get("department", ""), "revision": revision(state),
            "ready": user_ready and bool(allowed) and all(model.ready for model in allowed),
            "code": "no_allowed_models" if not allowed else ("missing_user_cap" if not user_ready else None),
            "needs_preparation": state.max_budget is not None and any(model.needs_preparation for model in state.models),
            "models": [{"id": model.model, "label": labels.get(model.model, model.model),
                        "spend_usd": money(model.spend),
                        "budget_duration": model.budget_duration, "budget_reset_at": model.budget_reset_at,
                        "period_known": period_known(model),
                        "blocked": model.blocked, "pending": model.pending,
                        "allowed": model.allowed, "ready": model.ready and user_ready,
                        "code": model.code if model.code else ("missing_user_cap" if not user_ready else None)}
                       for model in sorted(state.models, key=lambda item: item.model)]}
    if "groups" in identity:
        public["groups"] = identity["groups"]
    if unknown_presence is not None:
        allowed = identity.get("models")
        models = [model.model for model in state.models]
        require(isinstance(allowed, (tuple, list)) and len(allowed) == len(set(allowed))
                and len(models) == len(set(models))
                and {model.model for model in state.models if model.allowed} == set(allowed), "invalid_models")
        require(type(unknown_presence) is dict and set(unknown_presence) <= set(models), "invalid_expense_observations")
        for model in public["models"]:
            value = unknown_presence.get(model["id"])
            model["expense_status"] = "unavailable"
            if (not model["pending"] and type(value) is dict and set(value) == {"unknown_confirmed", "as_of"}
                    and type(value["unknown_confirmed"]) is bool and isinstance(value["as_of"], str)
                    and 0 < len(value["as_of"]) <= 128 and all(ord(c) >= 32 for c in value["as_of"])):
                model["expense_status"] = "unknown" if value["unknown_confirmed"] else "unavailable"
                model["expense_as_of"] = value["as_of"]
        witnesses = [model for model in public["models"] if model["expense_status"] == "unknown"]
        public["expense_status"] = "unknown" if witnesses else "unavailable"
        timed = witnesses or [model for model in public["models"] if "expense_as_of" in model]
        if timed:
            public["expense_as_of"] = timed[0]["expense_as_of"]
    return public


def parse_view(text="{}"):
    value = _json(text)
    require(isinstance(value, dict) and set(value) <= {"remaining_below_percent", "sort_by", "group_by"},
            "invalid_view")
    require(value.get("sort_by", "name") in ("name", "remaining")
            and value.get("group_by", "none") in ("none", "department"), "invalid_view")
    threshold = value.get("remaining_below_percent")
    if threshold is not None:
        threshold = number(threshold)
        require(threshold <= 100, "invalid_view")
    return {"remaining_below_percent": threshold, "sort_by": value.get("sort_by", "name"),
            "group_by": value.get("group_by", "none")}


def filter_view(rows, view):
    selected = list(rows)
    threshold = view["remaining_below_percent"]
    if threshold is not None:
        selected = [row for row in selected if row["budget_usd"] is not None
                    and Decimal(row["budget_usd"]) > 0
                    and Decimal(row["remaining_usd"]) * 100 < Decimal(row["budget_usd"]) * threshold]
    if view["sort_by"] == "remaining":
        selected.sort(key=lambda row: (row["remaining_usd"] is None,
                                      Decimal(row["remaining_usd"]) if row["remaining_usd"] is not None else 0,
                                      row["user_id"]))
    else:
        selected.sort(key=lambda row: (row["name"].casefold(), row["user_id"]))
    if view["group_by"] == "department":
        selected.sort(key=lambda row: row.get("department", "").casefold())
    return selected


def plain_label(value):
    return " ".join(str(value).split())[:256]


def markdown_text(value):
    return re.sub(r"([\\`*_{}\[\]()#+.!|~\-])", r"\\\1", escape(str(value), quote=True))


def confirmation_text(changes, identities):
    def line(value):
        # Native ConfirmDialog interprets Markdown. Directory names and labels
        # are user-controlled text, never formatting for a financial diff.
        value = escape(plain_label(value), quote=True)
        return re.sub(r"([\\`*_{}\[\]()#+.!|~\-])", r"\\\1", value)
    def amount(value):
        return money(value) if value is not None else "не установлен"
    result = ["Применить эти изменения месячных бюджетов?", ""]
    for change in changes:
        identity = identities[change.user_id]
        result += [f'{line(identity["name"])} <{line(identity["email"])}>',
                   f"Бюджет USD: {amount(change.before.max_budget)} → {money(change.budget_usd)}"]
        result.append("")
    return "\n".join(result)
