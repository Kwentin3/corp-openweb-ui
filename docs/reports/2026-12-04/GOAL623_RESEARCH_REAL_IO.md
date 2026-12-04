# GOAL623: one real native search and page fetch

On 2026-12-04, one real native SearXNG query returned three results and one native
HTTPS page load returned HTTP200. I/O, CA verification and the installed native
URL-guard path were compatible on this sample. **The selected Microsoft URL
returned a move notice, not substantive documentation**: title `This page has
moved`, HTML Content-Length547, parsed text136 characters. No follow-up request
was made. This is an I/O-only result, not autonomous Research, ordinary-user or
anonymization acceptance.

The live installation and this ephemeral process used image
`sha256:39f3fd9c25c2529767a0f4d5a99991216b3eda0d8891b3fcd49c2fd80ba7540a`.
The previous
[Research pipeline qualification](GOAL623_RESEARCH_NATIVE.md) used
`sha256:a6212d0eebb91af02e4c6cd3a12d1fb1ba3a77faa0c499ab6167f60078515a2c`.
These are different image identities. Prior full-pipeline PASS is **not**
transferred to the live39f image. No fresh package/version/digest-label audit or
broader package parity is claimed. This run checked only these actual imported
helper files:

| Native source | SHA256 verified before outbound I/O |
|---|---|
| `retrieval/web/searxng.py` | `8d3d4083584468506d7e587f93ee382604baafcf7f24ece5204ddfe2af821ea9` |
| `retrieval/web/utils.py` | `cdb73fac7fa1e7aadb03e035d022f19b72958189112f6be8c647335bd8fe34a0` |
| `utils/session_pool.py` | `911759c253b07a233203a5fe92d757bba83d96ff59fd6dae2d62b5d999b2eca5` |

The existing SearXNG backend image was
`sha256:e7b769bbf99bbef7c93c1aee2299c085e3f18e3da046fdc59148c0ff1eef6869`.
The native `search_searxng` helper called
`http://searxng:8080/search?engines=duckduckgo+web` once with query
`Microsoft Presidio official documentation supported entities`, count3 and
language `ru`. It completed in 1.291s and returned these real URLs:

1. [Presidio supported entities](https://presidio.dataprivacystack.org/supported_entities/)
2. [data-privacy-stack source document](https://github.com/data-privacy-stack/presidio/blob/main/docs/supported_entities.md)
3. [DeepWiki supported entities](https://deepwiki.com/microsoft/presidio/4-supported-entities)

Those links were returned by search, not independently fetched or validated as
official/current documentation in this run. No synthetic search result or HTTP
response was supplied.

The second operation called native `get_web_loader` → `SafeWebBaseLoader.load`
for [the selected Microsoft page](https://microsoft.github.io/presidio/supported_entities/).
This is the native non-YouTube HTML loader branch; no MIME-probe request or model
was needed. The single observed HTTP response was200 at the original URL with
`text/html; charset=utf-8`; no HTTP redirect occurred. It completed in1.218s.
Parsed text SHA256:
`57281c7dd19674654a56aab281aa736dc13826f9ac396aaba931dfef3ba4cf22`.
The136-character move notice does not establish that the current documentation
body was retrieved. No new URL was followed after seeing this limitation.

The native pool/loader factories, DNS and HTTP were unmodified. Runtime checks
confirmed local-web fetching false and SSL verification true; the HTTPS adapter
was `_SSRFSafeAdapter`. Native redirects remained enabled. A read-only requests
response hook recorded real status/headers/hops. The existing `openwebui_web`
network and credential-free proxy `http://172.18.0.1:8118` were retained, with
SearXNG in native NO_PROXY. Loader config `trust_env=false` and the synchronous
native Session's actual `trust_env=true` were recorded without changing that
installed behavior. This proves compatibility on that configured proxy route,
not a broader SSRF attack/security audit or proxy-internal DNS policy proof.

There was one standard Docker/native Python CLI process, no main/app server,
listener, LLM, neural model/download, new key or production configuration/DB
change. DATA/STATIC were isolated in tmpfs; migrations were disabled.
`WEBUI_AUTH=false` applied only to this keyless library process, not production
or an authentication route. Bounds were one container, 1GiB total/CPU1/PID96,
read-only root, no host ports or production volumes, local180s and timeout120s
TERM+5sKILL **inside** the container. Native search/page timeouts were20s each.
There was no added retry loop; native redirect/connection behavior was retained.

Owner `goal623-real-io-20261204-160419`, managed RunId
`840e4c01726f4b42a1cfa9c0cef904e0`, reached terminal exit0. Native
`close_session` and loader Session.close ran in finally. Automatic `--rm` had
already removed the container when exact addressed stop/rm ran; the final label
query returned code0 with empty stdout/stderr. Shared SearXNG/proxy/network were
not stopped or removed.

Private evidence is retained under
`local/goal623-stage1/research-native-scope/real-io/goal623-real-io-20261204-160419/`.
`run.safe.json` SHA256:
`5e6df66a78755287a2072959b3c475353eeed9727923707a38b1176e498f79d7`;
parsed native result SHA256:
`1a8fcffdc29db03e90faac13032869ed254713fd8e4070e8c980182022d262c5`.
Frozen invocation SHA256 was
`98bc32b4a2a47a8d9ef8a09ccc8a5106bc14d5684821fe49e3a31f173206328b`;
inline native payload SHA256 was
`ee81ec4bbc410395cd1e661799566b94d629a709918051a0cc4d2357c62f939e`.
This report publishes no private inputs, full web body, credentials or new
runner. It does not compose the earlier isolated pipeline proof into acceptance
of the live39f chat/anonymizer workflow.
