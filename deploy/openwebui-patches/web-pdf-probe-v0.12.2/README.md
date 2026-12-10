# Upstream PDF probe fix for OpenWebUI 0.12.2

Exact backport of merged [OpenWebUI #32523](https://github.com/open-webui/open-webui/pull/32523),
merge commit `a5942da0a264b4e97a5d6a18adea7d4fcbfc275a`. The original browser
headers now belong to `WEB_LOADER_HEADERS`; the SSRF-safe Content-Type probe uses
the same headers and configured SSL verification as the web loader. Sites refusing
the previous probe can therefore route their PDFs to document extraction.

The supported source is 0.12.2, commit
`6a18585ff4c2e5f6805f682222cfbc46dc669ef8`. Exact source/result SHA256 values,
patch identity and removal condition are in [manifest.json](manifest.json).
Only the two upstream files change. Existing Files, extractors, SSRF protection,
redirect policy, provider path and frontend remain owned by their existing code.

Apply through the existing runtime Dockerfile; there is no custom installer.
From the upstream source root, with `BUNDLE` set to this bundle's absolute path:

```sh
sha256sum -c "$BUNDLE/source.sha256"
git -c core.autocrlf=false apply --check "$BUNDLE/upstream-32523.patch"
git -c core.autocrlf=false apply "$BUNDLE/upstream-32523.patch"
sha256sum -c "$BUNDLE/candidate.sha256"
python "$BUNDLE/verify_probe.py" .
```

Source/result hashes identify Linux LF bytes. The explicit Git setting prevents
Windows `core.autocrlf` from rewriting the patched files to CRLF during local replay.

The regression verifier executes the actual source functions and loader constructor
in isolation, using mocked HTTP and parsing boundaries. It reproduces a server
rejecting mismatched probe headers/SSL, asserts extracted PDF text for both SSL
settings, and preserves HTML routing and the native fallback User-Agent. These are
component checks; ordinary-user runtime acceptance remains a separate release step.

This fix does not add a general binary-output barrier: probe failures and unknown
Content-Type still select the web loader. It does not supply native File/user
bindings to the web extractor, add persistent caching, choose an OCR policy, or
remove binary output already saved in chat history.

Remove the bundle when upgrading to an upstream release containing this fix after
qualifying the affected PDF workflow and the other retained overlays. The fix is
present in upstream 0.12.3; that fact alone does not qualify this stack's upgrade.
