"""
title: Employee budget administration
author: Corporate Open WebUI
version: 0.1.0
required_open_webui_version: 0.12.2
description: Open a native budget form; apply only the exact stored JSON user turn after confirmation.
"""

from __future__ import annotations

from datetime import datetime, timezone
from dataclasses import dataclass, replace
import copy
import json
import re
from uuid import UUID

from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from employee_budget_admin_client import BudgetAdminClient
from employee_budget_admin_contract import BudgetAdminError
import employee_budget_admin_policy as policy
from employee_budget_admin_ui import render_editor
from employee_budget_cost_readback import read_admin_overview
from employee_budget_webui_model_binding import allowed_models, native_model_catalog




def require(condition, code):
    if not condition:
        raise BudgetAdminError(code)


def canonical_id(value):
    try:
        valid = isinstance(value, str) and str(UUID(value)) == value
    except (ValueError, TypeError, AttributeError):
        valid = False
    require(valid, "invalid_context")
    return value


async def context(request, actor, metadata):
    from open_webui.models.chats import Chats
    from open_webui.models.users import Users

    require(getattr(request, "state", None) is not None and isinstance(actor, dict)
            and isinstance(metadata, dict), "invalid_context")
    user = await Users.get_user_by_id(canonical_id(actor.get("id")))
    require(user is not None and user.id == actor["id"] and user.role == "admin"
            and not getattr(user, "archived_at", None), "admin_required")
    require(not getattr(request.state, "direct", False)
            and not getattr(request.state, "internal", False) and not metadata.get("direct")
            and not metadata.get("internal") and metadata.get("task") in (None, ""), "unsupported_context")
    require(metadata.get("user_id") == user.id, "invalid_context")
    chat_id, answer_id = canonical_id(metadata.get("chat_id")), canonical_id(metadata.get("message_id"))
    chat = await Chats.get_accessible_chat_by_id(chat_id, user, permission="write")
    require(chat is not None and chat.user_id == user.id, "chat_access_denied")
    message = await Chats.get_message_by_id_and_message_id(chat_id, answer_id)
    require(isinstance(message, dict) and message.get("id") == answer_id and message.get("role") == "assistant"
            and (message.get("user_id") or chat.user_id) == user.id, "answer_access_denied")
    return user, chat_id, message


async def stored_plan(chat_id, message, user):
    from open_webui.models.chats import Chats

    parent_id = canonical_id(message.get("parentId"))
    parent = await Chats.get_message_by_id_and_message_id(chat_id, parent_id)
    require(isinstance(parent, dict) and parent.get("id") == parent_id and parent.get("role") == "user"
            and parent.get("user_id") == user.id, "source_access_denied")
    return parent_id, parent.get("content")


class AuthorizedWriter:
    """Recheck native authority after awaited reads, before each cap-only POST."""
    def __init__(self, client, authorize):
        self.client, self.authorize = client, authorize

    async def read_employee(self, user_id, models):
        return await self.client.read_employee(user_id, models)

    async def set_user_cap(self, user_id, cap):
        await self.authorize()
        await self.client.set_user_cap(user_id, cap)

@dataclass(frozen=True)
class LoadedDirectory:
    url: str
    identities: dict
    states: dict
    client: BudgetAdminClient
    config: dict
    secrets: dict
    inspections: dict
    labels: dict
    service: dict | None = None
    overview: dict | None = None
    unavailable: tuple[str, ...] = ()

    def configuration(self):
        # Server-only comparison; never project credentials into HTML or context.
        return (self.url, self.config.get("ledger_admin_key"), self.identities,
                self.secrets, self.config.get("default_budget_template"), self.labels)


class Tools:
    class Valves(BaseModel):
        managed_model_ids: list[str] = Field(default_factory=list, max_length=100,
            description="Legacy setting, ignored: managed models are discovered from native connections and ACLs.")
        employee_limit: int = Field(default=100, ge=1, le=100)

    def __init__(self):
        self.valves = self.Valves()

    async def _load(self, request, *, include_overview=True, employee_ids=None, readback=False):
        from open_webui.models.functions import Functions
        from open_webui.models.groups import Groups
        from open_webui.models.users import Users
        from open_webui.utils.session_pool import get_session

        config = await Functions.get_function_valves_by_id("employee_budget_cost") or {}
        url = config.get("ledger_base_url")
        key = config.get("ledger_admin_key")
        require(isinstance(url, str) and bool(url) and isinstance(key, str) and bool(key), "invalid_configuration")
        # A request-level base-model override belongs to the currently executing
        # inference route, not an arbitrary management-directory model lookup.
        require(not hasattr(request, "base_model_id"), "unsupported_model_override")
        bindings, labels, secrets = await native_model_catalog(request, url, require=require)
        require(len(labels) <= 100, "invalid_configuration")
        policy.template_value(config.get("default_budget_template"), labels)
        listing = await Users.get_users(filter={"roles": ["user"], "archived": False},
                                        skip=0, limit=self.valves.employee_limit + 1)
        employees, count = listing.get("users"), listing.get("total")
        require(isinstance(employees, list) and type(count) is int
                and 0 <= count == len(employees) <= self.valves.employee_limit, "directory_incomplete")
        memberships = await Groups.get_groups_by_member_ids([employee.id for employee in employees],
                                                            include_inherited=True)
        session = await get_session()
        client = BudgetAdminClient(session, url, key)
        identities, states, inspections = {}, {}, {}
        unavailable = []
        for employee in employees:
            user_id = canonical_id(employee.id)
            require(employee.role == "user" and user_id not in identities, "invalid_directory")
            allowed = await allowed_models(employee, bindings, require=require)
            info = employee.info if isinstance(employee.info, dict) else {}
            department = info.get("department")
            identities[user_id] = {"user_id": user_id, "name": employee.name, "email": employee.email,
                "department": department if isinstance(department, str) else "", "models": tuple(allowed),
                "groups": [{"id": canonical_id(group.id), "name": group.name}
                           for group in sorted(memberships[user_id], key=lambda group: (group.name.casefold(), group.id))],
                "model_labels": labels.copy()}
            # The global directory and effective ACL still bind configuration.
            # Only the selected employees' native cards bind a cap-only write.
            if employee_ids is not None and user_id not in employee_ids:
                continue
            try:
                inspection = await client.inspect_employee(user_id, tuple(allowed))
            except BudgetAdminError:
                if not readback:
                    raise
                unavailable.append(user_id)
                continue
            inspections[user_id] = inspection
            if inspection.employee_budget is not None:
                states[user_id] = inspection.employee_budget
        for uid, state in states.items():
            allowed = identities[uid]["models"]
            models = [model.model for model in state.models]
            require(state.user_id == uid and len(models) == len(set(models))
                    and {model.model for model in state.models if model.allowed} == set(allowed), "invalid_models")
        service = None
        payer = config.get("service_payer_id")
        if payer:
            payer = canonical_id(payer)
            require(await Users.get_user_by_id(payer) is None, "personal_payer_forbidden")
            if employee_ids is None:
                budget = await client.read_service(payer)
                policy.monthly(budget)
                service = {"label": "Служебные задачи и RAG", "budget_usd": policy.money(budget.max_budget),
                           "spend_usd": policy.money(budget.spend), "budget_reset_at": budget.budget_reset_at,
                           "remaining_usd": policy.money(budget.max_budget - budget.spend)
                               if budget.max_budget is not None else None}
        # Display-only observations are not part of the authority/config checks
        # repeated before every native write.
        overview = (await read_admin_overview(session, base_url=url, admin_key=key, models=labels,
                                            configsnapshots=config.get("provider_balance_snapshots", {}))
                    if include_overview and labels else None)
        return LoadedDirectory(url, identities, states, client, copy.deepcopy(config), secrets, inspections, labels,
                               service, overview, tuple(unavailable))

    @staticmethod
    def _result(data, *, view=None, status="", outcome="success", save_results=None):
        if data is None:
            html = render_editor([], as_of=datetime.now(timezone.utc).isoformat(), status=status,
                                 save_results=save_results)
            return (HTMLResponse(html, headers={"Content-Disposition": "inline", "Cache-Control": "no-store"}),
                    {"status": outcome, "message": status})
        rows = [policy.public_employee(data.identities[user_id], state)
                for user_id, state in data.states.items()]
        rows = policy.filter_view(rows, policy.parse_view("{}") if view is None else view)
        template = data.config.get("default_budget_template")
        pending = [policy.public_pending(data.identities[uid], inspection, template, data.labels)
                   for uid, inspection in data.inspections.items() if uid not in data.states]
        html = render_editor(rows, as_of=datetime.now(timezone.utc).isoformat(), status=status,
                             template=policy.template_public(template, data.labels), pending=pending, service=data.service,
                             overview=getattr(data, "overview", None), save_results=save_results)
        return (HTMLResponse(html, headers={"Content-Disposition": "inline", "Cache-Control": "no-store"}),
                {"status": outcome, "message": status or "Budget form opened. Apply its next stored JSON turn with apply_budget_form and no arguments."})

    async def open_budget_form(self, view_json: str = "{}", __request__=None, __user__=None, __metadata__=None):
        """Open current employee budgets. Optional JSON view filters affect display only."""
        await context(__request__, __user__, __metadata__)
        view = policy.parse_view(view_json)
        data = await self._load(__request__)
        await context(__request__, __user__, __metadata__)
        return self._result(data, view=view)

    async def apply_budget_form(self, __request__=None, __user__=None, __metadata__=None, __event_call__=None):
        """Apply the exact stored JSON parent user message; no model-supplied business arguments."""
        user, chat_id, message = await context(__request__, __user__, __metadata__)
        parent_id, text = await stored_plan(chat_id, message, user)
        kind = policy.submission_kind(text)
        if kind == "provider_balance_snapshot":
            return await self._apply_balance(text, user, chat_id, message, parent_id,
                                              __request__, __user__, __metadata__, __event_call__)
        if kind != "employee_budget_plan":
            return await self._apply_setup(kind, text, user, chat_id, message, parent_id,
                                           __request__, __user__, __metadata__, __event_call__)
        changes = policy.parse_plan(text)
        targets = {change.user_id for change in changes}
        async def authorize_source():
            current_user, current_chat, current_message = await context(__request__, __user__, __metadata__)
            require(await stored_plan(current_chat, current_message, current_user) == (parent_id, text)
                    and current_chat == chat_id and current_message["id"] == message["id"], "stale_source")
        data = await self._load(__request__, include_overview=False, employee_ids=targets)
        await authorize_source()
        require(all(change.user_id in data.identities for change in changes), "unknown_employee")
        require(all(change.user_id in data.states for change in changes), "employee_not_ready")
        prepared = tuple(policy.prepare_change(change, data.states[change.user_id]) for change in changes)
        confirmation = policy.confirmation_text(prepared, data.identities)
        require(callable(__event_call__), "confirmation_unavailable")
        approved = await __event_call__({"type": "confirmation", "data": {
            "title": "Изменение бюджетов сотрудников", "message": confirmation}})
        # Refresh the source/authority/directory and selected native cards after
        # waiting; a lost admin role must reveal no fresh data.
        status, outcome = "Изменения отменены. Показано текущее состояние.", "cancelled"
        try:
            fresh_user, fresh_chat, fresh_message = await context(__request__, __user__, __metadata__)
            require((fresh_user.id, fresh_chat, fresh_message["id"]) == (user.id, chat_id, message["id"]), "stale_context")
            require(await stored_plan(fresh_chat, fresh_message, fresh_user) == (parent_id, text), "stale_source")
            if approved is True:
                fresh = await self._load(__request__, include_overview=False, employee_ids=targets)
                await authorize_source()
                require(fresh.url == data.url and fresh.identities == data.identities, "stale_directory")
                require(fresh.configuration() == data.configuration(), "stale_configuration")
                require(all(change.user_id in fresh.states for change in changes), "employee_not_ready")
                fresh_prepared = tuple(policy.prepare_change(change, fresh.states[change.user_id]) for change in changes)
                require(policy.confirmation_text(fresh_prepared, fresh.identities) == confirmation, "stale_confirmation")
                async def before_write(change):
                    await authorize_source()
                    current = await self._load(__request__, include_overview=False, employee_ids={change.user_id})
                    await authorize_source()
                    require(current.configuration() == fresh.configuration(), "stale_configuration")
                    require(change.user_id in current.states and
                            policy.revision(current.states[change.user_id]) == change.expected_revision,
                            "stale_snapshot")

                for change in fresh_prepared:
                    async def authorize():
                        await before_write(change)
                    writer = AuthorizedWriter(fresh.client, authorize)
                    await policy.apply_prepared(writer, change)
                status = "Изменения применены. Показано текущее состояние."
                outcome = "success"
        except Exception as error:
            # No rollback/retry: native writes may already have committed.
            code = error.code if isinstance(error, BudgetAdminError) else "operation_failed"
            code = code if isinstance(code, str) and re.fullmatch(r"[a-z0-9_]{1,64}", code) else "operation_failed"
            status = "Изменения не завершены; часть могла сохраниться. Показано текущее состояние. Код: " + code
            outcome = "partial_or_failed"
        await context(__request__, __user__, __metadata__)
        try:
            actual = await self._load(__request__, readback=True)
        except BudgetAdminError:
            actual = None
        await context(__request__, __user__, __metadata__)
        save_results = []
        for change in prepared:
            state = actual.states.get(change.user_id) if actual is not None else None
            amount = state.max_budget if state is not None else None
            if state is None:
                result = "unavailable"
            elif amount == change.budget_usd:
                result = "matched"
            elif amount == change.before.max_budget:
                result = "unchanged"
            else:
                result = "different"
            save_results.append({"user_id": change.user_id, "name": data.identities[change.user_id]["name"],
                "before_usd": policy.money(change.before.max_budget), "requested_usd": policy.money(change.budget_usd),
                "actual_usd": policy.money(amount), "status": result})
        if outcome == "success" and any(row["status"] != "matched" for row in save_results):
            outcome = "partial_or_failed"
            status = "Изменения не подтверждены для всех сотрудников."
        if actual is None or actual.unavailable:
            if outcome == "success":
                outcome = "partial_or_failed"
                status = "Запрошенные суммы подтверждены."
            status += " Свежее состояние доступно не полностью. Обновите данные перед повторным применением."
        return self._result(actual, status=status, outcome=outcome, save_results=save_results)

    async def _apply_balance(self, text, user, chat_id, message, parent_id,
                             request, actor, metadata, event_call):
        from open_webui.models.functions import Functions

        plan = policy.parse_balance_plan(text)

        async def authorize_source():
            current_user, current_chat, current_message = await context(request, actor, metadata)
            require((current_user.id, current_chat, current_message["id"]) ==
                    (user.id, chat_id, message["id"]), "stale_context")
            require(await stored_plan(current_chat, current_message, current_user) == (parent_id, text),
                    "stale_source")

        def selected(data):
            accounts = (data.overview or {}).get("accounts", [])
            found = [item for item in accounts if item.get("id") == plan["account_id"]]
            require(len(found) == 1, "unknown_billing_account")
            require(found[0].get("revision") == plan["expected_revision"], "stale_balance_snapshot")
            return found[0]

        data = await self._load(request)
        await authorize_source()
        account = selected(data)
        observed = datetime.fromisoformat(plan["observed_at"].replace("Z", "+00:00"))
        require(observed.tzinfo is not None and observed.utcoffset() is not None, "invalid_balance_time")
        require(observed <= datetime.now(timezone.utc), "invalid_balance_time")
        snapshot = {"amount": plan["amount"], "currency": plan["currency"],
                    "observed_at": observed.astimezone(timezone.utc).isoformat(),
                    "actor": getattr(user, "name", None) or user.id,
                    "actor_id": user.id, "source": "manual",
                    "recorded_at": datetime.now(timezone.utc).isoformat()}
        require(callable(event_call), "confirmation_unavailable")
        approved = await event_call({"type": "confirmation", "data": {
            "title": "Последний известный баланс провайдера",
            "message": policy.markdown_text(account["label"] + ": " + plan["amount"] + " " + plan["currency"]
                + "\nПроверено в ЛК: " + snapshot["observed_at"]
                + "\nРучной снимок. Расходы и лимиты сотрудников сохраняются.")}})
        await authorize_source()
        fresh = await self._load(request)
        await authorize_source()
        if approved is not True:
            return self._result(fresh, outcome="cancelled", status="Ручной снимок не сохранён.")
        selected(fresh)
        require(fresh.configuration() == data.configuration(), "stale_configuration")
        # Reuse the protected native Functions configuration. It has no CAS;
        # re-read/preserve unrelated fields and verify the acknowledged write.
        current = await Functions.get_function_valves_by_id("employee_budget_cost")
        await authorize_source()
        require(current == fresh.config, "stale_configuration")
        snapshots = copy.deepcopy(current.get("provider_balance_snapshots", {}))
        require(type(snapshots) is dict, "invalid_configuration")
        snapshots[plan["account_id"]] = snapshot
        updated = {**copy.deepcopy(current), "provider_balance_snapshots": snapshots}
        saved = await Functions.update_function_valves_by_id("employee_budget_cost", updated)
        require(saved is not None, "balance_write_unconfirmed")
        actual = await Functions.get_function_valves_by_id("employee_budget_cost")
        await authorize_source()
        require(actual == updated, "balance_write_unconfirmed")
        result = await self._load(request)
        await authorize_source()
        return self._result(result, status="Ручной снимок баланса сохранён.")

    async def _apply_setup(self, kind, text, user, chat_id, message, parent_id,
                           request, actor, metadata, event_call):
        from open_webui.models.functions import Functions

        async def authorize_source():
            current_user, current_chat, current_message = await context(request, actor, metadata)
            require((current_user.id, current_chat, current_message["id"]) == (user.id, chat_id, message["id"])
                    and await stored_plan(current_chat, current_message, current_user) == (parent_id, text), "stale_source")

        await authorize_source()
        data = await self._load(request)
        await authorize_source()
        template = data.config.get("default_budget_template")
        if kind == "employee_budget_template":
            proposed = policy.parse_template_plan(text, template, data.labels)
            description = ("Шаблон для новых сотрудников. Существующие бюджеты не изменятся.\n\n"
                           + "Было: " + json.dumps(template, ensure_ascii=False, sort_keys=True)
                           + "\n\nСтанет: " + json.dumps(proposed, ensure_ascii=False, sort_keys=True))
            changes = ()
        elif kind == "employee_budget_prepare":
            changes = policy.parse_preparation(text)
            require(all(change.user_id in data.states for change in changes), "employee_not_ready")
            assignments = {change.user_id: policy.prepare_assignments(change, data.states[change.user_id])
                           for change in changes}
            lines = ["Подготовить недостающие назначения разрешённых моделей:"]
            for change in changes:
                lines.append(policy.plain_label(data.identities[change.user_id]["name"]) + " (" + change.user_id + ")")
                lines.extend(policy.plain_label(data.labels[model]) for model in assignments[change.user_id])
            description = "\n\n".join(lines)
        else:
            changes = policy.parse_initialization(text)
            require(all(change.user_id in data.identities for change in changes), "unknown_employee")
            lines = ["Создание новых месячных бюджетов и назначений разрешённых моделей.",
                     "Период: календарный месяц (1mo), по часовому поясу и времени сброса владельца учёта."]
            initial_models = {}
            for change in changes:
                models = policy.prepare_initialization(change, data.inspections[change.user_id],
                    data.identities[change.user_id], template, data.labels)
                initial_models[change.user_id] = models
                lines.append(policy.plain_label(data.identities[change.user_id]["name"]) + " (" + change.user_id + "): нет бюджета → "
                             + policy.money(change.budget_usd) + " USD")
                lines.append("Создать: 1 личный бюджет и " + str(len(models)) + " назначений моделей.")
                lines.extend(policy.plain_label(data.labels[model]) for model in models)
            description = "\n\n".join(lines)
        # Native confirmation is rendered as Markdown; escape all public labels.
        description = policy.markdown_text(description)
        require(callable(event_call), "confirmation_unavailable")
        titles = {"employee_budget_template": "Шаблон бюджета",
                  "employee_budget_initialize": "Создание бюджетов сотрудников",
                  "employee_budget_prepare": "Подготовка доступа к моделям"}
        approved = await event_call({"type": "confirmation", "data": {
            "title": titles[kind], "message": description}})
        outcome, status = "success", "Изменения применены. Показано текущее состояние."
        try:
            await authorize_source()
            fresh = await self._load(request)
            await authorize_source()
            if approved is not True:
                return self._result(fresh, outcome="cancelled", status="Изменения отменены. Показано текущее состояние.")
            require(fresh.configuration() == data.configuration(), "stale_configuration")

            async def before_write():
                await authorize_source()
                current = await self._load(request, include_overview=False)
                await authorize_source()
                require(current.configuration() == data.configuration(), "stale_configuration")
                return current

            if kind == "employee_budget_template":
                await before_write()
                # Native Valves is a full replacement, without CAS. Re-read and
                # preserve all existing fields; no multi-owner atomicity claimed.
                config = await Functions.get_function_valves_by_id("employee_budget_cost")
                await authorize_source()
                require(isinstance(config, dict) and config == fresh.config, "stale_configuration")
                config = {**copy.deepcopy(config), "default_budget_template": proposed}
                updated = await Functions.update_function_valves_by_id("employee_budget_cost", config)
                require(updated is not None, "template_write_unconfirmed")
                actual = await Functions.get_function_valves_by_id("employee_budget_cost")
                await authorize_source()
                require(actual == config, "template_write_unconfirmed")
            elif kind == "employee_budget_prepare":
                for change in changes:
                    expected = fresh.states[change.user_id]
                    models = policy.prepare_assignments(change, expected)
                    require(models == assignments[change.user_id], "stale_confirmation")
                    for model in models:
                        original = expected
                        def without_target(state):
                            return replace(state, models=tuple(entry for entry in state.models if entry.model != model))

                        async def authorize_assignment():
                            current = await before_write()
                            require(change.user_id in current.states, "employee_not_ready")
                            observed = current.states[change.user_id]
                            require(policy.revision(without_target(observed)) ==
                                    policy.revision(without_target(original)), "stale_snapshot")
                            previous = next(entry for entry in original.models if entry.model == model)
                            latest = next((entry for entry in observed.models if entry.model == model), None)
                            require(latest is not None and (replace(latest, spend=previous.spend) == previous or
                                    (previous.pending and latest.code == "missing_native_model")),
                                    "stale_snapshot")

                        created = await fresh.client.create_model_assignment(change.user_id, model, fresh.secrets[model],
                                                                             before_write=authorize_assignment)
                        expected = await fresh.client.read_employee(change.user_id,
                                                                   fresh.identities[change.user_id]["models"])
                        native_models = original.native_models
                        if native_models and model not in native_models:
                            native_models = tuple(sorted((*native_models, model)))
                        require(policy.revision(without_target(expected)) ==
                                policy.revision(replace(without_target(original), native_models=native_models))
                                and any(entry.model == model and entry.ready
                                        and replace(entry, spend=created.spend) == created for entry in expected.models),
                                "assignment_creation_unconfirmed")
            else:
                for change in changes:
                    models = policy.prepare_initialization(change, fresh.inspections[change.user_id],
                        fresh.identities[change.user_id], template, fresh.labels)
                    require(models == initial_models[change.user_id], "stale_confirmation")
                    secrets = {fresh.secrets[model] for model in models}
                    require(len(secrets) <= 1, "ambiguous_gateway_secret")
                    await fresh.client.initialize_employee(change.user_id, models, change.budget_usd,
                        next(iter(secrets), ""), before_write=before_write)
        except Exception as error:
            code = error.code if isinstance(error, BudgetAdminError) else "operation_failed"
            code = code if isinstance(code, str) and re.fullmatch(r"[a-z0-9_]{1,64}", code) else "operation_failed"
            outcome = "partial_or_failed"
            status = "Изменения не завершены; часть могла сохраниться. Показано текущее состояние. Код: " + code
        await authorize_source()
        data = await self._load(request)
        await authorize_source()
        return self._result(data, outcome=outcome, status=status)
