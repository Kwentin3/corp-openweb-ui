# GOAL #623: independent v4 quality FAIL

The later [seen-input diagnostic and RF/field corrections](GOAL623_V4_RAW_DIAGNOSTIC.md)
retain this original independent failure; they do not replace it with a fresh PASS.
Corrected source later met the numerical gate on the same seen-v4 inputs. The
[new independent-v5 gate](GOAL623_FRESH_V5_FAILURE.md) failed; activation remains
off. Neither result replaces this original independent-v4 failure.

The canonical SM+Slovnet candidate **failed the independently authored frozen
v4 quality gate**. The earlier seen-v3 development PASS does not qualify it for
production. Nothing was deployed or enabled as part of this qualification.

## Exact scope and result

Source: `43b9c7ffadaafda345c363e8f46fece1cc4cd41d` (product state bbc54252).
Frozen input SHA256:
`acaaffb8b04e1c19ee5d67fe82f84baf128acae769d4414314cd8ace104c8fc8`.
The nine documents contain 137 sensitive occurrences: 95 identity occurrences,
42 RF/contact occurrences, and 62 hard negatives. Before any inference, the owner
corrected two ordinary-word negative annotations without changing source texts
or sensitive gold; these words remain in the ordinary-extra denominator. The
earlier annotation candidate is retained privately. No annotations, acceptance
thresholds or scorer arithmetic changed after seeing v4 output. Subsequent
source corrections are reported separately from this original frozen result.

One managed run `73e2b7ac8e94424e81193695e91b18b3` executed native guardrail request
capture -> actual Flask app/SM+Slovnet inference -> exact HTTPX transport replay
through the actual guardrail/Session and unchanged scorer. Capture yielded 27
requests/51 texts with original source unchanged and coordinate preflight valid.
This was not a network HTTP/API test, provider/model role test or p95 acceptance.

| Criterion | Actual | Verdict |
| --- | --- | --- |
| Full sensitive occurrences | 120/137 | 17 incomplete |
| Identity >=98% | 87/95 (91.58%) | FAIL |
| Labelled RF/contacts 100% | 33/42 | FAIL |
| Hard negatives unchanged | 5/62 changed | FAIL |
| Ordinary extra <=1% | 194/3124 (6.2100%) | FAIL |
| Wholly missed subjects | 0 | No wholly missed subject observed |
| Cross-subject marker intervals | 1 | Two declared parties share one selected interval |
| Exact roundtrip | 9/9 | PASS; does not establish privacy or role fidelity |

PERSON coverage was 37/37, ORGANIZATION 34/36, LOCATION 16/22. Three identity
occurrences additionally have a wrong marker kind. Coverage, marker type,
cross-subject intervals and external model understanding are separate measures.

## Root-cause groups, without changing the frozen evidence

1. **Field bounds suppress real values.** A model-free trace of the exact
   `source_fields` owner reproduced doc02's outer contact heading jumping over
   its inline phone subheading to the next physical line. The resulting header
   interval is 634:775, covering the actual phone, email and account. The context
   enhancer clips detections within it. A separate numeric continuation admits
   the first OCR-compatible letter of the next prose line; clipping leaves an
   account DTO covering only that letter. This accounts for three RF/contact
   misses and one extra character. It is a source-field bug, not a scorer error.
2. **A declared company value consumes prose and another party.** The same owner
   emits doc09 ORGANIZATION 63:186, spanning two quoted companies, an amount and
   an order ID. SignedFieldRecognizer plus its exact-literal path produces the
   selected score-1.0 span. It causes the one cross-subject interval, 70 extra
   characters and two changed hard negatives. Existing prefix trimming depends
   on a later PERSON and fails on this two-company construction. The authorized
   correction is to bound a typed complete legal/quoted value in the same owner,
   independently of a PERSON, without merging participant identities.
3. **Declaration and native recognition coverage remain incomplete.** Five
   further RF misses are under spaced/OCR headings absent from the field trace;
   the second account in doc09 has no qualifying field. Six LOCATION misses
   consist of three uncovered city occurrences and three partially covered
   address tails. The two ORG misses are explicitly declared initialisms outside
   the existing literal-core/first/last-word rule. These are general input/field
   semantics and ready-recognizer coverage gaps, not a reason to add a catalogue
   of v4 names or one regex per missed value.
4. **Other extra masks lack retained raw provenance.** The remaining 123 extra
   letters/digits occur in final DTOs over headings, role words, business IDs,
   salutation/name tails and ordinary wording. Three changed hard negatives are
   ordinary IDs outside the emitted BUSINESS bounds; the other two are covered
   by the overlong company field above. Raw per-recognizer results were not
   retained, so no particular NER backend is identified from its final score.
   Extra by document is 37,17,18,32,0,0,0,11,79, respectively (sum 194).

All 17 omissions, 15 extra intervals, five changed hard negatives and the one
cross-subject interval are recorded with source offsets in private diagnostics.
Source offsets/roundtrip and actual DTOs agree; no scorer defect has been
observed. Gold remains evidence to review, not an assumption repaired after
output. The two confirmed field-boundary defects are being addressed separately
with model-free representative before/after checks; v4 is now seen, and a later
remeasurement cannot be presented as a fresh acceptance result.

## Bounded field corrections after the failed gate

Canonical `6071e0b2a19704143872a9a31f28f30efcb554aa` corrects the two confirmed
field-boundary defects in the existing owner. An empty outer heading before
an inline child no longer borrows the next line. A complete legal/quoted
company bounds its own value, independently of a following PERSON. No new
recognizer, model, name catalogue, identity merge or mapping owner was added.

Changed-owner native model-free checks passed 61/61: the prior 59 applicable
cases plus two new general regressions. Actual frozen doc02/doc09 field traces
confirm the erroneous outer PERSON interval is gone and the first company is
bounded at 63:81 rather than 63:186. Existing multiline fields, separate parties,
raw types and scores remain covered. The account's extra next-line OCR letter
and all other reported gaps remain explicit. No inference remeasurement or
fresh PASS is claimed after this correction.

Managed run `2b06dc3cf6fa4d31af253ce9127c1721` ended exit 0 with confirmed
native PID0/empty cgroup/inactive-dead and removed owned stage. The model-free
receipt SHA256 is
`93044937895d94e5241b8be8e319275a2af8bcd2ff245feca3db846e45ad3fad`;
result SHA256 is
`577193eb604877281305ff41d4f6e7d303b1b15306eff17050cf880298f49f8e`.

## Bounds, cleanup and evidence bindings

Admission epoch 1796455450, one deadline 1796455690 (+240 s), local TTL300 s.
Capture/replay used the existing qualified image
`sha256:760609a082b2760a9af9b82b8f1efb950ffd528862155bdb937235886f7243a1`,
canonical guardrail/context/detector/morphology source mounted read-only,
512 MiB, one CPU, PIDs96, no network, and at most 60 s each. Native inference
used the existing environment/assets with 2 GiB, CPU2, PIDs128, swap0, AF_UNIX
and at most 90 s. Native elapsed/CPU was 16.620/16.609 s, process peak RSS810520
KiB. These are bounded observations, not API latency or a RAM minimum.

Native MainPID0/ControlGroupempty/inactive-dead, both replay container remaining
checks empty, and all three owned stages removed were confirmed. The managed
heavy run was absent from subsequent status. No accepted components, key pairs,
5k diagnostics, old corpus or model trials were repeated.

The single extra owner trace `f49a0c9a34df4a16a2363fcd7d3d7a7d` ran only
`source_fields` once for each frozen document: no Analyzer, factory, NLP/model or
inference. Limits20 s/1 GiB/CPU1/PIDs96/AF_UNIX; observed9.099 s, RSS431384 KiB.
Its unit/stage cleanup was also confirmed.

Private artifacts remain under `local/goal623-stage1/`; no source documents or
fictional personal/requisite payloads are published here. SHA256 bindings:

| Artifact | SHA256 |
| --- | --- |
| Unchanged scorer `verify_fresh_quality.py` | `ff8707ac8f1eed5c5cf904ab7bfab678523c903f9cfd25b3911828d137f98e22` |
| Native caller | `ab67345a6369237e7a48416ed490c00c50bb65ba2e91eaad45f69e41a2e4384a` |
| Explicit source/image replay caller | `be9b9b1752f22b0f7b1687fd5c05913164401f4b66e1cc259869c090c5a45519` |
| Capture receipt | `856267007763295e02d25539dfac78b0fc1561a7a54aada4bf6b187b25a457fe` |
| Native receipt | `8518e44f8c4d060c1f2a613da298ee5defcccf2e24b9e6c37b7e1768b34dc168` |
| Actual Session replay receipt | `d11efee8367fefc35f3a147cea1013d0073bc9967ad0532a006e6bd6324e67bc` |
| Actual Session quality result | `9f32be6026b6423aba84c188879687ad3e3f00431f3b4273e81dd1ba4319c744` |
| Field-owner trace receipt | `68a3c9b96a1d84f46097b6707349d99cbad606c4bfde655f5d9eb8b28e6e0909` |

Required CI and code regressions are separate from this failed product-quality
gate. Earlier four CI failures were stale nested test-callback signatures after
the structural-origin contract change; repairing those signatures does not alter
or erase this fresh FAIL. Role utility, real HTTP/API/p95, user acceptance and
production activation remain open.
