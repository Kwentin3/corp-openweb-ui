# Provider response barrier, OpenWebUI 0.12.2

Issue [#630](https://github.com/Kwentin3/corp-openweb-ui/issues/630), isolated
implementation authorized on 2026-12-03. This candidate is not installed on the
working portal. The existing four production overlays remain the production
baseline. The anonymizer and its new response barrier are disabled by default.
Full GOAL #623 acceptance remains open.

On 2026-12-04 the owner separately approved implementing and qualifying the
nonstream Responses carrier projection in isolation. `apply_response.py` now owns
both `open_webui/utils/middleware.py` and `open_webui/routers/openai.py` in this
same package. Middleware remains exactly `9fc3dcd8…`; the router's only new change
is the approved two-line `provider_specific_fields` projection, `0039f04d…` to
`7b6278d4…`. Public diffs are `middleware.patch` and `router.patch`.

The installer validates both native baselines/candidates before writing either,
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

## Boundary contract

The native filter dispatcher remains the owner of module loading, admin Valves,
priority and signature injection. A callable `provider_response` opts in. An
optional `provider_response_enabled(body, ...)` runs through that dispatcher once
per response/round, with the actual request body and the same native injected
context. It must return exactly `True` or `False`; an exception or another type
terminates the response. Without this predicate a handler opts in unconditionally.
No shared handler methods are added, removed or changed at request time.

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

A barrier rejection closes the current native iterator. Rejected tool and legacy
interpreter continuations also run that continuation's native response background
once, preserving the terminal rejection if cleanup itself raises. This addresses
an observed isolated-runtime gap: the native first-round finally handled only the
initial response background. Ordinary continuation success/OFF behavior retains
its existing path; no global background or cancellation policy is added.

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
