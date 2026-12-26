# GOAL623: saved-chat checkpoint recovery

Primary saved-personal recovery passed on source `23ecdbf53ca4ced5373f8f5ee359dedf2b4018b4`
(product `4ed2659570a24180637cc21a8199203eab0b0460`). Focused OFF completion also
passed on fixture `f4fa50f2b837474b606ad2862311310be2322ba7`, source
`d4e3f4933889c6bdbe3e441b492a4d2ab7a7d195`, with the same product. The recovery
milestone was published as `e516fb3e9b7a59c51a561c36023e85a258b52bda`.
Native internal-child workflow acceptance and required CI remain separate steps.
Production and the feature remain OFF; this report does not close GOAL623.

## Delivered contract

`Session/CorporateAnonymizer` remains the mapping/raw-replay owner. Standard
Fernet encryption uses a domain-separated existing gateway-only mapping secret.
The existing receipt binds producer, actor/root and checkpoint digest; the native
`Chats.edit_message_output` transaction commits receipt and opaque checkpoint
together before protected output. The portal receives no plaintext mapping DTO.
Internal bulk is removed before provider/Logging; both response carriers are
consumed before the selected native consumer. JWT/receipt limits remain 64 KiB;
mapping plus raw replay share 4 MiB, with a separate explicit 6 MiB wire bound.

Native session fan-out copies metadata. The existing cost signer now binds its
already verified root capsule after the primary/internal branch. Primary copies
retain their current assistant binding; native internal copies require the
server internal flag and keep the verified parent's root. Three affected scope
components passed, including actor/root/request rejection. Actual child workflow
qualification is still pending; the community `task=sub_agent` loop is not covered.

## Actual native acceptance

The existing fixture invoked the real WebUI handler in process with a native
Request, user and SQLite `Chats`. Gateway/auth/guardrail/codec traffic, Responses
conversion and the production response Function were real. Detector, provider
and financial-row leaves were fixed; no paid inference occurred. This phase did
not exercise the Portal HTTP frontdoor, browser or financial workflow.

Run `goal623-recovery-qa-20261204-115709` completed with WebUI exit 0:
13 cases, exactly 8 fixed provider calls and 5 pre-provider rejections. Its 155
assertions include repeated chunk observations; they are not 155 independent
cases. Thirty-three reads through an independent SQLite connection observed
committed checkpoint/receipt before native output.

| Cases | Provider calls | Observed result |
| --- | ---: | --- |
| Reasoning and nonstream tool seeds | 2 | Signed protected-input opaque origin; atomic checkpoint/receipt before output; real `|datv` rendering creates the intended ambiguous displayed form. |
| Restart, TTL and capacity eviction | 3 | Fresh Session in each case; four inventory entries and one opaque proof restored before provider. Truncated prepared history omits the original seed prompt; a missed known company is still masked. |
| Evicting saved chat | 1 | Actual other chat causes the configured native one-entry cache eviction. |
| Changed arguments, tampered checkpoint, foreign root, foreign actor, unknown opaque origin | 0 | Five terminal native errors; no completed output or original release. |
| Checkpoint storage failure | 1 | Actual native transaction failure before commit; no text, tool arguments, receipt or checkpoint released. |
| OFF control | 1 | No new checkpoint carrier/digest or persistence requirement. Its observer-interfered completion is retained; separate focused re-attestation below passed. |

The replacement gateway retained container PID 7 but its kernel process start
ticks changed from `335915872` to `335923708`. Native stop/wait returned 0/143,
the old exact name was absent, and replacement start returned 0. TTL and idle
capacity eviction were observed separately, not inferred from a missing map.

All three recovery payloads retained native input roles/types:
`reasoning`, `function_call`, `function_call_output`, `message(role=user)`.
The prior raw tool argument string was **108 UTF-8 bytes**, SHA-256
`95c1419c8370d133cd42f01c92c5fe0db03d027b181650fc55510f8dab06a7eb`,
and was byte-identical in all three provider requests. The restored display
arguments differed, so this proves source-bound replay rather than inverse
guessing. The authoritative source is the encrypted checkpoint on the ACL-owned
assistant row: the native nonstream saved output has no function-call slot.
No automatic native nonstream Tool execution is claimed.

New safe-origin encrypted reasoning was stored in actual `assistant.output`
and reused verbatim after RAM loss, TTL and eviction. Its receipt binds the
protected-input digest, producer, model/API and typed opaque hash. Unknown used
legacy state has an explicit `anonymizer_history_opaque_origin` error while
history remains retained. The proof does not decrypt provider reasoning or
qualify the distinct nonstream opaque-result representation gap.

## OFF observation boundary

The original OFF request was nonstream with a native saved session. Its task
returned a `chat.completion` dictionary, assistant text and `finish_reason=stop`;
the older receipt carrier remained and the new encrypted carrier was absent.
`saved.done=false` was caused by the fixture's unconditional SQL-checkpoint
assertion inside its patched socket emitter. Native nonstream handling caught
that observer exception before its final SQL update. This is retained as a valid
wire observation, not completed-chat acceptance or a product regression.

Fixture-only `f4fa50f2b837474b606ad2862311310be2322ba7` binds the observer to the
actual native `provider_response_enabled` decision and its request/chat/answer.
An OFF-owner component confirmed the completion event is forwarded without a
checkpoint SQL assertion. The existing `recovery_off` target selects only this
case. Run `goal623-recovery-off-20261204-122024` passed with exactly one additional
fixed provider call and nine assertions. The actual native selector returned
false; the same saved nonstream session completed with `saved.done=true` and a
message output. Stored metadata contained only `task_id`, while the returned
`chat.completion` dictionary had `finish_reason=stop` and only the older receipt
carrier. No new checkpoint/digest appeared in wire or storage. Protected cases
were not repeated or invalidated by this fixture-only correction.

## Artifact and source identity

The first integration CI run `47340199415` exposed a service-task regression:
`native_history_context` added an empty `litellm_metadata` to the prepared body
even with checkpoints disabled. The existing `ServicePipe` immutable-context
guard correctly rejected it as `stale_context`. Fix source
`28cffae1b9decec47b1ed5a3479787576f167bd5` confines carrier mutation to the enabled
checkpoint branch; the guard and existing service test are unchanged. The exact
positive case reproduced the failure before the fix; all 31 existing ServicePipe
tests then passed. The existing enabled history/transaction case also passed
with untrusted caller state replaced by the ACL-owned packet while unrelated
metadata was preserved. Enabled recovery logic and the primary native inputs
were unchanged, so the accepted 13-case run was not repeated. CI on the fixed
integration remains required; the original failure is retained.

| Artifact | Exact identity |
| --- | --- |
| Gateway export | Run `47323450452`, artifact `15836796611`, source `c01dab4feceb0ae20db628e2df2eb4b67487f550` |
| Export ZIP | 457,785,369 bytes; SHA-256 `6f8701e2e8403497363e72cc958f572ce4a2edec02b38e4f108d5ea96fa145e3` |
| Imported gateway manifest | `sha256:760609a082b2760a9af9b82b8f1efb950ffd528862155bdb937235886f7243a1` |
| Gateway config/exported image ID | `sha256:93283c54a537909aefb26727c20efcca9e11faf2ba882cc44dc58dda1a46dc26` |
| WebUI manifest | `sha256:a6212d0eebb91af02e4c6cd3a12d1fb1ba3a77faa0c499ab6167f60078515a2c` |
| WebUI config | `sha256:22da5524a02f87774fa1694ef4b5f15b44b2a1e7192b571a1bbc39639701bf25` |

The existing CI runtime Dockerfile supplies the already pinned morphology
dependencies. The bare `551f…` floor's missing `pymorphy3` failure is retained;
no runtime dependency installation or replacement morphology was used. The
native acceptance observed cryptography 50.0.0/Fernet and a distinct mapping key,
and exercised real morphology. The native OCI descriptor bytes were hashed and
bound to the exported config ID before QA. Retained WebUI core/overlay pins were
not re-qualified or changed; middleware remains `9fc3dcd8…`, router `7b6278d4…`.

The actual mounted source hashes are in `run.safe.json`. Relevant examples are
`anonymizer_context.py=686e093a…`, `guardrail.py=474f342d…`,
`anonymizer_native.py=e6471bcd…`, `cost_filter.py=66058714…`,
`litellm_auth.py=04993cff…`, `provenance.py=7e7d3179…`.
Git LF and Windows CRLF normalization must be distinguished; no byte-equality
claim is made between those representations.

## Evidence and cleanup

Private evidence in the main workspace:

- `local/goal623-stage1/response-barrier-isolated/goal623-recovery-qa-20261204-115709/run.safe.json`
- Same directory: `webui/saved-chat-receipt.safe.json`, `gateway/provider-requests.json`, native logging and stdout/stderr.
- Focused OFF: `local/goal623-stage1/response-barrier-isolated/goal623-recovery-off-20261204-122024/` with its `run.safe.json` and `webui/saved-chat-receipt.safe.json`.
- `local/goal623-stage1/response-barrier-isolated/export-47323450452/`: checksums, base receipt, transfer/import receipts and executed sources.
- Retained prior FAILs: `105755` native copied-metadata guard, `110841` bare-image morphology dependency, `112957` process-exit/removal observer; the last also retains native lifecycle events and subsequent exact cleanup.

The native run used an internal bridge, no ports or production volumes, read-only
source, combined 2 GiB/CPU 2 and PID limit 128 per container. Gateway TTL was 430 s
(replacement received the remaining 350 s), WebUI 300 s, local owner 560 s.
Managed run `2200c9bc469c424da1f112e6ad1f7819` and native WebUI exited 0.
Exact final `remaining` returned code 0 with empty output: gateway stop and network
removal returned 0; WebUI had already been removed by `--rm`. Images/evidence are
intentionally retained. No production image, configuration or activation changed.
Focused OFF managed run `157ef6f2bc584c7ca9a6269343c30715` and native WebUI also
exited 0, with the same empty final remaining and successful gateway/network
cleanup. Neither run started another child/Research workflow automatically.
