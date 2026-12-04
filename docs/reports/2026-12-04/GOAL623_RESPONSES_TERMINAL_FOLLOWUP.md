# GOAL #623: nonstream Responses terminal follow-up

Follow-up to [review 7381873745](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7381873745)
and [review 7384682221](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7384682221).
Feature remains OFF; detector quality remains **221/226 FAIL**. This is a narrow
source/native-runtime result, not completion of #623 or production acceptance.
The proposed router addition remains unapproved and unexecuted.

## Existing owners and observed baseline

| Meaning / transformation | Owner | Contract and consumer |
| --- | --- | --- |
| Provider HTTP200 Responses decoding | LiteLLM OpenAI Responses transformation | Validates/constructs native `ResponsesAPIResponse`; keeps `status/error/output`. It does not reject incomplete/refusal terminals. |
| Terminal admission and restoring protected values | Existing `CorporateAnonymizer.async_post_call_success_hook` | Native post hook runs before served output/receipt. This is the changed owner. |
| Text/tool extraction | Native `OpenAIResponsesHandler.process_output_response` | Extracts text/tool calls and calls the guardrail; it does not own terminal admission. |
| Nonstream Responses → chat completion representation | Installed OpenWebUI `convert_responses_result`, router `0039f04d…` | Retains text/tool calls/usage; drops status/error/refusal/carrier. Remains unchanged. |
| Saved personal response admission | Existing `cost_filter.provider_response`, middleware `9fc3dcd8…` | Successful responses require receipt commitment before output/Tool. In the observed HTTP503 cases the native main error branch returns before this phase. |

The exact gateway image `551f9c61…` was inspected by `docker create/cp/rm`
without starting a container. Its installed transformation and guardrail handler
were read before changing production source. Native HTTP-error serialization is
also existing code: `HTTPException` becomes a structured output-free error.
The OpenAI router returns HTTP>=400 before calling `convert_responses_result`.
No new translator, transport, registry, state owner or converter was introduced.

Baseline used unchanged `63f19d87` guardrail (`56306247…` mounted bytes), actual
gateway HTTP/auth/signer and native main/router/filter/SQLite. Only detector,
external provider and financial row IO were fixed leaves, as in the accepted
saved-chat harness. Four provider responses were explicitly HTTP200:

| Case | Actual provider fields | Actual baseline result |
| --- | --- | --- |
| Incomplete | `status=incomplete`, message incomplete, `incomplete_details.reason=max_output_tokens`, partial text and valid completed function call with arguments `{}` | Gateway issued signed receipt; converter emitted text/tool_calls with `finish_reason=tool_calls`, losing incomplete state and receipt; actual filter rejected `receipt_required`. |
| Failed | `status=failed`, non-null native error, text and function call `{}` | Same loss and `receipt_required`; failure was not intercepted upstream. |
| Error | `status=completed` plus non-null native error | Same loss and `receipt_required`; completed status alone is insufficient. |
| Refusal | `status=completed`, content part `type=refusal`, function call `{}` | Gateway issued receipt; converter discarded refusal text and produced an empty-content tool-call completion; actual filter rejected `receipt_required`. |

These baseline post-converter dictionaries are retained in this follow-up's
`terminal_cases[].filter_inputs`; they were observed, not reconstructed from the
converter source. The existing receipt-required stop prevented Tool effects in
this unchanged core. A false success after the proposed +2 projection remains a
composition inference, **not** a claimed execution of changed core.

## Minimal change

The existing post hook now checks native Responses fields before calling the
native restoration handler, recording protocol arguments or signing receipts:

| Condition | Static terminal reason |
| --- | --- |
| Envelope status is not `completed` | `provider_responses_not_completed`: model did not finish; partial text and tools not accepted. |
| Completed envelope contains non-null `error` | `provider_responses_error`: model returned an error; text and tools not accepted. |
| Native output content includes a `refusal` part | `provider_responses_refusal`: model refused; text and tools not accepted. |

The response is native HTTP503 with a fixed Russian message. Provider error text,
refusal text, partial output, arguments, originals and receipt are excluded from
the error. The request lease is released by the hook's existing `finally`.
Checks apply at the Responses success-hook boundary; the separate streaming hook
and its `in_progress` events, Chat Completions and the existing OCR exception are
unchanged. This does not broaden into general streaming/provider error handling.

## Native result and exact scope

The changed guardrail's four actual native cases returned gateway HTTP503 and
main `JSONResponse(status_code=503)` with static Russian error messages. Main
saved `assistant.error.content` with `done=true`, empty content and no receipt,
and emitted the same `chat:message:error` text. `filter_inputs=[]`: neither
converter nor response filter was called on this native HTTP-error branch.
Exactly four provider requests occurred; no Tool artifact or continuation.

The observed HTTP shape is `{"error": {"message": "<fixed Russian message>",
"type": "internal_server_error", "param": null, "code": "503",
"provider_specific_fields": {"error": {"code": "provider_responses_...",
"message": "<same fixed message>"}, "guardrail_name": "corporate-anonymizer",
"guardrail_mode": ["pre_call", "post_call"]}}}`. This is LiteLLM's existing
error serialization. The native user-facing event is `chat:message:error` with
`data.error.content=<same fixed message>, data.done=true`; the assistant SQL
message has empty `content`, that `error.content`, and `done=true`.

The run's original assertion failed because it searched every socket event for
the fixed name, including the legitimate initial `chat:messages` event echoing
the user's own input. That original FAIL is retained. The corrected existing
fixture checks assistant state, actual HTTP outcome and terminal error events.
Re-evaluating all four retained native observations gave **16 PASS**; no provider
case was rerun. The guardrail source was not changed after those observations.

Evidence: `goal623-responses-fixed-20261204-055215/`, including original
`webui/saved-chat-receipt.safe.json` and `terminal-assertions.safe.json`. Managed
RunId `5b45fb4794a747db8af81e09c30990e3` ended exit 1 for that fixture assertion,
`reason=exited cleanup=confirmed`; exact-owned remote remaining query returned
code 0, empty stdout/stderr. Changed guardrail mounted SHA-256 is
`76210206e7655af090106556451054fe98898b64dbcdda7d04fbcd906a34a60e`.

The single completed control ran on the same product artifact. It confirms the
post hook still emits a genuine receipt for completed non-error Responses, then
the unchanged `0039` converter drops it and the actual filter raises
`anonymizer_response_receipt_required`. This is **still a product FAIL**, not a
runtime PASS of the proposed core. The control's three assertions passed (plus
one user/one chat setup); it made exactly one fixed provider request.

Control evidence: `goal623-responses-control-20261204-055646/`; managed RunId
`ad24b25a0d3d4ba8923c41191ae65bec`. Its exact cleanup result is recorded alongside
the run receipt: exit 0, `reason=exited cleanup=confirmed`; exact-owned remote
remaining query returned code 0 and empty stdout/stderr. WebUI had auto-removed,
gateway was stopped and the internal network removed. The QA slot was handed to
the Office owner only after this check. Both runs used the same guardrail
`76210206…` bytes; Git's LF-normalized guardrail SHA-256 is
`7f44728be4098e0bc5d09f67b8cd28d142967af606116030c0bd7d356a8db5ba`.

Both runs use retained gateway image
`sha256:551f9c61b6d501a2a6e391e2a26eee0052857fdc633bbc30f2fce569ad6dbf9c`
and OpenWebUI image
`sha256:6dc14aa93b9438195352ccd78b90391f45c540a319539f599abdf7fd16d602ab`.
The exact unchanged native owners are:

- main: `72b5a4e804ea01930df40e56fa75b904c93601d952f197508ceb70b81feadbf3`;
- middleware: `9fc3dcd88fd41205ac89d2da7b2a43861e27a87c49669a98fcdcc969238f3639`;
- router: `0039f04db833b705f2e64b9ed168efdcd93bb07b699a96e5ebb898f75960a829`;
- production filter source: `3212dece7af2be1d645eb7657464348a44b9ff3c6a19ae3f7ed816e359f5808b`.

Private evidence root is
`local/goal623-stage1/response-barrier-isolated/` in the main working tree.
Baseline evidence: `responses-baseline-20261204-054651/`; local managed RunId
`21b2fcc232164d97afde0ab9e0e1037a`, terminal exit 1 for the expected first
contract failure, `reason=exited cleanup=confirmed`. Remote exact-owned remaining
query returned code 0 and empty stdout/stderr. WebUI auto-removed on exit;
gateway stopped and internal network removed.

Limits are the existing bounded supervisor's combined 2 GiB, CPU 2, PID limit
128 per container, gateway TTL 430 seconds and WebUI TTL 300 seconds. No ports,
production volumes, production credentials, new image or paid provider were used.
The source mounts are readonly; CRLF source bytes and Git LF are distinguished.
No previous 56-case saved-chat suite or accepted 49+9 core checks were repeated.

## Actual selectors and remaining consumers

A narrow 2026-12-04 readonly configuration read confirms stored connection index
`0` is enabled with `api_type=responses`, no prefix, and model IDs
`gpt-5.4-mini`, `gpt-6-luna`, `gpt-6.1-sol`, `gpt-6.1-terra`. Active
`corporate-documents`, `corporate-office-worker` and `corporate-template-author`
inherit `gpt-6.1-terra`; `goal584-budget-admin` inherits `gpt-6.1-sol`.
The earlier source/config audit identifies the auxiliary service target as
`gpt-6-luna` and the community worker default as `corporate-office-worker`.
This establishes configured native selectors, not actual user traffic or a
successful protected production call. The synthetic `saved-chat-responses`
qualification alias is not a production model or proof of production usage.

The nonstream format is required by #623 regardless of current streaming choices;
the community worker explicitly selects nonstream. Existing raw direct API use
with a correct saved personal issuer is not established. Saved-ID 1C calls enter
the main API path, not a demonstrated raw `/openai` consumer.

The receipt-emission gate and exact fields/consumers are documented in the
[carrier proposal](../../../deploy/litellm-anonymizer/proposals/responses-receipt-carrier-v0.12.2.md#actual-receipt-consumers).
Service/API scopes do not acquire saved-history receipts. Community inner rounds
can receive a carrier with personal full IDs but have no response admission or
durable receipt checkpoint; the inner loop passes only selected content/tool
calls into its messages and final text/error into its parent result. Missing
recovery after RAM loss remains an actual product gap. Neither that gap nor the
presence of identifiers/markers/hashes/signature proves original PII is contained
in the receipt or sent to an external API client.

The +2 router proposal belongs to the existing logical
`provider-response-v0.12.2` package with separate exact pins and retirement per
core file. Builder/installer/published manifest are unchanged. Owner approval,
real carrier survival/storage-failure qualification after approval, browser,
real finance, remaining Office/Service/Research/inner-loop recovery and eventual
production rollout remain separate obligations. No last-core-patch promise or
full GOAL completion is made.
