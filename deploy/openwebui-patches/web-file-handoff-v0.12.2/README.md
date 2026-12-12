# Native web document File/user handoff for OpenWebUI 0.12.2

This custom integration patch is separate from upstream #32523. It requires the
accepted [probe backport](../web-pdf-probe-v0.12.2/README.md) and changes only
`tools/builtin.py` and `retrieval/utils.py`. Exact LF source/result and patch hashes
are recorded in [manifest.json](manifest.json).

The public tool remains `fetch_url(url)`. Its trusted native user is passed to the
existing retrieval path. The same SSRF-safe HTTP probe, headers, SSL verification,
redirect policy, filename handling and bounded streaming download are retained.
Async orchestration then submits the downloaded binary through native
`upload_file_handler(process=True, process_in_background=False, user=...)`.
This gives the existing document extractor a real native File, its original bytes,
and the requesting user. No downloader, parser, provider, storage or cache is added.

The handler's initial pending snapshot is not treated as completed extraction.
The patch rereads the user-owned native File and returns only completed, nonempty
content. Source URL is retained in native file metadata (`meta.data.source_url`)
and returned document metadata (`source`, `url`, `file_id`, `name`). The HTTP
response closes before native processing; cancellation waits for the current
probe/download/processing owner before closing its resources. HTML and other
callers without an actor retain their existing loader paths. Actor-bound binary
documents other than PDF use the same native upload/extractor contract. Native
`audio/*`, `video/*` and `image/*` MIME families retain their previous loader path;
the handoff introduces no transcription, media-event or image-processing flow.
If the HTML/fallback loader instead returns the observed raw `%PDF-` header after
leading whitespace, the request fails with a text-only extraction error. This
incident barrier does not parse or reload the document or classify other binaries.

Files remain in native Files/Storage for user management, including failed files.
Each fetch can create a new File; there is no custom reuse or expiry. The patch
does not automatically attach files to a chat or repair old saved tool output.

Native `rag.file.max_size` and `web.fetch.max_content_length` keep their existing
meaning, including unlimited behavior when unset. If configured, fetch truncation
still ends with `[Content truncated...]`. Existing Luna OCR owns its byte/page/time
and concurrency limits; this patch neither duplicates nor changes that policy.

Apply through the existing runtime Dockerfile's `web-file-handoff` target. Its base
must already contain #32523. For an incremental build, use the accepted immutable
image through `WEB_FILE_HANDOFF_BASE`; the ordinary full build uses the preceding
`web-pdf-probe` stage. Both paths preserve the established build owner and assets.
From the supported source root, with `BUNDLE` set to this bundle's absolute path:

```sh
sha256sum -c "$BUNDLE/source.sha256"
git -c core.autocrlf=false apply --check "$BUNDLE/files-user.patch"
git -c core.autocrlf=false apply "$BUNDLE/files-user.patch"
sha256sum -c "$BUNDLE/candidate.sha256"
python "$BUNDLE/verify_handoff.py" .
```

The verifier executes the actual changed source with mocked HTTP, Files and native
upload boundaries and real temporary downloads. It covers actor/byte propagation,
authoritative completed/failed state, PDF/non-PDF/HTML routing, source metadata,
native result truncation, configured size rejection and cancellation cleanup.
It makes no provider calls. These component tests do not replace runtime acceptance
through the real native upload/extractor and ordinary-user route.

Remove this custom patch after qualifying an upstream replacement that provides
the same actor-bound native File lifecycle, extraction and user-facing result.
