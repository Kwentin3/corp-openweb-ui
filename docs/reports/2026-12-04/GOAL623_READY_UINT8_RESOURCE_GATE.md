# GOAL #623: ready UINT8 native resource gate

The pinned ready artifact loaded and executed through the existing native
factory on the assigned X5670 VPS. The first 5,000-character control took
**10.693883 s**, exceeding the **2 s** resource gate. The run stopped before
the whole-three-document quality screen. This is one directed measurement,
**not p95, API acceptance or a completed quality result**.

## Reproducible identity

| Item | Binding |
| --- | --- |
| Product source | `048a2f2b7fd36da06932a218ec3101772df3b490` |
| Factory | `create_gliner_onnx_analyzer(model_dir, asset_dir, cache_dir)` |
| Artifact | [`onnx-community/gliner_multi-v2.1`, revision `6ddaeb9413b0e71ad8457da1aab378a165b24058`](https://huggingface.co/onnx-community/gliner_multi-v2.1/tree/6ddaeb9413b0e71ad8457da1aab378a165b24058), `onnx/model_uint8.onnx` |
| Artifact bytes / SHA256 | `349120961` / `615a7a36da389066de2bf52a77015577123f9eca870f98f3de99d5cb10e1c48d` |
| Native dependencies | Presidio `2.2.366`, GLiNER `0.2.30`, ORT `1.20.1`, ONNX `1.17.0`, CPU Torch `2.7.1+cpu` |
| Existing graph | spaCy-small / Slovnet / RF / source-field / address owners, plus stock GLiNER restricted to declared ORGANIZATION input labels |
| Local layout | `model_quantized.onnx -> model_uint8.onnx`; an asset alias, without conversion or source-factory changes |

All configuration, tokenizer, special-token and SPM companions came from the
same pinned tree. No remote Python, package installation, export or
quantization was performed in this run. Exact equivalence to the earlier
`urchade` checkpoint revision `443d26d…` is **unknown**. The upstream base model
declares Apache-2.0; a separate derived-artifact license was not found in the
pinned community tree. This report does not resolve that licensing question.

## Actual profile and result

The probe used CPUQuota **200%**, MemoryMax **4 GiB**, swap **0**, TasksMax
**128**, offline `AF_UNIX`, ORT **2 intra-op / 1 inter-op / SEQUENTIAL** and
one thread for Torch/BLAS/Rayon. Admission required MemAvailable at least
5 GiB and disk at least 4 GiB. The whole run had a fixed 540 s native deadline
and 600 s local TTL; download/probe caps were 300/180 s.

| Observation | Result |
| --- | --- |
| Parallel pinned download | 199.627 s, four HTTP 206 ranges; exact size/SHA matched; bounded curl retries completed |
| Standard ONNX checker | PASS: IR7, default opset14, `com.microsoft` opset1 |
| Initializer types | FLOAT: 243; UINT8: 164; INT8: 4; counts describe initializers, not parameters |
| Actual factory session | CPUExecutionProvider, actual 2/1 ORT threads; native six-input schema accepted |
| Existing synthetic sanity | Fully covered |
| First 5k control | **10.693882858 s**, tail email fully covered |
| Probe peak process RSS | **1,768,828 KiB** (about 1.69 GiB) |
| Complete probe unit | 44.985 s wall / 40.900 s CPU, no ISA error or OOM |

The timed call excluded artifact checking and factory loading and followed
the short sanity call. It used the existing 5k control, SHA256
`a580823eb53657b9eaeb0eda150b9647a221f9111dd46a16e77d71f9d7463a80`.
It was not repeated. The artifact name alone was not used as proof of dtype,
schema, ISA compatibility or equivalence to an earlier checkpoint.

## Cutoff and retained assets

Whole-three-document coverage, preservation of the 42 baseline values, alias
gains, negatives, role markers and roundtrip were **not measured**. Neither
were full JSON/context projection, seen-v3 quality, a fresh independent set,
25k latency, concurrency or p95. User criteria remain 98% identity closure,
100% clearly signed requisites/contacts, no wholly missed participant/company,
unchanged marked negatives, extra masking at most 1%, and 2/10 s latency
targets. Overall quality remains **FAIL**; no production acceptance follows
from successful model loading.

Managed run `d8bd80ade05845fca35217ef7ab1fb29` ended with exit1 and confirmed
cleanup. Both `goal623-ready-uint8-{download,probe}-6ddaeb94.service` units ended
with MainPID0, empty ControlGroup, inactive/dead. The probe snapshot and curl
chunks/configuration were removed. No mask-replay container was started.

Read-only pinned assets and their manifest are intentionally retained at:

`/home/razr/goal623-stage1/onnx-candidate-048a2f2b-20261204-docopt/ready-uint8-6ddaeb94`

The qualified environment remains in the sibling `venv/`. Earlier FP32
artifacts and OOM receipts were preserved. Product source, production defaults
and shared environments were unchanged by this probe.

Private evidence under `local/goal623-stage1/`:

- `quality-native-ready-uint8-receipt.json`
- `quality-native-ready-uint8-asset-manifest.json`
- `quality-native-v3-ready-uint8-6ddaeb94-quality-receipt.json`
- `quality-native-v3-ready-uint8-6ddaeb94-{artifact-inspection,session-inspection,resource-gate}.json`

Any subsequent hardware measurements or quality qualification are separate
evidence. They must retain the artifact/source/input bindings and do not
weaken the existing acceptance criteria.

## Subsequent current-server hardware qualification

The user authorized completing the same-artifact quality screen and short
hardware measurements despite the initial 2 s cutoff. Frozen source
`8bfb79e7c154e1ae47168f7fa5a10f8416a9b6c9` adds only optional
`ort_intra_threads=2` to the same factory; the production default is preserved.
The artifact, qualified environment and scorer stayed unchanged. Accepted
artifact checking was not repeated, and no ONNX GraphProto was kept alongside
the runtime. Each profile used a fresh worker.

The assigned host exposes four X5670 vCPUs at 2.93 GHz, without AVX/AVX2.
This was an 8 GiB host / 4 GiB worker test, including two concurrent calls in
one worker. It establishes neither a minimum RAM specification nor production
capacity. Both workers had swap0, PIDs128, offline AF_UNIX, ORT inter-op1 and
SEQUENTIAL, other libraries' threads1. Actual worker `cpu.max` was respectively
`200000 100000` and `400000 100000`; `memory.max=4294967296`, `pids.max=128`.
The fixed deadline was 720 s from admission, local TTL800, each profile cap250 s.

| Native measurement | 2 CPU / ORT2 | 4 CPU / ORT4 |
| --- | ---: | ---: |
| 5k, three samples (s) | 10.740 / 10.612 / 10.659 | 6.154 / 6.240 / 6.152 |
| 5k median (s) | **10.659** | **6.154** |
| 25k, three samples (s) | 53.798 / 53.882 / 53.638 | 31.304 / 31.659 / 31.751 |
| 25k median (s) | **53.798** | **31.659** |
| Mean request CPU time, 5k / 25k (s) | 20.784 / 104.504 | 23.055 / 116.945 |
| Factory startup, imports included (s) | 13.881 | 13.810 |
| RSS after startup / short warmup (KiB) | 1,597,776 / 1,606,884 | 1,645,552 / 1,654,768 |
| Maximum request RSS, sampled every100 ms (KiB) | 1,689,580 | 1,744,944 |
| Peak process RSS (KiB) | 1,714,432 | 1,744,536 |
| Actual worker cgroup memory.peak (bytes) | 1,634,000,896 | 1,659,711,488 |
| One ThreadPool2 batch, 2×5k total wall (s) | 21.981 | 14.212 |
| Batch throughput (requests/s) | 0.09099 | 0.14073 |

The 4 CPU peak process RSS is about **1.664 GiB**. RSS and cgroup charging
measure different things; neither observed peak is a minimum RAM requirement.
Actual worker paths were `/system.slice/goal623-uint8-hardware-{2,4}cpu.service`,
read from each worker's `/proc/<MainPID>/cgroup`. The earlier outer launch
process's 2.3 MB figure is not the model's memory usage.

Doubling CPU improved median latency about **1.7×**. Even at four CPUs, the
unchanged 2/10 s targets need approximately **3.1× the measured per-request
throughput**. This is a gap estimate, not a promised CPU model or core count.
These are three directed samples per size, **not p95**, HTTP/API latency or a
production queue/load test. Tail email coverage passed on all calls. The
parallel batches used the same factory and standard-library ThreadPoolExecutor;
their total wall time includes scheduling and contention, without an API queue.

The full three seen documents, input SHA256
`8221599b6368a559a75c4eb7cc1aa0c5dc0afa8c1e58b427d753dab674f5d72e`,
closed **42/45** values: all42 baseline values were preserved, but **0/3** missed
aliases improved. Signed RF values10/10; marked negatives0; extra masking0.
Actual `_mask_spans` / Session replay had cross-subject markers0, no wholly
missed subjects and exact roundtriptrue. Quality is **FAIL**: this candidate is
not final. Full JSON/context, independent acceptance and API p95 remain unqualified.
No paid model/API calls, package changes or production mutation occurred.

Managed run `06f0fd24dae24694849679177e10b034` exited0. Both workers ended
MainPID0, empty ControlGroup/inactive; quality snapshot, replay container and
owned hardware stage were removed. The existing anonymizer service remained
active/running before and after. Retained assets/environment and earlier
failure evidence stay at the paths above.

Additional exact private evidence under `local/goal623-stage1/`:

- `quality-native-uint8-hardware-receipt.json`
- `quality-native-uint8-hardware-{2,4}cpu.json`
- `quality-native-uint8-hardware-{2,4}cpu-worker-limits.json`
- `quality-native-v3-ready-uint8-hardware-analysis-result.json`
- `quality-native-v3-ready-uint8-hardware-role-result.json`
- `quality-native-v3-ready-uint8-hardware-{quality,role}-receipt.json`
