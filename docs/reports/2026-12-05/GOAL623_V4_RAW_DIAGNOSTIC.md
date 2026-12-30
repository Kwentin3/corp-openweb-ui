# Seen-v4 diagnostics and subsequent source corrections

**Current independent acceptance remains FAIL:** the [first v5 measurement](GOAL623_FRESH_V5_FAILURE.md)
takes precedence over the seen-v4 development PASS below.

## Later seen-v4 gate PASS, not independent acceptance

Source `529170ae4fff755c2fb208f6527171219fe3ccb1` adds a sufficient native
finite-verb to infinitive clause boundary after a physical newline, retaining the
complete current FIO fact, exact shorter raw-PERSON witness, known-value and
longer-name protections. Four affected NoNN methods passed in run
`fdf810338274403eb5e75334ba776e15`; old suites were not repeated.

Actual changed-source run `5a6d26e813a94b0db8b58afc869fdbba` then measured
136/137 sensitive values, 94/95 identities (98.947%), 42/42 labelled values,
29/3124 extra letters/digits (0.92830%), zero changed hard negatives, zero wholly
missed subjects/cross-subject intervals and 9/9 exact restorations. The same
actual spaCy PERSON object changed only its end, 162:192 -> 162:186, with its type
PERSON and score0.85 unchanged. Five ordinary letters stopped being part of the
name; no model label/score or frozen annotation was changed.

The remaining29 extras comprise25 from Slovnet/FIO (greeting9, city-to-role16)
and4 from spaCy (ordinary material noun). One untyped-caption city remains
uncovered. Three covered values retain wrong marker kinds (city->ORG,
city->PER, company->LOC), all matching Slovnet output. These remain explicit
for model-role utility. Further precision changes stopped after this numerical
gate PASS; it is development evidence, not a guarantee for other documents.

The input/scorer/capture, pinned existing assets and bounded observer were
unchanged; no new capture, old tests, model pair or 5k timing ran. Private native
result SHA256 is `c8273dced9acc46cd93cf714fbb8bac012b782fa2716d17bab6b5fdf92457e6e`;
actual Session result is `74018e35f811267225bbd7faf272247c382f7b9260d162eed9b26086dd18cde8`.
Native and replay units/containers/stages were cleaned exactly. Native process
RSS811428KiB/startup2.625s is not HTTP/API p95 or minimum hardware evidence.

## Prior selected aggregate: quality FAIL

Run `0314f2e5be424db68318e7220deaf4d6` measured canonical
`a5c03161ad093bfeaceeb846a08eaf3d3fd5ab82` through the actual selected native
SM+Slovnet app, exact DTOs and actual guardrail/Session replay. It reused the
unchanged v4 input, gold, scorer and original 27 requests/51 texts; all four
gateway source byte pins matched the capture. No new capture, tests, key-origin
pairs, 5k timing or model selection ran.

| Measure | Actual selected result |
| --- | ---: |
| Fully hidden sensitive values | 136/137 |
| Fully hidden identity values | 94/95 (98.947%) |
| Labelled requisites/contacts | 42/42 |
| Extra ordinary letters/digits masked | 34/3124 (1.08835%) |
| Changed marked negatives / wholly missed subjects / cross-subject markers | 0 / 0 / 0 |
| Exact roundtrip | true |

The 1% extra-mask threshold fails. No activation, permanent API selection or
fresh acceptance follows from this result. This is now a seen development set,
not an independent holdout. Provider role understanding, actual HTTP/API p95,
ordinary-user and whole-GOAL acceptance remain unproven.

The unchanged opt-in raw observer retained 51 before/after observations,
785 span records and 13 actual Registry entries. Decision-process logging
remained off; private evidence contains the snapshots. Native execution was
bounded to 90 seconds/2 GiB/CPU2/PIDs128/swap0/AF_UNIX; sequential Session replay
used 60 seconds/512 MiB/CPU1/PIDs96/no network, under one shared 180-second
deadline. The native unit had PID0, an empty ControlGroup and inactive/dead state;
both owned stages and replay resources were removed. Managed cleanup was
confirmed. Measurement completion is not quality PASS.

| Selected private evidence under `local/goal623-stage1/` | SHA256 |
| --- | --- |
| `quality-native-v4-selected-native-quality-receipt.json` | `efc0fcd27a36e03806f2bbc9fc6a66e46ba3c12cf72a9ddc3a9b2370994e4947` |
| `quality-native-v4-selected-native-analysis-result.json` | `008427a40856af6fa2802d87de4c864fb18ebbf9caaa2e61990726d6567a319d` |
| `quality-native-v4-selected-replay-role-receipt.json` | `62750693e238a8783d0df22e4e1334c98caaf008cc88a298660ab70f90447720` |
| `quality-native-v4-selected-replay-role-result.json` | `b1825c9bd2468496e8cd433551f4e1123fee1123891e204fa00651277c151494` |

## Earlier boundary-fix diagnostic

Source `73e34a774c3665699b05b9b3d43765ca0b160b21` contains the accepted two
general field-boundary fixes. The original independent v4 FAIL remains retained;
this changed-source rerun is **seen-v4 diagnosis, not fresh acceptance**. Corpus,
gold, hard negatives and scorer arithmetic are unchanged.

One run `b97b86c777fd4616b015faa0f3e6a26d` reused the source/image-bound 27
requests/51 texts, ran the actual native app once, and replayed its exact DTOs
through the actual guardrail/Session. Result: **123/137 full values, 87/95
identities, 36/42 RF/contacts, 132/3124 extra (4.22535%), four changed hard
negatives, zero cross-subject intervals and 9/9 exact roundtrips. Quality still
FAIL; the candidate is not viable.** Three contacts/requisites recovered; the
original cross-party field interval disappeared. No API/p95 or external model
role-understanding claim follows from this run.

The opt-in observer in the existing private caller copied metadata/offsets before
and after SourceFieldContextEnhancer, called the original method once and returned
its same output object. Its boundary is **after native per-recognizer context**;
it does not separate neural and FIO-grammar steps inside SlovnetRecognizer. The
actual Registry IDs resolve names/classes. Native decision-process logging stayed
off; span snapshots contain offsets/types/scores/metadata, and no originals were
printed to ordinary logs. There were 51 observed
texts, 757 before/after span records and 13 registry entries, below the agreed
51/4096 limits. Same-object types and scores did not change across this enhancer.

### Actual attribution of all 132 extra characters

| Exact selected final API span owner | Extra letters/digits |
| --- | ---: |
| SpacyRecognizer | 43 |
| SlovnetRecognizer, including its native FIO adapter path | 88 |
| SignedFieldRecognizer: numeric continuation into the next prose line | 1 |

These are metadata-derived owners, not guesses from score0.85. Across all
post-context candidate spans, 43 extra characters have only spaCy coverage,
78 only Slovnet coverage, 10 both, and one only SignedField coverage. Thus the
selected-owner table is not an ablation estimate. The 13 new source-literal
KnownSourceValues spans contribute **zero** ordinary extra characters here.
The four changed hard negatives are one document ID selected from spaCy and
three order IDs selected from Slovnet; they were already raw candidates, not
created by the literal helper.

### Attribution of the 14 remaining incomplete occurrences

- Eight have no positive candidate before this global enhancer: two city
  occurrences, two explicitly declared initialisms, and four RF values
  (KPP/OGRN/BIK/passport) under unsupported spaced/OCR headings. The installed
  pure OGRN validator also rejects that retained value; native context boosting
  cannot resurrect a validation-rejected candidate or create a missing match.
- Three full addresses are already partial before the enhancer and retain the
  same covered characters afterward: native parts do not include their tails.
- Two accounts have complete BankAccountRfRecognizer candidates before the
  enhancer and are removed by its required local bank-field policy. Their
  spaced/OCR or inline-dash declarations did not produce qualifying fields.
- One city is present only inside overgrown PERSON spans from **both** models
  across a table-cell boundary. The field owner correctly clips those spans to
  the FIO cell; the city cell remains an untyped boundary with no separate city
  result. Undoing cell isolation would hide the city under the wrong person.

Across all observations the field owner removed four spaCy, two Slovnet and two
bank-rule objects; it changed coordinates of two Slovnet and one spaCy object,
and added 13 source-literal objects. Detailed source offsets, object links and
all overlaps remain private. The evidence points to incomplete local declaration
semantics and precision problems in the existing recognizer composition, not
proof that another NER layer will solve them. No further policy was changed.

### Subsequent RF and explicit-location corrections

Canonical `431c77b4dac5d1bd7ee82044df8ca603fcd517b2` adds equivalent printed
RF headings, strong sensitive inline-dash declarations, explicit city/город
fields, a colon in the existing address introducer, and whole-token numeric
continuation. Original values and offsets, validators, models and scores remain
unchanged. This is the existing field owner, without a name/value catalogue.

Changed-owner run `9d1d68223ac74961bab8b33eaa07d65d` executed 67 cases:
66 PASS and one test-import error. The package-level checksum name was shadowed
by its submodule. Only the test import was corrected to its native owner;
focused run `499bddffda6f482bbd174a530c2aa54d` passed that one case. Evidence is
66 accepted cases plus one corrected PASS, not a green rerun of all 67.
Both exact units and stages were cleaned. No NN inference followed this change.
Focused result SHA256:
`51dfc6feb0a5041b95f826af1dabc6d977c696c04a5a99bac2871d18e12296f8`.

On the unchanged seen input, source declarations changed from 0 to 6/6 targeted
RF fields, 0 to 1/1 typed table city and 0 to 1/3 partial-address fields. These
are declaration checks, not final app/Session coverage. The two other address
tails remain open: native AddrFact returns city/street/house, without their
room/unit meanings. The latest actual quality result remains the FAIL above.

A separate grammar-only experiment used the public native Natasha branches on
51 observed texts and 12 independent controls, with no NN model or inference.
The strict-LAST alternative retained the salutation error, lost true-name
coverage and added extras. Its inputs contain helper-generated PERSON seeds,
so this is not an engine ablation. The current name adapter is retained;
adding surname validators or changing scores is not justified by this result.
Run `509d7fc2243a4a2c8958a1b57014cdf0` ended exit 0; its native unit and stage
were cleaned. Result SHA256:
`2d61a4e744d6cf0a07a4f8a79cec5ef59ec54f8d8b4143e8a4e9528b1b6ae49e`.

Canonical `9130fe04` subsequently extends the existing Natasha address owner
using native `ADDR_PART`, `ADDR_VALUE` and `Room` facts for помещение, склад and
секция. There is still one extractor. These parts can extend an already qualified
address cluster; they cannot establish an address from isolated units, an amount
or an index. Field and prose boundaries remain in force.

Run `8e300e8a60b64496983c64294b01ef4b` passed all 12 focused native grammar
cases, including existing office/apartment parts, exact Unicode offsets, the
three added meanings and ordinary-text/cross-field negatives. No neural model,
full app/Session quality replay or fresh acceptance ran. Product source SHA256 is
`365652c6991d70b160a1b57ddcf81d63cbffd4ce217f7ab05956d56bc11c6f47`.
The native unit was inactive/dead with PID0 and an empty ControlGroup; its owned
stage was removed. Receipt SHA256:
`35a993d754bb21737450e602c91b5c92714e73603fb9f55b11c0af69209e5153`.
The latest measured quality remains the FAIL at the start of this report.

Canonical `b41df942` subsequently bounds unambiguous document/order/contractual
metadata in the existing field owner and preserves known source literals before
all structural exclusions. In particular, actual server-owned `KnownSessionN`
results use short PER/ORG/ACC kinds: treating only LITERAL as known could discard
an already known account under an order key. The regression exercises the actual
Session -> Flask `/analyze` -> native Presidio literal path, with the neural
factory replaced by the existing NoOp analyzer. Legal-company prefixes and
typed sensitive values retain priority. Name-grammar checks reuse the loaded
grammar only in affected line windows; a clipping decision additionally needs
an exact shorter native PERSON witness and an independent verbal sentence.

Run `790b464d9efd4e6a8968b2293d5a9019` passed all 71 changed-owner cases.
The preceding run `5b43bb9bbc94436c8efcbfe7f71be5f1` stopped before unittest
because `/usr/bin/time` was unavailable. That measurement prefix was removed;
its completed source-only probe was retained and reused, not repeated. Native
PID0/empty ControlGroup/inactive-dead, stage removal and managed cleanup were
confirmed for both runs. Corrected receipt SHA256:
`23e9bc0440ad3f2b488cbdd8eae3a64fe9a699dc77eea2067511b90bb01396e4`.
The source-only probe adds five metadata, four document-header and four order-ID
intervals on the seen documents; typed-field counts are unchanged. These counts
are not a quality measurement. No NN or app/Session quality replay followed;
the last measured FAIL still applies.

Canonical `289590bb` adds only a source-backed place/date repeat: a complete
native CITY fact from an already accepted address cluster can supply the exact
city literal in a standalone `city, DD.MM.YYYY` line elsewhere in the same text.
The address part pass is reused. Literal helper metadata is not returned; the
registered address recognizer retains ownership. Typed sensitive values,
unknown captions and ordinary prose do not acquire a location exemption.

Run `2c6c938eae1d42489739b5297fe45277` passed all 11 new NoOpRegistry cases,
including actual registered ownership, source offsets, forward/backward anchors,
multiword cities, spelling differences, ordinary homographs and typed-person
boundaries. It used field source d6809d82 (before the precision changes), not a
new integrated app/Session inference. Old 12 room cases were not rerun. Exact
native unit/stage and managed cleanup were confirmed. Receipt SHA256:
`022835c9003f704c177aa203611de069a34cd648a5902821293c8b0be51ff598`.
One city under an untyped caption remains without new source authority; this
rule does not attempt blanket propagation into unknown fields. The independent
quality threshold and the last measured FAIL remain unchanged.

Canonical `a5c03161` then adds explicitly declared company abbreviations through
the same document-local native literal helper. Both the first complete qualified
legal-company declaration and a later bare known full core can declare a literal;
the declaration and later exact uses are protected in the first outgoing request.
There is no inferred-initials catalogue, identity merge or cross-document alias
state. Run `13b74e0e17704c50ba0816ca7ec4da36` passed the 12 helper-owned cases;
accepted precision71 and old address cases were not repeated. Exact cleanup was
confirmed. Receipt SHA256:
`e385b92c0236f8f24c427a8e2c522504220cb5d82a645bec1bebcd55cf0099c2`.

The compound-ID exclusion applies to new source candidates only. Once a literal
is known to Session, native word-boundary matching can still protect its prefix
in a later compound ID. The regression records those ordinary characters as
EXTRA; it does not claim end-to-end ID preservation for that collision.
A pure Razdel probe of the retained name/newline case found one sentence at
0:256 and no new sentence at 187. Thus the strict current PERSON guard cannot
remove those five prose characters; no spaCy POS or new quality inference was
claimed by that probe. The aggregate above is the actual combined measurement.

### Execution and bindings

Admission1796457492, deadline1796457672 (+180 s), local TTL240 s. Native limits
90 s/2 GiB/CPU2/PIDs128/swap0/AF_UNIX; observed16.556 s, peak process RSS811100 KiB.
Replay used the existing qualified760609 image, 60 s/512 MiB/CPU1/PIDs96/no network.
Native MainPID0/empty ControlGroup/inactive-dead, replay remainingempty and both
owned stages removed were confirmed; no heavy process remained. No capture,
accepted tests, key pairs, 5k diagnostics or model trials were repeated.

Input SHA256 remains
`acaaffb8b04e1c19ee5d67fe82f84baf128acae769d4414314cd8ace104c8fc8`;
scorer `ff8707ac8f1eed5c5cf904ab7bfab678523c903f9cfd25b3911828d137f98e22`.
Native caller `0461422aa9232e6da6229b2a93bc1c224a673fd8d65d3af3aa3248d04a6ef26d`;
observer block `74636f08f51f549910795d88ccdf60993b17c578776df482552e1ef49ced8127`.
Removing only the opt-in option/validation/observer branch reconstructs the exact
previous caller bytes ab67345. Gateway replay caller remains be9b9b1.

Private artifacts under `local/goal623-stage1/`, SHA256:

| Artifact | SHA256 |
| --- | --- |
| Native receipt | `17472617b8022865396228121bb7d611705c1d822eac76ea44978c97868e6071` |
| Native DTOs and before/after metadata | `8987cbdb1f4e6c8d631fbbb6367592c345a6d01c1975ad7329e840e6b02dbe43` |
| Actual Session replay receipt | `8c5c2bcbb210b0b3df9f63fdb0716cecf2944dbd4c7b087dcda67534e6426e42` |
| Actual Session quality result | `5b7c0e59dcb83fc6b8244385293ccbcb585f2cc37ffc81400ff37fc7b4c1a751` |
| Per-owner attribution and all remaining failures | `052be4b70ccdd8d818d9aae4b62ece90e8f4096a4cdcdf1a9b269797a9fafc40` |
