# #630: завершение защищённого раунда перед server-side tools

Статус: **переработанное предложение; код не реализован и не согласован**.
Отвечает на [ревью 7463359115](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7463359115)
и [дополнение 7463719536](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7463719536).
Учитывает два конкретных противоречия из [7474712693](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7474712693)
и случаи из [7475995907](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7475995907).
Первый срез — доказанный разрыв основного `stream_body_handler` перед tools.
Прежняя вставка после `[DONE]` в `stream_wrapper` **отозвана**: завершение уже
выдано и outlet запущен. Fallback остаётся обязательной частью приёмки #623.

Предлагается изменить существующий пакет `provider-response-v0.12.2`,
`open_webui/utils/middleware.py`, существующие расширения и узкий приватный
route-контракт `open_webui/main.py`: два core-файла, не one-file patch.
Добавление terminal-поля **меняет signed receipt contract**. Новых receipt phase,
carrier, store, SSE-парсера, буфера, provider client или dispatcher tools нет.
Реализация требует отдельного разрешения; данный документ его не предоставляет.

Учтены [7478780769](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7478780769)
и [ответ7479014517](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7479014517).
EOF gate перед forced completed; display/reducer mappings сняты. Storage failure
остаётся обязательной незакрытой recovery-границей полного #623.
[Ревью7480055816](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7480055816)
принимает10f2d160 как достаточный первый security cut без ещё одного RFC-круга.
Ниже учтены два уточнения для реализации: refusal из native item/final output
и normal-save None guard только при выбранном response barrier. Это не разрешение ядра.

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
| retained `response-barrier-isolated/api-frontdoor-http/actual-main.py` | `72b5a4e804ea01930df40e56fa75b904c93601d952f197508ceb70b81feadbf3` |
| retained `round2-history/runtime-tasks.py` | `0e79d1da4b7064316cdf8994170b9d53eac1678d11369961fc2fe136f9d63e83` |
| retained `round2-history/runtime-env.py` | `c44eb4ddc6fb0fe66ee36d6910c9e128d11e91ba4df61534075437c247f7c78a` |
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
| Admitted partial/error → response_handler и Chats | SQL-first reuse прежнего cancel-save; без нового display reducer |
| Route ошибки → main.process_chat/fan-out | Новый private per-call ctx из scheduler owner |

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
@@ stream_body_handler: immediately after existing flush
+                    # MOVE pure L6038 append(_split_tool_calls(response_tool_calls)) here.
+                    # MOVE unchanged Responses harvest L6040-6068 here, once.
@@ stream_body_handler: after pure harvest, BEFORE EOF-only completed/status/emits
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
@@ stream_body_handler: after successful assertion
                     # Existing EOF cleanup/reasoning finalization L5983-6012.
                     # Existing arguments/status/completion emits L6014-6037.
-                    tool_calls.append(_split_tool_calls(response_tool_calls))
-                    # Responses harvest L6040-6068 moved above, not copied.
                     return normalize_usage(response_usage)
```

Completion получает пустой **внутренний dict**, не `Response` или `None`: иначе
существующий handler отвергнет его до dispatch. Возвращает тот же dict, не меняет
provider payload. Consumer хранит terminal/error на current producer; core передаёт
actual pending-effects boolean от существующего queue owner и вызывает assertion.
Это одна completion seam после flush и чистого harvest, **до** EOF-only
reasoning ended_at/status и function-call completed/completion emits L6004–6037.
Прежнее место после них было поздним. Queue/parser не дублируется; genuinely
closed prior reasoning/A не откатываются. Создание queue ещё не effects;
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
+                state.refusal_seen |= any(
+                    bool(_get(_get(row, 'message'), 'refusal')) for row in rows
+                )
+                if (len(rows) == 1 and _get(rows[0], 'index') == 0
+                        and not state.refusal_seen and not state.round_rejected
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
+                            and not state.refusal_seen and not state.round_rejected
+                            and not tool_buffers
+                            and not any(_get(part, 'type') == 'refusal'
+                                for item in _get(native, 'output', []) or []
+                                for part in _get(item, 'content', []) or [])):
+                        terminal = {'native_api': 'aresponses', 'id': _get(native, 'id'), 'status': 'completed'}
+                elif state.api == 'chat':
+                    rows = _get(event, 'choices', []) or []
+                    if (len(rows) == 1 and _get(rows[0], 'index') == 0
+                            and not state.refusal_seen and not state.round_rejected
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

## Конечный outcome и completion contract

Actual mode None отказывает ON для stream и nonstream; legitimate injected False
означает известный nonstream. Accepted predicate/terminal/receipt контракты выше
сохраняются. Cost использует прежний private current-producer context.

```diff
@@ Cost existing imports
+from fastapi import HTTPException
@@ Cost.provider_response signature/internal predicate call
+    # Pass the accepted actual-mode and completion capability parameters through here too.
@@ Cost.provider_response: existing pure_native_provider_error branch
+        producer = __request__.state._corp_anonymizer_native_producers[id(__metadata__)]
+        producer['provider_error'] = (body['response']['error']
+            if body.get('type') == 'response.failed' else body['error'])
+        producer['round_rejected'] = True
+        producer['terminal_accepted'] = False
         return body
@@ Cost.Filter: new completion method, same Filter dispatcher/signature injection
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
+            'message': 'Provider response did not complete; current-round actions were not executed.',
+            **({'reason': producer['native_incomplete']} if producer.get('native_incomplete') else {}),
+        })
@@ provider_response_filter_handler: keep iterator cleanup inside this except
-    except Exception:
+    except Exception as exc:
+        # Existing iterator cleanup remains before passthrough.
+        if isinstance(exc, HTTPException):
+            raise ProviderResponseFilterError(status_code=exc.status_code, detail=exc.detail) from None
         # Existing generic503 otherwise.
```

Cost импортирует публичный FastAPI HTTPException, не middleware. Native error
object/message не подменяется envelope. HTTP200 SSE не даёт upstream status:
если он неизвестен, completion использует502 с исходной ошибкой. Scope/signature
errors остаются503. Completion принимает/возвращает прежний внутренний dict.

### Sticky native outcomes: существующие guardrail/producer owners

```diff
@@ guardrail _RequestState.__init__, after self.receipt_snapshot = None
+        self.refusal_seen = False
+        self.native_end_seen = False
+        self.round_rejected = False
@@ async_post_call_streaming_iterator_hook, after kind = _get(event, "type")
+                envelope = _get(event, 'response')
+                native_error = (_get(envelope, 'error') if kind == 'response.failed'
+                                else _get(event, 'error'))
+                output_free_error = (native_error is not None
+                    and not _get(envelope, 'output') and not _get(event, 'choices'))
+                if output_free_error:
+                    state.round_rejected = True
+                if state.native_end_seen:
+                    if output_free_error:
+                        state.round_rejected = True
+                    elif not (kind is None and _get(event, 'choices') == []):
+                        state.round_rejected = True
+                        raise ContextUnavailable('Provider data after native response end')
@@ existing CC loop, immediately after choice_delta = choice.delta
+                        state.refusal_seen |= bool(_get(choice_delta, 'refusal'))
@@ existing Responses output_text/reasoning/refusal delta branch, before delta(...)
+                    state.refusal_seen |= kind == 'response.refusal.delta'
@@ existing Responses output_text/reasoning/refusal done branch, before text restore
+                    state.refusal_seen |= kind == 'response.refusal.done'
@@ _restore_item, existing refusal part branch before state.restore
+                state.refusal_seen = True
@@ iterator, immediately before the existing final yield self._attach_receipt(event, state)
+                if (output_free_error
+                        or kind in ('response.completed', 'response.incomplete', 'response.failed')
+                        or kind is None and any(_get(c, 'finish_reason') is not None
+                                                for c in _get(event, 'choices', []) or [])):
+                    state.native_end_seen = True
@@ anonymizer_native.bind_native_anonymizer_producer, API assignment, before existing return
+        producers[id(metadata)].update({
+            'refusal_seen': False, 'native_end_seen': False, 'native_incomplete': None,
+            'provider_error': None, 'terminal_seen': False, 'terminal_accepted': False,
+            'round_rejected': False,
+        })
         return
@@ same bind, immediately after the personal fresh dictionary assignment
+    producers[id(metadata)].update({
+        'refusal_seen': False, 'native_end_seen': False, 'native_incomplete': None,
+        'provider_error': None, 'terminal_seen': False, 'terminal_accepted': False,
+        'round_rejected': False,
+    })
@@ Cost.provider_response, replace final return-await with admitted-frame observation
-        return await accept_native_anonymizer_receipt(body, __metadata__, __request__, required=True)
+        producer = __request__.state._corp_anonymizer_native_producers[id(__metadata__)]
+        if producer['native_end_seen']:
+            usage = body.get('usage')
+            prompt_details = usage.get('prompt_tokens_details') if isinstance(usage, dict) else None
+            completion_details = usage.get('completion_tokens_details') if isinstance(usage, dict) else None
+            usage_tail = (
+                set(body) <= {'id', 'object', 'created', 'model', 'system_fingerprint',
+                              'service_tier', 'choices', 'usage', 'provider_specific_fields'}
+                and body.get('object') == 'chat.completion.chunk'
+                and body.get('choices') == []
+                and body.get('provider_specific_fields') in (None, {})
+                and isinstance(usage, dict)
+                and set(usage) <= {'prompt_tokens', 'completion_tokens', 'total_tokens',
+                                   'prompt_tokens_details', 'completion_tokens_details'}
+                and any(k in usage for k in ('prompt_tokens', 'completion_tokens', 'total_tokens'))
+                and all(type(usage[k]) is int and usage[k] >= 0
+                        for k in ('prompt_tokens', 'completion_tokens', 'total_tokens') if k in usage)
+                and (prompt_details is None or isinstance(prompt_details, dict)
+                     and set(prompt_details) <= {'cached_tokens', 'audio_tokens'}
+                     and all(type(v) is int and v >= 0 for v in prompt_details.values()))
+                and (completion_details is None or isinstance(completion_details, dict)
+                     and set(completion_details) <= {'reasoning_tokens', 'audio_tokens',
+                                                     'accepted_prediction_tokens', 'rejected_prediction_tokens'}
+                     and all(type(v) is int and v >= 0 for v in completion_details.values()))
+                and all(body.get(k) is None or isinstance(body[k], str)
+                        for k in ('id', 'model', 'system_fingerprint', 'service_tier'))
+                and (body.get('created') is None or type(body['created']) is int)
+            )
+            if not usage_tail:
+                producer['round_rejected'] = True
+                producer['terminal_accepted'] = False
+                require(False, 'anonymizer_response_data_after_native_end')
+        body = await accept_native_anonymizer_receipt(body, __metadata__, __request__, required=True)
+        producer = __request__.state._corp_anonymizer_native_producers[id(__metadata__)]
+        kind = body.get('type')
+        if kind in ('response.refusal.delta', 'response.refusal.done'):
+            producer['refusal_seen'] = True
+            producer['native_incomplete'] = 'refusal'
+        refusal_items = []
+        if kind in ('response.output_item.added', 'response.output_item.done'):
+            refusal_items = [body.get('item')]
+        elif kind in ('response.completed', 'response.incomplete'):
+            refusal_items = (body.get('response') or {}).get('output') or []
+        if any(isinstance(part, dict) and part.get('type') == 'refusal'
+               for item in refusal_items if isinstance(item, dict)
+               for part in item.get('content') or []):
+            producer['refusal_seen'] = True
+        if kind in ('response.completed', 'response.incomplete', 'response.failed'):
+            producer['native_end_seen'] = True
+            if kind == 'response.incomplete':
+                producer['native_incomplete'] = kind
+        for choice in body.get('choices') or []:
+            producer['refusal_seen'] |= bool((choice.get('delta') or {}).get('refusal'))
+            reason = choice.get('finish_reason')
+            if reason is not None:
+                producer['native_end_seen'] = True
+                if reason in ('length', 'content_filter'):
+                    producer['native_incomplete'] = reason
+        if producer['refusal_seen']:
+            producer['native_incomplete'] = 'refusal'
+            producer['terminal_accepted'] = False
+        return body
```

Function-relative changes reuse existing finite dispatch; новый parser/wordlist
или state owner не вводится. CC earlier refusal→empty terminal не даёт success.
Fresh flags инициализируются только constructor/new producer bind: новый
server-issued call JTI получает новый dictionary. При поздней ошибке, повторном
terminal и очередном frame того же producer ничего не сбрасывается.
Source accept_native_anonymizer_receipt L137–154 сам проверяет receipt, а не
отсутствие arbitrary late data. Поэтому новый Cost pre-accept hunk **читает**
native_end_seen после любого реального end, включая incomplete/length/refusal,
и ограничивает последующий frame конечной CC usage-формой. Ни annotations,
content, неизвестный top-level/provider field, произвольная вложенная usage
строка, новый terminal или choices с delta не проходят до accept/persist.
Receipt-bearing tail не объявляется usage-only: такой carrier требует отдельной
native qualification, здесь fail-closed. Guardrail empty-choices guard — ранняя
проекция, **не** доказательство strict usage: authoritative serialized JSON gate
теперь находится в существующем consumer до accept, без второго SSE parser.
Неизвестные timing/vendor usage формы не blanket bypass; их qualification остаётся
обязательной, нельзя заявлять совместимость всех tails по одному choices=[].
Pure-native-error branch выполняется до этого gate; output-free late error идёт прежним
error owner с исходным message, снимает admission; late content/tool вызывает отказ.
Full CC success hook теперь наблюдает actual choice.message.refusal перед signing,
stream hook — choice_delta.refusal; отсутствие delta у full result больше не
оставляет refusal_seen ложно False. Новых refusal→text mappings нет.
Responses refusal.delta сама не EOF; refusal.done→completed — нормальный lifecycle,
terminal snapshot не ошибочно считается поздней delta. Real incomplete/length/
content_filter закрывает исход, поздние content/tool данные sticky-reject.
Consumer берёт native kind/enums после admission текущего producer. Explicit
incomplete/refusal без pending effects допускает native finalization (tools
admission=False). Pending OPEN call/protocol_calls0 требует отказа до effects.
Silent EOF/provider error/sticky rejection/legacy CI этим исключением не пользуются.

## Сокращённый partial-save: SQL success, не обещание all recovery

Новые reducer/refusal→output_text, display metadata и русские reason notices
**удалены**. Сохраняются admitted full_output(), прежние native поля и исходный
object-error. Raw rejected buffered payload не становится admitted output.
CC finish_reason сейчас не сохраняется final SQLite upsert; новая persistence/
проекция Responses reason тоже не предлагается. Полный ordinary reason/refusal UX
остаётся обязательным остатком; этот security cut его не объявляет выполненным.

### Один прежний SQL-first partial owner

Nested save_cancelled_state L6900–6933 переносится в тот же response_handler рядом
с full_output. Existing loop остаётся один: in_progress/unexecuted calls incomplete,
completed A с парным result сохраняется; нового history/result writer нет.

```diff
@@ response_handler: MOVE former nested save_cancelled_state body here
+            async def save_partial_state(error_content=None):
+                partial_output = full_output()
+                # MOVE unchanged native result_call_ids/incomplete-status loop here.
+                saved = {'done': True, 'output': partial_output}
+                if error_content is not None:
+                    saved['error'] = {'content': error_content}
+                if save_to_chat:
+                    saved_chat = await Chats.upsert_message_to_chat_by_id_and_message_id(
+                        metadata['chat_id'], metadata['message_id'], saved,
+                    )
+                    if saved_chat is None:
+                        return None
+                return saved
@@ CancelledError: unchanged iterator close, shield and re-raise
-                    await asyncio.shield(save_cancelled_state())
+                    saved = await asyncio.shield(save_partial_state())
+                    if saved is not None:
+                        await event_emitter({'type': 'chat:tasks:cancel',
+                                             'data': {'output': saved['output']}})
+                        await clear_response_stream(request.app.state.redis, response_stream_task_id)
                 raise
```

Chats L1328–1365 возвращает model после transaction, DB exception→None; await
без проверки не commit. SQL precedes fallible emit. None не вызывает retry,
helper emit/clear или утверждение durable save. ON/OFF native cancel shape,
shield и re-raise сохраняются. ~35 native строк перемещаются, не копируются.
SQL-success/A переживают emit failure; None recovery остаётся незакрытым.

### Новый main seam: authoritative route decision, не SID predicate

Main L1816–1917 session/chat branch включает internal прямой await и automation
gather; message/task id создаются раньше. Middleware L3416 emitter также доступен
не-UI callers. SID/chat/emitter truthy не доказывают asynchronous UI. Достоверный
owner — существующий main fan-out. Цена: **новый private per-call контракт**:

```diff
@@ main.py: nested process_chat signature
-    async def process_chat(request, form_data, user, metadata, model, tasks=None):
+    async def process_chat(request, form_data, user, metadata, model, tasks=None,
+                           *, response_errors_via_events=False):
@@ main.py: before existing process_chat_response(response, ctx)
+                ctx['response_errors_via_events'] = response_errors_via_events
@@ main.py: existing fan-out process_chat call, unchanged positional args
+                response_errors_via_events=(
+                    not is_internal and not metadata.get('automation_id')
+                ),
```

Direct/API/internal default False; automation False, её caller ждёт итог.
Ctx передаётся в existing streaming handler, не общий request.state/request
metadata. Actual-stream bool и nonstream contract не меняются.

```diff
@@ response_handler: replace clear-only ProviderResponseFilterError catch
-            except ProviderResponseFilterError:
+            except ProviderResponseFilterError as exc:
+                if not (ctx.get('response_errors_via_events') is True
+                        and save_to_chat and event_emitter):
+                    try:
+                        await clear_response_stream(request.app.state.redis, response_stream_task_id)
+                    except Exception:
+                        log.warning('Provider response filter: response stream cleanup failed')
+                    raise
+                saved = await asyncio.shield(save_partial_state(get_message_error_content(exc)))
+                if saved is None:
+                    log.error('Admitted partial output was not saved')
+                    try:
+                        emit_only = await get_event_emitter(metadata, update_db=False)
+                        if emit_only:
+                            await emit_only({'type': 'chat:completion', 'data': {
+                                'done': True, 'output': full_output(),
+                                'error': {'content': (
+                                    'Response could not be saved; its unsaved output may be lost. '
+                                    + str(get_message_error_content(exc))
+                                )},
+                            }})
+                    except Exception:
+                        log.exception('Failed to emit unsaved partial response error')
+                    return  # handled UI error, no retry/SQL-done/helper clear; recovery NOT solved
+                try:
+                    emit_only = await get_event_emitter(metadata, update_db=False)
+                    if emit_only:
+                        await emit_only({'type': 'chat:completion', 'data': saved})
+                except Exception:
+                    log.warning('Committed partial output could not be emitted')
+                try:
+                    await clear_response_stream(request.app.state.redis, response_stream_task_id)
+                except Exception:
+                    log.warning('Committed partial response stream could not be cleared')
+                return
@@ response_handler: existing normal final-save, same one DB operation
-                    await Chats.upsert_message_to_chat_by_id_and_message_id(
+                    saved_chat = await Chats.upsert_message_to_chat_by_id_and_message_id(
                         # unchanged chat/message/output/usage payload
                     )
+                    if provider_response_barrier_selected and saved_chat is None:
+                        if ctx.get('response_errors_via_events') is True:
+                            log.error('Final admitted output was not saved')
+                            try:
+                                emit_only = await get_event_emitter(metadata, update_db=False)
+                                if emit_only:
+                                    await emit_only({'type': 'chat:completion', 'data': {
+                                        'done': True, 'output': current_output,
+                                        'error': {'content': (
+                                            'Response could not be saved; its unsaved output may be lost.'
+                                        )},
+                                    }})
+                            except Exception:
+                                log.exception('Failed to emit unsaved final response error')
+                            return  # UI error, no finished/outlet/helper clear; recovery NOT solved
+                        raise HTTPException(status_code=503, detail='Final response was not saved')
@@ same owner: MOVE single outer response.background call into common finally
-            if response.background is not None:
-                await response.background()
+            finally:
+                if response.background is not None:
+                    await response.background()
```

Handled refusal normal return — только помеченный saved asynchronous event route.
Main error_detail остаётся None: нет второго upsert/error event L1698–1733.
Предыдущее save→rethrow было дефектным. Chats L1073 merge **не стирает** committed
output; дефект — двойные writes/events и первый None→main done=True без partial.
Update_db=False у existing emitter исключает второй DB write. Normal return не
запускает outlet/followups/tools и не является HTTP API success.

На None адресованный route выдаёт обычный native **error**, содержащий partial
output и явное предупреждение о неуспешном сохранении, затем normal return
предотвращает второй main DB finalizer. `done=True` в этом event означает конец
UI error processing, **не** successful SQL persistence. Не обещается done=False:
Chat.svelte chatCompletionEventHandler L3346 сначала обрабатывает object-error
через handleOpenAIError L4338 (ставит UI done=True), затем присваивает output;
его done/error branch выходит до success chatCompletedHandler. У shared route
done=True также завершает UI error. Это source fit без нового UI/status mapping.
get_event_emitter(update_db=False) отключает запись именно этого socket owner;
это не утверждение отсутствия всех возможных browser autosave/queue writes.
При transport failure feedback best-effort и ошибку логируют; reload/durable
recovery остаётся непринятым. Saved SQL/output с object-error может рендериться existing
[ResponseMessage](https://github.com/open-webui/open-webui/blob/v0.12.2/src/lib/components/chat/Messages/ResponseMessage.svelte)
(error===true скрывает, object-error нет); это source fit, не browser PASS.

Common finally заменяет единственный outer background call, не дублирует.
Initial iterator finally L6074 и continuation close paths сохраняются.
CancelledError не глотается. Main outer finally L1734–1809 сохраняет MCP disconnect
в прежнем task без shield/new task вокруг anyio-owned cleanup, task deregistration/
active=false. Эти пути требуют адресной проверки implementation, не запуска сейчас.
Другие реальные exceptions остаются в прежнем main path.
Quiet None из normal final-save также не запускает partial-save как скрытый retry.
На адресованном async route есть только error completion, нет success/finished/outlet/clear; у остальных
routes HTTPException и последующий main finalizer остаются объявленным gap ниже,
а не будто бы готовым исправлением всех save failures. Background cleanup error
остаётся реальной native ошибкой; этот документ не маскирует его как refusal.
Normal-save None guard действует только при выбранном response barrier: OFF
normal-save failure branch сохраняет прежнее поведение. Перенос общего cancel-save
и его ранее раскрытый SQL-first порядок остаются отдельной частью proposal;
полная неизменность порядка OFF Stop этим уточнением не заявляется. Принятые
здоровые OFF/per-round/progress повторно не пересматриваются.

### Storage None и routes: обязательные непринятые границы

Tasks.cleanup_task удаляет response_streams entry; его вызывают main finally
L1766, create_task done callback, stop/stale cleanup. Return не обходит уборку.
Reader get_response_streams_by_chat_id использует active task ids. Local dict
не имеет TTL/cap; Redis REDIS_RESPONSE_STREAM_TTL default3600 допускает отключение,
hexpire под suppress(Exception) best-effort. Гарантированной bounded retention нет.

Отозван claim «не clear в helper значит последняя server copy сохранится».
При DB None/exception first-round partial может исчезнуть при native cleanup;
committed A остаётся в SQL, новая durability не заявлена. Root отложил retention
subsystem: tasks.py не меняется, нового store/registry/retry/TTL нет. Это
**частичное решение** критерия747878 и обязательная непринятая recovery-граница
полного #623, не PASS и не отказ от требования. Нужно следующее явное owner
решение по main/tasks cleanup/read seam с доказанным bounded lifecycle/feedback
или иному согласованному native durable recovery; unbounded dict не удерживаем.

Unsaved/API/internal/automation не объявлены исправленными этим normal return;
их необходимое main-finalizer/error решение остаётся mandatory route gap.
Неподдерживаемый ON refusal не completed product. Native converter/history
прежний: misc L389–399/513/526 требует парный result, middleware L2368/2577
использует convert_output_to_messages/sanitize_tool_pairs. Incomplete B не
становится orphan provider call и не получает выдуманный result.

## Конечная приёмка после отдельного code grant

1. Exact022c/silent EOF/OPEN placeholder: effects0; gate раньше EOF completed,
   arguments.done/output_item.done/reasoning-finalize. Pure harvest один;
   genuinely closed prior reasoning/A не откатывается.
2. Actual-mode None в oldcore+newCost отказывает ON для stream с omitted request
   stream и nonstream; injected False известен. Оба mismatch направления;
   generic Filter без predicate optional, predicate True требует completion.
3. CC early refusal→empty terminal не signed success. Responses refusal.delta→
   refusal.done→completed не fake EOF; tools запрещены. Real incomplete/length/
   content_filter→late content/tool sticky reject. Terminal→usage-only допустим,
   terminal→late error→повтор terminal запрещён.
   Full CC message.refusal с finish_reason=stop также не signed success.
   После response.incomplete и CC length/content_filter проверить separately:
   обычный строго numeric usage trailer проходит; choices=[] с annotations,
   provider fields, content или неизвестным usage полем отказывает **до** accept/
   persist. Та же проверка после successful terminal; native_end_seen не мёртвый
   flag. Other actual vendor/timing tails пока не квалифицированы этим hunk.
4. Explicit partial/no queue: native finalization без искусственного502, прежний
   admitted output/native error. Text+OPEN call/protocol_calls0: queue=True,
   refuse before effects, SQL success сохраняет output/error/B incomplete.
   Новый reason/refusal display не ожидается; raw gateway rejection не admitted.
5. Saved async route: SQL перед emit; transport failure не стирает output/A,
   нет второго main write/event. Quiet None: error completion с admitted output и
   явной storage error, UI done не SQL-done; no retry/success/helper clear.
   Проверить existing UI render/queue handler и возможные client writes;
   transport failure и возможная потеря при cleanup — **не PASS recovery**. Reload,
   storage failure и direct/API/internal/automation/unsaved остаются gap cases.
6. A/result/receipt→B partial→Stop→next user turn: A сохранён, B incomplete,
   следующий provider input без orphan B/выдуманного result, B effects0.
   ON/OFF Stop/iterator/background/MCP/task cleanup сохраняются.
7. Incoming terminal frame binding до merge; historical terminal не admission.
   Buffered declared mode/supportsFalse/id→upstream effectiveFalse/full completed
   JSON→served SSETrue: обе force paths (post-success и streamhook) подписывают
   terminal при unchanged inventory. Это patch acceptance, не повтор базы3ee/c7b8.
8. Protected legacy CI не пользуется no-pending exception, executor0. Адресный
   Workspace UI actual context/tools/receipt/SQLite/cleanup; accepted неизменные
   OFF/per-round/progress не ревьюить заново.

## Цена и обязательный остаток

Core: middleware selector/dispatch/EOF ordering, один reused partial-save owner,
общий background cleanup; main.py — новый private route→ctx контракт. Удалены
reducer/refusal→text/reason-notice hunks. Tasks retention не входит. Existing
extension owners: guardrail, provenance/signer, anonymizer_native, Cost; embedded
fixture требует совместимого predicate. Старый счёт «семь areas/один файл» снят.
Implementation diffstat отсутствует: doc hunks function-relative, не применены.

Main-free нельзя называть решением #2: SID/emitter не доказательство, rethrow
даёт второй finalizer. SQL-first даёт сохранность только при успешной DB;
None recovery не доказан. Снятые display mappings сокращают первый patch,
но не выполняют ordinary refusal/reason UX. Queue exception не разрешает tools.

Fallback after-DONE hook отозван: там нет tools, но DONE/outlet уже слишком поздно.
Fallback не выдаёт capability, ON refuse до frames — безопасная граница,
не выполненный продукт; existing update_assistant_message_from_stream/outlet
до yield DONE/disconnect требует отдельного owner решения, без нового SSE parser.

Fallback, четыре declared buffered non-success/refusal routes, protected legacy
CI, multi-choice CC, ordinary reason/refusal UX, API/unsaved и storage recovery
остаются **обязательными** #630/#623. Text-only gateway option выше — отдельное
owner решение; mixed buffered partial/tool payload fail-closed, не квалифицирован.
Office f5579b06 accepted A/B VALUE-contract gap terminal не маскирует.

При implementation нужны package hashes/patch registry, compatible extension pins
и обе карты. Сейчас только документ: runtime68c753/source3a045 без изменений.
Retirement — upstream equivalent before-tools completion/capability seam.
Никакие core/app/tests/NN/CI не запускались. Готовность документа не закрывает
#630/#623 и не даёт core permission; owner review/route recovery выбор остаются.
