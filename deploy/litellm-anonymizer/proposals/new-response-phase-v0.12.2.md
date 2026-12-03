# Narrow provider-response barrier proposal for #630

Status: proposal only. Not approved, applied, built, installed or executed. Feature remains OFF; detector quality remains 217/226 FAIL. The rejected historical five-file preflight proposal is unchanged.

This revision addresses [the review](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7370999631) with [its source-based correction](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7371165397). It changes only the existing OpenWebUI middleware.py (+103/-2). No LiteLLM patch, HTTP route, provider client, preflight request, receipt store, module cache or SSE parser/serializer is added. Exact target bytes and inspected native sources are pinned in new-response-phase-v0.12.2.pins.json. The target is the exported installed image, not an arbitrary v0.12.2 checkout. The retained read-only identity check at 2026-12-03 06:43 UTC matched the running image and middleware SHA256; this revision did not refresh production identity or other source exports.

## Confirmed gap and retained evidence

The previously accepted bounded replay of unchanged pinned native bodies used a real signed receipt and the existing adapter, forcing receipt storage failure:

- Non-stream: native answer emission/save preceded the outlet attempt to persist the receipt. Text and tool_calls still returned. The current budget outlet does not ingest this receipt.
- Stream: the budget stream filter raised from receipt persistence, but the native per-event Exception handler continued. Later text and function_call entered output/save. No external tool executed in that replay.

Previously accepted native storage replay also established the assistant anchor before inference, rejection of a missing anchor, and preservation of the receipt through normal output/task metadata upserts. These observations are component/source-body evidence, not live SQL or browser acceptance. Those accepted replays were not rerun to revise this proposal.

## Explicit opt-in and context

A filter opts in by defining callable provider_response(body, ...). The native filter selection keeps its order, toggles and model scope. Eligible functions are selected once per non-stream response, once per stream_body_handler invocation (including each continuation round), and once per API stream_wrapper. Selection uses the existing get_function_module and its native cache; no second cache or dispatcher is introduced.

The selected subset runs through existing process_filter_functions with filter_type='provider_response', preserving native valves and signature-based parameter injection. The dispatcher still does its own normal lookup/signature work for eligible handlers. This proposal makes no unmeasured CPU/latency claim. Filters without that method do not enter the new per-object barrier.

Portal streaming reuses native filter_extra_params, whose __body__ is the actual form_data argument of this stream_body_handler invocation: round #2 gets new_form_data after its request filters, rather than ctx['form_data'] from round #1. User/model/event parameters are built once by the existing streaming handler. API wrapping prepares its barrier parameters once; non-stream prepares them once only when eligible handlers exist. Optional __response_status__ carries the enclosing response status (200 for a plain dict).

The barrier runs before non-stream answer emission/save and before existing provider-event stream filtering/reduction/dispatch. Internal middleware events keep their existing path. A handler must return a dict; it may preserve the object or remove the private receipt carrier after durable acceptance. It must reject before releasing any output whose required receipt is not durably accepted.

## Non-stream response identity and error contract

Without an eligible handler, the original response object, body bytes, raw_headers, status and background are untouched by the new phase. With an eligible handler returning an equal JSON object, that same JSONResponse and its original bytes/headers/background remain. If the object actually changes (including in-place mutation), a serialized snapshot detects the change (including JSON type changes such as 1 to true): only response.body is rendered again and content-length is updated via the response's MutableHeaders view. The same response object preserves status, duplicate raw headers (including Set-Cookie), background and other response attributes. A plain dict follows its existing native return/merge path.

There is no core bypass based on the presence of error. Every supported provider dict, including error-only and mixed error/output, reaches the opt-in handler. The future adapter must explicitly preserve the known narrow native error-only shape: a nonempty error value with error as the sole top-level key must return unchanged without requiring a receipt. This preserves the provider/budget error for the native error path. It does not authorize an error+metadata envelope or any object with choices, output, text, tool calls, reasoning, event or unknown additional keys to skip validation. A mixed/unknown object must satisfy the normal receipt/output policy or be rejected; error is never proof of absence of output. Actual gateway/provider error envelopes must be checked before enabling the adapter, with additional accepted shapes justified from their actual consumers. This proposal does not invent an allowlist for hypothetical envelopes.

Existing native early HTTP 4xx/5xx handling remains unchanged. A receipt-storage/validation failure for output raises the barrier's fixed 503; an error-only provider/budget response must retain its original error, not be relabelled as a receipt failure. The adapter implementing this policy is outside this diff, so this contract is not claimed as implemented receipt protection.

## Terminal failure and actual transport scope

ProviderResponseFilterError is a distinct HTTPException with status 503 and fixed detail: "Provider response rejected by a response filter." The original exception is omitted from that outward error. Distinct rethrows bypass the existing per-event continue and both continuation catch blocks. Portal failure clears the response-stream cache and propagates to native request error handling. API wrapping uses its existing terminal error frames; an already-open HTTP stream cannot change its status. No user-cancel exception is synthesized. Existing outlet order and ordinary legacy stream-filter exception behavior remain unchanged.

On barrier failure the current round's response.body_iterator receives aclose when supported. Closing an outer iterator is not proof that an inner transport closed. The first portal response.background is already in the native finally and is retained; the earlier review's claim that it is necessarily skipped is not adopted. Continuation background cleanup, nested wrappers, actual aiohttp response closure and shared-session survival still need runtime proof. No global change to background/cancellation behavior is proposed.

The inspected native chat OpenAI/Responses transport already splits SSE into lines before middleware. The claimed ordinary chat bypass from a combined event:/data: frame was not established; a new parser is unjustified. This proposal retains the existing parsing and intercepts parsed provider dicts on that verified chat transport. Direct Responses endpoint coverage is separate and is not claimed here. Arbitrary plugin generators emitting combined frames, non-dict events or other unsupported framing are not qualified. Before feature activation, the future adapter/gateway must fail closed at route/transport selection for paths that cannot guarantee this barrier; it cannot rely on a hook that an unsupported generator never invokes. Enabling such a path requires a separately justified minimal change and acceptance on the actual route.

## What was checked and what remains

Static checks only: candidate AST parse/compile without execution, isolated git apply --check and apply against the exact pinned baseline with core.autocrlf=false, unchanged baseline bytes and unchanged outlet AST. Temporary isolated copies were removed. There was no import or execution of changed core, image build, installation, deployment or paid provider call.

Separate owner approval is required before any application or execution of changed core, including an isolated image. After that approval, a bounded fixed-data runtime check can establish the stop mechanism while detector quality work continues. Quality PASS remains mandatory before feature activation.

Required runtime acceptance includes receipt then storage failure then text/tool_call on stream and non-stream; missing/late/invalid receipt; tool-call and code-interpreter round #2 with actual new_form_data; no later output/save/dispatch; Redis cleanup and stable native UI/API errors; real iterator/transport/background cleanup; known provider/budget errors and mixed error/output; the same response/header/background without opt-in or body changes; ordinary CC/Responses success, outlet/footer and long-stream cost. Unsupported routes must stay disabled until qualified.

This patch alone does not activate receipt protection. The existing budget adapter must separately implement provider_response receipt ingest/readback and the error policy, remove old stream ingestion, and reject output before its first required receipt. The gateway must supply the ordered carrier. Carrier survival on actual CC/Responses routes, recovery after RAM loss, cancellation, auth/Logging snapshots and the next Research call remain required work for #623.
