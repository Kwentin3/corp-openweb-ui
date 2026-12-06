# #630: допуск tools только после завершённого защищённого ответа

Статус: **предложение, не применено**. Изменение существующего пакета
`deploy/openwebui-patches/provider-response-v0.12.2/` требует отдельного явного
согласования. Нового пакета, SSE-парсера, буфера, receipt phase или wire-флага нет.

## Наблюдаемая причина

Research Run `022cd0513eae41e5bf7dd3d0dc9f1783` сохранил промежуточный подписанный
receipt/checkpoint, получил `response.output_item.added` с пустыми arguments, затем
чистую ошибку при проверке полного raw-вызова. Штатный consumer сохранил
`response_accepted=True`; `Cost.Filter.provider_response()` пропустил чистую ошибку.
После EOF штатный middleware извлёк накопленный placeholder и вызвал `search_web`
с `{}`. Проверка обязательного `query` остановила actual Search HTTP; это не
доказательство запрета effects для tool с необязательными аргументами.

Фактический вход: полный Workspace UI, 42 tools / 39 native schema-role bindings,
genuine Socket.IO SID и saved chat. Response barrier включён источником seed
fixture. Один native execute не равен одному сетевому поиску: actual Search HTTP=0.
Первый отказ и private evidence сохранены без изменения.

Опора — точный retained a621 `candidate-middleware.py`, SHA-256
`9fc3dcd88fd41205ac89d2da7b2a43861e27a87c49669a98fcdcc969238f3639`.
Его исходник находится под private `local/goal623-stage1/response-barrier-isolated/`.

- L4320–4348: `provider_response_filter_handler()` принимает только dict и вызывает
  `provider_response` для отдельного frame; `None` отвергается до вызова consumer.
- L5240–5979: итератор и per-frame admission; на нормальном EOF отдельного callback нет.
- L5979–6070: flush и сбор `function_call` из накопленного output, затем return usage.
- L6074: завершение `stream_body_handler()`; L6249–6252 проверяют лишь наличие saved
  chat, L6256 запускает tool. Вторая ветка L6628 имеет ту же проверку saved chat.
- Во всём точном middleware нет обращения к `response_accepted`. Helper L6101
  сохраняет уже полученный результат tool; он расположен после effects.

Следовательно, перенос `response_accepted=True` на terminal event сам по себе
не останавливает EOF: существующего after-stream before-effects assertion нет.

## Минимальное изменение, требующее review

В существующем provider-response пакете добавить один optional native Filter
completion hook `provider_response_complete` через существующий
`process_filter_functions`. Вызывать его для выбранных barrier functions сразу
после нормального окончания текущего stream iterator, **перед** flush и сбором
tool calls. Это server-internal вызов; provider payload и receipt не меняются.
Для новой версии Cost ON наличие completion method входит в согласованный
артефакт: старый consumer нельзя считать исправленным. OFF не выбирает эти функции.

Неприменённый source sketch (точка L5979):

```diff
                     # end of async for line in response.body_iterator
+                    if barrier_functions:
+                        await provider_response_complete_filter_handler(
+                            response, form_data, request, barrier_functions,
+                            filter_context, filter_extra_params,
+                        )
                     await flush_pending_delta_data()
```

Одна затронутая core source file — `open_webui/utils/middleware.py`; ниже полный
предлагаемый hunk seam, а не применённый patch artifact. Новый метод optional для
старых Filters: наличие `provider_response` само по себе не меняет их контракт.
Новая версия Cost consumer при ON обязана реализовать completion method; смешанную
старую версию consumer нельзя объявлять устранением #630.

```diff
 async def provider_response_filter_handler(response, response_data, request, barrier_functions,
-                                           filter_context, filter_extra_params):
+                                           filter_context, filter_extra_params,
+                                           filter_type='provider_response'):
@@
-            filter_type='provider_response',
+            filter_type=filter_type,
@@
         raise ProviderResponseFilterError(
             status_code=503, detail='Provider response rejected by a response filter.'
         ) from None

+async def provider_response_complete_filter_handler(response, form_data, request, barrier_functions,
+                                                    filter_context, filter_extra_params):
+    try:
+        complete_functions = []
+        for function in barrier_functions:
+            module = await get_function_module(request, function.id, load_from_db=False, function=function)
+            if callable(getattr(module, 'provider_response_complete', None)):
+                complete_functions.append(function)
+    except Exception:
+        # Reuse current iterator closure and fail-closed error owner.
+        return await provider_response_filter_handler(
+            response, None, request, [], filter_context, filter_extra_params,
+        )
+    if complete_functions:
+        await provider_response_filter_handler(
+            response, form_data, request, complete_functions, filter_context, filter_extra_params,
+            filter_type='provider_response_complete',
+        )
@@ stream_body_handler, immediately after async for response.body_iterator
+                    if barrier_functions:
+                        await provider_response_complete_filter_handler(
+                            response, form_data, request, barrier_functions,
+                            filter_context, filter_extra_params,
+                        )
                     await flush_pending_delta_data()
@@ stream_wrapper, immediately after async for original_generator, before outlet_task
+                if barrier_functions:
+                    await provider_response_complete_filter_handler(
+                        response, form_data, request, barrier_functions,
+                        filter_context, filter_extra_params,
+                    )
                 if outlet_task is not None:
```

Helper использует существующие загрузку Filter, signature injection, закрытие
iterator и `ProviderResponseFilterError`. Возвращаемый completion body игнорируется:
это assertion, а не переписывание provider payload. Consumer должен вернуть исходный
`body` без мутации. Callback не создаёт event, не интерпретирует SSE. Exact insertion
offsets сдвинутся после hunk; исходные точки a621 — L5979 и L7027. Это новая native
interface phase, поэтому extension-only решение без core review не заявляется.

В существующем `Cost.Filter` / `anonymizer_native.py`:

1. Промежуточные receipts/checkpoints сохраняются штатным Chats owner. Их наличие
   подтверждает сохранённое состояние, но не завершение текущего provider round.
2. В server-private request producer различаются receipt seen и terminal accepted.
   Установить terminal accepted только для штатного `response.completed` с
   завершённым/no-error response или соответствующего Chat Completions
   `finish_reason`, после проверки подписанного receipt текущего producer.
   Не считать `output_item.done`, arguments.done, `[DONE]` либо конец сокета
   успешным завершением.
3. Чистая ошибка при выбранном ON barrier вызывает существующий filter error;
   она не может оставлять право выполнить ранее накопленный partial tool call.
4. `provider_response_complete` проверяет завершённость текущего producer round;
   EOF после одного intermediate checkpoint отказывает. Метод не делает сеть,
   не выдаёт grants и не создаёт новый receipt/store.

Round identity уже существует: `receipt.producer.call_id` — новый signed call JTI
для каждого native LLM вызова. `bind_native_anonymizer_producer()` заменяет private
context целиком на новом inlet (L27–46 `anonymizer_native.py`), даже при прежних
actor/root/message и metadata object. Complete marker должен принадлежать именно
этому producer, а не общему root-chat latch. Проверка scope/token/call_id выполняется
существующим `provider_response_enabled()` (L381–399 `cost_filter.py`). Завершённый
A не открывает B: B получает новый context без terminal acceptance. Intermediate B
может сохранять checkpoint, но EOF/error B отказывает. Сохранённые SQL результаты,
receipts и effects успешно завершённого A не откатываются и не удаляются; сообщение
об отказе B должно сохранять уже достигнутый прогресс (принятое требование #630).

Для non-streaming уже существует единый `provider_response` до native обработки:
там допуск проверяется по полному response. Для fallback stream без server-side
tools нужен тот же EOF assertion до успешного завершения его wrapper; этот
маршрут нельзя объявлять покрытым одной правкой main tool loop.

## Проверяемые carriers и предел доказательства

| Carrier | Текущее поведение | Требуемое поведение ON |
| --- | --- | --- |
| Intermediate receipt → tool added/arguments → completed + verified terminal receipt → EOF | Допускается | Сохранить progress; допустить effects только после terminal и EOF assertion |
| Exact 022c: intermediate receipt → tool added(empty args) → pure error → EOF | Placeholder исполняется с `{}` | Существующий filter error; execute=0 |
| Intermediate receipt → tool added/arguments → EOF без terminal | Нет terminal assertion | Существующий filter error перед tools; execute=0 |
| Terminal без действительного receipt / чужой producer | Receipt admission должен отказать | Отказать; старый receipt не открывает новый round |
| Корректный terminal → следующий round только intermediate → EOF | Риск sticky acceptance | Сбросить round admission; execute второго round=0 |
| OFF | Выбранных barrier functions нет | Не менять исходный native маршрут |

Это source/evidence proposal, а не выполненная квалификация патча. При согласовании
нужны адресные NoNN tests с точными native carrier shapes, затем один ограниченный
actual route с checked cleanup; уже принятые baseline/102/fullcatalog не повторяются.
Нужны проверки продолжения, disconnect/iterator close и отсутствия effects; они не
подменяются успешным сохранением checkpoint или JSON счётчиком.

Office counterpart: Run `f5579b06…`, tag `goal623-native-office-real-ner-20261206-180741`,
успел actual child + load skill + typed inspect; signed SQL execution receipt для
inspect сохранён. Следующий apply остановлен raw-admission проверкой VALUE `set`
(позже `/body`); apply effect не выполнен. Его private cause trace SHA-256
`4377a6fdaa1a39a2bbded5a29b0ef1c6f987877a7dfa3975f5dbfbf4183767c2`.
Это другой первый отказ, чем Research key `query`; completion fix не выдаёт trust
этим values и не исправляет их. Он должен остановить effects неполного B, сохранив
успешный inspect A, а не маскировать VALUE-contract gap.

## Возражения и вариант отказа

Новый hook расширяет существующий core interface и потребует обновления package
hash/реестра патчей и карт при принятии. Это цена установленного отсутствующего
EOF seam, а не повод обходить owner слоем вокруг всех tools. Если такой core scope
не согласован, ON stream с server tools остаётся **не квалифицирован**; нельзя
объявлять проблему закрытой key-origin fix, обязательным query или terminal latch.
Удерживание tool carriers до response.completed здесь не предлагается: оно меняет
порядок/доставку stream и не является меньшим исправлением доказанного разрыва.

Maintenance: использовать один существующий package/patch-registry entry,
закрепить совместимые core+Cost source hashes и тестовые native images. Tracking
upstream completion seam и условие снятия backport следует дописать в существующую
запись `docs/infra-ops/patch-registry.md`, не заводить второй реестр. При каждом
upstream обновлении стоимость — rebase одной middleware seam и точная проверка
main/fallback/continuation, close/error/OFF; чужой native terminal contract может
измениться. Альтернатива отказа во включении ON server tools дешевле поддержки,
но не выполняет требуемый защищённый workflow. Optional hook сохраняет совместимость
старых Filters, поэтому сам факт обновления core без совпадающего нового consumer
не является security acceptance; установка должна быть связана действующими
source artifact pins, как остальной patch package.
