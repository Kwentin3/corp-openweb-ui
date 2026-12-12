# Brotli dependency compatibility for OpenWebUI 0.12.2

Replace the upstream-pinned `brotlicffi==1.2.0.1` with the published
`brotlicffi==1.2.1.0` wheel. This is a runtime dependency correction; it changes no
OpenWebUI source, HTTP headers, embedding model, dimensions or RAG policy.

The observed native embedding failure was `Can not decode content-encoding: br`,
with the inner CFFI error `_ERROR_FORMAT_PADDING_1`. A public synthetic response
reproduces the same aiohttp failure with 16 KiB HTTP chunks fed in 64 KiB transport
segments. The original decoder fails; the published replacement decodes all
7,768,000 bytes exactly. The original 128-byte transport probe had passed and
therefore did not represent the failing boundary.

The [official PyPI changelog](https://pypi.org/project/brotlicffi/1.2.1.0/) records
the stale unconsumed input fix in 1.2.0.2 and the subsequent 1.2.1.0 release.
The latter retains that correction and includes the current libbrotli decoder fix.
Wheel origin, hash, license metadata and qualified platform are in
[manifest.json](manifest.json). The CPython 3.9 `abi3` Linux x86-64 wheel is
compatible with the tested CPython 3.11 runtime; other platforms are outside this
bundle's qualification. The wheel contains its publisher's MIT license; the
publisher identifies embedded libbrotli as Apache-2.0.

Use native pip through the existing runtime Dockerfile and build context. The
vendored wheel keeps the established BuildKit `--network none` build possible:

```sh
(cd "$BUNDLE" && sha256sum -c wheel.sha256)
python -m pip install --disable-pip-version-check --no-cache-dir --no-index \
  --no-deps --require-hashes --find-links="$BUNDLE" -r "$BUNDLE/requirements.txt"
python "$BUNDLE/verify_codec.py"
python -m pip check
```

Baseline and corrected `pip check` both passed against the immutable accepted
image. The correction was tested in an isolated container using a temporary pip
target, with networking disabled and no application volume mounted. Production
installation and native index recovery are separate release steps.

Remove this override after a qualified upstream image supplies a corrected decoder
and passes the same native chunk-boundary and dependency checks.
