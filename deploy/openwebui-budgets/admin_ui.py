"""Prepared budget editor. Native prompt transport carries proposals, never authority."""

from html import escape
import json


_EXPENSE_FIELDS = ("expense_status", "known_subtotal_usd", "expense_as_of",
                   "expense_window_start", "expense_window_end_exclusive")


def _text(value, missing="нет данных"):
    return escape(missing if value is None else str(value), quote=True)


def _script_json(value):
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":"))
            .replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def _expense_markup(value):
    """Render caller-qualified status/strings; never classify or total ledger rows."""
    state = value.get("expense_status")
    if state is None:
        return None
    label = "Расход неизвестен." if state == "unknown" else "Полнота данных о расходе не подтверждена."
    parts = [f'<span role="status"><strong>{label}</strong></span>']
    if state == "unknown":
        parts.append('<small>В истории есть запросы без данных о расходе.</small>')
    parts.append(f'<small>По данным учёта: {_text(value.get("spend_usd"))} USD. '
                 'Эта сумма не подтверждает итоговый расход.</small>')
    if value.get("known_subtotal_usd") is not None:
        parts.append(f'<small>Подтверждённая часть расхода: {_text(value["known_subtotal_usd"])} USD. '
                     'Итог не подтверждён.</small>')
    if value.get("expense_as_of") is not None:
        parts.append(f'<small>Наблюдение на: {_text(value["expense_as_of"])}.</small>')
    start, end = value.get("expense_window_start"), value.get("expense_window_end_exclusive")
    if start is not None or end is not None:
        parts.append(f'<small>Диапазон наблюдения: с {_text(start)} (включительно) до {_text(end)} (не включается).</small>')
    return ''.join(parts)


def _bootstrap_panels(template, pending):
    """Project only server-provided public suggestions; drafts never create authority."""
    panels, data = [], {}
    if template is not None:
        public = {key: template.get(key) for key in ("revision", "budget_usd", "budget_duration")}
        data["template"] = public
        panels.append('<aside aria-labelledby="template-heading"><h2 id="template-heading">Шаблон для новых сотрудников</h2>'
            '<p>Период: календарный месяц. Сохранение шаблона не меняет существующие бюджеты '
            'и не создаёт новые автоматически.</p>'
            f'<p>Текущий бюджет шаблона: {_text(public["budget_usd"], "не установлен")} USD.</p>'
            '<form id="template-editor"><label for="template-budget">Новый бюджет шаблона, USD</label> '
            f'<input id="template-budget" inputmode="decimal" maxlength="128" value="{_text(public["budget_usd"], "")}" '
            'placeholder="не установлен"> '
            '<button type="button" id="save-template">Сохранить шаблон</button> '
            '<button type="button" id="reset-template" disabled>Сбросить</button>'
            '<button type="button" id="retry-template" hidden>Повторить после отмены</button></form>'
            '<p id="template-feedback" role="alert" aria-live="polite"></p>'
            '<pre id="template-preview" aria-label="Шаблон: было → станет" aria-live="polite"></pre></aside>')
    if pending is not None:
        public = [{key: row.get(key) for key in ("user_id", "name", "email", "revision", "state", "code",
                   "suggested_budget_usd")} | {"models": [
            {key: model.get(key) for key in ("id", "label")} for model in row["models"]]}
            for row in pending]
        data["pending"] = public
        employees = []
        for index, row in enumerate(public):
            heading = (f'<article data-pending-index="{index}"><h3>{_text(row["name"])}</h3>'
                       f'<p>{_text(row["email"])} · ID: {_text(row["user_id"])}</p>')
            if row["state"] != "absent":
                message = ('Назначение бюджета неполное.' if row["state"] == "incomplete"
                           else 'Обнаружен конфликт назначения бюджета.')
                employees.append(heading + f'<p>{message} Создание недоступно; требуется проверка.</p>'
                                 f'<small>Код: {_text(row["code"])}</small></article>')
                continue
            models = ', '.join(_text(model["label"]) for model in row["models"])
            employees.append(heading + f'<label><input type="checkbox" data-initialize="{index}"> Создать бюджет</label>'
                '<p>Бюджет не создан. Расход: нет данных. Значения ниже — предложение; '
                'проверьте их и явно выберите сотрудника.</p>'
                f'<label for="pending-budget-{index}">Начальный личный бюджет, USD</label> '
                f'<input id="pending-budget-{index}" data-pending-budget inputmode="decimal" maxlength="128" '
                f'value="{_text(row["suggested_budget_usd"], "")}" placeholder="не установлен">'
                f'<small>Разрешённые модели: {models or "нет"}.</small></article>')
        panels.append('<aside aria-labelledby="pending-heading"><h2 id="pending-heading">Неподготовленные бюджеты</h2>'
            '<p>Создание выполняется отдельно от сохранения шаблона. В запрос попадут только отмеченные сотрудники.</p>'
            '<form id="pending-editor">' + (''.join(employees) if public else '<p>Неподготовленных бюджетов нет.</p>')
            + '<button type="button" id="initialize-budgets"'
            + ('' if any(row["state"] == "absent" for row in public) else ' disabled')
            + '>Создать выбранные бюджеты</button> '
            '<button type="button" id="reset-pending" disabled>Сбросить</button>'
            '<button type="button" id="retry-pending" hidden>Повторить после отмены</button></form><p id="pending-feedback" role="alert" aria-live="polite"></p>'
            '<pre id="pending-preview" aria-label="Создание: было → станет" aria-live="polite"></pre></aside>')
    return ''.join(panels), data


def _money(value, missing="нет данных", *, exact=False):
    # Exact public strings; browser formatting changes representation only.
    amount = f'<span data-money="{_text(value, "")}" title="{_text(value, missing)} USD">{_text(value, missing)}</span>'
    if exact and value is not None:
        return (f'<details class="money-detail"><summary>{amount}</summary>'
                f'<small>Точно: {_text(value)} USD</small></details>')
    return amount


def _spend_cell(row):
    if row.get("expense_status") == "unknown":
        return '<strong class="unknown" title="Итоговый расход неизвестен">Неизвестен</strong><small>учтено</small>' + _money(row.get("spend_usd"), exact=True)
    if row.get("expense_status") is not None:
        return '<small class="unknown">Неполные данные</small>' + _money(row.get("spend_usd"), exact=True)
    return _money(row.get("spend_usd"), exact=True)


def _overview_markup(overview, catalog, new_models):
    """Represent supplied prices and account observations without deriving state."""
    overview = overview or {}
    prices = {row["id"]: row for row in overview.get("prices", [])}
    catalog = catalog | {key: row.get("label", key) for key, row in prices.items() if key not in catalog}
    legend = []
    for key, label in catalog.items():
        price = prices.get(key, {})
        source = {"remote": "Каталог LiteLLM", "local": "Встроенный каталог LiteLLM"}.get(price.get("source"), "Нет данных")
        badge = '<b class="new-model">новая</b>' if key in new_models else ''
        changed = '<b class="price-changed">цена изменена</b>' if price.get("changed") is True else ''
        legend.append(f'<details class="legend-price"><summary><i data-color-model="{_text(key)}"></i>'
            f'{_text(label)} {badge} · {_money(price.get("input_per_million"))} / '
            f'{_money(price.get("output_per_million"))} {changed}</summary>'
            f'<small>Вход: {_text(price.get("input_per_million"))} · '
            f'Выход: {_text(price.get("output_per_million"))} · '
            f'Кэш: {_text(price.get("cache_per_million"))} · '
            f'Источник: {source} · На: <time data-date>{_text(price.get("as_of"))}</time></small></details>')
    accounts = [f'<p class="account-refusal" role="status">{_text(account.get("label"))}: '
        '<strong>Финансовый отказ</strong> · Наблюдение: '
        f'<time data-date>{_text(account.get("event_at"))}</time>. '
        'Событие запроса, не текущий баланс.</p>'
        for account in overview.get("accounts", []) if account.get("status") == "financial_refusal"]
    if overview.get("complete") is False:
        accounts.append('<p class="account-refusal" role="status">Не удалось полностью проверить '
                        'финансовые отказы провайдеров. Обновите данные.</p>')
    return ''.join(legend), ''.join(accounts)


def _save_results_markup(results):
    if not results:
        return ''
    labels = {
        "matched": "Подтверждено",
        "unchanged": "Остался прежний лимит",
        "different": "Другой фактический лимит",
        "unavailable": "Не удалось проверить",
    }
    items = []
    for result in results:
        state = result["status"]
        actual = "нет данных" if state == "unavailable" else _text(result["actual_usd"], "не установлен")
        items.append(f'<li data-save-status="{_text(state)}"><strong>{_text(result["name"])}</strong> · '
            f'{labels[state]}<small>Было: {_text(result["before_usd"], "не установлен")} · '
            f'Запрошено: {_text(result["requested_usd"], "не установлен")} · Фактически: {actual}</small></li>')
    return ('<section class="save-results" aria-label="Проверка результата изменений"><strong>Результат изменений, USD</strong>'
            '<ul>' + ''.join(items) + '</ul></section>')


def render_editor(rows: list[dict], *, as_of: str, status: str = "",
                  template: dict | None = None, pending: list[dict] | None = None,
                  service: dict | None = None, overview: dict | None = None,
                  save_results: list[dict] | None = None) -> str:
    # Caller retains policy, ledger qualification and revision ownership.
    public = [{key: row.get(key) for key in ("user_id", "name", "email", "revision",
               "budget_usd", "spend_usd", "remaining_usd", "ready", "needs_preparation")}
        | {"groups": row.get("groups", [])}
        | {key: row[key] for key in _EXPENSE_FIELDS if key in row} | {"models": [
        {key: model.get(key) for key in ("id", "label", "spend_usd", "allowed", "ready", "blocked", "code")}
        | {key: model[key] for key in ("new", "pending", "period_known") if key in model}
        | {key: model[key] for key in _EXPENSE_FIELDS if key in model}
        for model in row["models"]]} for row in rows]
    employee_rows, catalog, new_models = [], {}, set()
    for index, row in enumerate(public):
        models = []
        for model in row["models"]:
            catalog.setdefault(model["id"], model["label"])
            if model.get("new") is True or model.get("pending") is True:
                new_models.add(model["id"])
            if model["allowed"] is False:
                model_status = '<small data-model-status>Доступ отозван</small>'
            elif model["blocked"] is True:
                model_status = '<small data-model-status class="blocked">Заблокирована</small>'
            elif model["ready"] is True:
                model_status = '<small data-model-status>Доступ готов</small>'
            else:
                reason = {
                    "missing_assignment": "Требуется назначение",
                    "missing_native_model": "Требуется подготовка доступа",
                    "legacy_model_cap": "Требуется переход на общий бюджет",
                    "missing_user_cap": "Требуется общий лимит",
                    "assignment_blocked": "Статус назначения требует проверки",
                }.get(model["code"], "Доступ не подготовлен")
                model_status = f'<small data-model-status class="blocked">{reason}</small>'
            if model.get("period_known") is False and not model.get("pending"):
                model_status += '<small class="unknown">Период расхода неизвестен</small>'
            models.append(f'<li class="model-history"><span><i data-color-model="{_text(model["id"])}"></i>'
                f'{_text(model["label"])}</span><div>{_spend_cell(model)}</div>'
                + model_status + (_expense_markup(model) or '') + '</li>')
        readiness = []
        allowed = [model for model in row["models"] if model["allowed"] is True]
        if row["budget_usd"] is None:
            readiness.append('Лимит не установлен')
        if not allowed:
            readiness.append('Нет разрешённых моделей')
        if any(model["blocked"] is True for model in allowed):
            readiness.append('Есть блокировки')
        if any(model["code"] == "missing_assignment" for model in allowed):
            readiness.append('Не все назначения готовы')
        if row["needs_preparation"]:
            readiness.append('Требуется подготовка')
        elif allowed and not row["ready"] and not readiness:
            readiness.append('Доступ не готов')
        readiness_html = (f'<small class="blocked" data-readiness>{" · ".join(readiness)}</small>'
                          if readiness else '')
        employee_rows.append(f'<tr data-employee-id="{_text(row["user_id"])}" data-index="{index}">'
            f'<th scope="row"><details class="employee-info"><summary>{_text(row["name"])}</summary>'
            f'<small>{_text(row["email"])}</small><small>{_text(", ".join(group["name"] for group in row["groups"]), "Без группы")}</small>'
            + (_expense_markup(row) or '')
            + '<ul class="model-list">' + ''.join(models) + '</ul>'
            + ('' if models else '<small>Нет данных по моделям.</small>') + '</details>'
            + readiness_html +
            '<span data-draft-label></span></th>'
            f'<td><label class="sr-only" for="budget-{index}">Личный бюджет для {_text(row["name"])}, USD</label>'
            f'<input id="budget-{index}" data-field="budget_usd" inputmode="decimal" maxlength="128" '
            f'value="{_text(row["budget_usd"], "")}" placeholder="не установлен"></td>'
            f'<td>{_spend_cell(row)}</td><td title="Остаток по зарегистрированным расходам; итог и доступность запроса не гарантированы">{_money(row["remaining_usd"], exact=True)}'
            '<small class="blocked" data-exhausted hidden>Исчерпан</small></td></tr>')
    groups = {group["id"]: group["name"] for row in public for group in row["groups"]}
    options = ''.join(f'<option value="{_text(key)}">{_text(name)}</option>'
                      for key, name in sorted(groups.items(), key=lambda pair: (pair[1].casefold(), pair[0])))
    legend, account_notice = _overview_markup(overview, catalog, new_models)
    bootstrap_html, bootstrap = _bootstrap_panels(template, pending)
    if bootstrap_html:
        bootstrap_html = '<details class="optional"><summary>Новые сотрудники и шаблон</summary>' + bootstrap_html + '</details>'
    service_html = ''
    if service is not None:
        service_html = ('<details class="optional"><summary>Служебные расходы</summary><aside data-service-budget="v1">'
            f'<p>{_text(service.get("label"))}. Этот расход не уменьшает личные бюджеты сотрудников.</p>'
            f'<p>Бюджет: <span data-service-cap>{_money(service.get("budget_usd"), "не установлен")}</span> USD · '
            f'Расход: <span data-service-spend>{_money(service.get("spend_usd"))}</span> USD · '
            f'Остаток: <span data-service-remaining>{_money(service.get("remaining_usd"))}</span> USD</p>'
            f'<p>Следующее обновление бюджета: <time data-date>{_text(service.get("budget_reset_at"))}</time>.</p></aside></details>')
    program = _PROGRAM
    if bootstrap:
        program = program.replace('const height=()=>', _BOOTSTRAP_PROGRAM + '\nconst height=()=>', 1)
    return ('''<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Бюджеты сотрудников</title>
<style>
*{box-sizing:border-box}body{font:13px system-ui;margin:12px;color:#263445;background:white;overflow-wrap:anywhere}h1{font-size:20px;margin:0}p{line-height:1.4;margin:6px 0}small{display:block;font-size:11px;font-weight:400;color:#637084;line-height:1.4}button,input,select{font:inherit;color:inherit}button{cursor:pointer;padding:6px 10px;border:1px solid #c7d1df;border-radius:5px;background:white}button:disabled{cursor:default;opacity:.45}.primary{background:#245dc1;color:white;border-color:#245dc1}input:not([type=checkbox]),select{padding:5px 6px;border:1px solid #c0ccdb;border-radius:4px;background:white;max-width:100%;min-width:0}input[data-field]{width:110px}input[type=checkbox]{margin:0 4px 0 0}header{display:flex;gap:12px;align-items:center;justify-content:space-between;margin-bottom:9px}
.tariffs{padding:6px 8px;background:#f2f5f9;border:1px solid #d8e0eb;border-radius:6px;margin-bottom:8px}.legend{display:flex;flex-wrap:wrap;align-items:start;gap:2px 12px;font-size:11px;font-weight:400;margin-top:2px}.legend-price{flex:0 1 auto;min-width:0}.legend-price>summary{line-height:1.5}.legend-price i,.model-history i{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:4px}.legend-price>small{padding:5px 0;max-width:380px}.new-model,.price-changed{font-size:10px;font-weight:500;color:#53677f}.account-refusal{padding:8px 10px;border:1px solid #e6c4b8;border-radius:5px;color:#a33d20;margin-bottom:8px}
.table-scroll{max-height:520px;overflow:auto;border:1px solid #d8e0eb;border-radius:6px}table{border-collapse:separate;border-spacing:0;table-layout:fixed;width:100%}th,td{text-align:left;padding:5px 10px;vertical-align:top;border-bottom:1px solid #e3e8ef}thead{position:sticky;top:0;z-index:5}thead th{background:#f2f5f9;font-size:12px;border-bottom:1px solid #bdcadb}thead th:nth-child(1){width:40%}thead th:nth-child(2){width:20%}thead th:nth-child(3){width:20%}thead th:nth-child(4){width:20%}th[scope=row]{font-weight:500}tbody th,tbody td:not(:nth-child(2)){padding-top:9px;padding-bottom:9px}.header-controls{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:6px}.header-controls input{width:180px}.header-controls select{max-width:170px}.sort-button{padding:0;border:0;background:none;font-size:12px;font-weight:600;text-align:left}.sort-button[aria-pressed=true]{color:#215cb9}
.blocked,.unknown{color:#a33d20}summary{cursor:pointer}.employee-info>summary{list-style:none}.employee-info>summary:after{content:' \\24d8';color:#71839a;font-size:10px}.employee-info>summary::-webkit-details-marker,.money-detail>summary::-webkit-details-marker{display:none}.money-detail>summary{list-style:none;width:fit-content;max-width:100%;text-decoration:underline dotted;text-underline-offset:3px}.money-detail>small{margin-top:4px}.model-list{list-style:none;margin:4px 0 0;padding:0}.model-history{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,auto);gap:2px 6px;padding:5px 0;border-bottom:1px solid #e3e8ef}.model-history:last-child{border:0}.model-history>small,.model-history>[role=status]{grid-column:1/-1}
.actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:8px}.actions label{font-size:12px;margin-right:auto}#changed-count{font-size:12px}[data-draft-label]{display:block;font-size:10px;color:#245dc1}tr[data-changed=true]{background:#f2f7ff}[hidden]{display:none!important}.optional{margin-top:10px;border-top:1px solid #e0e6ee;padding-top:8px}.optional>summary{font-size:12px;color:#53677f}#plan-review{margin-top:8px;font-size:12px;color:#43648d}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f6fa;padding:9px;font-size:11px;border-radius:4px}#feedback{color:#9b3b22;font-size:12px}#feedback:empty{display:none}.save-results{margin:8px 0;padding:8px;background:#f2f5f9;border-radius:6px}.save-results ul{margin:4px 0;padding-left:18px}.save-results li{margin-bottom:4px}[data-save-status]:not([data-save-status=matched]){color:#a33d20}:focus-visible{outline:2px solid #598beb;outline-offset:2px}.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0)}@media(max-width:600px){body{margin:8px}header{align-items:start;flex-wrap:wrap;gap:4px}.header-controls input{width:100%}.header-controls select{max-width:calc(50% - 3px)}.table-scroll{max-height:480px}thead th:nth-child(1){width:36%}thead th:nth-child(2){width:24%}th,td{padding-left:4px;padding-right:4px}input[data-field]{width:100%;font-size:16px;padding:5px 3px}.sort-button{font-size:11px}.model-history{display:block}.actions{gap:6px}.actions button{padding:6px 8px}}
</style></head><body>
<main data-budget-editor="v1"><header><h1>Бюджеты сотрудников</h1>'''
        + f'<small>USD · Месячные лимиты · <time data-date>{_text(as_of)}</time></small></header>'
        + (f'<p>{_text(status)}</p>' if status else '')
        + _save_results_markup(save_results)
        + '<section class="tariffs" aria-label="Тарифы моделей"><small>USD / 1M токенов · вход / выход</small><div class="legend">' + legend + '</div></section>'
        + account_notice
        + '<form id="editor"><div class="header-controls"><input id="search" type="search" aria-label="Поиск по имени или email" title="Имя или email" placeholder="Поиск">'
          '<select id="group" aria-label="Группа" title="Все группы"><option value="">Все группы</option>'
          + options + '<option value="__ungrouped__">Без группы</option></select>'
          '<select id="remaining-filter" aria-label="Фильтр остатка по учёту"><option value="all">Любой остаток</option>'
          '<option value="low">Мало: до 10%</option><option value="exhausted">Исчерпан: ≤ 0</option></select></div>'
          '<div class="table-scroll"><table id="employee-table"><caption class="sr-only">Личные бюджеты и зарегистрированные расходы, USD</caption>'
          '<thead><tr><th scope="col"><button type="button" class="sort-button" data-sort="name" aria-pressed="true">Сотрудник ↑</button></th>'
          '<th scope="col" title="Общий личный лимит в USD">Лимит</th>'
          '<th scope="col" title="Зарегистрированный расход. Данные могут быть неполными и появляться с задержкой.">'
          '<button type="button" class="sort-button" data-sort="spend" aria-pressed="false">Расход ↓</button></th>'
          '<th scope="col" title="Остаток по зарегистрированным расходам. Итог и доступность запроса не гарантированы.">'
          '<button type="button" class="sort-button" data-sort="remaining" aria-pressed="false">Остаток ↑</button></th></tr></thead><tbody id="employee-rows">'
        + ''.join(employee_rows) + '</tbody></table></div>'
        + '<p id="empty-result"' + (' hidden' if public else '') + '>Сотрудники для этого представления не найдены. Измените фильтры.</p>'
          '<details id="plan-review" open hidden><summary>Посмотреть изменения</summary><pre id="preview" aria-label="Было → станет" aria-live="polite"></pre></details>'
          '<div class="actions"><label><input id="only-changed" type="checkbox"> Только изменённые</label>'
          '<strong id="changed-count" aria-live="polite">Изменено: 0</strong>'
          '<button type="button" id="reset-drafts" disabled>Сбросить правки</button>'
          '<button type="button" id="apply" class="primary" disabled>Применить изменения</button>'
          '<button type="button" id="retry-apply" hidden>Повторить после отмены</button>'
          '<button type="button" id="refresh">Обновить данные</button>'
          '<button type="button" id="prepare-access" title="Подготовить недостающие разрешённые назначения всех сотрудников этой таблицы"'
        + ('' if any(row["needs_preparation"] for row in public) else ' hidden')
        + f'>Подготовить доступ ({sum(bool(row["needs_preparation"]) for row in public)})</button>'
          '<button type="button" id="retry-prepare" hidden>Повторить подготовку после отмены</button>'
          '</div></form>'
          '<p id="feedback" role="alert" aria-live="polite"></p>'
        + bootstrap_html + service_html + '</main>'
        + '<script id="budget-data" type="application/json">' + _script_json(public) + '</script>'
        + ('<script id="budget-bootstrap-data" type="application/json">' + _script_json(bootstrap) + '</script>' if bootstrap else '')
        + program + '</body></html>')


_PROGRAM = r'''<script>(()=>{
"use strict";
const rows=JSON.parse(document.getElementById('budget-data').textContent);
const form=document.getElementById('editor'), apply=document.getElementById('apply');
const feedback=document.getElementById('feedback'), preview=document.getElementById('preview');
const original=value=>value===null?'':String(value);
const decimal=value=>value.length<=128&&/^(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$/.test(value);
const canonical=value=>value.replace(',','.');
const scaled=value=>{const [whole,fraction='']=value.split('.');return {n:BigInt(whole+fraction),scale:fraction.length};};
const signed=value=>{
 if(value===null||value===undefined||!/^\-?(?:\d+(?:\.\d+)?|\.\d+)$/.test(String(value)))return null;
 const text=String(value),negative=text.startsWith('-'),x=scaled((negative?text.slice(1):text).replace(/^\./,'0.'));
 return {n:negative?-x.n:x.n,scale:x.scale};
};
const compare=(a,b)=>{const scale=Math.max(a.scale,b.scale),x=a.n*10n**BigInt(scale-a.scale),y=b.n*10n**BigInt(scale-b.scale);return x<y?-1:x>y?1:0;};
const sameBudget=(value,before)=>{
 const text=canonical(value);
 return text===before||decimal(text)&&decimal(before)&&compare(scaled(text),scaled(before))===0;
};
const draftDirty=input=>input.type==='checkbox'?input.checked:!sameBudget(input.value,input.defaultValue);
const restore=form=>form.querySelectorAll('input').forEach(input=>{
 if(input.type==='checkbox')input.checked=input.defaultChecked;
 else input.value=input.defaultValue;
});
const send=text=>parent.postMessage({type:'input:prompt:submit',text},'*');
const numberFormat=new Intl.NumberFormat('ru-RU',{minimumFractionDigits:2,maximumFractionDigits:2});
const tariffFormat=new Intl.NumberFormat('ru-RU',{maximumFractionDigits:8});
const money=(value,tariff)=>{
 if(value===null||value===undefined||value==='')return 'нет данных';
 const text=String(value), amount=signed(text);
 if(amount===null)return text;
 if(amount.n===0n)return tariff?'0':'0,00';
 const negative=amount.n<0n, absolute={n:negative?-amount.n:amount.n,scale:amount.scale}, limit=tariff?'0.00000001':'0.01';
 if(compare(absolute,scaled(limit))<0)return negative?'−(<'+limit.replace('.',',')+')':'<'+limit.replace('.',',');
 return (negative?'−':'')+(tariff?tariffFormat:numberFormat).format(negative?text.slice(1):text);
};
document.querySelectorAll('[data-money]').forEach(el=>{
 if(el.dataset.money!=='')el.textContent=money(el.dataset.money,Boolean(el.closest('.legend-price')));
});
document.querySelectorAll('time[data-date]').forEach(el=>{const date=new Date(el.textContent);if(!Number.isNaN(date.valueOf())){el.title=el.textContent;el.textContent=new Intl.DateTimeFormat('ru-RU',{dateStyle:'medium',timeStyle:'short'}).format(date);}});
const colors=['#336da8','#6d55a1','#178072','#ad6c26','#a34c70','#687d32','#357f94','#9d432f','#677084'];
const colorIds=[...new Set([...document.querySelectorAll('[data-color-model]')].map(el=>el.dataset.colorModel))].sort();
document.querySelectorAll('[data-color-model]').forEach(el=>{el.style.backgroundColor=colors[colorIds.indexOf(el.dataset.colorModel)%colors.length];});
const entries=rows.map((row,index)=>({row,index,el:form.querySelector('[data-index="'+index+'"]')}));
entries.forEach(entry=>{
 const remaining=signed(entry.row.remaining_usd);
 entry.el.querySelector('[data-exhausted]').hidden=remaining===null||remaining.n>0n;
});
const budgetOf=entry=>entry.el.querySelector('[data-field="budget_usd"]').value;
const changed=entry=>!sameBudget(budgetOf(entry),original(entry.row.budget_usd));
const reset=document.getElementById('reset-drafts');
const retryApply=document.getElementById('retry-apply');
const offerRetry=(button,retry)=>{
 button.disabled=true;retry.hidden=false;
};
const retryAfterCancel=(button,retry)=>{
 retry.hidden=true;button.disabled=false;button.click();
};
let prepared=null;
let sortBy='name';
const clearPreview=()=>{prepared=null;preview.textContent='';document.getElementById('plan-review').hidden=true;feedback.textContent='';feedback.dataset.state='';};
const filters=()=>{
 const query=document.getElementById('search').value.trim().toLocaleLowerCase('ru');
 const group=document.getElementById('group').value, kind=document.getElementById('remaining-filter').value;
 document.getElementById('group').title=document.getElementById('group').selectedOptions[0].textContent;
 const only=document.getElementById('only-changed').checked;
 let count=0;
 entries.forEach(entry=>{
  const row=entry.row, remaining=signed(row.remaining_usd), budget=signed(row.budget_usd);
  const match=(!query||[row.name,row.email].some(v=>String(v||'').toLocaleLowerCase('ru').includes(query)))&&(!group||(group==='__ungrouped__'?row.groups.length===0:row.groups.some(item=>item.id===group)))&&(!only||changed(entry))&&
   (kind==='all'||remaining!==null&&(kind==='exhausted'?remaining.n<=0n:remaining.n>0n&&budget!==null&&budget.n>0n&&compare({n:remaining.n*10n,scale:remaining.scale},budget)<=0));
  entry.el.hidden=!match;if(match)count++;
 });
 const order=sortBy;
 const sorted=[...entries].sort((a,b)=>{
  if(order==='name')return String(a.row.name||'').localeCompare(String(b.row.name||''),'ru')||a.index-b.index;
  const key=order==='spend'?'spend_usd':'remaining_usd';
  const amount=entry=>signed(entry.row[key]);
  const x=amount(a),y=amount(b);if(x===null)return y===null?a.index-b.index:1;
  if(y===null)return -1;return (order==='spend'?compare(y,x):compare(x,y))||a.index-b.index;
 });
 const body=document.getElementById('employee-rows');sorted.forEach((entry,index)=>{if(body.children[index]!==entry.el)body.insertBefore(entry.el,body.children[index]||null);});
 document.getElementById('empty-result').hidden=count!==0;
 const dirty=entries.filter(changed), hidden=dirty.filter(entry=>entry.el.hidden).length;
 document.getElementById('changed-count').textContent='Изменено: '+dirty.length+(hidden?' · скрыто: '+hidden:'');
 prepare();
};
const updateRow=entry=>{
 entry.el.dataset.changed=String(changed(entry));entry.el.querySelector('[data-draft-label]').textContent=changed(entry)?'Изменён':'';
};
const update=()=>{entries.forEach(updateRow);const count=entries.filter(changed).length;reset.disabled=count===0;apply.disabled=count===0||!retryApply.hidden;filters();};
form.addEventListener('submit',event=>event.preventDefault());
form.addEventListener('input',event=>{
 if(!event.target.matches('[data-field="budget_usd"]'))return;
 clearPreview();update();
});
['search','group','remaining-filter','only-changed'].forEach(id=>document.getElementById(id).addEventListener('input',filters));
document.querySelectorAll('[data-sort]').forEach(button=>button.addEventListener('click',()=>{sortBy=button.dataset.sort;document.querySelectorAll('[data-sort]').forEach(item=>item.setAttribute('aria-pressed',String(item===button)));filters();}));
reset.addEventListener('click',()=>{entries.forEach(entry=>{entry.el.querySelector('[data-field="budget_usd"]').value=original(entry.row.budget_usd);});retryApply.hidden=true;clearPreview();update();});
const prepare=()=>{
 prepared=null;preview.textContent='';document.getElementById('plan-review').hidden=true;
 const changes=[],lines=[];
 try{
  entries.forEach(entry=>{
   if(!changed(entry))return;const row=entry.row,budget=canonical(budgetOf(entry));
   if(!decimal(budget))throw new Error(String(row.name||'Сотрудник')+': укажите бюджет десятичной строкой без пробелов, с точкой или запятой.');
   changes.push({user_id:row.user_id,expected_revision:row.revision,budget_usd:budget});
   lines.push(String(row.name||row.email||'Сотрудник')+': бюджет '+(row.budget_usd===null?'не установлен':row.budget_usd)+' → '+budget+' USD');
  });
  if(!changes.length)return;
  const hidden=entries.filter(entry=>changed(entry)&&entry.el.hidden).length;
  prepared={schema:2,type:'employee_budget_plan',changes};preview.textContent='Изменений: '+changes.length+' · скрыто фильтрами: '+hidden+'\n\n'+lines.join('\n');
  document.getElementById('plan-review').hidden=false;
 }catch(error){preview.textContent=error.message;document.getElementById('plan-review').hidden=false;}
};
apply.addEventListener('click',()=>{
 if(apply.disabled)return;prepare();
 if(!prepared){feedback.textContent=preview.textContent||'Нет изменений для отправки.';return;}
 apply.disabled=true;feedback.dataset.state='';feedback.textContent='Передаём план на подтверждение…';
 try{send(JSON.stringify(prepared));offerRetry(apply,retryApply);feedback.textContent='План передан на штатное подтверждение отправки в чат. Бюджеты ещё не изменены. Дождитесь результата сервера. Если отменили подтверждение отправки, повторите план.';}
 catch(error){feedback.textContent='Не удалось передать план: '+error.message;apply.disabled=false;}
});
retryApply.addEventListener('click',()=>retryAfterCancel(apply,retryApply));
const refresh=()=>{send('Обнови управление бюджетами');feedback.textContent='Запрос обновления передан в чат. Дождитесь нового экрана.';};
const prepareAccess=document.getElementById('prepare-access');
const retryPrepare=document.getElementById('retry-prepare');
prepareAccess.addEventListener('click',()=>{
 if(prepareAccess.disabled)return;
 if(entries.some(changed)){feedback.textContent='Примените или сбросьте изменения сумм перед подготовкой доступа.';return;}
 const candidates=rows.filter(row=>row.needs_preparation===true);
 if(!candidates.length)return;
 const changes=candidates.map(row=>({user_id:row.user_id,expected_revision:row.revision}));
 preview.textContent='Подготовка доступных назначений для всех нуждающихся сотрудников этой таблицы:\n'+candidates.map(row=>row.name).join('\n');
 document.getElementById('plan-review').hidden=false;
 try{
  send(JSON.stringify({schema:2,type:'employee_budget_prepare',changes}));
  offerRetry(prepareAccess,retryPrepare);
  feedback.textContent='План подготовки передан на подтверждение. Дождитесь результата сервера. Если отменили подтверждение отправки, повторите план.';
 }catch(error){feedback.textContent='Не удалось передать план: '+error.message;}
});
retryPrepare.addEventListener('click',()=>retryAfterCancel(prepareAccess,retryPrepare));
document.getElementById('refresh').addEventListener('click',()=>{
 const extraDirty=[...document.querySelectorAll('#template-editor input,#pending-editor input')].some(draftDirty);
 if(entries.some(changed)||extraDirty){feedback.textContent='Есть несохранённые правки. Примените или сбросьте их перед обновлением.';return;}refresh();
});
update();
const height=()=>{
 const body=document.body,style=getComputedStyle(body);
 const pixels=Math.ceil(Math.max(body.scrollHeight,body.getBoundingClientRect().height)+(parseFloat(style.marginTop)||0)+(parseFloat(style.marginBottom)||0));
 parent.postMessage({type:'iframe:height',height:pixels},'*');
};
new ResizeObserver(height).observe(document.body);addEventListener('load',height);height();
})();</script>'''


_BOOTSTRAP_PROGRAM = r'''
const bootstrap=JSON.parse(document.getElementById('budget-bootstrap-data').textContent);
const validateDraft=budget=>{
 if(!decimal(budget))throw new Error('Укажите бюджет десятичной строкой без пробелов, с точкой или запятой.');
};
if(bootstrap.template){
 const current=bootstrap.template, editor=document.getElementById('template-editor');
 const button=document.getElementById('save-template'), feedback=document.getElementById('template-feedback');
 const preview=document.getElementById('template-preview');
 const input=document.getElementById('template-budget'), reset=document.getElementById('reset-template');
 const retry=document.getElementById('retry-template');
 const update=()=>{reset.disabled=!draftDirty(input);button.disabled=!retry.hidden;feedback.textContent='';preview.textContent='';};
 editor.addEventListener('input',update);
 reset.addEventListener('click',()=>{restore(editor);retry.hidden=true;update();});
 retry.addEventListener('click',()=>retryAfterCancel(button,retry));
 button.addEventListener('click',()=>{
  if(button.disabled)return;
  try{
   const budget=canonical(input.value);
   validateDraft(budget);
   if(sameBudget(budget,original(current.budget_usd)))
    throw new Error('Нет изменений для отправки.');
   preview.textContent='Бюджет шаблона: '+(current.budget_usd===null?'не установлен':current.budget_usd)+' → '+budget+' USD';
   send(JSON.stringify({schema:2,type:'employee_budget_template',expected_revision:current.revision,
    budget_usd:budget,budget_duration:'1mo'}));
   offerRetry(button,retry);
   feedback.textContent='Шаблон передан на штатное подтверждение отправки в чат. Шаблон ещё не сохранён. Дождитесь результата сервера; после отмены подтверждения можно повторить.';
  }catch(error){feedback.textContent=error.message;preview.textContent='';}
 });
}
if(bootstrap.pending){
 const editor=document.getElementById('pending-editor'), button=document.getElementById('initialize-budgets');
 const feedback=document.getElementById('pending-feedback'), preview=document.getElementById('pending-preview');
 const reset=document.getElementById('reset-pending'), retry=document.getElementById('retry-pending');
 const update=()=>{
  reset.disabled=![...editor.querySelectorAll('input')].some(draftDirty);
  button.disabled=!retry.hidden||!bootstrap.pending.some(row=>row.state==='absent');feedback.textContent='';preview.textContent='';
 };
 editor.addEventListener('input',update);
 reset.addEventListener('click',()=>{restore(editor);retry.hidden=true;update();});
 retry.addEventListener('click',()=>retryAfterCancel(button,retry));
 button.addEventListener('click',()=>{
  if(button.disabled)return;
  try{
   const changes=[], lines=[];
   bootstrap.pending.forEach((row,index)=>{
    if(row.state!=='absent')return;
    const article=editor.querySelector('[data-pending-index="'+index+'"]');
    if(!article.querySelector('input[data-initialize]').checked)return;
    const budget=canonical(article.querySelector('[data-pending-budget]').value);
    validateDraft(budget);
    changes.push({user_id:row.user_id,expected_revision:row.revision,budget_usd:budget});
    lines.push(String(row.name||row.user_id)+': бюджет не создан → '+budget+' USD');
   });
   if(!changes.length)throw new Error('Выберите сотрудников для создания бюджета.');
   preview.textContent=lines.join('\n');
   send(JSON.stringify({schema:2,type:'employee_budget_initialize',changes}));
   offerRetry(button,retry);
   feedback.textContent='План создания передан на штатное подтверждение отправки в чат. Бюджеты ещё не созданы. Дождитесь результата сервера; после отмены подтверждения можно повторить.';
  }catch(error){feedback.textContent=error.message;preview.textContent='';}
 });
}
'''
