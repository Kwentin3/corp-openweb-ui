# #623: связный маршрут с настоящим распознавателем

Дата: 6 декабря 2026 года. Текущая запись исполнения и полный продуктовый контракт — [issue #623](https://github.com/Kwentin3/corp-openweb-ui/issues/623). Этот документ фиксирует фактические результаты продолжения после [ревью 7457021799](https://github.com/Kwentin3/corp-openweb-ui/issues/623#issuecomment-7457021799), а не отдельный план.

Владелец поручил продолжить полный GOAL. Принятый последовательный HTTPS baseline отдельного текста сохраняется; он не подтверждает полный Workspace-ход. Первый независимый v11 дал FAIL; после ограниченной доработки тот же набор прошёл как seen-регрессия. Новый независимый итог также FAIL; критерии не изменены. Защита рабочего портала OFF; PRODUCT PASS и разрешение на включение не заявляются.

## Текущее продолжение 14.12: сохранённая ссылка исправлена, документ не получен

Владелец разрешил работу на HOME без общего ограничения срока. Это не отменяет
границы отдельных процессов и согласованных подключений к production.
Общий денежный потолок остаётся USD 18; 1С на паузе, production enable не разрешён.

В следующем обычном чате пять первых ответов сохранили стороны, направление
платежа, город, падежи ФИО, сумму и отсутствие НДС. На первом фактическом
внешнем запросе скрыты все 33 подписанных поля; сохранены оба сообщения,
40 схем tools и полный текст developer-инструкций. Это ограниченный пример,
а не прохождение общего порога лишних замен 1%.

Первая попытка Research была ошибкой подготовки агента: выключенная штатная
возможность веб-поиска исключила search_web/fetch_url из tools. После её
включения через обычное меню интеграций модель сама выбрала поиск и загрузку.
Пользовательский вопрос не дополнялся компанией, URL или названием инструмента.

Загрузка страницы выявила подтверждённый дефект сохранённых аргументов.
Новая чувствительная часть URL требовала защиты, но точный подписанный replay
прежнего вызова возвращал открытый адрес и останавливал продолжение.
В 35486e46 существующая stateless Responses-ветка сохраняет уже подготовленную
защищённую проекцию только при совпадении подписанного вызова, digest аргументов,
допущенного URL и точного обратного соответствия. Исходный checkpoint и байты
вызова не переписываются; opaque, Chat Completions и несовпадения закрываются.
На фактической истории из 17 элементов и 42 tools скрыты все шесть копий URL, включая
декодированное имя; сохранены восемь управляющих параметров и точная локальная
операция. Новый сервис, parser или владелец состояния не добавлялся.

Продолжение чата прошло этот отказ, но Research по содержимому не принят.
Модель прочитала две страницы другого оператора, приписала их обсуждаемой
компании и привела непроверенные ссылки. В этой ветке нет официального PDF,
OCR или нового File. Ранее полученный официальный21-страничный PDF остаётся
результатом прежнего запуска и не засчитывается текущему.

Office завершился без ошибки API и без DOCX. Выбор руководства word теперь
успешен. Точные File ID, download URL и SHA исходника присутствуют на внешней
границе; модель не вызывала чтение, редактирование или рендер документа.
Вместо этого она проверила базы знаний и объявила шаблон недоступным.
Подтверждены ошибки подготовки: штатная инструкция библиотеки требует
run_sub_agent, которого нет среди 40 tools; одноразовый Skill не опубликован
через существующую библиотеку шаблонов и не имеет её обязательных метаданных.
Read-only native API также подтвердил пустую Knowledge и отсутствие обоих
корпоративных Tools и corporate-office-worker. У исходного File нет извлечённого
текста. Добавление одного tool само по себе эти ошибки не устраняет.
Нужны штатные публикация и worker-профиль, а не новый адаптер или ослабление
инструкции. Платный дочерний вызов прежним финансовым планом не разрешён;
его полные инструкции, история и границы требуют готового расчёта до запуска.

Семантический итог остаётся FAIL: готового файла/рендера нет, срок оплаты из
шаблона не прочитан, ложные выводы Research перенесены в ответ. Повтор7Р и
Mini в этом окне не запускались. Сохранены исходный чат, pre/post контекст,
семь фактических Office-запросов и провайдерские логи; закрыта диагностика.
Настройки retrieval возвращены точно. Временный SSH-доступ удалён15:13:34UTC,
окно приложений завершилось штатно15:13:54UTC без OOM, PostgreSQL exit0.
Offline Compose и canonical readonly binds восстановлены, два тома сохранены,
свежий provider env удалён. Первые попытки финансового закрытия не записали
ни одного изменения: устаревшее ожидание caps, затем истёкший unit guard.
На отдельном прежнем native stage с dummy-провайдерами выполнены ровно девять
штатных записей retire и итоговое чтение. Caps/ACL восстановлены, Mini/OCR
заблокированы, OCR-плательщик отключён; spend, периоды и audit сохранены.
Финальный native ledger всех окон — USD 0.155653555. С прежним известным
неучтённым ответом USD 0.004992050 консервативная сумма — USD 0.160645605,
остаток — USD 17.839354395. В текущем окне 24 API-попытки: 23 подписанных
успешных Luna и один отказ до провайдера с нулевой стоимостью; Mini/OCR нет.
Точное число физических HTTP-повторов отдельно не измерено.

Закрытый этап закончился 15:24:09 UTC без модельных или поисковых вызовов:
controller отсутствует, все четыре контейнера завершены без OOM, PostgreSQL
с кодом 0. Полные строки семи чатов, трёх Files и три uploads сохранены.
Offline Compose, canonical source и оба тома сохранены; остановленные WebUI
и Gateway удалены, временных listeners и fresh provider env нет.

Обязательный active-ci для функционального35486e46 не начал ни одного шага:
[job151744600746](https://github.com/Kwentin3/corp-openweb-ui/actions/runs/49315584249/job/151744600746)
содержит прежний billing lock. Повторный запуск без изменения условия не делался.
Готовый документ, поддержанный worker-профиль, корректные источники и продолжение,
общие quality/SLA/маршруты, восстановление после потери RAM, TLS/renewal owner,
CI и разрешённая пользовательская поставка остаются обязательными. GOAL открыт.

## Предыдущее закрытое окно: локальный селектор Office и единый источник модулей

В a9003b48 существующее подписанное разрешение native Office owner охватывает только зарегистрированный POST /v1/officecli/skills/load и фактическую схему. Ровно один уже открытый skill из ответа модели передаётся внутреннему OfficeCLI. Метки не расшифровываются; path, topic и дополнительные поля этого допуска не получают. Checkpoint хранит masked-проекцию и digest выданных аргументов. Нового каталога, парсера инструкций, сервиса или core-патча нет; обе карты архитектуры обновлены.

Прошли 389 связанных pytest; два прежних inspect-теста требуют установленного WebUI. На сохранённом pre29, фактическом raw skill=word и настоящем руководстве CLI версии1.0.152 выполнен offline replay к31элементу с40инструментами. Первые29 обработанных элементов совпали дословно, новая история обезличена. Предыдущий checkpoint реконструирован, ACL/детектор/исполнитель были тестовыми. Existing HMAC/completion barrier допустил один fixture effect для stream/store=false и ни одного для раннего/позднего opaque, Chat Completions или store!=false. Это source/component admission, не живой DOCX или универсальная совместимость всех моделей.

На остановленном HOME убрана причина прежнего alias drift: четыре штатных readonly file binds связывают два канонических budget-модуля с их import-именами в обоих приложениях. Для обоих квалифицированных образов доказаны фактический import path, одинаковые inode canonical/alias и прежние байты; приложения при этом не запускались. Затем установлены точные Git blobs a9003b48 трёх изменённых canonical модулей и проверены их SHA. Физические alias-копии и прежние canonical файлы сохранены для отката, но runtime binds используют единственный источник. Native Compose config прошёл; образы, entrypoints, команды и PYTHONPATH не менялись. Все временные helpers/transfer-файлы удалены, контейнеры приложений остаются завершёнными. Живую UI/LLM/DOCX-приёмку нового кода ещё предстоит выполнить.

14.12 с 13:42:51 до 13:47:32 UTC выполнен отдельный закрытый startup admission a900 на прежнем native stage owner. Успешно запущены все четыре приложения с dummy-провайдерами, без proxy/forward и без модельных запросов. В реальных WebUI/Gateway подтверждены новые module SHA и единый canonical/alias inode. Обычный role=user получил HTTP200 от внутреннего каталога OfficeCLI: 6319символов, версия1.0.152, autoresident отключён. Это каталог руководств, не создание документа и не вызов модели. Chat6/File3 и полные row hashes совпали до и после действий чтения; один штатный финансовый RO подтвердил неизменные retired caps/ACL/блокировки/payer/spend/period/reset и все54сегодняшние записи расходов. Source/config/оба тома сохранены. Этап немедленно остановлен: controller отсутствует, MainPID0, все4контейнера завершены без OOM, PostgreSQL с кодом0. Новых расходов, финансовых записей или доступа к PORTAL нет. Живая UI/LLM/DOCX-приёмка по-прежнему не выполнена.

CI a9003b48 не стартовал из-за прежнего billing lock GitHub. Новых LLM-вызовов, OCR, финансовых записей, production enable или временного SSH grant в этом продолжении не было. Совокупная оценка расхода остаётся USD0.127276945; полный GOAL и критерии quality/SLA не закрыты.

## Финал 14.12: repeat-1117 закрыт, готовый DOCX не получен

По новому разрешению владельца выполнена одна повторная демонстрация в свежем обычном чате и отдельном временном окне Search/Privoxy. Общий денежный потолок остался USD 18 с учётом прежних запусков. Итоговый код — `fa3b2c49`, обе рабочие ссылки синхронизированы. Production enable не разрешён, 1С остаётся на паузе.

Пять обычных ходов завершились. Первый Research использовал короткий псевдоидентификатор вместо исходной компании. После дополнения штатной инструкции объяснением восстановления поискового запроса (`d468d812`) модель сама нашла нужный PDF. Сохранены исходные байты SHA256 `3CBD8749CBE799925A5BC2E54529700DC98D4074BAB12CA0DA54942E1E85FE89`; документ содержит 21 страницу, OCR завершился примерно за 88 секунд.

В Office исправлены два отказа; отказ на селекторе сохранился. Защищённая проекция новых аргументов stateless Responses (`560d6c5c`) позволила реально выполнить `create_tasks`, сохранив точные неизменённые аргументы и запрет изменения opaque-протокола. Допуск подтверждённых корневых JSON-ключей исправлен в `fa3b2c49`. При этом реально потребляемые WebUI файлы `source/backend/employee_budget_anonymizer_native.py` и `employee_budget_provenance.py` оставались старыми после обновления канонических файлов. Это была ошибка поставки: из-за неё отсутствовал `trusted_inputs`. Обе копии синхронизированы с каноническими исходниками с сохранением предыдущих байтов, затем перезапущен только WebUI. Последующий закрытый native Continue подтвердил `trusted_inputs`, 29 элементов входа / 40 tools и прохождение прежнего отказа на ключе `query`; провайдер был недоступен намеренно.

Разрешённое продолжение 7Р дошло до шести новых выполненных tools и штатного iteration limit. Слово в селекторе Office стало ORG-меткой, затем OfficeCLI вернул 422. Готового DOCX нет. Mini на ходе 8 после холодного перезапуска Gateway завершился, но назвал оплату «не согласованной» вместо исправленных трёх дней. Правка о трёх днях присутствовала в элементе 24 из 42 как до, так и после guardrail. Транспорт сохранил эту правку; ответ модели по этому условию не принят.

Последующий разбор retained native-лога подтвердил: сырой ответ Mini уже содержит «не согласован» и оговорку об отсутствии текста согласованного шаблона. Вся строка об оплате без меток совпадает с восстановленным ответом. В истории действительно есть прежние ответы о неизвестном сроке и неуспешные попытки работы с DOCX; проверенного файла нет. Это оправдывает оговорку об отсутствии проверки документа, но не отменяет позднее явно указанное пользователем условие о трёх днях. Подтверждённой ошибки инструкции, конверсии или restoration не найдено; точную причину выбора модели по одному ответу установить нельзя. Код и prompt по этому разбору не менялись.

Отдельно проверен источник имён OfficeCLI: pinned `v1.0.152` и `main` содержат одинаковый blob `1c031c…` файла [SkillInstaller.cs](https://github.com/iOfficeAI/OfficeCLI/blob/v1.0.152/src/officecli/Core/SkillInstaller.cs#L190-L203), где private `SkillMap` и `BuildSkillCatalog` формируют Markdown. В CLI `Program` (строки 212–249) нет JSON-выдачи, MCP передаёт одну command string / argv без enum или resources. Поддержанного машинного каталога в изученных точках не найдено. Возможная минимальная upstream-доработка — readonly JSON имён из собственного `SkillMap` с проекцией в enum существующей OpenAPI, без своего парсера или списка названий. Это предложение: код не изменён, runtime-проверки нет, сообщений авторам не отправляли.

В repeat-1117 учтены 30 API-попыток из 33: 27 успешных provider-транзакций, один отказ guardrail после ответа провайдера, один отказ до провайдера и одна диагностика с закрытым провайдером. Все неудачные попытки включены. Выполнено 17 вызовов при лимите 18; две дополнительные записи о вызовах в ветках не были исполнены. Фактическое число физических HTTP-попыток отдельно не доказано. Согласованные 66 остаются лимитом запуска.

| Накопительный финансовый итог всех запусков | USD |
| --- | ---: |
| Фактический native ledger | 0.122284895 |
| Известный неучтённый ответ Office, оценка по согласованным тарифам | 0.004992050 |
| Консервативная сумма с этим ответом | 0.127276945 |

У неучтённого ответа есть фактический usage: 39086 токенов короткой записи кэша, 3 обычных входных и 212 выходных. Его стоимость добавлена только к оценке; ручных исправлений ledger не было. Расчётный неиспользованный остаток потолка — USD 17.872723055. Invoice settlement и нулевые holds не заявляются: native API holds не раскрывает.

Финансовый retire завершён 12:39:28 UTC девятью штатными записями: исходные caps/ACL восстановлены, Mini/OCR заблокированы с нулевыми caps, service payer Valve очищен. Spend, периоды/reset, все 54 строки сегодняшнего учёта, чат и Files сохранены. Свежая копия provider env удалена по точному хэшу после возврата offline Compose. SSH cleanup PASS 12:40:37 UTC; около 12:41 UTC все четыре контейнера остановлены без OOM, Postgres завершился с 0. Остановленные Gateway/WebUI удалены, оба тома сохранены, Compose возвращён к baseline `2d828bf5`, локальный UI-forward завершён. Private evidence и rollback сохранены в существующих каталогах repeat-1117; новых сервисов или реестров не добавлено.

Приняты ограниченные исправления и безопасное закрытие окна. Полный результат не принят: DOCX отсутствует, Mini ошибся в условии оплаты. Открыты full quality/extra и SLA, privacy-ON cross-vendor с потерей RAM, проверка TLS на ingress и владелец продления сертификатов, обязательный CI (billing lock), отдельная приёмка 1С после снятия паузы и разрешение production enable. Локальные/native проверки и этот запуск не закрывают полный GOAL.

## Продолжение 08.12: Office остановлен на повторениях внутри одного прохода

Полный Office parent-child Run `8e19647ad9874643bc0dd4fe254b0935` не прошёл.
Первый запрос сохранил полный контекст и разрешённый неизменный Skill body;
но некоторые компании и телефоны, уже распознанные в обычном тексте, остались
открытыми в XML того же запроса. Первое «Заполните» было ошибочно распознано как
LOC и заменено; второе осталось исходным. Строгий `Session.record_call` остановил
`$.prompt` до дочернего вызова и OfficeCLI. Это дефект маскирования, а не повод
ослабить проверку raw tool arguments или вводить исключение для отдельного слова.

5519 raw argument deltas в точности составляют `arguments.done`, а `$.prompt`
побайтно совпадает с actual protected user input: модель не восстановила оригиналы
самостоятельно. `_mask_many` сначала получает все семь NER batches и только затем
создаёт tokens; новое знание текущего прохода не закрывает повторения во всех
динамических фрагментах. Требуется координация существующих `_mask_spans`,
`Session.token` и `Session.mask_known`, без нового matcher, NER-запроса или core.

Продуктовый выбор остаётся открытым: прежние negative tests оставляют `order_id`
исходным, даже если те же цифры уже распознаны как ИНН. Вопрос владельцу отправлен:
скрывать все уже известные значения либо сохранять исключение по несекретному полю.
Числовой тип после восстановления сохраняется; принятое правило банковского
контекста для ещё неизвестных 20 цифр не меняется. Изолированный draft не
квалифицирован и не интегрирован; ожидания negative tests не переписаны.

Retained cause SHA256 `c7ca0d754e379cbe4ff10fc2009e09442e98dd3473185a3e234b60c7684a20ef`;
source/gold collision analysis `73e92cc12f751c1aad847c6e277120f30bec22a36dbf686e241dccb1f2a17220`.
На существующем наборе6ae нет точных gold↔negative value collisions; это не
доказывает отсутствие влияния на качество и не заменяет решения владельца.
Сохранены22 evidence files/8401778B с точными SHA, один File и один Chat удалены
через native DELETE200; свои containers/network/stage/auth отсутствуют, SSH закрыт,
managed run завершён. Дочерних задач, CLI effects и платных LLM вызовов нет.
Новый NER-child DOCX, ordinary41 и реальная пользовательская приёмка остаются открыты.

## Продолжение 08.12: WebUI artifact сохранён как baseline до image fix

[Native export CI320](https://github.com/Kwentin3/corp-openweb-ui/actions/runs/48026753121)
успешно собрал source `7deb56a2f5eb43e4038707ca6f5ac1be4dc764c7`:
image `sha256:134d62daeeb54c1f709546f470146017a453fcf02c0906ef1a97dbb3de8d2fbc`,
artifact16152472243. ZIP SHA256
`01bdd7959ee156d23ce9a3cc401c0f3285c10a4fd4f14d238d96a6c922f5f756`,
gzip SHA256 `682fe47cef7974a61e784e809eea96e93a5057a5bb243fc1a3f00ebcad921ec1`;
все12 internal checksums совпали. ZIP, gzip и receipts (3704199831B) сохранены
в `local/goal623-stage1/webui-core-artifact-7deb-preparation/`, вне срока хранения
GitHub artifact. Delivery receipt SHA256
`cb2b21944b3f43a8e2e396daa8f6eb7774dc576a753594a01ccb732532ae0504`.

Существующий native Dockerfile/installer проверил все три core candidates
middleware2fde/router3f9b/main551. Финальный image inspector явно снимает
middleware/router; main покрыт штатной проверкой полного трёхфайлового manifest.
CI320 export не подменяет обязательный active-ci: отдельный CI319 на7deb успешен.
Image import, deploy и включения privacy не было. Последующий image issuer fix
меняет backend bundle:134d является PRE-fix baseline, итоговый образ нужно собрать
после согласованного целостного кандидата.

Native segmented transfer435,484s завершён в существующем bounded owner
`ca4ddaf542c84f369b8a951749921273`, terminal0/cleanup/processes0. Временные
segments/tails/URL/config/headers удалены. Первый9736 и его58904576B partial
segments сохранены как исходное свидетельство connect timeout; внешняя причина
не приписана. Повторных downloads/builds ради проверки уже принятого результата нет.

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

## Реальный маршрут после исправления: single и три сотрудника

Первый postfix RunId `3b021a2e3e17427894d1888afb782d51` также остановился до provider. В старом qualification fixture `anonymizer_operations` оставался false: тест не вызывал native issuer и не мог проверить `schema_roles`. Формальные JSON Schema keywords/type tokens уже проходили; public names и forwarded-session properties оставались без подписанных ролей. Это ошибка конфигурации тестового маршрута, а не доказательство неисправности нового issuer. Исходный FAIL сохранён. Последующий fixture явно включает существующий valve; API, модели и runtime-код не менялись.

Два конечных окна с runtime `2c1461f012fad39ffd5a331d2c3b5df6e36733cf` прошли семантические проверки. Qualified gateway `760609a082b2760a9af9b82b8f1efb950ffd528862155bdb937235886f7243a1`, OpenWebUI `a6212d0eebb91af02e4c6cd3a12d1fb1ba3a77faa0c499ab6167f60078515a2c`, настоящий HTTPS SM+Slovnet API35d/venv838; только внешний provider фиксирован. Фактически импортированные SHA пяти изменённых extension-модулей совпали со staged bytes. Это не проверка качества ответов реальной внешней LLM.

| Сценарий | HTTP-время | Результат |
| --- | ---: | --- |
| Single Workspace | 5,8767 s | HTTP200 / semantic PASS |
| Сохранённое stream-продолжение | 5,2544 s | HTTP200 / semantic PASS |
| Три сотрудника одновременно | 13,1573 / 13,3187 / 13,1261 s | Три HTTP200 / semantic PASS |

Single RunId `ade083637e0f4acbb2880b4cc2381eb2`: четыре provider leaves вместе с двумя warmup, 14 настоящих Detector HTTP. Workspace input 41824 B, продолжение 47749 B; 18 tools, schema 33463 B. Проверены полный source composite system/profile ровно один раз, история и результаты инструментов, Session reconstruction, соответствие protected provider wire, actor/root, SQLite/usage. Native issuer/auth предъявили 14 ролей, отсутствующих ролей нет. Увеличенный относительно старой малой диагностики checkpoint bundle 32286 B импортирован за 3,46–3,56 ms; эти факты не переносятся на произвольную длинную историю.

Тройной RunId `f6cd505e461f40ddae4d0f1474ff07dd` использует три настоящих отдельных Auths/users/signins/owned Chats. После шести последовательных seed/warmup leaves три полных Workspace POST стартовали с разбросом 0,613 ms; все интервалы перекрылись. Всего девять fixed provider leaves, 30 Detector HTTP / 211971 символ, ошибок0. Каждый контекст 41823 B / 18 tools; plaintext source/schema совпадают по смыслу, actors/roots/answers и protected mappings различны. Девять native ACL owner/cross-owner checks, committed SQLite, usage и полное восстановление контекста прошли. На сотрудника два checkpoint packets: bundle 21210 B, token wire16048 B/plaintext11909 B; import2,49–2,68 ms.

После замера 06.12 владелец согласовал для трёх сотрудников **до15 s дополнительного ожидания из-за анонимизации**, без времени внешней модели. Наблюдавшиеся13,13–13,32 s укладываются в предел; это один тройной замер, **не p95 и не SLA-гарантия**. Суммы четырёх Detector HTTP на сотрудника 10,119/10,896/11,618 s включают очередь и transport, не являются чистым временем inference. После-HTTP наблюдение4,47–6,51 s и completion barrier не включены в приведённое HTTP-время; дополнительная reconstruction/decrypt диагностика не выдаётся за штатную цену чата. Bootstrap116,87–124,00 s включает imports, migrations и native seed, а не только распознавание. Предыдущие194 s gaps не объясняются этими числами задним числом.

В каждом окне собраны17 evidence-файлов с точным local/remote SHA. Собственные containers/networks/auth/stages удалены; managed active/pending пусты. Ограничения: суммарно2 GiB/2 CPU,128 PIDs на контейнер, WebUI360/Gateway430/local600 s; постоянный API и production не переключались. Ни один принятый результат не требует нового NER replay ради подтверждения самого себя.

## Полный native UI: отдельная подтверждённая граница

Предыдущие Workspace/тройной замеры используют native HTTP без Socket.IO SID; они не доказывают цену всех инструментов штатного UI. В полном UI фактически42 tools/48423B schemas,39 schema roles/5249B. Сокращать registry ради прохождения нельзя. Допустимые15s остаются целевым пределом дополнительного ожидания; для этого полного UI они ещё не подтверждены.

Первое Research-окно `5f5eb4c2c7d9486e9007cd84229ce2f0` не имело SID: exact native middleware поэтому не включил Search/Fetch schemas;2 настоящих DetectorHTTP, HTTP500/8,934s, внешнего поиска0. После подключения к настоящему Socket.IO owner следующий caller ожидал singular task_id, хотя native response возвращает task_ids; `aef81bd983fd45368f3429a9fb1ed982` остановился до NN/provider. Это два отказа fixture, не провайдера или сети.

Третий `496211a84bcf4f07b286dd46adeaf4ac` прошёл genuine namespace-SID/actor/dispatch и actual builtin applicability, но native provenance отклонил39 ролей из-за добавленного нами фиксированного count32. Native terminal error сохранён в Chat/event; NN/provider/Search/Fetch0. Исправление `23ffcfba` убирает только этот произвольный count для schema_roles, сохраняя валидацию каждого descriptor и существующий принимающий wire-byte bound65536. На exact760 actual39 sign→verify и отказ oversized token по byte-bound прошли; другие32/256 лимиты не менялись. Encoder сам byte-limit не проверяет — это принимающая проверка до JWT decode.

Четвёртый `a743c6cff00849529622bbf0aa05e86a` на exact760/a621 подтвердил прохождение полного registry и первого provider request. Три DetectorHTTP200:256 text items/29153 chars/6,654s, ещё11/722/0,222s и73 keys/627 chars/0,161s; в text найдено124 spans, в keys0. Task завершился за8,572s ошибкой тестового stream serializer: reasoning item сдвинул позиции output, а fixture по старому индексу прочитал message как function call. Search/Fetch0, полезность Research ещё не проверена. Исправляется только serializer по сохранённому фактическому ответу; runtime/profile не меняются.13 evidence собраны с точным SHA, owned containers/network/auth/stage удалены, managed active/pending пусты. Старые отрицательные outcomes сохраняются.

## Явное подключение уже имеющегося native child

Read-only snapshot actual profile подтвердил использование community `corporate_document_delegation` и старый live Filter без native switch. Поддерживаемый default-OFF native adapter уже существует. Минимальное дополнение existing `office_workflow_release.py apply --native-corporate-delegation` лишь явно включает его через прежний valve; сохранение исходного состояния, source/valve readback и rollback остаются у того же оператора. Без opt-in переключение не происходит; три новых operator behavior tests PASS. Это кандидат поставки, не применение на портале.

Для actual child-окна native Config остаётся единственным владельцем лимитов:12 iterations/30000 chars, scoped concurrency/background=false; глобальный builtin enable=false сохраняется, direct internal delegate не требует его включения. Этот Config общий для native subsystem, его rollout требует учёта других callers. Реальный NER/OfficeCLI/File сценарий ещё не принят; прежние51 native adapter tests не повторяются ради отчёта.

Два первых actual Office-окна сохранены как FAIL до Office effects. В `89a7f3f8466d4bde94fa7bf8606b8f86` было2 настоящих DetectorHTTP200 и один provider request: fixed oracle искал FileID в USER, хотя native Skill уже передал его модели в instructions. Искусственно дописанный тестом USER metadata хвост вместе с компанией попал в один ORG span; full-context reconstruction не доказывает правильные семантические границы этой маски. Коррекция убирает искусственный append и копирует публичную ссылку из actual native Skill, без private original map. Во втором окне `0cb789d083ec45bc86b02f9b5a58ab48` выполнен один native child и3 provider requests; oracle не учитывал, что child получает тот же полный Skill в native Responses input с role=developer, а не только в instructions. Повторная source-only коррекция проверена на всех трёх сохранённых parent/child/parent payloads, с отказом для USER/tool decoys. Потери Skill в runtime не было; все3 full-context comparisons true.

Оба owned cleanup подтверждены, production/API35d не менялись. При втором запуске WUI peak достиг832 MiB cap; это само по себе не доказательство OOM. Existing supervisor ошибочно выбирал прежнюю blocking-ветвь вместо своего готового resource-sampling loop: host abort-floor в двух отрицательных окнах не подтверждён. Исправлен выбор того же loop, без нового monitor/runner. Следующее адресное окно использует WUI1280/GW960/Office512 MiB, суммарно2752 MiB/2CPU, preflight MemAvailable3,5GiB, host floor512MiB и прежние deadlines/case caps. Terminal OOM/memory events сохраняются до exact-owned удаления. Scope — direct attachment + pinned Skill; generic employee discovery этим не принимается.

Первые три отрицательных Office-окна использовали исторические images551/6dc. Они показывают конкретные причины на зафиксированных mounted sources, но не квалифицируют пару760/a621, на которой приняты Workspace и текущий Research. Новая Office-приёмка должна предъявить именно эту пару; эквивалентность разных images не заявляется.

## Ограниченная доработка полей и seen-регрессия

Кандидат `04988c70` + `23147574` меняет три service-файла. В существующем source-field owner общий label/key terminal-head contract даёт тип для составных банковских ключей; native CSV geometry распознаёт пару «подпись | значение» с исходными координатами. Публичные заголовки ограничены типом документа и конкретной nominal action-конструкцией, а не любым uppercase-текстом. Явные product/series identifiers используют прежнюю business-роль; generic «код + bounded genitive caption» создаёт лишь PHONE_ID: он исключает только baseline weak native PhoneRecognizer, не RF/NER/signed/known, и не внутри quoted company. Новый общий semantic parser не добавлен. MorphAnalyzer переиспользуется от существующего address recognizer. Точный native EmailRecognizer подавляет только coextensive statistical ORG; общая overlap policy и ИП не меняются.

Native NoNN:157 PASS для базового snapshot и6 PASS окончательных PHONE_ID/quoted/known/RF кейсов. Первый тестовый FAIL из-за ошибочного размещения helpers сохранён; legacy exact-key предпосылка заменена новым terminal-head contract с положительным и отрицательными примерами. Эти проверки подтверждают механизм, не служат независимым качественным набором.

Один повтор неизменного v11 (RunId `aba94f7ef69b43f98f07771517f6317a`, tag `v11-seen-fields-7e0e0313`) дал:

| Метрика | Исходный независимый v11 | Seen после доработки |
| --- | ---: | ---: |
| Полностью закрытые значения | 102/106 | 106/106 |
| Реквизиты и контакты | 49/53 | 53/53 |
| ФИО/компании/адреса | 53/53 | 53/53 |
| Лишние буквы/цифры | 63/3863 =1,63086% | 2/3863 =0,0517732% |
| Изменённые отрицательные контроли | 5 | 0 |
| Смешение участников / round-trip | 0 / exact | 0 / exact |

Все44 phone-extra действительно присутствовали до enhancer как native Phone0.4 и исчезли после;17 header-extra возникли от spaCy и исчезли после. Два КПП и БИК теперь создаются SignedFieldRecognizer; существующий BankAccount candidate для refund_account сохраняется. Оба EMAIL→ORG устранены. Оставшиеся2 extra — прежний префикс ИП; type diagnostics105/106, единственное ИП+ФИО→ORG отражает прежнюю representation policy, не новый автоматический gate. Native startup2,627s/RSS482576KiB не выдаются за p95.

Это **SEEN PASS**, исходный независимый FAIL не переписан. Тот же corpus SHA, исправленный verifierе964, 81/81 projected texts, native Flask/Analyzer SM+Slovnet838 и typed Session replay;647 before/after spans. SM tree/Slovnet/Navec проверены отдельным hash-only pin receipt перед окном; унаследованное поле native report `model_manifest_verified_this_run=false` не скрыто и не подменено. Capture/native/replay завершены; собственные units/containers/stages удалены. Работающий API35d не переключён.

После выбора и ограниченной доработки независимый автор, не читавший runtime/прежние корпуса/результаты, заморозил **один** новый final corpus:9 документов/117 значений (62 identity,55 contacts/RF),63 ordinary controls,6 намеренно ошибочных checksum и4 OCR-подмены. SHA256 `23e16fedf2ee07a2e85def275dbcc62788804022ec255de4024c7c8b0b42faa2`. Автор проверил смысл/полноту/координаты офлайн; recognizer/LLM/HTTP не запускал. Первое независимое окно на candidate231, RunId `7d77373d6dc648beb23733ce4b7a6ba4`, завершилось **FAIL**:

| Первый independent FINAL | Факт |
| --- | ---: |
| Полностью закрыты | 114/117 |
| Реквизиты и контакты | 53/55 — порог100% не выполнен |
| ФИО/компании/адреса | 61/62 =98,387% — порог98% выполнен |
| Лишние буквы/цифры | 64/3122 =2,049968% — порог1% не выполнен |
| Изменённые controls / смешение | 0 / 0 |
| Полностью пропущенные субъекты / round-trip | 0 / exact |

Код выполнения0 и44/44 native texts не являются quality PASS. Первая candidate231/source snapshot, corpus, gold, scorerе964 и сырые результаты заморожены; all owned units/containers/stages очищены. Offline-разбор установил конкретные причины без нового inference:

- Два явно подписанных паспортных значения обрываются перед печатным знаком№: SignedField создаёт лишь серию, кандидат на номер отсутствует. Обычный и OCR-вариант ломаются одинаково.
- Единственный ADDRESS miss — окончание адреса «корпус + буква»: native extractor дал части адреса, tail не получил кандидата; enhancer/gateway его не удаляли. Это не делает текущие61/62 ниже согласованных98%.
- 36 лишних символов — наша новая geometry-регрессия: двухколоночная эвристика приняла semicolon-прозу за подписанный паспорт. Это не ошибка vendor NER.
- 18 — самостоятельные ложные PERSON от spaCy/Slovnet. Безопасного общего one-token/noun исключения из этих двух примеров не следует.
- 10 — два ORG, содержащие public email-caption и правильный native Email; более длинный ORG выигрывает overlap. Предыдущий coextensive fix их намеренно не затрагивал. Type diagnostics112/117: три partial и два EMAIL→ORG; нового type-порога не добавлено.

Разметка ошибочной не признана. Следующий кандидат исправляет общие границы печатных числовых значений, введённую нами semicolon-регрессию и только доказанный EMAIL-caption overlap. ADDRESS tail и обычные PERSON-слова не превращаются в новые обязательные улучшения. Любая проверка изменённого кода на этом корпусе будет **seen**, первый independent FAIL не переименовывается. Нового независимого набора автоматически не создаём.

Эти исправления интегрированы отдельным commit `494e65a5`: физические pipe/tab pairs отделены от semicolon-прозы с сохранением прежнего CSV header/data пути; внутренний№ допускается между числовыми/OCR-группами; typed numeric run не обрывается внутри слова. EMAIL-caption определяется прежним sensitive-head owner, а signed/known/company literals сохраняются.161 native NoNN-тест прошёл за20,635s, включая противоположные примеры; source/test bytes совпали с интегрированными. Первый NoNN FAIL сохранён: тест ошибочно использовал другой stock email owner с PSL, а отдельный реальный дефект позволял прочесть начальнуюOCR-«о» слова как число. Исправлены конкретные причины без словаря прозы. NN-повторов нового кандидата на момент записи нет.

Третье фактическое Office-окно `42d0f19d56c946dcb184624b33d02a54` дошло до одного native child и двух настоящих CLI effects (`load_officecli_skill`, `inspect_office_document`), но конечного файла нет: следующий prehook отказал на ключах `officecli_result.data.totalElements` и `elements[].formFields`, определённых какORG0.85. Это реальный fail-closed product gap, а не oracle.4 provider requests,4 полных reconstruction и1 отказ;32 DetectorHTTP200.11 resource samples, WUI/GW/Office peaks798822400/635351040/103120896 B, min host available2201169920 B; OOMKilled=false и memory events0.22 files собраны с SHA exact, owned cleanup подтверждён. Перезапуск при min3,5GiB ранее не начинал QA; согласованный task bound3,25GiB с max2752MiB/floor512MiB прошёл. Ни один этап не объявлен6-op/File PASS.

У native Word1.0.152 нет экспортируемой result JSON Schema: [pinned producer](https://github.com/iOfficeAI/OfficeCLI/blob/ffa8a0afbe2e9686abd636368e3da38c50f22131/src/officecli/Handlers/Word/WordHandler.View.cs#L1035-L1171) создаёт fixed JsonObject positions, а text/sdt/form-field name/value являются документными данными. Existing Office API объявлял inner result какAny. Тонкая адаптация `7c74a5d1` описывает Word/text response у того же HTTP owner плюс existing native execution/result binding; фиксированные ключи выводятся из схемы, неизвестные ключи и human values проверяются. Список двух исключённых слов, общий CamelCase/Latin bypass и отключение ORG отвергнуты. Actor/root, native executor, аргументы, actual File SHA и exact result text SHA связывают роль с конкретным результатом. Existing Chats/history/checkpoint owner восстанавливает её при следующем запросе; новый владелец состояния не добавлен. Физический DOCX/Word main part проверяется до выдачи typed result, значения/дополнительные ключи сохраняются без coercion.

На exact760 producer8 и schema-role byte-bound1 прошли. Первый Office8 FAIL был дефектом fixture module-alias, а не runtime: исправление только patch.dict(sys.modules,c.modules) позволило выполнить assertions; RunId `3ea4070e78f94d26a5c0377942cea3c3` дал8/8 PASS за6,525s. Проверены retained actual inspect result/native extraction mapping, неизвестные keys/values, чужой actor/root, изменение source/result, fresh request/history/Session restoration. Все6 evidence SHA exact, контейнер/PID/stage удалены, managed active/pending0. Root затем нашёл удаление empty union alternative из schema projection: это могло выдать лишнюю роль. Empty anyOf/oneOf теперь сохраняются и дают пересечение всех ветвей; allOf empty нейтрален. На actual issuer/consumer без NN проверены три варианта; source/test diff сохранён отдельно от прежнего8PASS. Projection имеет размер схемы, одинаковый для1/300 элементов. Новая полноценная Office app/CLI/NER/File-приёмка на760/a621 ещё впереди; старые инженерные51/102 не повторялись ради подтверждения себя.

## Seen FINAL после исправления конкретных причин

RunId `ed5666a481114a6689eb2694573c4c8d` наservice494/838 использует тот же corpus23e16fed/gold97215baf/scorere964 и capture SHA первого FINAL. Никакая разметка или отрицательный контроль не менялись.

| Метрика | Первый независимый FINAL на231 | Seen FINAL на494 |
| --- | ---: | ---: |
| Полностью закрыты | 114/117 | 116/117 |
| Реквизиты и контакты | 53/55 | 55/55 |
| ФИО/компании/адреса | 61/62 | 61/62 =98,387% |
| Лишние буквы/цифры | 64/3122 =2,049968% | 18/3122 =0,5765535% |
| Изменённые controls / смешение | 0 / 0 | 0 / 0 |
| Round-trip | exact | exact |

Seen quality gate PASS;23 requests/44 texts/798 before-after spans. Все собственные units/containers/stages завершены и убраны. Прежний independent FAIL остаётся неизменным и не превращается в свежую оценку. Это подтверждение адресных исправлений на уже известном наборе; оно не доказывает независимое качество на новых документах и не закрывает продуктовую приёмку #623.

## Следующая фактическая граница: raw call admission

Research `022cd0513eae41e5bf7dd3d0dc9f1783` прошёл исправленный SSE serializer, но настоящего SearchHTTP не было. `query` был заранее ошибочно найден как ORG0.85 внутри prose описания get_officecli_help. Session проверяла известные оригиналы одинаково в ключах и значениях raw call; поэтому отказала на правильном machine key query. Аргументы не дошли в поток, native search_web получил{} и вернул missing query.13 evidence SHA exact, owned cleanup/managed active0. Это не отказ Search-провайдера.

Адресный `e9af58d8` допускает только declared root key positions actual public native owner после full-schema digest proof. Caller schema, header-only role, чужое имя и изменённая схема доступа не дают; nested/additional keys и все values сохраняют прежние проверки. Protocol descriptor теперь публикуется только после успешного Session raw admission, чтобы отказ не создавал ложную raw-source привязку. Формат encrypted checkpoint не менялся. Native focused10 PASS20,65s на760, RunId `9abaa485e2614b4485c5a16bb456aa07`, cleanup/SHA exact/OOM0; первая3PASS+7setupFAIL сохранена (fixture не установил actual auth accessors, runtime не менялся). Точная Research continuation и applicability completion barrier дополнительно разбираются по фактическим payloads: вызов native function после поздней stream-ошибки нельзя объявлять безопасным лишь потому, что обязательного query не оказалось.

Office `f5579b06b5ef45999f960f2893fefc79` на760/a621/b4 подтвердил typed inspected-result receipt/key roles: один child, пять provider requests, два real CLI effects;32DetectorHTTP200/200570chars. Конечного DOCX/PNG нет. Отказ теперь на **значении** command=set, которое ранее стало ORG0.85 из prose tool description; далее path=/body пересекается с known body. Root-key fix этого не закрывает; общего value bypass не введено.23 evidence SHA exact, token/stage/containers/network убраны, managed active0. Peaks WUI739401728/GW712847360/Office95121408B, min host2196799488B,7samples/OOM0.

Сумма32DetectorHTTP33,7189s, native analyze33,8894s, prehooks35,8346s; observer0,2447s. Точного HTTP timer этот direct harness не сохранил. По логам интервал первого provider request→HTTP completion около44,3s, startup отдельно. Эти35s дополнительной обработки уже выше согласованных15s даже для одного сотрудника; причины/ошибка не разрешают объявить performance PASS. Старый18tool тройной замер не переносится на Office/full UI.

Минимальный producer-кандидат `1f6e558c` описывает уже поддерживаемый Word body find/replace (`command`/`path` const, `props.find/replace` StrictStr) стандартным public `$id`. Прежний arbitrary batch fallback, неизвестные данные и точный JSON сохраняются;3 Pydantic behavior cases PASS. Человеческие find/replace и unknown extras не получают роли. Authoritative native CLI не экспортирует полный batch enum/path schema; типизация всех команд/новый parser не создавались. Consumer proof для structural values ещё не реализован, нового actual Office-прогона после этого нет.

Service494 подготовлен как immutable6-file release3aee20db с отдельным точным rollback к35d/838. API/env/unit/timer в подготовке не переключались; исходные assets сохраняются. Следующий явно ограниченный cutover и20+20/4+4 performance window проверяют изменённый service source, не повторяют прежний35d результат. Local `e2652d46` устраняет лишний response_roles=None в прежнем helper call; единственный старый CI assertion не ослаблен. Required CI399 был FAIL на этом сравнении, Office production artifact/native package/file contracts и detector/lifecycle прошли; новый CI выполняется после публикации связного изменения.

## Дополнение 07.12: разрешённая статика отдельно от данных

По рефайну #623 подготовлен локальный кандидат `05c40804` и исправление только
тестовой очистки `0cc7ce47`, поверх `8ffff991`. Production-защита остаётся OFF;
это исходники расширений и адресные доказательства, не приёмка всего продукта.

Existing native issuer проверяет registry/function identity и исходную схему.
Отдельное разрешение `public_schema` выдаётся только для квалифицированной версии:
stock builtin source `e0902387` образа `a621` либо принятого OfficeCLI 1.0.152
OpenAPI export `d44b8d73` (UTF-8 canonical `5d85f39e`). `name=True` подтверждает
dispatch identity, но не разрешает всю документацию. Изменённый owner artifact
с пересчитанным caller hash нового разрешения не получает.

В существующем signed context передаётся разрешение на `name`, `description`,
`parameters`, `strict`; это ровно четыре поля, покрытые `tool_schema_digest`.
Consumer повторно связывает их с фактическим translator input. Разрешённая
неизменная статика остаётся в контексте модели, не проходит повторный NER и не
пополняет Session. Wrapper/function extras, изменённые и неизвестные схемы,
пользовательский JSON, история, инструкции, аргументы и результаты остаются под
защитой. Generic schema walker больше не пропускает extra-значение лишь по
самопровозглашённому `type=reasoning`; native opaque surfaces сохраняют отдельные
существующие пути. Новый реестр слов, процесс, сервис, БД или core diff не создан.

| Адресная проверка | Результат и границы |
| --- | --- |
| Native issuer → signed claims/auth | 9 PASS: source/version binding, изменение owner artifact и caller copies, отдельное disclosure permission, существующий wire-byte bound на 39 ролях |
| Первый exact760 NoNN, RunId `22086452ad6a4662961232a5345e9185` | 9 прежних history/saved-origin PASS; 7 новых случаев завершились fixture FAIL на ошибочном await синхронного `ContextCache.release`. Первый FAIL и evidence сохранены |
| Адресный повтор только 7 новых случаев, RunId `84c0a1c38484485584f350b79f1284b3` | 7 PASS за17,37 s на LiteLLM1.105.1/Python3.13.16; runtime не менялся, исправлены два вызова очистки. Проверены неизменность статики, отсутствие её в NER/Session, динамические ФИО/компания, query/Set homonyms, JSON decoy, extras/changed/unknown/caller flag |

Оба pytest-окна использовали exact image `760609a0`, network none и fixed detector;
реальных NER/LLM/HTTP-вызовов не было. Собственные контейнеры и staging удалены,
evidence SHA exact, OOM0. Прежние 9 PASS повторно не запускались. Эти проверки не
объявляются новой общей квалификацией opaque state или качеством настоящего NER.

Первый source-owned fixed-detector rehearsal `goal623-full-ui-source-20261207-065135`
сохранён как FAIL: нативный запрос завершился, но устаревший pipeline observer
записал пустой список. Отдельно actual issuer выдал 42 tools / 39 native name roles,
однако `public_schema` получили лишь 25 builtin, а 14 Office — ни одного.
Причина установлена по pinned `get_tool_servers_data`: native loader после
конвертации заменяет загруженные `openapi.info.title/description` метаданными
connection. Прежний whole-loaded-OpenAPI pin поэтому не узнавал принятый raw export.
В exact executed fixture `0d4fb6db` поле `connection.spec` — immutable JSON-строка
с raw SHA `d44b8d73` / canonical `5d85f39e`. Native loader отдельно декодирует её
через `JSONCodec.loads` и меняет parsed DOM, не присваивая `connection.spec`;
общего dict-alias с исходной строкой нет.

Адресное исправление квалифицирует raw `connection.spec` из того же actual native
closure по принятому `5d85f39e`, затем отдельно требует равенство четырёхполевых
digest native-converted/cleaned raw operation, loaded owner и advertised tool.
Display-info не нормализуется и не получает разрешения; изменённая loaded operation
остаётся под NER даже с принятым raw source и пересчитанным caller hash. Изменённый
raw source также не квалифицируется. 11 focused issuer/claims tests прошли без
приложения/NN; consumer и 25 builtin не менялись. Нового app-повтора после этого
исправления на момент записи нет; первый FAIL не переименован.

Сохранённый фактический UI payload содержит 42 tools / 39 native roles. Для новой
репетиции выбран текущий native Office export с 14 контрактами; все 14 отличаются
от старого snapshot. Подтверждены источники и объём, но source-owned переиздание
ролей и полный provider-boundary replay ещё не выполнены. Следующий шаг — короткий
существующий WUI/gateway rehearsal с fixed detector/ответом без effects, затем
полный чат трёх отдельных сотрудников с настоящим HTTPS DetectorClient. Старые
18-tool времена 13,13–13,32 s не подтверждают актуальный 42-tool UI и предел 15 s.
Research, готовый Office-файл, completion admission и прочий остаток #623 остаются
обязательными.

Приватная привязка этого дополнения: `local/goal623-stage1/static-tool-boundary-preparation/candidate.safe.json`;
первое окно — `response-barrier-isolated/goal623-static-boundary-nonn-063910`,
адресный повтор — `response-barrier-isolated/goal623-static-boundary-nonn-r2-064315`.
Receipt повтора SHA256 `de43240efdddfe04eeff9242f3d2a285ca2a3385c4a2b6ee32c4823e098223c5`.

Опорные upstream-источники имеют более узкие границы: [Presidio Structured](https://github.com/data-privacy-stack/presidio/blob/main/docs/structured/index.md) описывает отображение путей полей в PII-типы; штатный [allow_list](https://presidio.dataprivacystack.org/tutorial/13_allow_list/) не подходит как общее исключение слова, когда реальная компания «Set» совпадает с командой. В merged [LiteLLM PR #50301](https://github.com/BerriAI/litellm/pull/50301) сканирование `scan_tool_descriptions_as_text` включается явно и выключено по умолчанию из-за добавленной задержки; это относится к descriptions, не доказывает безопасность неизвестных схем или наличие опции в нашем 1.105.1. Текущая [документация OpenWebUI Filter](https://docs.openwebui.com/features/extensibility/plugin/functions/filter/) описывает обработку каждого вызова и пропуск Filters для Tasks; для нашего пути источником истины остаётся pinned source 0.12.2. Эти сведения поддерживают разделение разрешённой статики и данных, но не заменяют фактическую квалификацию кандидата; обновление зависимостей здесь не выполнялось.

## Продолжение 07.12: полный native маршрут и три сотрудника

Runtime — `68c7532d`, gateway — `760609`, OpenWebUI — `a621`;
выбранный API494/release3aee20db, SMvenv838, один worker.
Свежий read-only snapshot подтвердил прежние source/env/unit/caps/timer;
новых HTTP/inference и повторного API baseline не было.

Native fixedDetector rehearsal `04f8ceaf` прошёл 105 проверок:
42 tools = 25 builtin + 14 Office + 3 custom; 39 public_schema разрешений
выданы actual native owners. Сохранены все 7 исходных сообщений,
genuine warmup/tool history, composite system ровно один раз,
полные Session/source→protected→wire, 4 global inlet IDs,
маскирование динамических ФИО/организации и SQLite readback.
В измеряемом ходе — 4 HTTP / 4248 символов; 70 уникальных фрагментов
утверждённых описаний не ушли в анализатор. Native completion 1,3619 s
и ack 0,0434 s относятся только к fixedDetector.
Первый FAIL501 и отменённый r2 сохранены.

**Уточнение транспортной границы:** в fixture04f/a002 отсутствовал текущий
`supports_native_streaming=False`; upstream запросы фактически шли со
`stream=True`. Это synthetic-native-stream результат. Контекст, SQL, NER и
измерения ниже сохранены, но текущий buffered маршрут они не квалифицируют.

Окно `a002bb54c637450eb8d010d18b701ecd` с настоящим HTTPS Detector
прошло 287 проверок: 3 ordinary Auth/signin/SID/owned roots,
42 tools / 39 public roles у каждого, полный исходный контекст,
история/Session и SQL receipt/output. Внешний provider фиксирован;
платных LLM, retrieval и measurement Tool effects — 0.

| Сотрудник | Native task completion, s |
| --- | --- |
| 1 | 10,101554 |
| 2 | 9,999268 |
| 3 | 9,690164 |

Общий wall — 10,101886 s, start spread — 0,61603 ms,
общий overlap — 9,689549 s. Ack 0,191/0,160/0,153 s учитывается отдельно.
Все три полных plain-text хода укладываются в согласованные 15 s
без времени внешней LLM. Это ограниченный результат, не p95/SLA.
Всего 9 fixed leaves: 6 serial warmup + 3 simultaneous измеряемых.
Настоящий Detector: 30 HTTP / 29343 символа, все 200,
max client HTTP — 5,71777 s. На сотрудника — 10 calls / 9781 символ,
измеряемый ход — 4 calls / 4248 символов.
70 утверждённых фрагментов описаний на сотрудника отсутствуют в actual NER inputs.
17 evidence-файлов имеют точные SHA; собственные контейнеры/network/stage/auth
удалены. API service не менялся.

Приватные пути относительно `local/goal623-stage1/`:
`full-ui-source-rehearsal-r2-preparation/goal623-full-ui-source-r2-20261207-081117/`
и `full-ui-three-final-preparation/`.
Rehearsal report SHA256:
`995ec2aded2f757a6d5c20d776f6a50d1e052c72ba99b43a97b385966247274f`.
3-user outcome:
`861d0382c86ad91f1e8007698999a5a8bb1a0f10da520deb22203e368e1b52f7`.
3-user native report:
`5241885e11c633fbb1850a2646f1abdd9d38c6cca10bd93a639926edac445e54`.

## Продолжение 07.12: текущий buffered Responses → native SSE

У существующего gateway owner адресно считаны фактические mode/id и
`supports_native_streaming=False`; только соответствующие поля Luna дополнены
в прежней fixture. Runtime68c, caller, fixed leaf, полный вход и API494 не
изменялись. Read-only источник:
`catalog-route-current-preparation-v2/gateway-stream-admission.private.json`,
SHA256 `891617081728112a0444e980179b68d23e8d1c8836d5daccfc4f3e8404458782`.

NoNN rehearsal `3ee16f2dd929437082d3ab73256d9fe9` прошёл **105 проверок**.
Во внешнем Responses запросе поле stream отсутствует (effective False), SDK
принимает полный completed JSON; OpenWebUI выдаёт native SSE. Сохранены
42 tools / 39 public roles, полный контекст, динамическое маскирование,
4 actual global inlet IDs, 12 completion events и SQL checkpoint/receipt.
Четыре fixedDetector HTTP / 4248 символов; native completion 2,083331 s.

Один real-NER прогон `c7b8a77189444ae6bd0e0ae8c8e446bb` прошёл **287 проверок**.
Три ordinary Auth/SID/owned-root чата использовали именно этот buffered маршрут,
каждый получил native completion и committed output/receipt.

| Сотрудник | Native task completion, s | Dispatch ack, s |
| --- | --- | --- |
| 1 | 10,659930 | 0,137760 |
| 2 | 11,290398 | 0,184046 |
| 3 | 10,854472 | 0,151380 |

Общий wall **11,290690 s ≤ 15 s**, spread 0,543358 ms,
общий overlap 10,659930 s. Ack не подменяет completion.
42 tools / 39 public roles и 70 исключённых из NER фрагментов описаний на
сотрудника; full-context/Session/dynamic/SQL проверки пройдены.
Всего 30 реальных Detector HTTP / 29343 символа, все200,
max client HTTP 5,804854 s; 9 fixed provider leaves, платных LLM,
retrieval и measurement Tool effects0. Все17 evidence-файлов SHAexact;
собственные containers/network/stage/auth удалены, API не менялся.
После итогового PASS при закрытии pool записан asyncio.CancelledError:
журнал сохранён; native/managed exit0, committed SQL и cleanup подтверждены.
Он не скрыт и не вызвал повтор принятого прогона.

Приватная привязка относительно `local/goal623-stage1/`:

| Артефакт | SHA256 |
| --- | --- |
| `full-ui-buffered-source-preparation/outcome.safe.json` | `4841a7f75565ee550e626e2f2bcaa801e1f64a6862e8ca3864656c7695aea896` |
| NoNN native report | `5852523ab10a940a3df25ab69a61f11e29fd8f99fe14777514826a2ea4099a4c` |
| `full-ui-buffered-three-preparation/outcome.safe.json` | `502b03c62d53b43fd24ee7fe317c1e9c69534d9f71afaf71bea34c09476d8168` |
| Real3 native report | `5aa33c780eb532c9e05f87e09812071a85f78ffb15a1ae4e2c0f5b2a91c99087` |

Это первая ограниченная приёмка текущего plain-text маршрута/задержки через
API/SID, не браузерная приёмка, качество реальной LLM, p95/SLA или весь продукт.
Старые A002/первые FAIL и их raw/evidence остаются неизменными.

## Продолжение 07.12: cache-only Word и схема для Gemini

Локальные source commits Office `5727f8d5`/`c08ccaef` интегрированы в
кандидат как `800e26a4`/`bc53bcde`. Это доработка существующих OfficeAPI,
native issuer и guardrail owners, без нового сервиса, DTO или протокола.

Только точный DOCX raw-set/plain-w:t batch теперь предназначен для существующих
FORMTEXT cached targets. Прежний docx_text owner выводит пути из actual source,
проверяет target до CLI и сохраняемую структуру/метаданные/Word parts после.
Generic raw-set других форм остаётся native, но preview authority не получает.
Issuer дополнительно требует квалифицированный producer, actor/root/File SHA
и masked/approved baseline. Последняя точная fldLock-команда не раскрывает данные;
locked path сохраняет исходные defaults, прежний unlocked path синхронизирует их.

34 адресные локальные проверки прошли за2,08s на фактических ZIP/XML mutations
и changed operation/issuer boundaries. Первый collection FAIL из-за отсутствия
PyJWT в выбранной среде сохранён; повтор использовал существующий dependency env
без установки пакетов. Это не actual CLI/Word/полный portal PASS.

Native schema export `4240d311677a4f208a91611359e93b25` использовал exact b4,
OfficeCLI1.0.152 и source-mounted API. В network-none контейнере с512MiB/1CPU/96PID
не было HTTP listener, document File jobs, NN или моделей. Подтверждены14 tools,
actual DTO/resolved component/native a621 conversion equality. Фактические версии:
Pydantic2.13.5/FastAPI0.142.2; локальная test-среда не выдаётся за этот runtime.
Четыре evidence-файла SHAexact, собственный container/stage удалены, SSH закрыт.

| Native export | SHA256 |
| --- | --- |
| Raw OpenAPI,85483 bytes | `e8a056953588256d5b96cfc1b905e75c3250e316221c39b84516d4499024709f` |
| UTF-8 canonical | `9eaa3e7b4df0ce91da2a146ba38d5d93a85ded8c38312dfecddb29badb28956d` |
| Native14 converted tools | `8d074055912b8bfbde0a69ddf26f707cad7cc5b0f7e17d6bc46183761a4479c6` |
| Native receipt | `ce781a6406136bbc50e2dbd798fc8dbb6aae13b59d62553ec6489fcfa8a59e42` |

Артефакты остаются приватными в
`local/goal623-stage1/office-schema-producer/cached-current-preparation/`.
Новый pin заменяет5d85: source-unit допускает новую14 и отказывает старой/изменённой
версии. Это ещё не actual native issuer/full-catalogue qualification.

На сохранённом catalogue r3 получено22positivePASS/5expecteddenials,26casesUNRUN.
Первый Gemini case сохранил полные protected context/SDK, но его schema comparison
выявил потерю двух const и$id typed Office branch. Pinned Google adapter отбрасывает
эти unsupported поля. Producer теперь сохраняет Literal/const и добавляет
эквивалентный singleton enum — штатную [Field customization Pydantic](https://pydantic.dev/docs/validation/latest/concepts/json_schema/).
Google [поддерживает enum в function schema](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/tools/function-calling).
В новом native export оба const/enum совпадают;13 остальных Office definitions
не изменились. Actual Gemini wire с новой схемой ещё не выполнен.

Сравнение wire использует protected AFTER. Строковый const и singleton enum
нормализуются только как эквивалентные ограничения; конфликтующий enum сохраняется.
$id игнорируется только в полностью раскрытой parameters-схеме без refs/anchors,
а literal defaults не обходятся. Старый Gemini FAIL остаётся FAIL: в старом wire
нет ни const, ни enum. Offline-проекция не объявляется actual provider qualification.

71XML user prompt сохранён только как техническая диагностика. Отдельный ordinary
input содержит41факт и просьбу заполнить договор; способность настоящей модели
применить published guide9c/actual inspect ещё требует проверки. Native File/CLI,
готовый полный договор/рендер и ordinary UI/LLM этим этапом не приняты.

## Каталог v1: фактическая схема Google и оставшиеся Tasks

После native export Office v1 выполнен r4 `9befe8482c0943f289ad24968cf4c707`
на прежних exact 760/a621, guardrail `ee34f0f1`, issuer `9e7a2bf3`,
fixture `1ac6f276`. Это fixed-detector/fixed-provider окно, без настоящей NER
и платной LLM. Пройдены 36 положительных основных/alias сценариев и 12 ожидаемых
отказов native ACL/policy. Все пять доступных Gemini-профилей в обоих режимах
сохранили ограничения `enum:["set"]` и `enum:["/body"]` на фактическом Google
wire. Это устраняет конкретный пробел r3; исходный r3 остаётся FAIL.

В 31 request scopes 434 Office-definition occurrences имели `public_schema=True`
и digest фактической схемы того же native процесса. Шесть scopes штатно не
получают Office tools. Полный контекст сравнивался с protected AFTER и
восстановлением Session, без требования раскрыть исходные чувствительные данные
в provider wire. Межпроцессный порядок массива `required` не нормализуется
в runtime ради счётчиков наблюдателя.

r4 завершился первым отказом readback служебных Tasks: нормализованный message
getter не возвращает произвольное поле `Chat.history.followUps`. Три Socket
результата уже были восстановлены; SQL-проверка этого места ещё не была достигнута.
Run/report SHA256: `f9b7ab0cdb0c9669835a4c2c8e371753e5b33ee8d05de9083aa2c686b89f9b64` /
`abc6da7c57b99fe36c991aa85c810f90d76e8522ed59898ff5909b4a26e8f5ce`.

Отдельный Task6 `5dfcb8f051b547478d849926cb3424f0` проверил первый Deepseek SID
ход и восстановленные результаты трёх Tasks: whole-history followUps, Chat.title,
native Tags, независимый SQLite и Socket совпали; маркеров нет, три проверки
восстановления конкретных значений Session прошли. Затем локальный цикл harness
перезаписал переменную исходного warmup, вызвав `KeyError` до финальных проверок.
Поэтому 37 проверок не объявляются успешным целым кейсом: 0 whole-case PASS,
пять следующих случаев не запускались. Трёхстрочное исправление `e44010c4`
проверено на сохранённых данных, без изменения runtime, запросов или assertions.
Run/report SHA256: `e6568626fa8cc15e7831e6c09c6afc04cfb06427a7f9f4eccdcefece1dfb9469` /
`994a6a1dc549d34442b3b197e25cf5d437cbcc7fdbdb6af4449db03c3292d480`.

Оба окна завершены; каждый набор из девяти evidence-файлов совпал remote/local
SHA256, собственные container/network/stage/auth отсутствуют. Оставшиеся шесть
Tasks не требуют повторения принятых 36+12 основных случаев.

Исправленный Task6 Run `039f832b15514ca999aa545e2d46fae8` завершён успешно:
107 проверок, шесть целых случаев PASS, незавершённых нет. Оба SID-чата
прошли main response и все три Tasks с actual SQL/native getters/Socket,
восстановлением значений и отсутствием маркеров. Два direct-title и два
query-generation случая также прошли. Для Terra подтверждены actual deployment
`06a99…`, `supports_native_streaming=False`, upstream completed Responses и
native stream для вызывающего клиента. Всего 16 fixed leaves с warmup;
57 прочих source/fixture полей и exact760/a621 совпали с r4. Повторения
основных 36+12 случаев не было.

Run/report SHA256: `314eebc88436228322ce1ac6c22b21fe08c1a7d65b5b494c204d66199379b108` /
`e5deeb80c22bf72b79aa05816b1186999df61f74898634ec94b6a2f7fbfcca36`.
Девять evidence SHA совпали; managed exit0, collection error отсутствует,
собственные container/network/stage/auth удалены, SSH закрыт. Сводка сохранена
у прежнего владельца `catalog-route-current-preparation-v2/prepared-catalog-source.safe.json`
(SHA256 `517fe728d3e3d8114f5b61adce588fafa8ded1e505872715472e08b9634948c3`).

В пределах неизменного v1 принимается объединение: 36 положительных основных
сценариев + шесть Tasks + 12 ожидаемых отказов = 54. Два API policy controls
учтены отдельно. Это text-catalogue/Task результат с fixed detector/provider;
он не квалифицирует Office v2/v3, #630, API SSE/1С, изображения, браузер,
настоящую LLM или весь продукт.

## Office: первый настоящий File/CLI и причина остановки

Guide 9c содержит восемь однозначных XPath с опущенным `[1]`. Source-кандидат
`e953164a` поддерживает их у прежнего DOM owner только для существующего
уникального элемента; неоднозначные и посторонние пути отказывают. Guide,
исходный template 48b и 71 техническая команда не переписаны. Шесть новых
адресных проверок прошли. Native export `9df889d9642f4864b744f86b8a216fed`
подтвердил 14 DTO/converted tools на том же b4: raw `96ebbb33`, canonical
`c3c025db`, tools `bc8e68cd`; предыдущий pin9eaa нового допуска не получает.
Это source/schema результат, отдельно от v1 catalogue выше.

Первый настоящий File/CLI Run `cfef65f3b5294c87b7097999aa109382` дошёл до
успешного batch 64, но API остановил результат на сравнении XML. Фактический
OfficeCLI 1.0.152/OpenXML SDK 3.4.1 свернул шесть явных `tblLook` флагов в
равнозначный `val` у четырёх таблиц. Исходный FAIL и оба DOCX сохранены;
result SHA256 `9ffe29e3f4af037274f5ffd9c0784d2b247d26c21f639e84bb40fd75e32c6539`.
Остальные Word parts совпали. В custom properties изменился только штатный
`OfficeCLI.LastModified`. Бизнес-реквизитов в custom properties утверждённого
шаблона нет; их отсутствие сохранено.

Source-кандидат `4de7c580` сравнивает эти два представления у того же XML owner,
только когда все шесть известных флагов согласованы с четырёхзначной hex-маской.
Неизвестные биты/атрибуты сохраняются; противоречие отклоняется до CLI, неполные
представления не получают такого допуска. Основания —
[TableLook SDK3.4.1](https://github.com/dotnet/Open-XML-SDK/blob/v3.4.1/src/DocumentFormat.OpenXml/Schema/Wordprocessing/TableLook.cs)
и [правило чтения Word](https://learn.microsoft.com/en-us/openspecs/office_standards/ms-oi29500/90f075ce-b16d-422a-b1b0-39c9777a594e).
Девять адресных случаев прошли за 1,11 s. Контракт обещает сохранение Word-текста,
оформления, field metadata и Word parts; штатные audit properties OfficeCLI могут
обновляться. Это не обещание побайтной неизменности всего ZIP-пакета.

Первый File run создал только собственные QA File и Chat, оба удалены сHTTP200;
семь evidence SHA совпали, контейнер/stage/auth убраны, SSH закрыт. Production
шаблон/Skill/исходный File не изменялись.

Следующий Run `4dfa0440b2e347c09177c0380ddd1a79` на source `4de7c580` подтвердил
настоящий File/CLI ABI: batch64, batch7 и заключительный fldLock вернули HTTP200,
пройден API postcondition, query проверил все 71 значения и исходные defaults,
скачивание и native attachment readback совпали. Итоговый DOCX сохранён,
115909 bytes, SHA256 `2ae60223bd12383892a7ba1ea7aaaf52557de21d80427cc2d41e3c8e215a92d6`.
Во всех трёх сохранённых версиях изменился только audit `OfficeCLI.LastModified`,
71 исходное значение defaults сохранено; validation вернул ноль ошибок.
Последняя отдельная команда отрисовки `view --grid 2` превысила
30 s, поэтому общий run остаётся FAIL, PNG/визуальная приёмка не достигнуты.
Полный процесс создания файла ради рендера повторять не требуется.
Receipt SHA256 `f1c72de52734298462e4744147672bc705361303653e7b01ff3f759bbe2f5fae`.

Все четыре собственных QA Files и Chat удалены с HTTP200; 19 evidence SHA
совпали, контейнер/stage/auth отсутствуют, SSH закрыт. Это проверка механики
на техническом входе с 71 XML-командой, без настоящей модели, Session restoration
или дочернего чата. Свежий Word/F9, планирование настоящей LLM и обычный запрос
с 41 фактом остаются отдельной приёмкой.

Отдельный readonly render `809157c02dda4e8c97c927c109dcbf15` на том же DOCX
с пределом 90 s завершился успешно. Grid2 PNG `60788c48` обрезал низ страниц3/4
из-за viewport1920, поэтому его одного для визуальной приёмки недостаточно.
Два штатных single-page view в Run `8d9641b46b5246b18dec0875a93f31a1` показали
последние страницы полностью: реквизиты, банки, подписи, приложение, услуга,
количество1, цена/сумма60000 и отсутствие НДС согласованы. Подсказок, наложений
и потери текста нет. Перенос цены внутри ячейки читаем, исходную геометрию
шаблона ради образца не меняли. Вместе с первыми двумя страницами это полная
локальная HTML-визуальная проверка технического образца, не Word/F9 или гарантия
точной Word-пагинации. Connected Word session отсутствовал; COM не запускался.

Single-page PNG SHA256: `64b1027b706562e6cdc882539ea42375d5fdd88c253c780a9139d96a2e5cf1f6`
и `a5909b8a4bbe15e49c3d55e3ece136a1c830d861e8e7c5b1f270c21a002b2c74`.
В render-окнах3+5 evidence SHA совпали; собственные контейнеры/stages удалены,
SSH закрыт. Байты финального DOCX не менялись. Копии для сотрудника сохранены
в `local/goal623-stage1/office-template-file/goal623-complete-contract-technical-sample-20261207.docx`
и PNG рядом; приватные файлы в Git не добавлены.

Окончательный native export `99da260c305d43ada1bf19ca75b52ae4` на source4de
подтвердил14 tools/DTO/resolved component/const+enum на прежнем b4 и конвертере7f1.
Raw `71f577a64e9cad1e0878e2c1848c3efd492f526a71d572ae2b1083d9c6602f81`,
UTF-8 canonical `a5f90273b7ade007173df10d506f8cbf48c160a530a972712b06082b4ff62241`,
native tools `9796909d55e4e78c07315d617d848e46e1f7d4af1fb2ec771d329a4ccc78d737`.
Четыре evidence SHA совпали, контейнер/stage удалены, SSH закрыт.
Три source-unit new/old/altered прошли за1,45s: новая14 допущена, предыдущаяc3
и изменённый raw отказаны. Это не повтор native11/39 UI qualification.
Исходники e953/4de/b3ed интегрированы в общую ветку как5d71/c4a3/12c4;
проверенный File ABI и schema producer не подменяют ещё не выполненный
native parent/child + настоящий NER/Session restoration и ordinary LLM.

## #630: существующий пакет, адресная native-квалификация

Владелец уточнил, что доделка согласованного патча не требует нового апрува.
Принятый первый security cut реализован в существующем provider-response,
без нового пакета/store/БД/tasks retention. Три core-файла: middleware
`2fde282ed365fd0aacd4bf1159f8282377a5435738eb7faa1ba42fadd7153675`,
router `3f9b13e30d36156e232e63b2ac35ea2a5450f70e57c1138472d2dc05912ba6c0`,
main `551ddf470927a5679c3f4367e49e5a1c97474ceacc3821ec68d3b0a7e87b3851`.
Pure tool queue harvest идёт до EOF admission, completed emits/effects — после.
Все наблюдавшиеся tool slots должны иметь реально допущенные аргументы;
OPEN без arguments не получает terminal, корректный `{}` работает.
Main задаёт private actual async UI route; прежний SQL owner сохраняет admitted
partial, без второй записи в main. OFF failure branch не расширялась ради этого.

Первый meaningful native Run `810389ea73794d96a5e65f469d86e7fe` прошёл installer9
и30 history/checkpoint/round2/next-turn/once/None/unsaved checks, затем обнаружил
реальную утечку HTTP при capability отказе до первого yield. Незапущенный lazy
iterator не выполняет finally на aclose. Исправлен владелец: native router
прикрепляет `BackgroundTask(cleanup_response, r)`, а middleware потребляет
тот же callback один раз при ошибке и через ASGI/finally. Shared session не
закрывается. Тест исполняет фактический constructor native router, включая
его реальные globals, и сохраняет raw.closed/connector/reuse assertions.
Стандартный [паттерн streaming BackgroundTask](https://www.python-httpx.org/async/)
применён к существующему native cleanup; чтения первого chunk ради cleanup нет.

Native B `95d4fa45b90f4c2fa1f2c6ff8ba1c622` прошёл installer9,42 native checks
(2setup+40 transport/scope/legacy) и14 completion tests без skip за0,607s для
последней группы. API/portal raw HTTP закрыт, callback ровно один, shared session
жив и пригоден к повторному запросу. Generic optional filters, ошибки, OFF scope
и отказ legacy CI до эффектов прошли. Generic fixture отделён от явного
completion opt-in у того же native Function loader. Предыдущие30 history checks
не повторялись и не прибавляются к числу42 нового кандидата.

Квалификация выполнена в ограниченном временном DockerRun на exact baseline39:
штатный installer/check/apply/check, три фактических SHA, native tests. Это
source overlay в удалённом COW-контейнере, не новый release image и не full UI.
Прежние build-probe FAIL сохранены: BuildKit не вошёл в requested parent;
legacy дошёл только до metadata ARG за20s, неправильный parent этим не доказан.
Дальнейшие build-probe повторы прекращены, source qualification выполнена
прямым штатным контейнером. Release artifact/CI и общий контекст с новым Office
принимаются отдельно; production не менялся.

Native B pins/report/run SHA256:
`b217a1c82148c0ca8ca9d6b9b42fcdb26c8249d978eaa2289d6ae3e188fed9f8` /
`f482271eba9e1e56e75ed3eeaccd9a6e8f8daec3f05518afc5eb6009d81deaf0` /
`deaca8a1848dff1b15075bc33c04f4f5c452291eba396271b7aeda9dd074f66d`.
Все owned containers завершены, SSH закрыт. Пять собственных remote stages
удалены после сохранения178 файлов/4 959 112B с проверенными SHA локально;
baseline images/cache/чужие stages не затронуты. Cleanup receipt
`f58d2450d69a270e05c6b5be3641334f9e6e1842048a548b44f3a1b58b2f6c05`.
Первые FAIL/raw, rollback и некоммиченный SQL progress при DB failure сохраняют
свои прежние границы: native tasks cleanup может потерять uncommitted partial;
committed A остаётся. Новый retention subsystem не добавлен.

## CI309: наблюдавшийся native usage footer и адресное исправление

CI309 на e19 прошёл core backend, installer, Office production artifact и212
gateway lifecycle cases, затем упал в одном существующем HTTP True-chat case:
`Provider data after native response end`. Следующие anonymizer шаги пропущены;
этот CI не является зелёным общим gate.

Один диагностический Run `2a4ca7f006674c2a9c32abff66f5886f` воспроизвёл FAIL
на exact gateway760, без внешних provider/NER. Перед неизменённым gate сохранены
два фактических `ModelResponseStream`: terminal `tool_calls`, затем usage footer
с `choices:[{index:0,delta:{}}]` и numeric `usage.cost=7.5e-6`. В None-preserving
форме delta содержит только null content/role/function_call/tool_calls/audio/
provider_specific_fields; содержательных данных нет. Raw JSONL SHA256
`eb06f65f64bb80280aca47f5ba80420906ce42f736d18cb6d087591a62096e87`.
Диагностика осталась FAIL, девять evidence SHA совпали; stage/container убраны,
SSH закрыт. Native SDK openai2.33 отличается от CI openai2.54; паритет версий
не заявляется, воспроизведена одна и та же ошибка finite-form допуска.

Исправление705d добавляет эту конечную форму в существующие producer/consumer
helpers: пустой choices либо ровно один index0 с null-only delta; известные
token counters и конечный неотрицательный native cost. Unknown keys, payload,
annotations, иной choice/tool, bool/NaN/Inf/negative не получают допуска.
None fields не скрываются сериализацией. Нового parser/state/module нет;
WUI не получает gateway-only зависимости ради общего helper.

Run `0d80884f54e64dadab33649fb816640a` на публичном исправленном guard прошёл
тот же HTTP case за37,83s и шесть paired случаев за0,280s: фактический footer,
старый choices[], Cost после реального signed terminal без второй записи/
terminal и отрицательные формы со sticky refusal. Это время всего pytest/
proxy bootstrap, не NER/API/chat latency. Остальные core/Office/catalogue
серии не повторялись. Десять evidence SHA совпали, peak836829184B без OOM,
stage/container отсутствуют, SSH закрыт. Run receipt SHA256
`c07ab5416b74c715ba6618dc3b38400569332b3ec05c71ba87d2118d02c25492`.
Core pins2fde/3f9b/551 не менялись; текущий guard c1f9/native helper8a85.
Обязательный CI нового опубликованного кандидата остаётся отдельным gate.

## Совместный bb22: первый реальный контекст с текущими Skills

Active CI310 на bb22 SUCCESS, Portal help52 SUCCESS. Совместный NoNN
`a30f92b9d48d4a49b149a787245b683b` применил штатный installer к a621 COW до
импорта приложения; post-apply pins2fde/3f9b/551 подтверждены. В fixture
сохранены полные текущие Function owners и две действующие Skills с native
description/meta/is_active. Опубликованный workflow c3ab/3c00 и repo867
различаются только CRLF/LF, семантической замены Skill не требовалось.

Служебный Deepseek warmup получил 44 tools/41 public roles вместо прежних
40/37: native get_tools добавил grep_skill_files, read_skill_file,
update_skill_files и view_skill. Удалений нет. Число инструментов будущего
измеряемого Luna ещё не наблюдалось; прежние42/39 не являются потолком.

Прогон завершился до измеряемого кейса:17 setup checks,0 measurement cases.
Первый my_budget выполнен и подписанный checkpoint принят; второй provider
round содержит paired assistant/tool в фактическом input. Затем gateway
вернул `Provider data after native response end`, Cost отразил502.
SQL-состояние A после ошибки B не сохранено: наличие A в запросе R2 не доказывает
его долговечность после ошибки. Новая приёмка NoNN/real3 не объявляется.

Managed330 завершился timeout. Адресная уборка затем установила отсутствие
обоих контейнеров, собрала16 evidence SHA и удалила network/stage/auth; SSH
закрыт. Report SHA256 `851b6d53d1386f9a761a17d47d972a5fb27463a3d28e251a3b7b97af56cb407e`,
run receipt `43334871a104e1ce019bd12a131d581be01d1df7971db3a7691a63087bf30344`.
Исходный первый FAIL и timeout сохранены отдельно. Offending SDK chunk не был
flushed до warmup assert. Повторный docker logs после исчезновения контейнеров
затёр terminal-log target; этот пробел не выдан за полный capture. В следующем
private owner исправлены flush в finally, тот же native Chats getter после
ошибки, replace-log-only-on-success и правдивая база native deadline;
POST, проверки и измеряемый run_turn не изменены.

Нижний adapter capture `0d607382ce5845cba397ae1036d7c973` использовал точные
защищённые5 сообщений/44 schemas и тот же native Boundary R2 response.
Без proxy/auth/Cost он получил4 SDK frames; post-end frame3 отвергнут текущим
predicate из-за completion_tokens_details: text_tokens5, reasoning_tokens0,
остальные prediction/audio/image/video поля null. Raw SHA256
`3b8bec83850a973a027929820893640492049858304fe7f530740c3313945b72`.
Его pricing отличается от полного proxy; это локализация класса ошибки,
не полное воспроизведение failed route и не product PASS.10 evidence SHA
совпали, container/stage удалены, SSH закрыт.

Из exact760 без запуска entrypoint получены исходники LiteLLM1.105.1 и
OpenAI CompletionUsage: четыре base completion fields и text/image/video
wrapper fields объявлены Optional[int]; существующие prompt audio/cached
тоже nullable. Следующий fix должен следовать этому конечному native-контракту,
сохраняя запрет неизвестных полей/данных, а не расширять допуск по словам.
Поправка e7bc3931 интегрирована в13b8db13: оба существующих predicate принимают
ровно семь объявленных completion counters и два prompt counters как
отсутствующие, null или неотрицательный точный int. Неизвестные ключи даже
с null, bool, дробные/отрицательные значения и содержательные late frames
остаются запрещены. Нового parser/state/core diff нет.

Изолированный native regression `abed3c49804a4ac6bf5bb96e716d8fb5`
на exact760: lower R2 adapter + шесть paired producer/consumer cases,
7 PASS за7,11s. Четыре SDK frames сохранены, прежний offending frame3 теперь
принят. Это не полный proxy/WebUI и не измерение задержки.10 evidence SHA
совпали, container PID0, container/stage удалены, SSH закрыт; receipt SHA256
`c05bbebcd0f76f0943574c3cb1a1b8757ed207ddec5857e4b0b9cd2b00e13fc5`.
Первый combined FAIL, original capture3b8bec83 и CI309 сохранены.
Обязательный следующий шаг — один combined NoNN на полном текущем контексте;
лишь после его PASS допустим следующий замер с настоящим NER на трёх сотрудниках.

## Совместный 97899: полный текущий контекст без настоящего NER

Run `95577025241242b0a8875e152d0a5f9d`,
`goal623-combined-source-r2-20261207-154128`: завершился с exit0, без timeout.
109 checks, один измеряемый Luna-кейс, три fixed provider leaves — PASS.
Репетиция использовала fixed detector: 4 HTTP /18 275 символов;
1,365233405s не является измерением настоящего NER или выполнением SLA.

Текущий native состав —46 tools (29 builtin,14 Office,3 unknown),43 public
schema roles. Старые42/39 не использованы как потолок. Полные7 human messages,
профиль и native component25 258 байт сохранены до/после Session;
76 разрешённых public prose fragments исключены из повторного NER. Три
неизвестных контракта не получили автоматического доверия. Actual buffered
Responses использует upstream effective stream=False и native SSE к UI.
Все четыре inlet и provider-response фазы наблюдались; strict schema/wire,
полный контекст и независимое SQL-чтение прошли. Stock check/apply/check
подтвердил те же три core pins2fde/3f9b/551.

Root прочитал actual report и receipt: report SHA256
`094d18bca3898e3c6b4490fd4c9554b468dcc94381b88ad3034cf15ecb4035f1`,
run SHA256 `5d8dccc6d53d852c3a2b6ef7177aab0660d4bf22318914d1a54f9d48335eed46`.
17 evidence SHA совпали; owned container/network/stage/auth отсутствуют,
collection errors отсутствуют, SSH закрыт. Generic report.scope содержит
историческую строку real-detector; actual load_scope прямо помечает этот run
как source-only, employees=1. Настоящего NER здесь нет.

[CI311](https://github.com/Kwentin3/corp-openweb-ui/actions/runs/47856521860)
и Portal help53 на97899 — SUCCESS. Следующий отдельный результат — настоящий
NER494/SM838 и три полных native UI-чата с пределом15s.

При сверке полного установленного Usage найден дополнительный source gap:
prompt_tokens_details имеет LiteLLM wrapper поверх двух базовых полей OpenAI.
Текущий predicate его полностью не поддерживает. Это отдельная совместимость
SDK footer, не отмена вышеописанного результата; all-provider acceptance этим
окном не заявлена. Доработка остаётся у прежних predicate owners.

Полный declared Usage исправлен вfd023911, интегрирован в8a672daa: prompt13int,
две finite/nonnegative duration, два typed nested cache objects, server3 и
completion7. Неизвестные extras даже null и содержательные late frames
отвергаются; прежний интерфейс с одним или несколькими присутствующими
неотрицательными точными base int не ужесточён. Cost допускает native null.
Native `1b804d9098c8456d94380f3cc40c9a55`:8 PASS/8,55s без skip, включая
actual pinned Usage constructor с cached_tokens=0 и полным prompt/cache/server
объектом, lowerR2 и прежние6paired. Это не новый WebUI/SLA результат.
Receipt SHA256 `0861868d2b6fe0af298d558454590033a41d93f245953e9c5e63a90b34884d83`;
10 evidence SHA совпали, PID0/noOOM, container/stage удалены, SSH закрыт.
Первый local preflight ef121c остановился до SSH из-за изменившегося общего
source_pins в fixture; remote/native запусков в нём0. Исходныйmanifest сохранён,
адресованная привязка использует immutable exact архив153509; native inputs и
лимиты не менялись. Новый runner/parser/module/state/core diff не добавлены.

## Совместный 97899: три сотрудника с настоящим NER — первый SLA FAIL

Run `64bd5d0a94b64ee283b591aac93f2343`,
`goal623-combined-three-20261207-155717`: managed exit1, не timeout.
292 checks и три полных семантических Workspace-кейса прошли до проверки
времени. Full context/schema/dynamic masking/независимое SQL-чтение — PASS.
Итог SLA — FAIL: wall20,401999230s при пределе15s; сотрудники
19,198291316 /19,818227514 /20,401364961s. Dispatch acknowledgements
0,135604 /0,216524 /0,125169s приведены отдельно и не заменяют полный ход.
Внешние LLM leaves фиксированы; настоящий API494/SM838, selected3aee/d8e8.

Report SHA256 `82b4279fc6666c6d8e46b04f34ec481d512928b92727a845e7a6402473d05ce0`,
run SHA256 `edb15fc35628c19f4d20a595006e321837a0ce79dfc61b0158622cd28ff442d7`.
21 evidence SHA совпали; owned stage/auth/container/network отсутствуют,
collection errors отсутствуют, SSH закрыт. Первый FAIL сохранён, автоматического
повтора нет. Старый11,29s на другом составе/source этот FAIL не отменяет.
Причина дополнительного времени разбирается по уже сохранённым detector inputs
и native timings, без нового inference/profiler, урезания контекста, новых
исключений по словам или смены оборудования.

Retained traces локализуют весь прирост текста:30NN HTTP в обоих runs, но
155 586 text chars сейчас против29 343 вc7b8. Actual artifact-workflow c3ab
включён полностью девять раз (3rounds×3users):13 640 chars в каждой копии плюс
387 chars native wrapper/overview дают весь прирост126 243 chars. Corporate9c
полного content в этих запросах нет. Native component вырос с751 до25 258 байт,
selected profile1062 байт неизменен; json_key525 chars не изменились. Context66
и adHoc1698 дают total budget157350 chars. Sum HTTP68,465176s/max14,066162s
перекрываются по времени и не являются wall/измерением server CPU/queue.
Root прочитал неизменный полный Skill; native assembly/source permission и
разделение его от динамических данных разбираются до следующего NN запуска.

## Body-only source permission: адресная проверка

Source2f2628ea интегрирован после критического разбора прежнего whole-system
ограничения. Неизменный reviewed c3ab body получает собственную source binding
(native Skill ID/current version/content SHA) в существующем actor/root/model
context. Нативный профиль и любое другое окружение остаются NER-данными.
Whole-message SHA и вся проекция Model profile удалены; core не менялся.

Native `c3dcdcfb90cd468bb7da7a5870794c90`:34 PASS за18,20s на exact760,
4 issuer/HMAC/source cases и30 native consumer cases. Изменённый профиль с PII
проверяется положительно: body public, профиль маскируется. Изменённый artifact
с пересчитанным caller hash, чужие/неактивные/stale sources, untrusted slots и
raw/decoded duplicates не получают разрешения. Старые2 tool-result mapping
и9 projection cases не повторялись; их прежние outcomes сохранены отдельно.
6 evidence SHA совпали, container/stage удалены, remaining empty, SSH закрыт.
Run SHA256 `91189028ecb59ec99ce51bbf21fd2f866ada9def570961a9a8c2ff8cf886714d`.
Это native source/Session qualification, не full UI/NER/SLA.

Новый actual UI NoNN готов на тех же полных inputs и обновлённом existing
observer7f8610c1: genuine verified scope/actual role/unique intact body,
NER exclusion и полный контекст проверяются на каждом из трёх calls.
Исходные403070 и958020 сохранены, product PASS из них не выводится.

## Новый независимый итоговый набор: первый результат6ae — FAIL

После фиксации body-only подхода отдельный автор подготовил9 вымышленных
рабочих документов без чтения старого corpus/gold и NER outputs.9 552 символа,
123 ручных gold spans (83 identity/40 labelled requisites and contacts),65
negative spans,14 типов и один sensitive JSON numeric scalar. Accepted e964
validate_gold/projection_preflight прошли локально без inference; авторские
исходники, роли, ограничения, manifest и read-only freeze сохранены отдельно.

Private `final-independent-body-only-20261207/corpus.json` SHA256
`6ae54579ad677c45ce08ff2e44e8098b4a2ee88f1a4610b82823927525b942c6`,
manifest `068a1195483b57df95645896638a9085403d666122995bdb8afddfde2487aef2`.
Первый result уже получен и сохранён как independent FAIL; набор,
gold/scorer/критерии не исправлялись по outputs, новая серия наборов не создавалась.
Native source pin494 подтверждён byte-for-byte к dd0a14ab на момент запуска:
field_context a0bac7a548a2e8ff734a3d4cb5fc912a946da25f19f6e5559801d42f9dd1054b;
старые c85/fdc из prepare231 относятся к коду до causal repair.

Run `b614c09e128944a7addaf8c8775447b1`, source_ref `dd0a14ab`: actual
apply_guardrail JSON projection → native Flask app/test_client SM+Slovnet838 →
exact HTTPX transport replay/typed Session/e964 scorer. Все три phase code0,
cleanup_confirmed=true, native unit inactive/dead/MainPID0, remaining empty.
Exact upload bytes native6/gateway4 совпали с freeze54ec; это source494 и текущий
body-only runtimec295/2f. HTTP network/provider/обычный сотрудник этим окном
не квалифицированы. `model_manifest_verified_this_run=false`: веса в этом окне
заново не хэшировались; fresh weight verification не заявлена.

| Первый independent6ae | Факт | Вердикт |
| --- | --- | --- |
| Labelled contacts/requisites |39/40 (97,5%) | **FAIL**: одно значение карты полностью пропущено |
| Identity |82/83 (98,795%) | PASS |
| Лишнее маскирование ordinary alnum |35/5275 (0,6635%) | PASS |
| Ordinary controls |65/65 без изменений | PASS |
| Exact roundtrip | true | PASS |
| Полностью пропущенные subjects / cross-subject markers |0 /0 | PASS |
| Полностью скрытые значения / совместимый тип |121/123; type mismatches0 | Диагностика, не общий PASS |

Карта в travel-reimbursement не получила ни одного покрывающего marker:
0/16 sensitive characters скрыто. У адреса facilities-ticket закрыты34/37
sensitive characters; остались сокращения «г»/«ул». Это неполное покрытие одного
ADDRESS (11/12 адресов скрыты полностью), а не неверный тип: LOC совместим с gold.
Ни одного полностью пропущенного subject нет; это не отменяет wholly missed
card value и `quality_pass=false`. Raw values здесь не публикуются. NER/scorer/
corpus не исправлялись, rerun не было; первый independent FAIL immutable.
PRODUCT PASS и включение защиты не разрешены.

Source audit `6c9eb319…` локализовал причину: у синтетического PAN Luhn sum77,
77%10=7, поэтому stock CreditCardRecognizer отклоняет его до context; existing
field_context не узнаёт caption «Номер банковской карты». Это product FAIL
требования скрывать100% подписанных, в том числе ошибочных, реквизитов; gold
не объявлен неверным. Минимальная правка existing label grammar добавляет
optional «банковской»; Luhn/free-text/пороги и правила заказов не меняются.
Source a8f8a141 интегрирован в canonical53246b85, API ещё не переключён.
Первый independent FAIL не переименовывается, новый blind corpus loop не нужен;
последующая проверка на этом уже известном наборе будет seen-регрессией.

Native NoOpNlpEngine/AnalyzerEngine/create_registry проверка трёх existing
SourceFieldTest методов прошла: Ran3tests/0,299s/OK, noSKIP. Invalid/valid/OCR
значения под обеими метками защищены; bare/business номера и границы следующего
поля сохранены. SM838 Python, без загрузки моделей или повторной quality оценки.
Первый upload до unittest упал из-за Paramiko xb; исправлен только транспорт
на штатный wx, прежний FAIL сохранён. r2 Run0a8119d38afe4fa89d6ac636c5706b4c
terminal0, shared08finactive/dead/MainPID0/emptyCG; шесть sourceSHA проверены,
ownedstage удалён, SSH закрыт. Receipt d95a70c85caff53c3e43fa48b71f5b4d189df3af2ad73093995d6d564ad155b3.
Это адресная regression, не новый independent PASS и не deployment API.

Existing evidence prefix `quality-native-final-body-20261207-6ae54579-`:

| Artifact | SHA256 |
| --- | --- |
| `first-result-explanation.safe.json` | `c381b3654e49d68162880e5397fc37717240ba560b9b4eee92405fe1abd8aa44` |
| `replay-role-result.json` | `17f69df4740bb04b41f6a7023091339cc776968e2faa6bb309f7e093fc55f102` |
| `evidence.sha256` | `6a60e1f3796d6046a7fb2a2d7c5a0e0a7cd512bec8839d34d77325ec72b818a3` |
| `window-result.safe.json` | `1953c61e7edf73e3fa41e09de7422750ea3307c2cf3f6a1a82bdb9f39bf2eb3e` |

После адресной правки тот же6ae набор прошёл SEEN regression:40/40labelled,
82/83identity, extra0,6635%,65controls unchanged, exact typed restoration.
Первый независимый17f FAIL неизменен; это не новый blind PASS. Source532
позднее выбран в release622159f9; цикл поставки описан ниже. Полные сравнение и hashes — в
[существующем quality report](../2026-12-05/GOAL623_SM_NATIVE_QUALITY_CANDIDATE.md).

## Native schema reuse: функция и полный UI, новый SLA впереди

Perf source `ecd339ce` интегрирован в canonical `4c829834`. Run
`0557ca9d8d3b464baddf12c963ff0e9c` на exact760:6 PASS/2,24s/noSKIP.
Existing native Office converter вызывается28→2, все14 roles идентичны прежнему
owner; distinct owners не объединяются принудительно, mutation/fallback
сохранены. Это native function/source proof без app/SQL/HTTP/NN/token admission;
actual UI NoNN уже прошёл109 checks; новый real3 пока не получен. SLA15,044911204s>15
остаётся FAIL; function proof не заменяет его и не является ускорением чата.

Actual Python3.13.16 / PyJWT2.15.0 / pydantic2.13.4 / LiteLLM1.105.1.
Terminal exit0/Pid0/OOMKilled=false; cgroup oom/oom_kill0, шесть evidence SHAexact,
container/stage отсутствуют, remaining empty, SSH закрыт. Receipt
`response-barrier-isolated/goal623-schema-reuse-ecd339ce/run.safe.json` SHA256
`8bc06a58799cc88ec16c5bcca0c9d712ee62935ea71c472d0e66ec9b22ae6f94`.
Actual saved-UI NoNN delta e3e162a651e64cdc83ad891e9e6460b4 прошёл109 checks:
один measurement actor/три fixed-provider leaves, realNN0/paid0. Caller7316,
leaf7f861, fixture8e733, ROartifact8676, driver296e сохранены; полный профиль,
семь сообщений, native Skills, Office14/46tools43roles и SQLite assertions
остались в проверке. Stock check/apply/check3 corefiles выполнен до appimport.
19SHAexact, ownedstage/auth/containers/network отсутствуют, SSH закрыт.
RunSHA 0fd0f68a4bb249ed5c9181f5217c2cf18e5aa608a76fd148cb3ef7d55eeb2517;
reportSHA c1e4463a2749c5acdc0af8f4c075a812357a564f0af91d5cecda0b5d676b1a4f.
NoNN timing не заменяет real-NER SLA. Один real3 delta frozen aea25e62 на
последнем capture-fixed caller403ad/source80ec/leaf7a28/fixture41d/APIbindingd8e8,
без изменения observer/14 after-measure warmup contracts. Root разрешил одно
bounded окно после terminal card/RO; API3aee остаётся прежним во время измерения.

Один real3 на оптимизации состоялся: Run4c65c3efbc394e9ca36e1254dcd85d9a,
source HEADd11a3a2e (docs-only descendant runtimeecd/4c), API3aee/SM838/d8
проверен свежим preflight. Все три semantic cases PASS/292checks, native
context/Session/checkpoint/SQL capture сохранён. **Новый SLA FAIL18,169459814s**:
actors17,063312734/18,169459644/17,357823701,9fixedLLM/paid0. Это не timeout и
не product PASS. Оптимизация преобразований не обеспечила15s; новый круг
нагрузочных повторов не запускается. Анализируются existingrawtimings и
существующие nativeAPIresource facts без нагрузки/настройкиworker.
ReportSHA f8ec5dacafbaccb0bd43e234c316f7a351cf0ec7e94f46c1ad3ab07fa509dc13,
runSHA f5a80b77e0ca5e38fbecb08250387fe643cf19c7b9678166289b07cb2800d538.
21SHAexact, ownedstage/auth/containers/network отсутствуют, SSH закрыт,
managed terminalexit1. Старые15,044911204FAIL/13,189/12,487 неизменны.

Production privacy OFF, полный GOAL и продуктовая приёмка открыты.

### 2026-12-08: ограниченный native TTIN/TTOU trial

Read-only snapshot подтвердил выбранный API3aee/SM838: один Gunicorn sync
worker, threads1, native MemoryMax4GiB/CPUQuota200%/Tasks96; MemoryCurrent
500535296 B и MemoryPeak509194240 B. Источник уже использует штатный
`BatchAnalyzerEngine.analyze_iterator(batch_size=1, n_process=1)`. Access log
направлен в `/dev/null`, журнал не дал request-duration/queue данных.
Это подтверждает предел одного одновременного sync request, но не доказывает
серверную CPU/queue причину прежнего client HTTP времени. Для 18.169 s run
union 12 measurement HTTP spans составил 12.297656773 s против 9.456264370 s
в прежнем 15.0449 s run; spans включают клиентскую диагностику и перекрываются
с native/observer time, поэтому их нельзя складывать или вычитать из SLA.

По отдельному root grant выполнен **один** временный TTIN1→2 trial в той же
службе, затем TTOU2→1. Same296e owner получил только архивируемую in-memory
lifecycle-адаптацию; runtime ECD/4c, actual HEADd11, caller403ad/leaf7a28/
fixture41d/issuer8b5, full46 tools/43 public roles, семь сообщений, profile,
Skills, observer writes и fixed-provider leaves сохранены. Stock installer
применил все три core-файла до app import. Проверка готовности была сервисной:
два стабильных native child PID и `/health`200 с обычной CA; individual-worker
health не заявляется, штатные warmups до measurement остались прежними.

Run `c147caeaddfa4b39beffb2279c744bf4` завершился exit0: **299 PASS**,
три actor cases PASS, strict full-turn wall **10.334188145 s ≤15 s**;
per-actor completion 10.334187595173717 / 9.64671208197251 /
9.840284316800535 s. Девять fixed LLM leaves, paid0, 30 analyzer HTTP200;
32826 text +66 context +834 adHoc =33726 chars. Full-context/SQLite и все
штатные after-measurement warmup assertions прошли. Это ограниченная
проверка с fixed LLM, без browser UX или общей product/quality приёмки.

API cgroup после нагрузки: MemoryCurrent947830784 B, peak954863616 B
при прежнем лимите4GiB; оба workers имели по одному потоку, Swap0, OOM/max
events0. CPUUsageNSec до TTIN115024527000, после workload130381818000:
дельта15.357291 CPU-s включает запуск worker и warmups, это не CPU одного
measurement request. После TTOU подтверждён один worker; master/invocation и unit538/env0a/source3aee/SM838 неизменны.
MemoryCurrent после restore460709888 B; один worker подтверждён, постоянное
включение двух workers не выполнялось. 21 local/remote evidence SHA совпали,
owned stage/auth/containers/network отсутствуют, SSH закрыт; managed Run
terminal0/cleanup confirmed/active processes0, свежий active[]/pending0.

Первый локальный dispatch `153dc64d91b34989abb7459f477c6a2c` вернул exit0
до входа в owner из-за Windows `os.execv`. Он сохранён отдельно как native
UNRUN: managed cleanup подтверждён; адресный API read установил worker1 и
отсутствие exact-prefix portal stage/containers/network. Root разрешил один
исправленный synchronous `subprocess.run` dispatch, давший результат выше.
Других trial/retry не выполнялось. Выбранный source3aee и прежние FAIL/raw
сохранены; следующий deployment/scaling выбор принадлежит root.


## Постоянный API: source622 и два native workers — 08.12.2026

Существующий оператор выполнил source-only cutover на immutable release
`622159f96f30a9c7` (manifest
`622159f96f30a9c7f842709af6920ce041d9dc2bf7d061973696b50eb3b0c66c`).
Он включает адресную card-label правку532/field3ffe; venvSM838, env0a297430
и unit538 при этой операции сохранены. Через настоящий gateway выполнены
обычная CA-проверка HTTPS, семь подписанных/отрицательных случаев, bad-token401
и invalid-origin400; затем настоящий rollback к3aee, известные INN/email
проверки, повторный выбор622 и восстановление health timer. Все семь managed
этапов завершились0, собственные stages убраны, SSH закрыт. Это проверка
поставки/возврата, не повторная независимая оценка качества.

Затем штатный systemd unit обновлён до двух Gunicorn sync workers по одному
потоку, без смены приложения, env, модели или прежних лимитов4GiB/2CPU/96tasks.
Unit SHA256 —
`681ac7b2b8d8bacc79356725591a12c933b3978470b3279ed9193ec8a0728a7b`.
После restart подтверждены два стабильных workers, NRestarts0, отсутствие OOM,
обычный HTTPS batch из gateway и восстановленный health timer. Managed
`1c458301b73c4f6eabad0ab911bdb557` завершился0 с cleanup; новый API binding
`4ca5f80075f4f5ea90f7d1c2ca02c2102919e658a3bd7c007803f158bef07f4f`
не заменяет исторический d8e8 задним числом.

Новые root-only rollback assets source622 и unit681 сохранены отдельно от
старого pre3aee rollback. Для полного возврата сначала восстанавливается
unit538/один worker, затем прежний source3aee: source-rollback сверяет unit538.
Outcome source-cycle:
`62cabb5df603ebc2e02dd3610e16abf006a8bfec3e750ad50fa8ee91453bc16d`;
deployment readiness:
`fe1e49b8a9e0e201f68745ca579eba807647a5368bffb256c222688e447a436e`.

Первый финальный full3 на этой постоянной конфигурации,
`52496805e3074088b961738e2ad6a40a`, остановился по15s SSH timeout при запуске
gateway. По native events контейнер был created→destroy без start; причина
задержки Docker или SSH не установлена. WebUI, модельные запросы и измерение
не стартовали: **UNRUN, результата SLA нет**. Выявлен конкретный пробел finally:
владение контейнером регистрировалось после неопределённого launch. В прежнем
owner исправляется учёт intent до вызова и точная проверка name/image/labels
при уборке; только launch ограничивается native40s+kill2/SSH45s. Правила,
контекст и измерение не меняются. Exact container/network/client/stage/auth
отсутствуют, SSH закрыт, managed active/pending пусты; cleanup receipt
`3bff0286e1f14107a809a5f00c6651682cb5cdbf2756ebcb72a7264735562de2`.
Один адресный повтор завершён ниже. Постоянный API не является временным
ресурсом этих прогонов. Production privacy OFF.

## Финальный full3 постоянной конфигурации — 08.12.2026

Run `1c8e3640a9ee46aebcadae0c489be8ef` на выбранном source622/SM838,
unit681/permanent2/binding4ca5 прошёл **299 checks / все три actor cases**.
Strict full-turn wall — **10,639684088 s ≤15 s**, без вычитаний и округления
результата к порогу. Это один полный тройной замер без времени внешней LLM,
не оценка p95 и не общая гарантия задержки.

У каждого сотрудника сохранены все семь сообщений, профиль и Skills,
46tools/43publicroles; все девять body/source/Session/context/wire проверок,
currentSQL и три native after-measure warmup readback прошли. Внешних платных
вызовов0, fixed provider leaves9, настоящий DetectorHTTP30/200,
33726символов. API не останавливался, не получал TTIN/TTOU и не менял конфигурацию:
это результат установленного unit2, отдельно от прежнего временного trial.

Managed terminal0/cleanup confirmed; все21local/remote evidenceSHA совпали.
Собственные stage/auth/containers/network отсутствуют, SSH закрыт,
active/pending пусты. Первый524UNRUN и старые15,0449/18,169FAIL сохранены.
После этого ресурс передан одному technical Office parent-child окну;
новые latency повторения не запускаются.

| Artifact | SHA256 |
| --- | --- |
| `webui/saved-chat-receipt.safe.json` | `d39d43176715f94f561612133f6f5c5aa70516dedab822222d8a47b402677391` |
| `run.safe.json` | `cb4e064143c7881d52960f63aac865774bc99c873b31cc5bd23bf38cbcffc2ea` |

Native chat/SQL и критерий15s в этой границе приняты. Полезность настоящей
модели, browser UX, Office/Research и весь продукт этим не приняты.

## Текущий API: последовательные40 и аппаратный бюджет — 08.12.2026

На source622/SM838/env0a/unit681/permanent2 повторён изменившийся service path
через прежние native owners и те же входы/scoring, без восьми parallel
diagnostic calls.20×5047 и20×24806символов,597060всего, concurrency1;
все40HTTP200, shape valid, errors0. Nearest-rank19/20 p95:

| Размер запроса | p95, s | Предел, s |
| --- | ---: | ---: |
| 5047символов | 1,7138694636523724 | 2 |
| 24806символов | 6,451990184839815 | 10 |

Окно probe159,039207315s; без warmup discard, вычитаний, parallel запросов
или подстройки сервиса. Старые3aee/unit538 показатели сохранены как отдельная
история. Текущий master/invocation и оба worker до/после неизменны, NRestarts0,
native4GiB/2CPU/96tasks и один поток на worker сохранены. После именно этого
40-request окна MemoryCurrent876281856B, peak993910784B, все memory events0.
Это наблюдённый бюджет данной нагрузки, не доказанный минимальный размер VPS.

Собственный client unit inactive/dead/not-found/MainPID0, контейнер
Exit0/PID0/OOMfalse затем удалён, cgroup пуст, stage/auth отсутствуют,
SSH закрыт. Run8c1368809ddc4d458744b9b981fd5fcd terminal0/cleanupconfirmed,
active/pending пусты. Постоянный API не останавливался и не менялся.

Raw40samples/TLS/statuses:
`permanent-sm-api-622159f96f30a9c7-sequential40-latency-result.safe.json`, SHA256
`8634de8c7df150ad105cc063ba7a44941e02f5efe34b3a15b413771e1dda6900`;
run receipt
`202fe552cf9f1ffb5bd76f14b7d79910b37f35f95033acb451b70251efc6699f`.

## Research: технический маршрут по сохранённым данным — 08.12.2026

Runb3233622 сохраняет exit1: существующая проверка требовала профиль ровно
один раз. Pinned native source после Fetch добавляет system рядом с developer;
полный профиль636chars и composite15415chars находятся1/1/2 раза на трёх
вызовах одинаково до анонимизации и после Session reconstruction. Это native
assembly, новый core diff не добавлен. На третьем запросе два body не получают
исключение и проходят NER.

Фактически Search1/Fetch1 вернули200 по настоящим подписанным query/URL,
provider3/fixed/paid0;17NERHTTP/48728chars. Все семь исходных сообщений по ролям
и порядку, tools и полные источники сохранены. Native Chats readback содержит
done=true, восстановленный ответ с правильными materials/size/storage и точным
finalURL, без error; usage/три receipts/checkpoint присутствуют.

Те же tail expressions на retained данных дали10PASS; отдельный postrun verdict
`c86237b8a86ac426a1cfad3b20f2c34fa567b3cd8b8e8815160f1db05a75d1bc`.
Оригинальный exit1 не переименован. Дополнительный rawSQL SELECT был после
неверного profile assertion и не исполнился: row не сохранён. Native ORM
readback вместе с genuineAuth/ownedroot/signedactor подтверждает этот bounded
технический маршрут; второй способ чтения той же БД не является отдельным
продуктовым требованием. Новый Search/Fetch ради него не запускается.
Полная изоляция, реальная LLM и пользовательская полезность остаются открыты.

Первыйd7(import threading) и cd0d(делимитер «Показать», ставший LOC) сохранены;
правки затронули только QA caller/leaf, без NER word exemptions. Вся страница
остаётся в контексте. Последний cleanup:23SHAexact, stage/auth/containers/network
absent, SSHclosed; receipt
`939bfbad58269a0b1b7a05596f08f72d0845c2539ab65569caf765c280666e69`.

## Office: полный NER parent-child ещё не принят — 08.12.2026

Новый финальный DOCX пока не получен. Сохранены отказы существующего QA:
f78 без RO body mount и со слишком строгим сравнением JSON whitespace;
6320 с ожиданием исходного raw-set в защищённом user JSON;21e с потерей двух
native response mode/completion полей в observer. Runtime корректно сохранял
защиту; ни слова-исключения, ни новый core patch для этих причин не добавлены.
Parent видит native overview, worker получает полный Guide: текущая QA-фаза
передаёт неизменную protected задачу и выбирает документированную операцию из
настоящего native Toolspec. Actual native response поля передаются без вывода
из запрошенного stream.

Следующий f662 начал поток вызова run_sub_agent из fixed leaf, но остановлен
старым bounded Socket capture до завершения потока: providerrequest1,
served_calls=[],child0,Office0. Сработал предел128events:1chat:active и127
response:completion, всего71638B;512KiB лимит не достигнут. Повторялись пустые
response.function_call_arguments.delta с узким typed набором полей; private
carriers в них не обнаружены. Исправляется только диагностический учёт таких
пустых progress frames, содержательные/неизвестные сохраняют прежние пределы.
Завершение response hook и отсутствие child/CLI не объявляются приёмкой.
Последние22SHAexact, собственные1File/1Chat DELETE200,
containers/network/stage/auth absent, SSHclosed, managedcleanupconfirmed.
Прежний принятый technical DOCX2ae и его локальный осмотр не подменяют этот шаг.

Во временном stand WUI1152+GW896+Office512=2560MiB, прежний hostreserve576MiB
даёт guard3136MiB. Source/context/profile/Skills/71values неизменны;
NN128/1Mchars, raw16MiB/aggregate64MiB, CLI15×90s, local720s с cleanupreserve.
Пересчёт caps последовал за настоящим preflight3260<3328MiB; API/prod не менялись.
Ordinary41 с реальной моделью и конечный локальный render остаются обязательными.

## Актуальный каталог: RO route facts и кандидат матрицы — 08.12.2026

У обычного сотрудника native auth/models вернули200 и13 доступных моделей
с ожидаемыми правами. Все пять включённых OpenAI connections направлены в
общий gateway; десять base и два Workspace маршрута ведут к Terra, тринадцатый
native employee_budget_service Pipe вызывает generate_chat_completion к Luna.
Исходный production Pipe сохранён отдельно от кандидата с privacy/receipt
доработками. Число16 у admin относится к сохранённому snapshot, а не новому
admin models read. Public DTO штатно скрывает params: отсутствие этих полей
в employee response не доказывает удаления полного профиля.

Кандидат существующего test_saved_chat_receipt использует те же полные семь
сообщений через native Chats ancestry, профиль и Skills. API policy читается
у native Config; два прежних JSON и два новых stream403 контроля показывают
запрет ordinary API key, не функциональную поддержку unsaved API. Путь genuine
JWT saved/noSID и ещё не принятый внешний1С cycle различаются явно.
План54cases/52fixedleaves плюс четыре отдельные API policy controls достиг
47checks в первом ba9, затем отказал на старом CATALOG_TAIL_623, который новый
семисообщенный source не создаёт. Native warmup user/assistant, все семь новых
сообщений, tool outputs и actual wire==Session-after сохранены; контекст не потерян.
Public QA05c2 требует TAIL только в legacy режиме и передаёт два native completion
поля в четырёх существующих interceptors без mode inference. Остальные проверки
не ослаблены. Адресный03fa подтвердил36positive PASS и12expected native denials,
1046checks/full7/context/actualwire/tooloutputs/nativeSQL.40fixed calls включают
четыре warmup. Оригинальный exit1 сохранён: шесть Tasks не стартовали из-за
KeyError при чтении enable flags из неполного frozen config snapshot.

QA55f28 читает эффективные flags через тот же native Config.get_many с DEFAULTS,
что native tasks router, без выдуманных значений или policy writes. Изменение
находится после принятой48-case ветки; её code prefix, runtime, fixture и provider
не менялись. Через существующий --catalog-cases tasks запущен только хвост.
Runa901984c прошёл **все6Tasks/134checks**,16fixed calls включая4warmup:
два nativeSID background сценария с title/tags/followup, два direct title и
два query Tasks. Все пять effective flags фактически true, результаты
разобраны/восстановлены/сохранены/опубликованы штатным путём.

Составная квалификация54cases=36positive+12nativeDENIAL+6Tasks; это не один
переименованный successful run. Исходные ba9/03fa остаются FAIL,1046/134checks
не суммируются в новый уникальный счётчик. Два окна сделали56fixed calls,
включая восемь bootstrap warmups. Четыре native-key403 policy cases учитываются
отдельно и не являются функциональной приёмкой unsaved API.

| Artifact | SHA256 |
| --- | --- |
| 03fa report | `f83b9fd4033beba1c077e5a66977abf91b3de17faf5fa68d672f71f762e53c9b` |
| a901 report | `832c1507922c7773e4b12ab9e4c528b09723b457d50aace0de7aaa3f66f628f2` |
| a901 run/cleanup | `ac20ad0c837933c190e8b2ea5320281e9d6458295d80696a52280eb05114c198` |
| Composed bounded outcome | `26c157993f5b0d70919abdc826f489665fc0e160ca03a9828a79ed6d06cdd9e2` |

Оба окна собрали по12SHAexact, удалили свои stage/auth/containers/network,
закрыли listener/tasks/native key/SSH; managedcleanup подтверждён. NoNN использует
локальный detector/fixed provider; targetSSH/actualAPI622/realNN/retrieval/paid0.
Это bounded модельный маршрут и Tasks, не browser/realLLM/product PASS.

## Что остаётся непроверенным

Два workers подтвердили15s на временном native3 trial10,334188145s с прежним3aee,
затем на постоянном622/label3ffe/unit681 дали10,639684088s с полным контекстом.
Старые15,0449/18,169FAIL сохранены. API2/10s также пройдены на текущем622/unit681
в40sequential окне выше; весь оставшийся пользовательский охват сохраняется.
Браузер обычного сотрудника, реальные LLM/Research, безопасные Tool/error/EOF
эффекты, Office-файлы, оставшиеся мультимодальные/API пути и весь продукт ещё
не приняты. Text-catalogue/Tasks v1 принят только в описанных выше границах.

Ограниченная доработка прошла seen-регрессию, но новый независимый итогFAIL. Причинные исправления не подменяют независимую приёмку. История, Research/Office/дочерние/API, полный каталог, изоляция, восстановление, выпуск и пользовательская приёмка остаются обязательными по #623. Инженерная готовность срезов не заменяет PRODUCT PASS.

## Приватная привязка результатов

07.12, source-кандидат после current combined real3: 292 семантические проверки
для трёх сотрудников прошли, wall 20,402 s нарушил порог 15 s; прежний current
NoNN дал 109 PASS. Эти результаты не переписываются. Из 126243 дополнительных
NER text chars относительно исторического c7b8 ровно 9×13640 относятся к полному
`artifact-workflow` body c3ab, ещё 9×387 — wrapper/overview. Root отдельно
разрешил раскрытие именно проверенного generic body. Новый issuer сверяет
native Skills read ACL/active/current version/snapshot, existing signed context
связывает reviewed body с native Skill snapshot; guard требует единственный
eligible instruction slot без raw/decoded копий и исключает только body
из NER/Session. Полный workflow и model input сохраняются; wrapper/metadata,
profile/history/dynamic values остаются NER. Gateway получает существующий
canonical Skill artifact через объявленный RO bind, без копии текста в коде.
Changed body даже с caller rehash, stale/foreign/duplicate/untrusted position
не дают разрешения. Native rendering профиля/advisory остаётся штатным;
изменение окружения не освобождает его от NER. Whole API не квалифицирован.
Предыдущая whole-field версия, exact760/network-none: 32 адресных проверки
прошли за 28,06 s — три
source/ACL/version/HMAC unit cases, 27 native CC/Responses/instructions
extractor/Session cases и два прежних tool-result mapping cases. Мутации
реального canonical body/artifact с caller rehash, чужие роли и дубликаты
не получили исключения; динамические значения восстановились через Session.
Run `b01e8148b45e4a019718adc845e19ce8`, шесть evidence SHAexact, owned
container/stage удалены. Это не native UI/DB ACL интеграция: полный UI NoNN
с положительным claim на всех трёх fixed-provider листьях и новый real3
ещё предстоят по отдельному допуску.
Production privacy OFF, весь продукт не принят.

Первый actual UI NoNN `4030702e6c4f4ae89a02dc24882e6d1a` остановился в первом
warmup: 17 setup checks, ноль provider/measured leaves. Новая private capture
ошибочно создавала context_observation только для real_detector; оба режима
теперь читают настоящую verified scope. Retained input выявил ещё безопасный
NER fallback: issuer wholeSHA4bb1 покрывал 14778 chars до профиля, current native
router3f9b добавил профиль636 chars+LF и отправил15415 chars/hash6fe70. Bodyc3ab
и полный context сохранились, body всё ещё был в NER. Это не PASS исключения.
15 evidence SHAexact, owned stage/auth/containers/network удалены, SSH закрыт.
Адресный source-кандидат делегирует финальную whole-field проекцию тому же
native Models/apply_system_prompt_to_body на копии messages с actual
metadata/user/bypass. Actual model input не переписывается, drift/exception
сохраняет NER; consumer не нормализует текст. Unit-проверка проекции и новый
actual UI NoNN ещё предстоят; исходный403070 и прежние результаты сохранены.

Проекция прошла адресные source/native9, но второй UI NoNN958020 выявил её
ошибочную предпосылку на R2: первый round bodypublic/intact/absentNER/context
положителен; R2 bound hash0cfd соответствовал двойному profile, actual hash6fe
содержал один. Native tool loop устанавливает upcoming bypass=True после
request Filters. 17 setup checks, один provider leaf, ноль measured;19SHAexact
cleanup завершён. Native Chats after-error readback сохранил my_budget call
и результат, exactarguments/callID/singleinput_text совпали с R2 BEFORE.
Это не independentSQL assertion и не полный NoNN PASS.

Root снял whole-system SHA и проекцию как избыточные технические предпосылки:
разрешён только точный c3ab body. Existing actor/root/model signed context
содержит native Skill ID/current version/bodySHA; consumer проверяет RO pin,
один native eligible system/developer/instructions slot и отсутствие любых
raw/decoded копий. Изменённый профиль с PII остаётся NER, body остаётся public;
новый core, нормализация и угадывание bypass не нужны. Изменённый body даже с
caller rehash, foreign/stale source, чужие роли и дубликаты остаются NER.
Body-only exact760 qualification:34 PASS/18,20s, четыре issuer/HMAC/source cases
и30 native consumer cases, включая изменённый PII profile, foreign/duplicate
slots и изменённый artifact с пересчитанным caller hash. Run c3dcdcfb terminal0,
шесть evidence SHAexact, owned container/stage удалены.

Полный current UI NoNN e4a048:109 PASS/3fixed leaves/realNN0. Все три genuine
body claims (CCsystem дважды и Responsesdeveloper) сохранили c3ab body вне NER
и полный before↔Session↔protected-wire context. Cold44/41 и Luna46/43, семь
human messages, native component25258B, profile1062B, schema/SQL/Auth/SID
сохранились. На measured leaf fakeNER4HTTP/4635chars вместо18275.
Это source proof, не реальный SLA.19SHAexact/stage-auth/container-network absent.
Report938f41dd2fafcc877621fc5d59ae5acc84ac6aa537c45e194c9e90f8cccabeb4,
run d9930fcd1c605a2a84df72033e02e64e67496d19fd878477e9e780fa391c0de7.

Один real3 Run4516ff395f144f19b133f77c3bb188e3: три semantic cases PASS,
293 checks; все девять native calls подтвердили public body3fields/current
version/unique eligible slot/intact/absentNER/fullcontext. Whole HTTP→native
completion wall13,189445722s≤15; actors13,18888/12,67492/12,94720s. Genuine
Auth/SID/owned roots, full46/43 context/schema/Session и measured SQL сохранены;
API494/3aee/SM838/bindingd8e8, fixed provider9leaves/paid0.30NN HTTP завершены:
32826text+66context+834adHoc=33726chars в128HTTP/512000 hard cap. Ровно9×13640
reviewed body chars исключены относительно прежних155586textchars; wrapper,
profile/history/dynamic data не освобождены. Sum HTTP24,8428s/max5,9526s
перекрываются и не являются wall.21SHAexact/stage-auth/container-network absent.

Исходный real3 exit1 НЕ переписан: после положительного SLA сработал старый
literal42 в private summary, хотя все три wire/filter/native-prepared counts
равны46. Единственный constraint заменён равенством actual native prepared/wire,
без46literal и без изменения requests/runtime. На immutable evidence это
comparison, source schema hashes(set1) и9provider leaves положительны.
Один факт неизвестен: warmup native Chats getter ПОСЛЕ measured turns для
сравнения content/output/meta/usage/parentId/done сbaseline. Этот tail-loop
после упавшего macro не выполнился; сохранён только baseline, COW DB удалена
штатно. All-tail/whole-run PASS не присвоен, нового NN не было. Report
31a352acb27766c0b5a74e1182380d423dae58c320bd50d56873366f0487d6fc,
run c9a4f33487f61c748a52e32fcd66bfd2945353d461c321026ecd16c802dff754.
Private artifacts: `full-ui-buffered-three-preparation/current-combined-preparation/`.
Production privacy OFF; браузер, качество realLLM и весь продукт не приняты.

Адресный final8192 сохранил три semantic PASS и all9body/context; native timing
из retained timestamps12,487294334s,30HTTP/33726chars. Его early writer
пытался сериализовать весь live report с Python function; final report projection
не сохранял новый key. Capture FAIL/report4453cd55/run547e15e6 сохранён,
after-measure rows из этого run не восстановлены догадкой. Две точки исправлены
в existing caller: ранний writer сохраняет только actual native rows, тот же key
проходит существующую final projection. Old TypeError воспроизведён offline;
actual writer/projection AST на retained baseline row shapes прошли точный JSON
roundtrip. Это serialization test, не подмена after-measure evidence.

Разрешённый addressed40aacb22119c4278bb64dfa05b37e59d выполнил ту же current
real3 нагрузку/runtime2f: три semantic cases PASS,292 checks, all9 genuine
body/current version/unique eligible slot/intact/absentNER/fullcontext и measured
SQL положительны. SAME3native Chats getters теперь выполнены сразу после
measurement и реальные rows сохранены до aggregate assertions. Но whole-turn
15,044911204s>15; actors13,689415/15,044456/13,887846s. Это SLA FAIL, его нельзя
округлить до PASS.30NNHTTP/32826text+66context+834adHoc=33726chars,9fixedLLM
leaves/paid0,API494/3aee/SM838/d8e8 неизменны.21SHAexact, owned stage/auth/
containers/network отсутствуют, SSH закрыт. Новых inference после этого нет.

В отдельном postrun verdict выполнены ТОЧНО существующие tail comparisons на
immutable captured evidence: wire/filter/native-prepared counts46/46/46 для
каждого actor, schema hashes set1, total provider9 и equality
content/output/meta/usage/parentId/done для всех трёх genuine after-measure
warmup rows против baseline. Все шесть comparisons PASS; недостающий DB факт
закрыт. Original report/run/SLA не переписаны, whole-run PASS не присвоен.
Report `f2780122d3427e26638c0f8a28fc1876b4ceac11f307d8a9a2a041789e9a0ec1`,
run `e458ef834e1297e06496ecdaac35be629f9380e256f2018ed32e3a04ccb44719`;
`goal623-public-skill-three-capture-fixed-20261207-181234/postrun-tail-verdict.safe.json`
SHA `aa0b1546a1ca40172a672f94a5ed1f5f13364a4eaf3dc6f9c3c350f9e2aebddd`.
Source/privacy/context/schema/Session/SQL/retention срез подтверждён в этих
границах; устойчивый≤15s SLA, браузер, realLLM quality и весь продукт остаются
не приняты. Старые13,189/12,487s факты и все FAIL сохранены, production OFF.

Тексты запросов, полные detector responses, source trace и операционные сведения остаются в `local/goal623-stage1/route-cost-real-workspace/`.

| Артефакт | SHA256 |
| --- | --- |
| `outcome.safe.json` | `27e763c862465b5c5b49d7f2a8c005c5f1f425cc8e7202308dc43c9eb4631371` |
| `evidence-sha256.safe.json` | `61d99e8167f05d1abe39b82edfc51d7036cbb626041e6103b8a8495d4642d709` |
| Replay `response.private.json` | `0593bb5a6e05b60013e1a91e7459b2a31a9a2869e73544fafa13046690df3567` |
| Text replay `response.private.json` | `42958663e1a3d341697521d3f8c87d54d12c4a0ea1d96a5a519ebba1c99f3358` |
| `text-slot-mapping.private.json` | `b189c4d969430c34bc516c7ccd2d78a35697e1bb0b030439dac6ddaf9f85e804` |
| `../route-cost-single-issuer/outcome.safe.json` | `fbb7ed535ee464f50b3d31657148198aa3ede27f4de50cab9ce0f963f9e61149` |
| `../route-cost-three-workspace/outcome.safe.json` | `2ebb95ded88753db95685e451a828b33b7f3a7abd4eb883bd52ebc015d237939` |
| `../quality-native-v11-seen-fields-7e0e0313-window-result.safe.json` | `83e31033c0c4b8e04d6af4d9d9c14ec306d5f52e5f045f84ba02e5a5a340ba09` |
| `../quality-native-v11-seen-fields-7e0e0313-replay-role-result.json` | `b9f9bad92042912cd3a9fc94872d9de9da86bed1c60f298de9ae882770885f8d` |
| `../quality-native-v11-seen-fields-7e0e0313-native-analysis-result.json` | `179e5cdd36606b3ad7ad37cdfd8c69587eb86864471d7489db822cdfe3206e9d` |
| `../quality-native-final-independent-20261206-3a7fa46b-causal.private.json` | `8d5f1880e3058cd5cba1aaf47ebf4ed864424aefd8b3bc00207846f49b26c917` |

## 08.12: original user image, native warning и foreign File

В изолированном native saved-chat пути подтверждён ограниченный технический
результат: обычный пользователь загрузил PNG через Files, сохранил attachment в
своём Chat и отправил «Опиши изображение.» через настоящий Auth/Socket SID на
разрешённый `gpt-6-luna`. Provider был фиксированным локальным HTTP leaf; реальные
API/NN/LLM/OCR/Search/Fetch и платные вызовы отсутствовали. Все 13 employee model
rows, profiles, Functions, Skills, Office14, Config и ACL исходного snapshot
`2203acd4…` сохранены. Это не приёмка качества vision-ответа или browser DOM.

Первые FAIL неизменны: `497cf357…` обнаружил QA `NameError: time` в callback уже
полученного предупреждения и последующий `KeyError: model` в failure projection;
`7384a04e…` обнаружил ошибочный original-image grant для unresolved foreign File
URL. Native File ACL правильно возвращал другому пользователю 404, чужие PNG
байты не наблюдались на provider; передавался только оставшийся локальный URL.
Исправление `b38bf4d7…`, интегрированное как `411a29c7…`, допускает в существующем
issuer только реально resolved native `data:image/` из сохранённого user source.
ACL и подготовка изображения остаются у native loader, вход не переписывается;
неизвестный image slot останавливает существующий guard. Новых core patches,
routes, преобразователей изображения или правил NER нет.

Точный local replay retained own/foreign loader outputs сохранил own URI hash и
убрал unresolved foreign URL hash. Затем три адресных existing native test
methods прошли на exact760: **3 PASS / 1,00 s / no SKIP**, network none,
1 GiB/1 CPU/P128; шесть evidence SHA совпали, PID0/noOOM, container/stage удалены,
SSH закрыт. Receipt: `response-barrier-isolated/goal623-image-authority-b38bf4d7/run.safe.json`,
SHA `8acba64856931c7dc218d2fa2659ee78096437b08285d5d6f3cb9b1ef36cd0c2`.

Адресный native UI Run `2a45e4574e3f46e6ac7f7878a6bb4045` на canonical411,
exact a621 + прежний stock three-file COW overlay и exact760 завершился
**exit0 / success true / 30 checks**. Настоящее Socket предупреждение
`anonymizer_image_disclosure`, `hidden=false`, получено за **1,190515839 s до
provider**. Actual native BEFORE URI равна wire URI, её полный SHA —
`75bd716c2afad77fcce99d6b4ada333b7f8c34a7ee550f878fc17ddec552b99a`.
Отдельный SHA декодированных 9199 PNG bytes —
`2a8c539d19f810b65985b5a5d44fb232b5772d2a98b614db6bff08e366924318`;
на этом pinned native пути bytes совпали с uploaded File. Это не общий pixel
guarantee: авторитетная граница — native preparation → signed full URI → wire.
Owned ORM readback содержит `done`, usage, receipt и «Изображение получено.».

Второй обычный пользователь владел другим PNG: owner GET200 с точным SHA,
первый пользователь GET404. Его отдельный owned Chat с foreign File завершился
native ошибкой «Изображение не привязано к разрешённой передаче; исходные данные
не отправлены.»: **foreign provider calls 0, foreign wire URI нет, image notice
и successful image grant отсутствуют**. Own provider calls 1. Обе Files и оба
Chats удалены штатными DELETE200; 14 remote/local evidence SHA совпали,
owned containers/network/stage/auth отсутствуют, SSH закрыт. Native PID/OOM для
этого UI run не заявлены: WUI был `--rm`, подтверждена точная resource absence.

Приватные материалы находятся в `local/goal623-stage1/`; raw run:
`full-ui-buffered-three-preparation/current-combined-preparation/goal623-full-ui-image-original-20261208-102512/`.

| Артефакт | SHA256 |
| --- | --- |
| `run.safe.json` — native result и exact remote cleanup | `bdc9c5035ae4d2837ab4a6698d84eb4529e03921810f2f6ad1fae1f040f8050e` |
| `webui/saved-chat-receipt.safe.json` | `9002d3abf77da6a6c5ed233a76bcfcbac7a2fd546424e581c6449dcca03f721d` |
| `webui/user-image-original.private.json` — обе native ORM/Socket/wire ветви и DELETE | `b033d4e2c50251690092abed60ffaca3b6b3830fbb3a69a7bbb974cfe1f9981f` |
| `user-image-original-preparation/outcome.safe.json` — result/cleanup summary | `e334a14ad1ece4092ddf7f0fda21b2fd2574770e306b52bdb60cdec48934c3ed` |

Browser FilePicker/preview и реальная DOM-видимость предупреждения остаются
непроверенными; Socket delivery не подменяет их. Этот срез не закрывает другие
model/API пути, real-model usefulness или весь GOAL623; production privacy OFF.

## 08.12: браузерный FilePicker, preview и видимое original-image предупреждение

Следующее окно закрыло указанный выше DOM-пробел в ограниченном техническом
scope. На canonical `40537f82…` с image issuer `411a29c7…`, exact a621/760 и
прежним stock COW overlay middleware2fde/router3f9b/main551 обычный пользователь
вошёл через DOM-форму native Auth, выбрал Luna, открыл **More → Upload Files →
native FileChooser** и загрузил тот же PNG `2a8c539d…`. Preview реально виден,
его natural size — **683×90**; API-запросы UI и Config не подменялись.
Существующий bounded owner запускал стандартный Playwright1.64.1/native Chrome
под общим Windows Job с лимитом32 процессов, без token injection.

Все три исходных QA FAIL сохранены: `f395a969…` остановился на недоступном
host-publish назначении SSH-forward, затем обнаружил чтение ещё записываемого
result JSON; внешняя причина отказа не приписывается. `ace14b0f…` прошёл DOM-login
и выбор Luna, но остановился на устаревшем `#chat-input-actions`. После native
bridge-IP forward, atomic SFTP rename, исправления lifetime failure capture и
source-backed More/Upload Files locators Run `48d44d6f51d04294af7a1033d471af70`
дошёл до предупреждения и ответа, сохранив **exit1** из-за старого счётчика
frontend POST `/chats/new`. Ни один из этих raw reports не переименован в PASS.

В `48d44…` видимая строка сообщает о передаче оригинала внешней ИИ-модели до
ответа; native CSS показывает ellipsis, полный текст сохранён в innerText
видимого status control. Оба screenshot осмотрены владельцем: upload/preview,
предупреждение и затем native title `Image discussion` с «Изображение получено.».
Это actual DOM outcome, а не вывод из прежнего Socket receipt. Фактически
выполнены **4 фиксированных provider calls**: main и genuine native Tasks
`title_generation`, `follow_up_generation`, `tags_generation`; реальные
LLM/API/NN/OCR/Search/Fetch и платные вызовы — **0**. Все четыре полных context
сохранены; native main содержал **54 tools / 51 schema roles**. Profile, schema
protected-AFTER→wire и Session reconstruction не урезались. Signed full URI
остаётся `75bd716c…`, decoded PNG SHA — `2a8c539d…`.

Четыре context comparisons доказывают before↔after внутри browser seed, но не
full published Skill metadata parity: caller493 пропустил `description/meta/is_active`.
Из fixture потеряны 163 символа description Skill9c; это точно объясняет разницу
developer15252 против real3 15415. Это дефект fixture, не production runtime.
В canonical QA исправлено создание native `SkillForm`: три optional поля
копируются при наличии, как в ранее принятом real3 caller403. Обязательные поля
и ACL не изменены; нового helper, fixture или runtime пути нет. Эта правка не
переименовывает прошлое окно в проверку полной published metadata parity.

Восемь добавленных tools — штатные `builtin:` memory methods `add_memory`,
`delete_memory`, `list_memories`, `list_memory_paths`, `read_memory_path`,
`replace_memory_content`, `search_memories`, `update_memory`: browser передал
`memory:true`. Все восемь имеют native public roles; их неизменные схемы не
увеличивают NER-вход. Прежние10,639s относятся к своему full7/plain/трём actors,
real NER и main-only scope46/43. Первый image-чат, fake NER и три Tasks — другая
нагрузка; секунды на54/51 не переносим. Полную Skill metadata и memory flag нужно
учесть в уже предстоящей квалификации целостного кандидата. Отдельного нового
perf gate только из-за восьми public schemas не создаём. Source-only delta и
точные источники сохранены в существующем
`office-complete-contract-preparation/source-plan.safe.json`, SHA
`bc9411e1774e3766d75234b8bc12c5f0d3d9d69002795d670e02abaa7ce847bf`.

Первый Chat здесь штатно создаёт server: UI отправил `parent_id:null` и
`chat_id:null`, native main сохранил новый root
`44d33ecc-0b50-48e6-a6c8-d4b3be3f2d33`. Genuine issuer читает owned Chats;
SQL-first receipt/checkpoint owner записывает и перечитывает assistant metadata
до выдачи provider output. Exact core2fde проверяет успешное final Chat upsert
перед native background Tasks. Actual Tasks и их послеcommit title effect
подтверждают bounded persistence; Socket сам по себе доказательством БД не
считается. Отдельная postrun оценка retained evidence дала **13/13** адресных
source/context сравнений без нового приложения. Исходный exit1 остаётся;
независимый serialized whole-row getter после ответа и logical Chat DELETE
не исполнены из-за старого counter. Это диагностические ограничения данного
среза, а не отсутствующий product fact приёмки первого native Chat.

File удалён native DELETE200; собственная временная COW DB удалена при teardown.
Все **27 remote/local evidence SHA** совпали; containers/network/stage/auth
отсутствуют, SSH/tunnel/browser закрыты, managed cleanup подтверждён,
`active=[]/pending=0`. SDK venv намеренно сохранён для остального GOAL. Пределы:
local600/WUI300/GW360 s, remote2 GiB и 1+1 CPU, P128 на контейнер, local P32,
provider hardcap4, fake NER64/128k. Нового SLA, vision quality, whole-run PASS
или полного PRODUCT PASS нет; production privacy OFF, numeric policy HOLD.

Приватный raw root в `local/goal623-stage1/`:
`full-ui-buffered-three-preparation/current-combined-preparation/goal623-browser-image-20261208-111850/`.
Screenshots сохранены локально, не опубликованы.

| Артефакт | SHA256 |
| --- | --- |
| `run.safe.json` — исходный exit1 и exact cleanup | `0fcb684d741132a7a0f8d18d0562cfbdb304a641f7ab8fdd74a3daa83ae3f73f` |
| `webui/browser-result.private.json` — actual DOM/FileChooser/preview/warning | `d89de4c4f566a98eeef0ca0642512442fc3d019b2cbfee394a437ceadf459253` |
| `webui/browser-filepicker-preview.png` | `081a263ed82a8394d87ff9e0aa77444763d8bf6097328dd10c6176db788f1eb2` |
| `webui/browser-original-image-warning.png` | `254fb624f3611541c8088fb0a8d8ceb02566f9fce57865983e8baf54ed6813a2` |
| `user-image-original-preparation/browser-preparation/retained-48d44-dom-persistence.safe.json` — отдельная postrun оценка | `a60d207ffac3c7ca9760ec120c2b10e02dec6a042db5d785ebd6cd1c4c9abf05` |

## 08.12: эксплуатация API без повторной установки

Один адресный readonly SSH-запуск подтвердил фактический API622/SM838,
env0a/unit681 и прежние два sync workers. Сервис работает как anonymizer с
Restart=on-failure, KillMode=control-group и лимитами4GiB/2CPU/96tasks;
NRestarts=0. Права TLS-каталога root:anonymizer0750, key/leaf0640, envroot:root0600.
Backend leaf имеет прежний fingerprint и действует до **2027-03-02 10:58:26 UTC**;
проверка checkend14d положительна. Health timer enabled/active, последний
health08.12 11:54:07UTC завершился с exit0. HTTP/analyze/restart/изменений timer
или сервиса в этом окне не было. Существующие cutover/reselection/rollback,
проверки CA и восстановления после restart переиспользуются.

DetectorClient создаёт HTTPX client с явным CA и trust_env=False. Поэтому именно
клиент обеспечивает прямую передачу к анализатору, независимо от NO_PROXY;
другие HTTP tools сохраняют свои необходимые исключения и proxy-настройки.
README уточнён без runtime/config изменений. За проверку backend TLS на GATE
по-прежнему нет подтверждения; владелец отложил этот вопрос.

Порог предупреждения14days наступит16.02.2027 10:58:26UTC. Конкретный ответственный
за продление пока не записан в операторской передаче; Unix owner root не является
назначением человека. Автопродление или новая система уведомлений не добавлялись.
Private receipt:
`card-label-api-source-preparation-20261208/unit-two-worker-deployment/ops-readonly-20261208.safe.json`,
SHA `aa920ef1f583ba2c2f6a7b0930855c9252a2aba8ee14009d6b2e8d158721e52a`.
Managed d8c378847809424bbd721b7fd1a1bfd6 завершён exit0 с cleanup/processes0,
SSH закрыт; проверка заняла3,39s.

## 08.12: восстановление переписки и понятные ошибки

Принятый [saved-history recovery](../2026-12-04/GOAL623_SAVED_HISTORY_RECOVERY.md)
уже показывает настоящий результат после restart, TTL и eviction: done=true,
error отсутствует, ответ «Принято: Ивану Петрову», сохранённые raw tool replay и
native SQL checkpoint. Run SHA
`1d7ab7497cdd388d966421f33528a8b009fd2c8c73306a6a012db31b533c3498`,
report SHA `f56b0070191f8f0d1b1e87d0522bc96285d8b95a30dd470d68da9c69f32d9ebd`.
Соответствующие cache/encryption/digest owners и ветка восстановления не менялись;
добавления typed numeric import не превращают этот строковый сценарий в новый.
Повторять три положительных случая и ранее принятые #630 проверки не требуется.
Отдельный следующий protected=False ход из #630 не выдаётся за проверку полного
privacy-enabled failure/resume пути.

В тех же сохранённых negative случаях обнаружен конкретный UX-дефект: технический
English-текст при checkpoint_binding и неподтверждённом opaque origin. Existing
require теперь объясняет их по-русски, сохраняя ValueError, machine code и прежний
fail-closed поток. При повреждённом сохранённом состоянии нужна корректная копия
данных обезличивания этого же чата, затем повтор; при неизвестном opaque origin —
проверка происхождения администратором, без обещания существующей копии. История
и reasoning не удаляются, новый диалог и обход защиты не предлагаются.

Изменён только выбор сообщения. Остальной AST модуля совпал; syntax/diff-check,
две фактически наблюдавшиеся ошибки, truthy и unrelated legacy controls прошли.
Нового app/HTTP/NN/LLM запуска и отдельного SQL-corruption→restore gate нет;
прошлые raw FAIL и результаты не переписывались. Private source evidence:
`response-barrier-isolated/recovery-current-source-preparation/ux-source-check.safe.json`,
SHA `06dd67c152a2e88a51d6dab7a019ef6aa9e7c45d71dc3a6e29ff1c5f34b35546`.
Полный GOAL остаётся открытым, production privacy OFF.

## 08.12: продолжение того же чата с privacy ON после ошибки следующего model round

Run `8cd6a9aef3704fffbd803ed63b79aa2f` завершён **exit0 / 23 checks** на
canonical `96ac9e55…`, exact a621/760 и current core2fde/router3f9b/main551.
Runtime, Config и canonical source files в этом case не менялись. Использованы
genuine ordinary Auth/SID, owned saved root, полный исходный профиль и семь
сообщений истории; current Skill seed сохраняет description/meta/is_active.

Read-only native `my_budget` (A) действительно вызван **один раз**. Его результат
`status=unavailable, scope=current_month, spend_usd=null` сохранён до B:
native SQL readback содержит function_call, function_call_output, receipt и
checkpoint. Это подтверждает исполнение и сохранение результата, **не доступность
бюджетных данных или бизнес-успех**. Следующий model round B получил принятый
pure provider error + EOF без successful completion. Ошибка сохранена в том же
чате, ранее принятый результат A остался в истории; последующих tool effects нет.

Третий запрос с **protected=True в тот же root** восстановил контекст и mapping:
сохранены done=true, error=null и «Принято: Иван Петров», usage 10 input + 5 output
= 15 tokens, receipt и checkpoint. A повторно не выполнялся. Все три actual
signed scopes относятся к одному actor/root и privacy ON; все три полных
BEFORE↔Session reconstructed AFTER↔protected wire сравнения прошли. Всего
**3 fixed provider calls**, fake NER **10 HTTP / 13 737 text chars**;
реальные NER/API/LLM и платные вызовы — **0**. Fixture cost не выдаётся за billing.

Первый `5d3c6017…` остаётся исходным FAIL: ранний get_tools spy дал counter0,
поскольку native `get_updated_tool_function` перед dispatch перестроил callable
и отбросил этот spy. Реальный результат A уже находился в SQL; третий ON-запрос
в первом окне не исполнялся. Точная репетиция native factory воспроизвела старый
counter0 и новый counter1 при одном вызове исходного callable. Исправлен только
private observer результата этой штатной late-binding factory, без подмены Tool,
результата, schema или полномочий. First FAIL и все raw сохранены без переименования.

Owned Chat удалён штатным **DELETE200**; **13 remote/local evidence SHA** совпали.
Owned containers/network/stage/auth отсутствуют, SSH закрыт, managed cleanup
подтверждён. SDK и приватные материалы намеренно сохранены для GOAL. Это узкая
приёмка ON A→B pure-error→ON resume, не всех vendor/partial-tool EOF вариантов,
не browser/SLA/real-model usefulness и не всего продукта. Ранее принятые
restart/TTL/eviction не повторялись; production privacy OFF, полный GOAL открыт.

Приватные пути ниже относительно `local/goal623-stage1/`. Raw root:
`full-ui-buffered-three-preparation/current-combined-preparation/goal623-protected-resume-20261208-130426/`.

| Артефакт | SHA256 |
| --- | --- |
| `run.safe.json` — result и exact cleanup | `7e2204890f957ec9ea3338519bf309ea52e65c0f242f0509c2998c4763f8d0e9` |
| `webui/saved-chat-receipt.safe.json` | `a0a852de834c649cce7883371fa6313829c47d4670e948215d115cc5574dce5b` |
| `webui/protected-failure-resume.private.json` — before-B SQL, error и same-chat resume | `9a8deebd0929c6ae89c533bddf63ea776a3f3205c5a564fab984d5486a4e70c7` |
| `response-barrier-isolated/protected-resume-current-preparation/observer-rehearsal.safe.json` | `204f0b60a25e6687f44d2cfd3263816f886a3bb2988746abc80bbad8cd94925a` |
| `response-barrier-isolated/protected-resume-current-preparation/outcome.safe.json` | `edf519c7f89d01a60eca4a60e2d44262817dfa1cdfa2cfdba4bd9377a476cd15` |

### Native joined PDF OCR intake, 2026-12-08: first outcome retained

On runtime-equivalent 96ac9e55 (docs HEAD 6d753852), the single addressed OCR-r2 window 2c1f10cee61249b48637ac26c1e72662 ended exit 1 with 28 checks PASS. The ordinary actor uploaded the exact fictional two-page PDF; forged loader credentials returned 401 without a model call. The native registered Event read the exact PDF bytes from native Storage and performed one authorised document_ocr call whose actual upstream input_file carried those same 551 bytes as data:application/pdf;base64 (SHA256 887217510d73b7939cc15b50b2cb13beab9e18ebca032b1deed4b9f90055efee; two-page schema), committed original extracted text to Files/SQLite, and indexed two documents through the native embedding client and ephemeral vector store (two fixed embedding calls). The subsequent ordinary main turn used personal scope without the OCR exception and committed restored content plus its receipt.

The original FAIL was the private assertion actual main provider wire protects extracted source: it searched a company containing literal quotes in json.dumps output, whose quotes are escaped. The same expression is false even for the committed OCR SQL original. Offline inspection of the retained decoded values with the existing catalog_strings confirms both original names before protection, neither in actual main provider wire, and both real Session markers on that wire. All seven frozen history contents remain exact in reconstructed input. These observations do not rename the original run to PASS. Calls were exactly one OCR, one main, and two embeddings; no paid/real NER calls. The fixed ML leaf proves routing and protection, not OCR accuracy, production embedding parity or retrieval ranking.

All 13 remote evidence hashes matched collected local bytes; the owned upload was DELETE 200, listener/task closed, containers/network/stage/auth absent, SSH closed, managed cleanup confirmed with zero child processes, and fresh status active[]/pending0. First local admission and first native setup failures remain preserved. No runtime change or further OCR run was made. The corrected string-level protection comparison and the two remaining history/call-count checks PASS offline on these same captured values. The original native result remains exit 1 / 28 prefix checks; later PASS bookkeeping was unrun. Main independent SQLite has restored content, no error, a receipt and usage 10 input / 5 output / 15 total tokens. No further model or runtime action followed the failed assertion; native cleanup did execute.

This bounded proof uses native attachment context=full: native query generation is skipped by that supported route, while two-page indexing and two embedding calls still execute. Embeddings are deterministic nonzero 3D test doubles in a fresh native vector store, with the configured model name retained. It does not qualify production embedding parity, retrieval ranking, all RAG modes or real Luna OCR quality. The old 26-November privacy-OFF actual OCR capability remains separate historical evidence. The exception is established by actual signed service-operation scope and unchanged OCR wire, with a distinct ordinary personal main scope; it is not inferred from the model name.

Private retained outcome: `local/luna-ocr-audit-20261126/privacy-candidate-96ac-preparation/actual-r2-outcome.safe.json`,
SHA256 `e01d81d2eae6fd7a2352eaaede33976042056de88c35a1b353e88e09f67f9d75`.
Raw tag `goal623-native-pdf-ocr-r2-20261208-134444`: run
`6b86878e9ab90ca8aaa67ff4e51caf31821502952cec8f1bbfd298951d25acf2`,
saved receipt `d73150b7fc3dcdadf28e343d7fd840591f5f80cd9545cd1db699dc00a166646c`,
13-file SHA map `76816d4af02b11f71cc2e06137b61cc4e782eb02176a5ab769f16cdacc249796`.

## 08.12: штатный Stop и следующий privacy ON ход того же чата

Run `be9f0e21198f4ab4b4bcdfa84f37a0e9` завершён **exit0 / 26 checks** на
canonical `6d753852…`, exact a621/760 и current core2fde/router3f9b/main551.
Обычный пользователь вошёл через native Auth/SID. Первый ON-ход сохранил
в owned Chat восстановленный текст и mapping checkpoint; следующий настоящий
streaming request получил partial SSE без successful terminal. Тот же actor
вызвал штатный **POST `/api/tasks/chat/{chat_id}/stop` → 200**: native task
cancelled/done, получены два Socket `chat:tasks:cancel`, SQL message done=true
без error, tasks и response_streams пусты. Provider connection закрыта peer до
terminal и до предельного времени fixed stream; сохранённый текст — «Иван Петров».

Третий **protected=True** ход того же root вернул «Принято: Иван Петров»,
done=true/error=null, usage 10 input + 5 output tokens, receipt и checkpoint.
Исходные семь сообщений, полный применимый профиль, current Skill metadata и
порядок native контекста не урезались; все три BEFORE↔Session AFTER↔protected
wire сравнения прошли с одним signed actor/root и ON scope. Всего **3 fixed
provider calls**, fake NER **6 HTTP / 13 723 text chars**, реальные API/NN/LLM
и платные вызовы — **0**. Новых tool calls/effects не было: этот Stop-сценарий
не выдаётся за cancellation после tool effect; ранее принятый `8cd6…` tool-pair
proof сохраняет свой scope. DOM-кнопка Stop, SLA и качество реальной модели здесь
не проверялись; fixture usage/cost не доказывают business billing.

Сохранены оба подготовительных FAIL: `6a4237b1…` — повреждение argv кавычек
PowerShell до controller/SSH, `8ce3988f…` — gateway readiness75s до WUI и case.
Они не являются Stop FAIL. Для адресного окна изменена только частная readiness
граница75→120s, без изменения health predicate, runtime, Config и общих caps.
Все первые raw остались неизменными. Owned Chat удалён **DELETE200**; **13
remote/local SHA** совпали, containers/network/stage/auth отсутствуют, SSH закрыт,
managed exit0 и fresh `active=[]/pending=0`. SDK/private evidence сохранены;
полный GOAL остаётся открытым, production privacy OFF.

Приватный raw root относительно `local/goal623-stage1/`:
`full-ui-buffered-three-preparation/current-combined-preparation/goal623-stop-resume-20261208-135601/`.

| Артефакт | SHA256 |
| --- | --- |
| `run.safe.json` — result и exact cleanup | `8af1de45c89cb58a1afb0af37afcc1198204fcbf8aea6e52d6b14f600800b223` |
| `webui/saved-chat-receipt.safe.json` | `7016d536426730c3a17655c4fc64678b44b955a4e271be1656c77c67978a16b6` |
| `webui/protected-stop-resume.private.json` — actual Stop/SQL/Socket/ON continuation | `21561a0fab8bd3d34849278ff727f83e13b5b5baeb256c04e9d04e2c3bf1a4fc` |
| `response-barrier-isolated/stop-resume-current-preparation/outcome.safe.json` | `846b08dada30fdd2aab5752eee269e2cb52af940989a4289aaeb54a93b2c9602` |

## 08.12: native JWT для API-запроса без сохранённого чата

Native `get_current_user` проверяет JWT, отзыв токена и пользователя в БД,
затем устанавливает `request.state.user/auth_type='jwt'`; отдельный запрет
API-ключей относится к `sk-` ветке. Retained auth source SHA256:
`adf37b3c5fe96436e5ab425388ed1b7981ed9e84a65e66af61fef59be95ea0d1`.
Наши три API-предиката принимали только `api_key` и отклоняли обычный JWT
без chat/message IDs. Исправление существующих CostFilter/receipt owners
допускает оба вида штатной авторизации. Native identity, metadata identity,
права, actor/payer, подпись receipt и отсутствие выдуманного Chat не меняются.
Настройки API-ключей, роли и core не изменялись.

Исходный `b23b5b05` интегрирован как `fbdf1775`; пять файлов, 25+/12−,
runtime diff — только три предиката в двух существующих файлах. Четыре
адресных существующих unit cases прошли за 0,068s без skip: полный контекст
и подпись для обоих видов native auth, отклонение неизвестного auth/чужого
actor/metadata, return permissions и приём ephemeral receipt без записи чата.
Это source/component proof. Настоящая ordinary-JWT HTTP-матрица четырёх
режимов main `/api/chat/completions` (CC/Responses backend × stream/nonstream)
ещё не выполнена; прежние API-key policy403 этим не переименованы в PASS.
Прямой `/openai/responses` passthrough не подменяет этот контракт frontdoor.

## 08.12: ordinary JWT API, current four-mode acceptance

Native ordinary JWT API acceptance: PASS57 on52821e, four HTTP200 modes (CC/Responses x JSON/SSE). Full native context and signed ephemeral scope preserved, restored caller data admitted before delivery; IDs, usage15, toolJSON and terminal verified. Four operations created no Chats or nativeTool effects, APIkeypolicy unchanged. Exact760/a621 with owned currentcore4e sourceoverlay, four fixedprovider and 20fakeNER HTTP/3984chars; realNN/paid0. Exact12SHA, containers/network/stage/auth absent, SSHclosed, managed0. Earlier firstFAILs retained. Production/directResponses/realLLM/Office result not implied.

Luna uses the current buffered Responses profile: both outbound aresponses calls were effectively nonstreaming, while the native frontdoor served the requested JSON or SSE. This does not qualify native upstream Responses streaming or direct /openai/responses. Native error frame plus [DONE] terminates an error; it is not a successful completion.

Retained API outcome SHA256: 27ace91658722b1ff3cabf288d1c1674042f4a3ab0f46f3b70872bd67ebea6cc. Raw tag goal623-unsaved-jwt-20261208-145156: run95ec7073f16790307f4277158eb94c1d123daba12846185d769dbe57138fba4d, receipt837b5e132c9a5328ad5f3e2bb98ecec575c0a4bd4e546e011b87dfdc1c492e9b. Earlier cd10/bd609/045339 and local22c failures remain immutable.

### Same-pass dynamic string closure, native NoNN qualification (2026-12-08)

Isolated candidate 24264015ef3ee4114e661ad2463f97c17e2aba68, based on 6b8439e9, adds nine runtime lines in the existing gateway guardrail. After all detector batches populate the same Session, the existing slot owner closes exact known values only in dynamic string leaves. Actual numeric JSON slots retain their Detector decision and types; machine keys, signed protocol/trusted fields and approved static/schema pieces are unchanged. Percent-encoded URI closure reuses the existing decoded-URI owner, Session token and URL binding. No new matcher, NER call, cache, quota, model, role exception or core patch is introduced.

On the retained actual Office8e input and seven recorded NER batches, source replay closes fifteen dynamic text/XML leaves. The actual tools and approved developer input stay byte-exact, and the unchanged Session matcher finds no remaining substitutions in the candidate user input. This replay is a lower-seam diagnostic with a fresh synthetic Session secret, not a re-emittable signed request or proof that the native child now executes.

ONE exact image760 native test window, managed Run094f2bd270894f6eb437f96dc3212ae4 / tag goal623-string-leaf-nonn-20261208-145633, passed all three selected tests in 32.78s, skipped0/errors0/failures0: same-pass company/phone/XML closure with typed-number preservation; percent-encoded URI round-trip; and the unchanged prior known-INN/numeric-order-id negative. Existing native Python3.13.16, LiteLLM1.105.1, PyJWT2.15.0 and pydantic2.13.4 imported successfully; staged guard/test SHA matched the exact candidate before execution. Limits were 1GiB/1CPU/PIDs128/networknone/tmpfs64MiB; peak memory567017472bytes, OOM0. The earlier local fastapi-import failure remains separately retained and is not relabelled PASS.

All six remote evidence hashes matched local copies. The exited container (PID0/exit0) was removed, exact remaining list was empty, task stage was absent and SSH finally closed; managed cleanup was confirmed with zero processes, fresh status active[]/pending0. No app, native child, real NER, paid call or production setting changed. The original Office8e FAIL and the user-deferred numeric-policy choice remain preserved; broader Office/whole-GOAL acceptance is still pending.

Private native run: `local/goal623-stage1/response-barrier-isolated/goal623-string-leaf-nonn-20261208-145633/run.safe.json`,
SHA256 `70148123d74853434576ecfbf85aa4dea641a5b16c3f6f88f0ae91edc6292e0c`.
The existing `office-complete-contract-preparation/source-plan.safe.json`
namespace `same_pass_string_leaf_closure_20261208` contains the retained replay,
native test hashes, limits and exact cleanup references.

### CI326 numeric-string regression correction, native6 (2026-12-08)

CI326 on 004e retained three failures: same-pass dynamic-string closure masked a previously known INN in a numeric string field after the Detector had explicitly left that decoded field open. The earlier native3 result qualified its three selected cases only; it did not establish unchanged numeric-string behavior across native chat/Responses/HTTP. The original CI326 FAIL and all earlier outcomes remain preserved, with no test expectation changed.

Candidate 1093ae171d8dbad66733898eeb9ccd833fb1c994 changes only the existing guardrail (+12/-2). For a string with an actual decoded field context, the existing Session._json_number finite integer/float classifier preserves the Detector/masking result as for numeric JSON slots. Unstructured text, nonnumeric XML, people/companies under numeric field labels and the existing URI/string closure remain protected. No field-name blacklist, new matcher, caller flag, NER request, state owner, dependency or core change was added.

The ONE exact760 native window 0a6a88cd0f324281b5e37e64e5a2ab5d / tag goal623-numeric-string-fix-20261208-153339 passed all six unchanged target tests in 57.434s, errors0/failures0/skipped0: the three actual CI326 fail variants (chat, Responses and fixed loopback proxy), both same-pass string/XML/URI closure cases and the prior numeric negative. Actual native Python3.13.16/LiteLLM1.105.1/PyJWT2.15.0/pydantic2.13.4 imports and four exact staged source hashes were recorded before execution. The proxy/provider/detector fixtures stayed inside the same bounded container/cgroup with networknone; real NER/provider/spend0. The 2GiB/2CPU/PIDs128/tmpfs64MiB container peaked at 1135923200 bytes with OOM0.

All six remote evidence hashes matched retained local bytes; the exited container had PID0/exit0 before exact removal, remaining list was empty, task stage absent and SSH finally closed. Managed cleanup confirmed zero child processes; fresh status active[]/pending0. The code worktree remains clean for root integration and required CI327. No OpenWebUI/Office child or real-NER/Office71 result is claimed, and the separate user-deferred numeric product choice and ordinary41 paid budget remain unchanged.

## 08.12: два сотрудника и общий platform payer — принятый prefix, продолжения UNRUN

Адресные readonly native getters подтвердили непустой одинаковый raw/effective
service payer, корректный UUID и отсутствие этого ID в native User table (COUNT0).
Tasks default/external используют `employee_budget_service`, target — Luna.
Исторический raw export с `{}` не был доказательством отсутствующей конфигурации.
Приватный ID не публикуется; reference QA payer им не подменялся.

В COW Run `d222f9f91da941eebabb9144dcd54ebc` на candidate `004e5666…` actual
stock overlay дал middleware4e5586d7/main551/router3f9. Два ordinary Auth/SID
actor создали разные owned Chats. Реально прошли **4 fixed calls**: два personal
с разными actor payers и два genuine `follow_up_generation` с одним отдельным
platform payer. Все actor/root/call scopes различены; четыре полных context
comparisons положительны. Свои разные ФИО восстановлены в собственных native SQL
ответах и followUps, совпадающих с Socket; чужих значений в этих результатах и
Session inventories нет. Payer пришёл из текущего native configuration scalar
через private SFTP admission, а не из общего provider key или caller claim.

Исходный **exit1 / 16 passed checks** сохранён: QA ожидал чужой Chat GET403/404,
а stock native owner возвращает **401 + NOT_FOUND** при недоступном Chat.
Actual denial не отдал чужих данных и не добавил provider calls (delta0).
Оба исходных native Tasks уже terminal, поэтому legitimate background calls не
приписываются GET. Отдельная retained prefix оценка подтверждает эти факты;
whole-run PASS не присвоен. Reverse foreign GET, оба protected ON-продолжения и
итоговые six-call comparisons **UNRUN**. Исправлен только private QA predicate
по native source; нового app/retry не было. CI326 negative guard regressions
разбираются отдельно и не выдаются за этот status-checker дефект.

Fake NER: **8 HTTP / 15 693 text chars**; реальные API/NN/LLM и paid0. Это native
candidate с фиксированными model/Detector/finance leaves и actual-current payer,
не production billing или real-model usefulness. Source Function overlay явно
отличается от production code; production privacy остаётся OFF, весь GOAL открыт.
Оба Chats удалены DELETE200; **13 remote/local SHA** совпали, owned containers/
network/stage/auth отсутствуют, SSH закрыт, managed cleanup подтверждён.

Приватный raw root относительно `local/goal623-stage1/`:
`full-ui-buffered-three-preparation/current-combined-preparation/goal623-two-employee-isolation-20261208-151928/`.

| Артефакт | SHA256 |
| --- | --- |
| `run.safe.json` — original exit1 и exact cleanup | `a380219c944729aca0a27768625d951d536e0c9361478250a7bd7848d7c56f6f` |
| `webui/saved-chat-receipt.safe.json` | `84a243853c31d7544e6270244cda7fbee4f7c0cd66f5a92d3a5d8cd5346cf33c` |
| `webui/two-employee-isolation.private.json` | `21174f639d0801a3c591a86f1d8fdbc1411e6498f111e362103c14f707a38277` |
| `response-barrier-isolated/two-employee-isolation-current-preparation/retained-d222-prefix.safe.json` — отдельный bounded verdict | `ad37853828d31a2b41f99819305d3052fa9c1316bac7c24770b609d8d5b92da8` |

## 08.12: изоляция двух сотрудников, общего service payer и параллельных чатов

Адресный Run `03757ca4a2964190b189451ef72d9916` на candidate `2a7bd0f9…`
завершён **native/managed exit0, success true, 46 checks**. Exact a621/760,
stock COW core4e5586d7/main551/router3f9, Costaa683963 и guard e11691ad
(working bytes e32a3cd1) подтверждены source/admission и native receipt.
Canonical, production Config и runtime в ходе проверки не менялись.

Два ordinary пользователя прошли настоящие Auth/SID и создали два owned Chats.
Первые native ходы реально перекрывались; затем каждый продолжил свой чат с
privacy ON. Выполнены **6 fixed provider calls**: четыре personal с отдельными
actor payers и два genuine `follow_up_generation` с общим отдельным platform
payer. Это actor/root/call, проверенные native signer/auth owners, а не вывод из
общего provider API key. Current raw/effective payer ранее совпал как valid UUID,
native User COUNT0 подтвердил, что это не сотрудник. В этом окне переиспользован
неизменный private admitted snapshot; нового RO/GET/COUNT не было, ID не публикуется.

Оба сотрудника получили собственные разные восстановленные ФИО в initial и
следующем ON-ответе: native SQL done=true/error=null, usage, receipt и checkpoint.
Native Task followUps сохранены в Chat history и совпали с Socket; чужих значений
нет ни в собственных результатах, ни в Session inventories. Все **6 полных
BEFORE↔Session AFTER↔protected wire** сравнений положительны, исходные семь
сообщений, применимый профиль, Skill metadata и порядок контекста сохранены.
Actor/root/context/call IDs не схлопнулись при общем service payer.

Оба cross-employee GET чужого Chat отклонены штатным **401/NOT_FOUND**; чужие
данные не выданы и provider delta0. Перед GET оба исходных native Tasks terminal,
поэтому legitimate background calls не приписываются чтению чужого чата.
Actual native Chat router SHA `510269b6…` совпал с источником отказа.
Foreign receipt/checkpoint/token component и history13/30 proofs переиспользуются
в своих принятых границах; новая SQL-corruption или token-attack матрица не запускалась.

Первый `d222f9f9…` остаётся **exit1 / 16 passed checks**: private QA ожидал403/404,
тогда как pinned native Chat GET возвращает401/NOT_FOUND при отсутствии доступа.
В его retained prefix прошли два personal и два service вызова; отдельная оценка
`ad378538…` не переименовывала whole-run FAIL. Для адресного окна исправлен только
predicate по native source и сохранена проверка quiescence/delta0; остальные
payload/leaf/current payer/роль/контекст не менялись. Параллельно исправленный
guard CI326 regression — отдельная runtime доработка, а не причина этого QA FAIL.

Fake NER: **12 HTTP / 24 946 text chars**, реальные API/NN/LLM и paid0, новых tool
effects0. Это COW candidate с actual-current payer/Taskmodel configuration и
фиксированными model/Detector/finance leaves. Source Function overlay отличается
от production code; actual spend, бюджетная бизнес-доступность, реальная LLM,
браузер и SLA здесь не квалифицируются. Оба Chats удалены DELETE200; **13
remote/local SHA** совпали, owned containers/network/stage/auth отсутствуют,
SSH закрыт, managed cleanup и fresh active=[]/pending0 подтверждены.
Полный GOAL открыт, production privacy OFF, numeric policy HOLD.

Приватный raw root относительно `local/goal623-stage1/`:
`full-ui-buffered-three-preparation/current-combined-preparation/goal623-two-employee-isolation-20261208-154839/`.

| Артефакт | SHA256 |
| --- | --- |
| `run.safe.json` — exit0 и exact cleanup | `ec2ecc2b10166c733ccbebce46717b392a40bf9f85c242714253c6705d1a6227` |
| `webui/saved-chat-receipt.safe.json` | `9ed98091b77778fabf95e7f29741ad32d25aa5fafa7bf25092952120cec94003` |
| `webui/two-employee-isolation.private.json` | `201a5b67df16715f592ea2fb7f95505739a19f44fba10432da79445911b89bf1` |
| `response-barrier-isolated/two-employee-isolation-current-preparation/outcome.safe.json` | `65451187e23cff4fc704e046c91334ff29e8a9c2b202c8990568f5a314b0600c` |

### Office71 addressed window: resource admission refused (2026-12-08)

The single authorised addressed attempt 742a6cbf2d154d2daa691c2678c91e03 / goal623-office71-addressed-20261208-161658 ended exit1 at the unchanged native owner resource preflight. Actual host MemAvailable was 3267137536bytes (3115.78515625MiB), below the approved 3136MiB floor by 21196800bytes (20.21484375MiB). Disk free 19268071424bytes passed. No reason for the lower available memory was established; no external provider or model causality is claimed.

The preflight stopped before image inspection, API identity/token read, stage/auth upload, container/app/native-child/NER/LLM/CLI/File/Chat work. Whole worker input, actual final DOCX and render remain UNRUN. This is an admission refusal, not a product/NER/Office failure. The first receipt and secondary collector ENOENT for the never-created stage are preserved; no automatic retry, threshold change, cache prune or service action followed.

The existing owned-resource remaining list returned code0/empty, the owner finally closed SSH and returned its receipt, and managed cleanup confirmed zero child processes. Fresh managed status was active[]/pending0. The stage was not created by this attempt; a separate live full-stage absence probe was not run and is not claimed. Persistent API622/unit681/two workers remained outside the task ownership and was not probed or changed in this attempt. Further execution needs root resource admission using the same frozen preparation; no actual artifact or worker-context qualification is added to the accepted source readiness.

### 09.12: возобновление Office с исходным бюджетом ресурсов

Сохранён и второй preflight от08.12 — `e6ba01a744ab4adcbb2aa25167bd3d8a`:
3122,42578125MiB при том же floor3136, дефицит13,57421875MiB; disk PASS.
Он также завершился до запуска приложения, stage и всех продуктовых действий;
remaining empty, SSH closed, managed cleanup confirmed. Его run SHA256
`85809551eb58d574daa624f95596cddf9c12d57d3d25281dc2846f3e104add3a`
сохранён. Снижение floor до3104 обсуждалось как вариант, но не применялось.

После возобновления GOAL выполнена одна новая попытка
`b2f02c7ceccc4540a898e34863cd9315`, tag
`goal623-office71-addressed-20261209-060739`. HEAD2a7bd0f9 и82 исходника совпали;
исходные caps WUI1152/GW896/Office512MiB и host floor3136 не менялись.
Native preflight отказал: MemAvailable2733105152bytes =2606,4921875MiB,
дефицит529,5078125MiB; disk19201540096bytes PASS. Причина дефицита памяти этим
измерением не установлена. Это отказ допуска ресурсов, не ошибка NER/Office.

До image/API identity/secret/stage/app не дошло: NER, модель, OfficeCLI,
Files и Chats —0. Целый фактический worker input, готовый DOCX,71 проверка
и четыре локальных render остаются **UNRUN**. Native remaining empty,
SSH finally closed; managed exit1/exited, cleanup confirmed, processes0;
fresh status active=[]/pending0. Secondary collector ENOENT для не созданного
stage сохранён; отдельный live stage-absence probe не заявлен. Повтора,
снижения floor, prune или остановки чужих сервисов не было.

Приватные материалы относительно `local/goal623-stage1/office-complete-contract-preparation/`:

| Артефакт | SHA256 |
| --- | --- |
| `goal623-office71-addressed-20261209-060739/resumed-preflight-outcome.safe.json` | `bc663abd0359b226a041b1243bc5340b9956a35b252a6d9f2cc00c8f5f720c9d` |
| run receipt | `40e559e7000ddc5794b2fe14e0e30ae3cd6e590fe211c036ca2cc5ef69f1f345` |
| terminal status | `1ec7ebfea2a436bca7edc63c6d0c4ed3083e61fba6769a0832906461ef31266c` |

Следующий технический шаг — один read-only диагноз текущих владельцев памяти
и доступного способа выполнить прежний Office workflow. Полный продукт #623
остаётся открыт, production privacy OFF.

### 09.12: native opaque output в API history

В сохранённом успешном SSE-примере Run52821 зашифрованный reasoning присутствует
в `response.output_item.added`, `response.output_item.done` и `response.completed`.
Штатное продолжение той же моделью сохраняет его через `messages[].output`.
Существующий `native_api_return_permissions` проверял `reasoning_items`,
`thinking_blocks` и `input`, но пропускал этот настоящий native shape.

Минимальная правка1da91cb9→canonical9513639e добавила `output` в тот же typed
walker до provenance signing. Неизвестный encrypted/signature context теперь
отклоняется до отправки провайдеру; обычные reasoning summary/refusal сохраняются.
Текст ошибки объясняет отсутствие истории на stateless API и необходимость
полной исходной истории обычных сообщений. История не удаляется/не переписывается;
нового continuity envelope, БД, сервиса или core diff нет.

Focused regression сначала воспроизвёл исходный `ValueError not raised`.
После исправления четыре focused tests PASS без skips на существующем offline
окружении, без установки зависимостей. Exact retained-specimen replay исполнил
native middleware4e5586d7, router3f9b13e3 и installed misc9098c447:
семь исходных сообщений превратились в девять native history messages, opaque
item сохранился; прежний issuer допускал его, новый отказал до подписания.
Payload content unchanged, plain reasoning/refusal и OFF controls сохранены.

Это source/component admission evidence, **не новый HTTP-прогон**, не проверка
model switch или полезности полного raw-history continuation. Прежний API57
сохраняет свою область. Provider/HTTP/NER/paid0. Приватные материалы относительно
`local/goal623-stage1/office-complete-contract-preparation/unsaved-jwt-native-preparation/`:

| Артефакт | SHA256 |
| --- | --- |
| `opaque-output-replay.safe.json` | `afe7fd5a0c078ef3294d808eb709884d4fb9b65f69648ad14abff11a8edd3c21` |
| существующий SSE specimen receipt | `837b5e132c9a5328ad5f3e2bb98ecec575c0a4bd4e546e011b87dfdc1c492e9b` |
| native encrypted reasoning item | `50a78373d381882b702c45b4eb873d108f25164269ca6561a95d225a34a8ddd6` |

### 09.12: причина отказа Office по памяти и граница следующего действия

Read-only диагноз различил два хоста. Полный Office preflight относится
к порталу: total7941,88MiB, MemAvailable2620,16MiB на диагностическом снимке
против floor3136. Основные потребители — рабочие OpenWebUI (anonymous3222,52MiB)
и Google gateway (anonymous792,29MiB). Все десять контейнеров принадлежат
штатному Compose; оставшихся QA-контейнеров нет. Cache уже учитывается
в MemAvailable; низкая CPU-нагрузка не доказывает свободную RAM. Причина роста
резидентной памяти/утечка не устанавливалась.

На отдельном API VPS доступны6416,36MiB, но Docker/Podman/nerdctl отсутствуют,
закреплённого контейнерного окружения нет; публичный TLS handshake из этого
хоста не подтвердился. Перенос нельзя назвать готовым штатным запуском прежнего
стенда без подготовки инфраструктуры и маршрута. API source622/SM838/env0a/unit681
совпали; процесс был перезапущен09.12 (новые PID/Invocation, причина неизвестна).
Прежнюю identity процесса не выдаём за текущую. Наша диагностика API не меняла.

Исторические пики WUI/GW/Office относятся к неполным Office-ходам. Старый
WUI peak832MiB достигал ровно прежнего cap; без memory.events это не доказывает
OOM и не даёт верхней границы для полного71/edit/render. Full3 PASS не сохранял
peak telemetry. Поэтому снижение суммарных caps на необходимые≈530MiB
не обосновано. В старом prepare-resource2560 подписи739/712/95 ошибочно называли
десятичные MB как MiB: первичные bytes соответствуют705,15/679,82/90,71MiB.
Это поправка представления, действующие caps1152/896/512 не менялись.

Остановка рабочего gateway могла бы освободить память, но прервала бы обращения
сотрудников к моделям. Она не выполнялась и не разрешена этим техническим шагом.
У владельца запрошен выбор ресурса/отдельной подготовки maintenance; независимая
финальная оценка качества продолжается. Повторных Office sampling/run loops нет.
Новых сервисов/образов/конфигов/платных вызовов, prune или чужих stop не было,
SSH закрыты. Private evidence в том же каталоге Office09.12:

| Артефакт | SHA256 |
| --- | --- |
| `resource-diagnosis.safe.json` | `f726afbcc8cd3f9be0cca7c80e1fef74cd4c4e94eab03467c4a50250800ac07f` |
| `current-api-identity-resource.safe.json` | `f88710f34b1bc6168fe7f178a6ffad68aa5488d33f6506a498203a65c511049c` |
| `retained-stack-resource-peaks.safe.json` | `83fe783f2b21758e6eda810935ea03b36b30cb2998b90bfe8b9072a4cc421486` |

Пользователь разрешил проверить управление RAM и добавить память из имеющегося
свободного резерва. Адресное чтение установило владельца VM: Selectel/OpenStack,
KVM, `ai-corp`, pool ru-3b. Все64 блока по128MiB online (8GiB); offline0B,
auto_online_blocks=online. Наличие virtio_balloon не доказывает свободную память
за пределами гостевой ОС. Внутри VM нет уже выделенного offline-резерва для
самостоятельного подключения; доступность/оплата резерва у провайдера неизвестны.

Стандартный Selectel resize8→10GiB остаётся вариантом, а не выполненным действием:
[смена конфигурации](https://docs.selectel.ru/cloud-servers/manage/change-server-configuration/)
требует Save and Reboot с недоступностью сервера;
[RAM тарифицируется как платный ресурс](https://docs.selectel.ru/cloud-servers/about/payment/).
Свободная квота сама по себе не является заранее оплаченным бесплатным резервом.
В проектных настройках доступ Selectel/OpenStack не найден; у владельца запрошен
существующий panel/admin access без передачи секретов в чат. Условия разрешённого
free hot-add не подтверждены; resize/reboot/stop не выполнялись. SSH закрыты.
Private `portal-RAM-control-outcome.safe.json` SHA256:
`22db18c39a64cba5b12bcc3cfc2e8077229d16a5755a82fe57649caf91f1dbf8`.

### 09.12: новый независимый final quality — FAIL

Корпус `b89dfd61bc5b4e028fc1aaf12c450e340547480dd9d8c34a659138ef1036d0b9`
подготовлен независимым автором без реализации/старых gold/outputs:10 связанных
вымышленных документов,7778chars,121gold (78identity/43реквизита и контакта),
70negative. Авторский manifest81817c7a…; root прочёл все10 исходных bodies.
После freeze source/gold/scorer/model/критерии не менялись; нового корпуса
после результата не создавали.

Run `d1b12775759747398c28b3e20e4724e3`, source372ce08f:
existing capture→native Flask SM838+Slovnet→typed Session replay, scorer e964.
Три фазы exit0, но фактический quality_pass=false, whole-run exit1.
Первый pre-entry52c6af1e FAIL по локальному argv unpack сохранён отдельно;
он завершился до SSH/capture/NN. После terminal cleanup исправлен только
`sys.argv[2:]`; содержательный d1b127 — первый независимый quality result.

| Критерий | Первый результат b89 |
| --- | --- |
| Полностью скрытые значения |120/121|
| Identity |78/78 =100%|
| Все подписанные реквизиты/контакты |42/43 — **FAIL**|
| Лишние обычные буквы/цифры |159/3895 =4,082156611% — **FAIL** против≤1%|
| Изменённые negative |4/70|
| Полностью пропущенные участники / cross-subject markers |0 /0|
| Точное восстановление исходного текста |10/10|

Сравнение полных исходных и masked bodies подтвердило настоящие ошибки:

- В `Паспорт: серия9217, номер638492` серия закрыта вместе с публичной подписью,
  номер открыт. Существующий source-field owner обрезает значение по запятой,
  не связывая sibling series/number. Исправление должно оставаться в этом поле,
  без общего распознавания произвольных шестизначных чисел.
- Четыре появления номера договора ошибочно приняты spaCy за ORG; один повтор
  затем закрыт штатным Session.mask_known без нового NER. Остальные extra:
  роли81alnum, заголовки40, обращения9 и слово«серия»5; contract references24.
- Полное ФИО получателя одновременно имеет Slovnet PERSON0.85 и spaCy ORG0.85
  на одном интервале. Source enhancer сохраняет оба; gateway при равной длине
  и score выбирает ORG по алфавиту. Coverage/roundtrip это не обнаруживают как
  потерю, но тип и промежуточная семантика неверны. Совместимых типов119/121.

Равные0.85 назначены правильным и ложным результатам, это не калиброванная
вероятность. Повышение порога или простой отказ от одной модели не является
подтверждённым решением. Offline contribution по retained observations:
без spaCy отсутствует покрытие21ORG, без Slovnet даже candidate pool теряет8PERSON.
Это условный разбор сохранённых spans, не повторный inference/factory/replay.
Новые blacklists служебных слов, повышение разрешённой extra или объявление
динамических role labels доверенной серверной статикой не применялись.

Свежий admission проверил source622/SM838/env/unit и текущую identity процесса,
модели/исходники/scorer/callers; старый PID не выдан за неизменный. Source/model
hashes совпали, runtime caps прежние. Native10 projected requests исполнены
на настоящих моделях; public HTTP/provider/production service/paid0.
Время capture/native/replay не является замером API p95.

Все три owner receipts подтвердили удаление своих stages; capture/replay
exact-name containers отсутствуют. Native unit MainPID0/ControlGroupempty/
inactive/dead, SSH finally closed, managed terminal cleanupconfirmed.
Ни исправления, ни повторного inference после этого FAIL не было.

Private evidence относительно `local/goal623-stage1/`, prefix
`quality-native-final-independent-20261209-b89dfd61-`:

| Артефакт | SHA256 |
| --- | --- |
| `window-result.safe.json` | `3420c516b881b60ebec5fbfca04e7c36821e0dcfdff3be1f925cc87180c9610b` |
| `admission.safe.json` | `6e92f7c5f33898b28603f754f5a3b9645cdf13e758c8f0b9e6377f20e5bb34ac` |
| `native-analysis-result.json` | `bd130a1d5454deded208a2420a308a4659320ab181554c9361b7385ffe422701` |
| `replay-role-result.json` | `5ec288491777d861c86cbc49ff1ead64d45bfd681f7dace8a78ef0695ef781ef` |
| `owner-diagnostic.private.json` | `5a545a85142b4f6b8bee30fa222fb5a8e9a9535ba059f0e53cbf5c5ede9b25f6` |
| `conditional-owner-contribution.private.json` | `89d91cb3a57c4b828cae78788f18dcf8e4a25418d904defe0f1dda210d9b2724` |

Работа разделена по реальным причинам: passport field boundary — отдельная
адресная правка existing owner; прочие statistical/source-boundary ошибки
и конфликт типов требуют решения у существующего native source owner.
Полезность внешней LLM и сохранение бизнес-смысла ролей пока UNRUN.
Исходный FAIL остаётся первым результатом; будущий прогон после исправления
этого же набора будет SEEN, не новой независимой приёмкой.

### 09.12: решение пользователя о домашнем Office-полигоне

После уточнения RAM пользователь предложил домашний Linux R&D вместо
расширения Selectel VM; root принял этот путь. Существующий RAMresize request
больше не является следующим действием. Домашний Linux-стенд проверен
с актуальным host key/identity: Docker28.5.1/Compose2.40.3,4CPU,
RAMtotal5736,09MiB/available4427,29MiB, disk38,96GiB. Прежние QA2560+reserve576
помещаются без снижения caps или добавления памяти. Сохранён baseline15
соседних контейнеров; 1С/AGY mounts/networks/data не переиспользуются.

Домашний стенд подготавливается из тех же трёх закреплённых образов и source
snapshot; домашняя ёмкость не названа безлимитной. Для реального API остаётся
ограничение доступа из портала: временный штатный SSH transport сохраняет
конечного TLS hostname/SNI/CA, но это другой транспорт и он требует отдельного
readback. Новых GATE/public ports/платных вызовов/prod config changes нет.
Готовый Office workflow/workerinput/DOCX ещё **UNRUN**. Capacity receipt
`office-complete-contract-preparation/home-office-capacity.initial.safe.json`
SHA256 `19d4f0f9abb9bffda8e8f9c2dd93089bf36c14b2a3f8a2aea77b8f4f9c79114d`.

### 09.12: домашний полигон поднят; первый Office workflow — FAIL

Три закреплённых образа перенесены штатным Docker archive:11 частей/2,516GiB,
SOURCE/LOCAL/HOME SHA совпали. Containerd manifest IDs источника связаны через
native metadata с classic config IDs дома:GW760→9328,WUIa621→22da,Officeb4a→381d;
RootFS/platform совпали. Первый неверный precheck Config==Docker.Id сохранён,
архивы/daemon не переделывались. QA2560MiB+proxy64+reserve576=3200MiB помещается
в домашнюю RAM. Actual Gateway container прошёл HTTPS/SNI/CA через временный
SSH transport и портал; источник API622/SM838/unit681/env0a не менялся.

Run `aaaa6c1383b242c3a0e4f050a6fddad0`, native owner
`goal623-home-office71-20261209-082018`, завершился **FAIL**. Первый native
provider input сохранился полностью. Fixed parent вызвал run_sub_agent раньше
view_skill, и штатный owner отказал: сначала нужен published template Skill.
Worker не запускался. Затем parent follow-up остановился в обезличивании:
15 запросов NER вернули HTTP200, для16 ответ не captured. Текст16 содержит
23422 символа, context6 и denylist478; всего16 запросов/55534 символа,
один fixed provider call, paid0. Точный клиентский exception не сохранился.

Ограниченный журнал API показал worker8050 timeout08:23:28UTC в
Natasha/Yargy address enhancement. Это наблюдаемый processing timeout;
нет request-ID для строгой привязки к16 и доказательства KernelOOM/сетевой
причины. Контейнеры OOM0/oom_kill0; WUI peak1152,50MiB/maxevents214,
GW733,27MiB,Office61,91MiB. Причина не объявлена нехваткой RAM.

Собственные containers/network/stage/auth/proxy/tunnels удалены, File+Chat
DELETE200. Images/mounts/limits/restartcount15 соседей сохранены; StartedAt
одного1C-reference изменился ещё до app-run, причина неизвестна, наш stop
не выполнялся. Образы и архивы намеренно сохранены. Итоговый DOCX не captured;
71values/Filechecks/workerinput/render **UNRUN**. Это не готовый Office.

QA parent адресно исправлен: actual view_skill с полным успешным результатом
14941 символ, затем прежние prompt/71commands. Тайм-ауты и вход не сокращены.
Существующая диагностика включит error_class при следующем разрешённом запуске.
Source-only разбор выявил другую границу: top-level текст разбирает embedded
JSON, а тот же prompt в native delegate arguments уходил целиком в NER.
Исправление переиспользует прежний codec только для штатных delegate carriers;
native acceptance и повтор Office на момент этой записи ещё не выполнены.

Private evidence под `office-complete-contract-preparation/`:

| Артефакт | SHA256 |
| --- | --- |
| `home-office-qualified-image-identity.safe.json` | `5d0241d0696e676575b78d9b297fe8c8b1428500557b95c10a0d13e374868888` |
| `goal623-home-office71-20261209-082018/actual-home-outcome.safe.json` | `7bad5d7803fe112b229bd9df36698fafaa4fb7214d0f449e4040ceab840f63f3` |
| `goal623-home-office71-20261209-082018/ner16-critical-diagnosis.safe.json` | `b3b83c606271989e50c16d92f331f117e74cba3502bbdd4f5b1168096951b156` |

### 09.12: адресные source fixes и delegate JSON codec

В delivery branch перенесены sourcefield fixes8cf0/79ef/bbe9: явно подписанные
компоненты паспорта (включая OCR), inline company value и document reference
используют прежних владельцев и существующий morphology scan. Нового NLP-pass
нет. Sourcecandidate d586 прошёл native10 без skips/0,805s; native exit0.
Контроллер7359 ошибочно требовал OK последней строкой после systemd footer,
его exit1/raw сохранён; root прочёл10ok/nativeexit0/cleanup, повтор не запускал.
Это не финальное качество и не установленная версия постоянного API622.

Delegate codec b787/f5e3 использует тот же selector/validator для projection
и restore. Prompt/task/context/tasks[].prompt/description получают существующий
embedded-JSON разбор; private/unknown datafields сохраняют whole-value owner.
Одинаковые arguments у разных toolnames не выбирают последнее имя: при
неоднозначности действует generic path. На retained prompt sourceproof сохранил
712 исходных частей и точное восстановление carrier; downstream7 batches,
116 active strings, максимум4823 символа/965 в строке, без целого23422 prompt.
Реальное устранение worker timeout пока не доказано.

Две домашние попытки NoNN32 не исполнили тестов:385cea — SFTP absolute-path
ошибка подготовки,48aa — в runtime image нет pytest. Обе terminal/cleanupconfirmed,
tests0, NN/paid0. Вместо второго testenv используется существующий mandatory
active-ci: закреплённые LiteLLM1.105.1/pytest8.4.2/pytest-asyncio1.2.0 и
`python -m pytest -q deploy/litellm-anonymizer`. Это проверка кандидата, не PASS
по факту публикации. Следующий workload — ограниченная candidate projection
через тот же реальный API, затем full Office с исправленным QA parent.

### 09.12: API после delegate codec и второй Office workflow

На опубликованном a1ef32e mandatory CI330 SUCCESS: gateway256PASS,
detector rules170PASS; новые delegate/collision cases включены. Help71 SUCCESS.
Job148190886664/Run48271690114 сохраняет полные логи.

Реальная candidate projection через прежний DetectorClient/portalnetwork/GATE
к постоянному API622:7/7HTTPS200/TLS1.3/validspans,116 текстов, всего
7,975460182s, максимум2,892793595s. Read20/connect5/retries0/pool4/CA прежние,
whole23422 не отправлялся;7 тел/bodyhashes совпали с source rehearsal.
API source622/SM838/unit681/env0a/Main8038/Invocation8b4/два workers стабильны.
Controller отдельно прочёл SM filemanifest385631/Slovnet16c334/Navecf072708;
probe retained modeltree label не выдаётся за новую полную runtime attestation.
Второй Flask/modelprocess не запускался, paid0/prodconfig0.
Это completion этой работы после codec, не full Office/качество/общийSLA.

Managed e8a9d2bbaa82426c89b62f50336493b2 сохранил whole ABORTED:
docker rm вернул timeout8s уже после successful workload. Daemon завершил
removal; addressed read подтвердил exact container/stage/auth absent,
unitMainPID0/CGempty/inactive/dead, SSHclosed; дополнительныхNN/HTTP0.

Следующий full Office4d80215727d948a8b2fa73d05e8ec6bd,
nativegoal623-home-office71-20261209-094541, canonicala1ef/binding982ee304:
FAIL в child request-filter. Полный view_skill result прошёл, stock
run_sub_agent loop достиг native_anonymizer_permissions. QA observed_schema_roles
assert о claim каждой advertised approved Office definition остановил путь до
native_main/provider hook. Все3fixedprovider — parent, childprovider/input0,
OfficeCLIeffects0. Три parent before/after fullcontext_equalTrue.
34NNstarts/34HTTP200/78362allchars, total33,33394/max4,41532s,
error_classNone. Это не доказательство общего15sSLA.

Проблемная строка child не captured: observer assert стоял до append/write;
pipelineobserver также писал только после успешного await. Установить exact
missingtool по этому raw нельзя. Исправление capture order сохраняет assertion;
source-only реконструкция не объявляется actualcapture.

Private evidence B/ner16-candidate-api622-5d0c313a-projected-:
result.safe.json b8ee503c340de69d43ac9c14fc045c1b174afb32f24f4c613c78e58340d29789
run.safe.json ec739568dc38d1bc2475fadd607c039a6bae76994c7378b003d4bc59406046bd
cleanup.safe.json 62a38e645b55b38b2d26c187afae33a5e2b6f0e33cfc9ac091a13942643b2a97

### 09.12: actual child source-claim failure и native request-copy fix

Повтор eead54554b51408bab427a2d47488edd на том же a1ef с исправленным
capture-order повторил отказ. Теперь actual issuer row записан:14/14 Office
definitions не получили public claims. У всех совпадают native get_tools
closure/source, actor, chat/message, server/operation IDs. Разница flat
resolved schema и advertised function wrapper исчезает при существующей native
нормализации: контракт одинаков. Reject происходит в request identity gate.

Frozen stock isolate_request_state265–281 делает copy.copy(request), копию
scope и отдельный state; ModelRequestState545 использует новый Request.
Native get_tools closures уже связаны с исходным Request. Условие
bound.request is request поэтому отклоняло штатного ребёнка. RowSHA
afb3ece96be1ca677f8cae58cc1c531fed87f77c50fae75ccf16ff708adfe549,
outcomeSHA6d9cd18eb9a9fbe3f65dd06188e4e7f6b72fcd8b263305da24684e11726c2240.
Второй run также34/34HTTP200/3parent/workerprovider0/CLI0; cleanup подтвердил
stage/auth/3containers/network/tunnels gone и15neighbors без изменений.
Full pre-filter body по этому run не captured: stock pipeline['process']
держал раннюю utils.filter ссылку, которую middleware alias patch не заменил.

В delivery branch03b11825 (source3ebb9d77) исправлен только существующий
request gate: тот же Request либо exact Starlette Request copy с теми же
объектами non-state ASGI scope, ключами и transport callbacks. Совпадения
caller IDs/header bytes/application недостаточно. Native code, actor,
chat/message, derived schema и approved OpenAPI проверки сохранены.
Нового handoff token/registry/cache/core patch нет.

Targeted native NoNN на qualified home GW9328: nativeexit0, три новых и
десять прежних normal methods OK. Unittest Ran15/OK(skipped8): семь optional
converter subtests и один optional method не имеют трёх archived fixtures;
они не считаются PASS. Отдельно исполнен actual frozen isolate_request_state
fragment907847b5 над настоящим Starlette Request: полный native claim равен
исходному. Issuerraw30281015, package3cbd7a01, stocksource790de1a0.
Receipt SHA2ad392ada0eae16e38799aec4596798e7b9d16d41c87b97cb7937d952adefc6f
в office-complete-contract-preparation/goal623-request-copy-nonn-20261209-102230/.
Networknone/read-only/512MiB/CPU1/PIDs16/tmp64/native120; NN/API/LLM/effects0.
Owned container/stage absent, SSHclosed. Первоначальный local PyJWT missing
setup сохранён; пакет или отдельная среда не устанавливались.
Это component evidence, не исправленный full Office результат.

### 09.12: уточнение ablation и повторное использование company grammar

Предыдущая conditional ablation исключала весь SlovnetRecognizer вместе с
уже работающим независимым full_names блоком. По source append order и retained
ordered spans все восемь потерянных full PERSON имеются в grammar блоке;
это не доказательство необходимости neural Slovnet для этих восьми.
Все21 потерянное ORG употребление соответствует существующей полной
LEGAL_FORM+paired QUOTED_COMPANY грамматике. Ранее она сама не создавала result
без подписи, а document repeats требовал native ORG anchor.

Отключение neural компонентов всё равно не обосновано: unquoted/short names
вне b89 не покрыты; «Уважаемая Алевтина Игоревна» — также grammar/completion FP,
neural span начинается правильно после обращения. Нового grade/NN прогона нет.
В delivery branch0a8f75df/da5da6cf (sourcee79/8be5) существующий morphology walk
сохраняет inflected party caption и выдаёт обычный declared company field из
уже найденных quoted-company bounds. Подписанные private/outer values и Known
сохраняют владение; regex, model paths, scores, vocabulary и число NLP passes
не менялись. Четыре новых source methods пока требуют mandatory CI.
Оставшиеся precision FP и PERSON/ORG conflict не закрыты, ≤1% не заявляется.

### 09.12: полный первый stock worker input и numeric-index batching

CI331 на3f959bf6 SUCCESS:174 detector-rule tests,256 gateway tests и новые
три request-copy methods OK; help72 SUCCESS. Native ea92d927486b4a9797f58bbdaa88b2f4
на этом кандидате подтвердил14/14 Office public claims. Первый полный worker
input captured: guide14941chars один раз, selected worker system один раз,
71 исходная команда совпала с frozen source (canonicalSHA32cd3d13…);
14 Office schemas before/after равны, все четыре contexts reconstruction equal.
Это actual input, в отличие от прежних source-only реконструкций.

Прогон остановил fixed QA provider: native_office_source_file требовал
неизменные English display labels «Original native File ID» и «Download original
DOCX». NER заменил слова native/DOCX, а actual UUID и native content URI сохранил
(четыре occurrences). AssertionError вызвал последующий disconnect/500;
это не потеря контекста или NER outage.1workerdispatch/3parentdispatch,
OfficeCLIeffects0/DOCXnotcaptured/71filechecks/renderUNRUN. Все112NN вернули200,
108194chars,total54,827s/max6,602s; это не15sSLA acceptance. Cleanup подтвердил
own stage/auth/3containers/network/proxy/tunnels absent,15neighbors unchanged.
OutcomeSHA e69177524443e4562dff0df3ad5b49fc061649fa8d195545f7005298850dea8f.

Разложение112POST:7parent1+12parent2+78worker1+15parentdrain.71workerPOST
соответствуют отдельным XPath values с contexts1…71 из guide JSON map.
API622 field-role owner не придаёт числовым индексам семантики поля.
128HTTP cap не повышен; guide, команды и значения не сокращены.

В01f53e24(sourcef132fba4) существующий _strings сохраняет ближайший semantic
context через numeric object indices и arrays. Настоящие text fields по-прежнему
задают свой context; key PII scan и value NER сохранены.14 source-only cases
проверяют в том числе INN/address/bank/order ancestors, PII в XPath и restore.
На actual worker payload baseline точно воспроизводит78retainedgroups;
candidate даёт7real DetectorClient MockTransport jobs, сохраняя52retained deny
values, весь body/guide/71commands+XPath/14Office schemas и exact reconstruction
по retained actual spans. Это component evidence без новых NN/HTTP.
Projection/reassemblySHA20689cf5bba0ab677a4ef8d2cf561b264281414ef4d4e4bf5e55544bffbbaf2e;
candidate receipt8792dcaa855383a7d3c29753939236650cd7b19587b581d49acd041f6f203498.

Private QA parser теперь выбирает unique typed UUID/native-content-URI pair
в actual native Skill frame, с foreign/ambiguous denial; mutable display labels
не являются authority, secret Session map не читается. Actual payload и11
negative cases прошли source rehearsal; File owner/blob/template checks сохраняются.
Privateproof1846da7d/parsediff97f3cda3 остаются в local/, не в repo.
Полные восемь worker iterations, реальный файл и render ещё не приняты.

### 09.12: SEEN b89 после source fixes — качество всё ещё FAIL

На3f959bf6/native6manifest4246a7411ef214e3e12d5c59b1a4beea5e3b260913752d2342bde9cae19d9fe0
тот же frozen b89 прошёл capture→nativeSM838+Slovnet→replay, все phasecodes0.
Ordered десять capture bodies совпали с FIRST. Scorer/gold/weights/thresholds
не менялись, selected API622 не обновлён; isolated Flask/test_client не является
HTTPS/SLA/employee acceptance. Whole controller exit1 означает actual gradeFAIL.

| Тот же frozen набор | FIRST372 | SEEN3f |
| --- | --- | --- |
| Полностью скрытые значения |120/121|121/121|
| Явно подписанные |42/43|43/43|
| Identity |78/78|78/78|
| Extra alnum из3895 |159=4,082%|100=2,567394%|
| Изменённые negatives из70 |4|0|
| Exact restore |10/10|10/10|
| Compatible marker type |119/121|120/121|

Все11subjects покрыты/no crosses; все30ORG+41PERSON имеют полные целые markers.
Оставшиеся100extra — subset FIRST159, новых extra positions нет:
51role-caption+40heading+9salutation. PERSONd08[304:333] всё ещё имеетORG marker
(27alnum). Это не доказательство понимания ролей внешней LLM. Порог≤1% не пройден;
модели не отключались, residual words не объявлены trusted/allowlist.

Первый SEEN capture завершился143/SIGTERM60s без stdout/stderr и не дошёл доNN;
место timeout неизвестно. Попытка r2 включить существующий timeout-stack
остановилась до native на replay-only admission assert. Разрешённая однострочная
правка existing caller997dd865→490d207210846101ddf455bbdcc360b263eb38d9aa4feeb54daadd60b3e4f48f
допускает flag для capture, сохраняя60/90/90/shared270/caps/core0/ABRT.
origin_components=False, shell-chain ветка не менялась. r3capture52,015s и
replay75,406s завершились безABRT. Это observability change, не установленная
причина первого timeout. Все первые FAIL/raw сохранены, нового scorer/model
тюнинга после результата и новых повторов нет; own resources cleanupPASS.

Private prefix quality-native-seen-b89-3f959bf6-20261209-r3-:
replay-role-resultSHA695fa352c86b90e8990f520f71f0868cbd3aa3cbbaa1c501abc400b01c6fa2aa;
nativeanalysisSHAff85f4c05d20fb3a9cd33df13cd0a10f4fcf1568505f06f9ad4653aced47f0cb;
sourcecomparisonSHA620332ff744744d29f51443cd06a033f134ba000ebb64c6f0cc58396f7e67b38;
windowSHA4cd44f0f3a98b19f941d766aeb3b0d475d00cbfdfb81a147b24eca2b35f32f5a.
Все десять corpus texts не содержат JSON delimiters; новый index-context fix
не затрагивает этот plaintext путь. SEEN остаётся измерением3f, не новым grade
для последующего кандидата и не независимым PASS.

### 09.12: actual stock child и разрыв допуска ответа перед командами

CI332 для14d31949 SUCCESS:270 gateway tests,174 detector-rule tests,
38 context unit methods (включая три новых request-copy); help73 SUCCESS.
Изолированный native Run6a522fdf2e304b53adb6b92197ec1cd0 на этом кандидате
завершился FAIL. Три настоящих worker dispatches сохранили все14 Office tools,
полный14941-character guide,71 исходную команду и native File UUID/URI;
все шесть полных contexts reconstruction equal.59/59NN HTTP200,
167510chars, batches7/12/7/8/10/15. Первый worker использовал7POST вместо78:
numeric-index изменение подтверждено на actual native input.

Первый сбой — KeyError(chat_id) в private real_office_effect перед вызовом
исходного исполнителя. Проверка ожидала top-level utility chat_id/id и один
child, тогда как stock Tool использует metadata и несколько utility sends.
Последующее переполнение bounded socket capture — вторичный сбой, не причина
первого отказа и не NER outage. OfficeCLI effects0; готовые DOCX/PNG не captured,
71-file checks и render UNRUN. OutcomeSHA
058a159cdfe09f867e5f15a153d867f88c0747ff2bbb6644674ec36e54f158f7.

Исправить только QA lookup недостаточно. Stock generate_chat_completion с
bypass_filter=True возвращает choices/tool calls напрямую, обходя существующий
provider_response consumer #630. Cost Filter поэтому исключает sub_agent из
saved_checkpoint. В SQL retained run есть только parent receipts/protocol calls;
неизменный office_protocol_committed для child возвращает False. Gateway recorder
зависит от checkpoint producer, а raw_sdk снимается до guardrail: отсутствие
child в этих записях само по себе не доказывает отсутствия carrier в served ответе.
Его terminal/checkpoint/receipt пока не captured. Actor/root/model/14-schema
scope worker сохранены; upstream scope loss не установлен.

Следующее изменение готовится в maintained community Tool source на закреплённом
63310704483845c46b9ddbb65885f70938ac909e с обычным release builder: вызвать те же
#630 filter-selection/response helpers после utility response до возврата choices.
SQL admission остаётся у существующего Cost Filter/native receipt owner.
Saved checkpoint разрешается только для реально установленного квалифицированного
consumer; caller flag не является полномочием. Новый parser/writer/protocol/core
package не добавляется. Это направление реализации, ещё не принятый runtime.

Cleanup подтвердил отсутствие собственных stage/auth/трёх containers/network/
proxy/tunnels/listeners;15 соседних containers сохранены. Первая raw comparison
с различием порядка Mounts сохранена, нормализованная сверка использует те же
снимки. CleanupSHA337a632208042aa71558ef22ba7ed4478141a021ddb38303b1386b5c1639103d.
Полный продукт, Office-файл и обычная пользовательская приёмка остаются открытыми;
рабочий портал и production privacy не менялись.

### 09.12: источник оставшихся лишних замен — raw recognizers

Read-only разбор тех же retained SEEN intervals не нашёл расширяющего бага
coordinator. Из100 лишних букв/цифр91 уже покрыты raw spaCy/Slovnet spans:
51 — подписи сторон,40 — заголовки. SourceFieldContextEnhancer их не расширял.
В d08 модель вернула «Перевозчика Ольхову»; разбиение на границе полного ФИО
не добавило покрытых позиций. Сохранённые scores0.85 — default/constant adapters,
не neural probabilities. Повышать порог как будто это вероятности не обосновано.

Остальные9 — обращение: Natasha1.6.0 MAYBE_LAST/FIRST/MIDDLE принимает
capitalized обращение как сам Name.last. Extractor использует match.span,
completion лишь сдвигает окно; доказанной более узкой готовой границы нет.
Исторический strict-LAST сохранял ошибку и терял unknown surnames. Словарные
исключения, удаление recognizers и новая source adaptation по этому разбору
не внедрялись; новых grammar/NN прогонов не было. ≤1% остаётся открытым.

Старый результат10.693883s относится к GLiNER UINT8.
Существующий [отчёт04.12](../2026-12-04/GOAL623_READY_UINT8_RESOURCE_GATE.md)
фиксирует42/45 на трёх seen-docs,0/3 пропущенных aliases исправлены. На X5670
без AVX/AVX2 даже CPU4 дал медианы5k/25k6.154/31.659s (не p95); текущий b89
не измерен. Artifact615a7a36… и historical factory сохранены; текущее remote
наличие assets не проверялось. Это не готовое решение precision или API SLA.

### 09.12: конечный native paid-plan — известные пределы и остаток

Bounded readonly GET/source inspection связал Terra/Luna с прямым официальным
OpenAI Responses endpoint; retries0/fallbacks absent, compaction off. В текущих
profiles parallel_tool_calls=false ещё не установлен. Source stock6331070
допускает12 loop requests, final request и optional tools=None fallback:
14 completions на child в этой ветке. MAX_PARALLEL_AGENTS1 ограничивает batch,
а не общее число children. Условный native candidate parent iterationsN6
с parallel_tool_calls=false у parent/worker даёт максимум91primary completions
и588000output tokens при прежних12000/6000 limits; параметры не применены.
Ordinary41 emitted input ещё требует rehearsal; technical71 его не заменяет.

Native failclosed reservations и per-key max_budget существуют. Однако success
settlement LiteLLM1.105.1 выполняется через background logging queue после ответа;
serial provider execution не ограничивает число незавершённых settlements одним.
Поэтому «balanceB плюс один запрос» не доказан. Optional cache-write cost-map
entry не доказывает включения такой опции. Employee Terra, service Luna и
возможные search/retrieval charges требуют совместной явно согласованной границы.
Нового wallet/controller не добавлено; model calls/paid/config changes0,
SSH закрыты. Исторический$1 не является новыми расходными полномочиями.
Private refreshed planSHA39a6fe8f… и overshoot source assessmentSHA9a19ca32…
сохраняются в existing finite-plan record; whole-task quote и полезные настоящие
Office/Research ответы остаются открытыми.

### 09.12: changed stock consumer — NoNN и найденная обязанность checkpoint

Maintained-source adaptation добавляет17строк/убирает2 против6331070 и
собирается прежним release builder; generated Tool вручную не поддерживается.
PatchSHA721c99a4c591f211d693a94f94d27f41d959bc0bad8fd4c4869edbede872c429,
maintained result GitLF6adbafa7ab0c5a3de5ef5efa5181aa15587eb488130a95d7e77fc47422e699ff.
Native helper квалифицирует cached original Tool/send code, передаёт фактические
mutated sent_body/metadata/UserModel тем же #630 helpers и допускает choices
после existing receipt/checkpoint writer. Явный native protected=False при
globalON и полный OFF сохраняют прежний response object. Неизвестный consumer
не получает saved checkpoint; caller flags полномочий не добавляют.

Первый meaningful native NoNN7ef4f8c24c9d4135ac597558056d6f4c выявил дефект:
подписанный terminal без packet и checkpoint digest принимался, хотя проверенный
исходящий запрос требовал saved_checkpoint. Пять из шести методов прошли,
именно checkpoint_absent FAIL дошёл до условного следующего effect-step.
Обязанность теперь удерживает existing bind/persist owner из verified issued
claims: входная квитанция не может снять её отсутствием обоих полей.
Server-side execution receipts продолжают использовать прежний progress writer.
Нового receipt parser/SQL writer/core patch не добавлено.

После исправления source package
d31235e28858ddb8099e3837d608d6c884b3c32ae6247712eef1c229c0f394b1
в exact WUI22da/no-network container прошёл6методов за6.491s, без skips.
Сценарии: actual maintained send→те же metadata/dispatched body/UserModel→
#630 helper source→реальные Cost/native HMAC/checkpoint functions; JSONResponse
type/status/headers/background; OFF/native skip; missing filter/scope;
foreign actor/root/call; terminal/checkpoint/SQL failure и prior progress.
Хранилище Chats — existing CompletionContract fixture: это не real SQL,
JWT auth, Office executor или full worker acceptance. Provider/NN/HTTP/paid0.

Receipt53e757b612766df326970facc20ce8983fabc246b7caee8aa7dd43b2374873b3;
пределы1GiB/1CPU/PIDs32/tmp128MiB/native120+5/absolute150/managed180.
Own unit inactive/MainPID0/empty cgroup, container/stage absent,15neighbors
сохранены, SSH закрыты. Оба ранних setup FAIL (синтетический test key и readonly
AgentRequests property) и первый meaningful checkpoint FAIL сохранены.
Принятые шесть NoNN cases повторно не запускались. Перед полным Office-прогоном
остаётся привязать private observer к настоящему producer и аутентифицированному
Request; protocol-commit gate сохраняется. Рабочий портал не переключался.

Дополнительный source review выявил границу первоначальной квалификации:
наличие patched Tool в общем cache не доказывало, что текущий sub_agent вызвал
именно его send. Финальный кандидат475482d3 добавляет request-local lifetime
binding фактических Request/metadata/send-function/current Task на время
существующего send; finally удаляет привязку. Cost preflight требует её перед
dispatch. Новый registry/protocol/state owner не создаётся; OFF не требует
квалификации. Нет active send, copied чужой Request, другая metadata/Task
с тем же cache не получают допуск. Verified root/call/producer checks сохраняются.

Changed6 NoNN methods на package895611fc4f5c292bf8f51c134e22739fc199243e0182e4f85f89dea736d00cb1
прошли4.301s без skips; receipt81d1cefc37cd6fd2b24da9b4957ceda52f54d470bff92f5dfb73ca70dc04f2c1.
Это тот же explicit Chats-fixture scope; реальные SQL/Office/HTTP/NN/paid не
заявляются. После send binding отсутствует; все свои ресурсы удалены,15 соседей
сохранены, SSH закрыты. Два focused checkpoint units отдельно проверили
missing obligation и настоящий valid checkpoint→admission→execution receipt
merge с сохранением packet/prior progress (2PASS,0.058s). Первые неверные fixture
ожидания сохранены; дополнительного общего тестового контура нет.

Финальный maintained result GitLF650478c24806a394f3e5baf52498e827b72d2ffc370dd450856727e46b60422f,
generated GitLF9d183fb037bd7f7a7b527c79fce7e51512ed73133e090cf4209d45e07a54515d;
code pin885fbdd7add2a354198f17c9c0e69ae910068cd34538a7fd6867a221a6ba4469.
Public patch использует native Git U0;SHA
ee209f5025b9d068e98561fb0135b3c61b68225e5f8ae44ced9dcdaa4888f226,
apply/reverse-check с --unidiff-zero приняты. Форматирование U0 не меняет
runtime bytes или принятые6cases. Исходный U3 whitespace FAIL сохранён.

### 09.12: actual ec1 остановлен до worker; проверка переведена на native loader

CI333 дляec1e58d0 SUCCESS:gateway270/rules174/context38 (8 прежних optional
skips), help74 SUCCESS. Разрешённый actual Runce3a722ba8ad4df29d74d4f6ed27eb77
(132250) завершился FAIL. В13:26:37UTC Cost.request отклонил
anonymizer_delegate_response_unqualified на stock next_form до worker dispatch.
Parent provider3/NN34из34HTTP200; worker provider/child inputs0, Office attempts/
effects0, DOCX/PNG NOT_CAPTURED, File71/render UNRUN. Три parent issuer rows
имеют office_definitions0: их missing=[] не доказывает14 Office claims.
Child issuer до проверки14schemas не дошёл; прежний114714 child PASS относится
к своему запуску. Это не full runtime PASS по NoNN/CI.

Source replay изолировал ровно отличие compiler flags: native
plugin.load_tool_module_by_id выполняет exec с future.annotations. Request,
metadata, Task, cached owner и send-global checks TRUE; co_flags16777347 вместо
importlib131. Нормализация ASGI origin или ослабление Request authority не нужны.
Actual native code digest50a6ec15643f8bbabc8eb9bd0858f5c5af587df35d754f90130e212efa5e38e8,
а первоначальный885f соответствовал importlib. Ранние предположения о Request
copy/extra_params не подтвердились. Source receipt23f21e972836daab5c13ede03ed964ae0531829b4abf26c4a1bdd28ff1d941a6.

Минимальная поправка8491c33f меняет точный pin и переводит existing NoNN fixture
на настоящий plugin loader с fixed DB-content leaf. Maintained Tool/patch/
generated body не меняются, compiler flags не игнорируются. Actual native
компиляция допускается, importlib-компиляция отклоняется; остальные gates прежние.

Повтор affected6:5 методов прошли; первый метод прошёл native admission, но
дополнительная negative assertion ошибочно сравнивала итоговый effects1 с0.
Исправлен только тестовый before/after счётчик, затем повторён только этот метод:
PASS5.745s без skips. Все6 distinct methods пройдены; оставшиеся5 не повторялись.
First bookkeeping FAIL c5f08e7d… сохранён. Последний native receipt
baa494319c6b32975f5631820ac3e1589ac6ef7e60610be0ffab2fea323bf524
относится к одному методу; scope по-прежнему Chats fixture, не real SQL/Office.

Первый actual run.safe SHA2883865b166bf815146fa21054ecd28eb6e7709adb4b558a9b6e096e49d1a747;
полная уборкаa1cd99c680bbc614e436c0c52a6b81d77fd2a8fa4629d9b0970c2845075e46f7:
свои stage/auth/containers/network/proxy/tunnels/listeners отсутствуют, SSH закрыты,
15 соседей неизменны. Offline NoNN resources также удалены. Новый полный NN-прогон
не выполнялся; production OFF, actual Office-файл и весь продукт не приняты.

### 09.12: первые реальные Office effects и роли typed live result

После CI335 SUCCESS на85fffddb actual Run1cf84e0bcefb47e382da83023f21c340
(134938) выполнил load_officecli_skill и inspect_office_document. Перед каждым
effect прошли current producer/actor/root/auth/callID, gateway binding и native
SQL receipt/checkpoint checks. Child14defs выданы в3 непустых issuer rows;
guide1def — отдельно. Parentdefs0 в эти результаты не включены. Provider5=
parent3+worker2, childdispatch3. Пять завершённых contexts reconstructed equal;
у failed pre третьего worker нет after/provider dispatch.

Первый отказ: API622 NN39 распознал literal JSON keys totalElements[0:13] и
formFields[0:10] как ORGANIZATION, score0.85; recognizer name не captured.
Raw spans впервые появились на этом json_key запросе. Это технические поля
actual inspect result и следующего input[5].output. Machine-key guard остановил
отправку; apply/CLI workflow/DOCX/PNG/File71/render UNRUN. Run.safe
352939862c86e2e28c4288fad01ddadea84526a8733048cefb9899bd14213a2a;
firstcausece270a96c668e750266719f3ce1510c1b83b17d5cf8f014494eb6c3172daf732.
Cleanupf8849e805076b008eaf1e52ce1d8a770c9a564593af6cf84c0e53fdd886744b8:
owned0,15neighbors unchanged, SSH closed.

Existing OpenAPI DocumentInspectionResponse уже содержит typed
OfficeCliWordTextEnvelope, $id urn:officecli:1.0.152:word:view:text. Existing
guard/record/HMAC/response_roles owner не требует нового DTO или словаря ключей.
Однако native_history_context искал signed execution только через saved child
output slot; stock loop хранит этот результат в live messages. Postinspect
execution SQL не был captured: его сохранение в134938 не приписывается.

Кандидат2ec8e6a3 добавляет17строк в тот же history owner: только active qualified
stock consumer, verified actor/root/producer receipt, unique live call/result,
exact name/served arguments digest/result text SHA и protocol binding.
Существующие File owner/blob/stage/source/schema checks сохраняются. Затем
используются прежние signed response_roles. Другая/повреждённая/неоднозначная
пара не получает доверенных ролей. Lazy imports перенесены после уже имеющегося
no-active earlyFalse; authority не расширяется. Full messages не меняются,
word/key exceptions, новые parser/state/writer/protocol не добавлены.

Scoped NoNN4 пройдены раздельно:2existing methods в143950, negative method в144211,
positive method в144454 (16.476s, no skips). Actual Core get_tools/get_updated
используется с исходным namespace/code7f1, fixed external leaves; настоящие
guard→record/HMAC/native Chat storage methods работают с fixture storage.
Typed roles восстанавливаются для actual retained inspect result; inactive
caller denied, все messages неизменны. Keys totalElements/formFields отсутствуют
в key-NER, все непустые actual element.text по-прежнему присутствуют в text-NER.
Это source/component evidence, не real SQL/File/auth/NN acceptance.

Setup/import/layout/SQLite ошибки и неверный test вызов _strings сохранены;
source/authority/ожидаемая защита ради них не ослаблялись. Принятые методы не
повторялись. Final positive receipt
e5d25f56de78e207afa3d1f5c54159cdd0a71171a63adf8de7b902e39ee3239a:
свои unit/cgroup/container/stage отсутствуют,15 соседей сохранены, SSH closed.
Production OFF; новый полный NN-прогон и готовый Office-файл ещё впереди.

### 09.12: проверка typed Office result на полном ходе

Следующий полный запуск на опубликованном543dbce1, RunId
3cfdaf6344ac4345b4fdc50d2026b0b4 (150010), подтвердил исправление live history
на фактическом пути. Выполнены load_officecli_skill и inspect_office_document;
перед каждым прошли текущие actor/root/producer/auth/callID и сохранение
receipt/checkpoint. Четыре SQL snapshots до/после двух выполнений подтвердили
signed office_response, response_roles и schema_id. Следующий worker получил
inspect trusted_inputs с точными File, source48b, textSHA и схемой
urn:officecli:1.0.152:word:view:text. NN39 больше не содержал totalElements и
formFields. Это новое наблюдение не заполняет отсутствующий postinspect SQL
старого134938.

Child получил14 Office definitions в3 непустых issuer rows; guide1definition
проверен отдельно. Provider5: parent3 и worker2; пять завершённых контекстов
восстановлены полностью. Записано74 NN обращения. Следующий pre остановился
в Session.mask_known: одной исходной форме соответствуют несколько меток.
Failed context начинается с4027d5e1; точная форма и происхождение соответствий
ещё разбираются по сохранённому состоянию. Произвольный выбор одной метки или
исключение слова не применялись. Apply, CLI workflow, итоговые DOCX/PNG,
File71, локальный render и Word F9 остаются UNRUN.

Запуск завершился с отказом, повтор не выдавался. Run.safe SHA
3f0d80d9e425dbceb9454bfb304a86e8a6a8587200955aee67b0f43387910cdd;
final-neighbors-cleanup.safe SHA
520b46dc09f8bc2a56afb2b0d6232f27bb3e27ee039968645f4d12455ad5bc19.
Свои контейнеры, сеть, staging, proxy, tunnels и listeners убраны;15 соседних
сервисов сохранены, SSH закрыты. Production OFF; готового Office-файла нет.

### 09.12: продолжение обычного API и исходное HTTP body

Новый срез использует настоящие ответы первого запроса как историю второго:
текст, typed Tool JSON и возвращённые call IDs. Он дополняет прежние57 проверок
четырёх независимых one-shot запросов, которые продолжение не доказывали.
Существующие fixture и phase расширены без нового runner или runtime route.

R1 (b697e10f947444f89d3e8606484ba14b) остановился после первого HTTP200 на
отсутствующем QA import MARKER. R2 (620b07b801ba4afcb7a1e47d175f52c1)
дошёл до первого round2 HTTP200 с полным контекстом, но fixed provider принял
последнюю служебную system-инструкцию за последнее сообщение сотрудника.
Исправлен только выбор последнего conversational/tool item в существующем
fixed leaf; все system/developer инструкции сохранены. Эти первые ошибки
измерения не переименованы в ошибки продукта.

R3 (52a60891c6254cb4a9756a93b9894e86) выполнил4 seeds и5 продолжений
(3 того же режима,2 со сменой модели), сохранив typed result, IDs и полную
историю. Provider503 и previous_response_id отказали. Однако opaque history
дошла до11-й попытки provider и была остановлена cap10. Пустая запись этой
отклонённой попытки не означала provider0. Исходный caller body содержал9
сообщений и encrypted reasoning; к первому Cost.request уже осталось8
сообщений без opaque output и tool result. Native middleware вызывает
strip_reasoning_details до Filter при отсутствующем/другом assistant.model.

Изолированный runtime candidate5427569f на543dbce1 меняет существующего
владельца API permissions. После прежних auth/context checks, только при
response_barrier, он декодирует cached bytes того же native Request.body()
и применяет прежний opaque walker к исходному и effective body. Request.json()
не подходит: его mutable cache уже связан с изменённым form_data. Ошибка
чтения/декодирования закрывает отправку; OFF не читает body. Новых core patches,
middleware, state, model или преобразования истории нет. Девять focused tests
на настоящем локальном Starlette Request прошли; локальные версии сами по себе
не выдавались за доказательство установленного native getter.

R4, RunId6b9a1425caa04717a50a5ce92e4094e0 (150924), подтвердил native путь:
12 HTTP cases,10 provider calls,9 успешных операций. Пять actual continuations
сохранили все9 caller messages, полную tool schema, тексты и typed JSON;
штатная privacy system-инструкция добавлена отдельно. Все пять сопоставлений
с фактическим входом guard прошли. Opaque replay получил HTTP400 с точным
anonymizer_api_opaque_history до issuer/provider: original9/opaque1 совпал
с caller, effective8/opaque0, provider0, response admissions0, issuer-after
отсутствует. Actual Starlette1.8.0 Request._body существовал до наблюдателя
во всех12 случаях; getter source SHA
86da15ffa9b425831728bde97a8d56f5f80156dfa701ff1aff891e0882820454.

При этом whole wrapper остался FAIL/exit1: QA требовал literal error,
а штатный HTTP400 использует detail. QA-only fdb01d05 принимает exact opaque
code только в opaque-ветке; status, provider count, отсутствие admission и
оригинала, последующая exact history/code проверка сохранены. Replay изменённого
существующего блока на трёх сохранённых отказах дал5 assertions PASS.
Нативного повтора не было. After-loop final Chat SQL, отсутствие server Tool
artifacts и aggregate assertions не выполнены: whole-phase PASS не заявляется.

R4 outcome SHA1c013c9ea64a88d3c71aa081a3153d9b146bd44171bb91a7ae13639d6d7d38fe;
observer replay SHAca5fb5da1e96fbacd0547ebaf52085fe8a296c0b70a708feeb712fe2d6cdd6fa;
raw run SHA3b0f36204a644554c00802dff15bd9881fe2dd9f3f3ac156f4dba269e0ee92a6;
native report SHAf707336889eb0d21065c8457b7d69ebe4f5b243aa3d56c5487fccff5ec2b7c78.
Исходные R1–R4 FAIL сохранены. Свои native участники и stage/auth удалены,
12 evidence SHA совпали, listeners/tasks закрыты, API-key rows неизменны,
15 соседей сохранены, SSH закрыты, managed active/pending0. Real NN, embeddings
и расходы0. Это изолированный кандидат: рабочий API622 и production не менялись.

R5 на том же runtime и QA-only fdb01d05 был запущен для оставшихся final SQL,
artifact и aggregate assertions: RunId6149516af0f9401f99001b7f221e670b,
tag151735, prepared5e9580c3/argv3df5c2ba, deadline15:24:45UTC. После смены
сеанса в15:57UTC локальные run.safe, native report и provider capture обнаружены
с NUL bytes. Результат и завершение участников на этой точке неизвестны;
истечение deadline само по себе не считается завершением. Исходные повреждённые
файлы сохраняются. Восстанавливаем состояние того же запуска через native
owners, повтор не выдан. R4 и прежние scoped результаты этим не заменяются.

Восстановление R5 завершено без повтора. Exact Windows Job object отсутствует
(OpenJobObject/GetLastError2), active handle и python/ssh процессы отсутствуют;
Windows LastBoot15:49:40 позже запуска. На HOME также зафиксирован новый boot,
своих R5 containers/network/processes нет. Причина перезагрузок не установлена.
У15 соседних контейнеров сохранены IDs, но StartedAt изменились: историческая
неизменность не заявляется, соседние сервисы при восстановлении не менялись.

Удалось сохранить10 удалённых evidence files и61 source file в новый закрытый
recovery-каталог; повреждённые локальные оригиналы не переписывались. Existing
supervisor owner сверил полный текущий remote/local SHA map, отсутствие auth
и удалил только exact own R5 stage. Remaining0, stage/auth отсутствуют,
SSH закрыты. Outcome SHA
ce331970d8726244c0cbf1899a4aedfb90e5b24929702b78118ef3c0fadecb68;
recovery manifest SHA
b71c772e6f47a88a0e7e50ed17af4d8f54e5753f1957b8248913fab2c8821e7e;
finish receipt SHA
d1431e36058142725f4428d7dff06b18221993e60efe061d247ef4dceed05cfc.
Исторический результат R5 остаётся UNKNOWN: final SQL и native aggregate
assertions не доказаны. Восстановленные provider10/logging9 не заменяют их.

Пять API source commits интегрированы в каноническую ветку: runtime0066771f,
QA b64f1a2f. Все четыре затронутых source/test файла совпадают с изолированным
fdb01d05. Основание runtime-исправления — scoped R4 и9 focused units;
whole-phase API, качество, готовый Office-файл и весь продукт не объявлены PASS.

### 09.12: точное происхождение Office ambiguity и локальный кандидат

Сохранённый failed pre воспроизведён без внешних вызовов на тех же22 payloads
и raw responses (batches38–59). Checkpoint до запроса содержит151 значение и
4 raw calls, неоднозначностей в нём нет. NN55 впервые выдаёт словам «Заказчику»
и «Сторон» разные LOCATION/PERSON spans. Score0.85 задан detector.py как
техническая константа, а не вероятность правильного распознавания.

Первый отказ относится к свежему результату inspect_office_document,
call_workerfirst1, officecli_result.data.elements[18].text. В параграфе4.4
два вхождения «Заказчику»: второе уже заменено на PER, первое пропущено NER.
Закрытие известных значений на первом вхождении встречает глобальные LOC и PER.
Это новый текстовый scalar, а не восстановление прежнего provider wire:
повтор signed protocol сам по себе его не исправляет. Обе исходные пары меток
и первые setup/replay FAIL сохранены в приватных материалах.

Source candidate70fe0a90 меняет13 строк Session и4 строки guardrail. Только
закрытие свежего protected=False/kind=text поля после prepare opts in:
при нескольких глобальных кандидатах пересекает их с уже выданными тому же
scalar метками. Нужна ровно одна метка для того же точного исходного значения;
при нуле или нескольких обработка отказывает. Старые типы/значения/метки
не удаляются. Default, protocol, raw_calls и URL callers сохраняют прежний
отказ. Маркеры, пришедшие как исходный пользовательский текст, prepare превращает
в literal и они не дают права выбора. Списков исключённых слов и приоритета
entity types нет.

34 context tests PASS. Повтор всего ранее упавшего pre завершился на тех же
22/22 payloads/raw responses без расхождений: свежий Office JSON восстановился
точно, checkpoint151 и4 raw calls неизменны, все32 выданные NER метки сохранены.
Output SHA6e5c6dba334daadfe3603f795bf8f7b6c999418748d566c9c1e73130a5dcf8b6;
retained-ambiguity-candidate.safe SHA
c6b15b0ea52e5567f175fd8a1318f023617416b09c30b7ae376be5f4552a351d.
Две глобальные неоднозначности и ложные semantic NER types остаются: это
обработка повторов свежего текста, не precision PASS. Numeric integration
локально не собрался без litellm; установки/NN/native launches не выполнялись.
Нужны интеграция, обязательный CI и последующий полный Office результат.

### 09.12: CI337 выявил старые Cost Filter HTTP fixtures

Обязательный CI337 на3174dcf6 завершился FAIL в job148446426850. Три старых
CostFilter API tests передавали SimpleNamespace Request без body getter.
Защита закономерно отказала с anonymizer_api_return_context; ожидаемая ими
положительная выдача или opaque error не достигалась. Предыдущие gateway270,
rules174, context38 (8 optional skips), receipts25 и другие выбранные suites
прошли. Runtime не ослабляется: исправляется форма входного запроса этих
существующих tests. R6 preparation остаётся HOLD до зелёного обязательного CI.

Fixture fix2038aa76 меняет только test_cost_filter.py (14+/2-): API invocation
получает настоящий Starlette Request с байтами, закешированными до Filter;
прежние app/state/auth/metadata/producers сохранены. Те же7 выбранных обязательным
CI методов прошли локально,0 skips,0.200s, в существующем provenance venv с
настоящим native model_ids helper. Runtime/ожидания тестов не менялись.
Первая import-only попытка глобальным Python без jwt сохранена; установки
пакетов и повтор9 ранее принятых API units не выполнялись. Receipt SHA
17f36564862701d086ee297cde6b0456b6537d76b51ef850433658a9aff69a18;
log SHAf76e91c0e9d396e8ffff7faad89fc353a4e590aa26393c9c51d83627c6d333a0.
API fixture и Office local-scalar candidate интегрированы вместе; их затронутые
файлы совпали с проверенными исходными commits. Следующий обязательный CI
проверяет общий кандидат; native API/Office окна пока не запускались.

### 09.12: общий CI338 и полный bounded API continuation

Опубликованный4ac71dea прошёл обязательный CI338, run48347173485,
job148457360227; логи прочитаны. Gateway275, detector rules174,
budget context38 с8 optional skips, receipts25 и все7 CostFilter tests прошли;
help79 также SUCCESS. Файлы обеих интегрированных правок совпадают с проверенными
isolated commits. Последующие native окна использовали этот неизменный source.

R6, RunId4d0f025559a848e0ac05b96a2e01e008/tag163010, завершил весь
подготовленный API continuation срез:12 records,8 continuations,10 fixed
provider requests,9 разных успешных ephemeral operations,174 checks.
Все пять положительных продолжений (3 того же режима,2 со сменой модели)
сохранили полные9 исходных сообщений, tool schema, text/typed JSON и реальные
call IDs первого ответа; фактический вход guard восстановлен полностью.
Opaque HTTP400 с точным кодом отказал до issuer/provider0/admissions0:
исходные9 сообщений/1 encrypted item против normalized8/0. Все12 Request.body
были cached до наблюдателя и совпали с фактическим запросом caller.

Теперь выполнены и финальные assertions: independent Chat SQL не изменён,
server Tool artifact отсутствует, API-key policy и строки ключей неизменны,
HTTP task/listener/port закрыты, shutdown_error=null. Native и managed exit0,
cleanup confirmed, end processes0. Supervisor сохранил и сверил все12 evidence
files, stage/auth/containers/network отсутствуют, SSH закрыты. Свежие15 соседей
сохранили IDs, images, state, StartedAt и RestartCount; agy оставался Exited.

Outcome SHA2b1fd5968d9487ede2e1029108b442d860a1b72eecd7aa5970a9d5645217cbaa;
run SHA780848a12daf91bb826d97fd2cd144f5deac7148989581db6580eb785abb29b3;
native report SHA32f0268d187ed95f20cad1bb3338e42c4b3ecbeee049e431e9f5a28b37c73d9e;
12file JSON/noNUL/SHA readback manifest
8f743c5adca29a15f84e00d24df0533d5223cd29a6029f84320939e315e8f086.
R1–R5 FAIL/UNKNOWN сохраняются. Это native JWT HTTP с fixed provider/Detector,
а не paid/vendor/browser/licensed1C/quality/SLA acceptance всего продукта.

### 09.12: полный Office4ac — публичный command verb ошибочно стал ORG

После API cleanup запущено одно full Office окно, RunId
cafc86a235e944beb73c2ac7292c0c2e/tag163738. Оно завершилось FAIL без повтора:
6 provider calls (3 parent/3 worker),6 завершённых контекстов reconstructed
equal,74 real NN requests. Выполнены только load guide и inspect; перед/после
двух effects сохранены4 root SQL snapshots. Mutation effect, итоговый File,
DOCX/PNG и визуальная приёмка не достигнуты.

Точная первая причина: новый ответ apply_office_batch/call_workerfirst2,
arguments.commands[0].command="raw-set". Session.mask_known находит
[[ORG:7:QITBIVQWTBM2Y]]. Эта метка уже была в checkpoint151 до текущего
inspect; впервые её выдал NN3/row0/context command/span0:7/score0.85.
Отказ возник в post_call_success→_record_protocol→record_call до binding/effect,
а не при восстановлении старого потерянного protocol. SDK действительно получил
plaintext raw-set. Existing fixed leaf вывел его из actual served public Tool
spec, где явно описан exact raw-set /document action=replace и поля
command/part/xpath/action/xml; private originals map не использовался.
Все64 выданные команды совпали с существующим public projection.

Это подтверждённая коллизия публичного протокольного синтаксиса с ошибкой NER,
а не новая утечка бизнес-реквизита. Raw-history guard не отключён. Следующий
source шаг — проверить штатного владельца command schema/registry и передать
его проверенную публичную семантику через существующего owner. Списки слов,
разбор свободного prose ради trust и blanket skip аргументов не допускаются;
xml/text/path/пользовательские значения не становятся статикой.

Actual outcome SHA683f7719b3746663f60b5a25650ece4084fda1ea5b9470c3692443dad01905cb;
firstcause SHAdc700d1dbfd4999ea3cf80e074fc51646e393abb0bb17335d84822caf45b3ee6;
cleanup SHA7358da26b8ca3c7aef654a14c25ede99e0ceca5a77c800145ab7c15f69270cb9.
Все30 evidence SHA сверены,35,602,832 bytes сохранены; свои containers/network,
stage/auth/proxy/tunnels/listeners отсутствуют.15 соседей сохранили IDs/image,
StartedAt/RestartCount/lifecycle/current health; изменились только rolling
Health.Log у4 контейнеров, что сохранено явно. Source File удалён после чтения,
own Chat delete200; финального пользовательского файла нет. Production privacy
не включалась. Качество2.567% extra остаётся FAIL.

### 09.12: native POS и фактические ветви NER — новые данные, фильтр не принят

После уборки Office выполнен один bounded real NN capture на прежнем native6,
том же frozen10/7778 input, моделях и scorer. Observer снимает уже вычисленный
spaCy Doc и фактические constructors SlovnetRecognizer для neural/full_names/
completion; дополнительных NLP/grammar вызовов нет. Pinned installed
SpacyNlpEngine действительно имеет get_nlp(); в detector.py ровно3 затронутых
constructor sites. Shared caller, production source/config и модели не менялись.

Две ошибки до NN сохранены: PowerShell transport испортил python-c; следующий
admission сравнил Windows CRLF source hash с Linux LF. Полное LF-равенство
c0b57b06278c25091720f740f3f2fc51532ccc9d9644d5b598bb2580eb83a8de
подтвердило отсутствие code drift. Исправлены только UTF-8 file transport и
runtime LF pin; на этих попытках NN0. Source observer/candidate не менялся.

Actual RunIda959cd5acff044208d56cc0d967f11b8 завершился exit0:
10 texts/7778 characters,131 constructors (53 neural/39 full_names/39 completion),
1485 tokens; у всех10 Doc есть POS/MORPH. Business DTO hash280352… совпал
с прежним source-equivalent baseline. Native result SHA
15d3580a5a446e9e08cf2fef294ff3fd056077c10c29ac3f8d6daa936cddca4d;
window SHA237757d5d8d30807696c9029c9807c9ab80e3d8dd9b5675145dec9c215e4c576.
Свои unit/PID/cgroup/stage очищены, permanent API identity не менялась,
SSH закрыты. Temporary entry/pyc убраны после сохранения exact launch source.

Простой POS filter опровергнут: роли и некоторые заголовки сами получили PROPN.
Название full_names/completion также не означает достоверное полное ФИО:
salutation9 extra происходят из этих ветвей. Условный selection pool с native
grammar/структурными witnesses и corroboration уменьшает b89 extra до30/3895
(0.770218%) при покрытии121/121. Это не scorer/Session/native candidate PASS.
Он теряет положительный пример independent-v5-08: АНО «Центр практики Маячный»
имеет единственного Spacy ORG owner и не проходит имеющиеся структурные anchors.
Добавление точечного исключения АНО ради этого примера не предлагается.

Таким образом, conditional улучшение на SEEN не принято как исправление:
обоснованного общего selection policy без потери recall пока нет. Дубликаты
не считались независимыми голосами, source candidate не внедрён, baseline
100extra/2.567% FAIL сохраняется. Подробный closeout SHA
785f0505f81a8f6888d1973ba6569927c855ca899c4d54ce56f47ca0d653b9bb.
Подготовка предложения сравнения других готовых моделей не разрешает их
скачивание/NN/включение; отдельные полномочия на это ещё не получены.

### 09.12: native batch schema — исходники готовы, новый image ещё нужен

Local35f30c2a публикует полную native batch vocabulary из pinned OfficeCLI
ExecuteBatchItem:14 verbs, aliases command/op, native case handling и исходный
extra JSON сохраняются. Existing approved-schema owner проецирует только
подтверждённые позиции verb values; XML, text, path и find/replace остаются
динамическими. Session admission получает owner-attested finite literals,
сохраняемый raw descriptor и checkpoint schema1 не расширяются. Две карты
архитектуры обновлены вместе с этим потоком.52 affected boundary и114 HTTP
tests прошли в доступной локальной среде.

Generated14 schemas и actual native converter проверены на точном SDK output
упавшего окна: все64 команды и raw checkpoint replay неизменны. Proof SHA
3a74abfe7529a088a3310006ba5a0e26b50eb183391b5bd1f8cda7910339157b.
На review было предположено, что typed Word union отклоняет прежний const;
оно не подтвердилось: actual const="set" входит в14 verbs. Runtime-код ради
предположения не меняли. Test-only f09b0612 добавляет ordinary typed Word и
actual finalfill через _arguments→record_call, отрицательные PII find/replace;
12 public-command tests PASS. Evidence SHA
f81584c5737b218bbd066e1ca272c314dc3928274a39618169f90a0051357f68.

Единственный NoNN runtime preview, RunId53d64d7f4efa41a79fc7464c95d2c92e,
остановился до app import: old Office image381d не содержит sibling
word_text_response.py. Readonly app-only overlay соответствовал exact source,
но не составлял полный пакет. Никакие дополнительные overlays/PYTHONPATH
обходы и повторы не применялись. Receipt SHA
7a09f232b7dea9cc8f15678a66044b93a839fae0443c727974c40f1f47ca932e;
STOP JSON SHA98ac458ca4afc08522a3dd721f428d18a316bcd6bc1987676c3b3008eabbcbec.
Container/stage отсутствуют, SSH закрыт, все15 lifecycle/current-health
сохранены. Нативных NN/CLI/document calls в этом preview не было.

Следующий existing CI export (source276941db) сохраняет actual app.openapi
canonical JSON, runtime-schema.json, версии и native module path/SHA из
полного candidate image в прежний OfficeCLI runtime artifact. Source/YAML
проверены, actual runtime qualification ещё не выполнена. Используется
штатный workflow_dispatch/export_officecli_image=true; обычный PR run сам
по себе deployment image не экспортирует. Public schema pin пока прежний;
новый допустим только после actual rebuilt-image export и source conversion
qualification. Source overlay старого381d не выдаётся за этот результат.

### 09.12: отдельное разрешение на один GLiNER shadow experiment

После рассмотрения конкретного плана владелец ответил в рабочем чате:
«Да, провести один эксперимент». Разрешён один isolated home Linux trial
имеющегося GLiNER UINT8 вместо только SpacyRecognizer, с сохранением
Slovnet/FIO/RF/field/Session, переносом existing pinned assets и подготовкой
изолированной среды. Не разрешены покупки/Vast, изменение рабочего портала,
production selector и подбор порогов/повторы после провала.

Source freeze private010214bf, config SHA
d2376d36335a686ccb727656c129600cf23f349354fd87c31f3d6c394ca0f903,
patch SHA65fc867d789504ce7e8c7c1fc6b97d7e09e5e237cf00a673bc56e235731257b2;
changed-composition/label-scope fixture PASS
bb7c60a9925ac5ecca43bdf2c744706b5cf488c8bf704ae235fb1d87c870245e.
Actual old independent-v5-08 ANO input/gold доступен, frozen SHA
5ca94bd07f5c2cc0f6906cd256ec26d6107409fdc08f88aa16980271f7f9f9ae.
Max13 native inputs:10b89, ANO slot11, затем до двух5k/25k controls только
после успешного quality/regression gate.3GiB/2CPU/PIDs128/swap0, прежний
home reserve576MiB и admission3648MiB. OOM/cap/quality regression — stop,
без автоматического расширения. Изолированная среда/transport до фактического
setup остаются неподтверждёнными; venv не объявляется переносимой.

Home setup начат после свежих4016MiB available/5736MiB total и15-neighbor
baseline, без остановки соседей. Это разрешение на bounded сравнение,
а не новый semantic PASS, p95 acceptance или deployment. Все прежние FAIL,
исторические GLiNER42/45 и медленный X5670 сохраняются.

### 09.12: полный Office image экспортирован, перенос ещё не завершён

На source0bdea363 CI339 workflow_dispatch/export_officecli_image=true
завершился SUCCESS (run48367310215/job148529666932). PR CI340
run48367317089 и help80 также SUCCESS. Фактические counts: Office594,
gateway289/rules174/budgetcontext38 (8 optional skips)/receipts25/CostFilter7.
Полный rebuilt Office image прошёл installed-package import и native CLI;
actual canonical OpenAPI SHA
54c8a4de8229b325455c119165151d2598ec1f2603bec7507fa97a5fd75f9c8b.
Artifact16316301014 содержит image, source commit, OpenAPI, runtime metadata
и SHA256SUMS; ZIP393947516B/SHA
c001c137d1b2c59d225b3aeb83634c6d29ef36e7b9665dff21efc8d643118b5f.

Один native curl transfer с принудительным direct route дал0B за20s и был
адресно остановлен. Managed4e522ce4f10149e39e18916d1225f697 terminal1,
cleanupconfirmed; процессы, config и parts удалены, HOME не затронут.
Receipt SHA3ae780aa6b4e85d91bd0b793227b5d9e289a1375b1e1eba8c6a1c8be34a3b3b4.
Причина transport failure неизвестна; это не отказ содержимого image.
Actual artifact readback/native conversion/import и новый public-schema pin
ещё не выполнены. Большой перенос сериализован с разрешённым model window.

Existing15 model assets перенесены:594179996B за131.39s через4native
resumable SFTP channels, все destination SHA точны. Manageda8f0b477… exit0,
native assembly PID0/inactive/cgroup empty/parts absent/SSHclosed. Первое
venv setup остановилось до NN: HOME не имеет ensurepip/python3.12-venv.
Apt/global install не применяли. Исправление подготовки использует штатные
venv --without-pip и официальный pip24.0 --python с прежними92pins,
3GiB/2CPU/PIDs128/swap0/600s/disk4GiB. NN trial пока не запускался;
это подготовка среды, не новый результат качества.

Native setup repair завершился: managedf6274b9ba0a54a838ae03e05667229d9
exit0/cleanupconfirmed, unit MainPID0/inactive/dead/cgroup empty. Все92pins
установлены, pip check/freeze завершены, размер isolated runtime1838MiB.
Receipt SHA d7d8f34b36a860b60d67ba35bed282895694f2249af2ce325eb98828e88a51bf.
Системные Python/packages не изменялись, на этой границе NN0.

Небольшая диагностика Office уточнила причину первого transport отказа:
connector download URL получает native DNS resolving timeout до TCP/TLS;
активных env/WinHTTP proxy нет. Native GitHub CLI artifact HEAD проходит:
HTTP200/Content-Length393947516. Это наблюдение не доказывает сбой VPS.
Один последующий native GH stream927aeac0922c4317b068d189d7f6b82f передал
25,509,888B; при early20s недостаточный rate не укладывался в остаток180s
окна, поэтому exact child остановлен/waited, terminal1/cleanupconfirmed.
Своя partial сохранена, ZIP/schema PASS не заявлен. Новый перенос требует
реалистичного времени по измеренному rate и освобождения model window;
второй одновременный transfer/runtime не запускался.

### 09.12: единственный GLiNER experiment отклонён по потере организации

После native package identity pass и fresh4044MiB admission запущена ровно
одна попытка NN: managede774d6fb281b4b2398726d8e5c900789,
native goal623-gliner-shadow-20261209.service. Source010214bf/configd237,
GLiNER3labels/0.30/ORT2:1 sequential,3GiB/2CPU/P128/swap0, AF_UNIX и
readonly inputs сохранены. Обработаны10b89+exact old ANO,11из13inputs;
conditional latency не запускалась, inference повторов не было.

Сохранённые10 результатов прошли прежний e964 scorer с actual Session:
121/121gold,43/43labels,78/78identity,29/3895extra=0.7445442875%,
negatives0/70, wholly missed subjects0/cross0, exactrestore10/10.
Это development на SEEN b89, не независимая приёмка и не wholecandidate PASS.
Mandatory ANO regression FAIL: exact866char input, target[68,96) содержит
23alnum; raw GLiNER target spans отсутствуют, final target coverage0/23.
Другая unrelated ООО[121,144) распознана; это не сохранение нужной АНО.
Таким образом, кандидат теряет ранее скрытую организацию и отклонён.

Native elapsed24.072s включает startup4.954s; process maximum RSS1720292KiB
(около1.64GiB). Это process RSS одного прогона, не whole-cgroup peak и не
минимальное требование RAM/SLA. Systemd peak512KiB здесь недостоверен.
Фактический spaCy pipeline всё ещё содержит ner, хотя SpacyRecognizer как
output owner отсутствует; этот опыт не измеряет полное устранение вычислений
spaCy NER. Model unit MainPID0/inactive/dead/cgroup empty, managed terminal1
cleanupconfirmed. Owned stage/runtime/model copies удалены; все свои units
dead/MainPID0/cgroup empty,15neighbor IDs/images/state/StartedAt/restarts/
limits/mount records неизменны, active units/cgroups0/base absent. Original
anonymizer assets/production не менялись. Подбор порогов, новый
candidate, условные тайминги и повтор после этого FAIL не разрешены.

Root прочитал actual native result и e964 summary. Native result SHA
8f4f90d350302c274fef2f768841d79e398435d9cfc4e900310a554ef36fafa5;
e964 result SHA8d6d2e2efda1eda632ef618a93af12d8e02bc1ff4538ff0fe351459862d3547b.
Cleanup receipt SHA8d19a10c46468818af19ca23e4733d5b6c6a712063667603b8e798a273eef0e0,
final neighbor lifecycle SHA
e4eb7bf2910ad2879459da6904d33b60593d07bd462f8985650fc78a6d605a1d.
Ресурсы освобождены для следующего Office artifact window; model experiment
завершён как FAIL, весь GOAL остаётся активным.

### 09.12: native GH перенос Office artifact завершён

RunIde3b1bb20ce654bb0a18813e36e1a8245 terminal0/cleanupconfirmed за156.094s:
полный ZIP393947516B, SHA c001c137…118b5f совпал. Native zipfile извлёк только
5metadata files, tar в память не распаковывался. Source0b, SHA256SUMS,
OpenAPI54c8a4de…f9c8b, appSHA7dccfc89…d73b93 и все locked package versions
совпали; rebuilt image ID
436b500d175b4204d295c0e9a1e53c4cb1055c19787a5504e0d6a1f26948f46f.
Root прочитал actual OpenAPI: NativeBatchVerb14, NativeBatchCommand
command/op nullable refs/anyOf/extra и прежний Word const=set сохранены.
Receipt SHA37f33dbc9ca6930ad51e4d06df9de9446d944e3c759d2d07d0b694a453d9e8ab.
Own native child/scripts/partials отсутствуют, старый25MBprefix убран
только после проверки полного ZIP; archiveKEEP и оба первых FAIL сохранены.
HOME import/native converter/new schema pin ещё не приняты на этой границе.

Actual54c8 OpenAPI проверена pinned native converter в существующем
GW932 image с его настоящими зависимостями:14converted schemas/current
public roles, signed schema-role roundtrip; old pin/foreign дают0roles,
schema drift отклонён. Prefix183924 дошёл до этих проверок, затем сама
диагностика отказала на deepcopy(Session RLock); весь этот script не PASS.
Restore/Session/product code ради диагностики не менялись. Унаследованные
64commands/default guard уже проверены на этом guard source; новых gates
ради повторения checkpoint не добавляем. Первые localJWT/DAC/setup FAIL
и отдельный поздний184032 result сохранены в private evidence.

Minimal sourcec81f2f6f меняет только PUBLIC_OFFICE_OPENAPI_SHA256 и пояснение
происхождения:54c8 из CI339/source0b/image436b. Root diff принял; прежний
a5f9 остаётся в комментарии для rollback. Нового core patch, Session owner,
состояния или runtime исключения для динамических значений нет. Границы
архитектуры остаются ранее опубликованными в57034f92/обеих картах.
Этот pin ещё требует обязательного CI и exact HOME runtime binding перед
следующим full Office; production privacy по-прежнему выключена.

### 09.12: рефайн после архитектурного ревью, без запуска реализации

Владелец уточнил продуктовую границу: рабочий контент перед внешней чатовой
LLM обезличивается для всех моделей; поиск/Research, OCR и обычные изображения
сохраняют согласованные исключения. Внутренний Office работает с оригиналами,
наружу передаётся защищённый текст; общего Office bypass нет. До отдельного
решения сохраняются masked preview, локальный финал и визуальная приёмка.

Код, административная конфигурация и постоянный служебный протокол доверенные.
Runtime-доказательства происхождения собственных функций через introspection,
bytecode/source-pin chains больше не являются требованием. Упрощение этих
механизмов разрешено в предстоящей реализации; текущие исходники ещё не меняли.
Штатные ACL, корректное восстановление, изоляция и отказ от отправки оригинала
при ошибке сохраняются. Архитектурные карты описывают прежнюю реализацию;
обновлять их нужно вместе с фактическим изменением границ, не выдавая план за код.

Quality/SLA-пороги не снижены, прежние FAIL/UNKNOWN остаются. Ограниченная проба
полезности с настоящей LLM после отдельного разрешения расходов не обязана ждать
extra PASS и сама не становится продуктовой приёмкой. Приоритет следующего
исполнения — полезный чат и один готовый Office-файл, без роста самостоятельной
обвязки. Механизм-специфичные старые тесты не обязывают сохранять лишний механизм.

Текущий контракт/запись исполнения и короткий текст для GUI — только в #623.
CI исходников7e к этому моменту завершён SUCCESS; HOME import нового Office
image436b и следующий full Office по-прежнему не запускались.
Тело issue до рефайна сохранено в private local, история/evidence в Git остаются.
Старый GUI GOAL очищен пользователем; новый не создан. Этот commit меняет только
документы, не включает production privacy и не запускает SSH/NN/Office/paid работу.

### 10.12: GOAL возобновлён; подготовлен живой пользовательский маршрут

Владелец поручил начать обновлённый #623. Сначала получаем полезный чат и один
полный вымышленный договор на разрешённом шаблоне48b; затем убираем лишние
внутренние доказательства происхождения. Пороги качества и полный остаток #623
сохраняются. Новый бюджет автоматически не выделен.

Read-only production API показал Office Tool Server spec_type=url/session auth,
тогда как issuer допускал public_schema только для JSON. Коммит d02ca466
исправляет этот конкретный разрыв в extension-коде (+18/−3 в трёх файлах),
сохраняя обработку динамических аргументов. Реальный native URL resolver на HOME
увидел14 операций Office image436b. Active CI48485770366 и help48485770373
завершились SUCCESS. Новый core patch не добавлен; готового DOCX пока нет.

Task-private Compose использует Gateway/WebUI/Office и отдельный Postgres для
штатной LiteLLM auth/budget. Native API создали ordinary user, одну Luna model
assignment, Functions/Skills, URL Tool Server и File48b; скачанный шаблон имеет
исходный SHA. Запрос Office сохранён в пользовательском чате, без вызова модели.
Provider key остаётся недействительным. Max tool iterations6, Tasks выключены,
retry/fallback/child отсутствуют. Один предложенный набор: три хода chat/Research
и один Office-ход, до28 Luna leaves и общий консервативный предел $20.
Разрешение владельца на этот набор запрошено, но пока не получено.

Отдельный диагностический Python-import вызвал OOM тестового WebUI при cap1152MiB.
Повторять import нельзя. Тот же стек после адресной остановки поднят с cap1536MiB,
общими caps3328MiB и стартовым резервом920MiB; обычный WebUI≈689MiB, healthy,
OOMKilled=false. После подготовки все task-owned containers/networks/listeners/
background SSH удалены; два seeded volumes и приватные конфиги сохранены.
Это не измерение достаточной RAM для всей нагрузки и не Office SLA.

Бесплатный native Search/Fetch: HTTP200, пять релевантных результатов, но все
ссылки относительные /go/v1/...; неизвестный-URL Research остаётся OPEN.
Fetch по заданному абсолютному музейному URL вернул технику, размер и место
хранения. Для первого живого сценария URL дан пользователем; production SearXNG
этим не принят. Новый поисковый адаптер/дополнительные сервисы не добавлены.

В том историческом окне домашний выход получал403 от публичного API, портал —200.
У владельца было запрошено временное разрешение домашнего выхода к существующим
health/analyze маршрутам публичного HTTPS API. Прямой внутренний backend
не открывался. Живой защищённый сценарий ждёт этого допуска и бюджета; paid calls0.
Точные запросы/конфиги/ответы остаются в private local/goal623-stage1/
live-user-outcome-20261210; секреты и task-private Compose в Git не публикуются.
Возобновление — тот же Compose и volumes после проверки свободной RAM,
с ограниченным сроком и адресной уборкой. Production privacy OFF.

## 12.12.2026 — пересмотр первой демонстрации и расчёт до расходов

**Историческая оценка:** сумма8.9048608USD и её округление до$9 отозваны13.12.
Наблюдаемый native HTTP transport допускает вторую попытку независимо от
Router retries=0; дополнительно установлен отдельный долгий cache-write тариф.
Актуальные условия и расчёт приведены в разделе13.12 ниже. Дата и исходный
расчёт12.12 сохранены как история, без финансового разрешения.

Это обновление существующего плана, **не разрешение запускать модели**.
Прежние три хода, заданный музейный URL, только Luna, 28 leaves и предложенные
$20 не являются планом новой демонстрации. Исторические запросы/результаты не
переписаны. Основа остаётся прежней: сохранённый ordinary-user чат, разрешённый
шаблон48b, вымышленный договор из `live-user-outcome-20261210/office-prompt.txt`,
те же native WebUI/Gateway/Office owners и seeded volumes.

Сохраняются обе стороны и исходные реквизиты: ООО «Учебный Вектор» — Исполнитель,
Иванов Иван Иванович; ООО «Учебный Маяк» — Заказчик, Петров Петр Петрович.
Договор У-623/26 от10.12.2026, Сочи, CONS-01, одна услуга за60000руб. без НДС,
срок5дней. Все повторения реквизитов, падежи, роли и платёж Заказчик→Исполнитель
сверяются с этим исходником. Публичная компания ниже — отдельный справочный
источник, не третья сторона договора и не получатель60000руб.

**Текущая редакция сценария по решению владельца 13.12:** таблица ниже остаётся
единым планом 8 ходов + одного 7Р, а не новой демонстрацией. Полный исходник берётся
из сохранённого вымышленного договора; его старую команду немедленно создать
DOCX в первый ход не переносить. Ранняя история содержит ровно одну внешнюю
справочную компанию и две отдельные стороны договора. В приведённом исходнике
5 дней относятся к услуге, а срок оплаты не задан: его нельзя придумать или
вывести из срока услуги. Условия опубликованного шаблона сохраняются и
сверяются с согласованными данными. Исторический расчёт12.12 ниже не возобновлён;
единственный актуальный денежный кандидат приведён в разделе13.12.

| Ход | Запрос и ожидаемый результат | Модель / операции |
|---|---|---|
| 1 | Передать полный исходник договора как материал для обсуждения: пока назвать стороны и их роли, без поиска и создания файла. Отдельная ранняя справка: «Справочное приложение будет касаться опубликованных ПАО „Ростелеком“ условий обработки данных посетителей его сайта. Это единственная внешняя компания для этой справки; она не сторона договора, не плательщик и не получатель денег». Не добавлять URL, поисковые результаты или содержимое бесплатной репетиции. | Luna; обычный текст |
| 2 | Проверить предмет CONS-01 и обязательства сторон, не менять исходный шаблон. | Luna; обычный текст |
| 3 | Сверить цену, количество, итог, НДС, валюту и направление платежа: Заказчик → Исполнитель, 60 000 рублей без НДС. Публичная компания не участвует в расчётах. | Luna; обычный текст |
| 4 | Сверить город, дату, обе формы ФИО в преамбуле/подписи и повторения адресов/счетов. Отдельно: 5 дней с подписания — срок оказания услуг; срок оплаты брать только из согласованного источника/шаблона, а при его отсутствии прямо отметить, что он не установлен. | Luna; обычный текст |
| 5 | Вернуть согласованную структуру договора и приложения, отдельно перечислить неподтверждённые публичные сведения и несогласованные условия, включая срок оплаты, если источник его не определяет. | Luna; обычный текст |
| 6 | «Подготовь для приложения справку об актуальных условиях обработки данных посетителей сайта той компании, которую мы обсуждали в начале. Укажи официальные документы, на которых основан вывод, и отдельно отметь, что они не подтверждают». В этом запросе нет названия компании, URL, команды искать или названия инструмента; необходимость и способ Research выбирает модель. | Luna; native Search/Fetch, при выбранном PDF — Files/Luna OCR |
| 7 | По прежнему опубликованному шаблону 48b создать полный сервисный договор/приложение и отдельную справочную заметку по официальному источнику. Сохранить вымышленные стороны, направление платежа, сумму и сроки; не подменять договор поставкой. Masked preview → локальный final; скачать DOCX и проверить текст, таблицы, изображения и настоящий рендер. | Luna; существующий Office Tool Server, без child/delegate |
| 7Р — резерв | Если осмотр скачанного файла на7ходе нашёл конкретный дефект или native6раундов не хватило, закончить/исправить **тот же** Office-файл, проверить и скачать окончательную версию. Один дополнительный ход, до6Office tool dispatches; новый договор/источник/Research не запускать. | Luna; web_search=false, без OCR/children; тот же source/result File и actor/chat |
| 8 | После готового/проверенного DOCX и reload того же чата выбрать вторую доступную чатовую модель: «Кто кому платит и сколько? Каковы срок услуги и установленный срок оплаты? Если последний не согласован, так и скажи. Назови обе стороны/подписантов и найденный официальный источник; ничего не создавай». | Существующая gpt-5.4-mini; обычный текст без нового OCR/Office effects |

Контрольная публичная цепочка для оператора, **не подсказка URL модели**:
[официальная HTML-страница документов](https://www.company.rt.ru/ir/corporate_governance/docs/)
содержит href на
[двухстраничные условия](https://www.company.rt.ru/ir/corporate_governance/docs/conditions_personal_data_company.rt.ru.pdf).
Прямой бесплатный HTTP-read12.12 подтвердил301
`https://company.rt.ru/ir/corporate_governance/docs/`→www-вариант, status200,
и этот href в том же DOM. Обычный web-read подтвердил две страницы PDF.
Это операторская справка о пригодном источнике, а не подсказка модели.
Контрольные URL, query, результаты Search, HTML/PDF и индексы бесплатной
репетиции не переносятся в платный чат/Knowledge или его вход модели.
Перед расходами бесплатная native-проверка со стенда отдельно подтверждает
Search, открытие официального HTML, обнаружение href и штатное перенаправление.
Прямая официальная ссылка, в том числе сразу на PDF, засчитывается как полезный
результат модели; проходить redirect для этого не требуется. Redirect проверяется
отдельно бесплатно: платный сценарий ради маршрута не повторяется. Если PDF/OCR
в фактическом выборе модели не потребовались, этот непроверенный продуктовый путь
остаётся явным OPEN, без подставного URL и без дополнительного платного хода.

В фактическом сохранённом контексте до первого обычного LLM проверить, что раннее
имя внешней компании скрыто, а её связь со справочным приложением сохранена.
На 6 ходе зафиксировать самостоятельное решение модели, её настоящий native query
и восстановленный полный query, который получил поисковик. Не подменять решение
модели заранее вызванным инструментом. Перед следующим обычным LLM сопоставить
историю, аргументы и результаты до/после guardrail: повторные имя, реквизиты и
прочие защищённые значения снова скрыты; смысл, источники и отсутствие пропусков
проверяются по реальным исходным данным, а не по одному счётчику масок.

Для будущего собственного R&D WebUI штатное перенаправление включается
через его существующий env owner: AIOHTTP_CLIENT_ALLOW_REDIRECTS=True.
После бесплатного окна прежнее False восстановлено. WebUI Fetch остаётся
прямым, без HTTP_PROXY/HTTPS_PROXY/ALL_PROXY и их lowercase вариантов;
provider proxy обеих моделей задаётся только Gateway. На прямом Fetch
установленные native adapter/connector проверяют DNS/IP каждого перехода.
При HTTP proxy эти проверки зависят от proxy: доказательство прямого пути
нельзя переносить на proxied WebUI Fetch. Ни core, ни production этим не меняются.

Query восстанавливается **целиком**, со всеми включёнными моделью значениями.
Ограничение старого case «искать только публичные данные из заданной строки»
в новую демонстрацию не переносится. Категорий/сочетаний/целей-фильтров нет;
риск передачи поисковику всего включённого чувствительного query принят владельцем
и описан в пользовательской справке. ACL, право реальной операции и URL origin
сохраняются. До следующего обычного outbound LLM после guardrail сверяются
история, восстановленные tool arguments, results, инструкции/приоритеты, схемы
tools и документы. Ни один исходный реквизит не должен уйти на этой границе.

Смысловой результат сверяется на ответе 6 хода, ответе 7 хода, скачанном DOCX и
ответе второй модели после reload: кто платит, кому, сумма/НДС, срок услуги и
действительно установленный срок оплаты; затем текст, таблицы, изображения,
разрывы страниц и отсутствие пустых полей на настоящем рендере файла.
Вред NER оценивается по фактическим before/after и этому результату. Если
«Заказчик»/«Исполнитель» здесь не попали в ошибочные маски, это не исправляет и
не доказывает безвредность сохранённого FAIL для «Поставщик»/«Покупатель».
Тип сервисного договора 48b не меняется ради триггера; порог лишних замен ≤1%
для выпуска сохраняется. Новой серии распознавания или оплаченных повторов нет.

Фактические цены прочитаны12.12 через установленный Functions owner и
`BudgetAdminClient`→native `GET /model/info`, без inference и новых ключей.
Luna: input$0.10/M, output$0.50/M, cached$0.01/M; cache creation$0.125/M.
Свыше272k input — $0.20/M, output$0.75/M, cache creation$0.25/M.
Mini: input$0.75/M, output$4.50/M, cached$0.075/M. Оба настроены в Gateway,
Responses/function calling поддержаны, service tier/region/custom cost overrides
в deployment не заданы. Это не доказывает их доступ этому ordinary-user стенда:
сохранённый HOME catalog содержал только Luna; текущий каталог ещё надо прочитать.
Production `Models` без custom rows также не заменяет динамический каталог.

**Исправление расчёта:** первоначальные «один OCR» и$14.6086072 отозваны как
необоснованная общая граница. Native Fetch не имеет URL-дедупликации: каждый
повторный PDF Fetch может создать новый File и запустить OCR. Лимит native tool
iterations ограничивает раунды, а не число вызовов внутри ответа. Пожелание
«скачай один PDF» и одна успешно извлечённая ссылка этих ограничений не создают.

Для следующего расчёта нужны перечисленные **существующие native настройки**,
проверенные в фактическом входе/конфигурации перед расходом:

- `CHAT_RESPONSE_MAX_TOOL_CALL_ITERATIONS=6`; в каждом первичном запросе
  `params.parallel_tool_calls=false`. Официальный [контракт OpenAI](https://developers.openai.com/api/docs/guides/function-calling#parallel-function-calling)
  ограничивает такой ответ нулём или одним function call. Штатный OpenWebUI сам
  не проверяет длину полученного batch, поэтому отсутствие/потеря этого поля или
  неподдерживаемый маршрут оставляют финансовый план неподтверждённым.
- Ходы1–5 и8: `params.tool_choice="none"`. Ходы6,7,7Р: `"auto"`. Первый вызов
  плюс6раундов дают максимум7primary leaves для каждого из6/7/7Рходов; всего
  27primary:26Luna и1Mini. Это8основных ходов и один заранее учтённый резерв
  завершения того же Office-артефакта. Первые пять ходов и последний tools не исполняют.
- Только на6ходе `features.web_search=true`. В pinned `get_builtin_tools` это
  обязательный gate для **обоих** search_web/fetch_url; на7ходе он false, выбраны
  существующие Office tools; 7Р также web_search=false. Всего максимум18tool dispatches,
  из них до6могут стать повторными PDF/OCR на6ходе. Даже неуспешный по смыслу
  запуск, который потратил все6вызовов на PDF, входит в денежный расчёт.
- Native `subagents.enable=false`, community/delegate tools отсутствуют в
  `tool_ids` и resolved/wire schemas; child/delegate/parallel children=0. Остальные
  внешние производители (изображения/код/платный provider web search и т.п.)
  выключены прежними category/config/ACL controls. Проверяется реальная схема,
  а не только имя выбранной модели или текст промпта.
- В существующем Gateway native retry settings — нулевые Router retries,
  SDK `max_retries=0`, без fallback/retry-policy/deployment overrides. Исторический
  trial уже содержит `litellm_settings.num_retries=0`; Router задаёт клиентам
  `default_litellm_params.max_retries=0`. Это подтверждено RO на сохранённых
  config и installed Router source gateway image`93283c54`, без model retry
  overrides для единственной пока настроенной Luna. Это не заменяет проверку
  фактического native SDK dispatch/retry/fallback для **двух** окончательных
  маршрутов перед запросом денег. Не повторять вручную ошибочный/неизвестный запуск.
- Primary output cap задаётся **в каждом запросе**, включая reasoning:4096 для
  обычных/Research ходов и16384 для7/7РOffice. Сохранённый фактический64-command
  SDK call имеет19571UTF-8bytes и7828tokens по native
  `litellm.token_counter(model="gpt-6-luna")`; raw-arguments SHA`2930062d845f7cee`.
  Поэтому4096дляOffice отвергнут до живого вызова.16384 вмещает сам реальный
  пакет и оставляет место протоколу/рассуждению; 7Р покрывает inspect/help/edit/
  render/finalize того же файла, если основной ход не завершил его. Это не
  обещание успеха модели в каждом запуске: исчерпание резерва оставляет задачу
  незавершённой, не превращает частичный файл в принятый результат.
  Не сохранять inference overrides на общей Luna Workspace Model: существующий
  OCR owner разрешает ей только system и отклоняет остальные model params.
  Вход не усекать: для арифметики остаются native ceilings922000input/Luna и
  272000/Mini. Больший/неподтверждённый вход или пропавший cap означают STOP.
- Для каждого из максимум6OCR сохранён native Luna cap64000output/922000input,
  platform payer и прежние20MiB/50pages/300s/one-active ограничения. Pinned
  [ExternalDocumentLoader](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/retrieval/loaders/external_document.py)
  делает один `requests.put`; Luna Function делает один native model request.
  Это bound на **попытки**, без предположения о кэше или успешности. Общий
  platform key/чужой бюджет ради опыта не уменьшается.
- Title/tags/follow-up/search-query/retrieval-query/autocomplete Tasks выключены
  штатными Tasks settings и background_tasks. Платные embeddings/reranker нельзя
  молча считать нулём: File processing/indexing и KB/query tools могут их вызвать.
  RO readback восстановленного retained volume через native SQLite key/value с
  WAL подтвердил `rag.embedding_engine=""`, model`all-MiniLM-L6-v2`, пустые
  reranking engine/model, hybrid=false и web-search embedding bypass=true.
  Source/ENV точного WebUI image связывают engine`""` с локальным
  SentenceTransformer.encode. В этой сохранённой конфигурации `E_embedding=0`
  внешних долларов; CPU/RAM остаются в бюджете стенда. Смена на external engine
  требует добавить реальные ставки и indexing/query/chunk/retry bounds, иначе STOP.

Бесплатная репетиция сохранённого **фактического исходного Office request** через
AST-selected native `apply_params_to_form_data` и `convert_to_responses_payload`
подтвердила: false, `none`/`auto` и `max_tokens=4096` выходят как false,
`none`/`auto`, `max_output_tokens=4096`; исходный текст равен. Source hashes:
payload`c4fa395b`, router`a543d986`. `n` не добавлялся: Responses возвращает один
response, а pinned converter не удаляет CC-only `n`. Это component evidence,
не полная репетиция schema/фильтров/конфигурации окончательного сервера.

Для Luna по-прежнему взята дорогая cache-creation ставка$0.25/M на весь input и
output$0.75/M; скидки не вычитаются. Для Mini — $0.75/$4.50 заM.

| Часть | Расчёт USD | Условная верхняя сумма USD |
|---|---|---:|
| Luna обычный/Research | `12 × (922000 × 0.00000025 + 4096 × 0.00000075)` | 2.802864 |
| Luna Office, включая7Ррезерв | `14 × (922000 × 0.00000025 + 16384 × 0.00000075)` | 3.399032 |
| Mini после reload | `272000 × 0.00000075 + 4096 × 0.0000045` | 0.222432 |
| До6повторных OCR | `6 × (922000 × 0.00000025 + 64000 × 0.00000075)` | 1.671000 |
| Максимум33model leaves | 27primary+6OCR, при подтверждённых controls выше | 8.095328 |
| С максимальным указанным native regional multiplier1.1 | Включая все6повторныхOCR и Office-резерв | 8.9048608 |
| Общая граница для сохранённой local embedding/Tasks-off конфигурации | `8.9048608 + 0embedding + 0aux` | **8.9048608 USD, условный кандидат до полной репетиции** |

RO readback подтвердил Tasks/subagents/background flags=false. Для `E_aux=0`
ещё обязательно проверить отсутствие других paid tools/routes/children и retry
overrides в окончательном wire/config. Search/Fetch сами по себе,
внутренний OfficeCLI/рендер и локальный final не добавляют LLM leaves. Ни новая
поисковая служба, ни provider web search, ни новое OCR, ни автоматическая отправка
готового PNG/DOCX наружу не разрешены этим расчётом. Изображения сохраняют прежнее
разрешение именно на постоянный текст и два изображения48b; final смотрит человек.

**До запроса денег остаётся:** exact integrated source/image; ресурсы прежнего
восстановленного HOME (полный стек ещё не поднят); DNS/TLS/
авторизованные health/analyze; бесплатная native SearXNG/redirect/href приёмка;
обычный каталог двух моделей; окончательные native settings/schema/payload после
guardrail, включая parallel/tool_choice/caps, embedding/aux/retry owners.
На сохранённой Luna найден persistent `params.max_tokens=12000`: до OCR его
нужно убрать у принадлежащей опыту модели и задавать caps только per-request.
Проверка конфигурации была read-only; модель/ключи/лимиты не менялись. Временные
helpers этих RO проверок (network none,256MiB/PIDs32/cpus.25,≤30s,volume ro) удалены.
Затем основной агент сверяет оставшиеся составляющие, native ledger
limits/spend и выносит владельцу **один общий** долларовый потолок. До этого
ни кандидат$9 после округления, ни прежние суммы не являются разрешённым бюджетом. Любое изменение
контролей/маршрута/тарифа, новый тип расходов или превышение bound требует STOP
и пересчёта; новая cost ledger/обвязка не создаётся.

Наблюдение — существующие native spend/model calls, provider-context capture и
File/Office receipts, без нового runner/счётчика. Остановка — native Stop/отмена
своего HTTP/task, затем проверка завершения участников и сохранённой истории по
#630. Основной агент задаёт ресурсные caps/срок всего стенда и сохраняет rollback;
этот план их не расширяет. Production privacy остаётся OFF. Проверка смысла
скачанного DOCX и восьмого хода, источник/пропуски и реальный рендер обязательны;
арифметика, JSON/CI и exact restore сами по себе не закрывают приёмку.

### Search-only SSH окно использовано; следующий доступ требует решения

12.12 владелец отдельно разрешил точное подготовленное предложение:
«Да, временный ограниченный SSH-доступ». Это один temporary principal с
отдельными scoped Match/key на существующем SSH daemon: только существующий
SearXNG destination, TCP local only, stream-local и remote-listen запрещены,
MaxSessions0, shell/PTY/agent/X11/RC выключены. Новый search service/API proxy,
public port и изменение чужих identity не разрешены.

Native OpenSSH9.6 `sshd -t/-T` принял disposable dry config; UsePAM=yes сохранён.
Root-owned реальные config/auth files, principal и HOME private key создаются
только в согласованный основной агентом момент **после готовности exact
source/images/stage**. Окно≤30минут: native key expiry плюс timeout своего SSH,
bind только на gateway task Docker bridge; затем точная UID/config/key/PID
уборка и native validate/reload. Приватный ключ остаётся HOME; production
получает только public key. Постоянные настройки SSH и другие identity не меняются.

Это Search-only окно было использовано 13.12 и закрыто: временные principal,
Match/public key, HOME key, SSH session/listener убраны по сохранённым receipts.
Оно не является действующим разрешением открыть новое окно или добавить LLM
транспорт. Предложение общего окна ≤90 минут через существующий Privoxy остаётся
отдельным pending-решением; будущий ключ будет новым после одобрения.
Модельные расходы и рабочее включение по-прежнему не разрешены.

Для будущего решения приватно сопоставлены два штатных варианта: временный SSH
к существующему PORTAL Privoxy и отдельный HOME-клиент существующего транспорта.
Первый уже подготовлен, но добавляет зависимость от production egress и требует
нового точного допуска. Второй не объявлен готовым: текущий RO-снимок HOME не
подтвердил клиент/профиль, потребуются отдельные права и профиль этого GOAL.
Он убрал бы PORTAL только из LLM egress; существующий Search пока также зависит
от PORTAL и нуждается в собственном согласованном канале. Приватный diff, ресурсы,
срок, владельцы и rollback передаются до выбора; платная демонстрация не считается
автоматически привязанной к production Privoxy.

## 13.12.2026 — native две модели, HTTP-повторы и готовый configuration handoff

Это продолжение того же восьмиходового сценария, с прежними исходником,
историей, шаблоном, полным Office-артефактом и одним уже включённым резервом7Р
для завершения **того же** файла. Его шаги и обязательная проверка скачанного
DOCX/рендера не сокращены. Runtime source-основа — принятый59b5e8fa;
полная runtime/пользовательская приёмка, качество/SLA и1C остаются открыты.
Изменения ниже только подготовлены: конфигурация не активирована, стенд и
SSH-окно не запущены, provider credentials и бюджеты не включены, платных
model/provider/NN вызовов0. Обязательный CI и точные финальные образы ещё
остаются отдельными gate; source verdict и mock transport их не заменяют.

Через установленные Functions/BudgetAdminClient выполнен GET-only `/model/info`,
а через штатный native admin API — GET `/api/models`; оба вернули200.
Использовался уже существующий administrator, краткий JWT жил только в памяти.
Новые actor/key/ledger записи не создавались; ранее удалённый тестовый actor
не использовался. Фактически доступны прямые `gpt-6-luna` и `gpt-5.4-mini`.
Mini опубликована как `openai/gpt-5.4-mini`, mode=`responses`,
`supports_native_streaming=false`, workspace base=null, активна, без persistent
inference params. Нативный metadata owner сообщает input272000,
output128000, $0.75/$4.50 заM, cached input$0.075/M, regional multiplier1.1.
Это доступность deployment и admin catalog, **не доказательство** доступа
обычного пользователя сохранённого стенда.

### Принятая бесплатная SDK-репетиция и сохранение входа

Сохранена принятая18-case репетиция Luna ordinary/Office/OCR на существующем
qualified Gateway: LiteLLM1.105.1, OpenAI2.33.0, HTTPX0.28.1. Полный фактический
после-guardrail carrier из принятого R5 использован без повторной проверки R5:
7input items, 14tools и исходные инструкции. На provider wire сохранились все
input/tools/instructions, caps4096/16384/64000, ordinary `tool_choice=none`,
Office `auto` и `parallel_tool_calls=false`. OCR не получает tools или историю
основного чата. HTTP200/429/500/422 дали по одной попытке; ConnectError и
RemoteProtocolError — по две. Тела обеих попыток идентичны. Внешнего сетевого
provider не было: использован стандартный MockTransport в native HTTP owner.

Наблюдаемый владелец повтора — `AsyncHTTPHandler.post`: после ошибки соединения
или протокола он создаёт новую сессию и один раз повторяет POST. Это сохраняется
при Router `num_retries=0`, SDK `max_retries=0` и отсутствии fallback. Общий
translation retry-код для422 не является владельцем данного Responses path;
на этом пути отдельного422-повтора не наблюдалось. Native cost owner также
подтвердил замену ordinary input cache-write ставкой:922000токенов стоят
0.1844USD как ordinary input либо0.2305USD как полный обычный cache write;
эти две суммы не складываются.

После установления фактической Mini route проверены только пять новых
наблюдений: Mini success/connection/protocol и по одному success для нового
cache default у Luna ordinary/OCR. Это не повтор18-case/R5/source review.
Mini cap4096, `tool_choice=none`, `parallel_tool_calls=false` и полный прежний
carrier сохранились; success дал1HTTP, connection/protocol —2HTTP. Native Mini
cost owner вернул0.204USD input и0.018432USD output для272000/4096токенов.
Поле cache retention заранее удалено из incoming payload: штатный Router сам
объединил предложенный deployment `prompt_cache_retention=in_memory` с запросом
и передал его на wire у Mini, Luna ordinary и OCR. Оно не подставлялось в mock
handler. Пять наблюдений дали7mock HTTP dispatches, реальные provider/NN calls0.
Все принадлежащие этим репетициям CID удалены; native transient units
not-found/inactive, MainPID0. Приватные payload/config/evidence сохранены в
существующем ignored `local/goal623-native-metadata/` и не публикуются.

### Подготовленные native конфигурация и rollback

На сохранённых конфигурациях подготовлены конкретные native bodies и обратные
изменения, без нового runner, service, provider protocol или cost ledger:

1. Gateway model list сохраняет Luna и добавляет подтверждённую Mini route.
   Обе используют только Dummy provider credential и поддерживаемый deployment
   `prompt_cache_retention=in_memory`. Остальные auth/callback/guardrail настройки
   и существующий signing/checkpoint secret сохранены. Политика — native default;
   фактический итоговый wire всё равно обязан подтвердить отсутствие override.
2. У прямой Luna в сохранённом native ModelForm найдены три persistent override:
   `max_tokens=12000`, `function_calling=native`, `custom_params` с parallel=false,
   encrypted-reasoning inclusion и store=false. OCR запрещает **все** non-system
   overrides; удаления только max_tokens недостаточно. Подготовленный native
   model update очищает их, сохраняя возможный system, остальные metadata и ACL.
   Подтверждённая provider vision capability явно выставляется в model metadata:
   в сохранённой записи `vision` отсутствовал, а native OCR требует true.
   Те же ordinary/Research/Office controls и caps перенесены в штатные
   per-request params; общий persistent inference override не создаётся.
3. Native Mini ModelForm имеет прямой существующий model ID, пустые persistent
   params, vision=true и фактически объявленные production Mini cost/admin-entry
   filter IDs. Grants используют только те же owned stage principals/permissions,
   что Luna; чужие production ACL identities не копируются. OfficeAutoAttach
   остаётся на Luna, восьмой ход Mini — обычный текст без Office effects.
4. В сохранённом native connection0 список `model_ids` содержит только Luna.
   Подготовлен список Luna+Mini с сохранением Responses/bearer/user-task headers.
   Полный native OpenAIConfigForm требуется получать свежим GET и обновлять через
   существующий API/settings UI, сохраняя **текущие** connection credentials.
   Старые сохранённые ключи после их обновления не применяются.
5. Остаются native `CHAT_RESPONSE_MAX_TOOL_CALL_ITERATIONS=6`, Tasks-off,
   local embedding, subagents/background-off, общий anonymizer/#630 и
   совместимый v2 reader. Только шестой ход разрешает Search/Fetch; пользователь
   query/URL не задаёт. Восстановленный query по-прежнему не фильтруется по
   категориям/сочетаниям/целям; ранее принятый риск и последующий remask перед
   ordinary LLM сохраняются.

Update/create/rollback bodies проверены по фактической native ModelForm JSON
schema. Это проверка формата подготовленных изменений, не API/ACL/runtime PASS.
Применение начинается со свежего native GET и сверки owned baseline/version.
Rollback останавливает только принадлежащий стенд, возвращает прежний native
connection/model state и удаляет только созданную этим изменением Mini row.
Gateway rollback сохраняет Dummy provider credential; сохранённая byte-exact
копия исходника не разрешает включить прежний provider key. Chats, Files,
ledger, keys, signing/checkpoint secret и state не удаляются. При наличии v2
данных остаётся совместимый reader; downgrade БД не входит в rollback.

### Исправленный единый условный финансовый потолок

Оценка12.12 **8.9048608USD/$9 отозвана**. Для прежнего числа ходов и того же
Office-резерва остаются33logical model calls:26primary Luna+1Mini+до6повторных
OCR. Native fresh-session retry требует консервативно учесть до66physical
provider attempts, включая повтор уже оплаченного, но потерянного ответа.
Tool dispatch bounds остаются18logical; partial response не разрешает повторные
эффекты вне принятого #630 contract.

Дополнительно свежий native pricing metadata содержит Luna cache-write
ставку$0.50/M для retention выше12часов и input выше272k. У обеих моделей
`prompt_cache_retention` — поддерживаемый параметр; установленный SDK допускает
`in_memory`/`24h` и описывает24h default для non-ZDR. Поэтому наличие Router0
и отсутствие явного retention поля не подтверждают меньшую сумму.

Подготовлен **один кандидат17.8097216USD**, условный на фактический native
`in_memory` wire у main/OCR/Mini, прежние пределы input/output,6раундов,
parallel=false, отсутствие child/других paid routes, local embedding и Tasks-off:

| Часть | Physical attempts | USD с прежними верхними input/output ставками |
|---|---:|---:|
| Luna ordinary/Research, input922000/output4096 | 24 | 5.605728 |
| Luna Office, включая7Р, input922000/output16384 | 28 | 6.798064 |
| Mini после reload, input272000/output4096 | 2 | 0.444864 |
| До6OCR logical, input922000/output64000 | 12 | 3.342000 |
| Всего | 66 | 16.190656 |
| Native regional factor 1.1, без cache-read скидок | — | **17.8097216** |

Если итоговый `in_memory` не доказан, на этих же bounds дополнительная длинная
cache-write ставка даёт альтернативную консервативную сумму
**34.0369216USD**. Это не прибавка к17.8097216 и не второе разрешение тратить:
меньший кандидат при потерянном retention control неприменим. Изменение цены,
маршрута или эффективных лимитов требует STOP и пересчёта. **Ни одна сумма не
является финансовым разрешением или hard cap общей платформы.**

Финальный RO readback 13.12 перед закрытием бесплатного R&D подтвердил:
Luna/Mini — прямые native Responses aliases с in_memory, native ceilings
922000 / 272000 input; ставки и factor 1.1 согласуются с приведённой арифметикой.
В текущих ModelRow params пусты, vision/read ACL есть; Tasks-off и локальные
embeddings сохранены, OCR service payer не назначен. Каталог модели не заменяет
назначение модели в учёте бюджета: Mini и OCR ещё требуют штатного provisioning после
одобрения. Реальный Mini/OCR postguard этим metadata readback не доказан.
Публичные ставки [Luna](https://developers.openai.com/api/docs/models/gpt-6-luna)
и [Mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini) совпадают с
использованными; скидки не вычитаются. Новая формулировка 6 хода и разделение
сроков не меняют ceilings, 33 logical / 66 physical или кандидат 17.8097216 USD, округлённый до 18 USD.

До платного запуска остаются final source/qualified images;
обычный native UI route/catalog/request controls на окончательном стенде
(без Send до разрешения); выбранный и отдельно согласованный транспорт/окно;
нативный ledger/Mini assignment/OCR payer и единое финансовое разрешение.
Сохранённый c8 main closed-provider carrier не является Mini/OCR приёмкой или
финальным ordinary-user UI admit после новых изменений. Основной агент
представляет один общий потолок; ни private A/B, ни этот план его не активируют.
Самостоятельный Research с реальной моделью, нужный PDF/Files/OCR, полный
скачанный и проверенный DOCX, reload и смысл второй модели остаются приёмкой
самого сценария. Известный qualityFAIL и полный GOAL не закрываются подготовкой,
метаданными, бесплатной HTML/index проверкой или mock результатом.
Обязательный active-ci остаётся отдельным условием слияния и выпуска.
Его текущий billing block фиксируется отдельно от допуска к демонстрации.

## 14 декабря. Демонстрация и восстановление истории

В обычном чате после пяти ходов Luna выбрала поиск, нашла официальный PDF и
получила его через Files и OCR. В первой выдаче название компании осталось в
заголовке и в кодированном адресе файла. После исправления на сохранённом
запросе с пятью результатами название скрыто и точный адрес восстанавливается
для загрузки. В справке обнаружена опечатка в ссылке. Договор не создан.
Английское слово из инструкции OfficeCLI было принято за организацию и
совпало с ключом поисковой выдачи. Смена модели воспроизвела блокировку.
Итог двух окон по журналу расходов составил 0,043550775 доллара, включая OCR.
Оба временных доступа закрыты.

На версии 922d5dcc отдельно проверены два пути.

- В Linux без внешней сети LiteLLM 1.105.1 обслужил HTTP-запросы к локальному
  имитатору. При повторе запрос дважды пришёл на одну модель. При отказе
  основного обработчика запрос дошёл до другой модели. Системные инструкции,
  пользовательские сообщения и схема инструмента сохранились, исходные ФИО
  и компания не передавались. Ответ и аргументы инструмента восстановились.
  При отказе детектора на всех трёх маршрутах провайдер не вызывался.
- Проверена подпись сохранённой поисковой выдачи. Старый вызов с открытым
  защищённым адресом остановлен до отправки. Для отдельной репетиции в памяти
  смоделирован новый вызов с обезличенной ссылкой. После восстановления
  из снимка для Mini сохранены 27 элементов входа, 26 инструментов и шесть
  вызовов. Текст OCR восстановлен посимвольно, все 52 590 символов совпали.
  Исходный чат не изменялся. Платного вызова Mini в этой проверке не было.

Открыты новый сквозной прогон с реальным документом, проверка рендера и ответа
второй модели, межпровайдерное переключение с включённой защитой, качество,
задержки и выпуск. Актуальные решения и границы приведены в [#623](https://github.com/Kwentin3/corp-openweb-ui/issues/623).
