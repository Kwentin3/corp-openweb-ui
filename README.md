# corp-openweb-ui

Current Broker Reports Gate 2 documentation starts at
[docs/stage2/BROKER_REPORTS_GATE2.md](docs/stage2/BROKER_REPORTS_GATE2.md).

Инженерный пакет для PRD-0: минимальный self-hosted запуск OpenWebUI как корпоративной точки входа в
LLM-чат для 3-4 пользователей. Репозиторий также содержит документационный контур Stage 2 / PRD-1.

Цель репозитория - blueprint, runbooks и skeleton для безопасного развертывания на домене
`gpt.alpha-soft.ru`. Это не AI-платформа.

## Карта архитектуры и воркфлоу

Визуальная карта проекта на одном листе (связь ядра OpenWebUI 0.12.2, 4 патчей, штатных расширений, Docker-сервисов, внешнего контура 1С «Нейро-помощник» и 6 потоков данных):

- [Схема архитектуры и 6 воркфлоу (Mermaid + сводка для GitHub)](docs/ARCHITECTURE_MAP.md)
- [Интерактивная HTML-карта (открыть в браузере)](https://kwentin3.github.io/corp-openweb-ui/architecture-map.html) · [исходник](docs/architecture-map.html)

## Рабочая установка: OpenWebUI 0.12.2

15 октября 2026 года портал переведён с 0.11.4 на 0.12.2; изменения выпущены
через [PR #563](https://github.com/Kwentin3/corp-openweb-ui/pull/563).
Чаты, файлы, аккаунты, права и существующие интеграции перенесены и проверены.
Работает один OpenWebUI; прежняя установка остановлена и сохранена для
восстановления с учётом новых записей.

- [Зачем обновились и что получили](docs/commercial/COMPLETED_WORK_2026-10-15_OPENWEBUI_0122.md)
- [Текущие образы, приёмка, ограничения и восстановление](docs/infra-ops/openwebui-0122-cutover.md)

В текущей сборке сохраняются ограниченные изменения исходников:
передача контекста Responses, подготовка медиа и выключенная по умолчанию
запись окончательного запроса к провайдеру для диагностики. Для стоимости под
ответом добавлен согласованный контракт размещения статуса в одном UI-компоненте.
Согласованные Chat Completions и Responses подключения используют один внутренний
LiteLLM с постоянным штатным учётом расходов и бюджетов; инструменты продолжает
выполнять OpenWebUI. Stateful Responses
и автоматическое сжатие контекста выключены.

12 ноября внедрены личные месячные бюджеты сотрудников, отдельный служебный
бюджет, управление из обычного чата и компактная стоимость ответа/чата.

- [Выполненные работы для заказчика](docs/commercial/COMPLETED_WORK_2026-11-12_EMPLOYEE_BUDGETS.md)
- [Текущий результат, границы и приёмка бюджетов](docs/infra-ops/employee-budgets-goal584.md)
- [Установка и откат](docs/infra-ops/employee-budgets-installation.md), [реестр патчей](docs/infra-ops/patch-registry.md)
- [Смена общих API-ключей провайдеров: SSH, проверка и откат](docs/infra-ops/employee-budgets-installation.md#provider-key-rotation)

29 октября завершены настройка нативной диктовки через Lemonfox и перенос
диагностики запросов на 0.12.2. Диктовка использует штатные Audio settings;
диагностика включается оператором для конкретного чата на ограниченное время.

- [Настройка диктовки, проверка и восстановление](docs/infra-ops/microphone-stt.md)
- [Диагностика окончательного запроса](deploy/openwebui-patches/provider-context-v0.12.2/README.md)
- [Результаты работ от 29 октября](docs/commercial/COMPLETED_WORK_2026-10-29_DICTATION_PROVIDER_DEBUG.md)

18 ноября включён штатный Realtime через OpenAI `gpt-realtime-2.1` для
администраторов и пользователей группы «Realtime». Микрофонная диктовка
остаётся доступна обычным пользователям по действующим правам.

- [Голосовой диалог: использование, доступ, проверка и восстановление](docs/infra-ops/realtime-voice.md)
- [Дефолты веб-поиска, проверка SearXNG и подключение моделей](docs/infra-ops/web-search-defaults.md)

## Актуальный Office-маршрут

В production OpenWebUI подключены OfficeCLI и официальный Open Terminal. OfficeCLI
выполняет штатные операции над Excel, Word и PowerPoint, а Open Terminal даёт
агенту Linux-среду для многоэтапной обработки, которой нет среди готовых команд.
Исходные файлы сохраняются, а проверенный результат возвращается обычным
вложением OpenWebUI.

- [Отчёты для заказчика по поставкам](docs/commercial/README.md)
- [Дополнение: OfficeCLI и подключение новых моделей](docs/commercial/COMPLETED_WORK_2026-10-23_OFFICE_MODEL_COVERAGE.md)
- [Дополнение: работа с PPTX-шаблоном](docs/commercial/COMPLETED_WORK_2026-09-30_PPTX_TEMPLATE.md)
- [Дополнение: Open Terminal](docs/commercial/COMPLETED_WORK_2026-09-28_OPEN_TERMINAL_OFFICE_WORKFLOW.md)
- [Техническая производственная приёмка](docs/reports/2026-09-28/open-terminal-production-acceptance.report.md)
- [Инструкция эксплуатации и отката](docs/infra-ops/officecli-openapi-docx-release.md)
- [Обязательный чек-лист добавления и замены модели](docs/infra-ops/officecli-openapi-docx-release.md#добавление-и-замена-модели-обязательный-чек-лист)
- [Compose официального Open Terminal](compose/open-terminal-office.compose.yml)

Решение использует штатную интеграцию OpenWebUI с Open Terminal и тонкий слой
передачи файлов. Изменения исходников OpenWebUI перечислены в текущем runbook;
собственного движка OfficeCLI или Open Terminal нет.

## Упаковка рабочего опыта

В портале установлен общий native Skill «Упаковка опыта». В рабочем диалоге:
«Давай оформим наш опыт как Skill». Результат требует предметного ревью и
проверки применения в новом чате.

- [Использование, сопровождение и ограничения](docs/infra-ops/experience-packaging.md)

## Помощь по порталу и работе с ИИ

В обычном чате можно спросить, как пользоваться возможностями портала,
поставить задачу ИИ и проверить результат. Помощник читает отдельную native
базу знаний через Skill «Помощь по порталу и работе с ИИ».
Права на выполнение операций при этом сохраняются.

- [Использование, обновление знаний и подключение моделей](docs/infra-ops/portal-help.md)
- [Состояние поставки и приёмка](docs/reports/2026-11-18/PORTAL_HELP_GOAL.md)

## Scope PRD-0: исходный объём

Ниже сохранены границы первоначального PRD-0. Это история согласования,
а не перечень возможностей рабочей установки на 15.10.2026.

Входит:

- OpenWebUI;
- Docker / Docker Compose;
- Traefik и HTTPS;
- OpenAI + Gemini как API-провайдеры;
- мягкое имя инстанса и warning banner штатными средствами OpenWebUI;
- один primary provider через `.env`;
- второй provider через OpenWebUI Admin UI;
- один администратор;
- 3-4 пользователя;
- persistent volume;
- базовый host hardening: UFW + fail2ban;
- минимальный backup;
- smoke и acceptance checks.

Не входит:

- LiteLLM;
- model gateway;
- SSO/OIDC;
- web-поиск;
- RAG;
- document skills;
- plugins/tools/functions;
- fork OpenWebUI;
- custom frontend;
- logo replacement;
- corporate dashboard;
- white-label;
- маршрутизация провайдеров;
- бюджеты;
- интеграции с внутренними системами.

## Stage 2 / PRD-1

PRD-0 принят и закрыт. Актуальный PRD-1 / source of truth для согласования Stage 2:
[docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_1.md](docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_1.md).

Короткое summary для заказчика и переговоров:
[docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_1_CUSTOMER_SUMMARY.md](docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_1_CUSTOMER_SUMMARY.md).

Исторический черновик сохранен отдельно:
[docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_1_INITIAL_DRAFT.md](docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_1_INITIAL_DRAFT.md).

Краткий список изменений:
[docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_1_CHANGELOG.md](docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_1_CHANGELOG.md).

PRD-1 фиксирует развитие OpenWebUI в управляемую корпоративную AI-среду:
рабочие сценарии, общие prompts/templates, документы, транскрибация аудио/видео,
web-search, модельный каталог, basic analytics и policy допустимых данных.

Practical Stage 2 теперь включает адаптацию существующего ffmpeg workflow через
server-side STT proxy, OCR/layout-aware PDF pilot, проверку доступа руководителей
к рабочим чатам и technical check запрета удаления чатов.

В выпуске 0.12.2 используется общий LiteLLM для согласованных LLM-подключений
и бюджетов. Новые рабочие процессы также подключаются через этот шлюз с
подтверждённым плательщиком; произвольные внешние обращения автоматически не
подхватываются. Full AD lifecycle/SCIM, расширение OCR за пределы принятого
маршрута и data masking/tokenization остаются отдельными optional/future slices.

Инженерный домен подготовки к реализации Stage 2:
[docs/stage2/README.md](docs/stage2/README.md).

Внутренний план работ, которые можно выполнять без нового согласования с
заказчиком:
[docs/stage2/implementation/STAGE2_UNBLOCKED_WORK_PLAN.md](docs/stage2/implementation/STAGE2_UNBLOCKED_WORK_PLAN.md).

Research findings актуализированы 2026-06-18. STT MVP current stage закрыт
2026-06-19: private `stage2-stt` sidecar routes, OpenWebUI static `Transcribe`
action, browser ffmpeg.wasm normalization and transcript return to OpenWebUI UX
are implemented/proven. Оставшаяся STT работа - testing/hardening, not
architectural discovery. Known issue as of 2026-06-23: native mobile microphone
dictation can show the recording waveform but produce no audio transcription and
stop after about five seconds; this is native Web Speech API/mobile hardening,
not a `stage2-stt` sidecar failure. Оставшиеся blockers по Stage 2 в целом:
customer test data, provider/data policy decisions, ADR review/status and
production hardening.

Реализация Stage 2 должна начинаться с backend/server-side boundaries, policies
и proofs; UI/frontend follows after backend contracts are clear.
Custom Stage 2 capabilities должны быть изолированы за явными backend
contracts. OpenWebUI остается upstream product shell, а frontend не владеет
security, provider keys, data policy, retention, manager visibility or usage
accounting.

Текущий Broker Reports Gate 2 Context V2.1 slice локально проводит уже
запечатанный provider-neutral request через существующие OpenAI, Anthropic и
Google adapters, V2.1 Choice parser, candidate-only Expansion, canonical
validator/materializer и Financial Domain persistence/restore. Все 12
provider/case paths выполняются на synthetic fixtures; transport, provider
calls, semantic repair, fallback, retry и runtime activation отсутствуют.
Локальное provider-schema поведение имеет отдельную non-active identity
`broker_reports_gate2_context_v2_1_local_schema_projection_v1`; canonical
adapter versions не переименованы. Candidate-only extraction требует ровно
один terminal provider envelope, а весь prepared request заново строится через
canonical request builder и repository adapter и сравнивается целиком. Replay
выполняется из сериализованного и восстановленного private evidence с повторной
проверкой sealed request, trusted profile, projection policy, exact prepared
request и provider-visible schema, а не повторным запуском исходных Python
inputs. Public smoke-report case projector возвращает только raw projection и
не может выпускать evidence. `ProviderProofFactory` сначала создаёт unissued
full proof, независимо пересчитывает его и только после exact equality вызывает
private issuer opaque immutable case-evidence token. Отдельная proof validation
повторяет пересчёт, а aggregate принимает только такой token и отклоняет raw или
заново запечатанные proof dictionaries.
Точные запросы, provider-visible schemas, adapter-extracted outputs и
field-level diffs опубликованы в
[GOAL 11 report](docs/reports/2026-07-29/BROKER_REPORTS_GATE2_CONTEXT_V2_1_THREE_PROVIDER_LOCAL_PROOF_GOAL11.report.md).

GOAL 12 adds only a qualification-time, one-attempt Context V2.1 smoke path.
Its [contract](docs/stage2/contracts/BROKER_REPORTS_GATE2_CONTEXT_V2_1_BUDGET_MODEL_SMOKE.v1.md)
and [immutable pre-call plan](docs/reports/2026-07-29/BROKER_REPORTS_GATE2_CONTEXT_V2_1_BUDGET_MODEL_SMOKE_GOAL12.precall.plan.safe.json)
freeze 12 provider/case slots, exact requests and zero retry/repair/fallback.
The plan itself is not execution evidence. After its exact committed PR head
passed the real `broker-reports-ci` check, the bounded run completed with
`8` submissions and `8` responses. OpenAI and Anthropic passed the technical
smoke but failed the semantic smoke; Google failed closed before transport in
all four slots because its immutable dated model identity was not proven.
The [terminal report](docs/reports/2026-07-29/BROKER_REPORTS_GATE2_CONTEXT_V2_1_BUDGET_MODEL_SMOKE_GOAL12.report.md),
[transparent synthetic evidence](docs/reports/2026-07-29/BROKER_REPORTS_GATE2_CONTEXT_V2_1_BUDGET_MODEL_SMOKE_GOAL12.transparent.json)
and [privacy-safe receipt](docs/reports/2026-07-29/BROKER_REPORTS_GATE2_CONTEXT_V2_1_BUDGET_MODEL_SMOKE_GOAL12.receipt.safe.json)
record retry/repair/fallback `0/0/0`, no benchmark-eligible model,
`active=false` and empty production admissions. GOAL 13 is blocked unless a
separate explicit candidate or policy decision authorizes a new path.
The frozen transport policy is
`direct_exact_provider_http_via_openwebui_connection_v1`: OpenWebUI supplies
only the exact enabled Admin connection/credential; the runner never calls
OpenWebUI `/api/chat/completions`. Direct provider requests use the three
contract endpoints with a 180-second timeout, redirects denied, ambient
proxies disabled, a 1 MiB response cap and retry `0`.
The live runner binds one local git-common owner claim to an atomic,
owner-bound repository tag
`broker-reports-goal12-execution-lock-<plan_hash>`. The external private state
is outside every Git worktree and HMAC-sealed. A permanent per-slot `O_EXCL`
claim is flushed before transport, so concurrent resume or a new state
directory cannot reset or duplicate the 12-slot budget. A nonblocking
OS-backed lease serializes the entire execute/resume section before auth,
recovery or transport; descriptor close or process death releases only this
transient lease. Persistent owner, tag and per-slot claims are never deleted.

## CI для активного кода

Каждый pull request в `main` запускает обязательный check `active-ci` из
[`.github/workflows/active-ci.yml`](.github/workflows/active-ci.yml).
Он проверяет точный commit и diff PR. При изменении OfficeCLI запускает его
тесты, сборку production-образа и проверку установленного пакета; при изменении
STT запускает его тесты. Изменение самого workflow запускает оба набора.
Ручной запуск `active-ci` также выполняет оба набора целиком.

## Замороженные Broker Reports, НДФЛ и XML

Тесты сохранены в
[`.github/workflows/broker-reports-ci.yml`](.github/workflows/broker-reports-ci.yml),
но workflow больше не запускается на PR и не требуется для слияния в `main`.
Для квалификации при возобновлении проекта его можно запустить вручную:

```powershell
gh workflow run broker-reports-ci.yml --ref main
```

Стабильное имя ручного check/job: `broker-reports-ci`. Workflow использует Python
3.11 на `ubuntu-24.04`, read-only `GITHUB_TOKEN` и рабочий каталог
`services/broker-reports-gate1-proof`. Историческая приёмка GOAL 12 проверяла
успешный `pull_request` run этого workflow для точного PR head; это условие
относилось к закрытой работе и не является текущим правилом для новых PR.

Локальное воспроизведение набора проверок из корня репозитория:

```powershell
cd services/broker-reports-gate1-proof
python -m pip install -r requirements-ci.txt
python scripts/build_openwebui_managed_financial_assets.py --check
python scripts/build_gate2_financial_semantic_model_assets.py --check
python scripts/build_gate2_financial_semantic_v5_execution.py --check
python scripts/build_context_v2_1_three_provider_local_proof.py --check
python scripts/build_context_v2_1_budget_smoke_plan.py --check
python scripts/build_openwebui_pipe_bundle.py --target all
git diff --exit-code -- openwebui_actions/broker_reports_gate1_pipe_bundled.py openwebui_actions/broker_reports_gate2_source_fact_pipe_bundled.py openwebui_actions/broker_reports_gate2_domain_source_fact_pipe_bundled.py
python -m ruff check --no-cache --select E9,F63,F7,F82 .
python -m pytest -q `
  tests/test_broker_reports_gate2_financial_semantic_context_v2_1.py `
  tests/test_broker_reports_gate2_financial_semantic_v6_context_v2_1_choice.py `
  tests/test_broker_reports_gate2_financial_semantic_v6_context_linter.py `
  tests/test_broker_reports_gate2_financial_semantic_v6_context_v2_1_linter.py `
  tests/test_broker_reports_gate2_financial_semantic_v6_context_v2_1_provider_proof.py `
  tests/test_broker_reports_gate2_context_v2_1_budget_smoke_client.py `
  tests/test_broker_reports_gate2_context_v2_1_budget_smoke_direct_transport.py `
  tests/test_broker_reports_gate2_financial_semantic_v6_context_v2_1_budget_smoke_plan.py `
  tests/test_broker_reports_gate2_financial_semantic_v6_context_v2_1_budget_smoke_evidence.py `
  tests/test_broker_reports_gate2_financial_semantic_v6_context_v2_1_budget_smoke_report.py `
  tests/test_live_gate2_financial_semantic_v6_context_v2_1_three_provider_smoke.py `
  tests/test_build_context_v2_1_budget_smoke_plan.py `
  tests/test_broker_reports_gate2_model_clients.py `
  tests/test_broker_reports_gate2_provider_execution.py `
  tests/test_broker_reports_gate2_economy_budget.py `
  tests/test_broker_reports_gate2_financial_semantic_v6_evidence.py `
  --tb=short
python -m pytest -q `
  tests/test_broker_reports_gate_architecture.py `
  tests/test_broker_reports_gate2_financial_semantic_v6_packet.py `
  -k context_v2_1 `
  --tb=short
python -m pytest -q `
  tests/test_broker_reports_gate_architecture.py `
  tests/test_broker_reports_gate1_pipe_bundle.py `
  tests/test_broker_reports_gate2_pipe_bundle.py `
  tests/test_broker_reports_managed_decision_reason_catalog.py `
  tests/test_broker_reports_gate2_outcome_taxonomy_catalog_v2.py `
  tests/test_broker_reports_gate2_minimal_managed_projection.py `
  tests/test_broker_reports_gate2_financial_semantic_v6_outcome_audit.py `
  tests/test_broker_reports_financial_semantic_pack.py `
  tests/test_broker_reports_openwebui_managed_asset_family.py `
  tests/test_broker_reports_gate2_financial_semantic_v6_packet.py `
  tests/test_broker_reports_gate2_financial_semantic_context_v2_1.py `
  tests/test_broker_reports_gate2_financial_semantic_v6_choice.py `
  tests/test_broker_reports_gate2_financial_semantic_v6_local_choice.py `
  tests/test_broker_reports_gate2_financial_semantic_v6_context_v2_hierarchy.py `
  tests/test_broker_reports_gate2_financial_semantic_v6_totality.py `
  tests/test_repository_privacy_guard.py `
  --tb=short
```

Generated-asset builders и bundle parity падают при расхождении с tracked
артефактами. Architecture/managed-asset tests покрывают поддерживаемые
documentation/JSON contracts; отдельного maintained repository-wide
documentation linter сейчас нет. Ruff ограничен фатальными correctness rules
`E9,F63,F7,F82`, потому что полный default Ruff на принятом `main` содержит
legacy diagnostics; этот check не является заявлением о полном lint-clean
сервисе.

Полный service suite находится вне минимального bootstrap gate; его
стабильность на GitHub-hosted runner ещё не проверена. Каноническая ручная
команда из того же каталога — `python -m pytest tests -ra`; считать suite
зелёным можно только по фактически завершённому прогону. CI-команды не выполняют
provider calls и не читают stage/customer data.

Future OpenWebUI-facing Stage 2 features should follow the
[extension-first implementation pattern](docs/stage2/EXTENSION_FIRST_IMPLEMENTATION_PATTERN.md):
native mechanisms first, then Functions/Actions/Tools, thin static loader or UI
shim, private backend sidecar, and deep fork only after proof and owner/ADR
approval.

Подробные отчеты:

- [Stage 2 research
  actualization](docs/reports/2026-06-18/OPENWEBUI_STAGE2_RESEARCH_ACTUALIZATION.report.md)
- [ADR-0004 STT proxy boundary review
  report](docs/reports/2026-06-18/OPENWEBUI_ADR0004_STT_PROXY_BOUNDARY_REVIEW.report.md)
- [ADR-0004 ffmpeg workflow artifact inspection
  report](docs/reports/2026-06-18/OPENWEBUI_FFMPEG_WORKFLOW_ARTIFACT_INSPECTION.report.md)
- [ADR-0004 ffmpeg operator proof update
  report](docs/reports/2026-06-18/OPENWEBUI_ADR0004_FFMPEG_OPERATOR_PROOF_UPDATE.report.md)
- [ADR-0004 Lemonfox capabilities and runtime limits
  report](docs/reports/2026-06-19/OPENWEBUI_ADR0004_LEMONFOX_CAPABILITIES_AND_RUNTIME_LIMITS.report.md)
- [ADR-0004 compact STT contract refine
  report](docs/reports/2026-06-19/OPENWEBUI_ADR0004_COMPACT_STT_CONTRACT_REFINE.report.md)
- [STT runtime completion
  report](docs/reports/2026-06-19/OPENWEBUI_STT_RUNTIME_COMPLETION.report.md)
- [STT ffmpeg browser normalization implementation
  report](docs/reports/2026-06-19/OPENWEBUI_STT_FFMPEG_BROWSER_NORMALIZATION_IMPLEMENTATION.report.md)
- [STT docs implementation drift audit
  report](docs/reports/2026-06-19/OPENWEBUI_STT_DOCS_IMPLEMENTATION_DRIFT_AUDIT.report.md)
- [STT MVP feature closure
  report](docs/reports/2026-06-19/OPENWEBUI_STT_MVP_FEATURE_CLOSURE.report.md)
- [Native Web STT recorder patch
  report](docs/reports/2026-06-19/OPENWEBUI_NATIVE_WEB_STT_RECORDER_PATCH.report.md)
- [Mobile microphone STT anamnesis audit
  report](docs/reports/2026-06-23/OPENWEBUI_MOBILE_MICROPHONE_STT_ANAMNESIS_AUDIT.report.md)
- [Native OpenWebUI capability runtime audit
  report](docs/reports/2026-06-24/OPENWEBUI_NATIVE_CAPABILITY_RUNTIME_AUDIT.report.md)
- [OpenWebUI admin/test-user runtime proof
  report](docs/reports/2026-06-24/OPENWEBUI_ADMIN_TEST_USER_RUNTIME_PROOF.report.md)
- [Stage 2 agent review](docs/reports/2026-06-18/OPENWEBUI_PRD1_STAGE2_AGENT_REVIEW.report.md)
- [Backend-first refine
  report](docs/reports/2026-06-18/OPENWEBUI_STAGE2_BACKEND_FIRST_VL_OCR_REFINE.report.md)
- [VL OCR API provider shortlist research
  report](docs/reports/2026-06-25/OPENWEBUI_VL_OCR_API_PROVIDER_SHORTLIST_RESEARCH.report.md)
- [VL OCR API provider shortlist research V2
  report](docs/reports/2026-06-25/OPENWEBUI_VL_OCR_API_PROVIDER_SHORTLIST_RESEARCH_V2.report.md)
- [Source-of-truth sync
  report](docs/reports/2026-06-18/OPENWEBUI_PRD1_SOURCE_OF_TRUTH_SYNC.report.md)

Быстрые входы:

- [roadmap](docs/stage2/ROADMAP.md)
- [context index](docs/stage2/CONTEXT_INDEX.md)
- [domain map](docs/stage2/DOMAIN_MAP.md)
- [contract boundaries](docs/stage2/CONTRACT_BOUNDARIES.md)
- [implementation gates](docs/stage2/IMPLEMENTATION_GATES.md)
- [extension-first implementation
  pattern](docs/stage2/EXTENSION_FIRST_IMPLEMENTATION_PATTERN.md)

## Быстрый старт на сервере

Полный порядок см. в [docs/ops/DEPLOYMENT_RUNBOOK.md](docs/ops/DEPLOYMENT_RUNBOOK.md). Коротко:

```bash
git clone https://github.com/Kwentin3/corp-openweb-ui.git /opt/openwebui-prd0
cd /opt/openwebui-prd0
cp .env.example .env
chmod 600 .env
vi .env
bash scripts/render-stage2-stt-browser-config.sh
bash scripts/preflight.sh
bash scripts/network-hardening-check.sh
docker compose --env-file .env -f compose/openwebui.compose.yml up -d
bash scripts/smoke-test.sh --strict-tls
```

Реальный `.env` не коммитить.
Перед запуском закрыть операторские решения в
[docs/ops/DEPLOYMENT_DECISIONS.md](docs/ops/DEPLOYMENT_DECISIONS.md).

## Навигация

- Карта архитектуры и воркфлоу (0.12.2): [docs/ARCHITECTURE_MAP.md](docs/ARCHITECTURE_MAP.md) и [интерактивная карта в браузере](https://kwentin3.github.io/corp-openweb-ui/architecture-map.html) ([исходник](docs/architecture-map.html))
- PRD-0: [docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_0.md](docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_0.md)
- PRD-1 / Stage 2 source of truth:
  [docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_1.md](docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_1.md)
- PRD-1 Stage 2 customer summary:
  [docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_1_CUSTOMER_SUMMARY.md](docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_1_CUSTOMER_SUMMARY.md)
- Предложение по развитию Stage 2:
  [docs/stage2/proposals/CUSTOMER_STAGE2_GOVERNANCE_PROPOSAL.md](docs/stage2/proposals/CUSTOMER_STAGE2_GOVERNANCE_PROPOSAL.md)
- Решения после runtime-аудита OpenWebUI:
  [docs/stage2/proposals/CUSTOMER_STAGE2_RUNTIME_DECISIONS.md](docs/stage2/proposals/CUSTOMER_STAGE2_RUNTIME_DECISIONS.md)
- Stage 2 Unblocked Work Plan:
  [docs/stage2/implementation/STAGE2_UNBLOCKED_WORK_PLAN.md](docs/stage2/implementation/STAGE2_UNBLOCKED_WORK_PLAN.md)
- Stage 2 selected story proof prep:
  [selected stories](docs/stage2/implementation/STAGE2_SELECTED_USER_STORIES.md),
  [synthetic data requirements](docs/stage2/testdata/STAGE2_SELECTED_STORIES_SYNTHETIC_DATA_REQUIREMENTS.md),
  [proof plans](docs/stage2/implementation/STAGE2_SELECTED_STORIES_PROOF_PLANS.md)
- Stage 2 VL OCR API provider shortlist research V2:
  [docs/stage2/research/VL_OCR_API_PROVIDER_SHORTLIST_RESEARCH_V2.md](docs/stage2/research/VL_OCR_API_PROVIDER_SHORTLIST_RESEARCH_V2.md)
- Stage 2 VL OCR API provider shortlist research V1, broad baseline:
  [docs/stage2/research/VL_OCR_API_PROVIDER_SHORTLIST_RESEARCH.md](docs/stage2/research/VL_OCR_API_PROVIDER_SHORTLIST_RESEARCH.md)
- PRD-1 initial historical draft:
  [docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_1_INITIAL_DRAFT.md](docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_1_INITIAL_DRAFT.md)
- PRD-1 changelog:
  [docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_1_CHANGELOG.md](docs/prd/OPENWEBUI_CORPORATE_CHAT_PRD_1_CHANGELOG.md)
- Stage 2 engineering domain: [docs/stage2/README.md](docs/stage2/README.md)
- Broker Reports current pipeline gates and runtime boundary:
  [docs/stage2/contracts/BROKER_REPORTS_PIPELINE_GATES.v1.md](docs/stage2/contracts/BROKER_REPORTS_PIPELINE_GATES.v1.md)
- Broker Reports superseded architecture context:
  [docs/stage2/blueprints/BROKER_REPORTS_GATE_ARCHITECTURE.md](docs/stage2/blueprints/BROKER_REPORTS_GATE_ARCHITECTURE.md)
- Broker Reports CURRENT PDF Document AI boundary:
  [docs/stage2/adr/BROKER_REPORTS_PDF_DOCUMENT_AI_BOUNDARY.v1.md](docs/stage2/adr/BROKER_REPORTS_PDF_DOCUMENT_AI_BOUNDARY.v1.md)
- Stage 2 roadmap: [docs/stage2/ROADMAP.md](docs/stage2/ROADMAP.md)
- Stage 2 context index: [docs/stage2/CONTEXT_INDEX.md](docs/stage2/CONTEXT_INDEX.md)
- Stage 2 context usage rules:
  [docs/stage2/CONTEXT_USAGE_RULES.md](docs/stage2/CONTEXT_USAGE_RULES.md)
- Stage 2 domain map: [docs/stage2/DOMAIN_MAP.md](docs/stage2/DOMAIN_MAP.md)
- Stage 2 contract boundaries:
  [docs/stage2/CONTRACT_BOUNDARIES.md](docs/stage2/CONTRACT_BOUNDARIES.md)
- Stage 2 implementation gates:
  [docs/stage2/IMPLEMENTATION_GATES.md](docs/stage2/IMPLEMENTATION_GATES.md)
- Stage 2 extension-first implementation pattern:
  [docs/stage2/EXTENSION_FIRST_IMPLEMENTATION_PATTERN.md](docs/stage2/EXTENSION_FIRST_IMPLEMENTATION_PATTERN.md)
- Stage 2 STT backend implementation plan:
  [docs/stage2/implementation/STT_BACKEND_IMPLEMENTATION_PLAN.md](docs/stage2/implementation/STT_BACKEND_IMPLEMENTATION_PLAN.md)
- Stage 2 native capability audit:
  [docs/stage2/implementation/OPENWEBUI_NATIVE_CAPABILITY_AUDIT.md](docs/stage2/implementation/OPENWEBUI_NATIVE_CAPABILITY_AUDIT.md)
- Stage 2 research actualization report:
  [OPENWEBUI Stage 2 research actualization report][stage2-research-actualization-report]
- ADR-0004 STT proxy boundary review report:
  [OPENWEBUI ADR-0004 STT proxy boundary review report][adr0004-stt-proxy-boundary-review-report]
- ADR-0004 ffmpeg workflow artifact inspection report:
  [OPENWEBUI ADR-0004 ffmpeg workflow artifact inspection report][adr0004-ffmpeg-workflow-inspection-report]
- ADR-0004 ffmpeg operator proof update report:
  [OPENWEBUI ADR-0004 ffmpeg operator proof update report][adr0004-ffmpeg-operator-proof-update-report]
- ADR-0004 Lemonfox capabilities and runtime limits report:
  [OPENWEBUI ADR-0004 Lemonfox capabilities and runtime limits report][adr0004-lemonfox-capabilities-report]
- ADR-0004 compact STT contract refine report:
  [OPENWEBUI ADR-0004 compact STT contract refine report][adr0004-compact-stt-contract-report]
- STT runtime completion report:
  [OPENWEBUI STT runtime completion report][stt-runtime-completion-report]
- STT ffmpeg browser normalization implementation report:
  [OPENWEBUI STT ffmpeg browser normalization implementation report][stt-ffmpeg-normalization-report]
- STT docs implementation drift audit report:
  [OPENWEBUI STT docs implementation drift audit report][stt-docs-drift-audit-report]
- STT MVP feature closure report:
  [OPENWEBUI STT MVP feature closure report][stt-mvp-feature-closure-report]
- Stage 2 agent review:
  [OPENWEBUI PRD-1 Stage 2 agent review][stage2-agent-review-report]
- Stage 2 backend-first / VL OCR refine report:
  [OPENWEBUI Stage 2 backend-first / VL OCR refine report][stage2-backend-vl-ocr-report]
- Stage 2 PRD-1 source-of-truth sync report:
  [OPENWEBUI PRD-1 source-of-truth sync report][stage2-source-of-truth-sync-report]

[stage2-research-actualization-report]: docs/reports/2026-06-18/OPENWEBUI_STAGE2_RESEARCH_ACTUALIZATION.report.md
[adr0004-stt-proxy-boundary-review-report]: docs/reports/2026-06-18/OPENWEBUI_ADR0004_STT_PROXY_BOUNDARY_REVIEW.report.md
[adr0004-ffmpeg-workflow-inspection-report]: docs/reports/2026-06-18/OPENWEBUI_FFMPEG_WORKFLOW_ARTIFACT_INSPECTION.report.md
[adr0004-ffmpeg-operator-proof-update-report]: docs/reports/2026-06-18/OPENWEBUI_ADR0004_FFMPEG_OPERATOR_PROOF_UPDATE.report.md
[adr0004-lemonfox-capabilities-report]: docs/reports/2026-06-19/OPENWEBUI_ADR0004_LEMONFOX_CAPABILITIES_AND_RUNTIME_LIMITS.report.md
[adr0004-compact-stt-contract-report]: docs/reports/2026-06-19/OPENWEBUI_ADR0004_COMPACT_STT_CONTRACT_REFINE.report.md
[stt-runtime-completion-report]: docs/reports/2026-06-19/OPENWEBUI_STT_RUNTIME_COMPLETION.report.md
[stt-ffmpeg-normalization-report]: docs/reports/2026-06-19/OPENWEBUI_STT_FFMPEG_BROWSER_NORMALIZATION_IMPLEMENTATION.report.md
[stt-docs-drift-audit-report]: docs/reports/2026-06-19/OPENWEBUI_STT_DOCS_IMPLEMENTATION_DRIFT_AUDIT.report.md
[stt-mvp-feature-closure-report]: docs/reports/2026-06-19/OPENWEBUI_STT_MVP_FEATURE_CLOSURE.report.md
[stage2-agent-review-report]: docs/reports/2026-06-18/OPENWEBUI_PRD1_STAGE2_AGENT_REVIEW.report.md
[stage2-backend-vl-ocr-report]: docs/reports/2026-06-18/OPENWEBUI_STAGE2_BACKEND_FIRST_VL_OCR_REFINE.report.md
[stage2-source-of-truth-sync-report]: docs/reports/2026-06-18/OPENWEBUI_PRD1_SOURCE_OF_TRUTH_SYNC.report.md
- Blueprint:
  [docs/blueprint/OPENWEBUI_PRD_0_BLUEPRINT.md](docs/blueprint/OPENWEBUI_PRD_0_BLUEPRINT.md)
- Architecture: [docs/blueprint/ARCHITECTURE_OVERVIEW.md](docs/blueprint/ARCHITECTURE_OVERVIEW.md)
- Scope/non-goals: [docs/blueprint/SCOPE_AND_NON_GOALS.md](docs/blueprint/SCOPE_AND_NON_GOALS.md)
- Infra target: [docs/infra/INFRA_TARGET.md](docs/infra/INFRA_TARGET.md)
- Traefik plan: [docs/infra/DOMAIN_AND_TRAEFIK_PLAN.md](docs/infra/DOMAIN_AND_TRAEFIK_PLAN.md)
- Compose plan: [docs/infra/DOCKER_COMPOSE_PLAN.md](docs/infra/DOCKER_COMPOSE_PLAN.md)
- Env variables: [docs/infra/ENVIRONMENT_VARIABLES.md](docs/infra/ENVIRONMENT_VARIABLES.md)
- Provider plan: [docs/infra/PROVIDER_CONNECTIONS_PLAN.md](docs/infra/PROVIDER_CONNECTIONS_PLAN.md)
- Web search provider research:
  [docs/infra/WEB_SEARCH_PROVIDER_RESEARCH.md](docs/infra/WEB_SEARCH_PROVIDER_RESEARCH.md)
- Stage 2 Web Search context:
  [docs/stage2/WEB_SEARCH_CONTEXT_INDEX.md](docs/stage2/WEB_SEARCH_CONTEXT_INDEX.md)
  - Current status: Brave `brave_llm_context` native smoke baseline proven on
    2026-06-23; Yandex Search also passed Admin UI/native smoke on 2026-06-23
    as a working RU-provider path; private SearXNG native smoke passed in
    snippet/bypass mode and remains a comparison track.
  - Known deferred issue: vectorized Web Search retrieval can return `0`
    sources after successful search/embedding. Fix later only if we need long
    page loading, classic `brave`, SearXNG page loading, or full RAG over
    fetched content.
- Deployment runbook: [docs/ops/DEPLOYMENT_RUNBOOK.md](docs/ops/DEPLOYMENT_RUNBOOK.md)
- Docker bootstrap: [docs/ops/BOOTSTRAP_DOCKER_UBUNTU.md](docs/ops/BOOTSTRAP_DOCKER_UBUNTU.md)
- Host hardening runbook: [docs/ops/HOST_HARDENING_RUNBOOK.md](docs/ops/HOST_HARDENING_RUNBOOK.md)
- Provider setup runbook: [docs/ops/PROVIDER_SETUP_RUNBOOK.md](docs/ops/PROVIDER_SETUP_RUNBOOK.md)
- Deployment decisions: [docs/ops/DEPLOYMENT_DECISIONS.md](docs/ops/DEPLOYMENT_DECISIONS.md)
- Backup/restore: [docs/ops/BACKUP_RESTORE_RUNBOOK.md](docs/ops/BACKUP_RESTORE_RUNBOOK.md)
- Smoke tests: [docs/ops/SMOKE_TESTS.md](docs/ops/SMOKE_TESTS.md)
- Acceptance tests: [docs/ops/ACCEPTANCE_TESTS.md](docs/ops/ACCEPTANCE_TESTS.md)
- Security minimum: [docs/security/SECURITY_MINIMUM.md](docs/security/SECURITY_MINIMUM.md)
- Firewall/fail2ban:
  [docs/security/FIREWALL_AND_FAIL2BAN.md](docs/security/FIREWALL_AND_FAIL2BAN.md)
- Pilot checklist: [docs/pilot/PILOT_CHECKLIST.md](docs/pilot/PILOT_CHECKLIST.md)
- PRD-0 post-acceptance audit:
  [OPENWEBUI PRD-0 post-acceptance audit][prd0-post-acceptance-audit-report]
- Engineering report:
  [OPENWEBUI PRD-0 engineering package report][prd0-engineering-package-report]
- REFINE-2 report:
  [OPENWEBUI PRD-0 REFINE-2 report][prd0-refine-2-report]

[prd0-refine-2-report]: docs/reports/2026-06-09/OPENWEBUI_PRD_0_REFINE_2_PROVIDERS_AND_HARDENING.report.md
[prd0-post-acceptance-audit-report]: docs/reports/2026-06-16/OPENWEBUI_PRD_0_POST_ACCEPTANCE_AUDIT.report.md
[prd0-engineering-package-report]: docs/reports/2026-06-09/OPENWEBUI_PRD_0_ENGINEERING_PACKAGE.report.md
- REFINE-3 report:
  [OPENWEBUI PRD-0 REFINE-3 report][prd0-refine-3-report]

[prd0-refine-3-report]: docs/reports/2026-06-09/OPENWEBUI_PRD_0_REFINE_3_LOW_COST_CUSTOMIZATION.report.md

## Skeleton

Актуальные эксплуатационные инструкции для возможностей, добавленных после PRD-0:

- [OfficeCLI и Open Terminal: подключение, модели, обновление и откат](docs/infra-ops/officecli-openapi-docx-release.md).
- [Самописец OpenWebUI: история перед перезапуском, OOM и диагностика](docs/infra-ops/openwebui-flight-recorder.md).
  Уже установлен на рабочем хосте; читать через административный SSH, отдельного chat/MCP tool нет.

- Compose OpenWebUI: [compose/openwebui.compose.yml](compose/openwebui.compose.yml)
- Compose Open Terminal: [compose/open-terminal-office.compose.yml](compose/open-terminal-office.compose.yml)
- Env example: [.env.example](.env.example)
- Preflight: [scripts/preflight.sh](scripts/preflight.sh)
- Network hardening check: [scripts/network-hardening-check.sh](scripts/network-hardening-check.sh)
- Backup: [scripts/backup.sh](scripts/backup.sh)
- Restore notes: [scripts/restore.md](scripts/restore.md)
- Smoke test: [scripts/smoke-test.sh](scripts/smoke-test.sh)

## Безопасность

Не коммитить реальные API-ключи, пароли, токены, private keys, `.env` и backup-архивы. Точный SSH
endpoint хранится только локально в ignored-файле `local/INFRA_TARGET.local.md`.
