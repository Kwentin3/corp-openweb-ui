# #630: завершение защищённого раунда перед server-side tools

Статус: **переработанное предложение; код не реализован и не согласован**.
Отвечает на [ревью 7463359115](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7463359115)
и [дополнение 7463719536](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7463719536).
Учитывает два конкретных противоречия из [7474712693](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7474712693)
и случаи из [7475995907](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7475995907).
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

Кодовая база расширений — runtime commit
`68c7532d052fa4ef0af02771480b59b47712e770`, опубликованный в source3a045 без смены
runtime bytes. Root принял текущие native NoNN3ee105 PASS и real three-user
c7b8a771287 PASS: actual Luna сохранила supports_native_streaming=False/id/mode;
upstream stream omitted (effective False), полный completed JSON → served SSE=True.
На этом buffered scope подтверждены 42 tools/39 roles, полный context/actor/SQL,
dynamic/static boundary и исключение static из NER: 30 HTTP/29343 chars, все200;
native wall11.290690s≤15s, 17SHA cleanup и API unchanged.
Предыдущий a002287 PASS сохраняет только synthetic native-stream scope:
staged Luna имела mode/prices, но не supports_native_streaming=False/id;
actual upstream stream=True, поэтому его10.10s не являются buffered qualification.
Code pins ниже те же. Эти результаты **не проверяют proposal #630**: новый core
не применён, его tests не запускались. Последующий test/doc-only HEAD не меняет
runtime pins. Middleware9fc прежний; core hunks function-relative, core не изменён.

| Источник | SHA-256 |
| --- | --- |
| retained a621 `response-barrier-isolated/candidate-middleware.py` | `9fc3dcd88fd41205ac89d2da7b2a43861e27a87c49669a98fcdcc969238f3639` |
| retained `review630-scope/runtime-utils-filter.py` | `744b35d55b77411a52133e211d3d60fe3f78a8910cd30aeeec5b1448366ee990` |
| `deploy/litellm-anonymizer/guardrail.py` | `459f674541e846585b52f2e25db449a900da4206fead1e17a99d39f8163bb4ef` |
| `deploy/openwebui-budgets/cost_filter.py` | `c0daa71ebdf7aa909a047fb407c612532e2fcf43ec72ee18033856187fb88186` |
| `deploy/openwebui-budgets/anonymizer_native.py` | `3fb9bee7fe182eff0e95371c8508610c765c48f104352ec26730c62387fbabea` |
| `deploy/openwebui-budgets/provenance.py` | `0c585560b9ddf2b8a6f27b085c024ee4100525a5f3fe9f4ad215b9cc12891ae5` |
| `deploy/openwebui-budgets/litellm_auth.py` | `5f0aa719acc3b9ce868e5f3cc65e03bbe9b0f13a71b01cc66616b91b96c1f4f5` |
| retained `research-native-scope/installed-utils-misc.py` | `9098c447441e2f6bfa529ae8506a03acab6400a8205c7942e86b004c07833068` |
| retained `response-barrier-isolated/office-socket-source/socket-main.py` | `027ed837214a7df3184a42f41972b66986f62569fc70947c698b5c8e9040c1ca` |

Retained paths относительно private `local/goal623-stage1/`, не опубликованные
исходники. Их сверили чтением; core/app/NN не запускали. Это исходные pins,
не новая сборка. Guardrail/issuer/provenance прочитаны на принятой базе68c:
`_attach_receipt`, receipt payload/merge и accept/persist остаются теми же owners;
смещения native accept/persist теперь L137/L58. Terminal diff должен применять
эти bytes, сохраняя принятую static-boundary, а не возвращать файлы8ffff991.
Cost/auth исходные SHA не изменились. После реализации понадобятся новые pins
реально изменённого пакета; сейчас core/extension implementation не записывались.

В middleware9fc L4295–4317 selector вызывает native predicate через
`process_filter_functions`. **Исключение не проглатывается**: `except` вызывает
handler с `None`, он закрывает iterator и поднимает `ProviderResponseFilterError(503)`.
L4320–4348 handler допускает только dict-frame; `None` не достигает consumer.
После frame-loop L5981 начинается flush, L6050–6070 собираются `function_call`
без проверки status/terminal. L6256 и вторая native ветка исполняют tools.
Outlet выполняется позже tool-loop.

`guardrail._attach_receipt` L529–562 дедуплицирует inventory/protocol/revision:
на terminal receipt обычно нет. `anonymizer_native.accept…` L137–154 ставит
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
| Порядок EOF → effects → middleware | Один native Filter-вызов после чистого сбора queue, до outer effects |
| Допущенный partial output / native reason → существующие reducer, response_handler и Chats | Выдача/SQL отдельно от разрешения effects; один общий partial-save owner |

`stream()`/`provider_response` видят frames, но не normal EOF или `[DONE]`;
`outlet()` находится после effects. Между iterator и сбором tools Filter-вызова
нет. Before-tool Filter в этих execution branches также нет. Замена каждого tool
вторым dispatcher не является меньшим решением. Один producer/latch/error fix
не закрывает тихий EOF. Это отсутствующий seam; extension-only устранение не доказано.

### Core: фактический режим, основной loop и pending effects

Proposed hunks, не применённый patch. Capability добавляет middleware после
`**extra_params`: request JSON не является её источником. Signature injection
остаётся у `utils/filter.py`; его optional dispatch не переписываем.

```diff
@@ get_provider_response_filters: before selection/predicate
+    extra_params['__provider_response_streaming__'] = isinstance(response, StreamingResponse)
@@ stream_body_handler: filter_extra_params, before native selector
                     filter_extra_params = {
                         '__body__': form_data,
                         '__response_status__': response.status_code,
                         **extra_params,
+                        '__provider_response_completion__': (
+                            None if DETECT_CODE_INTERPRETER else 'server-tools-v1'
+                        ),
                     }
@@ get_provider_response_filters: after predicate, before append
             if enabled:
+                if (callable(getattr(module, 'provider_response_enabled', None))
+                        and extra_params['__provider_response_streaming__'] is True):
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
@@ stream_body_handler: after existing flush AND native tool queue harvest, before L6070 return
+                    if barrier_functions:
+                        filter_extra_params['__provider_response_pending_effects__'] = (
+                            bool(tool_calls)
+                            or bool(DETECT_CODE_INTERPRETER and output
+                                    and output[-1].get('type') == 'open_webui:code_interpreter')
+                        )
+                        await provider_response_filter_handler(
+                            response, {}, request, barrier_functions,
+                            filter_context, filter_extra_params,
+                            filter_type='provider_response_complete',
+                        )
                     return normalize_usage(response_usage)
```

Completion получает пустой **внутренний dict**, не `Response` или `None`: иначе
существующий handler отвергнет его до dispatch. Возвращает тот же dict, не меняет
provider payload. Consumer хранит terminal/error на current producer; core передаёт
actual pending-effects boolean от существующего queue owner и вызывает assertion.
Это одна completion seam после уже существующих flush/чистого сбора очереди:
она **не находится перед flush**, как в67811a25. Создание queue ещё не effects;
вызов стоит до return к outer `while tool_calls` и legacy CI execution. Открытый
placeholder попадает в native queue даже при `protocol_calls=0`; проверяется queue,
не receipt counter. Очередь и `full_output` не переписываются consumer.

Normal EOF необходим для допуска tools; completion не вызывается из `finally`.
Legacy CI может сам оборвать iterator по закрывающему тегу (L5936): такой break
не считается подтверждённым EOF. В первом срезе native `DETECT_CODE_INTERPRETER`
не выдаёт capability, поэтому защищённый legacy CI отказывает до чтения/effects.
Его настоящий output-condition всё равно включён в pending-effects вычисление;
native builtin `execute_code` при обычном native FC этим legacy-флагом не является.
Защищённый legacy CI остаётся явным обязательным остатком, без executor grant.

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

Фактическим владельцем выбора stream/nonstream является `process_chat_response`
L7050 (`isinstance(response, StreamingResponse)`), не request body. Selector
записывает actual bool в свой server-private `extra_params`; provider JSON и
metadata не являются его источником. Mutation этой существующей локальной dict
доставляет тот же mode predicate и последующим per-frame/completion вызовам.

Function-relative consumer hunk после прежних OFF/protected-scope/producer checks:

```diff
@@ Cost.provider_response_enabled signature
-    async def provider_response_enabled(self, body, __metadata__=None, __request__=None):
+    async def provider_response_enabled(self, body, __metadata__=None, __request__=None,
+                                        __provider_response_streaming__=None,
+                                        __provider_response_completion__=None):
@@ before returning True for the protected response
+        require(type(__provider_response_streaming__) is bool, 'anonymizer_response_actual_mode_missing')
+        if __provider_response_streaming__:
+            require(__provider_response_completion__ == 'server-tools-v1',
+                    'anonymizer_response_completion_unavailable')
@@ Cost.provider_response: existing arena selected_model_id control assertion
-            require(__body__.get('stream') is True
+            require(__provider_response_streaming__ is True
```

Оба injected аргумента с default **None**, без False-default, добавляются и явно
передаются также в `provider_response`, `provider_response_complete` и их внутренние
вызовы predicate. Completion дополнительно требует actual mode=True и
`type(__provider_response_pending_effects__) is bool`; missing pending не значит False.
Request `scope.nonstream` L376 остаётся прежним request-intent/billing hint, а не
источником security mode. Здесь не меняется чужой billing owner.

- Старый provider-response core + новый Cost: actual mode=None → predicate raises
  и selector закрывает iterator/отказывает ON **и для stream, и для nonstream**.
  В частности, omitted request.stream + actual StreamingResponse не обходят отказ.
  Только настоящий injected False обозначает известный nonstream.
- Новый core + старый Cost на actual stream: enabled=True, completion не callable
  → тот же явный runtime-отказ503. Для известного actual nonstream EOF method не
  нужен. Нельзя полагаться только на deploy pins или optional no-op.
- Callable без действительного terminal receipt не пройдёт consumer. Полное
  отсутствие прежнего provider-response пакета — неподдерживаемая сборка без самого
  selector; pins/installer остаются обязательны. Handshake с произвольным
  непатченным OpenWebUI не заявляется.

Selector работает после provider request: запрет касается tools/result admission,
не нулевого provider call или возврата уже понесённой стоимости. При actual mode=False
сохраняется прежняя admission полного nonstream ответа; stream capability ему не
нужна, но missing actual mode нельзя выдать за этот False.

### Terminal: прежний receipt, конечное новое signed поле

Optional поле `response_terminal` в существующей receipt, без новой фазы:

```text
Responses: {native_api: "aresponses", id: response.id, status: "completed"}
CC:        {native_api: "acompletion", id: native_response_or_chunk.id, index: 0,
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

Этот optional аргумент используется **обоими существующими callback owners**,
а не только upstream native streaming. Текущий actual catalogue owner сообщает
четыре Responses aliases с `supports_native_streaming=False`: gpt5.4mini,
gpt6luna, gpt6.1sol, terra. Это существующий buffered admission profile;
названия здесь — наблюдаемые примеры, не runtime whitelist или новая маршрутизация.

`litellm_auth._require_declared_buffered_profile` L303–335 уже проверяет полное
Router deployment expansion и canonical Responses POST. Прежний
`unknown_usage_guard.async_post_call_streaming_iterator_hook` L94–136 использует
typed Deployment + BaseResponsesAPIStreamingIterator и держит native policy до
полного completed response. Его buffer/logging ownership не меняется. Native
[MockResponsesAPIStreamingIterator v1.105.1](https://github.com/BerriAI/litellm/blob/v1.105.1/litellm/responses/streaming_iterator.py)
проецирует full HTTP response в native Responses events, заканчивая completed;
это served stream даже при actual upstream HTTP stream=False.

Function-relative caller hunks в прежнем guardrail (общий `_attach_receipt` выше):

```diff
@@ async_post_call_success_hook, AFTER existing native status/error/refusal checks,
@@ unified restoration and _visible_response; BEFORE _release(data)
-            return self._attach_receipt(result, state)
+            terminal = None
+            if state.api == 'responses':
+                terminal = {'native_api': 'aresponses', 'id': _get(result, 'id'), 'status': 'completed'}
+            elif state.api == 'chat':
+                rows = _get(result, 'choices', []) or []
+                if (len(rows) == 1 and _get(rows[0], 'index') == 0
+                        and ((_get(rows[0], 'finish_reason') == 'stop' and not state.protocol_calls)
+                             or (_get(rows[0], 'finish_reason') == 'tool_calls' and state.protocol_calls))):
+                    terminal = {'native_api': 'acompletion', 'id': _get(result, 'id'), 'index': 0,
+                                'finish_reason': _get(rows[0], 'finish_reason')}
+            return self._attach_receipt(result, state, response_terminal=terminal)
@@ async_post_call_streaming_iterator_hook, final served-event yield L1322
-                yield self._attach_receipt(event, state)
+                terminal = None
+                if state.api == 'responses' and kind == 'response.completed':
+                    native = _get(event, 'response')
+                    if (_get(native, 'status') == 'completed' and _get(native, 'error') is None
+                            and not tool_buffers
+                            and not any(_get(part, 'type') == 'refusal'
+                                for item in _get(native, 'output', []) or []
+                                for part in _get(item, 'content', []) or [])):
+                        terminal = {'native_api': 'aresponses', 'id': _get(native, 'id'), 'status': 'completed'}
+                elif state.api == 'chat':
+                    rows = _get(event, 'choices', []) or []
+                    if (len(rows) == 1 and _get(rows[0], 'index') == 0
+                            and ((_get(rows[0], 'finish_reason') == 'stop' and not state.protocol_calls)
+                                 or (_get(rows[0], 'finish_reason') == 'tool_calls' and state.protocol_calls))):
+                        terminal = {'native_api': 'acompletion', 'id': _get(event, 'id'), 'index': 0,
+                                    'finish_reason': _get(rows[0], 'finish_reason')}
+                yield self._attach_receipt(event, state, response_terminal=terminal)
```

Full Responses success projection и `response.completed.response` имеют одинаковый
native API/id/status binding одного producer; type внешней упаковки не меняет API.
Success hook уже проверяет full status/error/refusal до restoration/signing L444–463.
Streaming branch дополнительно проверяет эти же native поля и завершённость своих
argument/marker buffers до force emission. Intermediate flushed events сохраняют
default terminal=None; на неизменившемся snapshot повторная terminal receipt всё
равно выходит именно на served terminal, включая synthetic/converted SSE.
Callback ownership не определяется alias name или request.stream.

Consumer native projection тоже конечна: actual stream принимает binding из
native completed event; actual nonstream — из full native Responses object либо
прежней approved Responses→CC projection (`router.patch` +2 сохраняет carrier/id).
Converted object `chat.completion` не переименовывает signed `native_api=aresponses`
в acompletion и не подменяет утраченный status предположением по finish_reason:
completed status аттестован исходным guardrail, id/producer/carrier должны совпасть.
Unknown conversion отказывает. Это использование существующего native API projection,
не общий DTO parser. Старые untrusted/incoming-carrier checks не ослабляются;
историческая/скопированная receipt не создаёт terminal на промежуточном frame.
В synthetic stream имя `response.completed` само по себе не означает native
status=completed: `build_synthetic_response_events` оборачивает full response.
Consumer сначала читает actual native status/error/refusal из того же envelope;
incomplete/error wrapper идёт по прежним partial/error правилам без success proof.
Error не получает pure-output bypass только из-за конвертированной упаковки.

Нынешний success hook отвергает buffered non-success/refusal до выдачи; этот hunk
не отменяет прежний admission и не объявляет скрытый upstream output допущенным.
Partial guarantee ниже касается уже admitted/served текста. Передача raw отклонённого
buffered результата ради display потребовала бы отдельного решения его owner.
**Обязательный gateway remainder:** для всех четырёх declared buffered models
ordinary incomplete/refusal UX этим main-loop/core срезом не выполнен. Force proof
только на completed не исправляет ранний reject L444–463; reducer не видит данные,
которые gateway не выдал. Смешанный buffered partial с любым tool payload остаётся
fail-closed и не квалифицирован, даже если в нём есть полезный человеческий текст.

Конкретный ограниченный owner option для последующего решения, **не часть
предлагаемого разрешения main-loop реализации**:

- В том же `async_post_call_success_hook` отличить только full text-only native
  Responses: error=None; status=incomplete либо completed+refusal; каждый output
  item — message; каждый part — output_text/refusal с настоящим string field.
  Любые function_call/tool_calls/tool output, builtin action, reasoning/opaque,
  неизвестные items/parts исключают option. Ничего не удалять из mixed result.
- Для этой формы выполнить прежний `unified_guardrail.async_post_call_success_hook`
  и `_visible_response` на served copy до выдачи. Existing Responses translation
  `process_output_response` L759–876 извлекает output_text, вызывает нынешний
  `apply_guardrail(input_type='response')` и пишет назад через task mappings;
  `_visible_response` L475–493 восстанавливает typed refusal. Это конкретная native
  text seam, без нового парсера и без послабления `_arguments`/protocol admission.
  Проверка actual refusal carriers/markers обязательна: сам вызов unified API её
  не доказывает. Неизвестная форма остаётся отказом.
- Выдать только обычный checkpoint receipt, **не signed successful terminal**.
  Native status/incomplete_details/refusal должны дойти через существующий served
  Responses stream; тогда core различает display и effects по настоящим полям.
  Для полного nonstream Responses→CC прежний converter теряет status/refusal:
  его +2 carrier projection этого не исправляет. Такая доставка требует отдельно
  согласованного малого изменения **того же converter owner** или доказанного
  существующего native carrier; второй core-файл нельзя скрыть внутри этого среза.

Option пока подтверждён только наличием native text seam, **не end-to-end fit**.
Он не покрывает reasoning/mixed-tool responses этих моделей и не выполняет весь
продукт. Нужна отдельная gateway/carrier квалификация и решение по оставшимся
формам; ни отказ, ни исключение этих моделей не считаются закрытием #623/#630.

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

Нельзя сохранять прежнее утверждение «ранний throw перед flush сохраняет partial»:
L5105/5157 пишут только Redis, SQLite `output` появляется в финальном save L6845.
Старый catch L6881 очищает Redis, а main error-finalizer пишет только error/done.
Receipt persistence не сохраняет текст ответа. Поэтому меняются и расположение
completion, и **существующий** outer partial-save path; одного HTTPException passthrough мало.

Конечный consumer contract без нового result DTO: completion возвращает тот же
внутренний `{}` либо отказывает. Порядок его решения:

1. Проверить actual mode/capability/pending-effects type и current producer.
   Сначала обработать provider error и sticky rejection/повтор terminal: они не
   превращаются в допустимый partial даже при пустой queue.
2. Свой signed terminal после commit/readback допускает существующую очередь tools.
3. Только явно наблюдённый native `length`, `content_filter`, `response.incomplete`
   или refusal **при actual pending-effects=False** допускает обычное завершение
   отображения. `terminal_accepted` для tools остаётся False. Это не разрешение
   неизвестного EOF: без одного из этих native исходов completion отказывает.
4. Тот же исход с pending queue=True, включая открытый placeholder/protocol_calls0,
   отказывает **до** outer while/CI. Допущенный текст и native reason сохраняет
   partial-save ниже; unexecuted call становится incomplete. Нового result,
   autoexecute либо переписывания истории consumer не создаёт.

Known-incomplete/refusal наблюдает уже существующий per-frame consumer только на
admitted native carrier текущего producer; обычный текст ответа, prompt и строка
ошибки не являются классификаторами. Predicate/mode/terminal ошибки не пользуются
исключением «легитимный partial». Для protected legacy CI capability не выдаётся.

Конкретный native consumer seam (не новый wire/result protocol):

```diff
@@ Cost existing imports
+from fastapi import HTTPException
@@ Cost.provider_response signature and its existing internal predicate call
+                                __provider_response_streaming__=None,
+                                __provider_response_completion__=None):
         require(await self.provider_response_enabled(
             __body__, __metadata__, __request__,
+            __provider_response_streaming__=__provider_response_streaming__,
+            __provider_response_completion__=__provider_response_completion__,
         ), 'anonymizer_response_not_selected')
@@ existing pure_native_provider_error branch in Cost.provider_response
         if pure_native_provider_error(body):
+            producer = __request__.state._corp_anonymizer_native_producers[id(__metadata__)]
+            producer['provider_error'] = (body['response']['error']
+                if body.get('type') == 'response.failed' else body['error'])
+            producer['terminal_accepted'] = False
+            producer['round_rejected'] = True
             return body
@@ new method on that same Cost.Filter
+    async def provider_response_complete(self, body, __body__=None, __metadata__=None,
+            __request__=None, __provider_response_streaming__=None,
+            __provider_response_completion__=None, __provider_response_pending_effects__=None):
+        require(await self.provider_response_enabled(
+            __body__, __metadata__, __request__,
+            __provider_response_streaming__=__provider_response_streaming__,
+            __provider_response_completion__=__provider_response_completion__,
+        ), 'anonymizer_response_not_selected')
+        require(__provider_response_streaming__ is True
+                and type(__provider_response_pending_effects__) is bool,
+                'anonymizer_response_completion_context')
+        producer = __request__.state._corp_anonymizer_native_producers[id(__metadata__)]
+        if producer.get('provider_error') is not None:
+            raise HTTPException(status_code=502, detail=producer['provider_error'])
+        require(producer.get('round_rejected') is not True, 'anonymizer_response_round_rejected')
+        if producer.get('terminal_accepted') is True:
+            return body
+        if (__provider_response_pending_effects__ is False and producer.get('native_incomplete')
+                in ('length', 'content_filter', 'response.incomplete', 'refusal')):
+            return body
+        raise HTTPException(status_code=503, detail={
+            'message': 'Поток ответа не завершён; действия текущего раунда не выполнены.',
+            **({'reason': producer['native_incomplete']} if producer.get('native_incomplete') else {}),
+        })
```

Поля здесь — finite additions к уже существующему private producer context, не
второй state/store: `pure_native_provider_error` уже проверяет конечные output-free
формы, а две проекции выше сохраняют **тот же error object**, который native UI/DB
получили из error или response.failed. Envelope не подставляется вместо message.
Error/contradiction устанавливает sticky `round_rejected` и снимает admission.
`native_incomplete` получает только указанные native enum/kind после per-frame
admission (CC index0; Responses actual incomplete/refusal), не произвольный текст.
Инициализация нового producer остаётся прежней; эти transient поля не подмешиваются
в SQL receipt. Обработка signed terminal остаётся проверкой incoming event до merge.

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
Scope/signature/storage ошибки сохраняют обычный отказ503. Известный partial без
pending effects не поднимает HTTPException/502 вообще. При pending effects отказ
содержит исходный native reason и указание, что действия текущего раунда не выполнены;
это не стирает уже принятые результаты A.

| Текущий round | Поведение перед tools |
| --- | --- |
| Свой signed terminal → normal EOF | Допуск после arguments/protocol admission |
| Intermediate → тихий EOF, включая пустой placeholder | Отказ до outer effects; partial-save сохраняет только допущенное |
| Error без tools либо после partial tool | Исходный message виден/сохранён; effects0 |
| Terminal → usage-only → EOF | Штатный usage; admission сохраняется |
| Terminal → late error / content / tool delta | Admission снят; исходный late error сохранён; effects0 |
| Явный `length`, `content_filter`, `response.incomplete`, refusal; pending=False | Обычная native finalization без502, сохранены admitted text/reason; tools admission=False |
| Тот же исход + admitted text + OPEN call; pending=True, protocol_calls0 | Completion отказывает до outer while; partial-save сохраняет text/reason, call incomplete, effects0 |
| Stop/disconnect/CancelledError до admission | Прежнее закрытие iterator/cancelled-state; completion не вызывается, effects B0 |

### Native reason и refusal display: конкретные изменения прежних owners

CC finish_reason уже извлекается L5469, но в прежний финальный SQLite upsert не
попадает. `response.incomplete` вообще не имеет ветки в reducer L976–992.
Native refusal part содержит `refusal`, тогда как server `get_output_text` и
frontend structured message text читают `text`. Нельзя обещать сохранение/показ
этих причин без следующих небольших representation changes.

В `handle_responses_streaming_event` добавить optional keyword
`preserve_partial=False`; новый native caller передаёт `bool(barrier_functions)`.
OFF сохраняет прежнюю проекцию. Для ON та же pure reducer локально проецирует
refusal в отображаемый текст **после** receipt admission; исходный event, который
проверил/выдаёт provider-response consumer, не мутируется:

```diff
@@ handle_responses_streaming_event signature
     current_output: list,
+    *,
+    preserve_partial: bool = False,
 ) -> tuple[list, dict | None]:
@@ same existing reducer body
+    refusal_observed = False
+    def display_part(part):
+        nonlocal refusal_observed
+        if (preserve_partial and isinstance(part, dict) and part.get('type') == 'refusal'
+                and isinstance(part.get('refusal'), str)):
+            refusal_observed = True
+            return {**part, 'type': 'output_text', 'text': part['refusal']}
+        return part
+
+    def display_item(item):
+        if (preserve_partial and isinstance(item, dict) and item.get('type') == 'message'
+                and isinstance(item.get('content'), list)):
+            return {**item, 'content': [display_part(part) for part in item['content']]}
+        return item
@@ response.output_item.added, existing item assignment
-        item = data.get('item', {})
+        item = display_item(data.get('item', {}))
@@ response.output_item.done, existing item assignment
-        item = data.get('item')
+        item = display_item(data.get('item'))
@@ response.content_part.added, existing part assignment
-        part = data.get('part', {})
+        part = display_part(data.get('part', {}))
@@ response.content_part.done, existing part assignment
-                part = data.get('part')
+                part = display_part(data.get('part'))
@@ before dispatch on event_type, ON refusal delta/done only
+    if (preserve_partial and event_type in ('response.refusal.delta', 'response.refusal.done')
+            and isinstance(data.get('delta' if event_type.endswith('.delta') else 'refusal'), str)):
+        refusal_observed = True
+        data = {**data, 'type': event_type.replace('.refusal.', '.output_text.')}
+        if event_type == 'response.refusal.done':
+            data['text'] = data['refusal']
+        event_type = data['type']
@@ existing successful output_item/content_part/delta returns whose metadata was None
-            return new_output, None
+            return new_output, {'refusal': True} if refusal_observed else None
@@ existing successful done returns whose metadata was empty dict
-                            return new_output, {}
+                            return new_output, {'refusal': True} if refusal_observed else {}
@@ existing response.completed branch, extend to response.incomplete only for ON
-    elif event_type == 'response.completed':
+    elif event_type == 'response.completed' or (preserve_partial and event_type == 'response.incomplete'):
         response_data = data.get('response', {})
+        native_incomplete = preserve_partial and (
+            event_type == 'response.incomplete' or response_data.get('status') == 'incomplete'
+        )
-        final_output = response_data.get('output')
+        raw_output = response_data.get('output')
+        final_output = ([display_item(item) for item in raw_output]
+                        if preserve_partial and isinstance(raw_output, list) else raw_output)
@@ only mark reasoning completed for actual completed, not incomplete
-        if new_output:
+        if new_output and event_type == 'response.completed' and not native_incomplete:
@@ existing returned metadata, retain native fields
+            **({'refusal': True} if refusal_observed else {}),
+            **({'incomplete_details': response_data.get('incomplete_details'), 'status': 'incomplete'}
+               if native_incomplete else {}),
```

Это две конечные dict-проекции известных native parts в уже существующей reducer,
не SSE/parser framework. Поле `refusal` сохраняется в part; его текст не выдумывается
и не извлекается из prompts. Показанные два return hunk применяются к успешным
веткам той же reducer, которые уже вернули projected item/part/delta; skip/no-update
return не меняется. Delta/done идут по прежней output_text ветке, terminal
output не перезаписывает показанный отказ обратно в невидимую форму. Known-refusal
exemption требует настоящего native string field, а не отсутствующего поля с
выдуманным пустым default. Эта проекция не исправляет malformed provider carrier.

В outer `response_handler` рядом с прежним finish_reason держать только текущие
native `incomplete_details`, `response_incomplete`, `refusal_seen`; сбрасывать их
на начале выбранного защищённого round. Refusal берётся из display metadata той же
reducer, а не второго вложенного scan в caller. Это display state прежнего owner,
не копия receipt authority. В stream-body caller:

```diff
@@ response_handler: alongside existing finish_reason
+            incomplete_details = None
+            response_incomplete = False
+            refusal_seen = False
@@ stream_body_handler: existing nonlocal declarations
+                    nonlocal incomplete_details, response_incomplete, refusal_seen
@@ immediately after native selector, for the selected protected round only
+                    if barrier_functions:
+                        finish_reason = None
+                        incomplete_details = None
+                        response_incomplete = False
+                        refusal_seen = False
@@ Responses branch, after per-frame admission, at existing reducer call
-                                    output, response_metadata = handle_responses_streaming_event(data, output)
+                                    output, response_metadata = handle_responses_streaming_event(
+                                        data, output, preserve_partial=bool(barrier_functions),
+                                    )
@@ alongside existing usage/response_id metadata handling
+                                        if response_metadata.get('refusal') is True:
+                                            refusal_seen = True
+                                        if response_metadata.get('status') == 'incomplete':
+                                            response_incomplete = True
+                                            incomplete_details = response_metadata.get('incomplete_details')
@@ response_handler, representation-only fields used by normal AND partial save
+            def native_reason_fields():
+                if not provider_response_barrier_selected:
+                    return {}
+                return {
+                    **({'finish_reason': finish_reason} if finish_reason else {}),
+                    **({'incomplete_details': incomplete_details} if response_incomplete else {}),
+                }
@@ native finalization, before the existing item loop
+                current_item_ids = {id(item) for item in output}
@@ same item loop, only current-round in-progress items become incomplete
-                        item['status'] = 'completed'
+                        item['status'] = ('incomplete' if provider_response_barrier_selected
+                            and id(item) in current_item_ids and (response_incomplete
+                                or finish_reason in ('length', 'content_filter')) else 'completed')
@@ BOTH existing final data event AND Chats upsert dictionary (after output/usage)
+                            **native_reason_fields(),
@@ existing final Chats output save, bind the existing native operation result
-                    await Chats.upsert_message_to_chat_by_id_and_message_id(
+                    saved_chat = await Chats.upsert_message_to_chat_by_id_and_message_id(
                         # same native chat/message/output fields, no second write
                     )
+                    if provider_response_barrier_selected and saved_chat is None:
+                        raise HTTPException(status_code=503, detail='Не удалось сохранить допущенный ответ.')
@@ existing ctx.assistant_message, preserve fields for native outlet as well
+                    **native_reason_fields(),
```

`nonlocal` declarations for этих native variables добавляются в nested
stream_body_handler; никаких request/provider полей для управления режимом нет.
Завершённый prior_output A не помечается incomplete: hunk использует identity
текущих items, а не сравнение одинаковых dict по значению.
Нормальный отказ (`status=completed` с refusal) сохраняется как ответ модели;
он не объявляется сетевой ошибкой или успешным разрешением tools.

Видимая причина использует существующий status event, только ON. Конечная
presentation mapping из native reason, без анализа текста или arbitrary echo:

```diff
@@ response_handler: next to native_reason_fields
+            async def emit_native_reason_status():
+                if not provider_response_barrier_selected:
+                    return
+                if finish_reason == 'length':
+                    notice = 'Ответ неполный: достигнут лимит длины.'
+                elif finish_reason == 'content_filter':
+                    notice = 'Ответ ограничен фильтром провайдера.'
+                elif response_incomplete:
+                    reason = (incomplete_details.get('reason')
+                              if isinstance(incomplete_details, dict) else None)
+                    notice = {
+                        'max_output_tokens': 'Ответ неполный: достигнут лимит длины.',
+                        'content_filter': 'Ответ ограничен фильтром провайдера.',
+                    }.get(reason, 'Провайдер завершил ответ как incomplete.')
+                elif refusal_seen:
+                    notice = 'Модель вернула отказ; его текст сохранён в ответе.'
+                else:
+                    return
+                try:
+                    await event_emitter({'type': 'status', 'data': {
+                        'action': 'response_incomplete', 'description': notice, 'done': True,
+                    }})
+                except Exception:
+                    log.warning('Native partial reason notice could not be emitted')
@@ after successful normal final Chats save, before clear_response_stream
+                await emit_native_reason_status()
```

Notice не заменяет исходный текст отказа; raw incomplete_details остаются в
native поле, не подставляются произвольной строкой в notice. Native
`get_event_emitter(update_db=True)` умеет сохранять status через
`Chats.add_message_status_to_chat_by_id_and_message_id` (retained socket L1324/1408),
но **до этого делает unguarded sio.emit** L1345/1392. Он не является durable-save
барьером. Raw reason/output сначала пишет прежний Chats owner; status — best-effort
display. Его transport/Redis failure не откатывает SQL и не превращает ответ в502.
В [Chat.svelte v0.12.2](https://github.com/open-webui/open-webui/blob/v0.12.2/src/lib/components/chat/Chat.svelte)
status поступает в statusHistory, а
[ResponseMessage.svelte](https://github.com/open-webui/open-webui/blob/v0.12.2/src/lib/components/chat/Messages/ResponseMessage.svelte)
показывает его; frontend patch не предлагается. Это source fit, а не принятая UI-проверка.

### Один существующий partial-save owner для error и Stop

Перенести тело nested `save_cancelled_state` из CancelledError L6900 в lexical
scope outer response_handler рядом с `full_output`; назвать `save_partial_state`.
Его прежний status loop остаётся одним владельцем: полный admitted output,
сопоставление call/result и отметка unexecuted calls incomplete. Не копировать
эту логику в Cost, reducer, Chats helper или новый history writer.

```diff
@@ response_handler: MOVE old nested save_cancelled_state body here, extend its arguments
+            async def save_partial_state(event_type='chat:tasks:cancel', error_content=None):
+                partial_output = full_output()
+                result_call_ids = {
+                    item.get('call_id') for item in partial_output
+                    if item.get('type') == 'function_call_output' and item.get('call_id')
+                }
+                for item in partial_output:
+                    is_running_tool_call = (
+                        item.get('type') == 'function_call' and item.get('status') == 'completed'
+                        and (item.get('call_id') or item.get('id')) not in result_call_ids
+                    )
+                    if item.get('status') == 'in_progress' or is_running_tool_call:
+                        item['status'] = 'incomplete'
+                saved = {'done': True, 'output': partial_output, **native_reason_fields()}
+                if error_content is not None:
+                    saved['error'] = {'content': error_content}
+                payload = {'type': event_type, 'data': (
+                    {'output': partial_output} if event_type == 'chat:tasks:cancel' else saved
+                )}
+                if save_to_chat:
+                    saved_chat = await Chats.upsert_message_to_chat_by_id_and_message_id(
+                        metadata['chat_id'], metadata['message_id'], saved,
+                    )
+                    if saved_chat is None:
+                        raise HTTPException(status_code=503, detail='Не удалось сохранить частичный ответ.')
+                # Same owner: SQL commit precedes fallible transport for error AND Stop.
+                try:
+                    await event_emitter(payload)
+                except Exception:
+                    log.warning('Committed partial output could not be emitted')
+                await emit_native_reason_status()
+                await clear_response_stream(request.app.state.redis, response_stream_task_id)
@@ response_handler, replace former ProviderResponseFilterError clear-only catch
-            except ProviderResponseFilterError:
+            except ProviderResponseFilterError as exc:
                 try:
-                    await clear_response_stream(request.app.state.redis, response_stream_task_id)
+                    await asyncio.shield(save_partial_state(
+                        'chat:completion', get_message_error_content(exc),
+                    ))
                 except (asyncio.CancelledError, Exception):
-                    log.warning('Provider response filter: response stream cleanup failed')
+                    log.warning('Provider response filter: admitted partial state could not be saved')
                 raise
@@ CancelledError, after the unchanged upstream iterator close
-                async def save_cancelled_state():
-                    # entire old nested body MOVED above, not duplicated
                 try:
-                    await asyncio.shield(save_cancelled_state())
+                    await asyncio.shield(save_partial_state())
                 except (asyncio.CancelledError, Exception):
                     pass
                 raise
```

Existing `Chats.upsert_message_to_chat_by_id_and_message_id` возвращает
`ChatModel | None`: retained `catalog-source-preparation/qualified-models-chats.py`
выходит с model после transaction, но ловит DB exception и возвращает None.
Поэтому await без проверки результата не означает commit. Два hunk выше
обрабатывают **результат той же native операции**, не добавляют readback/checker
или повторный write. На normal final-save None поднимается обычный HTTPException,
а не ProviderResponseFilterError: не запускать partial-save как скрытый retry.

Для saved-chat path этот **один** SQL update идёт первым и сохраняет
прежние meta/receipt/result A. Лишь затем best-effort emit/status; main error
finalizer дописывает error/done без удаления committed output. Stop ON/OFF сохраняет
прежний cancel event shape, incomplete маркировку и re-raise CancelledError;
меняется порядок persistence→emit того же native owner, без новых grants. OFF не
получает ON reason notice/receipt state. При storage failure helper не достигает
emit/status/clear Redis: единственная
оставшаяся native copy не очищается; успешное сохранение не заявляется, исходный
отказ остаётся. Для намеренно unsaved route SQLite не выдумывается. Это не новый
fallback store/retention policy, retry или другой DB writer. Поля usage
при необходимости берутся из прежней native usage, без повторного учёта расходов.
Progress A сохраняется; отмена уже начавшегося принятого tool не обещает откат
внешнего effects. Stop → next-turn остаётся прежним converter/history контрактом.
В существующем ResponseMessage output показывается и при error object (скрывает
его только legacy `error === true`); новый path сохраняет object с content,
поэтому admitted text не заменяется пустым сообщением об ошибке.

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
   Отдельно old patched core + new Cost: missing actual mode=None отказывает ON
   и для actual stream с omitted request.stream, и для actual nonstream. Legitimate
   injected False допускает известный nonstream; True с missing cap — отказ.
2. Совместимая пара: normal text/valid tool-call; merge после actual execution
   сохраняет terminal/checkpoint/progress. На native carriers: исходная error без
   tools и с partial tool, late error, trailing usage, length/content_filter/
   incomplete/refusal. Сверить error/reason в UI/DB, actual effects и usage.
   Для length/content_filter/Responses incomplete/refusal выполнить **оба** случая:
   только admitted text → обычное завершение, текст/reason в SQLite и UI, не502;
   text + OPEN function_call с protocol_calls0 → pending queue=True, до outer while
   отказ/effects0, текст/reason сохранены, unexecuted call incomplete. После reload
   и следующего user turn orphan пропущен native converter; result не придуман.
   Status visibility/полный refusal text проверяются в целевом обычном UI, не JSON.
   При доступной SQLite инъецировать transport/Redis error именно в sio.emit до
   event/status DB-ветки: protected admitted output/reason уже committed, A остаётся,
   B incomplete; ошибка notice не стирает SQL и не создаёт502. Отдельный SQL failure
   (включая native quiet None) не доходит до emit/status/clear: native Redis copy не удалена, durability
   не заявлена. Эти случаи проверяют изменённый partial owner, не отдельный writer.
   Для buffered Responses использовать существующий `test_proxy.py`
   `synthetic-buffered` профиль, затем его actual declared-profile carrier:
   canonical Responses POST stream=True → upstream HTTP stream=False → full
   ResponsesAPIResponse completed/no-error → native synthetic SSE completed.
   Actual declared case сохраняет native mode/supports_native_streaming=False/id
   из owner, а не только mode+fixture prices. Capture подтверждает полный HTTP
   completion до первого served text, не один счётчик/отсутствующий request.stream.
   При неизменном receipt snapshot served terminal всё равно содержит signed
   response_terminal текущего producer; intermediate не считается terminal.
   Также full post-success Responses result → approved +2 CC projection сохраняет
   aresponses/id/carrier. Отдельно проверить отсутствие/чужой producer/id binding.
   Callback/encoder не теряет receipt на terminal, consumer проверяет frame до
   merge, effects только после admission. Это адресная приёмка новой правки,
   не повтор принятой three-user/3NN базы или новый whitelist aliases.
   Synthetic completed wrapper с native status=incomplete/error/refusal не получает
   signed success: native fields остаются авторитетными, admitted partial/error
   сохраняются по тем же правилам, а raw отклонённое upstream не подставляется.
3. Тот же saved chat: completed A с tool result/receipt → B added/partial arguments
   → Stop до terminal → обычный следующий user turn. В DB остаются A/incomplete B;
   protocol_calls B0; в actual следующем provider input нет orphan B/выдуманного
   result, A сохранён; нет autoexecute, обычный ответ продолжается. Использовать
   actual converter/history path, не тестовую проекцию. Новый repair не планируется.
4. Один ограниченный полный Workspace UI путь с image/source/config binding и
   cleanup. Уже принятые OFF/per-round/progress из дополнения ревью повторно
   не ревьюить; проверять затронутый terminal binding и новые свидетельства.
   Native legacy CI закрывающий тег/internal break не пользуется no-effects
   исключением: при protected legacy CI отказ, executor calls0. Этот отказ —
   остаток продукта, не PASS его поддержки. Для разрешённых моделей сохранить
   реальные terminal tails: usage-only/пустой delta/timings не получают слепого
   обхода, content-bearing annotations/citations требуют прежней admission.

## Цена и возражения к выбранному scope

Это **один core-файл с семью затронутыми native areas**, а не обещание «добавить
один EOF-вызов»: selector actual-mode/compatibility; stream-body params и поздний
gate; handler dispatch/error; Responses reducer/refusal projection; native reason/
final-save/status; partial-save extraction; error/Stop reuse. Прежние ~35 строк
cancel-save перемещаются, не получают второго writer. Дополнительно меняются
пять существующих extension owners из таблицы и embedded verify-runtime fixture;
новых runtime modules/services/registries нет. Exact diffstat появится только у
реализации на согласованной базе — doc hunks не выдаются за готовый patch artifact.

- Возражение: partial save сохраняет незавершённый вызов. Да, как native incomplete
  display/history data, а не execution receipt. Он не попадает в outer effects;
  следующий native converter отбрасывает unpaired/orphan call. Сохранение только
  receipt без текста эту задачу не решало бы.
- Возражение: queue harvesting до assertion уже изменяет output/status. Это чистая
  native подготовка без executor; при отказе один прежний status owner помечает
  unexecuted call incomplete до сохранения. Новый consumer не парсит/не чистит queue.
- Возражение: разрешён partial без signed success terminal. Только явный native
  incomplete/refusal, отсутствующие pending effects и отсутствие error/stickyreject
  дают normal display finalization. Tools admission=False; silent EOF и mixed
  placeholder не пользуются этим исключением. Это необходимое разведение display
  и effects, а не общее послабление barrier.
- Возражение: display mappings увеличивают сопровождение core. Они конечны,
  используют existing reducer/status/Chats, сохраняют original admitted frame и
  raw refusal. Без них обещание «refusal/partial/reason сохранены» неверно. При
  upstream upgrade нужно сверить эти native fields и убрать equivalent backport.
- Неизвестные terminal tails могут дать ложный отказ. Не добавлять blanket bypass
  annotations/citations: это потенциальные данные. Квалификация actual carriers
  разрешённых моделей остаётся необходимой; база04f/a002 её за proposal не проходила.

Это план, не выполненные тесты или performance PASS. Fallback — обязательный
незавершённый остаток #630/#623. Такими же обязательными остаются gateway buffered
non-success/refusal (включая четыре declared models), защищённый legacy CI,
multi-choice CC и прочие ранее согласованные маршруты. Нынешний completed-force
и admitted-partial срез не выполняет ordinary partial/refusal UX всех моделей.
Office `f5579b06…` успел accepted inspect A, B остановлен на raw VALUE `set`/`body`:
completion не выдаёт этим значениям trust и не маскирует VALUE-contract gap.

При реализации обновить существующие package hashes/patch-registry entry,
совместимые extension pins и обе архитектурные карты. Сейчас изменён только
proposal: карты/реестр не переписываются как будто patch принят. Поддержка — один
middleware backport; retirement при upstream equivalent before-tools completion/
capability seam, carrier qualification при обновлении версий. Полный #630 нельзя
закрыть первым срезом или зелёным CI документа.
