# OpenWebUI 0.14.0 source profile

Uses the existing scripts/goal584-budget-proof/build_office_profile.py.
Official source: f8e9e6cef585b4bb83029d717ac4bef47ddb2a28.
Official runtime and its immutable digest are pinned in runtime.Dockerfile;
the base uses Python 3.12. Native frontend build uses the existing pinned Node 22.
The frontend recipe retains native prebuild verification, Pyodide fetch and
Vite's npm package-version input, then invokes native Vite directly. Its explicit
5632 MiB heap is one bounded step after the observed 5120 MiB V8 heap exhaustion;
the 6912 MiB build limit is unchanged. Source maps were already disabled and
remain disabled. This step does not guarantee resource fit; another failure
requires a resource decision. The artifact receipt records the actual command.

The existing builder requires a clean committed source and an independently
prepared Linux runner/Buildx owner. Supply its existing --builder/--docker-config,
a fresh --work-root and an in-root --receipt; --webui-only leaves Office unbuilt.
No new installer, service launcher or data migration runner belongs here.

Runtime context packages only reviewed public code and the complete bound native
frontend. Continue fixes, PDF probe and corrected Brotli dependencies are native.
Retained media/context/status/response/web adaptations remain exact per-version
packages. The previous 0.12.2 profile/assets are preserved for rollback.

Source-level checks do not qualify a built image or migrate saved data.
GOAL623 owns the isolated build, backup/clone migration, source/UI binding,
same-ID saved Research continuation, actual provider context and useful document
acceptance. Production is not selected or changed by this profile.
