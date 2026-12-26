# GOAL #623: minimal native SM quality candidate

## Current decision, 2026-12-08: independent FAIL retained; card-label seen regression passed

The first body-only independent evaluation on 2026-12-07 **failed** and remains
immutable. Its nine synthetic working documents contain 123 annotated values:
83 person/company/address values and 40 labelled requisites/contacts, with 65
ordinary controls and one sensitive JSON numeric scalar. Corpus SHA256 is
`6ae54579ad677c45ce08ff2e44e8098b4a2ee88f1a4610b82823927525b942c6`.
The subsequent run used that same input, gold and unchanged `e9646a5c` scorer;
it is a **SEEN regression PASS**, not another independent acceptance result.

| Measure | FIRST independent | SEEN after card-label repair |
| --- | ---: | ---: |
| All values fully hidden | 121/123 | 122/123 |
| Labelled requisites/contacts fully hidden | 39/40, FAIL | 40/40 |
| Person/company/address values fully hidden | 82/83, 98.795% | 82/83, 98.795% |
| Extra ordinary alphanumeric characters | 35/5275, 0.6635% | 35/5275, 0.6635% |
| Changed controls | 0/65 | 0/65 |
| Wholly missed participants/companies | 0 | 0 |
| Cross-subject markers | 0 | 0 |
| Exact typed restoration | true | true |
| Overall unchanged quality gate | FAIL | PASS |

The missed first value was explicitly labelled as a bank-card number. Its
synthetic digits fail the native Luhn validator, while the existing signed-field
grammar did not recognize the intervening adjective in `Номер банковской карты`.
An invalid or OCR-damaged value under an explicit private label is still
sensitive under the agreed contract. Source `a8f8a141`, integrated as
`53246b85`, adds only optional `банковской` to the existing card-number field
concept. The same `SignedFieldRecognizer` then owns the full source value.
Native free-text card validation, model weights, thresholds, ordinary order
numbers, gold and scorer remain unchanged. Three focused native NoOp tests
passed on 2026-12-07 without skips; this is scoped regression evidence, not a
new full native-suite or CI claim.

The SEEN comparison changes exactly that card from 0/16 to 16/16 hidden
alphanumeric characters. The existing partial address remains: its city,
street, building and office are hidden, but the three letters in `г` and `ул`
remain visible. Type diagnostics report 122/123 completely hidden with a
compatible type and zero type mismatches. Other group metrics are unchanged.

Both runs executed actual gateway JSON capture, native Flask SM/Slovnet analysis
and exact typed Session replay. The SEEN run recorded actual HEAD `150eb50e`;
its six native upload files equal the integrated `53246b85` candidate, and its
four gateway owners match the accepted runtime bytes. The selected SM838
environment and historical model-tree pin `385631fb` were reused; neither run
claims fresh verification of all model weights. All three SEEN phases exited 0
and their owned staging/processes were removed. This does not establish public
HTTP/provider understanding, employee acceptance, end-to-end latency or product
release readiness.

Retained private evidence identities:

- FIRST independent result: `17f69df4740bb04b41f6a7023091339cc776968e2faa6bb309f7e093fc55f102`.
- SEEN result: `ef78bf50ceedbe8e08f841f2f6abdc3b45cac06f1b6af220c70d578f89170213`.
- SEEN execution/cleanup: `8fac7a2071591212917188e42e5396f8ffc4e839a2e082c2388b214a2f7fb55d`.
- SEEN evidence index: `d3a2782efb6165bf8c0ead4ad49a890ebc7cb107ba41d2feb96da9bb62552644`.

On 2026-12-08 the permanent API selected release `622159f96f30a9c7`, including
the card-label repair `53246b85` / field source `3ffe0802`. The existing native
same-unit operation completed cutover, authenticated normal-CA HTTPS checks,
rollback to `3aee20db`, reselection and health-timer restoration. The SM838
environment and environment-file bytes stayed unchanged. A separate native
unit update installed two sync workers with one thread each, retaining the
4 GiB / 2 CPU / 96-task limits; unit SHA256 starts `681ac7b2`.
Both source and unit rollback assets are retained. This qualifies the bounded
deployment/recovery cycle, not a new independent quality result or complete
chat acceptance. Full execution identities are in the
[runtime report](../2026-12-06/GOAL623_WORKSPACE_REAL_RUNTIME.md).
Production portal privacy remains OFF.

## Previous first independent v11 failure and pause, 2026-12-06

FIRST v11 hid 102/106 values, including all 53 identity values, but missed four
RF/contact values, masked 63/3863 extra ordinary alphanumeric characters
(1.6308568%) and changed five of 54 controls. Cross-subject markers were zero
and exact typed restoration was true. The verifier's hardcoded LABELED set
omits 29 valid *_RF annotations: raw 23/24 is not the complete requisite/contact
count; the saved per-item flags show 49/53. Neither the original result nor the
verifier was rewritten. No source repair, new inference or API cutover followed.
The owner paused GOAL #623 for intermediate review. See the
[review materials](../2026-12-06/GOAL623_INTERIM_REVIEW.md) for observations,
evidence identities, scope limitations and questions. Feature remains OFF.

## Previous first independent final-v10 failure and seen repair

FIRST v10 completely hid **100/100 sensitive values**, including 56/56 identity
values and 44/44 RF/contact values. It nevertheless **failed** the unchanged
criteria: 71/5206 extra ordinary alphanumeric characters (1.363811%) and two
changed controls out of 48. Cross-subject markers were zero and all nine
checkpoints restored exact JSON types. Frozen corpus SHA256:
`b651626eb5aab636e582ba9bdcf8554eb33b42dc581c6a1dbf146e2f7033a225`.
Run `1bae53ed208a493e82470789149cc967` retained the original inputs, annotations,
scorer, native observations and first verdict. Private first-report SHA256:
`db4157dd87eae4dc78b9e37825bd08b566eda080300ca4771cff2dbddd9d1236`.

The principal cause is a native spaCy ORGANIZATION span crossing from a complete
quoted legal company on its own physical line into the following public header.
That one span accounts for 53 of the 71 extra characters and both changed
controls. This is a candidate-boundary defect, not a reason to change the gold
data, lower the threshold, add another model or introduce a company-name list.
Source `a65ec682` bounds this case with the existing quoted-company declaration
and physical-line boundaries. Known private values, multiline company names,
ordinary prose and independent following private witnesses retain their scope.
All **152 native NoNN tests passed in 21.130 seconds** on the exact Git LF
source. Run `031074afd540417992f1b02d81e40bf2` exited 0 with empty PID/cgroup,
removed staging and confirmed cleanup. Receipt SHA256:
`77c92f2f105c0d15460c598bdd83f81e88b8bdb0fd5e2352356ee402148c37fb`.
Changed-source **seen-v10 passed** on the same frozen input and unchanged
criteria: 100/100 hidden, identity 56/56, RF/contact 44/44, extra 18/5206 =
0.3457549%, zero changed controls, zero cross-subject markers and exact typed
restoration. Run `e7a5c4df856a45c89c0f52e3c794bd8c` reused the retained capture
with unchanged pre-detector inputs, rebuilt the native detector results and
completed actual Session/scorer replay. Native, replay and managed execution
exited 0 with cleanup confirmed. The 53 extra characters and both changed
controls were removed by the targeted boundary repair. This is a regression
PASS; it does not replace the first independent FAIL or final acceptance.

Four fully protected v9 documents separately produced four real answers through
the ordinary portal route and native billing, without request retries. The
native ledger records 40535 prompt tokens, 319 completion tokens and USD
0.01756035. Original Session/morph restoration succeeded for three answers and
explicitly failed for a dative PERSON value beginning with the legal prefix
`ИП`; those answers, checkpoints and the original failure remain unchanged.
The targeted fix preserves only the strictly leading legal abbreviation and
inflects the remaining name through the existing native morphology algorithm.
All 27 native morphology tests passed in 1.68 seconds. The same four actual
answers then restored successfully, without another model call. Original
producer hashes remain distinct from the new morphology reader hash; guardrail,
context, request payloads and encrypted checkpoints were unchanged. Restored
result SHA256:
`046705a9648848bdf21312db4ef73318ad845a3f583917a2b4db3f0e36a4c593`.

Root compared every restored answer with all four complete source documents and
the frozen role questions: all 11 requested participant/obligation relationships
were correct. This is scoped factual-role and restoration acceptance. It does
not establish perfect prose: the second answer uses masculine agreement with a
restored female name, and the third repeats the legal status in prose and `ИП`.
Exact provider-boundary context was not captured; the much larger native
prompt-token counts must not be represented as proof of equality with prepared
client JSON. Ordinary-user delivery and full portal acceptance remain open.

Feature remains OFF and the permanent API has not selected the new candidate.
The source/dependency preparation, catalog matrix, API p95 and final portal
acceptance remain separate requirements.

## Previous first independent final-v9 failure and seen repair

The first v9 result is immutable: **99/103 complete, identity 49/50 = 98%,
RF/contact 50/53 (FAIL), extra 6/5315 = 0.1128881%, zero changed controls,
zero cross-subject markers and exact typed restoration**. Its nine documents,
103 gold values, 45 controls and four role questions were independently authored
and read before inference without annotation changes. Corpus SHA256:
`15404b94b3425c212a153f906342fbefa7f78557ea16b658c92e1ad545b6ef9c`.
Run `d768dc8a083a4395b0342c6f88d33387` completed capture/native/replay with
27 requests, 49 texts and 507 native span observations. All nine actual encrypted
checkpoints retained their input/source/context bindings. All phases and managed
execution exited 0; owned units, containers and stages were removed.

Two explicit passport values in a pipe table had no native candidate. The
existing header guard rejected the entire table because its ordinal column was
named `№`; its ordinary document cells therefore never reached the existing
signed-field grammar. A numeric JSON bank account was detected by the ready
recognizer but rejected because `bank_account` was absent from the field aliases.
One partly hidden address remains within the agreed 98% identity threshold.
Private first-run report SHA256:
`981d3f9544643ed5e087eb674646752796762bd5471066f050e1029304ab7136`.

Source `61f5a052` reuses the same field owner inside already parsed untyped
physical cells, translating exact source offsets and retaining only sensitive
numeric declarations. It permits only the standalone ordinal header `№`,
without a new table parser, unconditional ten-digit recognizer or whole-cell
mask. Native entity names and their exact `_RF`/`_RU`-less forms provide field
aliases; lookalike keys do not become declarations. The existing quoted-CSV
limitation remains. New tests distinguish that parser limitation from a claim
that private values should be public; independent order controls differ from
private bank-account values.

All **148 native NoNN tests passed in 21.405 seconds** on exact source
`98ea1bfa`. Run `45f63bbb2e3e41bc9ff24af40e5fc2d2` retained the existing
90-second/1-GiB/one-CPU/PIDs-96/swap-zero/AF_UNIX bounds. Native and managed
exit 0, empty PID/cgroup, removed staging and no remaining owned unit were
confirmed. Receipt SHA256:
`8dcec29ffc9a9af59183296c39d0d4a4cff6ff596c0d90b6cfe3183f37775df4`.

Changed-source **seen-v9** run `e0ad9e535194485995633fcee29191ed` passed the
unchanged criteria: 102/103 complete, identity 49/50 = 98%, RF/contact 53/53,
extra 2/5315 = 0.03762935%, controls 0, crossing 0 and exact typed restoration.
The passports and numeric bank leaf are now fully hidden; the address remains
unchanged. All nine checkpoint bindings and both ordinary factory-number
controls are preserved. The prior capture was reused with unchanged gateway
inputs and verifier; no capture was repeated. Exact native/replay cleanup and
managed exit 0 were confirmed. Private report SHA256:
`7df27c913832e4797efb8d7c2c333432ada978c6e62afea57826e55c6c7edc94`.
This is a regression result, not independent acceptance.

The new independent v10 is frozen and was read before inference without data
changes: nine documents, 100 gold values (56 identity, 44 RF/contact), 48 ordinary
controls and two sensitive native integer JSON leaves. Corpus SHA256:
`b651626eb5aab636e582ba9bdcf8554eb33b42dc581c6a1dbf146e2f7033a225`.
The first v10 grade and subsequent role-utility outcome are recorded above. The
earlier initial role request was rejected by native budget authentication before
provider dispatch because the owned test employee had no native user/model
assignment. That rejected attempt remains separate from the later four completed
calls after the authorized, narrowly scoped native budget setup. No model answer
or utility PASS was inferred from the rejected request.

## Previous first independent final-v8 failure

The first final-v8 run did not meet the unchanged acceptance criteria. Feature
remains OFF; neither production nor the permanent API selected this candidate.
The independently authored input was read before inference without annotation
changes: nine documents, 112 sensitive values, 66 ordinary controls and four
role questions. Input SHA256:
`a7221facc1741f804ab604f05b6336a074b03597a7d2c2211205053687aab8a6`.

| Requirement on this set | First actual final-v8 |
| --- | ---: |
| Completely hidden sensitive values | 109/112 |
| Identity values | 61/62 = 98.3871% |
| Labelled RF/contact values | 48/50: FAIL |
| Extra ordinary alphanumeric characters | 66/5338 = 1.236418%: FAIL |
| Changed ordinary controls | 1/66: FAIL |
| Cross-subject markers | 0 |
| Exact typed restoration | true |

Run `cbe0d3585d6d4903bd6295061c08c2d2` used published source `86513573`,
30 captured requests / 61 native texts, 701 span observations, the existing
13-recognizer registry and actual guardrail/Session replay. The verifier,
thresholds and frozen inputs were unchanged. All 14 sensitive JSON values,
including six native integer leaves, were hidden and restored with exact types.
All nine actual encrypted Session checkpoints retained their source/context
bindings. The first failure is immutable; this set is now seen.

The three omissions have different observed causes. A four-digit-area-code
landline had no native phone candidate. A bank account had a complete ready RF
candidate that the source-context gate discarded after a qualified caption.
An address tail had no native room fact. Extra replacements included declared
business roles and a numbered heading followed by an explicitly labelled date.
Attribution of all 66 extra characters is spaCy 44, Slovnet 20, SignedField 2.
These findings do not justify another model or lowering the agreed thresholds.

Local source `1aeec421` / `54bf7fad` replaces the package's fixed-grouping phone
regex with the already installed native Presidio PhoneRecognizer, configured
for Russian text and the existing PHONE_RF entity/context. It preserves one
phone owner and explicit OCR-field handling. The same existing field owner
accepts a qualified account caption only within its physical line, native
sentence and first colon; invoice/order precedence and private caption values
remain protected. The existing Natasha room grammar gains a meeting-room noun;
anchored role declarations accept the unparenthesized thereafter form; dated
headings accept an explicit date label and sentence boundary. There is no new
dependency, model, identity merger, test-name catalogue or scoring change.
All 143 native NoNN tests passed in 21.411 seconds on exact Git LF sources
from `54bf7fad`, including real phone-parser/address-grammar behavior and the
source-context regressions. Run `a33f67b04fc847e1aeb036008a09eddc` used the
existing environment with a 90-second, 1-GiB, one-CPU, PIDs-96, swap-zero,
AF_UNIX-only unit. Native and managed exits were 0; MainPID/cgroup were empty,
the owned stage was removed and no owned native unit remained. Receipt SHA256:
`85102082615c21c59569acbe7ff5314d526f0f6d05a42cac26523c902404cb4f`.
Changed-source measurement `98e43f057b4c4007b2cd56c7592996a9` on the same
seen-v8 input completed with 111/112 complete values, identity 62/62,
RF/contact 49/50, extra 36/5338 = 0.6744109%, zero changed controls, zero
cross-subject markers and exact typed restoration. The phone, address tail,
role declarations and heading are corrected. The unchanged bank account is
still missing, so this result remains FAIL. Native/replay stages were removed,
MainPID/cgroup were empty and no owned unit/container remained; managed exit 0.

Saved text and native candidate intervals establish the remaining cause:
non-overlapping regex iteration first consumed an earlier account cue and the
valid later caption across a sentence boundary. Rejecting that whole match
afterward could not rediscover the later cue. Source `e4fb2918` now scans only
the intersections of already computed native sentences and physical lines
before matching. It adds one regression with both an earlier bare cue and an
earlier strong account field; private caption owners and unrelated later
colons are checked. No score, input or threshold changed. All 144 native NoNN
tests passed in 21.045 seconds on exact source `e4fb2918`; native and managed
exits were 0 and owned PID/cgroup/stage cleanup was confirmed. Receipt SHA256:
`d957e9f19bbfc443f4cbb64c6a396a84840f31d0d6324405fc7893133e56c2d3`.

Changed-source run `c401768d8d954e97817d450c872241ee` completed all 61 native
observations with 706 span records, then its actual Session replay process
ended 143 without a verifier result. This is an execution failure, not a new
privacy grade. No retry or data/scorer change ran. Existing receipts confirmed
empty native/replay owners and removed stages, although the window's fatal
branch did not copy its replay-cleanup flag. The original fatal receipt is kept;
the replay timing/cause remains under investigation. Independent acceptance
remains pending; both preceding privacy FAIL results are kept.

One authorized replay-only run then completed naturally. Run
`3478e7b9ff5e432d8adacbaaffe386f2` reused the successful native DTOs, frozen
input and unchanged verifier; no capture or neural inference was repeated.
With a 90-second QA deadline it finished in 43.891 seconds: **112/112 complete,
identity 62/62, RF/contact 50/50, extra 36/5338 = 0.6744099%, zero changed
controls, zero cross-subject markers and exact typed restoration**. The three
previous omissions are fully protected; roles and document ID remain visible.
All nine new checkpoints retained their actual source/context bindings.
Native/CLI/managed exits were 0, the exact replay stage was removed and no owned
container remained. Result SHA256:
`c0d00b8df1c0a691ab0445daff4d072baa5312b15dafbc8b7a92da14d542a6db`;
receipt SHA256:
`98cbe539fc56468d419d53567b9ce6c72625672239e50e5126e1cabdca8717d9`.
This is a changed-source **seen** PASS. The earlier signal sender remains
unknown and its fatal evidence is preserved; neither timing is API p95.

The next independently authored set, v9, is frozen and was read before
inference without annotation changes: nine documents, 103 sensitive values
(50 identity and 53 RF/contact, including eight emails), 45 ordinary controls
and four role questions. Corpus SHA256:
`15404b94b3425c212a153f906342fbefa7f78557ea16b658c92e1ad545b6ef9c`;
role-case SHA256:
`227bf063e64b0d7ecbbc32d4b73b21e51b47e19bfbf33aada9e709cccd27ebf3`.
The author's narrower RF count of 45 excludes its separately counted eight
emails; the unchanged contact acceptance includes all 53. No v9 result or
real-model utility is claimed here.

All capture/native/replay units, containers and source stages were removed;
managed exit 0 and exact cleanup were confirmed. Private first-run report SHA256:
`3ed0f2bf6b35ff5d5ae48e653001ace3eda6e51d8ffe3e5102b2848314a82ae1`;
replay result SHA256:
`782e7ab874f45023ef5abccc073426e58cb3cf0436ec2d714388fe956d83938d`.
No real role-model requests were sent with this insufficiently protected input.
Real-model utility, authenticated API performance and live portal acceptance
remain required under Issue #623.

## Previous first independent final-v7 failure

The first final-v7 measurement fully hid all 110 sensitive values, but **failed
the unchanged ordinary-text and subject-separation requirements**. Feature and
permanent API selection remain unchanged. Input
`47ee4e1de841f57f9d7f90d94283bd5a33c5a30f64ce222959bf1fbdb9a95a0a`
contains nine independently authored documents, 61 identity values, 49 labelled
requisites/contacts and 53 ordinary controls. Root read their semantics and four
role questions before inference; no annotation was changed.

| Requirement on this set | First actual final-v7 |
| --- | ---: |
| Complete sensitive values / identity / labelled RF-contact | 110/110; 61/61; 49/49 |
| Extra ordinary alphanumeric characters | 78/4533 = 1.720715%: FAIL |
| Changed ordinary controls | 1/53: FAIL |
| Cross-subject markers | 1: FAIL |
| Exact typed restoration | true |

Run `9c3d7f15f3834b1086b58e05146f1b00` used a new capture (26 requests,
51 texts), the unchanged native service after bank repair, and actual Session
replay. The verifier's only addition since `ad04` is a private native encrypted
checkpoint per document before release, bound to source/input/actor/context and
producer. Its source hash is
`5e82d8649dd14a5cbc252c652a7d5245035317bc59cf17239a8ed08f8dc0ed89`;
scoring, detector requests and thresholds did not change. All nine checkpoints
are available. Original `ad04` bytes and the first output are retained.

Saved-output attribution identifies spaCy as owner of 64 extra characters,
Slovnet of 12, and SignedField of two. The changed control is a printed record
number in an undated first-line document heading. The cross-subject marker
comes from SignedField accepting the next company's legal form as an OCR
continuation of a completed bank account. These are observed source boundaries,
not evidence that Session inferred or merged participant identities.

Preparing four real-model role requests also exposed information loss without
spending model calls: customer/executor role declarations and a payment-recipient
role were masked as persons. Stock checkpoint import/restore exactly recovered
all four originals, but does not restore information before the model reasons.
Role calls are deferred while these confirmed source semantics are corrected.

The native phase observed all 51 texts, 620 span records and 13 recognizers.
Process peak RSS was 810936 KiB and startup 2.649s; these are not API p95 or
minimum hardware requirements. Native/replay/capture units, containers and
stages were removed; managed exit was 0 with cleanup confirmed. Product verdict
remains FAIL. Private artifacts: `GOAL623_FINAL_V7_FIRST_FAILURE.private.md`,
`quality-native-final-independent-v7-attribution.private.json` and the immutable
first-run outputs. Any subsequent measurement of this set is seen, not fresh.

## Changed-source seen-v7 result

Source `d7fdd0e7` repairs these confirmed boundaries in the existing owner:
signed numeric continuation stops at a separately declared quoted company;
anchored party-role declarations and later uses of the same existing role
grammar remain public business language; a dateless document heading requires
the complete explicit document-type/party-role/number structure. Known private
values and quoted names retain priority. No product-word suppressor, participant
identity resolver, new model or global role-word list was added.

All 133 native NoNN tests passed in 20.156s using the same bounded qualified
environment. The local completion check initially misread a newline; its source
unit had exited 0. Addressed cleanup then confirmed MainPID 0, empty cgroup,
removed staging and no remaining owned unit without rerunning any tests.

Run `641facf26790444da6c8f1011070a3fe` measured the changed detector and actual
Session on **seen-v7**, retaining the same input, verifier and thresholds:
110/110 complete, identity 61/61, labelled RF/contact 49/49, extra 16/4533 =
0.352967%, changed controls 0, cross-subject markers 0 and typed restoration true.
The unchanged capture was reusable because gateway/input/request bodies are
identical and requests precede Session token creation in this one-turn route.
The original independent FAIL remains immutable.

Actual outgoing texts now retain all four previously hidden role words. The
buyer and seller repeated names use the same full ORG marker as their first
mentions; the bank account no longer consumes the following company's legal
form. Nine native encrypted checkpoints remain bound to their actual input,
document, actor/context, producer and gateway sources. These are context and
roundtrip facts, not real-model answer acceptance. Remaining 16 extra characters
belong to Slovnet (12), SignedField (2) and spaCy (2).

Native and replay units/containers/stages were removed; managed exit 0 and exact
cleanup were confirmed. Private evidence:
`GOAL623_FINAL_V7_SEEN_REPAIR1_ACTUAL.private.md`, native result `a41b22c1...`,
replay result `1e222200...`, window
`13d4ac8efcbefb6165d77a5f1e402ca11fa843ecb741513a6854754313a4bac5`.
The independently authored next final set and real model role answers remain
required. No production, permanent API selection or acceptance threshold changed.

## Previous independent v6 failure and source repair

The first independent v6 measurement on source `3c490447` completed with the
unchanged acceptance thresholds. **Quality is not accepted; feature stays OFF.**
The nine-document input was frozen before inference, including two numeric JSON
INN values. Its SHA-256 is
`6a54fcfa6cabb9a20252e2513802251a1d14e7d5beb08b54274565cf3dd4e859`.
The independent author had no candidate source, earlier corpora or outputs.

| Requirement on this set | First actual v6 |
| --- | ---: |
| Complete sensitive values | 77/78 |
| Complete identity values | 47/47 |
| Labelled requisites/contacts | 30/31: FAIL |
| Extra ordinary alphanumeric characters | 37/4877 = 0.758663% |
| Changed ordinary controls | 0/54 |
| Cross-subject markers / wholly missed identity subjects | 0 / 0 |
| Exact typed restoration | true |

Run `4221bdb7311e4d81b7e4ca23654dfbac` captured current gateway requests,
executed the native detector, and replayed the actual Session with the fixed
numeric-capable verifier `ad04ad861dc2e6e3aa97e524e12328a8dc7ea774f82156d04f8701ab5702c4f3`.
The JSON document passed all seven sensitive values and strict typed restoration.
The sole missing value is a bank account in plain text: the existing RF
recognizer found all 20 digits at its native score 0.3, but the global field
context owner discarded that span after a qualified account caption. This is
an observed context-policy defect, not evidence that another NER is needed.

Native execution covered 42 texts, 438 span observations and 13 recognizer
entries; elapsed/CPU was 15.289/15.281s and process peak RSS 810804 KiB.
These are not API p95 or minimum hardware requirements. All owned phases,
containers, units and staging were closed; managed exit was 0. Product FAIL is
separate from successful execution. Private evidence is retained in
`GOAL623_V6_FIRST_INDEPENDENT_FAILURE.private.md` and its source-bound artifacts.
The first verdict is immutable; v6 is now seen. Four frozen role questions still
need actual model evaluation; privacy coverage does not prove role utility.

The subsequent source repair `79cc2109` plus `9b2a5f04` reuses existing BANK_CONTEXT classification
for bounded lowercase-qualified colon captions. The ready RF recognizer still
owns detection; short/OCR values are not newly declared bank accounts. Existing
business precedence, quoted company bounds and supplied person/company spans
remain protected. Five regressions accompany this change. The first 125-test
native invocation exposed four failures: the older numeric-prefix matcher could
claim an OCR-like initial letter in a qualifier before the qualified caption.
The correction gives the qualified caption priority and requires a real decimal
digit only for ambiguous BANK_CONTEXT numeric runs. Strong signed OCR policy,
the ready 20-digit rule and test expectations remain unchanged.

Corrected native run `b624f51fa83e4af690bc4c197cdb82a1` on source `9b2a5f04`
passed all 125 tests in `test_source_fields` and `test_detection_rules`. It used
the existing environment without neural inference, capped at 90s, 1 GiB, one
CPU, 96 tasks, swap 0 and AF_UNIX. Native exit 0, removed stage, no remaining
owned unit and managed cleanup were confirmed. The first failing unit artifacts
remain retained. This verifies affected rule behavior, not a new quality PASS;
neither the first v6 result nor its thresholds were changed. Production and the
permanent API are unchanged.

## Development after the independent v5 failure

The [first independent v5 FAIL](GOAL623_FRESH_V5_FAILURE.md) remains retained:
66/71 identity values, 51/51 labelled requisites/contacts, 99/4002 extra
ordinary alphanumeric characters, four changed negatives and one cross-subject
marker. A previous seen-v4 PASS does not supersede it. Feature/API selection is
unchanged. The historical measurements below are not results for the new source.

Source `771e81cb954a84e90cb0be64508cf77c31c49f37` contains these corrections:

- The existing address-field owner excludes a known party-role qualifier before
  the colon from the value. A BUSINESS heading alone no longer exempts a city:
  the bounded value must have an identifier shape. Numeric/mixed identifiers and
  uppercase delimited codes remain supported; bare alphabetic IDs and uppercase
  place/code ambiguity still need corpus assessment.
- In the SM composition, primary NLP owns organization detection; supplemental
  Slovnet retains persons/full-name grammar and locations. This is native
  recognizer composition, not score adjustment or relabeling. NoOp artifacts
  used for isolated JSON keys retain all Slovnet entity types; removing their
  organization detection would regress the accepted structural-key contract.
  The default legacy Slovnet backend keeps all its original entity types.
- A broad Slovnet PERSON over a slash pair is discarded only when two separate
  spaCy PERSON results have the exact outer endpoints and the sole intervening
  source is whitespace/slash. The separate original results remain untouched.
  Lone candidates, partial witnesses, prose and known Session literals retain
  their original treatment; no participant identity is inferred.
- Existing native Natasha/Yargy address facts admit structural premises with
  numeric or letter values and agreed adjective/noun building descriptions.
  Unnumbered facts cannot anchor a cluster. Existing address context, source
  coordinates, structured anchors and paragraph/semicolon boundaries remain
  responsible for acceptance; an arbitrary prose tail is never joined.

One bounded Linux unit invocation ran **124 tests, all PASS**: complete
`test_source_fields`, `test_detection_rules` and
`test_ner_field_boundaries.SupplementalEntityScopeTest`. This exercises the real
Natasha extractor, prior RF/address/source contracts, new field and slash
boundaries, native NoOp behavior and the supplemental scope contract with fixed
external decoded NN output. It does not load neural weights, measure recognition
quality or qualify actual API latency. No third NER, dependency or service was
added. The earlier incorrect flat staging layout failed Session imports; that
failure was retained and the corrected run used the actual repository layout.

Private evidence: `source-units-20261205-125632.private.json` and its full log,
with exact nine-file SHA-256 bindings. Native unit
`goal623-source-units-20261205-125632` exited 0; unittest time 20.238s, service
runtime 29.679s. Limits were 1 GiB, one CPU, swap 0, 96 tasks and 90 seconds,
with network restricted to AF_UNIX. MainPID=0 and staging removal were confirmed;
the Windows managed owner also completed with cleanup confirmed. The limit is
not a measured minimum RAM requirement. No production/API change occurred.

## Actual measurement of the changed source on seen v5

Run `70bb3ebd555444718f87a665a2946b4a` executed the changed native Flask
candidate and the actual guardrail/Session replay with the unchanged scorer.
The original v5 input and its first independent FAIL remain unchanged. This
subsequent measurement is **seen-v5 PASS**, not independent generalization.

| Requirement on this set | Actual result |
| --- | ---: |
| Complete sensitive values | 122/122 |
| Complete identity values | 71/71 |
| Labelled requisites/contacts | 51/51 |
| Extra ordinary alphanumeric characters | 30/4002 = 0.749625% |
| Changed ordinary controls | 0/87 |
| Cross-subject markers | 0 |
| Exact restoration | 9/9 documents |

All 10 addresses, five locations, 33 persons and 23 organizations are fully
covered. Four non-address marker-type differences remain: one city has a PERSON
marker, one BIK and two emails have ORGANIZATION markers. Privacy coverage does
not demonstrate correct role reasoning; actual model-role utility is still open.
All 30 extra characters belong to Slovnet PERSON results. The saved trace does
not identify their internal NN versus name-grammar origin.

The earlier capture was reused because the four gateway source files, image,
input and scorer are identical, and this one-turn route completes all detector
requests before any Session token is created. Native DTOs cannot change those
captured request bodies. The new native phase observed all 55 texts, 577
before/after span records and 13 recognizer entries. The observer calls the
original enhancer once and returns its original result. Replay still executes
the current Session and DTO path; a request mismatch would stop the run.

Native time was 16.022s, CPU 16.014s, startup 2.620s and process peak RSS
811048 KiB (792.039 MiB). These are not API p95 or minimum RAM requirements.
The systemd memory-peak value was inconsistent with process RSS and is not used
as a real cgroup peak. Replay resource peaks were not established. Both native
and replay stages were removed; the unit was inactive/dead with MainPID=0 and an
empty cgroup, replay container absent, and managed exit 0 with cleanup confirmed.

Bindings: native result `e655601a14981792d14b026e02e8eb98ab2378d63bb39e1789514c5a74d2c665`,
actual Session/scorer result `ac78e57f68927ba72f604c08ea64e46fce0fe88887551dfd3d7b9c79f051fae6`,
window receipt `3492329261f4cc88f33017951dd507752369e1c84243797776b4ad5e90a45541`.
Native six-file closure is the same as the 124-unit source above; unrelated
Office/catalog commits did not change it. No model installation, full asset
rehash, third NER, API deployment or feature activation occurred.

Before v6 inference, its numeric JSON requisites required measurement as numbers;
converting them to strings or omitting them would narrow the contract. Numeric
projection and strict typed restoration were addressed before that first run.

A separate actual guardrail/Session probe confirmed a typed JSON defect in the
existing gateway source: three sensitive integer occurrences returned as strings,
including after checkpoint/resume. A number and a string with the same digits
shared one marker, so a global marker-to-type guess cannot repair both. Ordinary
price/amount/bool/null values retained their types. Execution completed and owned
resources were removed; the product verdict was FAIL. The first fixture attempt
omitted its mock HTTP client's Bearer header and stopped before masking; it is
retained separately and is not product evidence. A corrected private projection
measures numeric source intervals and keeps the strict typed roundtrip failure.
At that diagnostic stage no v6 inference or production change occurred. The repair belongs to the existing
gateway/Session owner; detector data types and acceptance thresholds stay fixed.

The numeric repair is now integrated locally at
`c7145377e72295f4f7f25ca81ad427e4cfbc1173` after a focused native acceptance.
Existing Session values/kinds hold issued `|jint`/`|jfloat` occurrence forms with
the same entity base/HMAC. An unissued form/base fails closed; ordinary strings
and numeric values remain distinct. A sensitive interval in a real JSON number
protects that atomic scalar; no partial orphan markers are issued. Detector
transport remains `str(number)` plus its immediate field context. Plain text and
keys remain strings, complete JSON values regain their original numeric type.
The existing encrypted checkpoint and known-value owner are reused.

All 27 local actual Session tests passed. Native run
`8e85ebb47ace43109ca30eda0220340a` in the existing gateway image executed ten
actual guardrail tests (12.207s, OK) and the strict echo/checkpoint/known-number
probe. Root read the retained outputs: decoded roundtrip, checkpoint roundtrip,
shared base, distinct issued numeric occurrence, known-number recovery and
ordinary types were all true, with no mismatches. Result SHA-256:
`1b4b8e3d22d5e16b9eac4d2413a31e0279a666c0d2de5f2c316ed4fd0ee432c8`.
The container and owned stage were removed. This is focused acceptance, not a
fresh corpus, provider-role, browser or API latency result. Concatenated freeform
assistant text deltas retain text semantics; typed restoration is established for
complete JSON values, completed Responses snapshots, collected function arguments
and the verified client-return path. No custom stream parser was introduced.

Native guard/context/detector bytes match canonical. The probe's morphology
file differs only by CRLF versus canonical LF; normalized bytes and Git blob
match exactly. The six detector-service files are unchanged by this numeric
repair. The first independent v6 above used a new capture and the corrected strict
numeric projection; the earlier v5 result remains bound to its old source.

## Historical composition and measurements

**Independent v4 acceptance failed.** This report records the candidate published
at `43b9c7ffadaafda345c363e8f46fece1cc4cd41d`; its seen-v3 PASS is development
evidence. The [fresh failure and subsequent bounded field corrections](GOAL623_FRESH_V4_FAILURE.md)
take precedence for the current acceptance status. Feature activation stays OFF.

The source candidate is based on canonical `8c217906a916e4f6f8acfed9e09149f43ae6c039`.
It carries the changed SM path qualified at runtime source
`3a308b868d1d6c5ed5b308eb56ff86e717eb414e`, preserving the canonical saved-history,
Research, Office and response-carrier work. It is local source delivery, not a
production change or complete quality acceptance. Feature activation stays OFF.

## One existing owner for each operation

`app.create_app` selects `create_spacy_analyzer(existing_model_dir,
"ru_core_news_sm")`. One Presidio Registry retains the existing Slovnet/full-name,
RF/contact, field and address recognizers alongside the native spaCy engine.
The native NER labels, offsets and scores are unchanged. Source-field clipping
precedes ordinary document-ID exclusion; table cells and decoded field context
keep their own source boundaries.

The existing guardrail structural projection supplies `source_kind="json_key"`
only for dictionary keys. DetectorClient preserves that origin in batching and
the authenticated `/analyze` contract. The SM endpoint uses the native loaded
NoOpNlpEngine artifacts for isolated keys; its same recognizer Registry still
runs Slovnet/FIO/RF/known literals. Text defaults retain full NLP. A user field
named `source_kind` cannot confer that structural origin or an exemption.
An older detector rejects the added field, so gateway and detector source must
be released together through their existing deployment owners.

SourceFieldContextEnhancer generates exact case/whole-word potential-name
occurrences only after a complete actual ORGANIZATION with a legal form and
paired source quotes in the same source text. Full cores and first/last words
use the stock known_value_recognizer. Different complete anchors sharing a
candidate cannot choose an identity. Fully covered raw spans remain unchanged.
There is no POS gate, stemming, participant merge, role inference or catalogue
of gold company names. Uppercase ordinary uses may become extra masks and count
against the unchanged 1% budget. Unseen generated aliases are never persisted;
actual protected literals retain the existing Session.token/known-child recovery.

The historical optional GLiNER/ONNX code, classes, tests, dependencies and backend
selector are excluded from this delivery. No new Transformers path is included.
The new spaCy model selector accepts only `ru_core_news_sm`; the experimental
unqualified LG selection is excluded without changing the active SM path.
Existing unrelated backend code from the canonical base is preserved.

## Runtime inputs and existing deployment contract

| Owner/input | Qualified selection |
| --- | --- |
| Requirements | Existing `services/anonymizer/requirements-spacy-candidate.txt`, including the existing base requirements |
| Packages | Presidio 2.2.366; presidio-ru-recognizers 0.1.0; spaCy 3.8.18; thinc 8.3.14; ru_core_news_sm 3.8.0; Slovnet 0.6.0; Navec 0.10.0; NumPy 1.26.4; Natasha 1.6.0; pymorphy3 2.0.6; Flask 3.1.2 |
| Factory | `app.create_app` -> `create_spacy_analyzer(ANONYMIZER_MODEL_DIR, ANONYMIZER_SPACY_MODEL)` |
| Candidate environment | `ANONYMIZER_NER_BACKEND=spacy`, `ANONYMIZER_SPACY_MODEL=ru_core_news_sm`; model directory, bearer, CA and gateway mapping secret remain with existing protected environment owners |
| Default selection | Existing `slovnet` default remains; this source does not switch a deployed selector |
| SM wheel | Existing pinned official wheel SHA256 `69978d47b43e2c4f329bebdb155e8e9d3861bba1a58ba25551419dae7d7e07fc` |
| Installed SM tree | SHA256 `385631fbbff0796b3413929b7da70cdf797136756e4e5f3a752948338d9f3768` using the retained sorted relative-file manifest, excluding __pycache__ |
| Slovnet asset | `slovnet_ner_news_v1.tar`, 2,385,920 bytes, SHA256 `16c3343a6572ddf0e2b2fc1923113de15a7f5ca5bde90e780dd590418665603e` |
| Navec asset | `navec_news_v1_1B_250K_300d_100q.tar`, 26,634,240 bytes, SHA256 `f07270833d78523edc5781538d67038e95b43975e4a7ae757c693b687f9cbfca` |

The actual inference caller reused the qualified read-only-mounted environment
and model assets; its `model_manifest_verified_this_run` is false. A separate
read-only post-run file-hash/package-metadata snapshot confirmed the tree and
asset hashes above, without importing ML packages or loading models. This is
post-run identity evidence, not a claim of an in-worker pre-load hash check.
No installation, download, shared-environment write or additional inference ran.

## Observed development result, 2026-12-05

Managed run `08fc36dcf0de4f28b26c69427ad1b094` ended exit 0. Admission epoch
1796453765, one deadline 1796453945 (+180 seconds), local TTL 240 seconds.
The unchanged captured 29 native Flask requests/52 texts, two native key-origin
pairs and one direct 5k diagnostic completed. Exact native DTOs then entered the
existing HTTPX transport replay and actual guardrail/Session/scorer.

| Measure | Prior POS-gated 765287c8 | Actual high-recall 3a308b86 |
| --- | --- | --- |
| Fully hidden values | 131/134 | 134/134 |
| Identity values | 90/93 (96.774%) | 93/93 (100%) |
| PERSON / ORGANIZATION / LOCATION | 50/50; 30/33; 10/10 | 50/50; 33/33; 10/10 |
| Labelled RF/contacts | 41/41 | 41/41 |
| Changed marked negatives | 0/67 | 0/67 |
| Extra masked alphanumeric characters | 29/3948 (0.73455%) | 29/3948 (0.73455%) |
| Wholly missed subjects / cross-subject marker conflicts | 0 / 0 | 0 / 0 |
| Exact roundtrip | 9/9 | 9/9 |

The gains are the three previously missed short ORG occurrences at doc02
775:782, doc07 421:429 and doc09 773:779. No previously fully covered occurrence
was lost. Of 33 covered ORG occurrences, finalized marker kinds are 21 ORG,
10 PER and 2 LOC; the prior 12 wrong-kind diagnostics remain. Marker coverage,
zero observed crossing and exact restoration do not prove external model role
understanding. This result is on seen-v3 after development, not fresh holdout,
actual HTTP/API latency, user utility or complete product acceptance.

Native hard limits were 90 seconds, 2 GiB, 2 CPU, PIDs 128, swap 0 and AF_UNIX.
The actual worker reported `/proc/self/cgroup` under its exact unit,
memory.max 2147483648, cpu.max `200000 100000`, pids.max 128 and cgroup peak
716685312 bytes. Factory startup was 2.56944 seconds; the single 5k control was
0.551085 seconds with its trailing email fully covered. Process peak RSS was
810848 KiB; native unit elapsed/CPU was 18.207/18.192 seconds. These are not
p95/HTTP/25k/concurrency measurements. Session replay used at most 60 seconds,
512 MiB, one CPU, PIDs 96, no network and no writable root filesystem.

Cleanup confirmed native MainPID 0, empty ControlGroup, inactive/dead, removed
owned source stage, replay remaining code 0 with empty output and removed replay
stage. The managed heavy run was absent from subsequent status. An earlier local
attempt `538978426a0a4b18b3976f6e895b7eba` failed on an input path before SSH,
admission or inference and ended with confirmed cleanup. Its corrected input
used the retained v3 artifact; no measurement was repeated.

## Evidence bindings and delivery sequence

Private artifacts remain under the main checkout's `local/goal623-stage1/`:

- `quality-native-sm-org-potential-dry-*`: accepted 61-case NoNN/conditional replay; not repeated in this window.
- `quality-native-sm-org-potential-native-quality-receipt.json`, SHA256 `5c2fcdf9f7127a1d98a31a6e772d55b3cd6f02700e1edc21e746fe09d8e22c7f`.
- `quality-native-sm-org-potential-native-analysis-result.json`, SHA256 `5236c07ef1b676d50f8c1bf094431f241522c81333e229055694d20683d0dcbb`.
- `quality-native-sm-org-potential-native-replay-role-receipt.json`, SHA256 `1d27ea8241a162b7581d0f15e0d79d318b20941849b1eb69e4d175a3449e824c`.
- `quality-native-sm-org-potential-native-replay-role-result.json`, SHA256 `7d2debaf8e2987dc3bfd843c7804aceab9527f78fd66741b758fad23ddfa655b`.
- `quality-native-sm-org-potential-assets.safe.json`: read-only post-run hashes/versions.

Unchanged input SHA256:
`4c5f02e6521505944046122df3525540526f4e65b4fa08f1d7eb402b75f56878`;
captured request SHA256:
`99c46cf3a17f527265bec8b3b6a608eaec8f90d45721a2e1c82cfaf06ea45531`;
scorer SHA256:
`ff8707ac8f1eed5c5cf904ab7bfab678523c903f9cfd25b3911828d137f98e22`.
Native caller SHA256:
`ab67345a6369237e7a48416ed490c00c50bb65ba2e91eaad45f69e41a2e4384a`;
replay caller SHA256:
`3f086e22249c656aba2ca42788bdb9858d98a51f08746d605ba6848295b40cb6`.

The delivery is a compact projection, not a merge of the historical experiment
branch. Dependency order is c759427e -> fda4a7d5 -> 75ca0250 -> 08f47513 for
SM composition/field boundaries; only the SM app factory-call hunk from
69064bb4; e8b314e2 -> 1961c238 for structural origin and NoOp initialization;
40519c8a -> 765287c8 -> 3a308b86 for source-local potential masks. The source-kind
guardrail patch is applied onto canonical 8c with a clean native three-way merge,
preserving newer canonical receipt/recovery logic. No optional GLiNER hunks are
included. The supplied delivery commit contains the assembled result; consumers
should use that commit rather than cherry-picking the experimental lineage.

Local assembly checks compiled every changed/new Python file without loading
dependencies and confirmed the active SM app/detector AST against the qualified
source after removing only GLiNER code and restricting the unused LG selection.
Field/API/DetectorClient sources and the four affected guardrail methods
`detect_many`, `_mask_many`, `_strings`, `_mask_spans` match the qualified path.
Address code, base/SM requirements and test_detection_rules stay canonical.
The assembly did not rerun the accepted inference or 61-case NoNN check. The
minimal tree excludes two GLiNER-only cases. On the integrated canonical source
`bbc54252ff68742ba98c3790717ac7debec8ed38`, all remaining 59 test-method ASTs
and the field-context AST match the accepted source; that evidence is reused.
The native app path and its two actual key-origin pairs retain the source
equivalence described above. The model-loading `test_api` suite was not rerun.

The newly integrated gateway boundary was checked directly with the existing
`test_key_origin` suite: 3/3 PASS in 15.811 seconds, managed run
`2bf2d1b098834a05bc5f7ad4ab70089a`. Exact source was mounted read-only into the
existing gateway image `551f9c61b6d501a2a6e391e2a26eee0052857fdc633bbc30f2fce569ad6dbf9c`,
with network none, 512 MiB, one CPU, PIDs 96 and a 30-second hard timeout.
No model, capture or inference ran. The exact container was absent and its
owned source stage removed; the managed run ended exit 0 with cleanup confirmed.
Private result SHA256 is
`ed9becf95b6366c0d8146d8acae4490e8e8fc73bcc6044647fffaca3accd4b78`;
the 59-case source-reuse receipt SHA256 is
`937a2e165826332bfdb5354236d6ffef5d60b89b99e3008a3e6579f9fa693ae7`.
The required Active CI also includes the detector-rule and full gateway suites;
its result must be bound to the published integrated revision.

## Required next acceptance

Freeze the assembled source/environment/assets and independently authored new
holdout before one bounded native qualification. Keep 98% identity, 100%
labelled RF/contact, unchanged negatives and <=1% extra; inspect omissions as
well as hidden spans, role/participant utility and exact restore. Do not tune
the frozen holdout after looking at model results. Next, qualify the selected
runtime through actual authenticated HTTP and the intended gateway route, with
bounded warm/cold 5k/25k p95 and agreed concurrency. The one diagnostic above
does not meet that requirement. Required active-ci and the affected route checks
belong to the integrated candidate. No fresh/model/p95 job is authorized by this
report, and no production selector, shared environment or feature state changed.
