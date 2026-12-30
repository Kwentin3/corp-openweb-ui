# GOAL623: Research CC checkpoint input digest

The actual Research run `goal623-research-native-20261204-132758` passed its
Responses case (three fixed provider calls), then failed before the CC provider:
`CorporateAnonymizer._finish_input` raised `TypeError: Object of type datetime
is not JSON serializable`. The traceback is retained in private
`local/goal623-stage1/research-native-scope/goal623-research-native-20261204-132758/gateway/native.stderr.txt`.
The first failing metadata value/path was not captured; the component's nested
`cached_model.updated_at` is representative synthetic data, not an observed key.
The later actual CC run `goal623-research-native-20261204-134941` retained a
bounded key/type-only pre-hook observation: `metadata.litellm_received_at` is
`datetime`, and `metadata.user_api_key_auth` is `UserAPIKeyAuth`. No values were
printed by that diagnostic.

The fix supplies FastAPI's existing `jsonable_encoder` as the default for the
existing canonical `json.dumps`. FastAPI's native datetime encoder uses ISO
format. JSON-native fields take the previous serialization path; sorting,
separators, UTF-8 and `allow_nan=False` remain unchanged. This projects values
only while computing the digest: provider input, roles, tool schemas, exact raw
tool JSON and opaque state are not rewritten. No core or dependency changes.
The encoder is the existing FastAPI JSON transport primitive, rather than
LiteLLM's lossy logging `safe_json_structure` (which can substitute depth/cycle
markers and strip NULs). No new general serialization contract is introduced.

Three affected component cases passed with the existing local FastAPI 0.121.0
environment, without installation. They execute the source-extracted production
`_finish_input`/`_apply_saved_calls` methods and the added test functions; they do
not constitute full LiteLLM hook acceptance. The HEAD method reproduced the
datetime error. The candidate preserves the previous JSON-only CC/Responses
digest exactly, accepts the native datetime projection without mutating input,
binds changed instructions to a different digest, and still rejects NaN and an
unsupported scalar. Private receipt:
`local/goal623-stage1/response-barrier-isolated/cc-datetime-components.safe.json`.
The same cases are in the existing `test_native_features.py` for the native CI
environment. No remote work/resources were started by this fix.

The actual CC continuation passed with guardrail overlay SHA256
`3a45af8595e193648dca675319dbb0b533161559dc077cc24b97f3c4b90a86e3`:
three real protected CC provider requests retained their complete context and
schema bindings; the attempted changed sensitive URL received the native refusal
and no HTTP request reached that destination. The accepted Responses case was not
repeated because its JSON-only digest is unchanged. Final legacy continuation
then passed through two service calls and a source-bearing primary call; its
separate setup failures and isolated reranker boundary are retained in
[the Research report](GOAL623_RESEARCH_NATIVE.md). Primary recovery and focused
OFF acceptance remain scoped to their published evidence. This actual CC result
adds hook acceptance for the observed metadata types, not a production rollout.
