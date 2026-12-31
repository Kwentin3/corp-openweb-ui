# Реестр патчей

Базовый срез 12.11.2026; статус web backport/handoff и Brotli обновлён 10.12.2026.
Подробно учтены LiteLLM-патчи GOAL584, подготовленные
и проверенные в исходном/стендовом объёме; ниже добавлен ограниченный перечень
существующих OpenWebUI 0.12.2 overlays по текущему source buildpath. Это не
подтверждение установленного production. Текущая приёмка — в [записи GOAL584](employee-budgets-goal584.md),
порядок установки и отката — в [инструкции](employee-budgets-installation.md).

Версии, base image digest, base revision, исходные/итоговые SHA256 и лицензии
принадлежат указанным ниже manifests. Здесь они повторно не ведутся.
Builder — [build_native_floor_image.py](../../scripts/goal584-budget-proof/build_native_floor_image.py),
проверка floor identity — [native_floor_identity.py](../../deploy/litellm-patches/positive-floor-v1.105.1/native_floor_identity.py).

Выбранный production-профиль после решения пользователя 11.11.2026 — штатный
учёт LiteLLM, variant `positive-floor-v1.105.1`. Только floor.patch сохраняется
для исправления месячного сброса. Ни raw-usage.patch, ни core-cancel.patch не
включаются: специальная блокировка из-за неподтверждённой Usage отменена,
её callbacks не регистрируются. Указанные ниже stream-квалификации и условия
снятия относятся к прежнему строгому стендовому контракту; это исторические
сведения, а не обязательство переносить эти patches в production. Решение
не означает, что новая сборка уже установлена или принята на рабочем сервере.

| Патч / версия | Зачем нужен и граница | Upstream на дату среза | Квалификация и условие удаления |
|---|---|---|---|
| [positive-floor-v1.105.1](../../deploy/litellm-patches/positive-floor-v1.105.1/manifest.json), [floor.patch](../../deploy/litellm-patches/positive-floor-v1.105.1/floor.patch); LiteLLM 1.105.1 | Положительный cached DB floor может поднять уже обнулённый календарным reset live counter. Повторно читает DB перед таким повышением через существующий reseed lock; затронуты только `get_current_spend` и `_authoritative_floor_spend`. | Точная замена **UNCONFIRMED**. [PR #40940](https://github.com/BerriAI/litellm/pull/40940) открыт, не merged: invalidation key/user/team caches и retry Redis reset. Это связанный reset/cache defect, а не доказанная замена данного floor fix. | Сохранена ранее принятая независимая floor-проверка; идентичность — manifest и builder. Удалять после выбора точного stock release/image и воспроизведения completed-reset → next admission без восстановления старого floor, с сохранением обычного положительного floor и защиты manual reset. Патч явно не закрывает DB read, начатый до календарного reset, который не записал marker. |
| [stream-usage-v1.105.1](../../deploy/litellm-patches/stream-usage-v1.105.1/manifest.json), [raw-usage.patch](../../deploy/litellm-patches/stream-usage-v1.105.1/raw-usage.patch); LiteLLM 1.105.1 / OpenAI SDK 2.33.0 | Request-local признак исходной CC SSE Usage до SDK/stream normalization: отсутствующая/некорректная Usage отличается от полного явного нуля. Используется существующий SDK stream/constructor; денежный расчёт остаётся native. | Точная замена **UNCONFIRMED**. Открытый [issue #37992](https://github.com/BerriAI/litellm/issues/37992) описывает замену explicit zero локальной оценкой при disconnect. Он близок по симптомам, но не подтверждает сохранение raw evidence на SDK boundary. | SDK/component evidence actual42807487227 и native acceptance actual42825996133 перечислены в записи GOAL. Удалять после проверки конкретного stock image/SDK на raw omitted/null/invalid/explicit0/nonzero и нормальном/ошибочном/отменённом завершении; normalized zero или успешный API-вызов сами по себе недостаточны. |
| Тот же [stream manifest](../../deploy/litellm-patches/stream-usage-v1.105.1/manifest.json), [core-cancel.patch](../../deploy/litellm-patches/stream-usage-v1.105.1/core-cancel.patch); LiteLLM 1.105.1 | Передаёт отмену фактического CC generator в общий native cleanup; deferred post-call guardrail проверяется перед partial success, а при отсутствии success вызывается failure hook с тем же Logging evidence для CustomGuardrail. Targets и изменённые функции задаёт manifest. | [PR #33736](https://github.com/BerriAI/litellm/pull/33736) merged 17.07.2026: штатная partial-disconnect billing основа уже существует. Открытый [PR #49715](https://github.com/BerriAI/litellm/pull/49715) предлагает detached drain до полной provider Usage; это другое поведение. Точная замена всего нашего lifecycle delta **UNCONFIRMED**. | Actual42825996133: upstream HTTP200 → cancel до первого chunk/Usage → одна native failure row → reader unknown → адресная блокировка; повтор без второго dispatch. Удалять после той же наблюдаемой lifecycle-проверки на конкретном stock release, включая partial output и отсутствие дублированного учёта. |
| [responses-failure-scope.patch](../../deploy/litellm-patches/stream-usage-v1.105.1/responses-failure-scope.patch), [stream manifest](../../deploy/litellm-patches/stream-usage-v1.105.1/manifest.json). LiteLLM 1.105.1, кандидат #654 | После передачи личного Responses-запроса провайдеру штатная строка отказа сохраняет подписанную привязку owui_budget. Девять полей сверяются с проверенным контекстом действующей авторизации и нативным плательщиком. Метаданные запроса провайдера остаются отдельными. Статус, сведения об ошибке, usage и запись в PostgreSQL принадлежат штатному LiteLLM. | Закреплённый [upstream writer](https://github.com/BerriAI/litellm/blob/d665dc1a6315847fcad6cc2c1264ceb47c06abce/litellm/proxy/hooks/proxy_track_cost_callback.py#L211-L236) переносит из logging-метаданных только сведения о Guard. Эквивалентная upstream-версия не квалифицирована. | В R26 после response.failed была одна строка штатного учёта с верным сотрудником и ключом, но без привязки. Снять после проверки конкретного upstream-образа на одну строку отказа с точной привязкой, прежними полями учёта и отдельными метаданными тела запроса. Допуск без проверенной привязки и другие маршруты должны сохранить прежнее поведение. |

`stream-usage-v1.105.1` — составной стендовый вариант поверх неизменённого floor
patch. Его manifest связывает floor manifest, пять native targets и восемь SDK
files. Stock tag без этих проверок не равен принятому составному артефакту.
Deployment и платные provider calls этой записью не разрешаются.
Подготовленные [upstream drafts](../reports/2026-11-10/GOAL584_LITELLM_UPSTREAM_DRAFTS.md)
содержат ограниченные воспроизведения; они ещё не опубликованы.

## Что проверено upstream и пределы поиска

Использован GitHub plugin, только официальный `BerriAI/litellm`: семь адресных
поисков issues/PR (`budget reset stale spend`, `budget reset cache`,
`streaming usage missing`, `streaming disconnect partial spend`,
`"spend_db_floor"`, `streaming "usage" "zero" "missing"`,
`disconnect "guardrail"`), до пяти результатов на запрос; затем одно адресное
code lookup `_authoritative_floor_spend` и чтение ближайших issues/PR/source.
Это ограниченный поиск, не доказательство отсутствия другого upstream fix.

Issue #37992 прочитан со state `open`; PR #40940 и #49715 — `open`,
`merged=false`; PR #33736 — `merged=true`. Первый fetch #40940 вернул Internal
error, повтор успешно прочитал метаданные и diff. Дополнительно найденный
[PR #47721](https://github.com/BerriAI/litellm/pull/47721) остаётся unmerged и меняет
integration assertions, поэтому не считается заменой lifecycle patch.

Прочитаны текущие [OpenAI request owner](https://github.com/BerriAI/litellm/blob/main/litellm/llms/openai/openai.py)
и [common request processing](https://github.com/BerriAI/litellm/blob/main/litellm/proxy/common_request_processing.py):
blob SHA `f330d7fc6d4716e82b8de9c0e756683a735de77f` и
`9e2b49ef6928375c85faf9c086a412c0eee6e081`. Эти исходники отличаются от
проверенного 1.105.1: текущий OpenAI owner использует `post`/`raw_response.parse`,
а partial disconnect по-прежнему собирает response и вызывает success dispatch.
Более новый код требует своей квалификации; чтение `main` не доказывает поведение
выпущенного image. Отдельный SDK upstream fix и полный latest-release replay
не проверялись. Внешних issues/comments/PR не создано.

## Согласованный изолированный кандидат OpenWebUI #630 — 03.12.2026

Владелец явно разрешил реализацию и проверку в изолированной среде:
«Да, реализовать и проверить изолированно». Разрешение не включает установку
патча или включение защиты на рабочем портале. 04.12 владелец отдельно разрешил
изолированно реализовать и проверить +2 строки сохранения native carrier в router.
Это часть того же пакета, не новый installer/слой. Production сохраняет четыре
прежних OpenWebUI overlays; существующий пакет теперь сопровождает три backend-файла
(в текущем refinement изменены все три уже принадлежащих пакету файла ядра).

| Пакет | Подтверждённый пробел и граница | Квалификация и удаление |
|---|---|---|
| [provider-response-v0.12.2](../../deploy/openwebui-patches/provider-response-v0.12.2/README.md), [manifest](../../deploy/openwebui-patches/provider-response-v0.12.2/manifest.json) | Тот же пакет, три изменённых файла ядра: middleware `2fde282e` владеет EOF до effects и SQL-first сохранением принятого partial output; main `551ddf47` передаёт private async-route context; router `3f9b13e3` сохраняет carrier и назначает родной cleanup_response callback. Middleware и ASGI потребляют тот же callback один раз, включая отказ до первого чтения. Нового session registry, closer или смены порядка read/admission нет. | Native source `6a9dc9f2`: installer9 groups, native42 (2 setup +40 suffix) и completion14 без skip PASS. API/portal raw response закрыт, callback выполнен один раз, shared session повторно использована. Run `95d4fa45` exit0, exact owned container отсутствует, SSH закрыт. Предыдущий общий FAIL и его history/checkpoint evidence сохранены, не пересуммированы. Release image/UI/NN не квалифицированы. Installer валидирует все3 файла до записи и принимает точный предыдущий пакет. Production OFF; storage recovery, buffered non-success/refusal UX, fallback, legacy CI, multi-choice и ordinary reason/refusal UX обязательны и незавершены. Неатомарное окно effect→checkpoint, запрет autoretry и manifest retirement сохраняются. |

08.12 в **том же пакете** подготовлен source-кандидат middleware `4e5586d7`
(main `551ddf47` и router `3f9b13e3` неизменны). Actual JWT run `bd609e`
принял CC JSON, но generic stream отказал до receipt admission: у него не было
EOF completion owner. Теперь эта ветка использует private `client-tools-v1`,
тот же строгий Filter на EOF и исходный `[DONE]` после успешного завершения;
возвращённые caller tools не исполняются сервером. Payload/context, receipt и
error/disconnect cleanup сохраняют прежних владельцев. Новый parser, response
buffer, сервис или БД не добавлены. Результаты строки выше относятся к `2fde`;
новый source-кандидат прошёл 11 локальных installer/native-AST групп и пять
адресных completion units. Native run `52821e` (gateway760/stocka621 + source
overlay) затем прошёл 57 проверок обычного JWT HTTP: CC/Responses × JSON/SSE,
полный контекст, receipt, восстановленные текст/аргументы, ID/usage/terminal,
четыре ephemeral operation, no Chat writes/native tool effects. Usage SSE
запрошен стандартным opt-in; CC-only поле штатно удалено Responses converter.
Default-no-opt-in FAIL `045339` сохранён. Model/detector/billing leaves fixed,
production и paid модели не приняты; error frame + `[DONE]` — завершение ошибки,
а не успешный terminal. Полная qualification прежнего server-tools пути остаётся
результатом `2fde`, новый accepted native scope — generic unsaved API.

Охват и оговорки ведутся в [#630](https://github.com/Kwentin3/corp-openweb-ui/issues/630)
и [GOAL #623](https://github.com/Kwentin3/corp-openweb-ui/issues/623).
Связка реального gateway HTTP, auth signer, response Filter и Chats отдельно
подтверждена для CC с потоком и без него и потокового Responses на фиксированных
внешних ответах. Прежний converter непотокового Responses терял
`provider_specific_fields` до барьера. [Дополнительное двухстрочное предложение](../../deploy/litellm-anonymizer/proposals/responses-receipt-carrier-v0.12.2.md)
для `routers/openai.py` отдельно согласовано владельцем 04.12 и включено
в существующий package/builder: baseline `0039f04d` → candidate `7b6278d4`, +2/−0.
Эти две строки сопровождаются в существующем логическом пакете
`provider-response-v0.12.2`, с pins и условием удаления каждой части, без отдельного
слоя установки. [Follow-up отзывов](../reports/2026-12-04/GOAL623_RESPONSES_TERMINAL_FOLLOWUP.md)
подтвердил и исправил в существующем guardrail отказ nonstream Responses
incomplete/error/refusal до восстановления и квитанции; ядро для этой правки не
менялось. На прежнем image completed-путь блокировался потерей carrier.
Новый изолированный image прошёл пять actual native вызовов: text/tool-call
protocol после SQL commit; storage failure/incomplete/refusal до выдачи.
Контейнеры и сеть очищены; image сохранён для следующих этапов. Отдельные
Service/API consumer проверки описаны в том же отчёте и не добавляют core diff.
Качество детектора FAIL; изолированная пригодность механизма не означает полную
приёмку всех API, Research/Office, восстановления и пользовательского маршрута.

## Согласованный native HTML metadata для GOAL #623 — 12.12.2026

[web-link-metadata-v0.12.2](../../deploy/openwebui-patches/web-link-metadata-v0.12.2/README.md)
— один файл `retrieval/web/utils.py`, +20/−3. После ревью точного `22d2a62e`
владелец отдельно разрешил: «Да, включить этот минимальный патч».
Неизменённый [diff](../../deploy/openwebui-patches/web-link-metadata-v0.12.2/metadata.patch)
подключён к существующим Dockerfile, runtime context и release inputs; исходник,
patch и кандидат проверяются SHA в сборке. В production не установлен.

Подтверждённый пробел 0.12.2: штатный `SafeWebBaseLoader` уже владеет response и
DOM, но `Documents` не содержат redirect target и href. Предложение возвращает
`final_source` и разрешённые относительно `<base href>` адреса через прежнюю
`Document.metadata`, без второго HTTP или разбора HTML. Исходный `source`, текст,
title/description/language сохранены. Research-адаптер удаляет копию retrieval и
вызывает async `get_content_from_url(request, url, user=real_user)`; PDF/File/ACL/OCR,
SSRF, headers/SSL/redirect/timeout/fallback/cancellation остаются у существующих
владельцев #638/#640. `file_id` каждого native источника возвращается вместе с URL.

Точная версия/база/кандидат/patch hashes — в
[manifest](../../deploy/openwebui-patches/web-link-metadata-v0.12.2/manifest.json).
Локально выполнены: четыре проверки адаптера, actual pinned helper/loader-body
цепочка HTML final URL/base/href → PDF → actor-bound Files с исходными байтами,
настройками headers/SSL/timeouts, и 12 прежних handoff failure/cancellation проверок.
Это бесплатные offline fixture leaves: OCR/модель не вызывались, image/UI/живой
Research ими не приняты. Альтернативные configured loaders и async `alazy_load`
не расширены; текущий Fetch использует синхронную загрузку внутри native async helper.

Снять после квалифицированного upstream-эквивалента тех же Documents metadata.
В существующий component gate добавлен запуск того же native-body probe в
построенном pinned image: без сети, read-only, 512 MiB/PIDs64, временные 64 MiB.
Квалификация образа и обычного пользовательского пути остаётся обязательной;
разрешение на core diff не даёт права на production cutover или новые расходы.
Новая служба, installer, parser/provider/storage или URL cache не добавляются.

## Подготовка штатного OpenWebUI0.14.0 на HOME — 16.12.2026

По решению владельца готовится изолированное обновление, source
`f8e9e6cef585b4bb83029d717ac4bef47ddb2a28`. Production и его rollback-assets0.12.2
сохраняются. Приватный собственный Continue-кандидат не применён: обе нужные части
уже принадлежат официальному release. Новый installer, сервис или формат состояния
для этого не добавляется; используется существующая сборка и native migration.

| Часть | В новом upstream | Решение для кандидата |
|---|---|---|
| Continue: старая ошибка после успешного продолжения | [PR #34822](https://github.com/open-webui/open-webui/pull/34822), merged23.11; сброс ошибки в UI и сохранённом сообщении | Использовать native0.14.0; отдельного Continue bundle нет. Живой сохранённый чат ещё не принят. |
| Continue: прежний `done=true` во время нового запуска | [f62d8ef](https://github.com/open-webui/open-webui/commit/f62d8efc7c4344942a88f9e72c1630e6e03acede), запись нового task и `done=false` до выполнения | Использовать тот же native owner. Это отдельное раннее изменение, двухстрочный PR сам его не добавляет. |
| `web-pdf-probe-v0.12.2` | [#32523](https://github.com/open-webui/open-webui/pull/32523) штатно выпущен с0.12.3 и присутствует в0.14.0 | Исключить из нового профиля; старый production bundle сохраняется до принятого обновления и выполнения его условия снятия. |
| Дополнительная Brotli-зависимость прежней сборки | В native0.14 requirements есть Brotli1.2.1 и brotlicffi1.2.1.0 | Дополнительный dependency overlay новому профилю не нужен; прежний образ сохранён. |
| Существующие media/status/Files-user/metadata/provider-response и остальные context seams | Сверяются по точным source; наличие Continue fix не заменяет корпоративные контракты | Поддерживаемые version bundles и build inputs готовятся; полной совместимости или установленного кандидата эта запись не объявляет. |

Изменилось native хранилище чатов; исходный SQLite volume и отдельная PostgreSQL
база Gateway сохраняются, миграция выполняется на копиях. После миграции нужно
принимать историю через native ChatTable/API, включая уже существующие message
rows, output/metadata/Files и последующие записи. Переименование native событий
Function учитывается в существующем LunaOCR-адаптере; приёмка не требует повторять
платное OCR сохранённого PDF.

Новый default `TOOL_OUTPUT_MAX_CHARS=100000` ограничивает ранее полный tool result.
Для сохранения согласованного контекста используется stock настройка0
(effective native config — disabled/None), без нового core hook. До живого
продолжения обязательны фактический readback и сравнение модельного входа.
Результаты source-проверок не заменяют сборку, native migration, UI/Research/DOCX,
полную приёмку, mandatory CI или отдельное разрешение production enable.

Готовые исходные входы нового профиля содержат семь прежних логических пакетов:
[media-upload](../../deploy/openwebui-patches/media-upload-v0.14.0/README.md),
[tool-context](../../deploy/openwebui-patches/tool-context-v0.14.0/README.md),
[status-position](../../deploy/openwebui-patches/status-position-v0.14.0/README.md),
[provider-context](../../deploy/openwebui-patches/provider-context-v0.14.0/README.md),
[provider-response](../../deploy/openwebui-patches/provider-response-v0.14.0/README.md),
[web-file-handoff](../../deploy/openwebui-patches/web-file-handoff-v0.14.0/README.md) и
[web-link-metadata](../../deploy/openwebui-patches/web-link-metadata-v0.14.0/README.md).
Версии и hashes принадлежат этим пакетам и
[существующему профилю сборки](../../deploy/openwebui-upgrade-0140/README.md).
В tool-context убраны ставшие штатными encrypted-reasoning replay и допуск reasoning;
`utils/misc.py` остаётся native. Новый provider-response сохраняет прежние
receipt/EOF/SQL/cleanup-гарантии поверх native0.14 обработки обрыва; его три файла
не включают собственного исправления Continue или нового владельца lifecycle.
Компонентные source-проверки завершены; Linux-образ и пользовательский результат
ещё не приняты. Старые0.12.2 packages и отдельный manual file-limit workflow
сохранены для прежней квалификации и отката; Active CI отдельно выбирает0.14.

[Goal #654](https://github.com/Kwentin3/corp-openweb-ui/issues/654) меняет
разметку на существующей границе Detector → Gateway. Семь пакетов ядра и
их условия снятия сохраняются. Откат Detector/Gateway описан в
[операторском runbook](../ops/UPDATE_ROLLBACK_RUNBOOK.md#защищённый-маршрут-через-gateway-и-detector).
Обновление OpenWebUI и выпуск анонимизации согласуются отдельно.

## Существующие OpenWebUI 0.12.2 overlays

10.12.2026 пользователь разрешил точный backport upstream
[PR #32523](https://github.com/open-webui/open-webui/pull/32523), commit
`a5942da0a264b4e97a5d6a18adea7d4fcbfc275a`:
[web-pdf-probe-v0.12.2](../../deploy/openwebui-patches/web-pdf-probe-v0.12.2/README.md).
**Установлен в production 10.12.2026**, версия OpenWebUI остаётся **0.12.2**.
Два backend-файла (`retrieval/utils.py`, `retrieval/web/utils.py`)
согласуют HTTP-заголовки через `WEB_LOADER_HEADERS` и SSL-настройку пробы типа
содержимого со штатным web loader. Loader, File ID, ACL, OCR и кэш не меняются;
разрыв привязки временного веб-файла к Luna OCR этим backport не закрывается.
Точные исходные/итоговые hashes и provenance принадлежат
[manifest](../../deploy/openwebui-patches/web-pdf-probe-v0.12.2/manifest.json).
Исправление штатно выпущено в
[OpenWebUI 0.12.3](https://github.com/open-webui/open-webui/releases/tag/v0.12.3).
**Условие снятия:** выбранный для обновления upstream release содержит этот fix,
а реальный сценарий веб-PDF прошёл квалификацию; после этого удалить bundle и его
подключение к сборке. Наличие fix в более новой версии не разрешает автоматически
обновлять текущий runtime и не доказывает совместимость Luna OCR.

Поставка — [PR #638](https://github.com/Kwentin3/corp-openweb-ui/pull/638), merge
`8a7642ce`; [active-ci run 48497260353](https://github.com/Kwentin3/corp-openweb-ui/actions/runs/48497260353)
успешен на точном head `fe53fe60`. Image ID первой поставки backport:
`sha256:574d5a2135d80a4bf956bfc3fb7b18490901214f0ccc8dbbf7aa69363c367b98`.
Контейнер healthy; публичные `/health`, `/api/version` и `/` вернули HTTP 200.
SHA256 обоих установленных файлов совпали с квалифицированным кандидатом;
три компонентные проверки прошли на установленном source. Upstream base, frontend,
проверенный чат, строки Functions, число сохранённых объектов, mounts, лимиты ресурсов
и идентичность соседних контейнеров сохранены. В первой поставке backport платных
вызовов не было; File/user handoff ещё отсутствовал и полный веб-PDF → Luna OCR
не был принят.
Первая попытка не уложилась в окно запуска 120 секунд и была откачена до healthy
старого image; повтор с увеличенным окном успешно завершён. Сохранённый rollback:
`sha256:39f3fd9c25c2529767a0f4d5a99991216b3eda0d8891b3fcd49c2fd80ba7540a`.

### Web File/user handoff — установлен, 10.12.2026

Пользователь отдельно разрешил собственный
[web-file-handoff-v0.12.2](../../deploy/openwebui-patches/web-file-handoff-v0.12.2/README.md)
поверх принятого #32523. **Установлен в production:** в реестре шесть действующих
OpenWebUI core overlays; версия остаётся 0.12.2. Пользовательский маршрут принят
на двух PDF с перечисленными ниже ограничениями. Идентичность двух файлов (`tools/builtin.py`,
`retrieval/utils.py`) принадлежит
[manifest](../../deploy/openwebui-patches/web-file-handoff-v0.12.2/manifest.json).
`fetch_url` передаёт доверенного пользователя; существующий HTTP owner скачивает
бинарный документ, затем native `upload_file_handler` создаёт File и запускает
существующее извлечение с File ID/user. Возвращается только перечитанный completed
content. Узкий guard отклоняет сырой заголовок `%PDF-` в HTML/fallback-тексте;
отдельного загрузчика или парсера нет. Native обработка и RAG не обходятся.

Текущий image ID:
`sha256:a43080463efa582654aca9185f51259cd7802124a0230e60fb7c8061bc269377`.
Runtime healthy, 12 core component checks и проверка установленного Brotli codec
прошли; публичный frontend сохранён. Реализация опубликована в
[PR #640](https://github.com/Kwentin3/corp-openweb-ui/pull/640), source
`3abe394f66ed005d2fdebde520eb4f061e5d39a4`;
[active-ci run 48513572584](https://github.com/Kwentin3/corp-openweb-ui/actions/runs/48513572584)
успешен на этом code head, attempt 2. Merge и CI итогового PR с документацией
фиксируются при поставке того же PR #640.

Согласованный lifecycle: native Files/Storage сохраняет исходник и полный текст
до удаления пользователем, включая записи неудачной обработки; OCR оплачивает
текущий platform service payer. Luna сохраняет свои лимиты: 50 страниц, 20 MiB
**до внешнего OCR-вызова**, 300 секунд, один активный запрос. Глобальный
`rag.file.max_size=null` не меняется: 20 MiB не объявляется лимитом веб-скачивания.
Применённый native `web.fetch.max_content_length=32768` обрезает только tool
output с `[Content truncated...]`, а не OCR-расход или сохранённый полный текст.
URL-кэша, дедупликации и автоматического вложения File в чат нет.

**Условие снятия собственного handoff:** квалифицированный upstream обеспечивает
эквивалентные native Files/user, обработку, lifecycle и пользовательский результат.
Наличие #32523 в 0.12.3 само по себе его не заменяет.

Ordinary-user веб-загрузка Dreamjob создала настоящий File с владельцем запроса
и неизменёнными исходными байтами. OCR сохранил полный текст: пять содержательных
контролей и блоки всех 14 страниц сверены с источником. Ограничения: `9` → `09`,
ослабленная связь примера с пунктом 06 на странице 9, нечёткие границы страниц/
uncertainty; незавершённый пример страницы 10 уже обрывается в самом источнике.
После исправления codec ниже **тот же File** успешно проиндексирован штатным
content update с прежним текстом: completed, error очищен, collection присутствует,
хэш текста и оригинал не изменились, новых OCR-вызовов не было. Владелец скачал
те же байты (HTTP 200); другой действительный ordinary user получил 404.
Сохранён private fork инцидентного чата с одним пользовательским сообщением без
LLM-вызова; исходный чат не изменён.

Из существующего Dreamjob File получен Word (11,929 bytes): 15 различных шаблонов,
гиперссылка на источник и отсутствие выдуманных действий компании проверены.
После reload и перехода на Luna ответ сохранил 70% и ограничение двух подряд
однотипных ответов; новых tools/OCR не было. Второй обычный пользовательский fetch
официального IRS W-4 (5 страниц) завершился одним OCR и успешным индексированием:
28,992 символа в Files, 29,275 в tool result, без truncation. Пять контрольных
связей сверены; три таблицы сохранили все 43 подписи строк и 516 числовых ячеек,
включая ответы 6,270 / 5,590 / 6,230 / 30,190 с правильными строками/колонками.
Содержательных пропусков в проверенных блоках пяти страниц не найдено;
геометрия таблиц и универсальная точность любых документов не гарантируются.

На фактической границе провайдера после reload сохранён полный Dreamjob-текст;
в итоговом IRS-запросе присутствуют и Dreamjob, и полный IRS tool output. Схема
`fetch_url` содержит только `url`, developer instructions и их приоритеты сохранены,
сырые PDF-байты в чат-модель не передавались. Ограниченный capture отключён после
снятия evidence; тела запросов и пользовательские артефакты остаются приватными.
В приёмочном срезе ровно два успешных `document_ocr`, по одному на исходный File,
оба оплачены platform payer: Dreamjob — 30,656 input / 3,293 output tokens,
0.005478425 USD, 22.786 s; IRS — 14,489 / 9,802 tokens, 0.00671205 USD, 55.0 s.
Время — native provider duration, не весь индекс/UI; суммарно OCR 0.012190475 USD. Повторного Dreamjob
OCR при Word/reload/смене модели не было. Git-поставка и уборка тестовых ресурсов
учитываются отдельно от этой содержательной приёмки.

Границы набора источников: сегодня приняты новый текстовый веб-PDF Dreamjob,
табличный IRS и регрессия реального веб-инцидента через native File/user.
Существующая приёмка 22-страничного image/scan PDF через обычную ручную загрузку,
таблицы с восемью leaf-колонками/пустыми ячейками, DOCX/text и invalid PDF повторно
используется из [luna-ocr.md](luna-ocr.md): это датированные проверки неизменённого
Luna-владельца, не новые загрузки сегодня. Исходный scan hash и установленная
Function сохранены. Новая отдельная web-scan или web-non-PDF приёмка не заявляется;
исторические ограничения реконструкции merged-таблиц остаются в runbook.
На неизменённом установленном Function source отдельно выполнена offline admission
проверка: invalid/encrypted PDF и 51 страница отклонены с 422, 20 MiB + 1 byte —
с 413, корректная одна страница принята. Внешних вызовов не было, временные
fixtures удалены. Это проверка native source helpers, не новая GUI negative-приёмка.

### Brotli compatibility — зависимость, не core patch

[brotli-compat-v0.12.2](../../deploy/openwebui-patches/brotli-compat-v0.12.2/README.md)
устанавливает опубликованный `brotlicffi==1.2.1.0` вместо `1.2.0.1` через native
offline pip с pin/hash; origin официального wheel (~1.5 MiB), платформа и лицензии —
в [manifest](../../deploy/openwebui-patches/brotli-compat-v0.12.2/manifest.json).
Это **не седьмой core patch и не новый сервис**. HTTP-заголовки, gateway, RAG
настройки и существующий OpenAI `text-embedding-3-small` через хостовый proxy
не меняются. Старый CFFI воспроизводит `Can not decode content-encoding: br` на
offline native ResponseHandler с границей feed 64 KiB; исправленный декодирует
те же 7,768,000 bytes. Baseline и fixed `pip check` проходят.

В первом реальном веб-PDF OCR уже завершился, но индексирование упало на этом
decoder; повтор индексирования до fix тоже упал. После одной замены codec
штатный content update того же File завершился без повторного OCR. Снять override
после квалификации upstream image с исправленным decoder на той же chunk-boundary
проверке и чистом `pip check`.

Для согласованного восстановления индекса использовать native
`POST /api/v1/files/{id}/data/content/update` с тем же уже сохранённым и проверенным
`content`. Это обновляет индекс штатным путём, сохраняя File ID и исходные байты;
повторный OCR и ручная подмена status не нужны.

12.11 пользователь разрешил **один новый frontend patch** для пользовательского
биллинга: [status-position-v0.12.2](../../deploy/openwebui-patches/status-position-v0.12.2/README.md).
Он добавляет необязательный `status.data.position = "after_content"` в одном
`ResponseMessage.svelte`, используя штатный StatusHistory после ответа перед
кнопками. События без этого значения остаются сверху; текст ответа, учёт,
маршруты и backend не изменяются. Точная версия, исходный/итоговый компонент и
reviewable patch закреплены в [manifest](../../deploy/openwebui-patches/status-position-v0.12.2/manifest.json).
Installer отвергает изменённый исходник; перенос при обновлении стека требует
явной проверки, а не применения по совпавшим строкам.

**Внедрён в production: первая поставка `5458b49f`, текущая совместная — `076c6349`.**
Финальная сборка сохраняет и нижнюю строку, и принятое исправление вложений #591;
проверены source hashes обоих компонентов и общий runtime. Пройдены installer/drift,
reactive placement и совместимость source с media overlay, реальный frontend build
([run 43196975066](https://github.com/Kwentin3/corp-openweb-ui/actions/runs/43196975066)),
ordinary-user desktop/mobile GUI/PNG, две суммы/накопление и exact history/reload.
Точные image/build digests и ограничение snapshot — в [GOAL](employee-budgets-goal584.md).
Используется существующий build owner ниже; новый backend image собирается с
прежними overlays. Upstream: найден точный [запрос #31886](https://github.com/open-webui/open-webui/issues/31886),
перенесённый в [discussion #31897](https://github.com/open-webui/open-webui/discussions/31897).
[Предложение и inline patch опубликованы](https://github.com/open-webui/open-webui/discussions/31897#discussioncomment-19563136),
доступность проверена анонимно. Ответ/принятие upstream пока не подтверждены.
Условие снятия: выбранный upstream image
штатно сохраняет и выводит per-status after-content placement; проверены длинный
ответ, обычный progress сверху, unknown/missing position, hidden/capability и reload.

Следующий перечень остальных overlays — исторический source-срез 11.11.2026.
На тот момент новых WebUI core patches этого GOAL было 0. В существующем stack их число
может быть ненулевым. Следующие три пакета имеют state **source-build known;
current runtime UNVERIFIED**: прочитаны текущие recipe/installer/verifier и
датированный [cutover record](openwebui-0122-cutover.md), но live container/image
и его исходники в этом исследовании не читались. Историческая приёмка 15/29 октября
не выдаётся за актуальную runtime-проверку 10 ноября.

Общий build owner — [runtime.Dockerfile](../../deploy/openwebui-upgrade-0122/runtime.Dockerfile)
и [make_runtime_context.py](../../deploy/openwebui-upgrade-0122/make_runtime_context.py):
tool-context → media backend → provider-context, затем проверенный полный
frontend build. Все три пакета привязаны к OpenWebUI 0.12.2, commit
`6a18585ff4c2e5f6805f682222cfbc46dc669ef8`; точные source hashes остаются
в существующих manifest/installer, отдельного списка хэшей здесь нет.

| Пакет / необходимость | Existing identity, installer/verifier и build path | Upstream / уже объявленное условие удаления |
|---|---|---|
| [Responses context](../../deploy/openwebui-patches/tool-context-v0.12.2/README.md): три backend files; reasoning/tool-result images, API field admission, длинные outgoing call/result IDs без изменения stored history. | [apply_context.py](../../deploy/openwebui-patches/tool-context-v0.12.2/apply_context.py), его `ORIGINAL`/`PATCHED`, [verify_context.py](../../deploy/openwebui-patches/tool-context-v0.12.2/verify_context.py); применяется общим runtime Dockerfile. Stateful Responses и compaction требуют сохранения принятых ограничений. | Существующие [issue #32473](https://github.com/open-webui/open-webui/issues/32473) и [discussion #32474](https://github.com/open-webui/open-webui/discussions/32474); их текущее состояние здесь не перепроверялось. Удалить изменения, когда выбранный upstream release проходит те же reconstruction и ordinary-chat continuation checks штатно. Старый history-ordering backport уже native и сюда не включается. |
| [Media upload](../../deploy/openwebui-patches/media-upload-v0.12.2/README.md): два backend и два frontend files; bounded upload, claimed processing handoff, authoritative prepared-file metadata. | [manifest.json](../../deploy/openwebui-patches/media-upload-v0.12.2/manifest.json), [apply_media.py](../../deploy/openwebui-patches/media-upload-v0.12.2/apply_media.py), [verify_installer.py](../../deploy/openwebui-patches/media-upload-v0.12.2/verify_installer.py), [verify_backend.py](../../deploy/openwebui-patches/media-upload-v0.12.2/verify_backend.py), [verify_frontend.mjs](../../deploy/openwebui-patches/media-upload-v0.12.2/verify_frontend.mjs); frontend — [frontend.Dockerfile](../../deploy/openwebui-patches/media-upload-v0.12.2/frontend.Dockerfile), backend/assets — общий runtime build. | [Существующий upstream workflow discussion](https://github.com/open-webui/open-webui/discussions/24239#discussioncomment-18949752), без заявления об upstream acceptance. Удалить соответствующие изменения после native same-ID preparation, waiting/failure, Send/STT и ordinary-document product checks. |
| [Provider context capture](../../deploy/openwebui-patches/provider-context-v0.12.2/README.md): default-off observer final serialized request; один router seam и существующие helper/control modules, без нового sender/tool loop. | [apply_capture.py](../../deploy/openwebui-patches/provider-context-v0.12.2/apply_capture.py), его `SUPPORTED`, [verify_capture.py](../../deploy/openwebui-patches/provider-context-v0.12.2/verify_capture.py); общий runtime build включает пакет после tool-context. [Отдельный recipe](../../deploy/openwebui-patches/provider-context-v0.12.2/runtime.Dockerfile) требует выбранного accepted base для сохранения остальных overlays. | Датированный cutover record описывает существующую поставку PR #579; текущая активация capture здесь **UNVERIFIED**. Удалить overlay, когда pinned upstream release даёт эквивалентный supported final-request debugging seam и проходит те же проверки. Отключение capture и удаление overlay — разные операции. |

У tool-context нет собственного `runtime.Dockerfile`; его installer/verifier
вызывает общий composition owner выше. `deploy/openwebui-patches/Dockerfile`
по умолчанию относится к 0.9.6 и не принимается за текущий 0.12.2 buildpath.
Исторические 0.11.4/0.9.6 overlays отдельно не инвентаризировались.
Полная installed-stack инвентаризация и latest-upstream qualification остаются
за пределами этого source slice; весь стек не объявляется patch-free.
