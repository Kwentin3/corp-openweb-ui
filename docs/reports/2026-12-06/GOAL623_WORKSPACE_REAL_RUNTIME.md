# #623: связный маршрут с настоящим распознавателем

Дата: 6 декабря 2026 года. Текущая запись исполнения и полный продуктовый контракт — [issue #623](https://github.com/Kwentin3/corp-openweb-ui/issues/623). Этот документ фиксирует фактические результаты продолжения после [ревью 7457021799](https://github.com/Kwentin3/corp-openweb-ui/issues/623#issuecomment-7457021799), а не отдельный план.

Владелец поручил продолжить полный GOAL. Принятый последовательный HTTPS baseline отдельного текста сохраняется; он не подтверждает полный Workspace-ход. Качество сохранённого v11 — FAIL. Защита рабочего портала OFF; PRODUCT PASS и разрешение на включение не заявляются.

## Исходное реальное окно: отказ до провайдера

Измеряемый runtime — `31f0cca9603906cf95d8fee90948fcec00ac5834`, отдельный API — source manifest `35d0c02d361adaed58a355ae67903301d10380cce4eb710ff4b128749daef950`, SM venv `838e2b80207e02b3`. Источники и backend проверены; дрейф окружения причиной отказа не является. Более поздние commits PR не приписываются этому измерению.

Путь: действительные native auth/resolver/Filters → полный запрос с 18 tools → штатный pooled DetectorClient → настоящий HTTPS SM+Slovnet. Только внешний provider leaf фиксирован; обращений к платной LLM нет. Planned scope: два warmup leaves, Workspace nonstream и сохранённое stream-продолжение, cap4. Фактически провайдер не достигнут даже в первом warmup.

| Измерение достигнутой границы | Факт |
| --- | ---: |
| Полный native context | 35 392 B: messages 1 943 B, tools 33 427 B |
| Число tools | 18 |
| Реальные HTTPS batches | 2, оба HTTP200 |
| Обычный text batch | 160 значений, 21 667 символов, 3,738 s |
| JSON key batch | 50 значений, 435 символов, 0,146 s |
| Сумма HTTPS-длительностей | 3,884 s |
| Native pre-hook | 3,919 s |
| Warmup HTTP-запрос | HTTP500 за 4,645 s |
| Внешние provider calls | 0 |

Guardrail остановил отправку с ошибкой чувствительного машинного ключа/идентификатора схемы. Это успешная безопасная остановка, **не успешный пользовательский ход**. Workspace, continuation, knownSession recognizers, live composite/schema/usage/SQLite acceptance и нагрузка трёх сотрудников не достигнуты. Эти длительности не являются p95 полного маршрута.

Пределы окна: WebUI360 / gateway430 / local600 s; изолированные 2 GiB / 2 CPU / 128 PID; detector cap256 HTTP и 1M text chars, без урезания входа. Run `74b4d35169874d96b299330b35df50c1` завершён кодом 1. Все 11 файлов evidence собраны с точным совпадением remote/local SHA256; собственные контейнеры, сеть, auth и remote staging удалены.

## Точный диагноз и граница сохранённых данных

Первый observer сохранил тела запросов, но для ответов детектора — лишь SHA/count. Этот дефект сохранения исправлен двумя конечными адресными replay: по одному на каждый исходный batch. Полного Workspace-повтора ради диагностики не было; новых входов и корпусов нет.

Разрешён один адресный replay того же json_key batch через тот же DetectorClient и HTTPS-маршрут. Request SHA256 `25130d5ba3d01a4a0e4931bb10c43b6e5552103d97fd4c8541f2a354e3de2cc8` и response SHA256 `0593bb5a6e05b60013e1a91e7459b2a31a9a2869e73544fafa13046690df3567` совпали с первой попыткой побайтно. Один HTTP-запрос; 50 rows, семь spans; внешнего provider нет. Собственные ресурсы и auth replay также убраны.

Семь полных ключей получили `ORGANIZATION` / score0.85: `maxLength`, `minLength`, `additionalProperties`, `maxItems`, `minItems`, `X-OpenWebUI-Chat-Id`, `X-OpenWebUI-Message-Id`. Это ключи схем и свойств, а не значения имён инструментов. Реальные paths и offsets сохранены приватно. Сам score не доказывает конкретного recognizer owner.

Один replay оставшегося исходного text batch (160 значений / 21 667 символов) вернул 82 spans; request SHA256 `b13b288e22bf20f85788d80561691d4e64b2fb8aee91131249cc999735d63716` и response SHA256 `42958663e1a3d341697521d3f8c87d54d12c4a0ea1d96a5a519ebba1c99f3358` совпали с первой попыткой побайтно. Четыре уникальные находки затрагивают 26 защищённых machine-value slots: три имени `get_officecli_help`, `apply_office_spreadsheet_batch`, `apply_office_presentation_batch` и `integer` в 23 schema.type позициях. Остальные 78 spans — 62 описания схем, 11 titles, два literal values, два system spans и один user span. Mapping построен по точному исходному `_strings`, без догадки о walker или владельце по score; unmapped0.

В едином порядке validation slots первым подтверждённым blocker является `maxLength` в schema tool[3], а первым machine-value — `get_officecli_help` у tool[4]. Порядок HTTPS batches сам по себе не является порядком проверки slots. Одного исправления семи ключей недостаточно. При повторной проверке полноту исходника нужно сравнивать через существующее Session reconstruction; защищённый provider wire — с actual protected-after, а не с сырым системным текстом.

По точным исходникам работающего API подтверждено: ветка json_key действительно передаёт native NoOp artifacts с пустыми tokens; spaCy fallback не вызывается. Однако supplemental Slovnet исключает настроенные primary entities только при непустых tokens и для этих ключей снова допускает общий ORG-NER. Это объясняет риск данной композиции на технических идентификаторах. Исходные ответы восстановлены полностью; устранение всех препятствий и конечная пригодность чата всё ещё требуют реального прогона.

**Отклонённое исправление:** безусловно исключить ORG из Slovnet для json_key. При выключенном spaCy это оставит неизвестное название компании в пользовательском property key без общего ORG detector. Наличие literal/RF/подписанных полей не заменяет этот класс. Список из семи исключённых слов и сокращение набора tools также не принимаются.

Граница адресного исправления: доказанные служебные позиции/формальные type-enums JSON Schema и родные forwarded-session headers/public native dispatch identifiers отделяются от пользовательских имён и данных. Существующие native schema/executor owners должны задавать смысл; пользовательский флаг, имя tool или широкий header prefix его не доказывают. Проверка значений, defaults, descriptions, examples и пользовательских ключей сохраняется.

Первый локальный snapshot key-position исправления `386904b03b077e84eb977bfe626f3bdf9df53927` прошёл 97 native focused tests; четыре прежних условия точного pinned source/session/route helper пропущены без изменения условий и не объявляются принятыми. В нём проверены неизвестное название компании в ключе, foreign/custom headers, подпись/полная схема/principal ID и изменение после auth. Этот snapshot не включает четыре machine-value blockers и не опубликован как готовое решение Workspace. Тот же срез продолжается до их адресного устранения; реальный a621 owner и сквозная проверка остаются обязательными.

## Кандидат адресного исправления

Runtime-кандидат `2c1461f012fad39ffd5a331d2c3b5df6e36733cf` объединяет исправление ключей и четырёх machine-value blockers в существующем structural owner. Native `referencing.Resource.subresources()` и JSON Schema meta-schema определяют реальные schema nodes, keywords и допустимые type-token значения. Идентичные bytes в пользовательском property/default/example не получают такого допуска.

Existing OpenWebUI issuer передаёт `schema_roles` через уже подписанный контекст: фактические stock builtin function objects либо зарегистрированный Office owner `server:officecli` задают публичные dispatch names; native config/actual OpenAPI executor — forwarded-session header aliases в определённых property positions. Произвольный external owner, даже с корректной native closure/hash, не получает public-name role. Вновь вычисленный caller hash не превращает чужой alias в родное имя. Native auth и prehook повторно проверяют полный schema digest; поздняя мутация останавливается до NER. Это классификация control tokens, **не новое разрешение раскрывать оригиналы в аргументах**. Общий ORG-NER для пользовательских ключей сохранён; API35d и модель не меняются.

Существующие owners и публичный контракт изменены в четырёх extension-файлах, без нового сервиса/БД/endpoint/core patch. Новые runtime imports разрешаются из существующего qualified gateway image; native tests выполнены именно в нём. Обе архитектурные карты и README обновлены в том же PR. Это описание кандидата, не рабочего включения.

Final focused package: **102 PASS / 4 прежних SKIP**, 20,05 s, exact gateway image `760609a082b2760a9af9b82b8f1efb950ffd528862155bdb937235886f7243a1`. Проверены scalar/union types, source positions, неизвестная компания в ключе, mutable descriptions/defaults/examples, actual issuer с изолированным внешним tool framework, public/foreign names, custom header/executor, подпись, principal ID, полная схема и мутация после auth. Четыре SKIP касаются недоступного точного pinned source/session/route helper; actual route не объявляется принятым. Snapshot manifest `625752ea5e2d81fc7f64bafae893ca9a6bc5385b304f6200d58e7278c546d07d`, pytest evidence `2f41c2db3b0e95b38bc76c75238938383aad69219507021b1b70301c6462835a`.

По сохранённому exact a621 `utils/tools.py` SHA256 `7f1ab18422adbd1443bbb47bcc9f25433503cd0e91d7f0ee7d212bf1e4022f1b` отдельно подтверждено происхождение top-level server.id и server_id в native closure. Actual first harness включает native forwarding до импорта приложения; header aliases совпадают с defaults. Это source facts, а не запуск приложения или доказательство production config.

Первый тестовый запуск остановился до pytest из-за Docker entrypoint; следующий — на collection из-за неподходящего ephemeral venv path. Они сохранены как setup failures. Промежуточный candidate NameError исправлен; позднее добавлена проверка digest после auth. В итоговом окне использованы исходный image Python и его package paths, только pytest dependencies во временном пространстве. Все собственные контейнеры и remote stages удалены. Ни один setup failure не выдан за проблему распознавателя.

## Независимое исправление ошибки объёма

Кандидат `3564cc8401edaf5142c1577703cbc30b7e6fab9c` различает `DetectorInputLimitError` и транспортную недоступность: сотрудник получает объяснение слишком большого фрагмента; внешняя отправка останавливается. Лимиты 100k combined chars / 256 items / 256 matching known values / 512 KiB JSON и деление только между целыми items сохранены. Ошибка содержит счётчики, без исходных значений. Превышение общего числа items в чате само по себе не является отказом, если они помещаются в несколько полных batches.

Десять focused client tests приняты. Новый native guardrail behavior case и существующая обработка outage проверены [обязательным active-ci](https://github.com/Kwentin3/corp-openweb-ui/actions/runs/47652964580); [Portal help contracts](https://github.com/Kwentin3/corp-openweb-ui/actions/runs/47652964469) также SUCCESS. Это extension change; ядро и работающий API не изменялись. Временный task worktree убран после проверки сохранности идентичного дерева в опубликованной ветке.

## Что остаётся непроверенным

Полный Workspace и продолжение с реальным детектором пока не проходят. По решению владельца нагрузочный сценарий — **три независимых сотрудника с активными чатами**. Допустимое whole-turn ожидание ещё не согласовано; последовательные пороги анализа 2/10 s сохраняются. Целевую конкурентность нельзя подменить несколькими запросами одного чата.

Дальнейшая реализация качества выбирается по конкретным причинам: в сохранённом v11 есть и геометрия/классификация полей, и overlap-представление EMAIL/ORG, и неоднозначность ИП. Общее переписывание field_context не считается доказанным единственным решением. История, Research/Office/дочерние/API, полный каталог, изоляция, восстановление, выпуск и пользовательская приёмка остаются обязательными по #623.

## Приватная привязка результатов

Тексты запросов, полные detector responses, source trace и операционные сведения остаются в `local/goal623-stage1/route-cost-real-workspace/`.

| Артефакт | SHA256 |
| --- | --- |
| `outcome.safe.json` | `27e763c862465b5c5b49d7f2a8c005c5f1f425cc8e7202308dc43c9eb4631371` |
| `evidence-sha256.safe.json` | `61d99e8167f05d1abe39b82edfc51d7036cbb626041e6103b8a8495d4642d709` |
| Replay `response.private.json` | `0593bb5a6e05b60013e1a91e7459b2a31a9a2869e73544fafa13046690df3567` |
| Text replay `response.private.json` | `42958663e1a3d341697521d3f8c87d54d12c4a0ea1d96a5a519ebba1c99f3358` |
| `text-slot-mapping.private.json` | `b189c4d969430c34bc516c7ccd2d78a35697e1bb0b030439dac6ddaf9f85e804` |
