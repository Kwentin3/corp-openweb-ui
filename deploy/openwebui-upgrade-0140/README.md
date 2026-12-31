# OpenWebUI 0.14.0 source profile

Uses the existing scripts/goal584-budget-proof/build_office_profile.py.
Official source: f8e9e6cef585b4bb83029d717ac4bef47ddb2a28.
Official runtime and its immutable digest are pinned in runtime.Dockerfile;
the base uses Python 3.12. Native frontend build uses the existing pinned Node 22.
The frontend runs native npm run build. The pinned package owns crypto prebuild
verification, Pyodide fetch, npm version variables and its 12 GiB Vite heap.
The profile creates no RAM or swap resources; the operator must prepare an
admitted Linux builder with sufficient memory/swap before running it. The
artifact receipt records the actual command. Existing disabled source maps and
all source, dependency and image pins are preserved.

The existing builder requires a clean committed source and an independently
prepared Linux runner/Buildx owner. Supply its existing --builder/--docker-config,
a fresh --work-root and an in-root --receipt; --webui-only leaves Office unbuilt.
No new installer, service launcher or data migration runner belongs here.

Runtime context packages only reviewed public code and the complete bound native
frontend. Continue fixes, PDF probe and corrected Brotli dependencies are native.
Retained media/context/status/response/web adaptations remain exact per-version
packages. The previous 0.12.2 profile/assets are preserved for rollback.

Budget/provenance and Guard modules are supplied separately through the existing
read-only [budget](../../compose/openwebui.employee-budgets.compose.yml) and
[anonymizer runtime](../../compose/openwebui.anonymizer-runtime.compose.yml)
overlays, plus the [anonymizer ON overlay](../../compose/openwebui.anonymizer.compose.yml)
when protection is enabled. Use these files from
the same [source release](../litellm-anonymizer/README.md#source-delivery-and-post-write-rollback).
They are not baked into this WebUI image. The ordinary Compose targets provide
the import aliases; private HOME qualification aliases are not required.

Source-level checks do not qualify a built image or migrate saved data.
GOAL623 owns the isolated build, backup/clone migration, source/UI binding,
same-ID saved Research continuation, actual provider context and useful document
acceptance. Production is not selected or changed by this profile.
