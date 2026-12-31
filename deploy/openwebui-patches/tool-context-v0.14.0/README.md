# Responses context adaptation for OpenWebUI 0.14.0

Source candidate; image and ordinary-user acceptance remain separate.

Encrypted reasoning replay, reasoning field admission and foreign-model stripping
are native in this release. utils/misc.py is unchanged. Retained deltas select
the native Responses connection when preserving tool-result images, use those
options at reconstruction/compaction sites and project paired outgoing call IDs
longer than 64 characters without rewriting stored history. Projection retains
the caller input on refusal. No provider client, loop or storage owner is added.

Exact two-file hashes live in apply_context.py. verify_context.py exercises the
actual native converters and tool parsing helpers on complete reasoning/call/
result/image histories, user intent and refusal inputs. Remove the retained
changes when a pinned upstream release passes those contracts natively.
