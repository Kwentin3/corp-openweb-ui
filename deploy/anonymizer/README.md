# Dedicated detector deployment

This is the native systemd deployment of `services/anonymizer`, separate from
the existing portal and LiteLLM process. It adds no installer, container engine,
model gateway, mapping database or supervisor. The service is an authenticated
TLS detector; all substitutions remain with the gateway extension.

On 2026-12-02 the dedicated detector service and health timer were installed
and enabled. Authenticated HTTPS was verified from the existing gateway
container, including restart recovery, unauthorized requests and wrong-CA
rejection. The portal guardrail remains disabled: detector recognition quality
and the complete user workflows have not passed acceptance. Keep actual addresses, port forwarding,
credentials, certificate private keys, installation reports and rollback
selectors in the private operations record, outside Git.

## Native layout and installation

Use a dedicated system account `anonymizer` with no login shell. Install a
reviewed source snapshot into a root-owned versioned directory under
`/opt/corp-anonymizer/releases/`, with `current` pointing to the selected
`services/anonymizer` directory. Use the distribution's Python and `venv` and
native pip with the selected pinned requirements and an installation report.
The service's virtual environment selector is `/opt/corp-anonymizer/venv`.
Prepare replacements in root-owned versioned directories under
`/opt/corp-anonymizer/venvs/`, using native venv/pip and an installation report.
The selector may be a symlink to the chosen environment. Do not update an
environment while its worker is using it. Stop the service before changing
either selector; switch both only when both reviewed inputs change. Retain the previous environment
and both selectors for rollback. An older installation with a real `venv`
directory must preserve that directory before introducing the symlink.

Models are root-owned, readable by the service, under
`/var/lib/corp-anonymizer/models`; they must exist before startup. Preserve their
actual hashes and package versions. Do not run package installation or model
downloads from a service startup command.

`/etc/corp-anonymizer/analyzer.env` is root-owned mode 0600 and contains the
random detector token (at least 32 printable ASCII characters), the selected
`ANONYMIZER_NER_BACKEND`, `ANONYMIZER_MODEL_DIR` and text limits described by
the service README. systemd reads it before changing to the unprivileged UID.
No real value belongs in this repository.

The opt-in ruBERT/SM source candidate uses
`services/anonymizer/requirements-rubert-candidate.txt` and selects
`ANONYMIZER_SPACY_MODEL=ru_core_news_sm` with `ANONYMIZER_NER_BACKEND=spacy`.
Alongside the retained Slovnet/Navec assets, stage the exact verified release
pack in the existing model directory as documented in the service README.
Startup verifies its immutable manifest and files, then loads ONNX Runtime CPU
for ruBERT. The legacy Slovnet/Navec weights belong to the legacy backend and
rollback. Retain the prior source,
environment selectors and verified weights for rollback. Install the matching
detector before its gateway opts in to public-occurrence ranges over the existing
`/analyze` path. The [service README](../../services/anonymizer/README.md)
describes the current package and asset pins. See [#623](https://github.com/Kwentin3/corp-openweb-ui/issues/623) for current validation and remaining acceptance, and the [historical SM candidate report](../../docs/reports/2026-12-05/GOAL623_SM_NATIVE_QUALITY_CANDIDATE.md) for the earlier composition.
The selected SM838 environment was exercised in the bounded two-worker trial
below. This documentation does not change deployed environment/source selectors
or establish complete recognition-quality or user-workflow acceptance.

Install the three checked-in unit files into `/etc/systemd/system/`, run
`systemd-analyze verify` on those exact files, then `systemctl daemon-reload`
and `systemctl enable --now anonymizer.service anonymizer-health.timer`.
The unit defaults to three sync workers, one thread each, within the unchanged
4 GiB/2 CPU/96-task limits and Gunicorn timeout 30/grace 5 seconds.

On **2026-12-16**, a separately approved source-only update selected
`462cbf99` / field `8ee909b2…`, retaining address `e23322ab…`, the DAWG2
environment, unit `71738d6c…` and the same three workers/2 CPU/4 GiB/96 tasks.
Only the existing field context and its tests changed. The two saved HTTPS
POSTs returned exact accepted JSON: first10 **17.582837 s / 519 spans**,
known90 **8.750692 s / 1111 spans**. Same-worker warmth was not established;
this is not whole-main, p95 or three-employee acceptance. The prior f582
three-worker installation is the immediate fallback; neither its environment
selector nor the unit was rewritten. No daemon reload or model installation
was needed. The finite controller, task staging and both SSH clients are
closed; the updated detector remains running. Source/quality and the changed
large-PDF path were qualified on HOME before this update. The existing native
field fixes preserve declared ordinary party roles without weakening complete
company names or externally known values. Portal privacy remains disabled.

The front-end administrator has since confirmed the DNS/HTTPS entry and owns
its certificate renewal. That does not describe the internal backhop or add
an additional inferred proxy to the architecture.

On **2026-12-15**, an explicitly approved native NN pilot installed source
`f5829962` / address `e23322ab…`, the prepared DAWG2 environment and the
three-worker unit `71738d6c…`.
Native `systemd-analyze verify` returned 0. Two sequential
authenticated backend HTTPS POSTs returned HTTP 200 and exact full parsed JSON:
first10 in **17.412454 s / 519 spans**, known90 in **17.814999 s / 1111 spans**.
They passed through the three-worker pool; per-request worker assignment and
same-worker warmth are unknown.

The initial setup failed before either saved POST because health was requested
before listener readiness. Rollback recovered the previous service, confirmed
by health 200 and one empty `[] -> []` POST 200. The corrected attempt changed
only bounded listener/worker readiness before health, not source, unit or models.
The previous source, real venv and two-worker unit remain preserved for rollback.
After the accepted pilot, NRestarts and OOM events were 0; task controllers,
temporary stage and both SSH clients were closed. The detector was intentionally
left running.

Earlier on the same date, an isolated check of `f5829962` used three workers/
2 CPU and a tighter 3 GiB cap: after three distinct workers were warmed, the
three parallel known90 requests completed in 13.163219/13.298667/13.266781 seconds
with exact replies. It was one warmed detector cohort, not full-main-turn, p95,
cold or three-employee acceptance. The installed pilot likewise does not accept
the 15-second full-main-turn target, p95, three real employees or ordinary
Research -> DOCX/Mini. Frontend/backhop TLS configuration and the renewal owner
remain unverified; backend HTTPS alone does not establish them. Portal privacy
was not enabled and no paid call was made. Required `active-ci` remains open. See the
[CPU report](../../docs/reports/2026-12-15/GOAL623_CPU_PDF_NATIVE.md).

The source retains up to 256 exact fragments and native address parts in each
worker's RAM, potentially including PII, until eviction or worker exit; there
is no TTL. Dynamic protection, known values and mapping decisions run again.
Any later explicitly approved pilot update must verify the current source/
environment selectors and service UID, reuse the retained prepared DAWG2
environment and read-only models without installs, and preserve its previous
source, environment and unit alongside the retained two-worker rollback assets.
Stop the service before the reviewed selector changes; preserve unchanged
selectors and reload only a changed reviewed unit. Check authenticated HTTPS
and source/reply pins. A failed
health, pin, reply or service check calls for rollback through the same native
service. CI remains mandatory; a billing
lock is not a waiver or permission to merge or activate the portal guardrail.

Historical evidence: on 2026-12-08, a bounded
TTIN1→2/TTOU2→1 trial of the explicitly selected spaCy/SM838 environment and source
completed the actual three-user full-context workload in **10.334188145 s**
against the strict 15-second limit (299 checks, nine fixed LLM leaves, paid0).
Observed API cgroup memory peak was **954863616 B**, with no OOM/max events.
The trial restored one worker; checking in this default does not deploy it.
Earlier one-worker SLA failures remain evidence, and this fixed-LLM result
does not establish browser UX, complete quality acceptance or a general SLA.
See the [runtime report](../../docs/reports/2026-12-06/GOAL623_WORKSPACE_REAL_RUNTIME.md).
`systemctl stop anonymizer.service` stops its complete cgroup.
The detector's 30-second hard worker timeout must
remain below the regex library's 60-second skip-on-timeout behavior.

## TLS, GATE and direct gateway requests

`GATE` is a historical label for the public HTTPS entrypoint, not evidence of
an additional VPS. The actual public 443 forwarding configuration and its owner
remain unverified. The checks below describe the required TLS properties;
they do not prove the live topology. Resolve this gap before release acceptance.

Use the administrator's existing restricted HTTPS ingress (GATE). Verify the
public listener and the HTTPS connection to the detector separately. A valid
public certificate alone cannot establish the upstream protocol or CA policy.
Restrict the ingress listener to the actual portal egress
source; preserve the separately agreed SSH route. Store the private forwarding
parameters in the operations record, not in public examples.

Put `server.pem`, `server.key` and `ca.pem` in `/etc/corp-anonymizer/tls`.
The directory is root:anonymizer 0750; the leaf key is 0640. The leaf certificate
must include the actual backend destination and loopback IP in its SANs. Its
private CA signs the backend certificate; keep the signing key separate from
the runtime files. The gateway verifies GATE's public frontend certificate with
the existing public trust bundle. Do not mount the backend-only CA as the sole
frontend trust anchor. Backend verification belongs to the GATE administrator;
record that configuration separately rather than inferring it from a successful
frontend request. Do not disable TLS verification or replace the gateway's
existing provider/proxy trust bundle.

The native health timer checks HTTPS and warns through a failed systemd unit
when the leaf has less than 14 days remaining. Observe `systemctl --failed`,
`systemctl status anonymizer.service anonymizer-health.service` and the bounded
journal through the existing operator workflow. Certificate renewal uses native
OpenSSL/the existing certificate owner, followed by a service restart and HTTPS
check. This timer does not send external notifications or renew certificates.
Record each certificate’s expiry and renewal owner in private deployment
evidence. Before the warning date, verify that the administrator can renew the
backend leaf with the existing CA. Preserve its required SANs and file modes.
Verify the new chain before switching, and retain the old key and certificate
together for rollback. Check the health unit and an authenticated request over
the full route after the restart. The timer covers only the detector leaf.

Use the shared `compose/openwebui.anonymizer-runtime.compose.yml` in both modes.
Add `compose/openwebui.anonymizer.compose.yml` last for ON. Its native guardrail
configuration includes the same `EMPLOYEE_BUDGET_CONFIG_FILE` used for OFF.
See [the switching runbook](../../docs/ops/UPDATE_ROLLBACK_RUNBOOK.md#переключение-защиты-на-стенде-662).
Mount only the public certificate trust
bundle appropriate to the actual frontend. Put detector
token and mapping secret in the protected gateway env file; use an explicit
detector CA with the extension's HTTP client. The native `DetectorClient` sets
HTTPX `trust_env=False`, so its authenticated HTTPS connection ignores environment
proxies and uses the explicitly configured CA. This does not change proxy or
trust settings for other gateway/provider clients. For other HTTP tools that
honour proxy environment variables, append the exact API host to both `NO_PROXY`
and `no_proxy`, preserving their existing values. Direct detector access does
not depend on those environment exclusions.

Before activation, test authenticated HTTPS from the actual LiteLLM container,
unauthorized access, wrong CA, request failure and restoration after restarting
the detector. A successful local `/health` or SSH connection is insufficient.

## Failure and rollback

If the detector, TLS verification or processing fails, protected requests must
stop before the provider call. Restore the last accepted detector source,
environment and certificate selection using the same native service. Restart
the service and verify authenticated HTTPS from the gateway before declaring
recovery. Stop/restart and certificate renewal must not open a plaintext path.

Restore gateway selectors through the existing Compose owner if an extension
release fails. Disabling the guardrail is not an automatic incident workaround:
it would disclose original data. Any emergency change to disclosure requires
the owner's explicit decision. Keep portal history and rollback assets intact.

Do not enable unrestricted upstream request/response logging. Detector access
logs are disabled; application failures log only exception class. The existing
OpenWebUI `provider-context` observer runs before masking and must remain off
outside an explicitly bounded, private, permitted diagnostic reproduction.
