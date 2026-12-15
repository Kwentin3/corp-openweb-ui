# Один владелец конфигурации LemonFox для Audio и Stage2

Дата: 15.12.2026. Статус: исследование исходников, без внедрения и оплачиваемых вызовов.

## Рекомендация

Оставить **штатную конфигурацию Audio OpenWebUI единственным владельцем engine, URL, API key и model**. Для Stage2 читать эти значения внутри существующей серверной Function через `Config.get_many` перед новым STT job и передавать существующему sidecar только на время запроса. Не сохранять копию в env, Valves, задании, артефактах или кэше. Это один владелец настройки при двух исполнителях: native Audio для диктовки и существующий LemonFox-адаптер для структурированного результата загрузки.

Штатный `/api/v1/audio/transcriptions` был бы проще, если бы покрывал результат Stage2 целиком. В pinned 0.12.2 он возвращает объединённый `text`, а OpenAI-ветка отправляет только `model` и необязательный `language`; настройки `verbose_json`, `speaker_labels` и word timestamps через неё не задаются. Поэтому переход на endpoint требует отдельно согласованного сокращения результата, описанного в [срезе native STT](STT_NATIVE_OPENWEBUI_CAPABILITIES.md). Здесь такое сокращение не рекомендуется.

Предложение не требует нового gateway, патча ядра, синхронизации ключей, экрана настроек или доступа Stage2 к БД WebUI. Клиентский конфиг и контекст модели ключа не получают. Импорт `open_webui.models.config.Config` остаётся **внутренним механизмом конкретной версии**, а не стабильным публичным API.

## Подтверждённая версия и действующий владелец

Исследован проект `5426a853e894928ddf502b82a0f71bb136a1478b` и указанный им upstream OpenWebUI 0.12.2, commit `6a18585ff4c2e5f6805f682222cfbc46dc669ef8`. GitHub commit API подтверждает сообщение `0.12.2`, дату 14.10.2026 и tree `0d34e55e203d360e19d1b6d2ba93c7f356883fdf`; config blob — `210eafcb71201190a99846e53e9e5629d853ced2`, models/config blob — `9d1323b0f9c25de98ae6dbb95a04cfccef42db63`. Production, `.env`, секреты и БД здесь не читались: это сверка исходной поставки, а не подтверждение текущего runtime.

В этой версии уже **нет прежнего `PersistentConfig`/`AppConfig` и `request.app.state.config`**. `Config.get`/`get_many` читают настройки по ключам через свежую async DB session. Audio читает тот же `Config`, а административный Audio API сохраняет через awaited `Config.upsert`, с commit перед ответом. Нельзя проектировать путь по старому примеру `__request__.app.state.config`.

Источники: [Config](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/models/config.py), [Audio config и STT](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/routers/audio/__init__.py), [env/default registration](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/config.py).

Текущая документация прямо признаёт два независимых потребителя ротации: [microphone-stt.md](../../infra-ops/microphone-stt.md#native-configuration-owner). Stage2 [load_stt_config](../../../services/stage2-stt/stage2_stt/config.py) отдельно читает `STAGE2_LEMONFOX_API_KEY`, `BASE_URL`, `MODEL`; [адаптер](../../../services/stage2-stt/stage2_stt/lemonfox.py) сам добавляет `/v1/audio/transcriptions`. Это подтверждённое дублирование.

## Минимальная граница интеграции

| Значение | Единственный источник | Поведение Stage2 |
| --- | --- | --- |
| Engine | `audio.stt.engine` | Только квалифицированное `openai`; неизвестный engine завершать до provider call. |
| URL | `audio.stt.openai.api_base_url` | Canonical base с `/v1`, без второй настройки `BASE_URL`. Проверять точный HTTPS origin LemonFox и ожидаемый путь. |
| API key | `audio.stt.openai.api_key` | Краткоживущая серверная переменная/поле частного handoff; отсутствие — отказ без fallback. |
| Model | `audio.stt.model` | Отправлять Audio значение, без независимой Stage2 модели или скрытого default. |
| Транспорт | `audio.stt.openai.api_request_format` | Квалифицировать `multipart`; другой формат не превращать в скрытый обход. |
| Структура результата | Существующий Stage2-контракт | `verbose_json`, speakers и timestamps — требования результата загрузки, а не вторая конфигурация провайдера. |

Чтение пяти ключей одним `Config.get_many(...)` даёт снимок из одного SELECT внутри WebUI. Универсальный resolver не нужен. В проекте уже есть такой стиль: [luna_pdf_ocr.py](../../../deploy/openwebui-functions/luna_pdf_ocr.py) читает native key через `Config.get` и настройки загрузчика через `Config.get_many`; STT может применить методику непосредственно в существующем Filter.

`__request__` — штатно внедряемый `fastapi.Request`; аргумент нужно явно назвать в сигнатуре, `**kwargs` его не заменяет. Но Request не гарантирует `app.state.config`. В текущем снимке `Config` читается внутри WebUI; sidecar получает разрешённые значения без SQL, WebUI-импорта или mount БД. Источники: [официальные reserved arguments](https://docs.openwebui.com/features/extensibility/plugin/development/reserved-args/), [extra_params middleware](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/utils/middleware.py), [Function signature](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/utils/filter.py).

Текущий Filter provider-config не передаёт, sidecar строит adapter из env: handoff — **предложение изменения**, не готовая функция. Изменяются существующие Filter → job route → adapter. `STAGE2_STT_INTERNAL_API_KEY` сохраняет отдельный смысл аутентификации между сервисами. Provider fallback в env/Valves для общего пути должен исчезнуть. Сохранённая транскрипция не требует повторного чтения provider config или нового STT.

## Ротация, свежесть и безопасность

При `ENABLE_PERSISTENT_CONFIG=true` успешное завершение native Audio save означает commit общей конфигурации. Последующий новый job читает новый снимок; изменения не нужно распространять по worker memory или sidecar. Работающий job вправе закончить с ранее допущенным снимком. Изменение настройки не отменяет уже начатый платный вызов и не даёт основания его повторять.

`get_many` не даёт многозапросную блокировку: параллельные операции могут принять разные согласованные снимки до и после ротации. Сам native Audio adapter читает key, base, format и model отдельными `Config.get`, поэтому мгновенное атомарное переключение всех in-flight Audio-вызовов не доказано. Для будущей приёмки достаточно определить границу: новые вызовы после завершённого save, без обещания отмены старых.

Серверный ключ нельзя помещать в `body`/`metadata` чата, envelope, обычный job DTO, tool arguments, event payload, browser config, provider error text или диагностический дамп. Частный handoff должен быть аутентифицирован существующим внутренним токеном, прочитан после аутентификации и существовать только в памяти обработки. Это не новый пользовательский или model-callable Tool. Заголовки и поля с секретом требуют исключения из логов и сообщений валидации; `repr=False`/маскируемый тип сам по себе не доказывает отсутствие утечки.

Передача секрета расширяет круг доверенных получателей до существующего sidecar: он и сейчас владеет LemonFox key. Текущий межсервисный URL — HTTP; его изоляцию и отсутствие захвата request body/headers нельзя объявить подтверждёнными по одному Compose. Перед внедрением нужна адресная сверка действующего server-to-server маршрута. Нельзя разрешать browser/model задавать provider origin: иначе возникает возможность отправки ключа на чужой endpoint. Перенаправления с credentials также недопустимы.

Native административный `GET /api/v1/audio/config` защищён `get_admin_user`, но возвращает секреты администратору. Это supported HTTP API, а не подходящий путь чтения из sidecar: выдача ему admin token расширила бы права и создала бы отдельную авторизацию для чтения конфигурации. Внутренний импорт в доверенной Function уже имеет нужные права без такого токена.

## Сравнение вариантов

| Вариант | Единственный владелец | Ограничение / решение |
| --- | --- | --- |
| Stage2 вызывает native Audio endpoint | Да, native Audio | Самый штатный путь, но текущий контракт результата не покрыт; см. native-срез. Не принимать с молчаливой потерей speakers/timestamps. |
| Native Audio → request-local descriptor → существующий Stage2 | Да, native Audio | Рекомендован для сохранения результата. Два provider client остаются явно; второй оправдан конкретным пробелом native STT. Внутренний импорт привязан к версии, core patch не нужен. |
| Один Compose/env source для двух сервисов, `ENABLE_PERSISTENT_CONFIG=false` | Env при старте, но UI остаётся изменяемым | Не эквивалент единственной живой настройке: native `Config.upsert` меняет `DEFAULTS` текущего процесса. Другой worker и Stage2 сохраняют прежнее значение; restart возвращает env. Флаг глобальный, затрагивает остальные admin settings. |
| Копирование Audio key в Stage2 env/Valves или sync script | Два сохранённых потребителя | Исключить: сохраняет проблему ротации и добавляет согласование. `SecretStr`/скрытое поле меняет отображение, не владение. |
| WebUI DB mount/read из Stage2 | Native DB плюс прямой междоменный доступ | Исключить: sidecar начинает зависеть от внутренней схемы, прав и lifecycle БД. |
| Существующий LiteLLM/google-gateway как общий provider owner | Возможен, если оба пути перевести в gateway | Штатный STT upstream существует, но это другой объём квалификации, маршрутизации и биллинга; преимуществ для данного минимального изменения не доказано. |

Официальная документация подтверждает, что env — начальные значения, persisted settings имеют приоритет, а `ENABLE_PERSISTENT_CONFIG=false` допускает временные UI-изменения до restart. В pinned коде это именно запись в process-local `Config.DEFAULTS`, без синхронизации worker. Следовательно, «два env-потребителя одного секрета» можно честно выбрать как операторский режим с restart и запретом дальнейших UI-правок, но нельзя выдать за горячую единую Audio-конфигурацию. Источники: [env configuration](https://docs.openwebui.com/reference/env-configuration/), [STT env](https://docs.openwebui.com/features/chat-conversations/audio/speech-to-text/env-variables/), [pinned Config](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/models/config.py).

### Существующий LiteLLM: что доказано

Сервис уже есть, добавлять второй gateway не требуется. Репозиторий закрепляет LiteLLM `v1.105.1`, upstream `d665dc1a6315847fcad6cc2c1264ceb47c06abce`, base image `sha256:b7b9e2c306343721802253d0dd9436b9634a2eb4e14da7c7cf06c5c7b7530802`: [Compose](../../../compose/openwebui.release-0122.google.compose.yml), [manifest](../../../deploy/litellm-patches/stream-usage-v1.105.1/manifest.json).

Pinned upstream имеет [`/v1/audio/transcriptions`](https://github.com/BerriAI/litellm/blob/d665dc1a6315847fcad6cc2c1264ceb47c06abce/litellm/proxy/proxy_server.py), `transcription` принимает `api_base`, `response_format=verbose_json`, `timestamp_granularities`, а [OpenAI transport](https://github.com/BerriAI/litellm/blob/d665dc1a6315847fcad6cc2c1264ceb47c06abce/litellm/llms/openai/transcriptions/handler.py) делегирует OpenAI SDK. Наличие generic endpoint **не доказывает** сохранение LemonFox `speaker_labels`, нестандартной структуры результата, настроенного pricing и допустимость вызова в текущем gateway.

Committed [prepare_google_gateway.py](../../../deploy/openwebui-upgrade-0122/prepare_google_gateway.py) задаёт `models/*`, `gpt-*`, `claude-*`; LemonFox STT deployment в этом recipe отсутствует. [Budget auth](../../../deploy/openwebui-budgets/litellm_auth.py) требует native user/model assignment и server-owned pricing для managed scopes. Ограничение route на Responses в строке 158 действует только для declared buffered profile; это **не глобальный запрет STT**. Реальные gateway catalog/config и права здесь не читались. Перенос STT в него требует отдельного решения о provider owner, технической identity и учёте audio; bypass через master key не является приемлемым доказательством совместимости.

## Переход и откат: будущие критерии приёмки

Это критерии последующей реализации, а не выполненные действия.

1. Закрепить конкретный runtime/source и снять защищённый снимок только затрагиваемых Audio/Stage2 настроек. Не экспортировать полный config с секретами в Git. Согласовать допустимый новый key/model/engine в native Audio.
2. Сначала проверить на подставном provider transport: один новый job получает все пять полей из native `Config`, другой worker видит commit, изменённый key применяется к следующему job без restart sidecar. Уже выполняющийся job использует свой снимок; кэш не вызывает STT повторно.
3. Проверить отсутствие секрета в фактическом model request, chat metadata, событиях, HTTP-ответах, job/artifact stores, ошибках и журналах. Проверить отсутствие provider call при неверных engine/origin/format/key/model и неаутентифицированном handoff. Использовать canary secret, без оплачиваемой транскрибации.
4. Сохранить полный действующий результат загрузки: speakers, timestamps, исходную привязку file/user, повторное использование транскрипции, summary и protocol. Имеющиеся word timings также сохраняются в normalized result; отдельным требованием чат-отображения они не являются. Проверить по репрезентативному ответу провайдера и его пропускам. Нативный микрофон должен идти тем же Audio route. CI запускается после содержательной проверки кандидата.
5. Только отдельно разрешённая приёмка на реальном provider/browser подтверждает dictation и upload от обычного пользователя, ротацию и отсутствие лишних STT/LLM-вызовов. Исследование не даёт разрешения на такие вызовы.
6. При включении убрать provider key/base/model из активной Stage2 env/Valves; не оставлять dual-mode fallback. Обновить обе карты архитектуры и runbook: меняется поток конфигурации. Технические лимиты/структура загрузки остаются у Stage2.
7. Откатить только изменённые Function/sidecar artifacts и защищённые значения, сверяя отсутствие позднейших правок. Не стирать новые транскрипции и не запускать их заново. Возврат к двум конфигурациям явно назвать временным rollback, с новой обязанностью согласованной ротации. Старый отозванный provider key не считать рабочим rollback asset.

## Непроверенное

- Точный работающий runtime, число workers, persistent flag, сеть и состав gateway config; production не исследовался.
- Request-local handoff, отсутствие утечек, горячая ротация и browser acceptance пока не реализованы и не проверены.
- LemonFox speakers/verbose passthrough и audio pricing на существующем LiteLLM не квалифицированы.
- Внутренний `Config`-импорт не имеет обещания совместимости на следующей версии OpenWebUI; при upgrade нужно повторно проверить только этот seam.
