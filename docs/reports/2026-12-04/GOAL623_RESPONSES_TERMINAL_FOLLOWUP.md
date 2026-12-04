# GOAL #623: nonstream Responses terminal follow-up

Follow-up to [review 7381873745](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7381873745)
and [review 7384682221](https://github.com/Kwentin3/corp-openweb-ui/issues/630#issuecomment-7384682221).
Feature remains OFF; detector quality remains **221/226 FAIL**. This is a narrow
source/native-runtime result, not completion of #623 or production acceptance.
The baseline and terminal-only observations below precede the owner's explicit
approval of the two-line router carrier projection. The approved package and
its isolated image are identified at the end; production remains unchanged.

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

The +2 router carrier projection belongs to the existing logical
`provider-response-v0.12.2` package with separate exact pins and retirement per
core file. Following explicit owner approval, the existing installer prepares
both files before writing either; the existing builder and manifest carry the
same package. No separate installer or package layer was added. Browser, real
finance, remaining Service/Research/inner-loop recovery and eventual production
rollout remain separate obligations. No full GOAL completion is claimed.

## Approved package and isolated export

The exact source for this qualification is
`c7402e509964cb3f31da0b2c0fef1d583b11f315`. The subsequent `7dc9a937` change
only replaces the Office CLI download URL; it does not change this WebUI,
gateway or fixture artifact. Existing `active-ci` export run `47283303859`
built the candidate on the standard GitHub-hosted native owner. Its artifact
`15817465694` is `webui-runtime-c7402e509964cb3f31da0b2c0fef1d583b11f315`.

- CI image/config digest: `sha256:22da5524a02f87774fa1694ef4b5f15b44b2a1e7192b571a1bbc39639701bf25`.
- Imported native OCI manifest: `sha256:a6212d0eebb91af02e4c6cd3a12d1fb1ba3a77faa0c499ab6167f60078515a2c`.
- Build identity: `d04402a7d3e0e77956d5a9a87b8fbc7dcabcc458129386e91e76ba74ed08481d`.
- ZIP: 1,851,093,028 bytes, SHA-256
  `8164ff5739b26b388ac4ede485943ada67cd0f9bccc160741870e7325f177899`.
- Middleware remains `9fc3dcd88fd41205ac89d2da7b2a43861e27a87c49669a98fcdcc969238f3639`;
  router is `7b6278d472896100bfabae81221842e219058c329d33bc68ff0927586a2ded5d`.

The artifact's 13 declared files, individual checksums, source commit, build
inputs, command receipt, frontend manifest and all nine module pins were checked
after transfer. The module receipt retains the four existing production
overlays together with this two-file package. The first export `47281830101`
failed because its native source archive omitted this package; that diagnostic
is retained. The existing archive input list and its affected closure test were
fixed before the successful export.

Private export evidence is under `export-47283303859/` in the evidence root
above. The first 185-second load timed out. Its managed RunId
`09bb8b2fb3724ea1b1dec80a3d013c46` and native scope ended; the exact
Docker/containerd ingest had no open data FD or file lock, and its zero-byte
offset/update time remained unchanged. Retained lease/ingest metadata alone
was not treated as a live writer. After that evidence was accepted, exactly
one retry used native TTL 900 seconds/local TTL 1050 seconds on the same
verified bytes. Native `docker load` returned code 0. No daemon configuration,
committed content, unrelated image or container was removed.

The retry's original identity assertion failed because Docker 29's containerd
store exposes the OCI manifest digest as the image ID, while CI recorded the
config digest. That original FAIL remains in `import-20261204-074742.safe.json`
(managed RunId `8a74d6b952454271b41b23e62cba2174`). Native `ctr content get`
established the exact mapping: the `a621…` manifest hashes to `a621…` and its
config descriptor is `22da…`, 28,332 bytes; hashing that native config blob gives
`22da…`. The 36 layers total 4,750,751,744 bytes. Evidence:
`import-native-manifest.safe.json`, `import-native-identity.safe.json` and
`import-identity-mapping.safe.json`. No rebuild or further load was needed.

Before runtime qualification, native stopped-container `docker create/cp/rm`
read all nine module files from that imported image. Every actual hash matched
the CI receipt, including middleware `9fc…`, router `7b…` and the four existing
production overlays. The inspection container was removed before the gateway
started. This optional inspection was added only to the existing private
supervisor; it creates no product runner or installed component.

## Five affected native consumer calls: PASS

Exactly five fixed provider calls exercised actual gateway HTTP/auth, native
guardrail and codec, native Responses conversion, installed production cost
Function and native SQLite `Chats` on the imported candidate. The detector,
external provider and financial row IO remain fixed leaves; they do not replace
authentication or receipt decisions. There were **38 behavior PASS + 6 setup
PASS**, native fixture `success=true`, WebUI exit 0.

| Case | Actual native outcome |
| --- | --- |
| Completed text | Genuine carrier survives `7b…`; the production filter commits the receipt, an independent SQL connection sees it before each visible restored original, and the returned native response has no receipt carrier. |
| Completed valid function call, arguments `{}` | Receipt and matching canonical arguments digest are committed before the native tool-call release event; the native response releases the authenticated call and restored text. Nonstream does not automatically execute a Tool. |
| Receipt storage failure | Actual `Chats.edit_message_output` transaction is attempted, injected commit failure rolls it back, native main returns 503, and no text or tool arguments are released. |
| HTTP200 incomplete with valid function-call JSON | Static `provider_responses_not_completed` becomes native main `JSONResponse` 503; SQL/error events agree, with no receipt, completed output or Tool release. Converter/filter are not entered. |
| HTTP200 refusal | Static `provider_responses_refusal` follows the same native 503 path before converter/filter, without receipt or original output. |

For both successful calls the actual raw SDK object remains masked, the served
copy restores the fixed name, and native logging has masked text and no served
receipt. The observer reads the real SQL state at the existing emission seam;
it does not supply the receipt or replace the filter's admission decision.

Evidence directory:
`goal623-responses-carrier-qa-20261204-075557/`, especially `run.safe.json`,
`webui/saved-chat-receipt.safe.json`, `gateway/provider-requests.json` (five
requests), `gateway/native-logging.jsonl` and captured native stdout/stderr.
Managed RunId `c3de18e2f4ba483f97987d2bf422f96b` ended exit 0,
`reason=exited cleanup=confirmed`. The fixture records actual native main
`72b5a4e8…`, middleware `9fc3dcd8…`, router `7b6278d4…` and filter
`3212dece…`. Mounted guardrail remains CRLF SHA `76210206…`; its Git LF
normalization remains `7f44728b…`. They are not claimed byte-identical.

The unchanged supervisor limits were combined 2 GiB/CPU 2, 128 PIDs per
container, internal network/no ports, readonly source, gateway TTL 430 seconds
and WebUI TTL 300 seconds. WebUI auto-removed, gateway stopped and the exact
network was removed. The final owned-container/network query returned code 0
with empty stdout/stderr, including the stopped inspection container. The
image and archived evidence are retained intentionally for the next owner.
Service received the exact manifest/config mapping, source `c740…`, supervisor
parameters and released slot only after this terminal cleanup. Its Service/API
qualification is separate from these personal saved-chat results. Production
and feature remain OFF; detector quality remains 221/226 FAIL.
