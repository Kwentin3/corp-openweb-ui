# #630: завершение защищённого раунда перед server-side tools

Статус: **переработанное предложение; код не реализован и не согласован**.
Отвечает на [ревью 7463359115](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7463359115)
и [дополнение 7463719536](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7463719536).
Первый срез — доказанный разрыв основного `stream_body_handler` перед tools.
Прежняя вставка после `[DONE]` в `stream_wrapper` **отозвана**: завершение уже
выдано и outlet запущен. Fallback остаётся обязательной частью приёмки #623.

Предлагается изменить существующий пакет `provider-response-v0.12.2`, только
один core-файл `open_webui/utils/middleware.py`, и существующие расширения.
Добавление terminal-поля **меняет signed receipt contract**. Новых receipt phase,
carrier, store, SSE-парсера, буфера, provider client или dispatcher tools нет.
Реализация требует отдельного разрешения; данный документ его не предоставляет.

## Наблюдаемое расхождение и источники

Research Run `022cd0513eae41e5bf7dd3d0dc9f1783`: intermediate checkpoint →
`response.output_item.added` с пустыми arguments → чистая ошибка → EOF →
native `search_web({})`. Actual Search HTTP=0 из-за обязательного `query`;
для tools с необязательными аргументами это не запрет effects. Полный Workspace UI,
42 tools / 39 native schema-role bindings, genuine Socket.IO SID и saved chat.
Первый отказ и private evidence сохранены. Исправление статических tools по #623
не устраняет самостоятельный EOF-разрыв и не входит в этот proposal.

Опора расширений — `8ffff991e7bb6892aa8ea353b5e78ed8e57a18a6`:

| Источник | SHA-256 |
| --- | --- |
| retained a621 `response-barrier-isolated/candidate-middleware.py` | `9fc3dcd88fd41205ac89d2da7b2a43861e27a87c49669a98fcdcc969238f3639` |
| retained `review630-scope/runtime-utils-filter.py` | `744b35d55b77411a52133e211d3d60fe3f78a8910cd30aeeec5b1448366ee990` |
| `deploy/litellm-anonymizer/guardrail.py` | `c7f3e5778e4f6a6025163d76571c211eac65fef2b8b2ab6887ade6b21568240f` |
| `deploy/openwebui-budgets/cost_filter.py` | `c0daa71ebdf7aa909a047fb407c612532e2fcf43ec72ee18033856187fb88186` |
| `deploy/openwebui-budgets/anonymizer_native.py` | `1f12c552d6f460d00a6035624697e98ad052e1bcf24036002e1303fdb4d3ae23` |
| `deploy/openwebui-budgets/provenance.py` | `8a87e923666018fac497bcc91c85d3884577e4db6021b45eb9e3cb8d50594cf7` |
| `deploy/openwebui-budgets/litellm_auth.py` | `5f0aa719acc3b9ce868e5f3cc65e03bbe9b0f13a71b01cc66616b91b96c1f4f5` |
| retained `research-native-scope/installed-utils-misc.py` | `9098c447441e2f6bfa529ae8506a03acab6400a8205c7942e86b004c07833068` |

Retained paths относительно private `local/goal623-stage1/`, не опубликованные
исходники. Их сверили чтением; core/app/NN не запускали. Это исходные pins,
не новая сборка. При интеграции изменённых расширений pins необходимо обновить.
Параллельный static candidate затрагивает guardrail/issuer/provenance: terminal
hunks необходимо перенести на их точные принятые bytes перед реализацией. Таблица
остаётся опорой8ffff991, а не утверждением совместимости с ещё не объединённым
candidate. Незатронутый Cost не требует нового hash ради исправления документа.

В middleware9fc L4295–4317 selector вызывает native predicate через
`process_filter_functions`. **Исключение не проглатывается**: `except` вызывает
handler с `None`, он закрывает iterator и поднимает `ProviderResponseFilterError(503)`.
L4320–4348 handler допускает только dict-frame; `None` не достигает consumer.
После frame-loop L5981 начинается flush, L6050–6070 собираются `function_call`
без проверки status/terminal. L6256 и вторая native ветка исполняют tools.
Outlet выполняется позже tool-loop.

`guardrail._attach_receipt` L529–562 дедуплицирует inventory/protocol/revision:
на terminal receipt обычно нет. `anonymizer_native` L126–143 ставит
`response_accepted` после любой receipt; `Cost` L407–408 пропускает чистую ошибку.
В `provenance._anonymizer_receipt_payload` L150–195 нет signed terminal binding.
Нельзя считать подпись прежнего snapshot подписью завершения или переопределять
для этого смысл `request_sha256`.

## Владельцы и минимальный seam

| Значение → существующий владелец | Контракт и потребитель |
| --- | --- |
| Admission аргументов/terminal → `guardrail.py` | Допущенный native terminal → прежний signer |
| Подпись/проверка/merge → `provenance.py`, `litellm_auth.py` | Один signed receipt contract → native consumer/Chats |
| Current producer и SQL persistence → `anonymizer_native.py` | Проверенные actor/context/producer и commit/readback → Cost |
| Opt-in и terminal/error decision → `Cost.Filter` | Состояние текущего вызова → completion assertion |
| Порядок EOF → effects → middleware | Один native Filter-вызов перед сбором tools |

`stream()`/`provider_response` видят frames, но не normal EOF или `[DONE]`;
`outlet()` находится после effects. Между iterator и сбором tools Filter-вызова
нет. Before-tool Filter в этих execution branches также нет. Замена каждого tool
вторым dispatcher не является меньшим решением. Один producer/latch/error fix
не закрывает тихий EOF. Это отсутствующий seam; extension-only устранение не доказано.

### Core: основной loop и отказ несовместимой пары

Proposed hunks, не применённый patch. Capability добавляет middleware после
`**extra_params`: request JSON не является её источником. Signature injection
остаётся у `utils/filter.py`; его optional dispatch не переписываем.

```diff
@@ stream_body_handler: filter_extra_params, before native selector
                     filter_extra_params = {
                         '__body__': form_data,
                         '__response_status__': response.status_code,
                         **extra_params,
+                        '__provider_response_completion__': 'server-tools-v1',
                     }
@@ get_provider_response_filters: after predicate, before append
             if enabled:
+                if (callable(getattr(module, 'provider_response_enabled', None))
+                        and extra_params['__body__'].get('stream') is True):
+                    if (extra_params.get('__provider_response_completion__') != 'server-tools-v1'
+                            or not callable(getattr(module, 'provider_response_complete', None))):
+                        raise ValueError('Protected stream completion is unavailable')
                 barrier_functions.append(function)
@@ provider_response_filter_handler: existing dispatcher
-                                           filter_context, filter_extra_params):
+                                           filter_context, filter_extra_params,
+                                           filter_type='provider_response'):
@@
-            filter_type='provider_response',
+            filter_type=filter_type,
@@ stream_body_handler: after normal async-for, before L5981 flush
+                    if barrier_functions:
+                        await provider_response_filter_handler(
+                            response, {}, request, barrier_functions,
+                            filter_context, filter_extra_params,
+                            filter_type='provider_response_complete',
+                        )
                     await flush_pending_delta_data()
```

Completion получает пустой **внутренний dict**, не `Response` или `None`: иначе
существующий handler отвергнет его до dispatch. Возвращает тот же dict, не меняет
provider payload. Consumer хранит terminal/error на current producer; core только
вызывает assertion. Normal EOF обязателен даже после terminal из-за late error.
Отказ останавливает обе execution branches; completion не вызывается из `finally`.

Граница optional Filters существенна: в точном selector `enabled=True` по умолчанию,
а callable predicate необязателен. Filter только с `provider_response` сохраняет
прежний маршрут и optional/no-op completion; новый hunk не требует от него метода.
Только **явный callable predicate с результатом True** объявляет для streaming
обязательную completion. Predicate=False по-прежнему не выбирает Filter. Это
суженное изменение контракта predicate-opt-in, не универсальная совместимость
любых старых Filters. В production extension sources8ffff991 такой участник один —
Cost; `verify_runtime.py` содержит ещё embedded проверочный Filter с predicate,
который также потребуется согласованно обновить при реализации. Иные сторонние
predicate-opt-in Filters потребуют upgrade либо отказа ON; default optional Filters
не затрагиваются. Новых user flag, ID registry, hardcoded Cost ID или imports
расширения в core для этой границы нет.

Новый `Cost.provider_response_enabled` после прежних OFF/scope/producer проверок
для `body.stream is True` требует capability `server-tools-v1`. Аргумент
`__provider_response_completion__=None` добавляется и передаётся дальше также
в `provider_response`, `provider_response_complete` и их вызовы predicate.
Иначе внутренний вызов нового consumer ошибочно откажет совместимой паре.

- Старый provider-response core + новый Cost: capability отсутствует → predicate
  raises → existing selector error path закрывает iterator и отказывает ON.
- Новый core + старый Cost: enabled=True, completion не callable → тот же явный
  runtime-отказ503. Нельзя полагаться только на deploy pins или optional no-op.
- Callable без действительного terminal receipt не пройдёт consumer. Полное
  отсутствие прежнего provider-response пакета — неподдерживаемая сборка без самого
  selector; pins/installer остаются обязательны. Handshake с произвольным
  непатченным OpenWebUI не заявляется.

Selector работает после provider request: запрет касается tools/result admission,
не нулевого provider call или возврата уже понесённой стоимости. Non-streaming
сохраняет прежнюю admission полного ответа, новая stream capability ему не нужна.

### Terminal: прежний receipt, конечное новое signed поле

Optional поле `response_terminal` в существующей receipt, без новой фазы:

```text
Responses: {native_api: "aresponses", id: response.id, status: "completed"}
CC:        {native_api: "acompletion", id: chunk.id, index: 0,
            finish_reason: "stop" | "tool_calls"}
```

Первый CC-срез — один choice index0; multi-choice пока не квалифицирован.
Native id непустой и ограниченный; API/id/status/reason/index должны совпасть
с текущим frame. Producer/actor/context уже подписаны receipt. Поле не содержит
ответа или arguments: их admission/protocol descriptor остаются у прежних owners.
Это attestation terminal именно данного producer, не новое разрешение arguments.

После существующего восстановления и admission guardrail прикладывает receipt
**к самому terminal** даже при прежнем snapshot. Малый hunk в прежнем helper,
вызываемый из существующей terminal-ветки:

```diff
-    def _attach_receipt(event, state):
+    def _attach_receipt(event, state, *, response_terminal=None):
@@
-        if snapshot == state.receipt_snapshot:
+        if snapshot == state.receipt_snapshot and response_terminal is None:
             return event
@@ before existing signer call
+        if response_terminal is not None:
+            options['response_terminal'] = response_terminal
```

Поле вычисляет сам guardrail из native terminal, не из request/metadata или
подставленной provider receipt. `response.completed` требует completed/no-error,
завершённых arguments/marker buffers; refusal не даёт права tools. CC `tool_calls`
требует завершённых допущенных calls, `stop` — их отсутствия. `arguments.done`,
`output_item.done`, `[DONE]`, usage не terminal. Ранний `output_item.added` не
удерживаем/перестраиваем: отображение placeholder не даёт ему права effects.

Согласованные изменения существующих owners обязательны в одной поставке:

1. `litellm_auth.anonymizer_receipt_signer` принимает это finite поле;
   `provenance._anonymizer_receipt_payload` валидирует точную форму и включает
   в прежнюю HMAC-подпись. Старый strict validator отвергнет неизвестное поле.
2. `merge_anonymizer_receipts` сохраняет terminal из первого receipt, если поздний
   execution receipt его не содержит; два разных terminal одного producer
   отказывают. Прежние producer/context equality, inventory/checkpoint merge,
   SQL commit/readback и результаты progress A не заменяются.
3. В existing native accept/persist validation signature, terminal-поле **входящей
   event receipt** и native projection **этого frame** сверяются с current producer
   **до merge и до persistence**. Только после успешного commit/readback этого
   события ставится private `terminal_accepted`. Нельзя брать terminal из результата
   merge/readback или накопленной SQL receipt и считать его новым terminal frame.
   Intermediate receipt и force-emission без signed binding условие не заменяют.
   Прежний consumer удаляет carrier до последующей выдачи.
4. Bind нового producer оставляет terminal/error пустыми. Исторический checkpoint
   или carried-forward terminal в execution/SQL receipt — только сохранённые данные;
   они не меняют admission и не открывают другой producer. Error или data после
   terminal снимают admission; только trailing usage-only сохраняет её. Private
   факт уже полученного terminal и отказ текущего round не сбрасываются late error:
   повторный terminal отказывает и после неё, не «реабилитирует» поток. Сохранённый
   terminal чужого call JTI нельзя использовать даже в том же actor/chat/message.

## Ошибки, неполный ответ и Stop

Чистый native provider error consumer возвращает без изменения для штатной
выдачи/сохранения. Error запоминается на current producer и снимает admission.
В completion Cost поднимает публичный `fastapi.HTTPException` с прежним
error/message в detail, а не `ValueError`, который handler превращает в общий503.
Нужен небольшой hunk **в том же handler**, после существующего iterator cleanup:

```diff
@@ provider_response_filter_handler
-    except Exception:
+    except Exception as exc:
         # existing iterator aclose and cleanup error handling
+        if isinstance(exc, HTTPException):
+            raise ProviderResponseFilterError(
+                status_code=exc.status_code, detail=exc.detail,
+            ) from None
         raise ProviderResponseFilterError(
             status_code=503, detail='Provider response rejected by a response filter.'
         ) from None
```

Cost не импортирует middleware implementation. Cancellation/KeyboardInterrupt
не перехватываются. Не выдумываем provider HTTP status из SSE HTTP200: если
оригинальный status неизвестен, completion использует502 с исходным error object.
Scope/signature/storage ошибки сохраняют обычный отказ503. Неполный native reason
consumer запоминает отдельно от успеха и сообщает тем же HTTPException путём.

| Текущий round | Поведение перед tools |
| --- | --- |
| Свой signed terminal → normal EOF | Допуск после arguments/protocol admission |
| Intermediate → тихий EOF, включая пустой placeholder | Отказ до сбора tools |
| Error без tools либо после partial tool | Исходный message виден/сохранён; effects0 |
| Terminal → usage-only → EOF | Штатный usage; admission сохраняется |
| Terminal → late error / content / tool delta | Admission снят; исходный late error сохранён; effects0 |
| `length`, `content_filter`, `response.incomplete`, refusal | Native reason/partial text сохранены, явный неполный ответ; effects0 |
| Stop/disconnect/CancelledError до admission | Прежнее закрытие iterator/cancelled-state; completion не вызывается, effects B0 |

Progress завершённого A сохраняется. Отмена уже начавшегося принятого tool
не обещает откат внешнего effects. Это не политика «любая ошибка → общий503».

Дополнительный history repair по source не обоснован. Middleware
`save_cancelled_state` L6900–6933 помечает unexecuted calls `incomplete` и
сохраняет output с `done=True`; это UI-завершение, не admission. Retained misc
`convert_output_to_messages` L389–399 берёт только completed/failed/rejected calls
**с парным result**, L513/526 пропускает остальные. Middleware L2368 использует
этот converter, L2577 — существующий `sanitize_tool_pairs`. Placeholder остаётся
в SQLite, но native проекция не посылает его модели и не выдумывает result.
Живое продолжение пока не принято; конкретный обязательный случай ниже.

## Остаток охвата и приёмка

В fallback нет server-side tools. After-loop hook был после yield DONE и запуска
outlet, мог не выполниться при GeneratorExit; общий except давал trailing error
и второй DONE. Он удалён из предложения полностью. Fallback не выставляет
`server-tools-v1`, поэтому новый selector отказывает Cost ON до выдачи frames.
Это безопасная граница первого среза, **не выполнение fallback-продукта**.
Для допуска остаётся работа у существующего owner
`update_assistant_message_from_stream`/outlet/yield до клиентского DONE, normal EOF
и disconnect. Возможная дополнительная core seam объявлена заранее; main-loop hunk
её не разрешает. Второй SSE parser/буфер или classification в wrapper не предлагаются.

После отдельного согласования — один связный candidate и адресная приёмка:

1. Exact022c, silent EOF после placeholder, normal terminal при неизменном
   snapshot. Изменить actual terminal id/status/reason/producer и replay intermediate
   receipt: forged terminal не проходит, execute0. Проверить обе несовместимые пары.
   Default Filter без predicate/complete сохраняет optional поведение; predicate
   True без complete отказывает. Terminal в merged execution receipt не считается
   frame; terminal → late error → повтор terminal остаётся отказом.
2. Совместимая пара: normal text/valid tool-call; merge после actual execution
   сохраняет terminal/checkpoint/progress. На native carriers: исходная error без
   tools и с partial tool, late error, trailing usage, length/content_filter/
   incomplete/refusal. Сверить error/reason в UI/DB, actual effects и usage.
3. Тот же saved chat: completed A с tool result/receipt → B added/partial arguments
   → Stop до terminal → обычный следующий user turn. В DB остаются A/incomplete B;
   protocol_calls B0; в actual следующем provider input нет orphan B/выдуманного
   result, A сохранён; нет autoexecute, обычный ответ продолжается. Использовать
   actual converter/history path, не тестовую проекцию. Новый repair не планируется.
4. Один ограниченный полный Workspace UI путь с image/source/config binding и
   cleanup. Уже принятые OFF/per-round/progress из дополнения ревью повторно
   не ревьюить; проверять затронутый terminal binding и новые свидетельства.

Это план, не выполненные тесты или performance PASS. Fallback — обязательный
незавершённый остаток #630/#623, как и прочие ранее согласованные маршруты.
Office `f5579b06…` успел accepted inspect A, B остановлен на raw VALUE `set`/`body`:
completion не выдаёт этим значениям trust и не маскирует VALUE-contract gap.

При реализации обновить существующие package hashes/patch-registry entry,
совместимые extension pins и обе архитектурные карты. Сейчас изменён только
proposal: карты/реестр не переписываются как будто patch принят. Поддержка — один
middleware backport; retirement при upstream equivalent before-tools completion/
capability seam, carrier qualification при обновлении версий. Полный #630 нельзя
закрыть первым срезом или зелёным CI документа.
