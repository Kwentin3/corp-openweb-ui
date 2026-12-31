"""Restore known active API keys and legacy settings on an isolated rollback copy."""

from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
import sys


if len(sys.argv) != 2:
    raise SystemExit("Usage: python restore-openwebui-0122-access.py <snapshot-root>")
root = Path(sys.argv[1]).resolve(strict=True)
old_path, post_path, return_path = (
    (root / name / "webui.db").resolve(strict=True)
    for name in ("pre-0143-snapshot", "post-0143-snapshot", "returned-snapshot")
)
if len({old_path, post_path, return_path}) != 3 or any(
    not path.is_relative_to(root) for path in (old_path, post_path, return_path)
):
    raise SystemExit("Expected three distinct databases in the rehearsal directory")


def connect(path, mode):
    return sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True)


def revision(db):
    return db.execute("SELECT version_num FROM alembic_version").fetchone()[0]


legacy = "0bd252b206fb"
candidate = "a8c3e5f2d917"
with closing(connect(old_path, "ro")) as old, closing(connect(post_path, "ro")) as post, closing(connect(return_path, "rw")) as target:
    if (revision(old), revision(post), revision(target)) != (legacy, candidate, legacy):
        raise SystemExit("Unexpected source/post-write/return revisions")
    old_keys = {(key_id, owner): key for key_id, owner, key in old.execute("SELECT id,user_id,key FROM api_key")}
    post_keys = {(key_id, owner): key for key_id, owner, key in post.execute("SELECT id,user_id,key FROM api_key")}
    archived = {uid for (uid,) in post.execute("SELECT id FROM user WHERE archived_at IS NOT NULL")}
    columns = [row[1] for row in old.execute("PRAGMA table_info(config)")]
    if columns != [row[1] for row in target.execute("PRAGMA table_info(config)")] or "key" not in columns:
        raise SystemExit("The legacy configuration schema does not match")
    settings = old.execute("SELECT * FROM config WHERE key LIKE 'task.%' OR key LIKE 'terminal_server.%'").fetchall()
    if not settings:
        raise SystemExit("Expected the sealed legacy service configuration")

    target.execute("BEGIN IMMEDIATE")
    with target:
        updates = []
        present = target.execute(
            "SELECT k.id,k.user_id,k.key,a.active FROM api_key k LEFT JOIN auth a ON a.id=k.user_id"
        ).fetchall()
        if {(key_id, owner): value for key_id, owner, value, _ in present} != post_keys:
            raise ValueError("Native downgrade unexpectedly changed API key identity")
        for key_id, owner, value, active in present:
            if owner in archived or active != 1:
                if value.startswith("sk-"):
                    raise ValueError("An inactive credential would remain usable")
                continue
            known = old_keys.get((key_id, owner))
            if not known or not known.startswith("sk-") or hashlib.sha256(known.encode()).hexdigest() != value:
                raise ValueError("The active key cannot be safely restored from baseline")
            updates.append((known, key_id, owner, value))
        target.executemany("UPDATE api_key SET key=? WHERE id=? AND user_id=? AND key=?", updates)
        target.execute(
            "DELETE FROM config WHERE key LIKE 'system_model.%' OR key LIKE 'machines.%' "
            "OR key LIKE 'task.%' OR key LIKE 'terminal_server.%'"
        )
        parameters = ", ".join("?" for _ in columns)
        target.executemany("INSERT INTO config VALUES (" + parameters + ")", settings)
        if target.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("Recovered database failed integrity check")
    print(f"Restored {len(updates)} matching active credential(s) and {len(settings)} legacy configuration entries")
