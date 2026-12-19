# Approved Responses carrier: historical proposal and baseline analysis

On 2026-12-04 the owner explicitly approved “implement and test in isolation”.
The two-line projection is now implemented inside the existing
[`provider-response-v0.12.2` package](../../openwebui-patches/provider-response-v0.12.2/README.md),
with one installer and both-file pins/retirement in that package's manifest.
The standard isolated export and five affected native personal calls passed:
text/tool protocol after SQL commit, failed storage/incomplete/refusal before
release. See the [current report and limits](../../../docs/reports/2026-12-04/GOAL623_RESPONSES_TERMINAL_FOLLOWUP.md).
Production, feature OFF and middleware `9fc…` are unchanged. This file and its
original diff retain the pre-approval baseline/rationale below; statements about
the inactive proposal describe that earlier state, not current authorization.
The consumer table below is the earlier personal-only emitter snapshot; later
strict Service/API variants and their separate qualification are in that report.

## Observed boundary

Upstream owner:
[`backend/open_webui/routers/openai.py` at v0.12.2 commit
`6a18585ff4c2e5f6805f682222cfbc46dc669ef8`](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/routers/openai.py).
The exact installed router also includes the accepted tool-context and provider
capture overlays. Its complete SHA-256 is
`0039f04db833b705f2e64b9ed168efdcd93bb07b699a96e5ebb898f75960a829`;
the proposal pins target those installed bytes, not an arbitrary upstream file.

The two lines belong to the existing logical `provider-response-v0.12.2`
package. The package would cover `utils/middleware.py` and `routers/openai.py`,
with independent exact pins and retirement conditions below. This directory
retains the reviewable, unapplied router diff; it is not another installation
or build layer. The existing builder, installer and published middleware manifest
are unchanged until separate owner approval of the new router change.

`generate_chat_completion` reads a non-stream Responses body and calls
`convert_responses_result` before the main response consumer / `9fc` phase.
The converter projects only `id`, `object`, `model`, `choices` and `usage`.
Consequently the existing top-level `provider_specific_fields` is lost even if
the gateway emitted a genuine signed receipt in that standard extension field.
The saved-chat adapter then correctly fails closed because no receipt arrived.

This was reproduced by executing only the **unchanged installed converter** on
a fixed native-shaped response: text and usage survive while the extension field
does not. The witness is not a signed receipt and is not claimed as gateway E2E.
Private source-bound evidence is
`receipt-emission.responses-carrier-gap.safe.json` under the task evidence folder.

## Current and proposed projection

Current return shape:

```python
return {
    'id': response.get('id', ''),
    'object': 'chat.completion',
    'model': response.get('model', ''),
    'choices': [...],  # existing text/tool-call conversion
    'usage': response.get('usage', {}),
}
```

Proposed additional generic projection, retaining the existing field by presence:

```python
    **({'provider_specific_fields': response['provider_specific_fields']}
       if 'provider_specific_fields' in response else {}),
```

The diff adds two lines to one router function. It introduces no corporate policy,
receipt parser, cache, serializer, endpoint, provider client or state owner.
Validation and carrier removal remain with the existing response filter/adapter.
No field is invented when the native response did not contain one. Existing
IDs, visible text/tool-call projection and token usage values remain untouched.

This representation-only addition must not make a signed receipt a statement
that the provider completed successfully. On the actual `0039` converter,
`status`, `error`, `incomplete_details` and refusal content are otherwise lost.
The existing gateway post hook owns rejection of unsuccessful nonstream Responses
**before** original-text restoration, tool binding and receipt signing. A refusal
part is a refusal even when the envelope says `completed`. The hook returns a
static native HTTP error. Actual qualification observes the unchanged OpenAI
router and main's HTTP-error branch return `JSONResponse(503)` and save/emit the
same error before converter or `provider_response` filter invocation. The carrier
proposal itself adds no status/error translator.
See [the affected source and native observations](../../../docs/reports/2026-12-04/GOAL623_RESPONSES_TERMINAL_FOLLOWUP.md).

## Actual receipt consumers

Emission is gated by `category == personal` and all root-chat, chat, message,
call and model IDs in `_RequestState.saved_receipt`. It is not universal to all
callers of this converter.

| Route | Receipt and actual consumer |
| --- | --- |
| Saved personal main chat / saved 1C chat | Gateway emits; enabled `cost_filter.provider_response` verifies and commits it to `message.meta.owui_anonymizer`, then removes the carrier before native output. Current nonstream Responses instead loses it in `0039` and fails `receipt_required`. |
| ServicePipe / auxiliary service / unsaved managed API | Their verified service/API scope does not pass the emission gate. No saved-chat receipt reaches the worker/API client. Enabled unsupported routes also retain their existing explicit request refusal; this proposal does not qualify them. |
| Community `sub_agent` with personal full IDs | Gateway can emit. The inner loop calls the native provider without the main response phase. CC dictionaries can therefore contain the top-level carrier; current `0039` drops it for nonstream Responses. The loop reads `choices[0].message.content/tool_calls` and usage; it does not accept or persist the receipt. It appends only content/tool_calls and tool results to its in-memory messages, and returns final content/error text to the parent. The carrier is not part of that returned worker text or next message assembly. After gateway RAM loss there is no accepted inner-round receipt inventory/producer checkpoint for recovery. This gap remains open. |

The receipt's actual fields are `schema`, `actor_id`, `root_chat_id`, `context_id`,
`producer.{call_id,model,chat_id,message_id}`, `inventory` (typed HMAC markers),
`url_hashes`, `protocol_calls` (tool names and argument hashes), `executions`
(empty for gateway-issued receipts), and `signature`. Optional codec fields
`request_sha256/native_api` are not emitted by this post hook. These fields do
not contain original names or argument values. A top-level field retained inside
an inner response is not proof that original PII went to an external API client.
The missing inner response admission/recovery is the concrete product defect.

Affected format: non-stream Responses accessed through the native main chat route
and converted to its Chat Completions representation. Ordinary non-stream CC is
already returned as a parsed body; streaming CC/Responses take the native stream
path, not this converter. The raw `/openai/responses` endpoint is not a substitute:
it bypasses main's request/response integration and would change the tested route.
Moving receipts into usage, IDs or visible content is not an acceptable workaround.

A 2026-12-04 readonly stored-selector read confirms enabled connection index `0`
uses `api_type=responses` for `gpt-5.4-mini`, `gpt-6-luna`, `gpt-6.1-sol` and
`gpt-6.1-terra`. Active Office/document profiles inherit `gpt-6.1-terra`; the
community worker explicitly asks for nonstream. These are actual configured
selectors, not observed protected production traffic. `saved-chat-responses` is
only a synthetic qualification alias. A working raw direct API consumer with a
correct saved personal issuer has not been established; saved-ID 1C enters main.

## Required authorization and acceptance

Only after explicit owner approval: extend the existing `provider-response-v0.12.2`
overlay/build owner to the two pinned files, fail on source drift, preserve the existing four
overlays and `9fc`, update registry and both architecture maps in the delivery PR,
and qualify the actual native non-stream Responses route. Required observations:
real gateway auth/signing/guardrail carrier survives this conversion; unchanged
cost_filter verifies and commits it before native output/save; real receipt-storage
failure releases no rejected text/tool call. The proposed core has had static AST
parse/compile only; no changed-core execution or runtime acceptance is claimed.

Retire the router projection when a pinned upstream implementation preserves the
same native field through this route and the same affected acceptance succeeds
without that part. Independently retire the middleware part when upstream owns
equivalent pre-output response selection, terminal failure propagation and durable
accepted tool checkpoints, verified through the affected native SQL/history route.
One part's retirement must not remove the other part without its own evidence.
