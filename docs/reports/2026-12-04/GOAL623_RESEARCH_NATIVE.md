# GOAL623: native Research component qualification

The three agreed Research cases passed through their actual OpenWebUI 0.12.2
owners with fixed external leaves. Original names/company/query or an exact
approved URL reached the Research operation; retrieved text reached the next
LLM only with protected values. The positive cases served restored answers with
supplier and recipient roles intact. This is component acceptance, not production
activation or acceptance of a live external search/model.

The owner is ordinary native chat with builtin function calling, not a separate
Research Pipe: `get_builtin_tools` → `execute_tool_call` → `search_web` or
`fetch_url` → request filters → `generate_chat_completion`. Legacy web search
additionally uses native Tasks and `employee_budget_service` for search and
retrieval query generation. Real native User/Models/read ACL/Chats SQL, filter,
signer, gateway auth/admission, protocol codec, native loader and served receipt
remain in the path. The saved-session fixture calls native `main.chat_completion`;
this does not repeat the separate HTTP authentication qualification.

| Accepted case | Owner suffix | Provider HTTP | Search HTTP | Semantic pages / lower page HTTP |
|---|---|---:|---:|---:|
| Responses: search result URL → fetch → protected continuation → useful answer | `132758` | 3 personal | 1 | 1 / 2 |
| CC: original user URL → server DOM link → changed sensitive URL refused | `134941` | 3 personal | 0 | 2 / 4 |
| Legacy: search-query service → search/page → retrieval-query service → protected primary answer | `141603` | 2 service + 1 personal | 1 | 1 / 1 |

Thus accepted evidence contains **9 provider HTTP calls, 2 searches and 4 semantic
page loads**. Owners have prefix `goal623-research-native-20261204-`. Accepted
Responses and CC cases were not repeated while fixing legacy setup.

The signed Research grants were compared to the actual resolved builtin IDs and
schema digests. They do not exempt the primary prompt or arbitrary tools/URLs.
The CC negative attempted a URL containing a person marker; the native guard
reported the unverified-URL refusal and no HTTP request reached that destination.
A residual empty tool dispatch was rejected by the native executor. The legacy
auxiliary requests had no Research grant: actor/root remained the originating
ordinary user/chat, while both query-generation assignments used the separate
fixture service payer; the primary assignment used the user payer.

All actual protected requests retained complete before/after snapshots of
messages/input, instructions and tools. Reconstruction through the actual
Session owner matched every field and order, allowing only native advisory
insertion and equivalent JSON serialization. The legacy primary contained all
seven history messages and the actual loaded page context, with names/company
masked. Its original search query and final answer retained the supplier,
recipient, contract and date. Marker equality alone was not used to infer roles.

Only external DNS/page HTTP, SearXNG HTTP responses, model replies, detector spans
and financial row reads were fixed. No request reached an external inference or
search service; no paid provider call or model download occurred. `SafeWebBaseLoader`, native SSRF
validation and `LOCAL_WEB_FETCH=false` remained active. Fixed DNS/HTTP does not
qualify live connections, redirects or rebinding protection.

Legacy uses `file_context=true` and both query-generation flags, matching the
captured model/config. The isolated reranker configuration is explicitly
`rag.enable_hybrid_search=false`, empty reranking engine/model and batch size 32.
Its state is initialized through native `get_reranking_function` with the native
disabled `rf` branch. Native `item.docs` supplies the loaded document without
embedding/reranking; no embedding callable is installed. Live reranker settings
were not captured, so production reranker parity is not claimed.

Native runs used gateway manifest
`760609a082b2760a9af9b82b8f1efb950ffd528862155bdb937235886f7243a1`
(config `93283c54a537909aefb26727c20efcca9e11faf2ba882cc44dc58dda1a46dc26`)
and WebUI manifest
`a6212d0eebb91af02e4c6cd3a12d1fb1ba3a77faa0c499ab6167f60078515a2c`
(config `22da5524a02f87774fa1694ef4b5f15b44b2a1e7192b571a1bbc39639701bf25`).
Candidate API/product modules were mounted read-only, not rebuilt into a new
image. First Responses used product base `43fe`; CC used `037933a2`; final legacy
used `4102b784`. These source overlays are qualified within that boundary.

| Accepted source bytes | Responses | CC | Legacy |
|---|---|---|---|
| `test_saved_chat_receipt.py` | `c110074f1492c5c700d7d746ce02a78a8fc0524132211524369b36c30356f8a4` | `3f7ce73907b2c2f51a73ada90fa9aa03dd06f492378db89041bb89af31810221` | `a5504df152fb46b3884fdf2a034439675e2c88f7c104e68b7ace1edc8a21fba6` |
| fixed leaf | `d8052542de292b4f0ddad790ca1a0f62194a55909ef9d0eb699ef0bf2013973e` | `d0aaa66b74955a9a749347907caba69130e5b7e487d70123d42e2d4fb7c05045` | `4c45b7f91d0736383811be933427511e79b5b25a5d005b0ffc366d03b0024a22` |

CC/final legacy guardrail overlay SHA256 is
`3a45af8595e193648dca675319dbb0b533161559dc077cc24b97f3c4b90a86e3`;
native helper overlay is
`50590420ed3694fd2a9ab36fbced7920e426e7b0d04163e5ea40fca6d50e4a94`.
The final legacy report SHA256 is
`2e12dff56e0b03039a4961a2a93e63efcc7a8809c61dbca68fd4100ba058a17c`.

Actual provider body SHA256 pins use UTF-8, sorted compact JSON, Unicode preserved
and `allow_nan=false`, in chronological order:

```text
Responses: de5bdf86fd7723ee8e83c7eb8871486a2c6919ca8290948a5265c6af9b1c98cc
           4f2e90b74359ee6f4cb6f685d402b00374f3c257294267e88c862031edb86491
           0c3d3133bf0ad191eab34faddbd5da746e372875711118435f16ec76a58b0e6f
CC:        ed35fc3c430300996ba79087bd564a788a90206cc4d71c235fc4d9fe10092ee3
           6eef69f1f8d04001037d73bc684aa7a89ebac3a5df7a43e406d762b7d2891bd5
           77413d1ae7c0798f11d43477987ba7b8c45b32cce248dcce7f049793ec6958a6
Legacy:    dd35049fe09e0824ac504f4b746248a27b816d2a572106f61589a30fd5949c3a
           dd35049fe09e0824ac504f4b746248a27b816d2a572106f61589a30fd5949c3a
           b8442d2883d14077d1b2c1eba12706efa22ef4a7d547f7eab9ae20bd48f00ecd
```

The two equal legacy bodies are separate native service calls, not deduplicated
participants or billing events. Full payloads and signed scopes remain private.

Four failures remain retained rather than relabelled as passes: `132758` found
the production CC datetime digest defect (fixed through the native JSON encoder);
`134941` found missing fixture service Models/ACL registration; `135619` found
the fixture's false file-context capability and positional role selection;
`140921` found omitted native disabled-reranker startup state. Their exact inputs,
source bytes, logs and receipts remain under private
`local/goal623-stage1/research-native-scope/<owner>/`. Final legacy owner is
`141603`. Every run reached a managed terminal and exact remote remaining was
empty. The final run ID was `bfefc0535e2c43f6827db9558d0252b6`.

The existing supervisor bounded each run to local 560s/gateway 430s/WebUI 300s,
2 GiB total, CPU1 per container, PID128 each, an internal network, no host ports or
production volumes, hard caps of 12 provider/3 search/12 page HTTP calls and 45s bounded
stop/finally. WebUI removed itself with `--rm`; exact gateway/network cleanup
and the empty remaining query establish completion.

The required ordinary-log observation read 12 retained WebUI/gateway stdout/stderr
files plus the three actual printed CLI tails for accepted owners. Exact
fictional originals, URI-encoded variants, sensitive URL prefixes and native
markers had zero matching lines. SQL/history and the explicitly retained private
provider trace were excluded. Receipt SHA256:
`56d86d106dd3732c44ec4b6ccc7729e7122428fad621aee632720c8969081517`.
This finite observation is not a global logging SLA.

Public source extends the existing fixture with `research_native`,
`research_native_remaining` and `research_native_legacy`. Research logic retains
the qualified path: the test file is byte-identical to final native QA, and the
Research model/transport helpers and pre-hook observer have identical ASTs.
Thin fixture callback routing preserves the previous recovery observer body and
ordinary cap 24 and Research cap 12. No CLI ABI, runner, service, product path or
upstream source dump is added. The neighboring `research-profile.private.json`
is an operator input (`source_profile`, `system`, `user_permissions`,
`builtin_categories`), with QA hash
`3c21f5e33cf42becf2e261644f0aa7c21336aa59f79eed2f8679302fee8c2b96`.
It contains captured generic configuration; the native DB actors and business
facts are fictional. Exact profile/caller/payload artifacts remain private, so
the public commit alone cannot reproduce that exact operator input.

Local exact source/AST, CLI help and diff checks accompany this publication; a new
native run is not claimed for preservation-only fixture routing. Root owns
coherent integration and CI. A later real free SearXNG query and public-page fetch,
ordinary portal/autonomous-model acceptance and production activation remain
separate work. Production feature remains OFF; this report does not accept all
of GOAL623.
