# Нативные возможности STT OpenWebUI: pin и upstream

Дата исследования: 15 декабря 2026. Область: исходники, официальная документация и GitHub issues/PR; без production, платных API, запуска приложения или изменения кода.

## Вывод

Нативный Audio уже владеет настройкой Lemonfox для микрофона и обычным серверным STT. Его HTTP endpoint и внутренний transcribe не заменяют Stage2 без потери временных меток и разделения спикеров. Подтверждённый разрыв конкретен: OpenAI-compatible адаптер не принимает дополнительные параметры STT, а общий сборщик возвращает только объединённый текст. Сам факт существования внутренней функции не делает её поддерживаемым API для расширений.

Объединять источник настроек и объединять весь процесс транскрипции — разные изменения. Можно исследовать чтение существующей Audio-конфигурации внутри доверенной серверной Function, сохраняя богатый контракт Stage2. Удаление Stage2 на основании успешного text-only вызова нативного endpoint не обосновано.

## Идентичность и достоверность источника

- Проектный [cutover](../../infra-ops/openwebui-0122-cutover.md) указывает v0.12.2, commit 6a18585ff4c2e5f6805f682222cfbc46dc669ef8. [Git ref v0.12.2](https://api.github.com/repos/open-webui/open-webui/git/ref/tags/v0.12.2) независимо вернул этот commit.
- Правильный путь этого pin — **backend/open_webui/routers/audio/__init__.py**, пакет, а не прежний audio.py. GitHub contents вернул blob fda9e118541962c59004df659cb229ca64868063. Независимый managed HTTPS GET immutable raw URL дал HTTP 200, 67 772 UTF-8 байта; вычисленный Git blob SHA1 совпал. Первоначальный 404 для audio.py означает неверный путь.
- Просмотренный upstream main: [f8e9e6cef585b4bb83029d717ac4bef47ddb2a28](https://github.com/open-webui/open-webui/commit/f8e9e6cef585b4bb83029d717ac4bef47ddb2a28), merge 0.14.0 от 7 декабря. Его audio blob — a9ace8b3f860dd7534b77574ac1c5ffbe5c1b253. Ниже main означает именно этот снимок, не будущую ветку и не production image.
- [Microphone runbook](../../infra-ops/microphone-stt.md) фиксирует ранее принятый Lemonfox-primary путь. Его даты, значения и приёмка — историческое проектное evidence, а не новый production readback.

## Endpoint и владелец Audio

Документированный [POST /api/v1/audio/transcriptions](https://docs.openwebui.com/reference/api/audio-and-images/) принимает multipart file и необязательный language, возвращает text. В pin маршрут подключён в [main.py:883](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/main.py#L883). Реализация проверяет verified user, разрешение chat.stt, MIME и расширение; сохраняет исходный файл в cache/audio/transcriptions и ждёт результат. Ответ добавляет filename к text. В сигнатуре нет response_format, speaker_labels, timestamp_granularities, job id или callback: [audio:1456-1545](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/routers/audio/__init__.py#L1456-L1545). Передача лишних multipart-полей сама по себе не прокидывает их провайдеру.

Нативный [frontend helper](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/src/lib/apis/audio/index.ts#L79-L111) отправляет только file/language обычным fetch; собственного job/cancel контракта в нём нет.

Audio admin GET config / POST config/update используют Config и admin authorization. Поля STT включают engine, model, OpenAI base URL/key, request format, MIME/extension allowlists и настройки других движков. Аналога TTS OPENAI_PARAMS у STT нет: [карта ключей](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/routers/audio/__init__.py#L115-L142), [формы и API](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/routers/audio/__init__.py#L277-L350). GET admin config содержит секреты: это не интерфейс для выдачи настроек пользователю или в контекст модели.

## Что происходит с богатым ответом

| Участок pin | Фактический контракт | Следствие |
| --- | --- | --- |
| OpenAI-compatible adapter | Читает Audio URL/key/model/request format; посылает model, необязательный language и file либо input_audio. | JSON request format означает base64-запрос; это не response_format=verbose_json. |
| Ответ adapter | Читает JSON целиком, пишет рядом с аудио JSON и возвращает его внутреннему вызывающему. | Возможное наличие segments в этом промежуточном объекте ещё не означает их доступность потребителю. |
| transcribe | После обработки всех частей собирает только их text через join. | segments, words, speakers и другие поля не входят в результат даже для одной части. |
| Native Files ingestion | Вызывает тот же transcribe; в process_file передаёт только text. | Загрузка через Files не восстанавливает богатый transcript. |

Источники: [adapter:897-973](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/routers/audio/__init__.py#L897-L973), [transcribe:1340-1393](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/routers/audio/__init__.py#L1340-L1393), [Files:146-166](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/routers/files.py#L146-L166).

metadata внутреннего transcription_handler не является произвольным provider payload: для OpenAI из него извлекается language; WHISPER_LANGUAGE имеет приоритет, при отказе есть повтор без языка. Ни response_format, ни diarization-параметры в OpenAI ветку не попадают: [handler:1167-1189](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/routers/audio/__init__.py#L1167-L1189).

Azure-ветка отдельно запрашивает diarization, но это другой провайдер; этот факт не доказывает поддержку Lemonfox speaker_labels. Общий transcribe всё равно редуцирует ответ до текста.

## Размеры, время и выполнение

20 MiB в native audio — порог обработки части, а не доказанный максимальный входной размер HTTP-загрузки. Обычный transcribe конвертирует формат, пробует компрессию большого файла до mono/16 kHz/32 kbps MP3, затем делит при необходимости. Части отправляются через asyncio.gather, результат сохраняет их порядок. Это не последовательная очередь с заданным числом рабочих; в этой функции нет отдельного ограничения параллельности частей. Bypass пропускает этот preprocessing и деление. Из HTTP endpoint файл сначала целиком читается в память. Источники: [20 MiB constants](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/routers/audio/__init__.py#L75-L80), [processing:1340-1453](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/routers/audio/__init__.py#L1340-L1453), [upload read:1488-1502](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/routers/audio/__init__.py#L1488-L1502).

OpenAI adapter использует общий aiohttp session. Его total timeout берётся из AIOHTTP_CLIENT_TIMEOUT; незаданный env даёт None, некорректное числовое значение — 300. Отдельного STT timeout в этом адаптере нет. Session учитывает proxy env через trust_env. Это исходный контракт, не установленный production timeout и не лимит reverse proxy: [session_pool:29-76](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/utils/session_pool.py#L29-L76), [env:614-618](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/env.py#L614-L618).

Audio endpoint ждёт завершения транскрипции в одном запросе; отдельного job status/cancel API здесь нет. Однако **native Files имеет собственную фоновую обработку**: BackgroundTasks, сохранённые pending/completed/failed состояния и status/SSE endpoint. Его SSE наблюдение ограничено двумя часами; это не доказанный timeout исполнения provider call. [Files background](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/routers/files.py#L408-L457), [status](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/routers/files.py#L624-L675). Нельзя описывать OpenWebUI как систему вообще без фоновой обработки. Также из наличия Stage2 job endpoints нельзя выводить, что текущий Filter использует асинхронный polling/cancel: это проверяется по его фактическому маршруту отдельно.

## Серверная Function и внутренний callable

Поддерживаемая extension surface — сама Function/Filter и её зарезервированные аргументы. Официальный [Arguments & Valves](https://docs.openwebui.com/reference/plugins/arguments-and-valves/) документирует __request__ как FastAPI Request и его app как живое приложение. Pin действительно передаёт request в extra_params перед inlet: [middleware:2578-2588](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/utils/middleware.py#L2578-L2588); Filter выбирает объявленные параметры по сигнатуре и вызывает handler: [filter:160-230](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/utils/filter.py#L160-L230).

В **этом pin** владелец настроек — open_webui.models.config.Config; get/get_many являются асинхронными чтениями per-key хранилища с native defaults и persistent-enable semantics: [config model:103-169](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/models/config.py#L103-L169). Старый пример через app.state.config нельзя переносить на эту версию по памяти.

Чтение нужных Audio ключей из доверенного серверного расширения технически осуществимо без второго хранилища ключа. Но Config.get_many, transcribe и особенно _transcribe_openai — **внутренние Python интерфейсы**, не документированный стабильный API расширений. У __request__ нет обещания совместимости для каждого импортируемого объекта приложения. Такой reuse требует точного version contract; отдельно проверяются доступ к секрету только на сервере, смена Audio настроек и несовместимость движка. Новый HTTP endpoint или собственный config store из этого исследования не следуют.

Прямой вызов transcribe теряет rich fields. Вызов _transcribe_openai не решает запрос provider extras, обходит часть штатной подготовки/проверок и имеет свои файловые side effects. Вызов только transcription_handler также не добавляет отсутствующие поля запроса. Поэтому один низкоуровневый callable не является готовой заменой принятому Stage2 transcript.

## Актуальный upstream и поиск issues/PR

Сравнение pin с просмотренным main показывает **тот же контракт STT**: [Audio main config](https://github.com/open-webui/open-webui/blob/f8e9e6cef585b4bb83029d717ac4bef47ddb2a28/backend/open_webui/routers/audio/__init__.py#L115-L133), [OpenAI adapter](https://github.com/open-webui/open-webui/blob/f8e9e6cef585b4bb83029d717ac4bef47ddb2a28/backend/open_webui/routers/audio/__init__.py#L902-L962), [transcribe](https://github.com/open-webui/open-webui/blob/f8e9e6cef585b4bb83029d717ac4bef47ddb2a28/backend/open_webui/routers/audio/__init__.py#L1345-L1398), [endpoint](https://github.com/open-webui/open-webui/blob/f8e9e6cef585b4bb83029d717ac4bef47ddb2a28/backend/open_webui/routers/audio/__init__.py#L1461-L1531). Изменения логирования/UTF-8 записи не закрывают отсутствие rich output и provider parameters. Обновление только до этого main само по себе задачу не решает.

Поиск GitHub 15 декабря был ограничен repo open-webui/open-webui и запросами Lemonfox, diarization, transcription, transcription parameters, STT params, response_format STT, Additional Parameters STT, audio config share. Это поиск релевантных свидетельств, не утверждение об отсутствии любых будущих/неиндексированных решений.

| Источник | Проверенный статус | Значение |
| --- | --- | --- |
| [Issue #25738](https://github.com/open-webui/open-webui/issues/25738) | Closed, completed | Просит Additional Parameters для STT, в том числе response_format. Закрытие не доказывает реализацию. |
| [Issue #25622](https://github.com/open-webui/open-webui/issues/25622) | Closed, completed | Просит сохранить srt/verbose_json/vtt вместо text-only. |
| [PR #25704](https://github.com/open-webui/open-webui/pull/25704) | Closed, merged_at=null | Предлагал принять response_format, прокинуть его и сохранить богатый JSON; в просмотренный контракт не вошёл. |
| [PR #25702](https://github.com/open-webui/open-webui/pull/25702), [#25700](https://github.com/open-webui/open-webui/pull/25700) | Closed, merged_at=null у обоих | Родственные попытки сохранить формат; наличие merge_commit_sha само по себе не означает merge. |
| [PR #21282](https://github.com/open-webui/open-webui/pull/21282) | Closed, merged_at=null | Предлагал auth modes/custom headers parity для Audio. Это иной пробел; не доказательство общего provider config API. |
| [Issue #23148](https://github.com/open-webui/open-webui/issues/23148) | Closed, completed | Автор описывает diarized workflow и желаемое сохранение в Knowledge. Описание автора не перевешивает фактический pinned text-only boundary. |

Lemonfox-specific результатов в этом поиске не получено. Найденные статусы относятся ко дню исследования; immutable source refs выше сильнее заголовка или closure reason issue.

## Граница принятия результата

Исследование подтверждает пригодность native endpoint для обычного текста и существующего Audio owner для настроек. Оно **не квалифицирует** замену принятого full timed/speaker transcript Stage2; источником сравнения остаются [принятые media-context требования и 145 сегментов](../2026-10-20/MEDIA_CONTEXT_GOAL.report.md), а не наличие поля text в успешном ответе.

Не проверялись живые Audio значения, реальная смена настройки/ключа, выполнение Function с Config accessor, deployment overrides, длительные файлы, прерывание запроса, proxy deadlines, billed usage или production UI. Эти неизвестные не мешают текущему docs-only решению о направлении; они остаются ограниченными проверками будущей реализации, если она будет отдельно взята в работу. Нового временного сервиса, процесса или скачанной рабочей копии upstream не создано.
