# GOAL #623 — source prototype

This directory is an experiment, not an enabled deployment. It adds a native
`CustomGuardrail`, using `default_on`, `apply_guardrail` and LiteLLM's own
request/nonstream extract/writeback translators. LiteLLM remains the only
provider, stream serializer and financial gateway. No core files change.

The pinned Responses input translator scans only `content`, omitting
`function_call.arguments` and `function_call_output.output`. The narrow
`ResponsesInputHandler` subclass projects those two fields through the native
content extractor/writeback. The actual pre-hook selects this subclass; its
base class alone is not claimed to cover those fields. The remaining input,
including opaque reasoning and item/call IDs, stays in place.

Boundary ownership:

- detector: Presidio-compatible `/analyze` with `{text, language: "ru"}`;
- entity replacement and the current request's reverse map: this guardrail;
- request map lifetime: the existing native `Logging` object;
- stable markers: standard HMAC-SHA256 of entity type/value, scoped to a
  verified native user and a configured server secret (at least 32 bytes);
- provider request/response representation: existing LiteLLM translators;
- streaming gap: a small iterator adapter modifies native delta/snapshot
  objects; only unfinished known marker prefixes are withheld per channel;
- trusted operation authorization: existing budget auth/provenance, not model
  names or caller metadata. The prototype has no bypass.

Request state binds its native Logging object identity. A different owner at
response/stream time fails closed, so a complete HTTP restoration pass cannot
hide a copied Logging object carrying a copied map.

Run with the actual pinned LiteLLM artifact and its proxy dependencies:

```sh
python -m pytest -q deploy/litellm-anonymizer/test_native.py
```

Test dependencies: `litellm[proxy]==1.105.1`, `pytest>=8,<10`. Tests use native
`Logging`, translators and Chat stream models; only the external detector is
substituted. No paid LLM call is required. Tests cover full visible history,
system context, tool schemas, arguments/results, auxiliary model names,
nonstream output and live text/tool deltas on both APIs, including split
markers and JSON escaping, marker stability/user separation, unknown markers
and literal underscore suffixes. The iterator yields each native event before
requesting the next upstream event; it does not buffer the full response.

Not yet accepted:

- The deployed artifact and full standalone proxy must establish native
  Logging identity from request translation to response iterator.
- OCR is already verified by the existing `document_ocr` service-operation
  provenance. A bypass needs the auth owner's trusted result. Research has
  no established verified operation binding in the inspected auth path.
- Stable pseudonyms are rebuilt from complete visible history on each request;
  unknown markers (including truncated history) fail closed. Real encrypted
  reasoning continuation remains unverified; reasoning is never dropped.
- Native Responses refusal/reasoning-summary events and alternate tool types
  are not yet covered by this narrow adapter. Unknown opaque payloads are not
  proven anonymous by the visible-text tests.
- Native image inputs pass through this source experiment. The accepted
  external OCR disclosure does not authorize arbitrary chat-image disclosure;
  a production candidate needs the verified OCR binding or a closed refusal.
- A stream ending inside a full marker prefix is blocked. Literal short
  underscore suffixes are flushed through native delta objects; Responses
  sequence numbers stay ordered. Earlier safe deltas can already have reached
  the client; no retroactive success is claimed.
- Tool schema identity/key PII is rejected. Descriptions/defaults/enums can be
  masked, while structural keys and identity stay with the native owner.
- Detector errors, malformed spans, crossing spans and malformed tool JSON
  block the affected request; there is no global fail-open.

The next acceptance step is native proxy execution against a synthetic local
provider, followed by the real trusted operation and multi-turn boundaries.
These source tests alone do not qualify production or browser acceptance.

`test_proxy.py` is the complete CLI/HTTP probe (Linux only). Run it inside the
bounded test supervisor with `python -m pytest -q
deploy/litellm-anonymizer/test_proxy.py`. It starts the stock `litellm` CLI and
substitutes only a stdlib HTTP provider/detector plus native `custom_auth`
synthetic identity. It reuses `responses_events` from the existing
`scripts/goal584-budget-proof/mock_provider.py`; that source path must also be
present. Provider delivery pauses after its first plain text delta until the
HTTP client receives it, directly distinguishing live output from buffering.
The test owns shutdown and bounded termination; the outer Linux supervisor
still owns resource/deadline limits.

The two test aliases use distinct classic OpenAI backend names. LiteLLM
registers mode on the shared backend: giving one backend both chat and Responses
aliases caused both fixture routes to use Responses. The HTTP probe now asserts
the actual provider endpoint as well as the returned content/tool arguments.

The constructor requires `detector_url`, `detector_token` (the runtime's existing
transport bearer), and `server_secret` (the stable-marker HMAC key). These are
server configuration, never request metadata. The remote detector URL must use
the deployment's authenticated encrypted ingress; bearer auth itself adds no
transport encryption.
