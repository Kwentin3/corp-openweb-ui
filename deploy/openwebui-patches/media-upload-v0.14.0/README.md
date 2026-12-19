# Native media upload adaptation for OpenWebUI 0.14.0

Source candidate on the exact commit in manifest.json. Image/browser qualification
belongs to GOAL623 and is not claimed by this package.

Retains the approved bounded local upload, native Event accept_upload handoff,
prepared-file metadata, per-message attachment limit, one-at-a-time client queue
and disabled frontend sourcemaps. The native 0.14 knowledge quota receives the
actual streamed byte count. Files, processing, backend queuing and media engines
keep their existing owners.

apply_media.py validates all selected source hashes before writes. The manifest
and media.patch are the input/result identities. Existing installer/backend and
frontend checks exercise actual tagged function bodies; they do not replace a
native Svelte build or ordinary-user acceptance. Client queue checks use UI,
image normalization, chat-ID and sendMessage boundary fixtures.

Remove each delta after an upstream release passes the same affected upload,
File/user, prepared metadata, attachment and queue behavior without it.
