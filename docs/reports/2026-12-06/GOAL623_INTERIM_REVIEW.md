# GOAL #623: материалы предварительного ревью

> **Исторический снимок до упрощения контракта.** После комментариев ревьюверов владелец09.12 очистил GUI GOAL и поручил рефайн. Текущая цель, доверенный серверный контур и порядок продолжения находятся в [#623](https://github.com/Kwentin3/corp-openweb-ui/issues/623). Описанная ниже реализация7e и её FAIL/evidence сохраняются; её сложные механизмы не являются обязательной архитектурой нового контракта. Подготовка рефайна не запускает реализацию.

Обновлено 9 декабря 2026 года. [Контракт и запись исполнения #623](https://github.com/Kwentin3/corp-openweb-ui/issues/623), [draft PR #627](https://github.com/Kwentin3/corp-openweb-ui/pull/627), [обсуждение ядра #630](https://github.com/Kwentin3/corp-openweb-ui/issues/630).

**GOAL на паузе по решению владельца. Анонимизация на рабочем портале OFF. Продукт не принят.** Сейчас запрашивается предварительное ревью подхода, сложности и достаточности доказательств. Merge, rollout, новая модель, платные проверки и возобновление GOAL этим документом не запрашиваются.

## Точный срез и порядок чтения

Ревью кода: **`7e417752d9bb73ff09fb2cfc95ab0259250a2099`**. Этот пакет материалов меняет только документацию; исходники остаются на указанном срезе.

- [Полный diff от зафиксированной базы](https://github.com/Kwentin3/corp-openweb-ui/compare/8a70aff088a102c1af6e66e22e244fef8088a553...7e417752d9bb73ff09fb2cfc95ab0259250a2099): **126 файлов, +39 547/−214**, включая тесты, отчёты и исторические предложения. База — `8a70aff088a102c1af6e66e22e244fef8088a553`, также merge-base с локальной main при подготовке.
- [Изменения после предыдущего ревью](https://github.com/Kwentin3/corp-openweb-ui/compare/31f0cca9603906cf95d8fee90948fcec00ac5834...7e417752d9bb73ff09fb2cfc95ab0259250a2099): 63 файла, +13 681/−546. Полный предыдущий [снимок материалов от 06.12](https://github.com/Kwentin3/corp-openweb-ui/blob/7e417752d9bb73ff09fb2cfc95ab0259250a2099/docs/reports/2026-12-06/GOAL623_INTERIM_REVIEW.md) сохранён в Git.
- [Единый технический отчёт на этом срезе](https://github.com/Kwentin3/corp-openweb-ui/blob/7e417752d9bb73ff09fb2cfc95ab0259250a2099/docs/reports/2026-12-06/GOAL623_WORKSPACE_REAL_RUNTIME.md): подробности, первые FAIL/UNKNOWN, source pins и rollback. Читать адресные разделы по таблице ниже; это история, отдельные ранние статусы уже сменились.
- [Active CI исходников 7e](https://github.com/Kwentin3/corp-openweb-ui/actions/runs/48377179234) и [Portal help](https://github.com/Kwentin3/corp-openweb-ui/actions/runs/48377179111) — **SUCCESS**, статус обновлён при подготовке этого пакета. Это не продуктовая приёмка.

Краткий вывод автора: имеются работающие инженерные срезы, но нет основания включать продукт. Главный семантический блокер — одновременно сохранить recall и снизить лишние замены. Одна замена NER на GLiNER этого не решила. Отдельно не завершён полный Office-сценарий. Отсутствие новой БД и небольшой последний diff сами по себе не доказывают KISS всей реализации.

## Продуктовый контракт, который нельзя незаметно сузить

Все чатовые модели и действующие пути должны проходить общую обработку: Workspace, Chat Completions/Responses, история, tools/results, дочерние и служебные запросы. Модели нужен полный фактический контекст — system/profile/Skills/history/tools/results, без усечения ради скорости.

Принятые критерии: 100% подписанных реквизитов/контактов, не менее98% ФИО/компаний/адресов, ни одного целиком пропущенного участника или смешения участников, точное восстановление, не более1% лишних обычных букв/цифр. API p95: ≤2s на5k и ≤10s на25k. Для трёх сотрудников: дополнительное ожидание полного основного хода ≤15s без времени внешней LLM. Это критерии согласованных наборов/маршрутов, не гарантия для произвольных документов.

Исключения уже приняты владельцем: исходные PDF идут в OCR Luna; Research получает настоящие query/URL и защищает возвращённый текст; обычные изображения отправляются выбранной модели с предупреждением. Для Office модель смотрит обезличенный макет, затем локально подставляются оригиналы; финальный PNG модели не отправляется. Постоянный текст и два изображения именно версии корпоративного шаблона48b разрешены. Голые20цифр считаются банковским счётом только при банковском контексте. Общего обхода по модели, ключу или имени инструмента нет.

## Что подтверждено и где кончается доказательство

| Срез | Подтверждено | Чего это не подтверждает |
| --- | --- | --- |
| Полный основной native UI main/plain ход, три сотрудника | 10.639684088s≤15; захвачены system/history/profile/Skills, 46tools/43roles, полный контекст сохранён | Browser/Office/image SLA, ответы и полезность настоящих внешних моделей |
| API детектора с текущим SM+Slovnet | 20×5047: p95 1.713869s; 20×24806: p95 6.451990s; 40HTTP200, ошибок0 | Те же пределы после смены detector/config; скорость отклонённой GLiNER |
| Каталог/исключения | Последняя принятая матрица54:36positive/12denial/6Tasks;13employee models/5connections; проверены отдельные OCR/image/Research пути | Закрытие всего продукта, всех vendor/fallback путей и реальная полезность Research |
| Обычный JWT API, R6 | 174checks,12cases,10fixed-provider requests;5настоящих продолжений с полными9messages, typed toolJSON и returnedIDs; opaque отказ доissuer/provider | Лицензированный1С, реальные vendor Responses, browser/paid приёмка |
| Барьер ответа/эффектов #630 | Инженерные SQL/history/partial/EOF/cleanup сценарии в указанной в отчёте области; committedA сохраняется при отказе следующего раунда | Отсутствие потери uncommitted partial при DBfailure; весь release image и все потребители |
| Office | Новый пакет собран, ZIP/metadata проверены, actual схема и native conversion квалифицированы в ограниченной области | Импорт нового image на HOME, полный новый прогон, итоговый DOCX/PNG/File71/F9/визуальная приёмка |
| Качество | Метрики ниже сохранены с raw evidence и exact Session roundtrip | Независимый итоговый PASS и готовность включения |

Старые catalog164 FAIL/незавершённый111-call run, v11 FAIL и дефект его LABELED-счётчика не переименованы в успех: см. предыдущие материалы и единый отчёт. Поздние принятые матрицы имеют собственную область, не пересчитывают всю старую матрицу.

## Главный блокер: качество, а не доказанный недостаток RAM

Текущий b89 состоит из10вымышленных документов,121gold=78identity+43labels,70ordinary controls,11subjects. После разработки на этих данных это **SEEN development**, не независимая итоговая приёмка.

| Метрика | Текущий SM+Slovnet, SEEN | Единственная проба GLiNER UINT8 |
| --- | --- | --- |
| Закрытые gold / labels / identity | 121/121;43/43;78/78 | 121/121;43/43;78/78 |
| Лишние обычные alnum | **100/3895=2.567394% — FAIL** | 29/3895=0.744544% на b89 |
| Changed controls / cross / exact restore | 0/70;0;10/10 | 0/70;0;10/10 |
| Старый обязательный положительный пример с АНО | Ранее sole Spacy ORG находил цель | **Raw0/23 и final0/23 — целиком пропущена, кандидат FAIL** |

Вымышленная организация контроля — АНО «Центр практики Маячный». Точная старая строка866chars сохранена без изменений. По реконструкции штатного chunker цель[68,96) целиком внутри первого chunk[0,251); trace фактической токенизации не сохранялся. Пропуск уже присутствует в raw recognizer output до field enhancer. Иная ООО в документе найдена, но это не закрывает пропущенную АНО. Подтверждённого независимого ORG owner, закрывающего цель в испытанной композиции, нет.

Испытание заменяло только output owner SpacyRecognizer штатным GLiNERRecognizer с3labels, threshold0.30, chunk250/50, ONNX CPU2/1sequential; Slovnet/FIO/RF/fields/Session сохранены. spaCy pipeline продолжал вычислять ner. Поэтому это не измерение полного удаления вычислений spaCy.

Использованы11из13разрешённых входов; после регрессии latency и повторов не было. Native24.072s включает startup4.954s; process peak RSS≈1.64GiB при caps3GiB/2CPU. Это не whole-cgroup peak, минимум RAM, APIp95 или аппаратная спецификация для принятого продукта. Временные runtime/modelcopies/units убраны,15соседей сохранены. Private candidate010214bf не включён в PR, не активирован.

В baseline compatible marker type120/121: скрытие и точное восстановление сами по себе не доказывают правильный тип метки или качество будущего модельного ответа.

Простые POS/constructor/corroboration filters тоже отклонены: служебные роли бывают PROPN, а требование нескольких распознавателей теряет легитимную single-owner организацию. Точечное исключение по слову АНО или настройка порога под этот пример не предлагаются.

## Office: исправление источника схемы есть, готового файла нет

Последний полный прогон4ac дошёл до6fixed-provider calls/6equal fullcontexts/74NN и только2effects — load guide/inspect. Новая команда `apply_office_batch.commands[0].command=raw-set` получила ORG и была остановлена до записи документа. Это обычный публичный CLI-глагол; полный файл не создан.

Исправление публикует все14глаголов pinned OfficeCLI1.0.152 из его dispatcher через тонкий DTO. Enum — ручная проекция закреплённого dispatcher, не автоматически получаемый live registry; стоимость синхронизации при обновлении CLI нужно оценить. Разрешение получается из подписанной схемы текущего producer/actor/root и точных command/op slots. XML, text, path, find/replace остаются динамическими. Проверить нужно всю эту цепочку, а не только enum.

Actual полный пакет собран [CI339](https://github.com/Kwentin3/corp-openweb-ui/actions/runs/48367310215) изsource0bdea363. ZIP artifact16316301014 скачан и проверен, SHA совпал. ImageID из CI — `436b500d175b4204d295c0e9a1e53c4cb1055c19787a5504e0d6a1f26948f46f`. HOME transfer/import **не запускался**: configID/RootFS mapping и actual HOME readback неизвестны.

Новая schema pin54c8 опубликована в7e; actual app7dcc/Python3.11.16/FastAPI0.142.2/Pydantic2.13.5 и locked dependencies проверены. Native conversion:14schemas/currentroles14/signed roundtrip; oldpin/foreign0, driftdeny. Prefix183924 подтвердил эти границы, затем сам diagnostic script отказал на deepcopy(Session RLock). Весь script не PASS. Отдельный поздний184032 результат сохранён; product Session/restore owner не менялся. Старый app-only preview381d, падавший на отсутствии sibling module, не используется как доказательство нового пакета.

Следующая продуктовая проверка после отдельного возобновления — actual Office-файл на exact source/image, без нового круга проверки уже принятых проверок. Нужны обезличенный preview, локальная подстановка, конечный файл, File/ACL, final render/F9 и осмотр вёрстки. Владелец делегировал осмотр вымышленного файла агенту; конечного результата для этого сценария ещё нет.

## Где смотреть необходимость и стоимость сложности

| Контракт | Основные исходники | Вопрос |
| --- | --- | --- |
| Финальный внешний запрос и ответ | [guardrail.py](../../../deploy/litellm-anonymizer/guardrail.py), [detector client](../../../deploy/litellm-anonymizer/anonymizer_detector.py) | Сохраняется ли весь фактический контекст на CC/Responses/auxiliary; есть ли путь без обработки или fallback на оригинал? |
| Обратимость и durable state | [Session/checkpoint](../../../deploy/litellm-anonymizer/anonymizer_context.py), [контракт](../../../deploy/litellm-anonymizer/proposals/saved-history-checkpoint.md) | Session остаётся единственным владельцем соответствий? Не дублируют ли RAM/Chats.meta/protocol binding смысл и полномочия? |
| Server-side разрешение и статика | [anonymizer_native.py](../../../deploy/openwebui-budgets/anonymizer_native.py), [provenance.py](../../../deploy/openwebui-budgets/provenance.py), [cost_filter.py](../../../deploy/openwebui-budgets/cost_filter.py), [auth](../../../deploy/openwebui-budgets/litellm_auth.py) | Источник, неизменность и разрешение проверены у native owner? Может ли строка/кеш/метаданные незаметно стать разрешением? |
| Распознавание и контекст полей | [detector.py](../../../services/anonymizer/detector.py), [field_context.py](../../../services/anonymizer/field_context.py), [address](../../../services/anonymizer/address_recognizer.py) | Готовые recognizers сохраняют смысл, а field owner исправляет общий подтверждённый разрыв или уже стал самостоятельным NER/словарём тестов? |
| Барьер до server effects и EOF | [provider-response package](../../../deploy/openwebui-patches/provider-response-v0.12.2/README.md), [manifest](../../../deploy/openwebui-patches/provider-response-v0.12.2/manifest.json), [реестр](../../infra-ops/patch-registry.md) | Нативный порядок commit/emit/effect и единый cleanup соблюдаются на нужных путях? Какие части можно удалить с появлением supported upstream seam? |
| Office-native контракт | [app.py](../../../services/officecli-openapi-proof/officecli_openapi_proof/app.py), [auto-attach](../../../deploy/openwebui-functions/officecli_auto_attach_filter.py), [public-command boundary](../../../deploy/litellm-anonymizer/test_public_commands.py) | CLI остаётся владельцем vocabulary, Files/OfficeCLI — файла, Session — восстановления? Есть ли новый самостоятельный whitelist/state/permission owner? |

#630 содержит историческое исходное предложение в теле. Текущий пакет и полномочия читать по manifest/реестру и [последнему implementation comment](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7484226474), с учётом [уточнения владельца](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7480513529): новый самостоятельный core patch требует approval; доделка существующего пакета — нет. Сейчас пакет меняет3core-файла OpenWebUI (middleware/main/router), не «только две строки». Исторические proposals в PR не равны установленным патчам.

## Обязательный остаток и внешние неопределённости

- Итоговое независимое качество после фиксации подхода; APIp95 и три сотрудника на изменённом detector/config. Прежний SLA-проход нельзя переносить на другую модель.
- Полный Office/children и обычный сотрудник; полезный real-LLM Research/Office, реальные vendor/fallback/error/recovery/usage пути в объявленной области.
- Лицензированный readonly1С цикл не выполнен: [запрос #629](https://github.com/Kwentin3/corp-openweb-ui/issues/629#issuecomment-7455072244). Есть source contract, это не сквозной цикл.
- Политика numeric order_id, совпадающего с известным ИНН, не решена. Текущий native field owner сохраняется; whole-string draft не принят.
- Новый платный план не согласован: historical1USD/остаток не разрешают новые расходы; полный emitted input/auxiliary cost bound ещё нужен. Число primary calls само по себе не ограничивает весь расход.
- Проверка TLS участка GATE→VPS неизвестна, вопрос владельцу отложен. Сертификат до02.03.2027; renewal owner назначить до16.02.2027.
- Финальные artifacts/deploy/rollback/handoff и employee acceptance не завершены. На портале8GiB RAM подключены полностью; резерв ради тестов не снижали. Для изолированных работ выбран HOME.

На паузе owned-процессов нет; HOME импорт нового Office image не начинался, ценные ZIP/images/evidence/rollback сохранены. Текущая подготовка документов не возобновляет выполнение GOAL. Защита на портале OFF; это не утверждение, что за всю историю проекта production вообще не менялся.

## Просьба ревьюверу

Нужен предварительный вывод, а не новое испытание всей системы:

1. **Качество:** есть ли обоснованный общий подход, сохраняющий single-owner recall при extra≤1%, или перед продолжением нужен иной кандидат? Не принимать b89 improvement, точечные исключения и уменьшение recall за решение.
2. **KISS/native:** какие runtime-контракты действительно нужны для обнаруженных разрывов, а какие можно убрать штатным механизмом? Указать конкретный owner/path и потерю, которую альтернатива предотвращает; оценивать всю поставку, а не последнюю правку.
3. **Границы безопасности:** где остаётся конкретный путь раскрытия динамики, неверного восстановления, допуска команды до сохранения либо потери полного model context? Указать сценарий и функцию.
4. **Доказательства:** корректно ли отделены source/component/prefix, fixed-provider native, реальная модель и ordinary employee acceptance? Отдельно оценить source pin54c8 по prefix183924 при terminal FAIL самого diagnostic script и отсутствии нового full Office. Что блокирует следующий изолированный шаг, а что только выпуск?
5. **Следующий шаг:** поддержать ограниченное продолжение Office-интеграции после resume, сначала пересмотреть подход к качеству либо предложить иной минимальный порядок. Назвать blockers для разработки отдельно от blockers для production.

Формат ответа: verdict; для каждого блокирующего замечания — источник/функция, наблюдаемый или предполагаемый сценарий, нарушенный контракт, минимальное исправление или поддерживаемая альтернатива. Предположение отличать от подтверждённого дефекта. Необязательные улучшения перечислить отдельно. Старые принятые проверки повторять только при существенном изменении/новом evidence/обязательном CI.

## Сопоставление с приватными evidence

Полные provider payloads, checkpoints, ключи, журналы и содержимое private local не публикуются. Хеши ниже — указатели для сверки с оператором, не самостоятельное доказательство воспроизводимости. Без доступа к raw reviewer оценивает опубликованные исходники и границы представленных результатов.

| Evidence | SHA256 |
| --- | --- |
| Frozen b89 corpus | `b89dfd61bc5b4e028fc1aaf12c450e340547480dd9d8c34a659138ef1036d0b9` |
| Единственный GLiNER native output | `8f4f90d350302c274fef2f768841d79e398435d9cfc4e900310a554ef36fafa5` |
| Saved output → e964/actual Session | `8d6d2e2efda1eda632ef618a93af12d8e02bc1ff4538ff0fe351459862d3547b` |
| API R6 outcome | `2b1fd5968d9487ede2e1029108b442d860a1b72eecd7aa5970a9d5645217cbaa` |
| Последний full Office FAIL outcome | `683f7719b3746663f60b5a25650ece4084fda1ea5b9470c3692443dad01905cb` |
| Actual Office OpenAPI / опубликованный pin | `54c8a4de8229b325455c119165151d2598ec1f2603bec7507fa97a5fd75f9c8b` |
| Новый Office ZIP | `c001c137d1b2c59d225b3aeb83634c6d29ef36e7b9665dff21efc8d643118b5f` |
| Required schema prefix, script terminal FAIL | `0313716215eb5ce166b74ec937cb92878a1b6dfb4f9811edca912c8461e54b85` |

Это точка входа для ревью. Единственный текущий контракт и запись исполнения остаются в #623; решения и новые разрешения принимаются там и в рабочем чате владельца.
