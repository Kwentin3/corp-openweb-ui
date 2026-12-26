# Final provider context capture for OpenWebUI 0.14.0

Rebases the existing default-off final serialized request observer onto the
native OpenAI-compatible sender. apply_capture.py supports exact stock and
tool-context predecessor hashes. Existing capture and control modules retain
scope, limits, storage, ownership and authorization; no sender or loop is added.

The runtime composition owner is
[the existing profile](../../openwebui-upgrade-0140/runtime.Dockerfile). There is no second standalone runtime recipe in this
version. verify_capture.py runs in the built Linux image using synthetic owned
rows. Native image qualification remains required.

Remove when the selected upstream release supplies an equivalent supported
final-request observation seam and the existing capture contracts pass.
