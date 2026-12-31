# Карта архитектуры и воркфлоу (`corp-openweb-ui`)

Актуальный срез: **OpenWebUI 0.12.2** (`gpt.alpha-soft.ru`).

> **Интерактивная карта на одном листе:** [открыть в браузере (GitHub Pages)](https://kwentin3.github.io/corp-openweb-ui/architecture-map.html) или локально [`docs/architecture-map.html`](architecture-map.html) — там можно переключать 6 потоков данных (включая внешний контур 1С «Нейро-помощник»), подсвечивать зону патчей перед апгрейдом и кликать по любому узлу, чтобы увидеть точные пути в репозитории, внешние ссылки и границы с ядром.

Проект построен по принципу **extension-first**: поверх ванильного `0.12.2` действуют **6 узких патчей ядра** (плюс **1 патч в LiteLLM**), а вся остальная корпоративная логика вынесена в штатные расширения OpenWebUI и соседние Docker-сервисы. Web backport и собственный File/user handoff установлены в production **10.12.2026**, runtime остаётся **0.12.2**; идентичность, отдельная коррекция Brotli-зависимости и границы приёмки — в [реестре патчей](infra-ops/patch-registry.md). Brotli не добавляет core patch или сервис. Интеграция с 1С («Нейро-помощник») работает как отдельный внешний контур через публичный API портала (`POST /api/chat/completions`) без правок ядра OpenWebUI.

**Кандидат HOME, 16.12.2026:** готовится штатный переход на официальный
OpenWebUI0.14.0 (`f8e9e6c`) с нативным исправлением Continue. Исправление PDF-пробы
также уже входит в upstream; его backport исключается из нового профиля.
Существующие доработки сверяются с точной новой версией, данные чатов мигрируют
только на копии. Сохранены прежняя установка и материалы отката0.12.2.
Исходный профиль кандидата содержит семь прежних логических пакетов; отдельные
PDF-probe/Brotli overlays и ставшие штатными части reasoning исключены.
Это подготовка изолированного кандидата, production остаётся на0.12.2.
[Учёт перехода и патчей](infra-ops/patch-registry.md),
[найденные различия](reports/2026-12-15/GOAL623_NATIVE_SOURCE_REFINEMENT.md).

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

    subgraph Patches["6 патчей в production и 2 согласованных кандидата"]
      P1["tool-context-v0.12.2\n(3 backend)"]
      P2["media-upload-v0.12.2\n(2 backend + 2 frontend)"]
      P3["status-position-v0.12.2\n(1 Svelte)"]
      P4["provider-context-v0.12.2\n(default-off debug)"]
      P5["web-pdf-probe-v0.12.2\n(2 backend)"]
      P6["web-file-handoff-v0.12.2\n(2 backend)"]
      P7["provider-response-v0.12.2\n(кандидат #630, не в production)"]
      P8["web-link-metadata-v0.12.2\n(кандидат #623, не в production)"]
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
  Core -.->|"изолированная проверка"| P7 -.-> EBud
  P8 -.->|"кандидат: тот же response / DOM → Documents"| EBud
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

## Обезличивание — внедрение GOAL #623, ещё не включено

На 03.12.2026 постоянный API детектора запущен под systemd на отдельном VPS.
HTTPS, авторизация и восстановление после перезапуска проверены из рабочего
контейнера шлюза. В рабочем LiteLLM guardrail не включён: свежая независимая
проверка распознавания не прошла согласованные критерии; полная пользовательская
приёмка остаётся обязательной. Кандидат использует существующий `CustomGuardrail` и
тонкую адаптацию native-событий обоих API, а отдельный VPS — готовый Presidio
Analyzer API с русскоязычным NER и правилами реквизитов. Продолжение до
пользовательской приёмки согласовано. Постоянная поставка использует штатный
systemd, HTTPS и существующий Compose-владелец шлюза.

В кандидате #654 доверенное внутреннее подключение может получить исходный
текст по явной настройке своего HTTPS-адреса. Guard проверяет фактического
получателя, для остальных подключений применяет защиту к текущему запросу
и видимой истории. OpenWebUI по-прежнему владеет сохранённым чатом, LiteLLM
владеет маршрутом и учётом. Подтверждение ответа связывает вызов с фактическим
режимом. [Настройка подключения](infra-ops/employee-budgets-installation.md#исходный-текст-для-доверенной-внутренней-модели)

В кандидате #662 одна конфигурация Compose задаёт режим WebUI и Gateway.
[Базовый профиль OFF](../compose/openwebui.anonymizer-runtime.compose.yml)
сохраняет Office, проверку стадии Word и читателей сохранённых чатов без
настроек Detector. [Профиль ON](../compose/openwebui.anonymizer.compose.yml)
подключает Guard к тому же каталогу и учёту через штатный `include` LiteLLM.
При расхождении режимов Gateway отклоняет затронутые запросы до передачи модели.
OpenWebUI подтверждает выполненные пары инструментов на том же ходе OFF.
В ON Gateway защищает аргументы и текст ранее подтверждённых результатов.
Исходные картинки предпросмотра остаются в чате. Маршрут 1С сохраняет штатный
API-ключ OpenWebUI, сохранённый чат и плательщика на том же Gateway.
[Переключение и возврат](ops/UPDATE_ROLLBACK_RUNBOOK.md#переключение-защиты-на-стенде-662)

03.12 владелец отдельно согласовал изолированную реализацию
[`provider-response-v0.12.2`](../deploy/openwebui-patches/provider-response-v0.12.2/README.md)
по [#630](https://github.com/Kwentin3/corp-openweb-ui/issues/630).
Кандидат добавляет точку обработки ответа до выдачи/исполнения инструментов и
сохраняет принятый результат инструмента существующим владельцем истории перед
следующим раундом. Серверный адаптер выбирает барьер для конкретного запроса;
бюджеты работают независимо от OFF анонимизации. Изолированный backend-прогон
подтвердил сохранность SQL-результата и контекст следующего вызова после отказа
второго раунда, а также HTTP-очистку. Это не browser/полная gateway-приёмка.
Следующий срез связал Session inventory и завершённые protocol bindings со
штатным auth signer: квитанция идёт в native `provider_specific_fields`, затем
проверяется существующим Filter и сохраняется в Chats. Настоящий gateway HTTP
и native handler/SQL подтвердили CC с потоком и без него и потоковый Responses
на фиксированных внешних ответах. Для непотокового Responses 04.12 владелец
отдельно согласовал сохранение carrier в конвертере: две строки реализованы в том
же пакете provider-response, с pins и условием удаления для каждого файла.
В редакции 04.12 middleware оставался `9fc3dcd8`, router — `7b6278d4`;
квалификация того изолированного образа прошла на пяти actual native вызовах:
текст и tool-call protocol приняты после SQL commit, storage failure и два
terminal-случая остановлены до выдачи. Существующий guardrail
уже останавливает nonstream incomplete/error/refusal до восстановления и receipt.
Финансовая и пользовательская сквозная приёмка этим не подтверждены.
07.12 владелец уточнил: доработка существующего патча не требует повторного
апрува. Принятый review #630 реализован в том же пакете, теперь с тремя
изменяемыми core-файлами: middleware `2fde282e`, main `551ddf47`, router `3f9b13e3`.
Сбор native tool queue предшествует EOF admission; completed emits и эффекты
идут после него. Подписанный terminal требует допущенных аргументов каждого
наблюдавшегося tool slot. Main передаёт приватный признак реального async UI route,
а прежний SQL owner сохраняет admitted partial без второго writer.
Роутер прикрепляет штатный BackgroundTask к native HTTP cleanup; middleware
потребляет callback один раз при раннем отказе и через ASGI/finally.
Штатный installer на exact baseline39 прошёл девять групп, включая upgrade
9fc/7b, idempotence и отказ до записи при drift. Адресный native B прошёл
42 проверки и 14 completion tests без skip; реальный HTTP response закрывается,
shared session сохраняется. Это временный bounded DockerRun с source overlay,
не новый release image, browser или приёмка всего портала. Потеря uncommitted
partial при штатном tasks cleanup после DB failure остаётся явным ограничением.
08.12 source-кандидат того же пакета меняет только middleware на `4e5586d7`:
generic HTTP stream получает собственный private `client-tools-v1` EOF finalizer,
без серверного исполнения возвращённых API tools. Тот же Filter проверяет receipt
каждого объекта и завершение до `[DONE]`; новый parser, buffer, сервис или БД
не добавлены. Native JWT CC JSON принят в `bd609e`, CC stream отказал из-за
отсутствующего completion seam, Responses ×2 не запускались. Эти факты и
прежняя квалификация `2fde282e` не являются приёмкой нового source-кандидата;
его изменённый generic путь квалифицируется отдельным результатом.
Source-кандидат прошёл 11 локальных installer/native-AST групп и пять адресных
completion units. Затем native `52821e` принял 57 проверок обычного JWT HTTP:
CC/Responses × JSON/SSE, четыре ephemeral operation, полный контекст,
восстановленные text/tool arguments, ID/usage/terminal, отсутствие Chat writes
и серверного исполнения API tools. Stream usage запрошен штатным opt-in;
Responses converter удаляет CC-only параметр и сохраняет native response usage.
Exact gateway760/stocka621 с owned source overlay, внешние leaves фиксированы;
production, paid model и direct `/openai/responses` этим не квалифицированы.
Кандидаты служебных Tasks и API без сохранённого чата используют тот же codec,
auth signer и carrier. Service Pipe проверяет actor/chat/call/model/task до
возврата служебного результата. Для API сервер создаёт operation UUID;
существующий адаптер проверяет actor/operation/call/model и принимает квитанцию
только в состоянии текущего запроса, без фиктивных Chats/message IDs и записи
истории. В обоих случаях carrier удаляется перед выдачей результата. API не
получает права серверного исполнителя; неизвестный входной encrypted reasoning
отклоняется до конвертации без переписывания. В изолированной native среде
приняты четыре Service Tasks и 13 API-сценариев с фиксированными внешними
ответами. Дополнительные четыре TCP HTTP-сценария прошли через штатную
авторизацию API-ключа без подмены auth: изолированный admin и явно включённая
endpoint policy, с фиксированными provider/detector/financial leaves.
Production policy, обычный пользователь и конечная приёмка на портале ещё не
подтверждены. Включение остаётся OFF.

Локальный кандидат восстановления сохраняет зашифрованный пакет соответствий
и точных исходных аргументов через тот же carrier и атомарную запись квитанции
в `Chats.meta`. `Session` остаётся единственным владельцем отображения и
воспроизведения; стандартный Fernet использует существующий секрет только
шлюза. OpenWebUI хранит непрозрачный пакет. При следующем запросе существующий
native history owner читает его с ACL и подписью, внутренний metadata carrier
проверяется и удаляется custom auth до Logging/provider, а guardrail
восстанавливает Session. Бюджет карты и raw replay остаётся 4 MiB, call JWT —
512 KiB, остальные provenance JWT/receipts/opaque IDs — 64 KiB; отдельный внутренний bulk ограничен 6 MiB. Для API без чата, Tasks и
community inner loop этот saved-chat режим не включается.
Копии метаданных primary и штатного internal child привязываются к существующему
проверенному root-контексту; дочерний чат сохраняет собственные IDs.
Native primary приёмка подтвердила настоящий перезапуск, TTL и eviction:
усечённая история, пропуск известной компании детектором, точные raw JSON и
падежи, сохранность выданного opaque state и запись пакета до выдачи. Подмена
аргументов/пакета/actor/root и неизвестный opaque state остановлены до провайдера;
ошибка хранения не выпускает защищённый ответ. Provider/detector/financial
leaves фиксированы. Отдельный focused OFF-сценарий подтвердил завершённый чат
без нового checkpoint в wire/SQL; прежний observer-interfered результат сохранён.
Native child и конечная приёмка портала ещё не пройдены.
Неизвестное legacy opaque состояние не считается безопасным; отказ не удаляет
историю/reasoning.
Источники, условия и границы приведены в
[отчёте восстановления](reports/2026-12-04/GOAL623_SAVED_HISTORY_RECOVERY.md).
Новый сервис, база соответствий и парсер потока не
добавляются. Кандидат не установлен на рабочем портале; изолированная проверка
не заменяет приёмку качества, всего каталога и конечных пользовательских сценариев.

```mermaid
flowchart LR
  I["Native tool / Skill owners\nserver registry / Config / ACL"] -.->|"signed public_schema · фактическая схема"| G
  I -.->|"signed public_skill · source fragment"| G
  G -.->|"только точный строковый выбор current signed enum · native ACL"| I
  G["CustomGuardrail LiteLLM\nкандидат, защита портала OFF"] -->|"динамика / неизвестное → HTTPS /analyze + bearer"| A["Отдельный VPS · systemd активен\nPresidio + готовый NER"]
  G -.->|"inventory + Fernet checkpoint → signer/carrier"| R
  R["provider-response-v0.12.2\nизолированный кандидат"] -.->|"квитанция + opaque packet · атомарно"| H["OpenWebUI Chats\nштатная история и инструменты"]
  H -.->|"ACL + signed digest / schema roles + Office inventory → metadata"| G
  H -.->|"whole-field ref той же File/SHA"| O
  G -.->|"finalize intent → Session replacements"| H
  O["Existing Office API\nwhole-field ref / native query + set"] -.->|"typed response schema + динамические данные результата"| H
  R -.->|"кандидат Tasks / unsaved API"| Q["Service Pipe / request state\nприём без фиктивной истории"]
```

**Кандидат20.12 — выбор из native-каталога.** Тот же Guard/Session маскирует динамический каталог перед LLM и восстанавливает только точный строковый элемент текущего подписанного enum разрешённому штатному инструменту. По решению владельца инструмент может передать этот выбор своему сервису; остальные аргументы сохраняют прежние правила. Следующий обычный модельный ход снова защищает историю и результаты. JSON внутри текстового description обрабатывается как данные, настоящие ключи schema/arguments не переписываются. Нового сервиса, маршрута или владельца соответствий нет; приёмка кандидата и production ON остаются отдельными.

Исходники: [`deploy/litellm-anonymizer/`](../deploy/litellm-anonymizer/),
[`services/anonymizer/`](../services/anonymizer/),
[`deploy/anonymizer/`](../deploy/anonymizer/),
[`compose/openwebui.anonymizer.compose.yml`](../compose/openwebui.anonymizer.compose.yml).
Измерения и непринятые границы: [отчёт этапа 1](reports/2026-12-02/DATA_ANONYMIZATION_STAGE1.report.md).
Кандидат SM использует тот же `/analyze`: native guardrail/DetectorClient передают
структурный `source_kind=json_key`, а detector применяет штатные NoOp-артефакты
только к изолированным ключам. В обычном тексте один нейросетевой PERSON —
ruBERT-tiny2 INT8 на ONNX Runtime CPU внутри существующего SlovnetRecognizer;
нативная грамматика Natasha, spaCy SM для NLP/ORG/LOC и RF/field/address
сохраняются. NoOp-ключи сохраняют исходный путь Slovnet; локальные повторы
компании дают буквальные privacy-маски без объединения
участников. Исторический development seen-v3: 134/134, отрицательные 0/67,
extra 0,73455%; это не текущая приёмка. Последний независимый v11 — FAIL:
реквизиты 49/53, identity 53/53, extra 1,63%. После ограниченной доработки тот же
seen-v11 прошёл106/106, реквизиты53/53, extra0,052%, controls0; это не новая
независимая приёмка. Первый новый independent FINAL на231:114/117, RF53/55, identity61/62, extra2,05% — FAIL. Raw/gold/критерии сохранены; причинные исправления отдельного кандидата не переименовывают этот итог.
Production/OFF не изменены. Исходная линия и pins — в
[отчёте кандидата](reports/2026-12-05/GOAL623_SM_NATIVE_QUALITY_CANDIDATE.md).
**Source-кандидат13.12:** настроенные серверные builtin/Office Tool Server
schemas и постоянный протокол доверенные; SHA релизов/байткода, ручной список
CLI-глаголов и версионные URN для их допуска сняты. Signed digest по-прежнему
связывает роль с фактической advertised schema. Skill ACL/current snapshot
дают компактный locator фрагмента уже имеющихся native instructions; второй
canonical RO artifact/bind больше не нужен. Динамические аргументы, URL origin,
данные/ACL/stage/version/source SHA проверяются прежними владельцами.
Office API публикует typed cached-draft branch и проверенный `cached_text_only`;
WebUI читает текущий native File ID напрямую, независимо от80других вложений,
и связывает результат с actor/chat/реальными байтами. Прежний ручной XPath/XML
проверяющий код в WebUI удалён: смысл этой операции остаётся в Office `docx_text`.
Session пишет полный v2 snapshot активной ветки; native parent chain выбирает
нужную историю без повторов накопительной карты и без усечения model context.
Office API+WebUI/proxy+native OpenAPI refresh поставляются вместе; старый cached
schema может оставить raw-set→ORG отказ. Native history adapter и v2 reader/writer
также обновляются совместно; rollback сохраняет совместимый reader для выданных v2.
В защищённом Office-режиме действующий native Filter прямо выдаёт те же две
служебные инструкции, которые добавляет сам. Existing issuer передаёт их точные
позиции одним bounded signed context; Guardrail сохраняет их вместе с public Skill.
Динамическое описание Skill и рабочие данные остаются под NER, без whitelist слов
и доверия роли целиком. Закрытый native прогон13.12 сохранил обе инструкции,
полный контекст3ролей/40tools и controls;20 проверенных вымышленных PII скрыты,
обычная дата договора сохранена. Это не ответ реальной LLM или готовый документ.
Image inputs не менялись: согласованно обновляются существующие mounts и native
Function; native anonymizer_workflow=True нужен для локальной финализации.

**Текущий source-кандидат19.12:** в существующем Office batch модель выбирает
целое поле той же обезличенной версии файла вместо перепечатывания меток.
Office owner читает его штатным query и переносит штатным set; WebUI проверяет
actor/chat/File/SHA. При финализации WebUI связывает фактические метки файла
с тем же подписанным разрешением операции, а Gateway Session формирует замены
из своей карты. Карта и ключ не передаются Office или модели; существующие
default-sync, Files и admission до effects сохраняются. Нового сервиса,
хранилища или исполнителя нет. Анонимизатор не выбирает юридические роли
и не исправляет смысловые ошибки LLM. Общий raw-кеш адресных фрагментов снят;
прежние cached speedups не являются замером этого исходника.
Это локальный кандидат: реальный договор/Word/Mini и полный SLA ещё не приняты.
Обновление OpenWebUI0.14 и выпуск анонимизации принимаются раздельно;
production privacy остаётся OFF.

**Исходное исправление14.12:** подписанное разрешение существующего Office owner связывает только POST /v1/officecli/skills/load с фактической native-схемой. В stateless Responses без opaque ровно один уже открытый селектор skill передаётся внутреннему OfficeCLI; snapshot хранит его masked-проекцию и digest фактически выданных аргументов. Поданная метка не расшифровывается, path/дополнительные поля не получают допуска; значения документов и следующий LLM-контекст сохраняют прежнюю защиту. Каталог имён и новый владелец состояния не добавлены. Живая приёмка документа после исправления ещё не выполнена.

**Текущий source-кандидат15.12:** те же владельцы сохраняют полный native
Search/Fetch result под существующей подписью; выбранный URL допускается по его
структурной позиции без второго списка из512хешей. Office final связывается с
точным masked-источником и его SHA для следующей правки; посторонние generic File
IDs не выбирают draft. Штатный spaCy SpanRuler передаёт роли/заголовки существующему
владельцу полей; seen extra0,231% при121/121 скрытых фрагментах. Неиспользуемый
dependency parser отключён штатно. Первый PDF18,686s и следующий18,403s ещё не
закрывают SLA; удаление адресного разбора отвергнуто из-за пропуска реквизитов.
Нового сервиса, модели, межходового кеша или состояния не добавлено; metadata
core-патч не менялся. Живые Research/DOCX/Mini, полный SLA, CI и production enable
остаются отдельными незакрытыми пунктами. [Результаты и границы](reports/2026-12-15/GOAL623_NATIVE_SOURCE_REFINEMENT.md).

Source/integration acceptance, image и живой пользовательский путь различаются;
production privacy OFF. Последующие срезы06–07.12 — **историческая квалификация**,
а не действующее требование старых SHA/URN/дублирующего Skill bind.

Продолжение 06.12 сохраняло роль схемы у существующих владельцев: native JSON
Schema определяет служебные keyword-позиции и допустимые type-enum значения.
OpenWebUI issuer получает родные forwarded-session header aliases из actual
executor/OpenAPI/config, а публичные dispatch names — от stock builtin либо
зарегистрированного Office owner; произвольные external names не освобождаются.
Кандидат public Skill body использует ту же подписанную границу: native Skills
ACL/active/current version и snapshot → issuer `public_skill` → configured auth
→ Guardrail/Session. Разрешён только вручную проверенный `artifact-workflow`
body `c3abf177`; gateway читает тот же canonical artifact через read-only bind.
Signed body SHA, current native Skill version и ACL связывают reviewed body;
consumer требует ровно один native system/developer/instructions slot с этим
body и отсутствие raw/decoded копий в любых иных слотах. Whole-system hash и
проекция изменяемого профиля не нужны: квалифицирован только неизменный body,
он исключается только из NER и пополнения Session. Wrapper,
метаданные, профиль, история и динамические вставки остаются NER, полный вход
модели и его порядок сохраняются. Missing/stale/foreign/changed/duplicate или
untrusted-role binding возвращает обычный NER. Native rendering профиля/advisory
остаётся со своими владельцами; изменение окружения не разрешает раскрывать
новые байты. Новый core не нужен. Body-only native34 и полный UI NoNN109/3calls
прошли. Real3 подтвердил body exclusion на9calls, полные context/schema/SQL и
whole-turn13,189s≤15. Исходный run exit1/stale42 сохранён, count constraint
исправлен на равенство actual native prepared/wire. Адресный40aac сохранил
три after-measure warmup native rows; те же tail comparisons на immutable
evidence положительны. Но его whole-turn15,044911s>15 — SLA FAIL без округления
и без переписывания run. Это ограниченные положительные факты, не устойчивый
SLA или полный PRODUCT PASS;
production privacy OFF. Предыдущие 109/292 checks и SLA FAIL 20,402 s сохраняются.
Минимальный `schema_roles` передаётся в уже подписанном контексте. В кандидате
07.12 разрешение `public_schema` отделено от публичного dispatch name: issuer
проверяет actual registry/function identity, каноническую native-схему и отдельно
квалифицированный источник конкретной версии. Разрешены stock builtin source
`e0902387` образа `a621` и четырёхполевые контракты OfficeCLI 1.0.152 из raw native
Config `connection.spec`: текущий export `71f577a6` / UTF-8 canonical `a5f90273`.
Предыдущие `5d85f39e`, v1 `9eaa3e7b` и v2 `c3c025db` не дают разрешения
текущему cache-only flow. Native export14 и три source-unit new/old/altered
проверены на текущем producer; актуальная native UI39 qualification ещё впереди.
Actual issuer/Google wire исторического v1 подтверждены r4: 434 Office occurrences в 31 scopes,
пять Gemini-профилей в обоих режимах с сохранёнными singletonenum constraints.
Неизменный v1 text-catalogue/Task union включает 36 положительных основных
сценариев, шесть Tasks и 12 ожидаемых отказов; два API policy controls отдельно.
Task6 проверил native history/title/Tags, SQLite/Socket, восстановление Session
и текущий Terra buffered transport. Предыдущие 11/7/9 и 3-user окна ниже
сохраняют собственные привязки. Текущий Office прошёл реальный File/CLI процесс:
71 значения/defaults, fldLock, download/attachment и локальный HTML-просмотр.
Уникальные XPath без [1] проверяет прежний DOM owner; полные согласованные
tblLook flags и val сравниваются как равнозначные, прочие Word parts сохраняются.
Audit LastModified может обновляться. Это технический вход; реальная LLM,
native parent/child с NER/Session, Word/F9 и весь продукт ещё не приняты.
Native loader меняет display-info загруженного OpenAPI; поэтому отдельно требуется
совпадение digest native-converted/cleaned операции raw source, loaded owner и
фактической advertised schema. Изменение версии требует повторной
квалификации; клиентский флаг или пересчитанный caller hash разрешения не дают.

Existing custom auth связывает подписанное разрешение с digest полей `name`,
`description`, `parameters`, `strict` фактического payload. Guardrail повторно
сверяет digest фактической схемы в native translator и исключает из NER только эти четыре
поля разрешённой неизменной статики; соответствия из неё не создаются в Session.
Весь контекст модели сохраняется. Дополнительные поля wrapper/function, неизвестные,
изменённые или смешанные схемы, пользовательский JSON, инструкции, история,
аргументы и результаты инструментов остаются под защитной обработкой. Origin и
`name=True` сами по себе не разрешают раскрытие документации. Новый реестр слов,
сервис, БД или core patch не добавлен; защита портала OFF, весь продукт не принят.
Владельцы границы: [native issuer](../deploy/openwebui-budgets/anonymizer_native.py)
→ [подписанный контракт](../deploy/openwebui-budgets/provenance.py)
→ [guardrail consumer](../deploy/litellm-anonymizer/guardrail.py).
Тот же Office HTTP owner описывает pinned Word1.0.152/view/text response
типами Pydantic, сохраняя исходные значения и дополнительные ключи. Native issuer
получает структурные позиции только из actual registered executor/OpenAPI;
existing execution receipt связывает их с actor/root, аргументами, source File SHA
и точным result text SHA. Existing Chats/history owner сохраняет эту привязку
вместе с checkpoint; после восстановления проверяются ACL и неизменность файла.
Guardrail освобождает только доказанные позиции ключей, а значения, неизвестные
ключи и same-shaped пользовательский JSON остаются под NER. Projection имеет
размер схемы, не числа элементов документа; anyOf/oneOf дают только общие позиции.
Это изолированный кандидат, actual child→готовый Office-файл ещё не принят.
При сохранении модельного tool call тот же проверенный native owner/full-schema
digest подтверждает объявленные корневые ключи аргументов. Source-кандидат HTTP DTO
публикует все 14 batch-глаголов pinned OfficeCLI1.0.152, включая штатный alias `op`
и исходный регистр, через стандартный enum. Это тонкое представление существующего
`ExecuteBatchItem`, а не второй исполнитель или словарь исключений NER.
Тот же signed `public_schema`/digest и текущий checkpoint producer разрешают
Guardrail вывести только конечные значения `command`/`op` из versioned batch DTO.
Эти точные позиции сохраняются при request projection, выдаче аргументов и raw-call
admission. Пользовательский JSON, XML/text/path и неизвестные поля остаются под NER;
неизвестный verb, foreign source и drift схемы разрешения не получают. Session хранит
прежний encrypted raw call без нового состояния разрешений. Protocol descriptor
публикуется после успешного приёма raw call. Новый DTO требует квалифицированного
Office image/OpenAPI export; старый image/schema pin не разрешает новую схему.
Existing Word batch API дополнительно описывает уже поддерживаемый body find/replace
типизированным вариантом с public `$id`, const и эквивалентным singleton enum;
Literal validation/legacy JSON сохраняются. Google Schema теряет const, но
сохраняет enum; новый producer не требует патча provider adapter. Это ещё
не разрешение обхода для path values и не новый исполнитель; конечные verb values
имеют отдельную описанную выше привязку к approved batch DTO.
Новый Office-кандидат резервирует только точную DOCX batch-форму raw-set/plain-w:t
для существующих FORMTEXT cached nodes. Actual source targets и сохранение
метаданных/других Word parts проверяет прежний docx_text owner до публикации File.
Native issuer выдаёт masked-preview authority только свежему qualified producer
с прежними actor/root/File SHA и masked/approved baseline; generic raw-set её
не получает. Точный последний fldLock оставляет исходные defaults; legacy
finalization сохраняет прежнюю синхронизацию defaults.34 локальные behavior checks
и native schema export14 пройдены; новый issuer/Google wire, CLI-файл и
ordinary model/user acceptance остаются непроверенными.
Первое настоящее SM+Slovnet-окно с 18 tools остановилось до провайдера на
служебных schema keys; после адресного исправления и включения issuer в qualification
fixture Workspace/continuation прошли за5,88/5,25 s, три независимых сотрудника —
за13,13–13,32 s без ошибок. Это bounded semantic PASS с fixed внешним provider,
не качество реальной LLM, не приёмка полного UI с 42 tools и не whole-turn p95/SLA.
Кандидат 07.12 прошёл 7 новых native consumer-проверок; после исправления
Office source binding — 11 issuer/claims. Прежние 9 history/saved-origin PASS
сохранены. Native rehearsal04f/real3-user a002 относятся к synthetic-native-stream
fixture: текущий supports_native_streaming=False там отсутствовал.
После сохранения actual-mode полей native rehearsal3ee прошёл 105 проверок:
42 tools / 39 public roles, Responses upstream без stream (effective False),
полный JSON → штатный native SSE. Real HTTPS494/SM838 окноc7b8 прошло 287 проверок
трёх ordinary Auth/SID/roots: полный контекст с 42 tools,
native completion 10,66–11,29 s (wall 11,290690 s),
30 Detector HTTP / 29343 символа, все 200. Утверждённые описания не уходят в NER.
Это plain-text route/latency PASS; браузер, Office effects, реальная LLM,
p95/SLA и весь продукт ещё не приняты. Собственные временные ресурсы убраны.
Последовательный HTTPS baseline отдельного текста 1,398/4,992 s
не является p95 всего чата. Подробности и границы — в
[отчёте связного маршрута](reports/2026-12-06/GOAL623_WORKSPACE_REAL_RUNTIME.md).
Целевой охват — весь чатовый каталог; OCR и Research имеют согласованные
исключения по операции. Их доверенная привязка дорабатывается. Владелец принял
внешний просмотр обезличенного Office-макета с локальной финализацией и передачей
готового файла сотруднику; обычные изображения допускаются оригиналом с явным
предупреждением. PNG восстановленного Office-документа общего обхода не получает.
Действующие маршруты на основной схеме выше сохраняются до рабочего включения.

Кандидат Office с `native_corporate_delegation=false` по умолчанию использует
существующий guard корпоративного Tool: при включении он передаёт задание
штатному foreground `subagents.delegate`, а историю ведёт настоящий child Chat.
Рабочая модель выбирается прежним Tool DEFAULT_MODEL; native main загружает её
инструкции, Tools и закреплённый Skill. Родительские prompt/params не заменяют
профиль специалиста. Изолированный Responses stream подтвердил собственные child
IDs, root-подпись, SQL-историю и возврат результата/ошибки родителю. Phase 1 через
настоящий gateway/consumer/Chats приняла corporate, parallel, child503 и saved
API/no-SID (15 fixed provider calls; Office IO — fixture). На портале кандидат
не включён; реальный OfficeCLI/File artifact ещё не принят. Evidence — в
[корпоративной библиотеке](infra-ops/corporate-template-library.md).

Тот же default-OFF кандидат вне шаблонного Office scope переводит оба exposed
метода existing `corporate_document_delegation` (`run_sub_agent` и
`run_parallel_sub_agents`) на stock delegate. Выбор — только exact cached bound
Tool, а не имя функции. Generic prompt не требует шаблона; сохраняются прежний
выбор worker, selected Tools/exclusions, Skill pins, файлы и native actor/root.
Parallel использует штатный delegate и `asyncio.gather` с прежним порядком и
per-task error contract. Подписанная операция delegate допускает prompt и
локальную текстовую метку description каждого задания; control fields права
раскрытия не получают. Inner community RAM loop в выбранной ветви не запускается.
Native Config владеет concurrency и лимитами: isolated candidate использует
12 итераций и 30000 символов summary; global production config не изменён.
Existing release operator предлагает явный `apply --native-corporate-delegation`
с прежними backup/readback/rollback; global builtin enable=false сохраняется.
Native Workspace profile владеет builtin settings; legacy ENABLE_* Tool valves
этой native ветвью не управляют. Native gateway/child phase 1 принята с fixed
LLM/detector/financial/Office IO leaves; реальный Office-артефакт остаётся phase 2. См.
[активацию и границы кандидата](infra-ops/corporate-template-library.md#generic-native-child-candidate).

В текущей изолированной приёмке09.12 используется исходный community loop
на6331070, а не предыдущая ветвь native delegate. Actual worker сохраняет
полные инструкции,14941-character guide,71commands и14Office schemas.
Выявлен разрыв: utility completion обходит response consumer #630; одних
signed actor/root claims недостаточно перед выполнением команды.
Минимальный source-кандидат
[`sub-agent-provider-response.patch`](../deploy/openwebui-tools/sub-agent-provider-response.patch)
добавляет в maintained Tool вызов существующих #630 response helpers до возврата
choices. Cost Filter разрешает saved checkpoint только квалифицированному
cached Tool consumer в активном контексте того же Request/metadata/Task/send;
привязка снимается finally. Native receipt owner проверяет terminal/checkpoint
и сохраняет их через штатный Chats SQL до effects. Нет нового протокола,
writer, service, DB или core patch. Maintained source собирается upstream
release builder; generated Tool вручную не поддерживается.
Этот путь ещё не квалифицирован полным Office-прогоном; production OFF,
предыдущие native-child proofs относятся к своей отдельной ветви. См.
[границы stock-кандидата](infra-ops/corporate-template-library.md#stock-community-response-candidate).

## Зона апгрейда (все патчи ядра)

Полные условия снятия и хэши ведутся в [`docs/infra-ops/patch-registry.md`](infra-ops/patch-registry.md).

1. **OpenWebUI `tool-context-v0.12.2`** (3 backend-файла) — reasoning/картинки из tool-results и проекция длинных call/result ID (>64 символов).
2. **OpenWebUI `media-upload-v0.12.2`** (2 backend + 2 frontend-файла) — лимит вложений на сообщение и same-ID media handoff в UI.
3. **OpenWebUI `status-position-v0.12.2`** (1 Svelte-файл) — позиция статуса `after_content` под ответом.
4. **OpenWebUI `provider-context-v0.12.2`** (1 router seam, выключен по умолчанию) — операторская запись финального JSON-запроса к провайдеру.
5. **OpenWebUI `web-pdf-probe-v0.12.2`** (2 backend-файла, production с 10.12.2026) — точный backport [upstream #32523](https://github.com/open-webui/open-webui/pull/32523), commit `a5942da0a264b4e97a5d6a18adea7d4fcbfc275a`: заголовки `WEB_LOADER_HEADERS` и SSL пробы; штатно в 0.12.3. Снять после выбора upstream release с fix и квалификации реального веб-PDF. Привязку веб-файла к Luna OCR не меняет.
6. **OpenWebUI `web-file-handoff-v0.12.2`** (2 backend-файла, production с 10.12.2026) — собственный native File/user handoff и узкий PDF-header guard; [bundle](../deploy/openwebui-patches/web-file-handoff-v0.12.2/README.md). Снять только после квалификации эквивалентного upstream Files/user/processing; наличие #32523 в 0.12.3 недостаточно.
7. **LiteLLM `positive-floor-v1.105.1`** (`floor.patch`) — защита месячного сброса счётчика от старого cached DB floor.
8. **Изолированный кандидат OpenWebUI `provider-response-v0.12.2`** (3 backend-файла) — response/checkpoint/EOF middleware, private route contract в main, carrier и native HTTP cleanup в router. Installer/native B/completion прошли в bounded source-overlay контейнере; на рабочем портале не установлен.
9. **Согласованный кандидат OpenWebUI `web-link-metadata-v0.12.2`** (1 backend-файл, +20/−3) — тот же response/DOM возвращает final URL/href через native Documents. Research-адаптер вызывает прежний async helper с настоящим user, сохраняя native Files/OCR и file_id каждого источника. Четыре adapter units, actual pinned helper/loader fixture и 12 handoff failure/cancellation checks PASS. Точный diff `22d2a62e` отдельно разрешён владельцем 12.12, подключён к существующим сборке/context/active-ci; образ/UI ещё не приняты, в production отсутствует. [Diff и условия снятия](../deploy/openwebui-patches/web-link-metadata-v0.12.2/README.md).

## Что на хосте и что заморожено

- **Хост:** `Flight Recorder` (`deploy/openwebui-flight-recorder/`, systemd-самописец 5 контейнеров), `AmneziaWG + Privoxy` (`deploy/transport/`), CI `active-ci` (`.github/workflows/active-ci.yml`).
- **Не в проде (отдельные контуры в репе):** `services/broker-reports-gate1-proof/` (замороженный контур Broker Reports / НДФЛ / XML, ручной `broker-reports-ci.yml`) и `deploy/hermes-corporate-v1/` (отдельный задел).

В стендовом варианте LiteLLM 1.105.1 для GOAL #654 [сохранение привязки при отказе Responses](../deploy/litellm-patches/stream-usage-v1.105.1/responses-failure-scope.patch) переносит уже проверенный личный owui_budget в штатную строку отказа после передачи провайдеру. Метаданные запроса провайдера и штатный учёт LiteLLM сохраняют свои роли. [Условия снятия](infra-ops/patch-registry.md).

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
