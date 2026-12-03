# Narrow response barrier proposal for #630

Status: proposal only. Not approved, applied, built, installed or executed. Feature remains OFF; detector quality remains FAIL. The rejected historical five-file proposal is unchanged.

This alternative changes only OpenWebUI's existing middleware.py. It adds no LiteLLM patch, endpoint, provider client, preflight request, receipt store or SSE serializer. Exact target bytes and inspected native sources are pinned in new-response-phase-v0.12.2.pins.json; the patch targets the exported installed image, not an arbitrary v0.12.2 checkout. A read-only check on 2026-12-03 at 06:43 UTC confirmed the current running image ID and middleware SHA256 still match these pins; other source exports were not refreshed.

## Confirmed problem

A bounded replay of unchanged pinned native bodies demonstrated both reviewer cases with a real signed receipt and the existing receipt adapter. Transaction/session leaves supplied a forced storage failure:

- Non-stream: answer emission and native output save occurred before the candidate outlet attempted receipt persistence. The handler still returned text and tool_calls. The current budget outlet does not ingest this receipt at all.
- Stream: the current budget stream filter raised from receipt persistence; the native per-event Exception handler continued. Subsequent text and function_call entered native output and a save snapshot. No external tool executed in this replay.

Separate unchanged native storage-method replay confirmed that insert_chat_turn creates the assistant anchor before inference, a missing anchor is rejected, and normal output/task metadata upserts preserve the receipt in history and the normalized message representation. These are component/source-body observations, not live SQL or browser acceptance.

## Proposed contract

An optional Filter.response(body, ...) method uses existing process_filter_functions and existing filter selection, valves and parameter injection. For non-stream it runs before answer emission/save. For provider SSE JSON objects it runs before the existing stream filter and native reducer, reusing the already resolved filter_functions and FilterContext. Internal middleware events are not provider responses.

A response hook must return a dict. Failure is terminal and raises a distinct HTTPException carrying status 503 and the fixed text "Provider response rejected by a response filter." The original exception is not included in that outward error. An established SSE/socket stream cannot change its already-sent HTTP status; native error events/frames report that terminal failure. The exact failing response iterator is explicitly closed with aclose; for the pinned OpenAI route this reaches session_pool.stream_wrapper's finally/cleanup_response. The shared session is never closed. Distinct rethrows bypass the legacy per-event continue and both continuation catch blocks. The portal path clears its response-stream cache and propagates failure to native request error handling; the existing API wrapper produces its normal error frames. No user-cancel exception is synthesized.

The existing outlet code and ordering are unchanged. Existing filters without a response method retain their handler behavior, and ordinary existing stream-filter exceptions retain their current semantics. Non-stream JSONResponse rebuilding preserves status, headers and background while recalculating Content-Length after permitted body changes.

## Scope and remaining risks

This patch alone does not activate receipt protection. A separately reviewed change to the existing budget adapter must ingest/read back receipts in response, remove its old stream ingestion, and reject output before the required first receipt. The gateway must provide the ordered carrier. Those changes, recovery, auth/Logging snapshots and CC/Responses carrier survival are excluded here.

A new method name can collide with an existing custom filter helper; active filters must be checked before installation. The helper reuses native resolution and valve/module lookups; no new cache is introduced. The cost of the native per-event lookup needs runtime measurement. Cleanup proof currently relies on the pinned native OpenAI transport; arbitrary third-party streaming generators/background callbacks are not qualified. Existing plugin exception logging is unchanged; this is not a global logging-redaction fix.

Only AST parsing/compilation, isolated git apply --check and an unchanged-outlet AST comparison were performed on the candidate. The changed core was never executed. After explicit approval, required negatives are receipt then storage failure then text/toolcall for stream and non-stream, missing/late/invalid receipt, both continuation branches, real iterator/transport closure, stable UI/API error, no later output or dispatch, and normal success/footer behavior. Cancellation, RAM-loss recovery and provider/Logging fidelity remain separate required acceptance work for the overall feature.