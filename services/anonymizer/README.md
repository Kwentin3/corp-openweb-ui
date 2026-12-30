# Russian detection runtime candidate

[Goal #654](https://github.com/Kwentin3/corp-openweb-ui/issues/654) continues #623. This is a detector for a separate VPS. It returns
spans in the submitted text. It does not mask text, issue replacement IDs,
resolve identities, store mappings or call an external model.
The gateway owns replacements, overlap resolution and failure policy.

The address recognizer runs native grammar extraction for each source fragment
without a cross-request fragment/result cache. The worker still reuses its
native morphology analyzer, dictionaries and ready grammar. Ranges, source
fields, protected spans, city propagation and known/context decisions run on
every request. No actor, gateway correspondence, complete NER response or mask
is cached. The [CPU report](../../docs/reports/2026-12-15/GOAL623_CPU_PDF_NATIVE.md)
records measurements of the previous fragment-cache candidate; those speedups
do not qualify this source.

The opt-in primary NLP candidate uses `requirements-rubert-candidate.txt`,
`ANONYMIZER_NER_BACKEND=spacy`, `ANONYMIZER_SPACY_MODEL=ru_core_news_sm` and
the local model directory. One Registry uses ruBERT-tiny2 INT8 on ONNX Runtime
CPU for PERSON, ORGANIZATION and LOCATION spans, including isolated JSON keys.
Natasha grammar and the existing RF/field/address recognizers keep their owners.
spaCy supplies tokens, lemmas and morphology with its parser and NER disabled.
JSON keys keep their NoOp artifacts and the same registry. Source-local potential-name
masks use complete actual legal/quoted ORG anchors, exact case/whole words and
stock literal recognition; they do not resolve participant identity. Only actual
masked literals enter the existing gateway Session. The default remains Slovnet.
The latest independently tested prior source failed v5: 66/71 identities,
51/51 labelled contacts/requisites and 2.47376% extra masking. The subsequent
source changes passed 124 native rule/context/unit checks and a subsequent
seen-v5 measurement (122/122, 0.749625% extra, no changed controls/cross-subject
markers, exact restoration). The original independent failure is preserved.
Independent quality, typed JSON restoration, role utility and actual API/p95
acceptance remain open; see the
[source, assets, bounds and evidence report](../../docs/reports/2026-12-05/GOAL623_SM_NATIVE_QUALITY_CANDIDATE.md).

`POST /analyze` additionally accepts `source_kind` (`text` by default or
`json_key`). Only the gateway's structural projection supplies `json_key`.
For that origin with the SM backend, native NoOpNlpEngine artifacts suppress
spaCy-only isolated-key predictions while the same Registry retains real
Slovnet/FIO/RF/known-literal recognition. Authentication, schema, batch bounds,
complete output and normal-text behavior remain required. Deploy the matching
gateway transport and detector contract together; old endpoints reject the field.

## Existing components and the small adapter

| Meaning | Owner | Contract | Consumer |
| --- | --- | --- | --- |
| Russian person, organization, location spans | Slovnet news NER + Navec | Native PER/ORG/LOC character spans | `SlovnetRecognizer`, representation adapter |
| RF identifiers and checksums | `presidio-ru-recognizers` | Native Presidio recognizers | `AnalyzerEngine` |
| Email and cards | Presidio predefined recognizers | Native spans and validation | `AnalyzerEngine` |
| HTTP input/authentication | Flask + `app.py` | `/analyze` below | Gateway guardrail |
| Replacement identity and mappings | Gateway | Outside this service | Gateway and portal |

The ready Presidio HTTP app has the desired `/analyze` schema but does not
provide bearer authentication or an injection point for these Python
recognizers. The thin Flask factory supplies these two concrete gaps. It uses
the library's native `AnalyzerEngine`, `RecognizerRegistry`, `RecognizerResult`
and `NoOpNlpEngine`. No trained spaCy model or linguistic pipeline is downloaded.
spaCy itself is a required transitive dependency of Presidio.

Only confirmed recognizer gaps receive local adaptation:

- A native passport pattern also accepts a split series (`45 05 678901`).
- A native card pattern also accepts Mir's 2200–2204 prefix, retaining the
  existing Luhn validator.
- KPP and BIK use native `PatternRecognizer` with an explicit adjacent label.
  This is format detection, without a registry lookup or a bank-validity claim.
- The email recognizer keeps upstream patterns and validation while configuring
  `tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)` to use its bundled
  public-suffix snapshot. Runtime email detection makes no network request.

Primary sources consulted:

- [Slovnet API, models and CPU inference](https://github.com/natasha/slovnet)
- [Natasha's recommendation to use the lower level libraries directly](https://natasha.github.io/ner/)
- [Navec downloads](https://github.com/natasha/navec#downloads)
- [RF recognizer source and MIT license](https://github.com/brikkoAI/presidio-ru-recognizers)
- [Exact Presidio 2.2.366 publishing source](https://github.com/data-privacy-stack/presidio/tree/211afc337241aee8bf495f282e83ef639a5d015f/presidio-analyzer)
- [Presidio release provenance](https://pypi.org/project/presidio-analyzer/2.2.366/)

All these detector libraries are MIT licensed. Keep their installed license
files. Slovnet/Navec models come from the upstream download locations; record
their actual SHA-256 hashes in deployment evidence before qualifying an image
or VPS installation. A matching download hash identifies bytes; the model's
news-domain quality still needs document acceptance.

## API

`POST /analyze`, `Content-Type: application/json`,
`Authorization: Bearer <ANONYMIZER_API_TOKEN>`:

```json
{"text":"ИНН 7707083893","language":"ru"}
```

The response is a JSON list with exactly `start`, `end`, `entity_type`, `score`
per result. Offsets count Unicode code points, with an exclusive `end`, against
the unmodified submitted string. A JavaScript caller must account for UTF-16
indexing if it slices text itself. Different entity types may overlap. Native
Presidio removes duplicate/contained detections of the same type. Empty input
returns `[]`. An authenticated text caller may enable `public_occurrences: true`.
That response may also contain exact `PUBLIC_AMOUNT` ranges at explicitly
labelled amounts. They only exempt an overlapping known account repeat within
that amount. Recognized phones, email addresses and formally typed bank accounts
are reported as sensitive spans in either mode. Callers using the default mode
and isolated JSON keys receive sensitive spans only. Client-supplied ad-hoc
recognizers cannot use the reserved type. The native batch form sends `{"text":["first text","second text"],"language":"ru"}` and returns
an index-aligned list of result lists. It accepts at most 256 texts and 100,000
total code points within the same 512 KiB body limit. Empty items keep their
index. Results are fully materialized and their count is checked before HTTP
200; malformed/oversized input fails the whole batch, with no partial results.

Entity names: `PERSON`, `ORGANIZATION`, `LOCATION`, `INN_RU`, `SNILS`, `OGRN`,
`OGRNIP`, `PASSPORT_RF`, `PHONE_RF`, `BANK_ACCOUNT_RF`, `KPP_RU`, `BIK_RU`,
`EMAIL_ADDRESS`, `CREDIT_CARD`.

`GET /health` is unauthenticated and returns `{"status":"ok"}` after model load.
Invalid authentication returns 401; malformed input 400/415; an oversized
request 413; a detector exception 500. Default maximum text is 100,000 code
points (configurable downwards with `ANONYMIZER_MAX_TEXT_CHARS`); JSON body is
limited to 512 KiB. No truncation, no client-supplied regex or recognizer options.
An error must stop the protected gateway request; it is never an empty result.
Logs contain no submitted text, returned source slices or exception messages.

## Linux installation and bounded execution

Use a task-owned Python 3.11/3.12 virtual environment on the dedicated VPS;
Python 3.12 is the intended qualification environment. No Windows model run,
Windows Docker or PyTorch is needed. Install with native pip, preserving its
resolved installation report. Direct requirements are pinned; the report must
record transitive versions for the evaluated installation.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: --report install-report.json -r requirements.txt
mkdir -p models
curl --fail --location --retry 2 --connect-timeout 10 --max-time 120 \
  https://storage.yandexcloud.net/natasha-navec/packs/navec_news_v1_1B_250K_300d_100q.tar \
  --output models/navec_news_v1_1B_250K_300d_100q.tar
curl --fail --location --retry 2 --connect-timeout 10 --max-time 120 \
  https://storage.yandexcloud.net/natasha-slovnet/packs/slovnet_ner_news_v1.tar \
  --output models/slovnet_ner_news_v1.tar
sha256sum models/*.tar
```

Model downloads total approximately 27 MB. NumPy inference runs on CPU. There
is no automatic model fetch at application startup. Set `ANONYMIZER_MODEL_DIR`
to the absolute `models` directory and provide a random printable ASCII token
of at least 32 characters through the service's protected environment file.

Run from this directory under the environment owner's bounded systemd unit
or equivalent supervisor, initially with `MemoryMax=1G`, `CPUQuota=200%`,
`TasksMax=32`. Observe RSS/peak memory, CPU and wall latency on representative
documents. Those are starting limits, not measured consumption claims.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export REGEX_TIMEOUT_SECONDS=60
.venv/bin/gunicorn --workers 1 --threads 1 --worker-class sync \
  --bind 127.0.0.1:3000 --timeout 30 --graceful-timeout 5 'app:create_app()'
```

Keep one worker initially: each worker loads its own weights. Bind to loopback
and use the existing authenticated TLS/restricted ingress owner for the remote
API. Bearer authentication does not encrypt a plaintext connection.

The ordering of deadlines is required: the sync Gunicorn worker's hard timeout
of 30 seconds must precede the native regex timeout of 60 seconds. Presidio
2.2.366 catches a regex timeout and skips that pattern, which could otherwise
return partial detection. The native process deadline terminates a stuck
request before that fallback. Keep this ordering if supervisor settings change.
Do not lower `REGEX_TIMEOUT_SECONDS` to 2 seconds. The gateway must reject a
worker timeout/connection closure. The process supervisor owns termination;
this service introduces no queue, watchdog or second process owner.

## Direct acceptance and known limits

With the real weights loaded and the same environment/token:

```bash
.venv/bin/python -m unittest -v test_api
.venv/bin/python evaluate.py --url http://127.0.0.1:3000 > quality-report.jsonl
```

The seven synthetic mail/contract/table/OCR/negative/Unicode cases contain 33
explicit expected spans. The report prints every expected/detected/missed/extra
span and latency. Exit 2 means quality differences were found; it is a report
to inspect, not a flaky test to weaken. Exact boundary precision/recall makes
partial company/address spans visible. Character coverage and extra mask
characters separately measure uncovered sensitive text and excess replacement
area: a second label on an already covered span is not an extra mask character.
These fixtures are a small probe and do
not establish corpus-level quality. Private customer files must stay outside
the repository and logs.

The news model may miss initials, declined names, multiline/OCR names, and
unusual companies. It is not a postal-address parser: `LOCATION` may identify
only a city and leave a street/house/apartment. OCR substitutions (`О`/`0`)
remain in the input and can defeat checksum rules. Restoring those characters
without evidence could corrupt text, so the service does not silently repair
them. Full identity resolution and training are out of scope.

The model's span API exposes no calibrated probability: NER score 0.85 is a
fixed integration strength. Pattern/checksum scores have different meanings;
1.0 can mean checksum/format validation, not certainty that the value is PII.
The no-op NLP engine provides no automatic lemma/context score enhancement.
Bank accounts have no independent validity check here and can match unrelated
numeric IDs. The initial passport recognizer also matched bare ten-digit IDs;
the resumed shared field-label policy below removes that known false positive.
The gateway must inspect all covered spans, not discard low-score passports or
accounts globally. More aggressive masking increases false replacements.

The measured Linux comparison below bounds this candidate's current evidence.
Successful HTTP requests alone do not establish privacy coverage or complete
the wider gateway/streaming/Research acceptance.

## Separate native spaCy candidate

The first real Linux baseline probe passed all four API tests. On these seven
unchanged fixtures it returned 28/33 exact entity spans, five misses and seven
extra spans; sensitive-character coverage was 86.28%, with 30 extra mask
characters. The negative business case's three ten-digit IDs were classified
as passports. One full person name after `ИП` was missed. This motivates a
small second candidate; it does not establish a general corpus score.

The default remains `ANONYMIZER_NER_BACKEND=slovnet`. Setting it explicitly to
`spacy` selects `create_spacy_analyzer(existing_model_dir, "ru_core_news_sm")`.
The selected composition requires the local, verified ruBERT-tiny2 INT8 model
pack. The existing registry adapts PER/ORG/LOC from one native CPU ruBERT
pass and still applies the Natasha name grammar. spaCy supplies its token,
lemma and morphology artifacts. Isolated keys retain NoOp artifacts and the
same registry. RF/contact and source-field owners stay in that registry.
The default Slovnet backend remains available for legacy deployment and rollback. Earlier measurements refer to the
historical compositions in their reports.

The candidate uses the official MIT CPU model
[`ru_core_news_sm` 3.8.0](https://github.com/explosion/spacy-models/releases/tag/ru_core_news_sm-3.8.0),
approximately 14 MB. Its upstream wheel SHA-256 is
`69978d47b43e2c4f329bebdb155e8e9d3861bba1a58ba25551419dae7d7e07fc`.
The exact URL and hash are pinned in `requirements-spacy-candidate.txt`.
The model requires spaCy `>=3.8,<3.9` and the ready `pymorphy3>=1.0.0` library
with its dictionary. It requires no PyTorch. The VPS already ran spaCy 3.8.18,
thinc 8.3.14 and NumPy 1.26.4 together with `pip check` passing. Those versions
are constrained in the candidate requirements. The actual downloaded wheel
matched the upstream SHA-256, the native installation's `pip check` passed,
and the candidate served the same HTTP fixture evaluation without PyTorch.
Preserve the resolved installation report with deployment evidence.

```bash
.venv/bin/python -m pip install --only-binary=:all: --report spacy-install-report.json \
  -r requirements-rubert-candidate.txt
# Prepare the approved upstream archive in a fresh staging directory.
curl --fail --location --silent --show-error \
  https://github.com/argmaster-dev/docx-anonymizer/releases/download/v0.5.2/docx-anonymizer-ner-rubert-tiny2-ner-ruen-1.2.1.zip \
  --output rubert-tiny2-ner-ruen-1.2.1.zip
printf '%s\n' 'c684d60f2645b35f1bf0cad718f32b160ca52dd443975828ed48879928603f04  rubert-tiny2-ner-ruen-1.2.1.zip' | sha256sum -c
python -m zipfile -e rubert-tiny2-ner-ruen-1.2.1.zip models/rubert-tiny2-ner-ruen-1.2.1
export ANONYMIZER_NER_BACKEND=spacy
# Start the same bounded Gunicorn command and use the same API tests/evaluator.
```

The model directory must contain the complete named pack with the upstream
LICENSE and NOTICE. Retain the Slovnet/Navec weights for the legacy backend
and rollback. The `spacy` profile loads the ruBERT pack for NER. The
factory verifies the exact SHA-256 of pack.json
(`0d710abfa9509ee679141d8fa18e75db44a826ad9d876ed83021687e4253bbf1`)
and every file named by that immutable manifest before loading the CPU
session. Start-up fails if the checkpoint or pack is missing or differs.
No model is downloaded at runtime. The API, source offsets and evaluator
ownership stay unchanged.

The reused Python runtime is attributed in `rubert_person.py` with the
[upstream source](https://github.com/argmaster-dev/docx-anonymizer/tree/ef81e14bccf8aea13a95639579546ee012030316/tools/ner-train)
and Apache-2.0 license. The model archive is distributed by its authors under
the licenses declared in its manifest (Apache-2.0 AND MIT); its own NOTICE
identifies datasets with no explicit text license and states the model is
used at the user's risk. Keep that upstream notice alongside the weights.
Model weights are provisioned from that release, never committed to this repo. The combined candidate was
measured with a 2 GiB worker cap; deployment capacity and API latency still
require qualification. Preserve the native service limits until that decision.

The first-stage spaCy prototype used an entity-specific passport threshold of
0.7 plus native lemma context enhancement, while Slovnet used bare passport
patterns. This explains part of the historical excess-mask difference below.
The resumed factories use the same explicit-label passport policy for every
NER candidate; the old spaCy-only threshold has been removed. An unlabelled
real passport can remain a miss and must stay visible in evaluation.

This model is also news/Nerus based. It is not an OCR-correction or
complete-address solution.

## Historical first-stage comparison

The initial dedicated Linux VPS probe ran both candidates separately under the same
1 GiB process limit, using the unchanged seven synthetic cases and 33 annotated
spans. These old configurations had different passport policies, so their
numbers are a comparison of complete candidates, not only NER models. Both HTTPS health routes responded successfully; the baseline's four
API boundary tests passed. These measurements describe this short probe:

| Measurement | Default Slovnet | Native spaCy small + passport context |
| --- | ---: | ---: |
| Exact entity spans | 28/33 | 27/33 |
| Missed / extra entity spans | 5 / 7 | 6 / 9 |
| Sensitive-character coverage | 86.28% | 90.07% |
| Uncovered sensitive characters | 76/554 | 55/554 |
| Extra mask characters | 30 | 3 |
| HTTP latency, median / maximum | 15 / 69 ms | 35 / 141 ms |
| Process-group memory after probe / peak | about 162 / 292 MiB | about 301 / 343 MiB |

The native passport context removed all three false passport matches on the
negative business IDs while retaining the labelled fixture passports. The
spaCy extras covered `ИП` (two characters) and an emoji (one character). It
also split the declined person name in the mail case; both candidates split
the director's full name. Exact-span differences include such boundaries and
are distinct from the character coverage and excess-mask measurements.

The substantive gaps remain: Slovnet missed the entire 25-character name after
`ИП`; spaCy found the given name and patronymic but still left nine characters
covering the surname and separator. Both missed the OCR-corrupted INN and
passport. Both left most of the full postal address uncovered, although spaCy
also found the street name. Neither candidate establishes sufficient privacy
coverage for unattended protection from this evidence alone.

The simplest next path is for the quality owner to choose one candidate against
their representative approved documents and acceptable miss/excess-mask
tradeoff. The native spaCy candidate is the smaller integration to consider
first: it removes the custom NER adapter and reduced excess masking in this
probe, at roughly twice the latency and greater resident memory. Its remaining
surname/OCR/address misses must stay explicit. Keep Slovnet as the unchanged
default until that choice; do not combine models or tune fixtures to raise a
score. Seven synthetic cases are an engineering comparison, not customer
acceptance, a statistical quality guarantee or production authorization.

## Resumed quality work: shared rules and the bounded ruBERT probe

The current development fixture corrects an annotation error: the explicitly
labelled `ИНН с ошибкой: 7707083892` remains sensitive despite its invalid
checksum. Its expected `INN_RU` span was added; this changes the development
set from 33 to 34 expected values. The order and batch numbers in the same
document remain negative examples. Historical scores above keep their original
33-value annotation and must not be compared directly to the corrected set.

All current candidates share the same RF policies. Checksum-valid ready
recognizers remain available. A small native `PatternRecognizer` supplement
covers explicitly labelled INN, SNILS, OGRN/OGRNIP, passports and cards even
when the checksum is invalid or an OCR-confusable digit appears. Matching is
restricted by the field label and expected value length. The source string is
never normalized or repaired; original OCR characters and offsets survive for
exact gateway restoration. Unlabelled ordinary business numbers are not
converted or accepted as passports. Explicit `ИП` name fields and bounded
one-line `Адрес:` fields close the observed form-field omissions. These rules
do not resolve people or extend an address through the next line/semicolon.

The additional `pii-guard` backend uses the upstream
[`TransformerNERRecognizer`](https://github.com/redmadrobot-rnd/pii-guard/blob/24230abb72949a9f85499244dd4f15a0ad0cdd9e/src/pii_guard/ner/recognizer.py)
at commit `24230abb72949a9f85499244dd4f15a0ad0cdd9e` and
[`rubert-base-pii-ner`](https://huggingface.co/redmadrobot-rnd/rubert-base-pii-ner)
revision `c802e8cd26f85d1cf920973ea6f83965a0618d63` (Apache-2.0,
approximately 700 MB FP32 weights). The ordinary supported CPU candidate is
pinned in `requirements-pii-candidate.txt`: torch 2.7.1+cpu and transformers
4.51.3. Use the official CPU wheel index for torch; do not fetch CUDA packages.
Its standalone virtual environment must not mutate the running baseline.

This public recognizer accepts raw text and derives offsets from the original
whitespace/token positions. The full pii-guard `Anonymizer` normalizes text and
is intentionally not used. The configured native recognizer performs its own
512-token sliding windows with 128-token overlap; it exposes a fixed result
score 0.70, not calibrated span probabilities. Only existing agreed data types
are mapped. Additional model labels such as OMS/driver licence/URL are not
silently added to the product's scope. The model has no organization label:
the existing native spaCy recognizer supplies only `ORGANIZATION`, while
ruBERT owns model detection for persons and locations. This is explicit type
ownership, not voting between models for a shared entity class.

The stated probe question is whether this ready raw-text recognizer improves
person/address coverage enough to justify its CPU latency and memory, while
preserving organizations, source offsets and the same requisite rules. Initial
research/preparation is bounded to 20 minutes; the approved CPU process has a
600-second hard lifetime, 4 GiB memory, 200% CPU and 96 tasks, with numerical
and tokenizer thread caps of one. No GPU, training, ONNX or new service
framework is introduced. A package/network failure is reported as such and
does not establish model quality.

The direct evaluator now also reports fully covered, partially exposed and
uncovered values per type, documents with exposed values, and excess non-PII
letters/digits. Its original exact-span and full-character metrics remain.
Whitespace or punctuation differences can therefore be distinguished from an
exposed surname, apartment number or identifier. These are analyzer API
measurements; final acceptance must inspect the actual gateway outbound text
and restored output separately.

`fixtures.json` is the development/regression set. The six fresh synthetic
documents in `fixtures-acceptance.json` were prepared separately before their
first run and are not used to adjust rules. They add multiple participants,
company names with and without a legal form, role tables, repeated names,
irregular spaces, transliteration, OCR digits and ordinary business numbers.
The [pii-roundtrip benchmark](https://github.com/beskvladimir-create/pii-roundtrip)
is an external source of adversarial-format examples, not a borrowed quality
score or replacement for our gateway. No private benchmark exceptions or
identity/inflection rules were imported.

### Current scope of acceptance

[Goal #654](https://github.com/Kwentin3/corp-openweb-ui/issues/654)
targets personal data, including sole proprietors and company representatives.
Keep company names, corporate identifiers, ordinary geography, field labels and
commercial terms readable. Mask recognized phone numbers, email addresses and
bank accounts regardless of ownership, including company contacts and explicitly
labelled `Л/с` values. Keep the caption and separate account values. After an empty
phone caption, a lone digit on the next line stays visible unless the number
continues. Resolve numeric continuations before matching repeats. Restore every
original value exactly. Different placeholders may represent different recordings
of the same contact; they alone cannot establish a discrepancy. Mask explicitly labelled personal
addresses and exact known repeats. Keep generic registration addresses visible,
including beside a name. Do not infer the owner from another section.
Natasha determines address boundaries. A masked name within a title or ambiguous
Latin text is acceptable only when the party and terms remain unambiguous.
Losing the whole title still fails acceptance. In Research, a
new name from a public source is admissible, while internal data and exact
repeats of confirmed masked values remain protected. See the [technical scope](../../docs/commercial/internal/DATA_ANONYMIZATION_CONTEXT_2026-11-21.md)
for current criteria and the distinction between detection and masking.

### Historical acceptance criteria for the 2 December evaluation

The owner confirmed these tolerances on 2026-12-02 before the final fresh-set
run. They are acceptance criteria for the approved material, not a claimed
corpus-wide SLA. Freeze source/fixture hashes and select the candidate before
that run; do not use its failures to tune and rerun the same final set.

| Area | Original criterion on the December evaluation set |
| --- | --- |
| Explicitly labelled requisites and contacts | Every original value fully covered, including invalid checksums and agreed OCR confusables; exact restoration of every digit/character. A labelled wrong-checksum INN is not a negative example. |
| Persons, organizations and complete address fields | At least 98% of values fully covered in letters/digits, no wholly missed person/company, and no remaining known `ИП` surname or apartment-number regression. Split spans separated only by whitespace are reported separately from exposed name letters. |
| Excess replacement | Zero replacements of the approved negative order/batch numbers, dates, quantities and prices; no changed participant/role; at most 1% of non-PII letters/digits masked on the approved documents. |
| Runtime | CPU-only, bounded memory at or below the approved 4 GiB runtime budget; p95 at most 2 seconds for 5,000 characters and 10 seconds for 25,000 characters, with four concurrent chats measured separately. |

If representative working documents are unavailable, continue with synthetic
formats and request that concrete acceptance set. The small development and
fresh synthetic sets are engineering evidence; they cannot establish a
corpus-wide guarantee or substitute for the employee's portal/Office scenario.

## Frozen pre-repair result: candidate selected, quality gate failed

The bounded CPU comparison used the same updated RF rules and corrected
development set for all three candidates. No label or expected value was
removed to improve the result.

| Development measurement | Slovnet | spaCy small | ruBERT + spaCy organizations |
| --- | ---: | ---: | ---: |
| Values fully covered in letters/digits | 34/34 | 34/34 | 33/34 |
| Exact spans | 33/34 | 32/34 | 27/34 |
| Documents with exposed letters/digits | 0 | 0 | 1 |
| Extra non-PII letters/digits | 0 | 2 | 2 |
| Short-fixture median HTTP latency | 9 ms | 28 ms | 563 ms |
| p95, 20 requests of 5,000 characters | 0.200 s | 0.516 s | incomplete |
| p95, 20 requests of 25,000 characters | 0.833 s | 2.988 s | incomplete |
| Worker RSS after load | about 225 MiB | about 375 MiB | not captured |

Slovnet's four simultaneous 5,000-character requests finished in 0.21–0.67
seconds. Its unlabelled `Иван Иванов` control was detected both alone and at
the very end of exactly 5,000/25,000-character inputs, at the original absolute
offsets. The same tail controls passed for spaCy. This directly checks more
than acceptance of a long HTTP body.

The ruBERT native installation passed `pip check`, used torch 2.7.1+cpu and
transformers 4.51.3, reported CUDA unavailable, and loaded the checkpoint with
the verified upstream SHA-256
`2b9510cd99101c05800c3b4bcaeaebb26d285aa3152e49bea09dc5c2a38d4b16`.
It left the initials in `И. И. Ивановым` exposed. Its load series and runtime
tail controls did not complete within the single 600-second qualification
process, whose lifetime also included installation and the other candidates.
That is not a measured ruBERT p95 or proof of truncation. The complete process
peaked at about 2.54 GiB and terminated under its native deadline, with no
remaining process group. The public recognizer has native 512/128 sliding
windows, but its whole-text runtime acceptance remains unproven here. No
further model, ONNX or tuning cycle was started.

Updated Slovnet was therefore selected before the final fresh-set run. The
frozen implementation/requirements/fixture manifest has SHA-256
`eecdc5b1ea1789aa683bb5d890212e1e4a7f64b7874ed994a59bed5a3dd015ac`.
README records are outside this implementation manifest. The six fresh
documents with 31 expected values were then run once. Their source and labels
were not changed afterward.

**Final analyzer quality verdict: FAIL on excess replacements.**

- All 31 sensitive values were fully covered in letters/digits: ten person
  names, six organizations, two complete addresses and thirteen
  requisites/contacts. No document retained exposed sensitive letters/digits.
- An ordinary order number happened to pass the INN checksum and was masked
  as `INN_RU`. A checksum alone does not establish that a business number is a
  sensitive tax identifier.
- A predicted organization span crossed a newline into the next labelled
  address field, swallowing the `Адрес` label. Other multiline companies must
  remain valid; indiscriminately cutting every newline would be wrong.
- Excess masking covered 15 of 416 non-PII letters/digits (3.61%), including
  the prohibited order-number replacement. Both the zero-negative-number
  condition and the 1% excess-letter/digit threshold failed. There were 18
  excess characters overall. Exact-boundary metrics were 28/31 hits, three
  misses and seven extra spans; one uncovered whitespace character is
  distinguished from actual exposed data.

No threshold relaxation, label change or repeat of this final set is allowed
as a repair. Keep its failed result. A subsequent fix requires a different
frozen acceptance set, prepared independently, and actual gateway/restore
acceptance remains separate.

The baseline dependency graph has been installed offline into the intended
Python 3.12 environment: native imports and `pip check` pass, with torch,
transformers and pii-guard absent. Source releases, service activation and TLS
can be prepared independently for further synthetic API work. This is
infrastructure readiness; it does not authorize enabling the portal guardrail
or claim product acceptance while the quality gate is failed.

## Two native cause fixes after the failed acceptance set

The earlier frozen source and its 31-value failed result remain unchanged.
The repair is a separate source artifact; that final set was not rerun and its
labels were not changed. The two approved corrections address the observed
causes without selecting another model or lowering any acceptance threshold.

1. `create_registry()` keeps the ready `InnRecognizer` and its checksum
   implementation. Its public native patterns receive a bounded negative
   lookbehind for explicit same-line order/batch fields (`Заказ`, `Партия`,
   `Номер заказа`, `Код партии` and the corresponding number/code forms).
   This condition applies to the particular source occurrence, not its numeric
   value. Identical digits under `ИНН` remain sensitive. The existing
   positively labelled INN/OCR recognizer remains active. No literal order
   number or global value allow-list is used. `Заказчик` is not an order-field
   label. The separator ranges are bounded, and do not cross a newline.
2. `SlovnetRecognizer.enhance_using_context()` uses Presidio's existing public
   recognizer hook. The already registered `LabelledAddress` recognizer owns
   detection of the address value and supplies its native result metadata.
   The hook confirms an explicit new-line `Адрес:` header in the original
   text, then ends an ORG span before that header if it crossed the boundary.
   It does not cut other newlines, split ordinary multiline company names,
   accept an unlabelled location as authority, copy the address recognizer or
   normalize source text. Masking identity and replacements remain outside the
   service.

The context boundary is deliberate: a bare JSON leaf containing only a
checksum-valid number is still treated conservatively as INN. The detector
cannot recover a lost field name from digits. If the gateway sends values
without their source field context, this repair cannot reliably distinguish an
order ID from an unlabelled tax ID; do not invent caller ownership or weaken
protection globally to hide that limitation.

The repair's actual Linux test artifact passed 17 tests: seven real rule
regressions, four native ORG boundary/integration regressions and six existing
API tests. New numeric values are generated with the ready INN validator and
used as both an order and INN in the same input. Boundary tests exercise the
real hook and labelled-address detector with native provider-result fixtures;
one test additionally runs the actual Slovnet model on a wrapped company with
and without a separate address field. No model method is mocked to claim NER
quality, and no previous failed acceptance example is used as a passing test.

The new implementation/requirements/fixture manifest SHA-256 is
`3bb41e245388b0c54b4e7b57714bf92af78bb8caabc469164a5900003bc02771`.
Dependencies, model weights, default selector, HTTP schema and body limits are
unchanged. Source readiness and the targeted regression result do not turn the
earlier quality FAIL into a PASS. A different independently prepared frozen
acceptance package is required next and is not executed until the main task
authorizes it. Portal activation remains outside this repair slice.

## Explicit-field repair after the independent 117-value failure

The independent input with SHA-256
`646d97f121cb991a5c07aa5c9380dd176d3e987bddb29e85c63fb250045c1734`
failed on the previously frozen implementation: 89/117 values fully hidden,
six changed negative values and 179/2459 excess ordinary letters/digits
(7.28%). Its input, labels, failed receipt and both earlier frozen source
packages remain unchanged. It is now development evidence; improvement on it
is **not fresh acceptance**. The 31-value earlier failed holdout was not rerun.

The repair keeps Presidio and the same Slovnet/Navec model weights. Confirmed
gaps are addressed at their existing native seams:

- Email uses `PatternRecognizer` with upstream `EmailRecognizer.PATTERNS`.
  The former custom PSL validation subclass is removed: reserved/private-domain
  syntax is still sensitive. No DNS, PSL refresh, network call or email cache
  is needed for detection.
- Existing positively labelled RF patterns accept grouped/wrapped INN, KPP,
  passport and other supported digit formats without normalizing the source.
  Wrong checksums and the previously supported OCR confusables remain sensitive
  under an explicit label. Unlabelled values retain the ready RF validators.
- `field_context.py` owns explicit source signatures and simple pipe/TSV
  column framing. Its native `EntityRecognizer` supplies complete signed
  company/person/address values; its `ContextAwareEnhancer` applies the same
  occurrence-local ordinary-field condition to all recognizers, including
  known literals. A complete sensitive account header wins over the nested
  generic word “счёт”. Header text and separately signed following fields are
  excluded from overgrown native entity spans. Comma-delimited director roles
  end company fields. There is no unconditional newline truncation.
- Exact repetitions of an explicitly signed company in the same text use
  native `PatternRecognizer(deny_list=...)`, case sensitively. There is no
  lemmatization, alias inference, cross-request state or company identity store.
  A party-role label can name an individual: a field fallback does not relabel
  a fully covered native PERSON as ORG. Nested ИП + ФИО remains valid.
- Ready Natasha 1.6.0 `NamesExtractor` uses the public supplied-morphology seam
  with pymorphy3 2.0.6. It only completes spans overlapping existing PERSON;
  only a complete native first/last/patronymic fact may extend a span. Native
  grammar ambiguity in two-part facts is not promoted to a new identity.
  Context stays on the same line, within 100 characters on either side and at
  most three nearby token starts. This is neither a global name recognizer nor
  a second neural model. No model training, torch or monkeypatch is added.

Natasha, Yargy and pymorphy3 are ready open-source rule/morphology components
([Natasha extractor source](https://github.com/natasha/natasha/blob/master/natasha/extractors.py),
[Yargy morphology source](https://github.com/natasha/yargy/blob/master/yargy/morph.py)).
The actual qualified graph uses Yargy 0.16.0 and pymorphy2 0.9.1 as transitive
imports. `setuptools==80.9.0` is pinned because pymorphy2 still imports
`pkg_resources`; the supplied morphology is pymorphy3, and Yargy owns its
Python compatibility. Native offline install and `pip check` passed on Python
3.12. No extra neural checkpoint is downloaded. Natasha's distribution bundles
unused data; the additional downloaded rule wheels total about 53 MB. The
new source requires these added dependencies before changing the service.

The existing `/analyze` request accepts an optional native Presidio subset:

```json
{"text":["Код заказа: reference-42","Проверить reference-42"],"language":"ru","ad_hoc_recognizers":[{"supported_entity":"INN","supported_language":"ru","deny_list":["reference-42"]}]}
```

These are known raw values supplied by the gateway, not detector state. Both
same-text company references and session-known values use the same native
literal matcher and source-context owner. The server fixes case-sensitive
escaped-literal matching and score 1; clients cannot submit patterns, flags,
scores or suppression rules. The first value above stays ordinary; the second
is detected with its supplied entity type. Existing native kinds and uppercase
compact marker kinds are preserved without new classification. Offset
coordinates refer to decoded original strings, including JSON quotes,
backslashes and Unicode. The detector neither stores mappings nor restores
markers. The gateway must supply known raw values to this seam instead of
blindly masking them before field context can be evaluated; gateway session
and multi-turn acceptance is a separate integration check.

Limits remain 256 texts, 100,000 total source codepoints and 512 KiB HTTP body.
Known literals are additionally limited to 256 nonempty strings, with source
text plus known values sharing the 100,000-codepoint budget. Invalid/oversized
native arguments fail the entire request. Existing clients may omit them.
The authenticated endpoint and fully materialized, index-aligned batch response
are unchanged.

The field scope is intentionally limited. A header alone binds the next
nonempty line. Addresses continue across comma-ended lines, at most 600
characters, and stop at another signed field or blank line. Plain pipe/TSV
headers must have recognized meanings for every nonempty column; quoting,
escaped delimiters, merged cells, HTML, OCR layout recovery and arbitrary
document/table parsing are unsupported. Unlabelled prose still relies on NER.
A bare JSON scalar does not reveal its lost field name: checksum-valid numbers
and supplied known values remain conservative there. These limitations do not
justify inventing a source owner or globally allowing a numeric value.

Actual Linux development evidence: 33 native tests passed, including NoOp
rules/field tests, actual Slovnet boundary/name tests and the authenticated
batch/known-literal API. The unchanged former 117-value input was then fully
covered (117/117), with zero changed negative values and 9/2459 excess ordinary
letters/digits (0.366%). This does not supersede its failed acceptance receipt.
The process peak RSS was 363,612 KiB. Three neutral-text email-tail controls
took about 0.114 seconds at 5k codepoints and 0.58 seconds at 25k. Those samples
are neither p95 under load nor proof of NER tail coverage; a separate actual
Slovnet PERSON-tail regression addresses the latter. Dense business-text and
four-request parallel latency qualification remains required on the frozen
candidate, followed by a different independent frozen quality input. No portal
activation or quality PASS follows from these development results.

**Direct NER tail control: FAIL, retained.** The unchanged strict regression
`test_actual_ner_processes_person_at_end_of_5k_and_25k` uses the real Slovnet
owner, not email or field fallback. On its 5k text, the complete three-part
name at `[4979,4999)` has zero native spans; the bounded completion therefore
also returns none. On its 25k text, native PER `[24970,24999)` covers the name
but also the preceding verb. The ready grammar recognizes the isolated name
with first/last/patronymic, but enabling stand-alone grammar guesses would
change the approved overlap-only policy. No such expansion was made. This is
a context-dependent whole-name miss/overgrown span, not evidence of 512-token
truncation. The 33 passing tests and 117/117 development coverage do not erase
this additional quality failure. Both bounded tail/diagnostic units ended with
empty process groups; production remains unchanged. A freeze records this
unaccepted candidate and its failure for review, not product readiness.

## One full three-part grammar variant: rejected

After preserving the preceding freeze, one bounded native variant allowed a
complete Natasha first/last/patronymic fact without NER overlap. It used ready
`findall` on each physical line, refused to combine two existing PERSON spans
or cross a confirmed field header, and removed the previous local-window code.
Dependencies and model weights were unchanged.

This variant was rejected. Of 35 native tests, 33 passed and two failed: the
same 5k whole-name miss remained, and a previously completed name after a
preposition was missed. Ready `findall` chooses non-overlapping parses: a
two-part ambiguous parse can consume a surname before the complete-fact filter
is applied. Recognizing the isolated full name does not prove recognition in
its actual source sentence. No new grammar, wrapper, window tuning, model or
further variant was added. Development coverage stayed 117/117 with zero
changed negatives and 0.366% excess letters/digits, which does not override
these additional failures.

The single already-started native Gunicorn/urllib/ThreadPool load run completed
within its 600-second/2-GiB/200%-CPU bound. The following measurements belong
**only to the rejected standalone variant**, not the selected overlap-only
freeze. Each sequential p95 uses 20 requests. Dense texts contain whole former
development documents with neutral padding to the exact length; no entity is
cut to construct a load sample.

| Input | 5k p95 | 25k p95 |
| --- | ---: | ---: |
| Neutral text | 0.491 s | 2.776 s |
| Dense business text, 9 / 49 whole documents | 0.590 s | 2.823 s |

Four concurrent dense requests on one native worker took
0.509/1.087/1.598/2.170 seconds at 5k and
2.745/5.482/8.233/11.060 seconds at 25k. The fourth 25k request exceeded the
single-request ten-second p95 target, which is a different measurement. The
gateway client timeout is 20 seconds (connect timeout five seconds); 11.060
seconds alone does not violate an agreed parallel SLA or that timeout.
Worker peak RSS was 369,776 KiB;
unit memory peak was 441.6 MiB, zero swap, runtime about 163 seconds. The
candidate Gunicorn was stopped by its owned trap and its transient cgroup is
empty/inactive. These observations do not establish multi-worker performance.

The worktree implementation was restored byte-for-byte to the preserved
overlap-only manifest
`98fe767fb6918def0ecd51f386109878846be64bde0eebc6e88041ee01c88407`.
Its 33 passing tests and strict 5k NER-tail failure remain explicit. Its own
dense-text/parallel p95 is still unmeasured. Failed standalone source and
receipts are retained separately. Production source was not switched, portal
guardrails remain outside this slice, and no new independent quality holdout
was executed. Current quality readiness is **FAIL**.

## Completed bounded field repair after v2

The context-free field-repair implementation manifest is
`7003af72b5bd3d758a388a6d78c1bc4ad0bb55c7813c899b026a44f6f0ef9e80`.
The earlier 98fe source, independent v2 failure and intermediate failed
parts-only/full-address regression receipts remain preserved. The v2 input
SHA-256 remains
`476fb03eae6af8aa8ba0b5a9c1520ac50c5baf477c7bfa55e65817157ddc135d`.
It is development evidence after repair, not a fresh acceptance package.

`source_fields()` remains the single owner of field classification and source
bounds. Native Razdel supplies sentence boundaries. Typed address fields,
plain typed table cells and an explicit “по адресу” value introducer can close
the complete bounded value, including fictional components missing from a
gazetteer. They stop at the native sentence or next field instead of consuming
the rest of a paragraph. A building-letter/initial ambiguity in native sentence
segmentation has a narrowly scoped address boundary correction checked against
native part spans. The former substring-based `LabelledAddress` pattern and
duplicate Slovnet-specific address boundary hook were removed.

Ready Natasha `AddrExtractor.__call__` supplies individual source-coordinate
parts in address-context sentences/fields. Its `find()` is never used. Native
parts do not imply that arbitrary text between the first and last part is an
address. Isolated six-digit amounts are not promoted to postal indices.
Full-text grammar parsing was avoided after observing its CPU cost; candidate
sentences and explicit fields bound the work. The existing MorphAnalyzer is
shared with the Slovnet name completion. No dependency or model was added.

Company/person field values use the same native sentence/next-field boundaries.
Plain CSV, TSV and pipe rows use the standard CSV reader; supported unquoted
raw cells are mapped by cumulative source lengths, including repeated/empty
cells. Unknown columns do not cancel recognized columns. Two recognized
headings of the same type are valid. Quoted or malformed CSV rows are not
assigned guessed decoded-to-source positions; they retain NER-only coverage.

Declared SENSITIVE values now use the same field owner and type mapping,
without per-entity digit counts, checksum requirements or fixed separator
patterns. Qualified labels and numeric continuation lines preserve the exact
raw value. A numeric prose introducer owns only its following numeric run;
commas, semicolons, native sentence boundaries and following colon fields stop
the value. Bank captions can end a line or follow the payee inline. A list
under a personal account caption can continue after a comma. Paired
ОГРНИП/ИНН captions with slash-separated values keep separate source offsets
so either value can recur independently. A director detected by NER alone
does not make the company's validated ten-digit ИНН personal.
A wrapped email uses Presidio syntax on joined text and returns the offsets of
the original text, including its intervening whitespace. Native RF validators remain for unlabelled text, except for bank
accounts: `BankAccountRfRecognizer` matches any standalone 20-digit sequence
at score 0.3 and has no checksum or format validator. Its upstream documentation
recommends bank-account context through `ContextAwareEnhancer`. The source-field
enhancer now retains this weak match only inside its own account/bank field or
with an immediate account/bank JSON key. A bare 20-digit number remains unchanged under
the accepted context policy. Qualified bank fields still protect complete raw
values, including OCR errors and invalid checksums or lengths. Generic “счёт” or “банк”
supplies context for the ready 20-digit pattern; it does not declare arbitrary
short or OCR values sensitive. An explicit “счёт на оплату” remains an ordinary
invoice field, and account context never transfers to other fields or numbers.
A plain-text Form 0401060 row supplies bank context when the whole row
matches `ИНН … КПП … Сч. №` or `БИК <nine digits> Сч. №` followed by the
account value. The native recognizer matches the 20-digit value for every
owner type. In Markdown, the generic `Счёт` heading supplies context in a
caption/value pair with exactly two nonempty cells. A signed `Вид оп.`
code bounds an adjacent name and preserves both the caption and the code.

The optional native `/analyze` `context` is `[]` or one decoded immediate JSON
key, shared by the batch. The same 100,000-codepoint budget includes that key.
It classifies scalar input; it is not permission to exclude PERSON,
ORG or LOCATION, and a numeric business key cannot suppress a sensitive field
embedded in prose. Known values still enter through native `ad_hoc_recognizers`
and the same context owner. No gateway field parser was introduced.

The final native Linux suite passed **45 tests**, including the unchanged
full multiline-address value, ordinary/sensitive account twins, arbitrary
declared RF grouping, same-category CSV headings, empty/repeated-cell offsets,
native model boundaries and authenticated context/API tests. The previously
recorded direct NER-tail whole-name failure is retained and was not rerun to
manufacture a green result. Gateway replay against the final API manifest
also passed both real HTTP cases: an ordinary order value remains its original
string/integer while the same sensitive INN retains its known marker. This
used the existing isolated native environment; production API was not changed.

| Unchanged v2 development input | Previous 98fe | Completed repair |
| --- | ---: | ---: |
| Fully hidden values | 200/226 | 217/226 |
| RF requisites and contacts | 71/79 | 79/79 |
| Complete addresses | 7/16 | 12/16 |
| PERSON | 83/85 | 83/85 |
| ORGANIZATION | 39/46 | 43/46 |
| Changed negative values | 15 | 5 |
| Excess ordinary letters/digits | 1074/28354 (3.79%) | 185/28354 (0.652%) |
| Wholly missed subjects | 6 | 3 |

No previously fully hidden value regressed, including all previously full
addresses. The remaining three whole-subject misses are the prose exhibitor
company (v2-04), the company under the unsupported party-role label “Заказчик”
(v2-09), and a listener in the untyped PERSON column (v2-11). Another company
mention remains unrecognized in v2-18; an OCR person name remains partly
exposed in v2-10. These are existing NER/field-coverage limitations, not
checksum or contact-format misses. Four complete postal addresses remain
partial in untyped/unsupported source constructions, including an em-dash
field separator. No label catalogue was expanded to fit those examples.

The five remaining changed negative values are three ordinary 20-digit codes
accepted by the ready bank-account recognizer and two document references
covered by NER. Identical initials belonging to different declared subjects
still do not establish distinct participant identities through a literal
marker map. A no-crossing-interval count or exact restore alone does not prove
role correctness.

The final process peak RSS was 364,052 KiB. Individual 5,047/24,806-character
development documents took 0.533/1.483 seconds. Neutral 5k/25k email-tail controls
took about 0.13/0.70 seconds; these are not p95/load qualification or proof of
PERSON-tail completeness. No new model trial, independent acceptance run or
portal activation was performed. Test/API units ended with empty process
groups and private test bearer files were removed. **Overall quality remains
FAIL:** nine values are not fully hidden, three subjects are wholly missed,
and five negative values still change.

The final API manifest, including positive first-value JSON context, is
`545d9de8eaa9d0a4c9c9c9fc333ed96c0844edcd17f4e2407adf9e5350e14283`.
One direct native API check on the preserved 7003 source confirmed a separate
gap: `text=["77ОО 1234 56"], context=["ИНН"]`, without known values, returned
`[[]]`. A native `SignedFieldRecognizer.enhance_using_context` now uses the
same SENSITIVE label/type mapping to return the complete original scalar even
when `analyze()` had no detections. It adds protection, without a prior mapping,
checksum, format repair or second parser. Ordinary numeric business context
and the PERSON/ORG exemption restrictions remain unchanged.

The targeted native API suite passed all 11 tests, covering a first OCR value,
invalid checksum, typed KPP, ordinary code, person/company protection,
authentication, schema and batch behavior. This change is confined to the
positive scalar-context path; the v2 content requests had no context, so their
development metrics above belong to the unchanged 7003 path and were not
rerun. The 7003 full-address/no-regression evidence remains preserved. Neither
API manifest is an independent quality PASS or authorization for portal use.
The final 545d manifest also passed a real isolated gateway HTTP replay for
the first unknown OCR scalar: the provider received an INN marker and the
native response hook restored the exact original string. Its private test
environment and API/gateway units were removed/stopped. The earlier pair of
known-number HTTP proofs remains recorded against 7003, not relabelled as 545d.

## Native full-name and address-context repair (2026-12-03)

The Slovnet adapter now also uses Natasha's supplied `LAST_FIRST_MIDDLE` and
`FIRST_MIDDLE_LAST` grammar branches through its native `Extractor`. Selecting
the complete branches before greedy matching avoids two short parses consuming
one full name. Yargy's public `remove_types("EOL")` tokenizer setting accepts
wrapped names without changing source offsets; blank paragraphs stay separate.
Only complete first/last/middle facts add standalone PERSON spans. Existing NER
and partial-name completion still own ambiguous shorter names.

The existing address recognizer also uses Presidio's native
`enhance_using_context` phase. LOCATION results select Razdel sentences for the
same ready Natasha address-part grammar and structured clusters. It adds only
recognized parts, never an inferred whole sentence or an unknown address tail.
An unconditional full-document address pass was rejected after taking 11.49 s
on 24,806 characters. No new model, label dictionary or custom grammar was added.
The supplied grammar and tokenizer seams are in the pinned upstream
[Natasha source](https://github.com/natasha/natasha/blob/v1.6.0/natasha/grammars/name.py)
and [Yargy source](https://github.com/natasha/yargy/blob/v0.16.0/yargy/tokenizer.py).

Native Linux imports/model/API and boundary checks passed **52/52**. One
comparison of all 18 existing v2 development documents used API source manifest
`481ac68378e8738bf65a767913cb14ae010b63d7717be98a87b992dc91c0c128`:

| Existing development v2 | Prior field repair | Native grammar repair |
| --- | ---: | ---: |
| Fully hidden values | 217/226 | 221/226 |
| PERSON | 83/85 | 85/85 |
| ORGANIZATION | 43/46 | 43/46 |
| Complete addresses | 12/16 | 14/16 |
| RF requisites and contacts | 79/79 | 79/79 |
| Changed negative values | 5 | 5 |
| Extra ordinary letters/digits | 185/28354 | 185/28354 |
| Wholly missed subjects | 3 | 2 |

The coordinate delta adds 110 expected letters/digits, removes none and adds
no extra ordinary characters. Previously complete values do not regress.
The directed 24,806-character call took 2.506 s; peak RSS was 364,016 KiB.
These are development measurements, not p95/load or gateway/portal acceptance.
All test units stopped; the final source/evidence snapshot is retained.

**Quality remains FAIL:** identity coverage is 142/147 (96.6%), three company
mentions are missed, two addresses remain partial, and the same five ordinary
values change. No new independent holdout was run, criteria were not changed,
and production/feature activation remains unchanged and OFF.

## Explicit field-boundary source repair (2026-12-04)

The candidate recognizes labelled `Заказчик` company values, `Место разгрузки`
addresses and em/en-dash declarations through the existing field owner.
Declarations remain limited to line/sentence starts; a dash inside a company
name does not create a new field. Native Linux `unittest` completed both
component modules, 38 methods, on hash-bound source `d7f43aab`; its unit stopped
and the owned source snapshot was removed. No model inference or API deployment
was part of that run.

The deployed API remains `2067…`: its bank-context policy removed three bare
20-digit false positives, leaving the measured 221/226 coverage and two changed
ordinary IDs. The new field candidate has not been remeasured on that corpus.
Two prose company mentions and the two ordinary-ID defects remain unresolved;
quality is still FAIL, with no new holdout or production activation.
