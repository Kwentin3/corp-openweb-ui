# Отклонённый вариант: checkpoint до отправки модели

Это отдельный reviewable diff, а не применённый патч. Исходники установленных
OpenWebUI/LiteLLM, образы и работающие контейнеры не изменялись. Решение о правке
ядра остаётся за владельцем GOAL.

**02.12.2026: вариант отклонён по [независимому ревью RFC #630](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7352412304).**
Необходимость новой core-фазы не доказана: штатный CustomGuardrail уже видит
окончательный запрос. Предложенный endpoint также несовместим с действующим
budget auth для shared bearer и создаёт Logging snapshot до успешного masking.
Этот diff не применяется и не развивается. Он сохранён как история рассмотренного
варианта, а не инструкция по установке.

Следующий рассматриваемый путь — квитанция в существующем native response/stream
и её сохранение штатным владельцем истории; приватные исходники для recovery
извлекаются существующим auth adapter до Logging. Это ещё не принятый runtime:
нужно доказать фактическое прохождение данных, отмену/частичный ответ, восстановление
и отсутствие PII в логах на ошибках. Качество распознавания остаётся FAIL.
Ниже сохранено первоначальное предложение и его невыполненные обязательства.

**03.12.2026: уточнение по [дополнению к ревью](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7353908951).**
Ограниченный replay точных native тел подтвердил, что non-stream сохраняет ответ
до outlet, а обычный сбой receipt в stream не останавливает последующие text/tool
events. Поэтому простое перенесение сохранения в outlet/stream не даёт требуемой
гарантии. Подготовлен [отдельный узкий вариант](new-response-phase-v0.12.2.md)
для одного существующего middleware.py: ранняя generic response-фаза и терминальная
ошибка с закрытием native iterator. Это другой, пока не согласованный и не
применённый proposal; никаких LiteLLM/preflight/нового хранилища в нём нет.
Первоначальный пятифайловый diff ниже остаётся отклонённым.

## Подтверждённая проблема

Обычный `request` Filter действительно выполняется на первом запросе, resume и
последующих tool rounds. Утверждение, что он вызывается только сначала, было
ошибочным и отозвано.

Однако это ещё не финальный payload. На синтетическом примере выполнены реальные
функции текущего образа: native merge параметров из `model.info.params.system`,
`apply_params_to_form_data`, вычисление `base_system_prompt`, нормализация и
подготовка Router. Перед `request` Filter ФИО находится только в native metadata
`base_system_prompt`, но отсутствует в body. Router добавляет его в CC `system`,
а затем в Responses `instructions`. Поэтому checkpoint одного раннего body
не доказывает полноту окончательного контекста.

У существующего `/guardrails/apply_guardrail` отдельный подтверждённый пробел:
native Logging создаётся, но затем endpoint передаёт guardrail заново собранный
`request_data` без этого владельца и не имеет typed поля для квитанции.

## Минимальный вариант

`native-preflight-option.patch` меняет пять core-файлов из точных runtime-образов:

| Файл | Изменение |
| --- | --- |
| `open_webui/utils/filter.py` | Фаза штатного Filter `provider_request` на готовом payload. |
| `open_webui/routers/openai.py` | Вызов этой фазы после Model params/system/CC–Responses conversion, перед сериализацией и HTTP. |
| `litellm/types/guardrails.py` | Полный native request и recovery sources на входе; отдельный typed `guardrail_metadata` на выходе. |
| `litellm/integrations/custom_guardrail.py` | Необязательный `async_preflight_hook`; по умолчанию явный отказ, без LLM-вызова. |
| `litellm/proxy/guardrails/guardrail_endpoints.py` | Сохранение auth/Logging владельцев, один вызов выбранного guardrail и очистка request snapshots. |

Финальная фаза использует существующий dispatcher Functions и его порядок,
Valves и контекст. Ранний `request` Filter не переносится и не вызывается второй
раз вместо нового обработчика. Нет нового сервиса, endpoint, SSE-события,
собственного транспорта либо второго masking owner.

Вариант без финальной фазы потребовал бы повторять в раннем Filter подготовку
Router: Model params, system variables, нормализацию и API conversion. Это второй
владелец подготовки и гонка между двумя версиями payload. Диагностический
`capture_provider_context` не подходит: у него нет бизнес-extension callback,
и перенос checkpoint в журнал смешал бы владельцев. Делегированный portal token
для записи из шлюза расширил бы полномочия и сетевые зависимости.

## Auth и отсутствие recovery sources в логах

Первая FastAPI dependency разбирает typed внешний envelope и перед auth переводит
native parsed/json/raw body на `native_request` штатными cache/body helpers.
Следующая dependency остаётся прежней: `user_api_key_auth`. Она проверяет ровно
inner model, tools и provenance обычным установленным адаптером. Outer model или
metadata не используются как fallback.

Это требования предложенного кода, а не результат выполненного HTTP-теста новой
схемы: порядок FastAPI dependencies и отрицательные outer/inner случаи ещё должны
быть проверены в разрешённой изолированной среде. Для legacy text-входа формат
сохраняется; новый full-request режим требует пару `native_request`/`native_api`.

После auth endpoint снова берёт очищенный native cached body и обновляет raw/json
представления **до** создания Logging. `recovery_texts` остаётся только локальным
параметром обработчика; оно не включается в SDK request data, metadata, snapshots
или ответ. `repr=False` не считается механизмом удаления. После masking обновляется
штатный snapshot и сообщения Logging.

На control-plane preflight общая фаза пропускает автоматический запуск guardrails,
чтобы выбранный `async_preflight_hook` выполнил тот же native masking путь один
раз. Это серверное решение для endpoint без provider call; обычный inference
не получает клиентского opt-out. Не поддерживающий preflight guardrail даёт 400.

## Обязательства расширений после согласования core

1. Финальный `provider_request` получает точное native body и существующие headers.
   Он вызывает native guardrail endpoint через тот же gateway, проверяет ответ и
   атомарно сохраняет подписанную квитанцию через native Chats owner **до** возврата
   body для HTTP-отправки. При ошибке отправки модели нет.
2. Подпись и проверка квитанции принадлежат существующему provenance codec.
   Actor/root/model/producer берутся только из проверенного контекста. Нет PII map,
   исходных значений, финансовых данных в usage либо новой таблицы.
3. Квитанция содержит инвентарь меток, URL hashes и привязки источников/protocol
   calls; canonical request digest и native API связывают её с фактическим body.
   Существующий issuer обновляет свой CALL token после checkpoint; права и payer
   не меняются. Шлюз перед inference требует это подтверждение, а не доверяет
   клиентскому metadata-флагу.
4. После потери RAM тот же guardrail восстанавливает значения по exact length/HMAC
   из ACL-owned исходников. Recovery не зависит от повторного NER. Отсутствующий
   источник, неоднозначность или превышение лимита дают отказ до provider call.
5. Источники остаются в native history/Files owner. `assistant.meta.owui_anonymizer`
   хранит один формат подписанных квитанций по producer; текущий request map — RAM.
6. Raw masked protocol хранится отдельно от employee display через подтверждённые
   native поля и подписанные source slots. Инвентарь не даёт foreign marker права
   читать карту. Новый текст «Александра Петрова» не связывается с падежной формой
   прежнего «Александр Петров»; это новая exact PERSON строка.

Endpoint вызывает метод найденного `active_guardrail`, не создавая новый
`CorporateAnonymizer` или `ContextCache`. Тот же экземпляр должен обслуживать
default-on inference. Текущая установка имеет один CLI worker; равенство двух
registry lookup путей и поведение при reload в новом режиме ещё не проверены.
Новый registry или отдельный владелец lease не предлагаются.

При потере RAM между успешным preflight и inference шлюз обязан отказать **до**
provider call, если требуемые метки не восстановлены. Автоматического цикла
same-request retry нет. Следующая обычная попытка сначала заново выполняет
preflight с ACL-owned исходниками и проверкой length/HMAC; если исходник
недоступен, возвращается конкретная ошибка источника. История и encrypted
reasoning не удаляются. Эта recovery-семантика ещё не реализована и не принята.

Service clients, которые отправляют запросы мимо Router, должны использовать ту
же preflight операцию в своём существующем final transport owner. До этого новый
режим включать нельзя. Шлюз должен отвергать запрос без checkpoint, включая новые
алиасы и неподдерживаемые пути. Поддержка encrypted reasoning, потери RAM,
cancel/partial response и текущего direct-tool protocol требует отдельной приёмки.

## Что проверено и что ещё не проверено

Проверены точные image/source identities, фактическая цепочка подготовки на
репрезентативном входе, AST всех предложенных файлов и `git apply --check` на
изолированных копиях исходников. Ничего не применялось к установленным пакетам.
Хэши опоры и размеры diff находятся в `native-preflight-option.sources.json`.

**После разрешения** нужны isolated-image проверки FastAPI dependency ordering,
outer/inner provenance mismatch, snapshot без recovery texts на успехе и ошибке,
нулевой provider call до durable checkpoint, native budget accounting, все round
calls/auxiliary paths, восстановление после потери RAM и cancel до первого события.
Существующие 14 feature и 25 HTTP PASS относятся к ранее принятому срезу, а не к
этому proposal и не доказывают его приёмку. Плагинные preflight/recovery обработчики
ещё не реализованы и режим не включён.

Откат: вернуть предыдущие неизменяемые образы и оставить новый режим выключенным.
Новых таблиц и миграций нет. Подписанные технические квитанции в native metadata
можно сохранить; старый код ими не пользуется. Пока patch не применён, откатывать
в runtime нечего.
