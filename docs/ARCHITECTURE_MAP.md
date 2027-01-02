# Карта архитектуры и воркфлоу (`corp-openweb-ui`)

Актуальный срез: **OpenWebUI 0.12.2** (`gpt.alpha-soft.ru`).

> **Интерактивная карта на одном листе:** [открыть в браузере (GitHub Pages)](https://kwentin3.github.io/corp-openweb-ui/architecture-map.html) или локально [`docs/architecture-map.html`](architecture-map.html) — там можно переключать 6 потоков данных (включая внешний контур 1С «Нейро-помощник»), подсвечивать зону патчей перед апгрейдом и кликать по любому узлу, чтобы увидеть точные пути в репозитории, внешние ссылки и границы с ядром.

Проект построен по принципу **extension-first**: поверх ванильного `0.12.2` действуют **6 узких патчей ядра** (плюс **1 патч в LiteLLM**), а вся остальная корпоративная логика вынесена в штатные расширения OpenWebUI и соседние Docker-сервисы. Web backport и собственный File/user handoff установлены в production **10.12.2026**, runtime остаётся **0.12.2**; идентичность, отдельная коррекция Brotli-зависимости и границы приёмки — в [реестре патчей](infra-ops/patch-registry.md). Brotli не добавляет core patch или сервис. Интеграция с 1С («Нейро-помощник») работает как отдельный внешний контур через публичный API портала (`POST /api/chat/completions`) без правок ядра OpenWebUI.

## Общая схема на одном листе

```mermaid
flowchart LR
  User["Сотрудник / Браузер"] --> Traefik["Traefik (HTTPS)"]
  User -.->|"ffmpeg.wasm"| Shim["Static Browser Shim"]

  subgraph OneC["Внешний контур 1С «Нейро-помощник» (отдельный деплой · пилот)"]
    OneCChat["Пользователь 1С\nHTML-чат «Нейро-помощник»"]
    OneCExt["Расширение «НейроИнтеграция»\n(метаданные, чтение, проекты,\nпроведение с подтверждением)"]
    OneCDB["Информационная база 1С\n(данные, права 1С,\nас_ИсторияНейроЧата)"]
    OneCBroker["Сервер-посредник интеграции\n(контекст, проверка ответов,\nобмен заданиями)"]
    OneCLic["Лицензии, рабочие места и учёт\n(1 пользователь = 1 место;\n1 API-токен на лицензию)"]
  end

  subgraph OWUI["Контейнер OpenWebUI 0.12.2 (openwebui-0122)"]
    Core["Ядро: Chat / Files / RAG / ACL\n(SQLite + ChromaDB)"]
    Audio["Ядро: Audio STT & Realtime WS"]

    subgraph Patches["6 действующих патчей ядра (зона апгрейда)"]
      P1["tool-context-v0.12.2\n(3 backend)"]
      P2["media-upload-v0.12.2\n(2 backend + 2 frontend)"]
      P3["status-position-v0.12.2\n(1 Svelte)"]
      P4["provider-context-v0.12.2\n(default-off debug)"]
      P5["web-pdf-probe-v0.12.2\n(2 backend)"]
      P6["web-file-handoff-v0.12.2\n(2 backend)"]
    end

    subgraph Ext["Штатные расширения (без правок ядра)"]
      EBud["Бюджеты: Cost Filter / Pipe / Tools"]
      EOff["Office: Filters / Word Export / Tools"]
      EOCR["luna_pdf_ocr (Event /process)"]
      EMed["stage2_media_intake"]
      ESkl["Skills & Knowledge (5 Skills + KB)"]
      E1CTool["Tool 1С в портале\n(пилот · требует сверки)"]
    end
  end

  subgraph Services["Внутренние Docker-сервисы"]
    LiteLLM["LiteLLM v1.105.1\n+ floor.patch\n(Шлюз + Биллинг)"]
    OfficeCLI["OfficeCLI\n(DOCX / XLSX / PPTX)"]
    Terminal["Open Terminal\n(Linux multi-user)"]
    STT["Stage2 STT\n(sidecar)"]
    SearXNG["SearXNG\n(приватный поиск)"]
  end

  subgraph External["Egress и внешние API"]
    Proxy["Privoxy :8118\n(AmneziaWG / Xray)\nHTTPS_PROXY / WSS_PROXY"]
    LLM["OpenAI / Anthropic / Google"]
    RT["OpenAI Realtime\ngpt-realtime-2.1 (мимо LiteLLM!)"]
    LF["Lemonfox STT API"]
    Web["DuckDuckGo / Web"]
  end

  OneCChat <--> OneCExt
  OneCExt <-->|"чтение / разрешённые изменения"| OneCDB
  OneCExt <-->|"HTTPS: запрос, данные, результат"| OneCBroker
  OneCBroker -->|"активация / проверка лицензии"| OneCLic
  OneCBroker <-->|"API портала: POST /api/chat/completions"| Traefik
  Core -.->|"ветка Tool (требует сверки)"| E1CTool -.->|"HTTPS"| OneCBroker

  Traefik --> Core
  Traefik --> Audio
  Shim --> P2
  Core --> P1 --> LiteLLM
  LiteLLM -->|"остаток / расходы"| EBud --> P3
  Core --> ESkl
  Core --> EOff --> OfficeCLI
  EOff --> Terminal
  Core --> EOCR --> LiteLLM
  P2 --> EMed --> STT -->|"HTTPS"| Proxy
  Audio -->|"HTTPS / WSS"| Proxy
  LiteLLM -->|"HTTPS"| Proxy
  Proxy --> LLM
  Proxy --> RT
  Proxy --> LF
  Core --> SearXNG -->|"прямой выход"| Web
  Core -->|"fetch_url"| P5 -->|"заголовки + SSL пробы"| Proxy
  Proxy -->|"fetch_url"| Web
  P5 -->|"binary + доверенный user"| P6
  P6 -->|"native Files/user → обработка"| Core
```

## 6 ключевых потоков данных (воркфлоу)

**Согласованный профиль ОБ-11 для стенда 0.14.3.** Веб-PDF прикрепляется штатно по URL и проходит через Files → Luna. Аудио расшифровывается при загрузке. При отправке существующий Audio Context Filter подставляет готовый текст из Files. Строка стоимости выводится над ответом штатным StatusHistory. Для смены модели в профиле OFF кандидат использует [штатный callback LiteLLM 1.105.1](../deploy/openwebui-budgets/responses_call_ids_v1.py). После выбора deployment он сокращает связанные ID вызовов и результатов в исходящей копии для Responses. Сохранённая история, исходные ID для Gemini и отдельные PNG остаются в штатном маршруте. [Памятка ОБ-11](ops/OPENWEBUI_OB11_SUPPORT.md)

| Воркфлоу | Как идут данные | Ключевые файлы / ссылки |
| --- | --- | --- |
| **1. Чат + Бюджеты** | `Пользователь → Traefik → OpenWebUI [tool-context] → LiteLLM (auth + floor.patch) → Privoxy (AmneziaWG/Xray) → LLM → Cost Filter.outlet (читает остаток из LiteLLM) → [status-position] → строка «Ответ · Чат · Остаток»` | [`deploy/openwebui-budgets/`](../deploy/openwebui-budgets), [`compose/openwebui.employee-budgets.compose.yml`](../compose/openwebui.employee-budgets.compose.yml), [`docs/infra-ops/employee-budgets-goal584.md`](infra-ops/employee-budgets-goal584.md) |
| **2. Офис и корп-шаблоны** | `Запрос + файл → Skills (artifact-workflow / corporate-template) + Knowledge → LiteLLM → Privoxy → LLM → officecli_auto_attach_filter → OfficeCLI (DOCX/XLSX/PPTX) или Open Terminal (terminal_file_transfer) → готовый файл вложением` | [`services/officecli-openapi-proof/`](../services/officecli-openapi-proof), [`deploy/openwebui-tools/`](../deploy/openwebui-tools), [`docs/infra-ops/officecli-openapi-docx-release.md`](infra-ops/officecli-openapi-docx-release.md) |
| **3. PDF OCR (Luna)** | `Загрузка PDF → OpenWebUI Files → External Document Extraction → Event Function luna_pdf_ocr (/process) → native Responses (gpt-6-luna) через LiteLLM и Privoxy → текст в штатный File/RAG кэш`. Установленный web handoff подключает к этому владельцу бинарный `fetch_url` с доверенным user; обычная загрузка PDF не меняется. | [`deploy/openwebui-functions/luna_pdf_ocr.py`](../deploy/openwebui-functions/luna_pdf_ocr.py), [`docs/infra-ops/luna-ocr.md`](infra-ops/luna-ocr.md) |
| **4. Голос и аудио (3 пути, все через Privoxy)** | **A (Файлы):** `media-upload → stage2_media_intake → stage2-stt → Privoxy → Lemonfox`. **B (Микрофон / TTS):** `Audio → Privoxy → Lemonfox / OpenAI tts-1` (мимо sidecar). **C (Realtime):** `Voice Mode WS → Privoxy (WSS_PROXY) → OpenAI gpt-realtime-2.1` *(мимо LiteLLM-бюджетов!)* | [`services/stage2-stt/`](../services/stage2-stt), [`docs/infra-ops/microphone-stt.md`](infra-ops/microphone-stt.md), [`docs/infra-ops/realtime-voice.md`](infra-ops/realtime-voice.md) |
| **5. Веб-поиск** | `Чат / Realtime handoff → native web_search (по умолчанию на 14 моделях) → приватный SearXNG (+ Valkey) → прямой выход в DuckDuckGo → контекст модели` *(дозагрузка страниц `fetch_url` идёт из OpenWebUI через Privoxy; установленный backport #32523 согласует только заголовки и SSL HTTP-пробы, без изменения Files/Luna OCR)* | [`compose/searxng.private.compose.yml`](../compose/searxng.private.compose.yml), [`docs/infra-ops/web-search-defaults.md`](infra-ops/web-search-defaults.md), [`web-pdf-probe-v0.12.2`](../deploy/openwebui-patches/web-pdf-probe-v0.12.2/README.md) |
| **6. 1С: «Нейро-помощник» (внешний контур · пилот)** | **Основной путь (чат внутри 1С):** `Пользователь 1С → HTML-чат → Расширение НейроИнтеграция ↔ HTTPS ↔ Сервер-посредник (лицензии и рабочие места) ↔ API портала (POST /api/chat/completions) ↔ Traefik → OpenWebUI → LiteLLM (общий бюджет владельца токена лицензии) → Privoxy → LLM`. Обмен циклический: модель запрашивает метаданные/данные, расширение исполняет разрешённые операции в БД 1С (создание и проведение — только после подтверждения пользователя). **Отдельная ветка:** `OpenWebUI Tool → посредник → исполнитель в 1С` *(пилот / требует сверки актуального Tool; веб-публикация без сеанса — в планах)*. | [Документация пилота интеграции 1С (внешняя справка)](https://github.com/Severus56/alfinator-demo/blob/main/docs/1c-integration.md), [`docs/commercial/COMPLETED_WORK_2026-11-12_EMPLOYEE_BUDGETS.md`](commercial/COMPLETED_WORK_2026-11-12_EMPLOYEE_BUDGETS.md), [`docs/commercial/planning/DATA_ANONYMIZATION_CUSTOMER_PROPOSAL_2026-11-21.md`](commercial/planning/DATA_ANONYMIZATION_CUSTOMER_PROPOSAL_2026-11-21.md) |

Установленный `web-file-handoff-v0.12.2` переводит скачанный binary/user в native
Files → существующий loader; `%PDF-` в HTML/fallback-тексте отклоняется. Исходник
и полный текст остаются в Files до удаления пользователем, OCR оплачивает platform
payer. Лимиты Luna — 50 страниц / 20 MiB до внешнего вызова / 300 секунд / один
активный запрос; глобальный `rag.file.max_size=null` не меняется. Применённый
`web.fetch.max_content_length=32768` с `[Content truncated...]` ограничивает только
tool output, не OCR-расход и не полный File content. URL-кэша, дедупликации и
автоматического вложения в чат нет. Dreamjob: OCR сверён по пяти контролям и 14
страницам с оговорёнными ограничениями; native индекс того же File восстановлен
после отдельной замены Brotli без нового OCR, owner/foreign ACL проверен. Word из
File, reload и смена на Luna прошли без повторного Dreamjob OCR. Один IRS fetch
прошёл пять страниц и три таблицы: все 43 подписи строк / 516 числовых ячеек
сверены, четыре пользовательских ответа по ячейкам верны. Фактический контекст
провайдера сохранил оба текста и приоритеты инструкций без сырых PDF-байтов.
Это приёмка двух источников, не гарантия геометрии таблиц или универсальной
точности; provenance, стоимость и границы Git-поставки — в реестре патчей.
Прежняя приёмка сканированного PDF, обычной ручной загрузки и DOCX/text/invalid
остаётся датированной опорой неизменённого Luna-владельца в [runbook](infra-ops/luna-ocr.md),
а не заявлением о новых ручных загрузках или отдельном web-scan тесте сегодня.

### Границы внешнего контура 1С

- **Без патчей ядра и без прямого SQL:** посредник ходит в OpenWebUI по API (`POST /api/chat/completions`, создание контекста чата — `/api/v1/chats/new`); чтение и изменение данных исполняет расширение `НейроИнтеграция` в контуре 1С с правами пользователя 1С.
- **Лицензии ≠ бюджеты LiteLLM:** один пользователь 1С = одно рабочее место (проверяется серверным кодом посредника), а на одну лицензию используется один API-токен портала (= общий плательщик в LiteLLM, не персональные бюджеты сотрудников 1С). Сквозная бюджетная приёмка реального клиента 1С не проводилась; маршрут 1С вынесен за рамки первого контура обезличивания.
- **Статус конфигураций (на 27.11.2026):** УНФ — работающий пилот на внутреннем локальном тестовом стенде (не полная совместимость со всеми версиями); БП и УТ — отдельные удалённые испытания без текущей сквозной приёмки конкретных баз; ветка `OpenWebUI Tool → 1С` требует проверки актуального Tool; доступ к веб-публикации 1С через служебного пользователя без открытого сеанса — планируемый вариант.

## Зона апгрейда (все патчи ядра)

Полные условия снятия и хэши ведутся в [`docs/infra-ops/patch-registry.md`](infra-ops/patch-registry.md).

1. **OpenWebUI `tool-context-v0.12.2`** (3 backend-файла) — reasoning/картинки из tool-results и проекция длинных call/result ID (>64 символов).
2. **OpenWebUI `media-upload-v0.12.2`** (2 backend + 2 frontend-файла) — лимит вложений на сообщение и same-ID media handoff в UI.
3. **OpenWebUI `status-position-v0.12.2`** (1 Svelte-файл) — позиция статуса `after_content` под ответом.
4. **OpenWebUI `provider-context-v0.12.2`** (1 router seam, выключен по умолчанию) — операторская запись финального JSON-запроса к провайдеру.
5. **OpenWebUI `web-pdf-probe-v0.12.2`** (2 backend-файла, production с 10.12.2026) — точный backport [upstream #32523](https://github.com/open-webui/open-webui/pull/32523), commit `a5942da0a264b4e97a5d6a18adea7d4fcbfc275a`: заголовки `WEB_LOADER_HEADERS` и SSL пробы; штатно в 0.12.3. Снять после выбора upstream release с fix и квалификации реального веб-PDF. Привязку веб-файла к Luna OCR не меняет.
6. **OpenWebUI `web-file-handoff-v0.12.2`** (2 backend-файла, production с 10.12.2026) — собственный native File/user handoff и узкий PDF-header guard; [bundle](../deploy/openwebui-patches/web-file-handoff-v0.12.2/README.md). Снять только после квалификации эквивалентного upstream Files/user/processing; наличие #32523 в 0.12.3 недостаточно.
7. **LiteLLM `positive-floor-v1.105.1`** (`floor.patch`) — защита месячного сброса счётчика от старого cached DB floor.

## Что на хосте и что заморожено

- **Хост:** `Flight Recorder` (`deploy/openwebui-flight-recorder/`, systemd-самописец 5 контейнеров), `AmneziaWG + Privoxy` (`deploy/transport/`), CI `active-ci` (`.github/workflows/active-ci.yml`).
- **Не в проде (отдельные контуры в репе):** `services/broker-reports-gate1-proof/` (замороженный контур Broker Reports / НДФЛ / XML, ручной `broker-reports-ci.yml`) и `deploy/hermes-corporate-v1/` (отдельный задел).

## Контракт актуализации карты

Карта поддерживается в актуальном состоянии как часть PR (см. также корневой [`AGENTS.md`](../AGENTS.md)).

### Когда обновлять
- **Обязательно:** добавлен/снят патч ядра (`deploy/openwebui-patches/`, `deploy/litellm-patches/`), добавлен/удалён Docker-сервис (`compose/`, `services/`), добавлена/перенесена точка расширения OpenWebUI (`deploy/openwebui-*`), либо изменился маршрут данных (воркфлоу, egress/прокси, внешний контур интеграции, контур биллинга).
- **Не обновлять:** обычные багфиксы, тесты, внутренние рефакторинги без смены границ, коммерческие предложения и разовые отчёты.

### Чек-лист для кодового агента
1. В [`docs/architecture-map.html`](architecture-map.html) обновить три места согласованно:
   - DOM-карточку узла (`id="node-<id>"`, `data-id="<id>"`, категория `cat-core` / `cat-patch` / `cat-ext` / `cat-svc` / `cat-infra` / `cat-1c` / `cat-frozen`);
   - описание узла в объекте `NODES` (реальные относительные пути в `paths` для файлов внутри `corp-openweb-ui`; для внешних контуров — `paths: []` и внешние ссылки в `externalRefs`);
   - затронутые маршруты в `WORKFLOWS` (и вкладку `patches`, если менялась зона апгрейда).
2. Синхронизировать Mermaid-схему, таблицу потоков и список патчей в [`docs/ARCHITECTURE_MAP.md`](ARCHITECTURE_MAP.md).
3. Проверить перед коммитом, что:
   - все пути в `NODES.*.paths` реально существуют в репозитории (для внешних узлов `paths` пуст, а ссылки вынесены в `externalRefs`, без секретов, внутренних доменов и приватных админ-роутов);
   - все `from`/`to` в `WORKFLOWS` соответствуют существующим `id="node-..."`;
   - `<script>` в `docs/architecture-map.html` не содержит синтаксических ошибок JS.
4. После слияния PR в `main` workflow [`.github/workflows/pages-architecture-map.yml`](../.github/workflows/pages-architecture-map.yml) автоматически перепубликует `docs/architecture-map.html` на GitHub Pages.
