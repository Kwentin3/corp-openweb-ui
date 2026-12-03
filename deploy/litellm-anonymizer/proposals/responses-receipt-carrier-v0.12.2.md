# Inactive proposal: preserve native Responses provider-specific fields

This proposal is not applied, installed, imported or executed. New core changes
are not authorized by the saved-chat receipt-emission task. Production, the
qualified `9fc` middleware and retained image `6dc14aa9...` remain unchanged.

## Observed boundary

Upstream owner:
[`backend/open_webui/routers/openai.py` at v0.12.2 commit
`6a18585ff4c2e5f6805f682222cfbc46dc669ef8`](https://github.com/open-webui/open-webui/blob/6a18585ff4c2e5f6805f682222cfbc46dc669ef8/backend/open_webui/routers/openai.py).
The exact installed router also includes the accepted tool-context and provider
capture overlays. Its complete SHA-256 is
`0039f04db833b705f2e64b9ed168efdcd93bb07b699a96e5ebb898f75960a829`;
the proposal pins target those installed bytes, not an arbitrary upstream file.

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

Affected format: non-stream Responses accessed through the native main chat route
and converted to its Chat Completions representation. Ordinary non-stream CC is
already returned as a parsed body; streaming CC/Responses take the native stream
path, not this converter. The raw `/openai/responses` endpoint is not a substitute:
it bypasses main's request/response integration and would change the tested route.
Moving receipts into usage, IDs or visible content is not an acceptable workaround.

## Required authorization and acceptance

Only after explicit approval: add this generic preservation to the version-bound
existing overlay/build owner, fail on source drift, preserve the existing four
overlays and `9fc`, update registry and both architecture maps in the delivery PR,
and qualify the actual native non-stream Responses route. Required observations:
real gateway auth/signing/guardrail carrier survives this conversion; unchanged
cost_filter verifies and commits it before native output/save; real receipt-storage
failure releases no rejected text/tool call. The proposed core has had static AST
parse/compile only; no changed-core execution or runtime acceptance is claimed.

Retire the projection when a pinned upstream implementation preserves the same
native field through this route and the same affected acceptance succeeds without
the downstream change.
