# Native HTML link metadata, OpenWebUI 0.12.2

**Explicitly approved on 12.12.2026:** «Да, включить этот минимальный патч» for
the exact one-file diff reviewed at `22d2a62e` (+20/−3). Starting GOAL #623 alone
had not authorized it. The unchanged diff is now connected to the existing
runtime Dockerfile, context packaging and release input list. Production and
paid calls remain unchanged; image and ordinary-user acceptance are separate.

The pinned `SafeWebBaseLoader` already owns the HTTP response and HTML DOM, but
returns only source/title/description/language. Stock `get_content_from_url`
therefore cannot preserve the current Research chain from a redirected page to
its PDF link. The old Research adapter copied the probe/binary/downloader route
and reparsed the response. That copy is removed in the candidate.

`metadata.patch` changes one native file after the existing #32523 backport.
`lazy_load` passes the final URL of a successful HTML response to its existing
`_document_from_html`. That method uses the same soup to resolve `<base href>`
and anchor hrefs into `Document.metadata.final_source` and `links`. It leaves
the original `source`, extracted text and other metadata intact. The adapter
only projects these native values and validates URLs. It preserves all distinct
native hrefs in DOM order, including a new PDF after the first 512 links. The
existing signed execution descriptor binds the complete result and its actual
operation arguments. On the following request, the same actor/chat's native
history must contain the exact call/result pair before `trusted_inputs` qualifies
it. The gateway checks a chosen address in the qualified result's structured
`links`/`final_source` or Search row `link`; prose, nested JSON and another tool's
lookalike result grant no URL authority. Text and all result values still receive
ordinary masking. No suffix prioritization or duplicate URL-hash registry is
used. The existing 512-entry URL hash field remains readable for prior receipts;
new Search/Fetch results add only their whole-result digest. Receipt/checkpoint
size limits and codecs are unchanged. Storage/signature failures retain the
source result and stop model continuation. Native document metadata and its
Website/Files/Knowledge RAG indexing shape remain unchanged.
It calls async `get_content_from_url(request, url, user=user)`;
the approved #640 owner handles native File identity, ACL and Luna OCR.

No additional HTTP request, parser, provider, storage, cache or monkeypatch is
added. SSRF transport, headers, SSL, redirect settings, timeouts, fallback and
raw-PDF rejection remain in the native owners. PDF results retain each native
`file_id` alongside its source URL. Content-length truncation remains solely a
returned-tool-text limit; it does not limit OCR cost or stored File content.

The exact input is the `source_sha256` in `manifest.json`: OpenWebUI commit
`6a18585ff4c2e5f6805f682222cfbc46dc669ef8` plus the existing
`web-pdf-probe-v0.12.2/upstream-32523.patch`. The separate accepted File handoff
must also be present for the adapter's binary path. On a disposable source
fixture, use native Git with LF bytes:

```text
git -c core.autocrlf=false apply --check metadata.patch
git -c core.autocrlf=false apply metadata.patch
python deploy/openwebui-budgets/tests/verify_anonymizer_native_loader.py SOURCE_ROOT deploy/openwebui-budgets/anonymizer_native.py
python deploy/openwebui-patches/web-file-handoff-v0.12.2/verify_handoff.py SOURCE_ROOT
```

The first probe executes the actual version-bound native helper and loader
bodies with real requests dispatch and BeautifulSoup/lxml; network, Config,
upload and Files are isolated fixture boundaries. It follows
Search-result URL → redirected HTML/base/href → PDF → native File with original
bytes and actor-bound completed text, using two native HTML requests and one
native binary request. The existing handoff probe covers failures, raw-PDF
fallback and cancellation. Neither probe calls an OCR/model provider or proves
browser acceptance. The probe emits source hashes so evidence stays tied to the
reviewed bytes. Its large-page case follows the newly discovered 1627th href
to the native PDF/File path while retaining complete useful text and DOM order.

The existing `active-ci` component job applies exact source/patch/candidate SHA
checks in the pinned image, then runs the same offline native-body probe from
the read-only candidate source, with network disabled and bounded resources.
Runtime-context tests verify this bundle also survives the committed Git export.

Other configured loaders and `SafeWebBaseLoader.alazy_load` retain their previous
metadata behavior; this patch is limited to the actual native Fetch path.
Removal requires a qualified upstream equivalent, as recorded in the manifest.
