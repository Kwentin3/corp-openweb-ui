# GOAL #623: начальная проверка обезличивания

Дата: 02.12.2026. [Задача и текущие решения](https://github.com/Kwentin3/corp-openweb-ui/issues/623).

Подтверждён частичный минимальный путь: штатный LiteLLM обрабатывает запросы и
живые ответы обоих API; готовый анализатор работает на отдельном VPS. Включение
в production и пользовательская приёмка не выполнялись. Принятые внешние
передачи OCR/Research сохранены как требования; их доверенная сквозная привязка
ещё не реализована.

## Среда и фактический охват

- Рабочая база `8a70aff088a102c1af6e66e22e244fef8088a553`, отдельная ветка
  `goal623-stage1`. Включён исходный контекст stateless Responses из #626;
  encrypted reasoning нельзя молча удалять.
- Production: OpenWebUI 0.12.2 и общий LiteLLM 1.105.1. Все пять сохранённых
  подключений указывают на общий шлюз. Его 16 aliases не равны числу видимых
  моделей.
- Штатный `/api/models` в сессии администратора вернул 16 записей: десять базовых
  моделей, четыре Workspace-профиля, Arena и служебную модель. Каталог обычного
  сотрудника уточнён 05.12: 13 записей; source/read-only охват и direct admission описаны ниже. Запуск всего каталога через анонимайзер ещё не принят.
- Выделенный VPS: Ubuntu/Python 3.12.3, 4 CPU, около 8 ГБ RAM, около 48 ГиБ
  свободного диска. Штатно установлен `python3-venv`; существующие пакеты ОС не
  обновлялись. Docker для проб не устанавливался.
- Native-пробы LiteLLM выполнялись в отдельном venv с `litellm[proxy]==1.105.1`.
  Это Python 3.12; проверка окончательного deployment artifact остаётся
  обязательной. Уточнение при продолжении 02.12: работающий gateway фактически
  использует Python 3.13.16. Прежнее указание 3.11 было неточным; новых проверок
  на этом runtime к исходным результатам этапа 1 не приписываем.
- Распознавание: Presidio Analyzer 2.2.366, `presidio-ru-recognizers` 0.1.0,
  Slovnet 0.6.0/Navec 0.10.0; второй кандидат — spaCy 3.8.18 с готовой
  `ru_core_news_sm` 3.8.0. NumPy 1.26.4; `pip check` прошёл, Torch не установлен.

Все примеры вымышленные. Внешних платных модельных вызовов и передачи реальных
пользовательских материалов не было. Production-конфигурация не менялась.

## Нативная интеграция LiteLLM

Исходники: [`deploy/litellm-anonymizer/`](../../../deploy/litellm-anonymizer/).
LiteLLM сохраняет provider clients, сериализацию SSE и финансовый учёт.

Прошли **9 component cases** с настоящими native Logging/translators/models и
**5 HTTP cases** через штатный CLI LiteLLM. Подменены внешние provider/detector
границы; это проверка протокола, а не способности настоящей LLM самостоятельно
выбрать Research.

Проверены история и system context, tool definitions, JSON arguments/results,
обычные ответы и живые потоки Chat Completions/Responses, метки между событиями,
JSON-экранирование, сохранение reasoning item и IDs. HTTP-провайдер ждёт получения
первого текста клиентом перед завершением, поэтому полная буферизация не могла
дать ложный успешный результат. При ошибке detector запрос не дошёл до provider.
Проверены фактические provider endpoints обоих API.

Подтверждённые пробелы закрыты узкими адаптациями:

1. Неизменённый `structured_messages` должен сохранять identity: его deep copy
   заставлял native translator перезаписывать замаскированные `texts` исходной
   историей. Копируются только изменяемые поля.
2. Входной Responses translator пропускает строковые
   `function_call.arguments` и `function_call_output.output`. Subclass адаптирует
   только эти поля, сохраняя исходные envelope items, reasoning и IDs.
3. Общий потоковый механизм не обеспечивает нужное восстановление Responses
   и tool arguments. Iterator меняет native events и удерживает незавершённую
   метку; отдельного SSE-протокола нет.
4. Случайные метки каждого запроса несовместимы с encrypted continuation,
   способным помнить прежние метки. Используется стабильный HMAC по проверенному
   пользователю, типу и значению. Обратная карта остаётся в RAM одного запроса;
   постоянной базы соответствий нет.

Отдельно наблюдалось: два synthetic aliases с одним backend и разным `mode`
перевели Chat Completions через native Responses bridge. В ответе text +
function_call bridge не сохранил tool call. Fixture исправлена на разные
backend names и проверяет реальный endpoint; само bridge-поведение этим не
исправлено. Его применимость к действующим и будущим маршрутам остаётся вопросом
приёмки.

SHA-256 проверенного `guardrail.py`:
`da869aa3128f856c0700f0fa7eb5f120f25957efd1489b9823432a1ada0ce52a`.

## Анализатор: реальное распознавание и HTTPS

Исходники: [`services/anonymizer/`](../../../services/anonymizer/).
Распознаватели реквизитов и NER взяты из готовых пакетов. Тонкий API возвращает
native Presidio spans в координатах исходного Unicode-текста. Кеша, очереди,
таблицы замен и собственного обучения в runtime нет.

Прошли четыре API tests с реальными моделями: аутентификация, схема и ограничения
входа, исходные Unicode offsets и выбранные реквизиты. HTTPS API отвечает;
`/analyze` без bearer получает 401. Сертификат проверяется выделенным тестовым CA;
отключение TLS verification не использовалось.

Семь исходных fixtures содержат 33 размеченных сущности. Разметка между
кандидатами не менялась. Полный набор ошибок сохраняется, а не превращается в
успешный тест изменением ожиданий.

| Измерение | Slovnet + NoOp NLP | Native spaCy + контекст паспорта |
| --- | ---: | ---: |
| Точное совпадение границ и типа | 28 / 33 | 27 / 33 |
| Покрытие отмеченных чувствительных символов | 86,28% | 90,07% |
| Лишние маскируемые символы | 30 | 3 |
| Медиана запроса | 15 мс | 35 мс |
| Максимум запроса | 69 мс | 141 мс |
| Память после запросов | 162 МиБ | 301 МиБ |
| Пиковая память группы сервиса | 292 МиБ | 343 МиБ |

Это результат маленькой синтетической подборки, а не оценка качества на
документах заказчика. Деление ФИО на два spans ухудшает точное совпадение, хотя
буквы имени могут быть закрыты; поэтому отдельно приведено покрытие символов.

Содержательные ошибки: Slovnet пропустил полное ФИО после «ИП»; spaCy закрыл
имя/отчество, но оставил фамилию. Оба кандидата пропускают реквизиты с заменой
цифр буквами после OCR и части полного адреса. Готовое паспортное правило без
контекста принимает обычные десятизначные номера за паспорт; native контекст
spaCy уменьшил эти ложные замены, но паспорт без подписи также может быть
пропущен. У spaCy были лишние ORG spans, включая emoji.

Пять одновременных запросов к одному Slovnet worker с текстом 5405 символов
завершились за 0,17–0,89 с; запросы штатно обслуживались последовательно.
Это измерение одного CPU-кандидата, а не нагрузочная приёмка портала.

Отдельно связаны настоящий HTTPS-анализатор и native pre/post hooks обоих API:
на вымышленном запросе ФИО/компания исчезли из обработанного контекста, исходный
текст восстановился точно. Это локальная композиция компонентов; постоянный
сетевой маршрут из production LiteLLM она не принимает.

Для проб использованы штатные systemd units с MemoryMax 1 ГиБ, CPUQuota 200%,
TasksMax 32 и явным RuntimeMaxSec. Gunicorn sync timeout 30 с предшествует
нативному regex timeout 60 с: Presidio при собственном regex timeout пропускает
правило, поэтому уменьшать его ниже deadline worker нельзя.

## Граница Research и обязательный остаток

OpenWebUI хранит проверяемый builtin owner в `metadata.tools`: `type=builtin`,
`tool_id=builtin:<name>`, реальный callable. В LLM tool schema эти признаки не
передаются. Пользовательский tool с тем же именем имеет приоритет перед builtin.
По одному имени `search_web` разрешать раскрытие нельзя.

Штатный Filter `request` получает этот реестр после разрешения tools. Наименьший
кандидат для следующего этапа — передать его доверенную привязку через существующий
подписанный контекст запроса. Новый Research framework не требуется. Текущий
бюджетный token подписывает пользователя, модель и chat/answer IDs, но не tools;
его нельзя объявлять уже готовым разрешением на Research.

OCR уже имеет существующий подписанный `document_ocr` service-operation с
пользователем, файлом, плательщиком и wire model. Это готовый источник доверия,
но его подключение к исключению guardrail ещё не принято. Исключать всю Luna
или общий ключ нельзя.

До production остаются: доверенные исключения и реальный tool loop по человеку
и компании; все действующие route families и служебные задачи; переход старой
истории с encrypted reasoning; поддерживаемые event types и непрозрачные поля;
падежи и качество на согласованных материалах; совместимость бюджетов/1С/OCR;
пользовательская приёмка и окончательная упаковка. Произвольные изображения и
нечатовые каналы текстовым прототипом защищёнными не объявляются.

## Маршрут API и поставка

Подготовлено согласование с администратором GATE:

Согласуем ограниченный TCP-проброс с разрешением только фактического исходящего
адреса портала. HTTPS завершается на анонимайзере, GATE передаёт TCP.
Точные адреса, порты и административный маршрут сохранены в приватном
операционном контексте. Проброс и фактический HTTPS-запрос из контейнера
LiteLLM пока не подтверждены; проверка локального API не заменяет эту границу.

Тестовый TLS CA действует до 09.12.2026; ключи и bearer находятся только в
приватном контуре. Постоянные сертификаты и автозапуск относятся к внедрению.
Временные сервисы ограничены по времени и подлежат адресной остановке после проб.

Измерения native/HTTP cases и распознавания получены на указанных исходниках.
Исходные частные журналы и install reports остаются в игнорируемом
`local/goal623-stage1/`; секреты в отчёт и Git не перенесены. Оценка и условия
продолжения ведутся только в [предложении](../../commercial/planning/DATA_ANONYMIZATION_CUSTOMER_PROPOSAL_2026-11-21.md).

## Дополнение 05.12: весь каталог и прямой клиентский маршрут

Этот раздел уточняет прежний перечень моделей; он не сокращает требование GOAL
до отдельных примеров. Свежие read-only GET `/api/models` вернули **16** записей
администратору и **13** обычному сотруднику. SHA-256 безопасных сортированных
проекций — `3e789bc526cfc4b1d5b9a3677b0c294162a11388ce6fbab0a3e3abb92c4002a7`
и `f8ffffc1107a0f052fcbac835027f642de2ef9991fe1a1fac934b0faa86624f6`.
Это не хэши raw HTTP и не доказательство выполнения inference. Число записей
каталога, 16 gateway aliases, 16 active Model rows и 206 inactive cache rows
относятся к разным штатным реестрам и не подменяют друг друга.

Проверены effective native Config и исходники фактического OpenWebUI 0.12.2,
image `sha256:39f3fd9c25c2529767a0f4d5a99991216b3eda0d8891b3fcd49c2fd80ba7540a`.
Этот image отличается от прежнего `a621…`: предыдущие runtime PASS автоматически
на него не переносятся. Все пять сохранённых OpenAI connections ведут на общий
LiteLLM; четыре aliases connection 0 используют Responses, остальные — Chat
Completions. `openai.enable=true`, `ollama.enable=false`, `direct.enable=false`.
Default UI model — `gpt-5.4-mini`. Production gateway `551f…` по-прежнему имеет
пустой список guardrails; подготовленный anonymizer `default_on` не активирован.

| Область | Подтверждённый native owner и применимость | Граница доказательства |
| --- | --- | --- |
| Все видимые base models, включая без model-specific filterIds | Native model cache → OpenAI connection → общий LiteLLM; active global Filters выбираются независимо от model filterIds | Read-only Config/source; не индивидуальный inference каждого alias |
| Четыре нынешних Workspace-профиля | Native Model.base_model_id указывает на `gpt-6.1-terra` / `gpt-6.1-sol`, затем connection 0 | Read-only Config/source; доступность сотруднику определяется native ACL |
| Default и новый Workspace на существующей proxy base | Тот же resolver и global Filters; default metadata не требует отдельного filterIds | Source invariant; создание нового production профиля не выполнялось |
| Новая base model | Общий connection и global Filter применимы при регистрации через существующий proxy route | При privacy ON другой gateway отвергается существующим connection binding; добавленный provider-specific маршрут требует отдельной квалификации |
| Arena | `process_chat_payload` выбирает server-owned submodel до global Filters и применяет его параметры; dispatcher использует тот же выбор | Source invariant; отдельного provider endpoint нет |
| API | `/api/chat/completions` и `/api/v1/chat/completions` используют один native main owner и global Filter chain | Приёмка direct admission описывается отдельно ниже; прежние API cases не повторяются |
| Auxiliary tasks | Оба native task defaults — `employee_budget_service`, server-owned target — `gpt-6-luna`, общий gateway | Source/config applicability; это не разрешение service/Pipe bypass, подписанный policy и actor/source/target ACL остаются обязательными |

В actual registry девять active Functions; три global Filters — Cost, Office и
Audio. Native filter selection начинает со всех active/global Filters. У Cost
`toggle=False`, у Office toggle не задан: клиентский `filter_ids=[]` не исключает
их. ENABLE_FUNCTIONS и ENABLE_PLUGINS не переопределены, native defaults включены.
У ordinary employee `workspace.models=false`, поэтому отсутствие права создавать
Workspace не отменяет применение глобальных Filters к разрешённым профилям.

Обнаружен конкретный обход: native main доверяет `model_item.direct` для
клиентского dispatcher через Socket `request:chat:completion`; `direct.enable`
здесь ограничивает UI, но не server admission. Существующий Cost Filter проверял
privacy direct после early skip по клиентским `owned_by`/`pipe`. Audio без media
и Office без зарегистрированных corporate tools такой plain-text запрос не
отклоняют. В существующий Cost.request добавлена проверка server-owned privacy
valve сразу после проверки native context, до любых route skips. Нового settings
owner, endpoint или патча ядра нет; privacy OFF сохраняет прежний путь.

NoNN contrast на неизменённых входах: исходный Cost дал семь assertions FAIL,
errors/skips 0; кандидат — PASS для восьми ON подслучаев, двух OFF и существующих
non-direct controls. Это component reproduction, не native HTTP или browser PASS.

**Native HTTP direct qualification: PASS в указанной границе.** Выполнены шесть запросов через
тот же `main.app`, actual lifespan, loopback HTTP, native auth обычного сотрудника
и global Function loader: baseline ON ×2, candidate ON ×2, candidate OFF ×2.
Внешняя граница фиксирована только на ответе Socket event caller; действующего
browser/client LLM нет. Native global Filter получил все шесть запросов с
`actor_role=user`, `auth_type=api_key` и `request.state.direct=True`, несмотря на
`filter_ids=[]` и `direct.enable=false`.

| Исходник / privacy | non-provider direct | forged Pipe direct | Fixed Socket emits |
| --- | --- | --- | ---: |
| Baseline / ON | HTTP 200 | HTTP 200 | 2 |
| Candidate / ON | HTTP 400 `unsupported_task_or_direct` | HTTP 400 `unsupported_task_or_direct` | 0 |
| Candidate / OFF | HTTP 200 | HTTP 200 | 2 |

У baseline/OFF точная последовательность и содержимое system/user messages
совпали с входом fixed client. Всего ровно четыре fixed Socket emits;
model/provider/detector calls 0, HTTP retries 0. Пустые native embedding/reranking
models проверены до старта HTTP; ни модели NER, ни embedding не загружались.
У тестового пользователя удалён API key; native Uvicorn task завершён, loopback
listener закрыт, gateway и internal network удалены, WebUI автоматически удалён
после выхода. Exact owner remaining вернул code 0 / пусто. Локальный managed run
`e7cfdbe7942b4891866beb715789bd7c` завершился code 0; global active/pending пусты.

Привязка: raw candidate Cost SHA-256
`da857b3f406a85b33ae45d79fb5d097c59ac98a800a263ba89eb38aa4873c7d4`,
native fixture `9f3f1012844e3bee07bf86031e1483454cec483122e969a0b45d7cd8c9b43342`.
При загрузке Function текст штатно нормализует CRLF→LF; его content hashes
отдельно сохранены в runtime evidence вместе с raw source pins.
Приватные receipts окна `goal623-catalog-direct-20261205-070543`:
`run.safe.json` SHA-256
`681a9cd74ff02f35a5c95cacc8ec5693941b814a7a89bf7796395952f8172b05`;
`saved-chat-receipt.safe.json` SHA-256
`9d009551c4b363d380344274612297e512d67e146fc061c65ab590e47808507b`.

Первое окно сохранило FAIL: native приложение и lifespan успешно стартовали, но
первый запрос получил 403 до Filter, без Socket emits. У обычного пользователя
в isolated DB отсутствовал native `features.api_keys`; глобальный
`auth.enable_api_keys` сам по себе этого права не даёт. Оба native auth guard
возвращают одинаковый текст 403. Исправлена только подготовка fixture через
существующий Config: копируются native default permissions, включается один
`features.api_keys`; endpoint allowlist сохранён. Это не доказательство запрета
direct. Первоначальное окно, его raw source pins и terminal cleanup сохранены;
перед разрешённым повтором выполнены source-only preflight и freeze. Actual
runtime обеих API gates и точный endpoint allowlist проверены до первого
HTTP-запроса успешного окна. Прежние API, recovery и child cases не повторялись.

Настоящее покрытие всех aliases с включённым gateway, обычный браузерный путь,
совместимость provider-specific payloads, мультимодальные маршруты и production
cutover остаются отдельными пунктами общей приёмки. Произвольный новый custom
Pipe или включённый Ollama backend не становятся квалифицированными от одного
global Filter selection: текущий Ollama выключен, единственный service Pipe имеет
собственную подписанную policy; новые extension paths потребуют своей проверки.
Здесь приняты inventory/source, NoNN reproduction и native HTTP direct admission
на указанном image и источниках. Никаких внешних LLM calls,
реальных пользовательских материалов или production изменений не было.
