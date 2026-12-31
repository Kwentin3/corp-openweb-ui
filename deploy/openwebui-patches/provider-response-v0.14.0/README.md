# Provider response admission for OpenWebUI 0.14.0

Rebases the approved opt-in contract onto the exact native release. Continue's
error clear and durable running transition remain entirely upstream-owned.

Native transport failure handling, interrupted output preservation, usage
handling and stopping further tools on a provider failure remain native.
Retained deltas admit provider objects before native effects, require protected
EOF before tools/final success, checkpoint an admitted tool round through Chats,
report private async admission failures after a SQL-first partial save, preserve
the native Responses carrier and close each native response callback once.
The existing native relay is passed to cleanup_response; no closer registry,
provider client, dispatcher or background state owner is added.

The accepted effect-to-checkpoint window remains non-atomic. A tool may have
acted before a failed save; this package adds no automatic retry. Default-off
selection and the unprotected native route remain separate from this contract.

manifest.json and the three public patches pin the exact pre/post files.
apply_response.py validates all three files before writes. The existing
verify_installer.py component groups pass on actual 0.14 AST boundaries.
verify_runtime.py still requires qualification in the built Linux image; no
runtime, provider or product acceptance is implied by source checks.

Remove each retained delta when a pinned upstream release owns equivalent
admission, durable checkpoints and cleanup and passes the affected native
contracts without that delta.
