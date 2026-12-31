# GOAL #623: one small native ORG candidate, source preparation only

The key-origin repair completed its development check, but identity closure
remains89/93, with four incomplete company occurrences and twelve fully hidden
companies carrying PER/LOC markers. This note selects one candidate; no new
weights, package installs, inference, export, rental or production change occurred.

The requested redmadrobot model is **STOP for this gap**. Its pinned
`c802e8cd26f85d1cf920973ea6f83965a0618d63` config has43 BIO labels for21 PII
types, with no ORG head. Its published ONNX derivative names that source revision
and source-weight hash, but preserves the same ontology. It cannot add an ORG
head by mapping person/location predictions. [Primary card](https://huggingface.co/redmadrobot-rnd/rubert-base-pii-ner/blob/c802e8cd26f85d1cf920973ea6f83965a0618d63/README.md),
[config](https://huggingface.co/redmadrobot-rnd/rubert-base-pii-ner/blob/c802e8cd26f85d1cf920973ea6f83965a0618d63/config.json),
[export provenance](https://huggingface.co/lockR/rubert-base-pii-ner-onnx/blob/ea7610b22808c509c0c8b7c7b0f6639c19684d08/export_metadata.json).

Only two alternative model cards/configs were reviewed:

| Candidate | Primary facts | Decision |
| --- | --- | --- |
| LLAIMlegal/ru-legal-ner, `924a4b1912ec6e55a4be959cab215ad8ff32a750` | MIT declared;29,104,563 parameters;3-layer ruBERT-tiny2; real PER/ORG/ADDRESS heads; Russian legal documents | **Selected** for one bounded native test |
| r1char9/ner-rubert-tiny-news, `b5bfb41d74e1d0faa24457c7f5ebae834661b138` | MIT declared;3 layers,312 hidden dimensions; PER/ORG/LOC/MEDIA/GEOPOLIT; Collection3 news | Not selected for this test |

The legal model's training mixes synthetic text and255 real documents. Its
published metrics use an author-supplied boundary helper and a small five-document
holdout; those figures are not our raw-HF acceptance result. Domain relevance
motivates the choice, without promising improvement on aliases or roles.
[Legal card/config](https://huggingface.co/LLAIMlegal/ru-legal-ner/tree/924a4b1912ec6e55a4be959cab215ad8ff32a750),
[news card/config](https://huggingface.co/r1char9/ner-rubert-tiny-news/tree/b5bfb41d74e1d0faa24457c7f5ebae834661b138).

Selected weights: `model.safetensors`,116,424,620 bytes,
SHA256 `84999594f1e4f5638e1940f5fa5473cceae5c2664e5c8028b827ab02928c89c4`.
Config SHA256 `02dd021896fa611d4b95316c534e06f8f444f6df0d2e8b976597f5a83f375c96`.
Both model and tokenizer metadata declare2048 positions/tokens and ordinary
BERT architecture, without auto_map remote code. Tiny assets were absent from
the three checked existing cache/model roots; this is not a global cache claim.

## Existing native path and the confirmed error-policy gap

Installed Presidio2.2.366 provides TransformersNlpEngine and
TransformersRecognizer. The engine disables spaCy NER, runs HF on original text,
and uses native SpanGroup/character alignment and raw scores. Mapping is only
PER→PERSON, ORG→ORGANIZATION, ADDRESS→LOCATION. Other heads are ignored through
standard configuration; RF, source-field/address and Slovnet/full-FIO owners
remain in the same Registry. No pii-guard normalization/helper, source rewrite,
reverse matching or new score fusion is introduced.
[Official native configuration](https://raw.githubusercontent.com/data-privacy-stack/presidio/main/docs/analyzer/nlp_engines/transformers.md).

The installed HF component catches a single-document inference exception and
returns no spans. The candidate overrides only that error path, retaining the
native validator/decoder. A public spaCy factory moves the **same loaded HF
pipeline object** into that subclass before removing the stock component; no
factory global, installed source or trained model state is patched or copied.
NoNN tests cover old empty-result behavior versus candidate exception/HTTP500,
whole-batch failure, original Unicode offsets/raw score, and the existing
quoted-company boundary with the stock TransformersRecognizer owner.
[Upstream component](https://raw.githubusercontent.com/data-privacy-stack/presidio/main/presidio-analyzer/presidio_analyzer/nlp_engine/huggingface_token_pipe.py).

The three new NoNN tests passed in the bounded run below. Native alignment can expand a span
to tokenizer boundaries; it is not a normalized-text offset guess. Quality,
key protection and error behavior still require the bounded run. Default backend
and the accepted source-kind distinction between keys and values are preserved.

## Ready derivatives and next bounded plan

Kostya165/ru-legal-ner-ONNX pin
`a9e5d96ca5685c058b2c202be9d2d64a62d5caa3` provides reported FP32/opset17
`model.onnx`,116,499,376 bytes, SHA256
`7888b5191895712997d389944f845a13cc56d7a2c024ca58d624fbbf8bb45c84`.
Config/tokenizer files match the selected source. Its card claims v2.3 CPU
logit parity, but does not record the source safetensors hash: exact conversion
lineage and X5670 ISA/IR compatibility remain unverified. No INT8 file appears
in that checked pinned tree. [Derivative card/tree](https://huggingface.co/Kostya165/ru-legal-ner-ONNX/tree/a9e5d96ca5685c058b2c202be9d2d64a62d5caa3).

The reviewed news derivative has a reported INT8 artifact at
onnx-community/ner-rubert-tiny-news-ONNX `930eccc0b433dae84126a5837e9a169f0a4639e3`,
29,252,719 bytes, SHA256 `94cebd8ab912cf48c391530131b31445fdbad9bf85d6549e9573f831acc3e8cf`.
Its exact source checkpoint and CPU compatibility are not established. It is
not the selected model. [Pinned derivative](https://huggingface.co/onnx-community/ner-rubert-tiny-news-ONNX/tree/930eccc0b433dae84126a5837e9a169f0a4639e3).

Stock TransformersNlpEngine exposes no ORT model/backend selection. The first
candidate therefore uses its116 MB HF safetensors and the retained qualified
Torch2.7.1+cpu/Transformers4.51.3 environment, without an ONNX bridge or installer.
Proposed single window: D360 s/local TTL420; new NoNN cases first, then pinned
parallel native transfer≤120 s, actual factory/full seen-v3 plus key pairs and
one5k diagnostic within the remaining native120 s, replay≤60 s. Native2 GiB /
CPU2 /PIDs128 /swap0 /offline, MemAvailable≥2.5 GiB; exact owned stop/cleanup.
NoNN and inference share that120 s native budget. The authorized execution and
its failed quality gate are recorded below; no fresh or p95 was run.

Private metadata/source evidence is retained under `local/goal623-stage1/`:
`quality-native-rubert-pii-source-stop.json`, `quality-native-tiny-source-choice.json`,
the pinned `quality-native-tiny-{legal,news,legal-onnx,news-onnx}-*` metadata/configs,
and installed `quality-native-installed-{huggingface_token_pipe,transformers_recognizer}.py`.

## Bounded native CPU result: quality FAIL

Executed source `542a711ff642985f12b81887cbdd99311d575fcc` on the current
Xeon X5670 host (4 vCPU, 8 GiB RAM). The product candidate is the preceding
`9983431d` native factory plus `aa088bcc` privacy assertions; `542a711f` changes
only the new test fixture to the existing quoted-company applicability condition.
Production/default backend and the shared environment remain unchanged.

Managed run `d54946d4b5b14d63a67244995322ec4b` completed with exit0 and confirmed
cleanup. Its single absolute deadline was 2026-12-04 16:16:19 UTC. The earlier
`aa088bcc` NoNN run stopped before any weight transfer: its deliberately retained
contrasting fixture crossed an already recognized representative field, so it
did not meet the existing quoted-prefix rule's precondition. Its failure was
not changed to a passing product expectation. A missing `Path` import in the
private component report writer was corrected before the remaining run.

The three new NoNN cases passed (3/0/0, 0.691 s): strict native exception policy,
same loaded pipeline/Unicode offsets/raw scores, whole-batch HTTP500 with neither
private input nor private exception text in the response/application logs, and
the existing quoted-company boundary with the stock TransformersRecognizer.
All original failures and receipts are retained.

Pinned safetensors transfer completed in72.247 s using four HTTP206 ranges;
116,424,620 bytes and SHA84999594…89c4 matched. Config/tokenizers came from the
same924a4b19 revision and their hashes are in the retained manifest. No package
installation, remote Python, conversion, quantization or fallback was used.

| Observed native CPU measurement | Result |
| --- | --- |
| Actual model | BertForTokenClassification, CPU; fast tokenizer, max length2048 |
| Torch threads | intra2 / inter1 |
| Factory/app model startup | 3.67422 s |
| One direct Analyzer5k control | 1.31009 s; trailing email fully covered |
| Whole worker peak RSS | 925,684 KiB = about904 MiB /0.883 GiB |
| Native unit elapsed / CPU time | 21.674 s /22.023 s |
| Requested native caps | 2 GiB, CPU200%, PIDs128, swap0, AF_UNIX; admission≥2.5 GiB |

Startup was measured separately from the request. The peak RSS covers the
whole process, including startup, paired cases, corpus requests and5k control;
it is not a measured steady-state or isolated5k memory requirement. The unit's
reported outer MemoryPeak312 KiB is excluded: worker cgroup path, memory.peak
and cpu.max were not captured. Thus requested caps are not presented as verified
worker cgroup usage or as a minimum hardware specification. This is one
factory timing, not HTTP latency, p95, concurrency or25k qualification.

Both actual native key pairs passed, including English key/value detection.
The same29 captured requests /52 texts were handled by the token-authenticated
Flask test_client and the selected Transformers+Slovnet/RF/field factory.
Actual CorporateAnonymizer.apply_guardrail /DetectorClient projection and
Session masking/restoration then replayed those exact DTOs through the existing
transport fixture. No HTTP network/provider or ordinary-user API acceptance
is claimed. The reused scorer's static scope string still says SM+Slovnet;
the selected factory is instead evidenced by the native receipt and its
actual_hf metadata. No scorer arithmetic or gold was changed.

Input remains seen-v3 SHA4c5f02e6…f56878, nine full documents,134 gold values
and67 marked negatives. This is development evidence, not a fresh holdout.

| Actual pipeline quality | Source SM baseline | TinyLegal candidate |
| --- | --- | --- |
| Fully hidden values |130/134 |130/134 |
| Fully hidden identities |89/93 (95.70%) |89/93 (95.70%) |
| PERSON / ORG / LOCATION fully hidden |50/50;29/33;10/10 |50/50;29/33;10/10 |
| Clearly labelled requisites/contacts |41/41 |41/41 |
| Extra ordinary alphanumeric characters |29/3948 (0.735%) |27/3948 (0.684%) |
| Changed marked negatives / cross-subject marker conflicts |0 /0 |0 /0 |
| Wholly missed subjects / exact roundtrip |0 /9 of9 |0 /9 of9 |

Equal totals conceal two gains and two regressions. TinyLegal newly covers
doc02 `Рубикон`775:782 and doc09 `Контур`773:779, both with PER markers,
while losing doc01 `ВентКомплект`969:981 (previously ORG) and doc08
`Керамика Экспорт`94:110 (previously PER). Raw labels/markers were not repainted.

The candidate's exact four remaining ORG occurrences are:

| Document; original coordinates | Actual coverage and context |
| --- | --- |
| doc01;969:981 `ВентКомплект` | No selected span; «В переписке ВентКомплект означает поставщика…» |
| doc03;489:501 `Точный Проём` | Only496:501 `Проём`, PER marker;5/11 alphanumeric characters in the table cell |
| doc07;421:429 `Практика` | No selected span; «Верно. Практика ждёт оригиналы…» |
| doc08;94:110 `Керамика Экспорт` | No selected span; «получившая сторона — Керамика Экспорт.» |

Among the29 fully covered ORG occurrences, the SM baseline has17 ORG /10 PER /
2 LOC markers; TinyLegal has18 ORG /9 PER /2 LOC. `Линия Фасада` changes PER→LOC,
`Полимерный Ресурс` LOC→ORG, and `Севпласт` PER→ORG. Privacy coverage is counted
by hidden gold characters, without treating PER/LOC as an automatic coverage
failure. These diagnostics do not establish downstream role understanding.
No observed cross-subject marker conflict occurred; LLM role fidelity remains
unmeasured.

The real ORG head, native raw-offset backend and existing input route are present;
there is no demonstrated missing-label/configuration repair that closes these
four gaps. Retained final DTOs establish missing/partial selected coverage,
not which upstream prediction/filter caused every omission. Faster CPU cannot
resolve this observed quality limitation by itself. The candidate fails the
98% identity gate and is not viable for production acceptance; no further
p95/25k/fresh/model trial was run.

Exact native cleanup: components, transfer and analysis units have MainPID0,
empty ControlGroup and inactive state; owned source stages removed. Replay
container remaining check returned code0 with empty stdout/stderr and its stage
was removed. Managed status afterward was active[]/pending0. The read-only,
task-owned assets remain at
`/home/razr/goal623-stage1/tiny-legal-924a4b19/model`; successful transfer chunks
were removed. Existing environments, unrelated resources and production were
not changed.

Reproduction evidence under private `local/goal623-stage1/`:

- `quality-native-tiny-legal-prepare.json`: source/callers/model/input pins and phase caps.
- `quality-native-tiny-legal-components-aa088-stop-quality-receipt.json`: original stopped failure.
- `quality-native-tiny-legal-components-quality-receipt.json`: final three NoNN PASS and cleanup.
- `quality-native-tiny-legal-transfer-receipt.json` and `quality-native-tiny-legal-asset-manifest.json`: pinned bytes/hashes/transfer and cleanup.
- `quality-native-tiny-legal-native-analysis-result.json` and `quality-native-tiny-legal-native-quality-receipt.json`: actual model/threads, pairs,29 DTOs, startup/5k/RSS and cleanup.
- `quality-native-tiny-legal-replay-role-result.json` and `quality-native-tiny-legal-replay-role-receipt.json`: full actual projection/masking, gold134/negative67, exact roundtrip and cleanup.
- `quality-native-tiny-legal-cached-delta.json`: coordinate/marker comparison using only the retained SM and TinyLegal results.

The immutable scorer SHA remains
`ff8707ac8f1eed5c5cf904ab7bfab678523c903f9cfd25b3911828d137f98e22`.
