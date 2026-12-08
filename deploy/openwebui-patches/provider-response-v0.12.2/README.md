# Provider response barrier, OpenWebUI 0.12.2

Issue [#630](https://github.com/Kwentin3/corp-openweb-ui/issues/630), isolated
implementation authorized on 2026-12-03. This candidate is not installed on the
working portal. The existing four production overlays remain the production
baseline. The anonymizer and its new response barrier are disabled by default.
Full GOAL #623 acceptance remains open.

The 2026-12-07 refinement stays in this existing package. It now changes all
three package-owned core files: middleware `2fde282e`, main `551ddf47`, router
`3f9b13e3`. Router retains the two-line carrier projection and attaches the native
`cleanup_response` BackgroundTask to its chat StreamingResponse. A lazy unstarted
iterator cannot run its own finally; the callback closes that raw response without
closing the shared session. Middleware consumes/clears the same callback once on
admission failure; fallback stream finally and ASGI share that existing owner.
No provider read moves before selection, and no second closer/session is added.
This refines the existing patch; release image and browser acceptance remain
unqualified.

On 2026-12-04 the owner separately approved implementing and qualifying the
nonstream Responses carrier projection in isolation. `apply_response.py` now owns
both `open_webui/utils/middleware.py` and `open_webui/routers/openai.py` in this
same package. At that stage middleware remained `9fc3dcd8…`; the router's change
was the approved two-line `provider_specific_fields` projection, `0039f04d…` to
`7b6278d4…`. Public diffs are `middleware.patch` and `router.patch`.

The installer validates all three native baselines/candidates before writing any,
checks exact seams and final pins, rejects drift and accepts its own results
without another modification. `manifest.json.files` carries the separate pins
and retirement conditions; legacy top-level pins continue to describe middleware.
`verify_installer.py` exercises baseline/dry-run/idempotence/either-file drift
against actual pinned native files and executes the actual converter before/after
on representative text/tool/usage with present and absent extension fields.
The ordinary image owner is
`deploy/openwebui-upgrade-0122/runtime.Dockerfile`; its existing context packager
and mandatory `active-ci` component selection include this bundle and its affected
installer check. No second installer, builder or package is introduced.
The existing context packager ships the package's Python/JSON files; public
`.patch` diffs remain source review artifacts. Main's actual replacement code is
in the deployed `apply_response.py`. The committed-export test checks those
runtime bytes and the source main diff's binding to the shipped manifest.

The router projection performs no receipt parsing or provider-status decision.
The existing gateway post hook rejects nonstream Responses non-completed/error/
refusal terminals before original restoration and receipt signing. The response
filter remains the receipt verification/persistence/removal owner. The previous
`0039` carrier failure is established. The standard isolated export and five
affected native calls passed on middleware `9fc…` plus router `7b…`: completed
text/tool-call protocol after SQL commit; storage failure/incomplete/refusal
before release. The imported manifest `a621…` refers to CI config `22da…`, and
all nine actual module pins match. See the
[native report and limits](../../../docs/reports/2026-12-04/GOAL623_RESPONSES_TERMINAL_FOLLOWUP.md).
This is not production installation or full GOAL acceptance.

The first ephemeral native qualification on exact baseline39 applied the prior
three candidates and passed all nine installer groups plus 30 native checks,
including real SQLite checkpoint/next-turn history and same-background-once.
Its overall result FAILED at early API selection: the raw upstream connection
remained acquired before the lazy iterator began. The callback refinement above
addresses that observed cause. Its targeted native rerun passed on 2026-12-07:
installer nine groups, 42 native checks (two setup and 40 suffix checks), and all
14 completion units with the actual patched middleware supplied; none skipped.
The existing
transport fixture now evaluates the actual native router constructor rather than
constructing a response with the prior missing callback. The `raw.closed`, shared
session reuse and rejection-before-yield assertions remain.

The passing phases were `transport,scope,legacy_refusal` plus the existing
completion suite. API and portal raw responses closed, their callbacks ran once,
and the shared session remained usable. Installer upgrade/drift/idempotence was
rerun because its router candidate changed. The earlier history/checkpoint checks
were retained rather than rerun or added to the suffix count.

Runtime source commit is `6a9dc9f2ec882597e1e5f15594b07d8704591478`; managed run
`95d4fa45b90f4c2fa1f2c6ff8ba1c622` exited zero, exact owned container absence was
confirmed and SSH closed. The applied-pin artifact SHA256 is
`b217a1c82148c0ca8ca9d6b9b42fcdb26c8249d978eaa2289d6ae3e188fed9f8`;
native report `f482271eba9e1e56e75ed3eeaccd9a6e8f8daec3f05518afc5eb6009d81deaf0`;
run receipt `deaca8a1848dff1b15075bc33c04f4f5c452291eba396271b7aeda9dd074f66d`.
These ephemeral source/application checks do not establish a built release
artifact or full current UI acceptance. Production and host DB were untouched;
the mandatory product remainders below remain open.

## Boundary contract

The native filter dispatcher remains the owner of module loading, admin Valves,
priority and signature injection. A callable `provider_response` opts in. An
optional `provider_response_enabled(body, ...)` runs through that dispatcher once
per response/round, with the actual request body and the same native injected
context. It must return exactly `True` or `False`; an exception or another type
terminates the response. Without this predicate a handler opts in unconditionally.
No shared handler methods are added, removed or changed at request time.

The selector injects `__provider_response_streaming__` from the actual
`StreamingResponse`, after assembling private parameters. Request `stream` is
not its authority. A selected callable predicate now requires
`provider_response_complete` and a private native completion capability for a
stream: `server-tools-v1` for the server tool loop or `client-tools-v1` for the
generic HTTP stream. A generic Filter without that predicate keeps optional completion.
Cost requires an actual bool; missing mode refuses protected ON for stream and
nonstream, while known False preserves the nonstream contract. This changes the
predicate opt-in contract; other predicate Filters must upgrade. No Filter-ID
registry, new user Valve, core import of Cost or attestation framework is added.

The generic stream still admits each native object before output. Its new
`client-tools-v1` owner calls the same completion Filter after reading EOF,
before releasing the original `[DONE]` frame. It never executes returned tools,
so `__provider_response_pending_effects__` is False on this branch. The request,
native response objects, IDs, usage and native error bodies are not rewritten;
an admitted finish object may precede EOF, but `[DONE]` is not released as a
successful transport terminator until completion succeeds. Data after `[DONE]`
refuses. Error, truncated EOF and disconnect retain native iterator/background
cleanup; disconnect does not manufacture completion or a terminal. The wrapper
retains at most the existing `[DONE]` string, not a response/tail buffer.
The unchanged native error handler emits an error frame followed by `[DONE]`;
this terminates the failed transport and is not a successful completion. The
contract forbids an empty successful EOF/`[DONE]` without completion, not the
native error terminator.

The `4e5586d7` middleware candidate addresses actual ordinary-JWT CC stream
refusal `anonymizer_response_completion_unavailable` (run `bd609e`). That run's
CC JSON positive and two unrun Responses cases remain unchanged evidence.
The earlier `2fde282e` package results do not qualify this candidate.
The source candidate passed the existing installer/native-AST verification
(11 groups, including generic success/truncation/error/late-data/disconnect/OFF)
and five selected completion units. Separately, native run `52821e` on exact
`760609a0` gateway / stock `a6212d0e` plus the owned source overlay passed
57 checks for ordinary password-JWT HTTP: CC and Responses, each JSON/SSE,
with full context, signed ephemeral operations, restored text/tool arguments,
native IDs/usage/terminals and no Chat writes or native tool execution.
The two frontdoor stream inputs request standard `include_usage`; the native
Responses converter omits this CC-only field and returns native response usage.
The preceding default-no-opt-in usage assertion failure `045339` is retained.
These fixed external model/detector/billing leaves prove neither paid-model
behavior nor production deployment, API keys or direct `/openai/responses`.

The main tool loop flushes admitted deltas and harvests its existing queue before
one EOF completion call. EOF-only reasoning/function completed mutations/emits
follow that assertion. Tools require a current-producer signed successful native
terminal and committed receipt; a placeholder/arguments.done/DONE does not grant
effects. Explicit native length/content-filter/incomplete/refusal with no pending
effects can finalize admitted output without an invented502. Legacy CI, fallback
and multi-choice support remain mandatory, unqualified product routes.

`response_terminal` is a finite new signed receipt field, not a new phase/store.
Both existing gateway callback owners force it onto a successful native terminal
despite an unchanged receipt snapshot. Signature, current producer and incoming
native projection are checked before merge/persistence. A historical terminal
carried through execution/SQL receipts is data, not another native frame or a
new producer's admission. Refusal is sticky across CC deltas/full messages;
real native end rejects later data before receipt acceptance. The only initial
tail exception is the documented strict numeric CC usage shape; unknown
annotations/vendor/timing fields have no blanket empty-choices exemption.

Selection precedes strict representation checks and tool checkpoints. A selected
handler receives each decoded provider dictionary before native stream filters,
output reduction, emission, saving or tool dispatch. It must return a dictionary.
Errors pass through this phase too; generic core owns no privacy or error-shape
allowlist. `__body__` is the actual current round, including continuation request
filters. Optional `__response_status__` is the enclosing native status.

Selected streaming routes accept only the existing native SSE line seam. They
reject NDJSON, raw/combined frames, malformed JSON and non-dictionary payloads.
This overlay adds no SSE parser. Without a selected barrier native representation
handling and checkpoint behavior remain unchanged. Non-streaming JSONResponse
objects retain their status, duplicate raw headers, background and identity; body
and content-length change only when accepted JSON changes.

Completed automatic tool output and legacy interpreter results checkpoint through
the existing Chats merge/SQL transaction, with `done=False`, before a further
provider request. A native `None` return stops continuation. Protected server tool
execution without saved-chat context stops before execution. Direct commands
returned to an API caller use a different native path and are not classified as
server tool execution by this guard. Tool effects and the following checkpoint
remain non-atomic: a failed write can follow an external effect. There is no
automatic retry, rollback or exactly-once promise.

The earlier package made a barrier rejection close the current native iterator. Rejected tool and legacy
interpreter continuations also run that continuation's native response background
once, preserving the terminal rejection if cleanup itself raises. This addresses
an observed isolated-runtime gap: the native first-round finally handled only the
initial response background. The addressed refinement below completes cleanup
within that same owner; it adds no global background or cancellation policy.

The current refinement keeps the same native response reference on each streaming
continuation, consumes/clears each background before awaiting it, and leaves only
pending cleanup to the common finally. Initial cleanup timing stays before tools;
continuation success/denial and cancellation now own the current response rather
than an obsolete first-round reference. Normal cleanup errors propagate; denial
cleanup preserves the original rejection. There is no lifecycle registry/retry.

The existing cancelled-state owner is reused for admitted partial output/error,
SQL first, then fallible UI emit. Main passes a server-private per-call marker
from its actual fan-out owner; only saved asynchronous event routes handle a
security refusal by normal return, avoiding a second main error write/event.
Internal, automation and direct/API routes retain explicit errors and remain
recovery gaps. A quiet None save on the selected barrier path sends existing
`chat:completion` output + object-error through update_db=False, without a retry,
success finalization, outlet or helper clear. UI done means error processing
finished; it does not assert SQL persistence or absence of other client writes.
Normal-save OFF behavior remains unchanged. Stop keeps its native cancellation
shape/re-raise while the reused partial owner saves before emitting.

No refusal-to-text reducer, reason mapping, extra notice protocol or task-retention
subsystem is introduced. Native task cleanup can delete an unsaved stream copy;
local retention has no proven bound and Redis expiry is best-effort. SQL-success
preserves admitted output/committed A, while storage failure recovery remains an
explicit unmet requirement. Buffered non-success/refusal still fails earlier in
the gateway and its ordinary display/usefulness is not solved by this EOF gate.

## Existing budget/anonymizer adapter

`cost_filter.py` retains its global budget role. Its separate admin-only
`anonymizer_response_barrier` Valve defaults to `False` and does not reuse
`anonymizer_operations` as an enable switch. The request hook records the native
route and current signed round on `request.state`. The response predicate checks
that private decision, the same metadata/scope objects, signed token and current
producer. A missing binding on an enabled protected route raises, never skips.
Neither client metadata, user display Valves, model names nor API keys provide
an exemption.

The adapter consumes `provider_specific_fields.corporate_anonymizer_receipt` in
`provider_response`, verifies and persists it through the existing owner, and
checks SQL-backed readback before removing the carrier or releasing output.
Subsequent objects may use that accepted receipt only within the same producer
round; request signing binds a fresh producer for every continuation. The old
stream-stage receipt ingestion is removed. A small conservative set of
output-free native errors can pass without a receipt. An error together with
output must satisfy ordinary receipt admission.

Native Arena streams prefix a public, selection-only `selected_model_id` event
before reading provider content. The budget adapter accepts that exact event
only for the server-cached Arena and selected model, current signed round, actor,
chat and answer. It neither accepts a receipt nor releases following content;
provider content still requires the ordinary verified and persisted receipt.

The saved-chat path also serves authenticated 1C calls carrying their real chat
and answer IDs. Enabled unsaved managed API calls currently fail explicitly in
the request hook before provider dispatch: their existing signer deliberately
does not issue saved-history receipts. API protection/attestation is a remaining
product requirement; this candidate does not invent chat IDs or exempt API calls.
Managed auxiliary routes and other OpenAI-compatible connections without a
qualified adapter likewise fail before dispatch while enabled. OFF retains the
native other-connection skip. Outer Pipe/non-OpenAI composition remains native;
its actual inner LLM calls need their own qualification in the remaining GOAL.

## Qualification and retirement

Refinement source checks: the existing installer passed exact three-file baseline,
previous-package upgrade, dry run/idempotence, atomic drift rejection and actual
converter behavior. Its actual native AST seam units passed EOF/OPEN queue order,
partial catch composed with main finalizer, quiet None feedback, ON-only normal
save guard, optional Filter compatibility and current A/B cleanup success/denial/
cancel/error. Thirteen extension contract units passed actual receipt HMAC,
incoming projection-before-store, merged history/new-producer rejection, actual
mode, native end/usage guard, full/stream refusal and forced terminal snapshot.
These are local offline units with explicit external-boundary doubles; they do
not establish live SQL, Socket, gateway transport, NN or browser acceptance.

The embedded native fixture now supplies real native terminal frames with signed
terminal receipts for its positive tool/history cases. Default legacy qualification
is explicit protected refusal; the prior execution/checkpoint method remains
available as historical evidence, not a first-slice legacy support claim. The
native image/app cases below are prior results and must not be relabelled as
qualification of the new candidate.

Isolated qualification on 2026-12-03 passed:

- The earlier `420ff78b...` middleware candidate passed 19 API scope/format/response
  identity checks (plus two setup checks). Those unchanged paths were retained.
- Final `9fc3dcd8...` middleware in locally retained image
  `sha256:6dc14aa93b9438195352ccd78b90391f45c540a319539f599abdf7fd16d602ab`
  passed 49 affected/remaining behavior checks (plus two setup checks). They
  exercised native automatic and legacy interpreter checkpoints, missing versus
  valid fresh round-2 receipts, SQL history and normal next-turn reconstruction,
  checkpoint `None`, pre-effect unsaved-tool refusal, continuation backgrounds,
  actual aiohttp/native transport closure and shared-session reuse.
- Four native-image component cases passed for the production budget adapter's
  admin flag, round binding, saved-chat API identity and unsupported connection/API
  refusal. Six component admission cases, two existing packager cases, and the
  installer's exact-baseline/idempotence/drift checks also passed.
- A separate fresh-database `--phases nonstream` run on the same final image
  passed nine behavior checks (plus two setup checks). It entered the actual
  native main/Chats receipt transaction, injected a storage exception before
  commit, and proved terminal failure, SQL rollback/error persistence, no
  rejected text/tool-call emission or saving, and no tool/success side effects.

These are separate evidence sets, not a count of end-to-end product scenarios.
The native runtime used a synthetic Filter for request signing/selection and the
production receipt/SQL owners. The four budget-adapter component cases do not
establish its complete authenticated gateway route. Native main/Chats and a fresh
SQLite connection establish SQL reload and next-provider context; no browser
reload or authenticated HTTP history GET was performed. The harmless tool wrote
a real fixture-owned file and its bytes/hash were read back after exit; it is not
an Office/Files API download qualification. Actual gateway error envelopes and
the full error catalog require further actual-route qualification.

The pinned native `routers/openai.py` (`0039f04d...`) returns parsed dictionaries
for non-stream CC/converted Responses and the native Responses endpoint. Its
`finally: if not streaming: await cleanup_response(r)` closes provider HTTP before
the response barrier. Its HTTP-error JSONResponse objects have no background
callback. Therefore deferred JSONResponse resource cleanup is not applicable to
those specific native non-stream routes. This is not a universal guarantee for
plugin-created JSONResponse objects; a rejecting plugin response that carries a
resource background still requires its own qualified cleanup contract.

`verify_runtime.py` is a fixed synthetic native-runtime qualification. It must run
with an empty isolated SQLite database, synthetic users and provider IO, bounded
native Docker resources and an external TTL. It must not mount production data
or credentials. Exact source/image identity and retained private execution
evidence distinguish this qualification from production/browser acceptance.
The `nonstream` phase runs separately on its fresh database; use
`python verify_runtime.py --output /evidence --phases nonstream` in the same
bounded isolated image setup.

Required observations include OFF/scope behavior, the actual native automatic
tool loop, successful receipt and tool-output checkpoints, round-2 rejection,
native SQL reload and the next provider-bound history, plus error/representation
and transport cleanup cases. Static/fixture success is not ordinary-user browser
acceptance, all-catalog coverage or full GOAL #623 readiness. Detector quality,
real gateway carrier survival, unsaved API attestation, auxiliary/Research/Office
routes, recovery and production rollout remain separate obligations.

Retire the overlay when a pinned upstream native seam provides equivalent
selection, pre-output dispatch, terminal failure propagation and durable accepted
tool progress. Repeat the same affected native route and SQL/history acceptance
on stock upstream before removing it; an identically named hook is insufficient.
Independently retire the router projection when pinned upstream preserves the
same native extension through main nonstream Responses conversion and the
affected real carrier/storage/terminal qualification passes without it. Removing
one part requires its own evidence and does not imply retiring the other part.
