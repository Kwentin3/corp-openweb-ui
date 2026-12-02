# Russian detection runtime candidate

GOAL #623, stage 1. This is a stateless detector for a separate VPS. It returns
spans in the submitted text. It does not mask text, issue replacement IDs,
resolve identities, store mappings, cache requests or call an external model.
The gateway owns replacements, overlap resolution and failure policy.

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
returns `[]`. Only the two shown request fields are accepted.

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
Bank accounts and passports have no independent validity check here and can
match unrelated numeric IDs. A ten-digit INN can overlap `PASSPORT_RF`.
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
`spacy` selects the separate `create_spacy_analyzer()` factory. It uses the same
RF/global recognizer composition, native `SpacyNlpEngine` and native
`SpacyRecognizer`, without the Slovnet adapter. No models run in parallel.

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
  -r requirements-spacy-candidate.txt
export ANONYMIZER_NER_BACKEND=spacy
# Start the same bounded Gunicorn command and use the same API tests/evaluator.
```

The factory refuses a missing/different installed checkpoint before creating
the native engine, preventing its implicit download path. The API, source
offsets, fixtures and evaluator stay unchanged. Keep the existing 1 GiB limit
and record actual memory and latency rather than assuming the model fits.

Only this candidate sets the passport recognizer's native entity threshold to
0.7. Native `LemmaContextAwareEnhancer` raises a passport's base 0.4 score to
0.75 when a nearby recognized context word is present. Unlabelled ten-digit IDs
stay at 0.4 and are filtered. The tradeoff is explicit: an unlabelled real
passport can now be missed. Applying this threshold to the baseline's no-op
NLP engine would discard all passport matches and is intentionally avoided.
Other RF detections retain their existing patterns/checksum owners.

This model is also news/Nerus based. It is not an OCR-correction or
complete-address solution.

## Measured comparison and next decision

The actual dedicated Linux VPS ran both candidates separately under the same
1 GiB process limit, using the unchanged seven synthetic cases and 33 annotated
spans. Both HTTPS health routes responded successfully; the baseline's four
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
