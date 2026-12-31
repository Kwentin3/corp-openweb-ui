# GOAL #623 — native gateway candidate

This source is not production acceptance. The runtime remains LiteLLM 1.105.1:
native `CustomGuardrail`, `default_on`, pre/post hooks, `apply_guardrail`
extract/writeback, and the native iterator. No additional gateway, provider,
SSE serializer or persistent PII map is introduced. Protected server-side effects
also require the separately authorized existing
[`provider-response-v0.12.2`](../openwebui-patches/provider-response-v0.12.2/README.md)
package; gateway acceptance alone does not qualify that OpenWebUI boundary.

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
Known exact values use native `ad_hoc_recognizers` with `supported_entity`,
`supported_language: "ru"` and `deny_list`. Decoded tool JSON leaves are grouped
by their immediate key and sent with standard `context: [key]`. This requires
the detector's context addition; an older endpoint rejects rather than silently
dropping that field. No metadata flag grants a classification exemption.
The structural projection also supplies `source_kind: "json_key"` for isolated
dictionary keys, preserving it in grouping and DetectorClient batches. Ordinary
text retains the default `text` origin. The matching SM detector uses native
NoOpNlpEngine artifacts for keys while keeping its same real recognizer Registry;
keys remain checked and cannot be rewritten. A user JSON field called
`source_kind` cannot set this origin. Gateway and detector source must be released
together because an older endpoint rejects the new field. The qualified scope
and remaining fresh/API/role acceptance are recorded in the
[native SM candidate report](../../docs/reports/2026-12-05/GOAL623_SM_NATIVE_QUALITY_CANDIDATE.md).
The detector marks recognized telephone numbers, email addresses and formally
identified accounts as sensitive for every owner. For text values the gateway
requests `public_occurrences: true` on the same `/analyze` request. The
`PUBLIC_AMOUNT` range exempts a matching known account only within an
explicitly labelled amount. Other occurrences of the account stay protected.
Select the matching detector and gateway before reopening the protected route.

Batches are bounded to 256 texts/known strings, 100,000 combined text, known-value
and context codepoints, and 512 KiB JSON. Partial
batches, truncation, malformed offsets and detector failure are rejected.
The client splits batches between complete text items. A single item that cannot
fit with its context and matching known values raises `DetectorInputLimitError`;
the guardrail reports an oversized fragment rather than a service outage and
still stops the provider request. The exception carries counts, never source
values. Transport failures retain the service-unavailable refusal.

Tool syntax is classified by its native owner, not by a list of NER exceptions.
JSON Schema meta-schemas and subresources identify keyword positions and valid
`schema.type` tokens; the same bytes in a user property/default/example remain
data. The existing OpenWebUI issuer can add optional `schema_roles` to the signed
context for the ACL-resolved native builtin and administrator-configured Tool
Server schemas. The issuer binds the actual advertised schema to that registry.
Trusted schema text and enum/const protocol literals remain unchanged; runtime
arguments, additional fields and results still receive normal protection. Native
tool permissions and operation-specific restoration checks continue to apply.
The Office adapter passes native batch dictionaries to OfficeCLI for verb
validation; it does not mirror the CLI dispatcher as a manual verb enum. Typed
Word find/replace and cached-text replacement fields describe their existing
semantic operations. The cached form declares raw-set, /document and replace as
control constants; xpath and xml remain protected document data. The existing
Office API validates actual cached nodes before/after the CLI and returns
cached_text_only. WebUI uses that native result with the verified source
snapshot and native File owner/stage; caller flags cannot classify a file.
There is no second XPath/XML validator in WebUI or the proxy.

Current Office selection uses paired calls/results of the resolved native Office
operations; generic PDF, Knowledge and other Tool file IDs do not select a draft.
An issued final result's existing signed `office_response` descriptor binds its
complete ApplyResponse to the exact masked `source_file_id`/SHA. The following
edit can therefore use that native source without searching for an older draft.
The source is rechecked through Files for actor/chat/stage/signature and current
bytes; a modified/missing result binding stops selection. A 7R edit produces new
masked bytes before its own local finalization. Old final results without this
proof receive no automatic source fallback. Final originals remain local.

Native Search/Fetch results use the existing signed whole-result digest instead
of accumulating per-URL hashes. Exact saved call/result admission qualifies only
their structured link fields for on-demand URL restoration. All text/values are
still masked, and the existing Session owns reversible URL pairs. Old <=512 URL
hash receipts and v1/v2 checkpoints remain readable; size limits are unchanged.
An ordinary new native Tool uses the general resolved-schema path without an
anonymizer change. The local Office guide selector keeps its narrow compatibility
case because the installed catalog is not an enum in its public schema: only an
literal selector, with no marker/path/extra argument, passes to that local read
operation; its saved model replay and an unknown-selector error still receive
masking. Pinned OfficeCLI 1.0.152 exposes its catalog as Markdown and keeps the
name map private; neither CLI nor its MCP tools/list exposes a structured catalog
enum. A future supported catalog constraint should be projected by this existing
Office service into OpenAPI before removing the compatibility case. Release that
service schema and refresh the configured native OpenWebUI URL schema before
changing the consumer, and retain the matching service/adapter rollback pair.

The deployed artifact-workflow Skill is read through the native ACL/current
snapshot owner. Its existing signed descriptor locates and hashes the exact snapshot text
already present in the native instruction. The gateway reads those same bytes
without a second file mount, duplicate text payload, or frozen source pin.
Exactly one eligible system/developer/instructions occurrence can be excluded
from detection. User/tool copies, duplicate occurrences, dynamic wrappers,
profiles, metadata and history remain protected. Administrative updates require
no separate anonymizer release pin. An absent or mismatched snapshot receives
normal detection.

The actual configured `user_custom_auth` must expose its trusted
`anonymizer_context(native_auth)` and `anonymizer_tool_digest(schema)` accessors.
For saved personal response receipts it also exposes the existing
`anonymizer_receipt_signer` and `anonymizer_arguments_digest(arguments)` forwarding
to the neutral provenance codec. The guardrail takes marker inventory only from
its Session owner and protocol bindings only from finalized raw provider calls.
It adds `provider_specific_fields.corporate_anonymizer_receipt` to the served SDK
copy before output; the native serializer retains ownership of HTTP/SSE. Stream
updates precede complete tool arguments and are emitted only when the owned
inventory/protocol snapshot changes. The raw masked SDK/Logging object is not
given the carrier or restored text. Service/API scopes without actual message
identity do not acquire a saved-chat receipt.
The source candidate uses separate strict variants in the same receipt codec:
Service Pipe binds actor/chat/call/model/task; an unsaved API binds
actor/operation/call/model with no chat/message IDs. The API operation is issued
by the native authenticated request owner. Its adapter accepts the receipt only
in request state, strips the carrier before release and does not write Chats.
Neither variant grants a server executor. Unknown incoming opaque reasoning is
rejected for protected unsaved API calls without rewriting it; outgoing opaque
provider state remains intact. Four native Tasks and 13 API consumer scenarios
passed in the isolated fixed-leaf scope described below. Four additional native
TCP HTTP API-key cases passed with an isolated admin and explicit endpoint
policy; production policy and ordinary-user permissions remain unqualified.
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

## Source delivery and post-write rollback

Set `GOAL623_SOURCE_SHA` to the full commit recorded for the reviewed
[GOAL #654 candidate](https://github.com/Kwentin3/corp-openweb-ui/issues/654).
Use Git as the source artifact and a detached checkout under the existing
operator release directory. Confirm the printed HEAD matches the reviewed SHA.
The 21 December source `ad2c5aaf0d8fd7e1d744566eb935e18e6edb4202`, the
15 December source `2d56d7756932e6e4bbe0755c85b9ab22806f3ff1` and the
Research/Office reader floor `4c0fb7a1ae14460b4eb8f3622a63eec4acea96de`
are historical qualification references.

```sh
git worktree add --detach "$GOAL623_SOURCE_RELEASE" "${GOAL623_SOURCE_SHA:?Set the reviewed full commit SHA}"
git -C "$GOAL623_SOURCE_RELEASE" rev-parse HEAD
```

`GOAL623_SOURCE_RELEASE` is a new source-only destination under that existing
release directory. Keep secrets, database volumes and uploaded Files under their
current owners. The existing deployment environment selects
`ANONYMIZER_GATEWAY_MODULES_DIR=$GOAL623_SOURCE_RELEASE/deploy/litellm-anonymizer`
and `EMPLOYEE_BUDGET_MODULES_DIR=$GOAL623_SOURCE_RELEASE/deploy/openwebui-budgets`.

For the 0.14.0 WebUI candidate, use the existing
[native build profile](../openwebui-upgrade-0140/README.md) and its resulting
immutable image identity. The image packages the reviewed 0.14 core adaptations.
The shared budget/Guard modules use the ordinary Compose binds below. The
three `/qualification/...` codec aliases belong to the private HOME profile.
The following digests record the retained 0.12.2 qualification. Use the approved
image identities for the selected release.

| Owner | Immutable image |
| --- | --- |
| Gateway, LiteLLM 1.105.1 / Python 3.13 | `sha256:35771a21a0b584fc4f00cf4ca0da7c4960f841dba21a87c6261de838985e12cc` |
| WebUI, pinned 0.12.2 with the separately approved core overlays | `sha256:d875b83fcb28164a8c0216e974f5a6b250efdd6500bca48ea16951e9ff57562f` |
| Office API / OfficeCLI 1.0.152 | `sha256:2e83ce97da743aed3f18c0a8331a54c265d1a1ef5edd9f2d11e7d09eb9c112ba` |

Use the Compose overlays from the selected checkout and their existing
read-only binds from
[`openwebui.employee-budgets.compose.yml`](../../compose/openwebui.employee-budgets.compose.yml)
[`openwebui.anonymizer-runtime.compose.yml`](../../compose/openwebui.anonymizer-runtime.compose.yml),
and, for ON, [`openwebui.anonymizer.compose.yml`](../../compose/openwebui.anonymizer.compose.yml).
See [the switching runbook](../../docs/ops/UPDATE_ROLLBACK_RUNBOOK.md#переключение-защиты-на-стенде-662).

| Git source | Native mount target | Required agreement after new writes |
| --- | --- | --- |
| `deploy/litellm-anonymizer/guardrail.py` | Gateway `/app/corporate_anonymizer.py` | Whole-result URL qualification |
| `deploy/openwebui-budgets/anonymizer_native.py` | WebUI `/app/backend/employee_budget_anonymizer_native.py` | Native result admission, exact issued-final→masked-source selection and current Office worker's signed replay source |
| `deploy/openwebui-budgets/pricing_snapshot.py` | Gateway `/app/pricing_snapshot.py` | Buffered Responses accounting after Stop uses `OWUI_FINISH_BUFFERED_RESPONSES=1` from the shared anonymizer runtime overlay |
| `deploy/openwebui-budgets/provenance.py` | Gateway `/app/provenance.py` **and** WebUI `/app/backend/employee_budget_provenance.py` | One codec from the selected source release; both aliases accept `research_fetch` and CALL_AUDIENCE up to 512 KiB; other provenance audiences, receipts and opaque IDs remain 64 KiB |
| `deploy/litellm-anonymizer/anonymizer_context.py` | Gateway/Office `/app/anonymizer_context.py`, WebUI `/app/backend/anonymizer_context.py` | One shared grammar and compatible authenticated v2 reader from the selected source |

For an update or rollback of the saved-chat Skill picker, select the mounted
native module and the stored Employee Budget Cost Function from the same
reviewed source. While admission is paused, load the selected module in WebUI,
then update the existing `employee_budget_cost` Function through the native
Admin Functions interface with `deploy/openwebui-budgets/cost_filter.py`.
Preserve the Function ID, configuration and enabled state. Before resuming,
compare the loaded module and active Function source with the selected Git bytes.

Keep the matching reviewed callback/configuration. If
`deploy/openwebui-functions/officecli_auto_attach_filter.py` changed, import the
selected revision into the existing WebUI Function using the
[OfficeCLI operator instructions](../../docs/infra-ops/officecli-openapi-docx-release.md#владельцы-и-конфигурация).
The separately operated detector uses its
[systemd deployment instructions](../anonymizer/README.md), including the
candidate's pinned ruBERT requirements and model files. Coordinate detector and
gateway source selections for their shared `/analyze` contract.

For an authorized cutover, first resolve affected active native requests and
tool effects. Use persisted checkpoints for recovery. Quiesce the affected owners
through the existing reviewed Compose invocation, select both source directories, validate with
`docker compose ... config --quiet`, and recreate the Gateway and WebUI with
`up -d --no-build --no-deps --force-recreate`. Include the Office API when its image
or shared grammar mount changes. The 0.12.2
release uses `google-gateway-0122`, `openwebui-0122` and `officecli-0122`; use the
service names and Compose arguments for the selected target. A grammar-only
change can reuse the reviewed Office image and Tool Server schema. When
`officecli_openapi_proof/app.py` changes, pin the matching reviewed image in
`ANONYMIZER_OFFICE_IMAGE` for both the update and the rollback. Verify the image
ID and the packaged `app.py` SHA against the
[OfficeCLI release artifact](../../docs/infra-ops/officecli-openapi-docx-release.md).
Before reopening work, compare the resolved images, mounts and loaded sources
with the selected release.

For a planned stop, follow the [protected Gateway pause and resume runbook](../../docs/ops/UPDATE_ROLLBACK_RUNBOOK.md#защищённый-маршрут-через-gateway-и-detector).

### Rollback boundary after post-cutover writes

The 21 December offline witness produced a signed v1 receipt with a full
1627-link native Fetch result and **zero URL hashes**, plus issued Office 7 and
Office 7R results, five Files/bindings and a v2 checkpoint. The qualified and
7fec reader functions read the same post-write state through SQL and Files
fixtures. This evidence covers the historical component compatibility boundary.

| Reader selection | Observed result |
| --- | --- |
| All 7fec readers | Receipt signature and v2 checkpoint remain readable, but the native history reader supplies no trusted Fetch source. The sensitive late URL cannot be restored. The issued 7R final stops Office source selection instead of recovering the exact masked 7R source. |
| New native adapter with 7fec codec | The legacy validator rejects `trusted_inputs.kind=research_fetch`; continuation stops. |
| Qualified native scope with 7fec guardrail | The old consumer still requires a URL hash; the new whole-result qualification cannot restore the sensitive URL. |
| Qualified codec/guardrail with 7fec native projection | Preserved Session URL pairs alone do not grant Fetch permission; continuation still refuses the URL. |
| Matched 4c0 floor | The exact source-backed URL restores, and Office selects the masked 7R source and its current SHA rather than the earlier draft. Post-write chat metadata, checkpoint and all File bytes/bindings remain unchanged. |

Keep the matched three-file reader floor and compatible v2 grammar across all
listed mounts for the post-write state in this witness. A downgrade to 7fec
loses the Research and Office continuation described above. For the selected
candidate, verify recovery with its post-cutover writes and the current Office
worker's signed replay source before accepting a fallback. If the previous
selection cannot read that state, hold the affected protected work and preserve
its data until a compatible reader is available.

On 28 December, an isolated HOME rehearsal kept the same WebUI 0.14.0 image,
Detector, database and Files while switching the Gateway Guard and Office app
from `02ee6f22623d586fb0237a8a0ff2dfc8ec085b46` to
`67c77fcdb39263afbca2c08cf6314e7914c5ae12`. An ordinary user reopened the same
chat, downloaded both signed DOCX files with unchanged checksums and received
one new protected reply restored from an existing signed v2 checkpoint.
The rehearsal mounted the Office app source privately. Use the matching packaged
Office image for a release. `67c77fcd` can read the issued files but requires
at least one verified marker for new DOCX finalization, so keep marker-free
finalization paused on that fallback.

GOAL #654 original-text mode adds a signed `text_mode: original` receipt. The
`20b5c091` reader accepts both the older protected receipt and the new
original-text receipt. The `6c01d7e4` reader rejects the new receipt, including
after the original-text option is removed. To restore protection after those
writes, remove `model_info.allow_original_text_to` and apply the gateway config
with the matched, mode-aware Gateway and WebUI modules still in place. Existing
signed history and the budget database stay in use. Treat `20b5c091` as the
reader floor for chats that have used original-text mode.

Keep the current Chats database, Files storage, Office metadata, receipts,
checkpoints, ACLs, native credential/budget rows and spend/audit history, including
all post-cutover writes. Keep the same `ANONYMIZER_MAPPING_SECRET`,
`OWUI_BUDGET_GATEWAY_SECRET` and native WebUI authentication secret under their
existing protected owners. An old database/Files restore loses postwrites; key
replacement breaks authenticated mappings or bindings. Neither is a rollback
of source. Guardrail OFF or another raw provider route is not a privacy fallback.

Before release, record the verified TLS route from the actual Gateway and the
detector certificate renewal owner in the private operations record by
2027-02-16. The frontend administrator has confirmed the DNS/HTTPS entry and
owns its certificate renewal. Backend TLS verification and the detector leaf's
renewal owner remain unconfirmed. GOAL #654 also requires recovery on the
selected release, the full-turn SLA, `active-ci`, administrator handoff and
user acceptance.
Activation requires separate approval.

## Replacement and restoration

Nonstream Responses must be completed, have no native error and contain no
refusal part before originals are restored or a receipt is signed. Other outcomes
use the existing native HTTP503 branch with a fixed Russian message, without
partial text, receipt or Tool effects. The current candidate also requires a
valid signed terminal and clean EOF before OpenWebUI admits protected effects;
incomplete, refusal and late errors cannot reopen admission. The finite native
SDK usage-only footer is accepted without creating another terminal or write.
Current source and qualification limits are recorded in the
[workspace report](../../docs/reports/2026-12-06/GOAL623_WORKSPACE_REAL_RUNTIME.md).
The [older follow-up](../../docs/reports/2026-12-04/GOAL623_RESPONSES_TERMINAL_FOLLOWUP.md)
and converter baseline below retain their historical scope and failures.

Markers have the form `[[PER:A:ABCDEFGHIJKLM]]`: type, base-36 exact source
length and 64 HMAC proof bits scoped to verified actor/context and server key.
Collisions reject without overwriting. Exact known values become native detector
deny-list candidates in the same pass as new NER, including escaped JSON strings.
The standard JSON decoder also opens containers embedded in system/assistant
text, including serialized history/evidence and fenced JSON commands. Decoded
value slots use the same detector and restoration owner; standard JSON encoding
preserves quotes, backslashes and newlines. Surrounding prose/fences and unchanged
containers keep their bytes. Malformed fragments remain ordinary scanned text.
Objects with duplicate keys fail closed before decoding can discard a value.
Decoded JSON keys keep the existing protected detector slots: a key that needs
masking is rejected, without renaming machine/control keys. Sensitive dynamic
data keys therefore remain an explicit unsupported input representation.
An exact INN already known to the session stays masked even in an `order_id`
or `Код заказа` field. The detector still decides whether a previously unseen
number is sensitive. Ordinary codes, dates and amounts with no sensitive spans
keep their values and types. Numeric fields never exempt PERSON or ORG.
Field-free JSON scalars remain conservative. Overlap handling partitions observed
boundaries and never merges separate participants into a new identity.
Source marker lookalikes become one-pass literal markers, never permission to
read another value. Changed or unknown output markers fail closed.

Only PERSON accepts explicit `|nomn`, `|gent`, `|datv`, `|accs`, `|ablt`, `|loct`.
Dictionary morphology renders an already identified exact value; it does not
merge names or infer identity. Unknown/ambiguous forms require the exact source
marker. If two origins render the same text, inversion fails rather than
selecting an origin. Requisites restore exactly.

Numeric JSON occurrences use issued `|jint` or `|jfloat` suffixes on that same
base marker, for example `[[INN:A:ABCDEFGHIJKLM|jint]]`. The base proof and exact
canonical source spelling are unchanged; an integer occurrence and the same
string spelling share their base. Session keeps the issued variants in its
existing `values`/`kinds` maps. An unissued numeric suffix fails closed. Only an
actually emitted variant is registered; its unsuffixed base is issued only if
a string occurrence or legitimate plaintext known-value match needs it. Only an
entire decoded JSON **value** containing one issued numeric marker restores its
finite original `int`/`float` type. Plain text, interpolated strings and JSON
fragments restore text. Keys retain the existing rejection of marker-bearing
machine keys. Numeric recognition still receives `str(number)` and immediate
key context, with no new detector DTO field or classification heuristic.
Any actual sensitive span in a JSON number protects its entire canonical
scalar using the detector's actual entity kind; no partial marker or exposed
prefix/suffix digits are issued. Additional hidden ordinary digits count in
the unchanged quality/negative measurements. With no spans, the original
number and type remain unchanged. Plaintext known-value matching collapses
only numeric variants to their base; PERSON morphology ambiguity stays strict.

The complete JSON restoration applies to nonstream text, complete Responses
output snapshots and verified `client_return` arguments. The existing native
argument buffer assembles tool arguments before restoring and releasing them.
Assistant text deltas remain textual: concatenating them is **not** a typed
JSON roundtrip guarantee. There is no new stream parser or buffering owner.

Start acceptance with empty anonymizer state. The Session writes and reads
authenticated `v2:` checkpoints for text and numeric variants under the
same request scope. Chat history from existing OpenWebUI conversations
passes through the regular filter on its next outgoing request. Qualify
recovery of writes from the selected release before reopening the route
after rollback.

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

Office guide selection uses the existing signed operation scope. The native
resolver binds the registered internal server, the exact POST
/v1/officecli/skills/load operation and its advertised schema. In stateless
Responses without opaque content, one already open, non-marker model-supplied
skill value reaches the installed CLI unchanged. The checkpoint independently
retains its masked projection and the digest of the actual execution arguments.
Submitted markers are never decoded here; path and extra fields receive no
permission. Document contents, guide results and the next LLM input keep their
existing checks. No second catalog or instruction parser is introduced.
Live document acceptance after this source change remains outstanding. Once the installed author exposes guide names in the native OpenAPI enum, the existing public-schema path can replace this narrow operation case.

For a finalized DOCX with legacy FORMTEXT fields, the existing Office service
copies each native query result into its matching field default before
validation and upload. OfficeCLI 1.0.152 updates the displayed cache but has no
default setter; Word otherwise restores the old prompt on open or field update.
This narrow compatibility step preserves other package parts and refuses
ambiguous or non-body form fields. Remove it when the native setter supports
this operation and the Word open/update/save/reopen regression passes. Plain
DOCX files and non-finalizing operations do not need this step.

Verified `document_ocr` reuses the existing service exception. Image admission
requires signed exact hashes for user originals with notice or a masked Office
render. The original CC `image_url.url` and Responses `input_image.image_url`
slots are checked before translator normalization. Role labels and arbitrary
image/tool flags grant no exception. A finalized Office render has no automatic
user-original permission. For saved user images, the native file/image loader
owns file access and preparation. Only a successfully resolved `data:image/`
value may enter `user_original_sha256`; an unchanged File URL after denied or
failed loading grants neither original-image permission nor a notice. The hash
covers the full prepared URI, separately from the uploaded file or decoded
image bytes. Native preparation is preserved; no pixel-equivalence guarantee
or new image transformation is introduced here.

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

## Native logging

Keep the qualified native logging configuration when preparing the gateway:

```yaml
litellm_settings:
  set_verbose: false
  turn_off_message_logging: true
general_settings:
  store_prompts_in_spend_logs: false
```

The existing managed-auth helper rejects truthy `litellm_request_debug` in the
native request/metadata carriers. Native raw debugging prints request/response
text before redaction; this also affects the accepted original-input OCR
operation. This guard does not replace native message/spend sanitization.
FlightRecorder's ordinary ingestion is content-free; provider-context capture
remains a separate bounded, access-controlled operator facility, default OFF.
Ordinary OpenWebUI chat history remains with its existing database/ACL owner.

## Tests and remaining acceptance

Run in the bounded native-image test environment, with no paid provider:

```sh
python -m pytest -q deploy/litellm-anonymizer/test_context.py deploy/litellm-anonymizer/test_detector.py deploy/litellm-anonymizer/test_morphology.py deploy/litellm-anonymizer/test_native.py deploy/litellm-anonymizer/test_native_features.py deploy/litellm-anonymizer/test_proxy.py deploy/litellm-anonymizer/test_logging.py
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
The focused HTTP `known_number_next_turn` test can explicitly use the real private
detector with `GOAL623_REAL_DETECTOR=1` and its existing protected API URL/token/CA
environment. The upstream model remains synthetic; this is not portal acceptance.
An isolated same-host native Gunicorn can explicitly set
`GOAL623_REAL_DETECTOR_LOOPBACK=1`; the detector client still rejects remote HTTP.
Component tests use actual native translators/models. The Gemini raw-output test
compares native converter payload/signature before and after making a restored
delivery copy. It does not establish next-request protocol replay from plaintext.

### Saved-chat receipt emission: original converter baseline

The isolated saved-personal-chat run executes the production `cost_filter`
Function, native main/provider/response handlers and SQLite Chats, together with
the configured production gateway auth callback, native virtual-key validation
and common checks, guardrail, signer and receipt codec. The native main handler
is invoked directly; gateway, fixed provider and detector use real HTTP/native
SDK transport. This is not browser or WebUI HTTP acceptance.

| Native main route | Result |
| --- | --- |
| Chat Completions, nonstream | PASS: genuine receipt accepted and committed before visible output |
| Chat Completions, stream | PASS: genuine receipt accepted and committed before visible output |
| Responses, stream | PASS: genuine receipt accepted and committed before visible output |
| Responses, nonstream | FAIL CLOSED: gateway HTTP JSON contains the receipt, but native `convert_responses_result` discards `provider_specific_fields` before the response filter |

Both CC modes also reject a real receipt-transaction commit failure before text
or tool execution. A completed raw tool-argument binding is committed before the
native harmless artifact tool runs. Its readable fixed artifact and tool result
survive an actual second-round provider HTTP 503, remain in SQLite, and reach
both the second-round and ordinary next provider payloads. This does not qualify
an Office file workflow. Observers separately confirm unchanged masked raw SDK
objects and native Logging's existing message redaction, without a served
receipt or original name in either.

The fixed external leaves are provider/detector HTTP responses and financial
row reads. Financial policy/auth decisions remain production code, but this is
not financial database E2E. Qualification uses read-only candidate source mounts
on exact retained gateway `551f9c61...` and OWUI `6dc14aa9...` images; it does not
create a newly built candidate artifact. The unchanged OWUI middleware is
`9fc3dcd8...`. Private source hashes, commands and retained synthetic evidence are
in `receipt-emission-20261203-141554/run.safe.json` and
`webui/saved-chat-receipt.safe.json`. All run-owned containers and its internal
network were removed; the retained images and evidence are intentional.

The two executable fixtures have no app startup on import. In an isolated
native-image environment with the existing budget module aliases mounted, their
commands are:

```sh
python /qualification/anonymizer/saved_chat_receipt_fixture.py --output /evidence
python /qualification/anonymizer/test_saved_chat_receipt.py --output /evidence --gateway http://receipt-gateway:4000 --budget-source /qualification/budget --phases carriers,storage_failure,history,responses
```

Use the existing bounded Docker/process owner with empty private data, its own
network, resource limits, TTL and exact-owned cleanup. The original converter
stops on the confirmed nonstream Responses carrier gap. The owner approved the
minimal two-line preservation for isolated implementation on 2026-12-04; it is
now part of the existing provider-response package. Background, pins and scope are in
[`proposals/responses-receipt-carrier-v0.12.2.md`](proposals/responses-receipt-carrier-v0.12.2.md).
The changed image passed five affected native personal calls: completed text,
valid tool-call protocol, failed receipt storage, incomplete and refusal.
Actual gateway/auth/codec, converter, cost Function and SQLite remain real;
external provider/detector/financial IO are fixed leaves. The 38 behavior and
6 setup observations do not qualify Tasks/API, browser or the whole GOAL.
Production is unchanged. Exact source, image mapping and evidence are in the
[native follow-up](../../docs/reports/2026-12-04/GOAL623_RESPONSES_TERMINAL_FOLLOWUP.md).

### Coordinated candidate delivery

Release the Office API schema/`cached_text_only` result, native WebUI adapter,
gateway guardrail/codec and the native Tool Server OpenAPI refresh together.
The Office owner validates the cached-draft operation against source/result
bytes; WebUI consumes that result with its authenticated File/source binding.
An old cached schema does not publish the typed `raw-set` control branch and
can retain the observed raw-set-to-ORG refusal. Do not bypass it with caller
flags or accept a partial document as a finished artifact. Verify the refreshed
native schema and the actual source/result File route after updating the owned
isolated stack. Production cutover and paid acceptance need their existing
separate permissions.

### Saved-history checkpoint candidate

The existing Session owns exact mappings, rendered cases, approved URL pairs and
finalized raw tool JSON. It emits a versioned Fernet envelope with the existing
gateway-only `ANONYMIZER_MAPPING_SECRET`; the receipt binds its digest and
actor/root/producer. The same native carrier and atomic Chats transaction store
both before release. Native ACL-owned history supplies the opaque token to the
existing custom auth, which validates and strips the internal bulk before
Logging/provider snapshots. Session imports it and replays only an authenticated
call source with a matching prepared argument digest. No new endpoint, database
or recovery service is introduced.

Arguments needing no known-value replacement retain their exact provider bytes.
For ordinary Chat Completions with explicit `messages` and no opaque input/output,
Session can mask visible saved arguments independently of `store`; storage flags
are forwarded unchanged. Responses projection requires explicit `store=False`
and no opaque input/output. The protocol receipt binds the protected source.
Existing case/type markers, attested keys and finite schema literals keep their
established meaning. Untrusted sensitive keys still refuse. Opaque state requires
exact raw arguments; opaque output arriving after projection also refuses.
Previously signed call sources and checkpoints are never rewritten.

New `v2:` checkpoints are complete snapshots: they retain earlier active
producers' exact raw calls and opaque proofs as well as the cumulative maps.
The prefix is covered by the existing signed digest and must agree with the
encrypted schema. Native history follows the stock `get_message_list` parent
chain selected by the current native message/user identity, excludes alternate
branches, and sends the latest complete snapshot plus necessary replay packets.
A supplemental child v2 packet can be omitted only when another retained,
verified snapshot's receipt lists its exact digest in checkpoint_inputs.
The existing Gateway signer issues this optional proof after the Guard imports
all input packets; Session includes their replay sources in the new snapshot.
Missing proof keeps the earlier packet, including a concurrent child's distinct
source. The proof shares the existing 64 KiB receipt bound and is omitted if it
would exceed that bound. A v1 packet still contains producer-local replay state,
so a purely legacy chain keeps all its necessary packets. Model messages, instructions,
documents and tools are not truncated. A genuinely oversized legacy bundle
fails before continuation and retains history; no new recovery store is added.

Only the active history's inventory and authenticated replay sources enter a
new snapshot, including when sibling branch state remains in the shared RAM
cache. Missing or stale checkpoint inventory is checked against the imported
packets, independently of warm RAM. Release the native history adapter and
Session/guardrail reader-writer together. When staging components separately,
update the WebUI receipt reader before the emitting Gateway. After a receipt
with checkpoint_inputs is saved, both owners must retain a compatible provenance
reader during rollback; stopping new proof emission does not make old strict
readers compatible with those signed records. A pre-v2 worker cannot read v2; a
rollback must retain a compatible reader for chats that have issued v2.

The full Session and raw replay share the existing 4 MiB budget. The signed
CALL_AUDIENCE token is capped at 512 KiB; other provenance audiences, receipts
and opaque IDs remain capped at 64 KiB. The additional internal bulk is capped
at 6 MiB. The server
selects this mode only for the saved personal response consumer, including the
supported native internal-child binding. Unsaved API, service Tasks and the
community inner loop do not acquire it. Legacy unbound opaque state is rejected
without deleting history; a matching opaque handle must have a verified source
on protected input, model and API.

The scoped native primary run passed restart, TTL and eviction with truncated
prepared history, a detector miss of a known company, exact raw argument/case
replay and preserved issued opaque state. Tamper/foreign scope/unknown opaque
stop before the provider; a storage failure releases no protected output.
Provider/detector/financial leaves are fixed. Native child, Research/Office,
production/API policy, ordinary-user browser and complete GOAL acceptance remain
open. A separate focused OFF case confirmed the native server selection was
false, the saved chat completed and neither wire nor SQL acquired a new
checkpoint. Its earlier observer-interfered wire observation remains retained.
See the [contract](proposals/saved-history-checkpoint.md) and
[scoped native report](../../docs/reports/2026-12-04/GOAL623_SAVED_HISTORY_RECOVERY.md).

Preserve the existing mapping secret with the normal protected operator backup;
the OpenWebUI process does not get its key. Losing or replacing that key makes old Fernet
packets unreadable. Restoring the original gateway secret is required; repeated
NER or silent plaintext forwarding is not a key-recovery mechanism.

These remain explicit gaps, not inferred success:

- Unsaved API, auxiliary ServicePipe calls and the community sub-agent's inner
  loop are outside the saved-personal receipt contract. Separate `service_tasks`
  and `unsaved_api` phases qualified four Tasks and 13 API consumer scenarios
  against the native main/gateway/codec/adapter with fixed external leaves;
  four HTTP ingress cases additionally qualify an isolated admin/key policy;
  production policy and ordinary-user permissions remain separate. Missing IDs are not replaced with
  invented saved-chat identities. The native
  Office child candidate uses real child Chats instead of the community loop;
  its separate fixed-leaf proof does not establish the full Office workflow.
- The focused `one_c` cases replay the middleware author's #629 snapshot
  (`8478365cd400f766180a502c5ba539225b51679d`); its private GitLab source is not
  independently verified. The actual pinned OWUI source consumes root
  `id`/`chat_id`/`user_message`, retaining the duplicate question in its own
  metadata/history; the OpenAI router removes metadata before provider fanout.
  Fixtures retain that portal envelope as source evidence and send only provider
  fields through the native CLI. This proves synthetic provider-bound JSON
  restoration, not portal persistence, real 1C reads or token-owner billing.
  UUID/source hash and decoded find/replace values have exact component checks;
  the snapshot does not publish an edit-command schema, so schema acceptance
  and the separate confirmation/write path remain unverified.

- A new unverified source spelling gets its own exact base token, even when it
  equals a previously rendered case of another name. Plaintext assistant history
  alone cannot reconstruct that earlier raw case marker. Verified raw protocol
  source binding is required for exact replay. Saved-chat receipt emission now
  records finalized raw output bindings; the selected saved-history checkpoint
  candidate qualifies exact scoped replay, rather than inversion of display text.
- RAM loss needs verified issued-marker inventory plus available ACL-owned
  originals. Repeated NER on full plaintext history can miss a previously known
  value. Personal receipts now persist inventory/protocol bindings in Chats;
  the selected checkpoint candidate qualifies restart/TTL/eviction recovery in
  its bounded native primary scope. Other consumers and the real portal still
  require acceptance. Unknown-marker refusal alone is not recovery.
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
  Saved-chat paths retain encrypted reasoning, whose historical plaintext
  exposure remains unqualified. Protected unsaved API rejects unknown incoming
  opaque state instead of rewriting it; this does not provide recovery.
  Native primary exact-case replay is qualified only from its authenticated raw
  checkpoint; arbitrary legacy state and all live portal workflows are not.
- Real Research/delegate/Office/API payloads, image notices, logging privacy,
  final quality and browser workflows require integrated acceptance. Synthetic
  HTTP/component success cannot replace those checks.
