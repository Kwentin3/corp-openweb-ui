# GOAL #623 — native gateway candidate

This source is not production acceptance. The runtime remains LiteLLM 1.105.1:
native `CustomGuardrail`, `default_on`, pre/post hooks, `apply_guardrail`
extract/writeback, and the native iterator. No additional gateway, provider,
SSE serializer, persistent PII map or core patch is introduced.

The pinned Responses extractor omits `function_call.arguments` and
`function_call_output.output`. `ResponsesInputHandler` projects exactly those
fields through native content extraction/writeback. Other items, opaque
encrypted reasoning, signatures and IDs retain their native representation.

## Runtime contract

Mount `guardrail.py` as `corporate_anonymizer.py`, plus `anonymizer_context.py`,
`anonymizer_detector.py`, and `anonymizer_morph.py` on the same Python path.
Morphology uses the four exact hashed dependencies in
`requirements-morphology.txt`; the native image layer belongs to deployment.
The actual base is Python 3.13.16 / LiteLLM 1.105.1.

```yaml
guardrails:
  - guardrail_name: corporate-anonymizer
    litellm_params:
      guardrail: corporate_anonymizer.CorporateAnonymizer
      mode: [pre_call, post_call]
      default_on: true
```

Required server environment: `ANONYMIZER_API_URL`, `ANONYMIZER_API_TOKEN`,
`ANONYMIZER_MAPPING_SECRET` (at least 32 bytes), `ANONYMIZER_CA_FILE`.
Production requires HTTPS with that explicit CA. The pooled `httpx.AsyncClient`
uses `trust_env=False`; HTTP loopback is an explicit fixture option only.
The existing detector accepts `POST /analyze` with
`{"text":["..."],"language":"ru"}` and exactly one span list per input.
Batches are bounded to 256 texts, 100,000 codepoints and 512 KiB JSON. Partial
batches, truncation, malformed offsets and detector failure are rejected.

The actual configured `user_custom_auth` must expose its trusted
`anonymizer_context(native_auth)` and `anonymizer_tool_digest(schema)` accessors.
The principal must already be marked authenticated by native custom auth.
Client metadata cannot supply this context. A native Logging request holds a
lease on actor/context-scoped RAM. Defaults: 128 contexts, 32 MiB overall,
4 MiB per context, 30 idle minutes after the last active lease. Active leases
are not evicted; exhausted limits fail closed. The deployed gateway has one
worker; separate workers would not share this map.

The existing auth owner rejects body/metadata/key/team guardrail opt-outs.
`default_on` alone is not an authorization guarantee. HTTP fixtures reuse that
production policy helper while substituting identity/DB; this is not production
database end-to-end acceptance.

## Replacement and restoration

Markers have the form `[[PER:A:ABCDEFGHIJKLM]]`: type, base-36 exact source
length and 64 HMAC proof bits scoped to verified actor/context and server key.
Collisions reject without overwriting. Exact known values are protected before
new NER, including escaped JSON strings. Overlap handling partitions observed
boundaries and never merges separate participants into a new identity.
Source marker lookalikes become one-pass literal markers, never permission to
read another value. Changed or unknown output markers fail closed.

Only PERSON accepts explicit `|nomn`, `|gent`, `|datv`, `|accs`, `|ablt`, `|loct`.
Dictionary morphology renders an already identified exact value; it does not
merge names or infer identity. Unknown/ambiguous forms require the exact source
marker. If two origins render the same text, inversion fails rather than
selecting an origin. Requisites restore exactly.

Ordinary tools receive validated masked JSON. Original tool arguments require
a verified operation and exact advertised schema digest:

- Research search: `query`; fetch: a whole approved exact source URL. Percent
  encoding is decoded for detection; replacement owns the entire original URI,
  preserving its exact bytes/hash reference.
- Delegate: native `task`/`context` or corporate `prompt`.
- `client_return`: structured arguments returned to the same authenticated API
  caller, only the verified API category without chat/server executor.
- Office finalization: explicit flag, file ID, source SHA, then only the literal
  text field. DOCX `find` and `replace` must be the SAME whole issued marker;
  only `replace` restores. XLSX/PPTX commands additionally require
  `expected_masked_value` equal to the proposed text BEFORE restoration. That
  field remains masked; the file-owning API compares it with the actual old
  cell/run at the exact path and bound SHA before stripping it for native batch
  execution. Initial Office receives markers.

Verified `document_ocr` reuses the existing service exception. Image admission
requires signed exact hashes for user originals with notice or a masked Office
render. The original CC `image_url.url` and Responses `input_image.image_url`
slots are checked before translator normalization. Role labels and arbitrary
image/tool flags grant no exception. A finalized Office render has no automatic
user-original permission.

Verified `trusted_inputs` attach an exact processed-text hash and masked file
source receipt to a native tool call ID. The guardrail reuses the actual pinned
native extraction methods and their task mappings, checking the flat text view
matches exactly. Only that particular tool-result slot preserves issued markers;
identical foreign tool text is still a literal source. There is no global hash
allow-list or new result transport. Unknown marker context fails closed.

Gemini `provider_specific_fields.server_side_tool_invocations` reinjects `args`
and `response` into provider requests. These two exact fields are scanned;
signed content must remain byte-identical or the request fails. Tool IDs/types
and signatures stay opaque. No arbitrary provider-field traversal is implied.

Visible text/reasoning/refusal and Responses summaries restore on a served
native copy; the raw SDK response stays masked. Streaming text withholds only
an unfinished marker prefix. Tool JSON is atomic until complete (32 active
calls / 512 KiB total), then emitted as native events. IDs, usage and opaque
fields stay native; Responses sequence numbers remain ordered. Earlier safe
text may have reached the client before a later error.

## Tests and remaining acceptance

Run in the bounded native-image test environment, with no paid provider:

```sh
python -m pytest -q deploy/litellm-anonymizer/test_context.py deploy/litellm-anonymizer/test_morphology.py deploy/litellm-anonymizer/test_native.py deploy/litellm-anonymizer/test_native_features.py deploy/litellm-anonymizer/test_proxy.py
```

CLI HTTP tests substitute stdlib external provider/detector and synthetic
authenticated principal. They also need existing
`scripts/goal584-budget-proof/mock_provider.py` and budget auth/provenance source.
They inspect actual outbound bodies/routes, both APIs, live and buffered
Responses, tool JSON, detector failure, opt-out attempts, aliases/retry/fallback.
The fixture owns bounded CLI shutdown; the supervisor owns resource limits.
Its cold-start readiness budget is 60 seconds, aligned with the existing native
Compose health-check start period. `native-startup.json` records UTC times,
elapsed startup, status and bounded provider discovery paths; this does not
change inference latency/timeouts.
Component tests use actual native translators/models. The Gemini case-history
test compares actual native converter payload/signature before restoration
with next-request masking, rather than asserting only a local map round-trip.

These remain explicit gaps, not inferred success:

- RAM loss needs verified issued-marker inventory plus available ACL-owned
  originals. Repeated NER on full plaintext history can miss a previously known
  value. No persistence/recovery admission is implemented. Unknown-marker
  refusal alone is not a recovery workflow.
- Signed thinking with old raw PII cannot be rewritten while preserving its
  signature. Input scanning rejects that change. Unsigned thinking, visible
  reasoning/refusal and reasoning-item summaries are covered. Separate display
  originals versus raw signed-state replay needs actual portal acceptance;
  raw thinking output is not claimed restored.
- Trusted artifact receipts currently belong to the current native request.
  Persisted prior-request Office results need source-owner revalidation; they
  are not trusted merely because they appear in history. File SHA alone does
  not authorize swapping participants.
- Stateless profiles require full history and reject `previous_response_id`.
  Encrypted reasoning is retained, not proven free of historical plaintext
  exposure. Case inversion after cache loss is unproven.
- Real Research/delegate/Office/API payloads, image notices, logging privacy,
  final quality and browser workflows require integrated acceptance. Synthetic
  HTTP/component success cannot replace those checks.
