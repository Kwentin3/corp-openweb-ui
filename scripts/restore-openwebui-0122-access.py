"""Restore OpenWebUI 0.12.2 access and Workspace settings on an offline copy."""

import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3


LEGACY = "0bd252b206fb"
CANDIDATE = "a8c3e5f2d917"
FILE_COUNT = "rag.file.max_count"
STT_CONTENT_TYPES = "audio.stt.supported_content_types"
MEDIA_FILTER = "stage2_audio_context_filter"
TOOL = "corporate_document_delegation"


class RestoreError(Exception):
    """A snapshot did not satisfy the rollback requirements."""


def snapshot(root, name):
    path = (root / name / "webui.db").resolve(strict=True)
    if path.parent != root / name:
        raise RestoreError("Expected a database inside the named snapshot")
    return path


def connect(path, mode):
    return sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True)


def revision(db):
    return db.execute("SELECT version_num FROM alembic_version").fetchone()[0]


def legacy_credentials(db):
    return db.execute(
        "SELECT k.id,k.user_id,k.key,a.active FROM api_key k LEFT JOIN auth a ON a.id=k.user_id"
    ).fetchall()


def old_key_updates(old, archived, present):
    old_keys = {(key_id, owner): (key, active) for key_id, owner, key, active in legacy_credentials(old)}
    updates = []
    for key_id, owner, value, active in present:
        if owner in archived or active != 1:
            if value.startswith("sk-"):
                raise RestoreError("An inactive credential would remain usable")
            continue
        known, was_active = old_keys.get((key_id, owner), (None, None))
        if not known or not known.startswith("sk-") or hashlib.sha256(known.encode()).hexdigest() != value:
            raise RestoreError("New or rotated active API key. Stop and keep both snapshots for credential reconciliation.")
        if was_active != 1:
            raise RestoreError("A candidate-active API key was inactive in the sealed legacy snapshot.")
        updates.append((known, key_id, owner, value))
    return updates


def matching_columns(old, target, table):
    columns = [row[1] for row in old.execute(f"PRAGMA table_info({table})")]
    if not columns or columns != [row[1] for row in target.execute(f"PRAGMA table_info({table})")]:
        raise RestoreError(f"The legacy {table} schema does not match")
    return columns


def restore_config(old, target):
    columns = matching_columns(old, target, "config")
    settings = old.execute(
        "SELECT * FROM config WHERE key LIKE 'task.%' OR key LIKE 'terminal_server.%'"
    ).fetchall()
    if not settings:
        raise RestoreError("Expected the sealed legacy service configuration")
    portal_keys = (FILE_COUNT, STT_CONTENT_TYPES)
    settings.extend(old.execute("SELECT * FROM config WHERE key IN (?, ?)", portal_keys).fetchall())
    target.execute(
        "DELETE FROM config WHERE key LIKE 'system_model.%' OR key LIKE 'machines.%' "
        "OR key LIKE 'task.%' OR key LIKE 'terminal_server.%' OR key IN (?, ?)",
        portal_keys,
    )
    parameters = ", ".join("?" for _ in columns)
    target.executemany(f"INSERT INTO config VALUES ({parameters})", settings)
    return len(settings)


def restore_workspace_row(old, target, table, object_id):
    columns = matching_columns(old, target, table)
    row = old.execute(f"SELECT * FROM {table} WHERE id=?", (object_id,)).fetchone()
    if row is None:
        raise RestoreError(f"The sealed snapshot lacks Workspace object {object_id}")
    fields = [(column, row[position]) for position, column in enumerate(columns) if column != "id"]
    assignments = ", ".join(f'"{column}"=?' for column, _ in fields)
    updated = target.execute(
        f"UPDATE {table} SET {assignments} WHERE id=?",
        (*[value for _, value in fields], object_id),
    )
    if updated.rowcount != 1:
        raise RestoreError(f"The return copy lacks Workspace object {object_id}")


def restore_workspace(old, target):
    for function_id in ("stage2_media_intake", MEDIA_FILTER):
        restore_workspace_row(old, target, "function", function_id)
    restore_workspace_row(old, target, "tool", TOOL)
    columns = matching_columns(old, target, "access_grant")
    tool_resource = "resource_type='tool' AND resource_id=?"
    grants = old.execute(f"SELECT * FROM access_grant WHERE {tool_resource}", (TOOL,)).fetchall()
    target.execute(f"DELETE FROM access_grant WHERE {tool_resource}", (TOOL,))
    parameters = ", ".join("?" for _ in columns)
    target.executemany(f"INSERT INTO access_grant VALUES ({parameters})", grants)


def verified_mp4_updates(old, post, target, returned, receipts):
    updates = []
    seen = set()
    for receipt in receipts:
        record = json.loads(receipt.read_text(encoding="utf-8"))
        if not isinstance(record, dict):
            raise RestoreError("The verified MP4 receipt must contain a JSON object")
        file_id, owner, original_sha, transcript_sha = (
            record.get(key) for key in ("file_id", "file_owner", "blob_sha256", "transcript_sha256")
        )
        if not all(isinstance(value, str) and value for value in (file_id, owner, original_sha, transcript_sha)):
            raise RestoreError("The verified MP4 receipt lacks its File, owner or digests")
        original_sha, transcript_sha = original_sha.lower(), transcript_sha.lower()
        if file_id in seen:
            raise RestoreError("Duplicate verified MP4 File")
        if any(re.fullmatch("[0-9a-f]{64}", digest) is None for digest in (original_sha, transcript_sha)):
            raise RestoreError("Malformed verified MP4 digest")
        seen.add(file_id)

        query = "SELECT user_id,path,data,meta FROM file WHERE id=?"
        row = post.execute(query, (file_id,)).fetchone()
        if not row or row[0] != owner or old.execute("SELECT 1 FROM file WHERE id=?", (file_id,)).fetchone():
            raise RestoreError("The verified MP4 identity or owner differs from the post-write snapshot")
        if target.execute(query, (file_id,)).fetchone() != row:
            raise RestoreError("The return copy no longer matches the verified post-write MP4")
        _, path, raw_data, raw_meta = row
        data = json.loads(raw_data)
        meta = json.loads(raw_meta)
        transcript = data.get("content")
        if (meta.get("content_type") != "video/mp4" or data.get("status") != "completed"
                or data.get("error") or MEDIA_FILTER in data or "stage2_video_intake" in data
                or not isinstance(transcript, str) or not transcript.strip() or not path):
            raise RestoreError("Expected a completed native MP4 for the verified transcript")
        if hashlib.sha256(transcript.encode()).hexdigest() != transcript_sha:
            raise RestoreError("The verified MP4 transcript digest differs")

        uploads = returned / "uploads"
        original = (uploads / Path(path).name).resolve(strict=True)
        if not original.is_relative_to(uploads):
            raise RestoreError("The verified MP4 points outside its Files snapshot")
        with original.open("rb") as media:
            if hashlib.file_digest(media, "sha256").hexdigest() != original_sha:
                raise RestoreError("The verified MP4 original bytes differ")

        data[MEDIA_FILTER] = {
            "state": "transcribed-v1",
            "transcript": transcript,
            "display_transcript": transcript,
        }
        updates.append((json.dumps(data, ensure_ascii=False), file_id))
    return updates

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot_root", type=Path)
    parser.add_argument("--check-keys", action="store_true", help="Check sealed key snapshots before downgrade")
    parser.add_argument("--verified-mp4", action="append", type=Path, default=[],
                        help="Verified native MP4 receipt; repeat for each accepted File")
    args = parser.parse_args()
    root = args.snapshot_root.resolve(strict=True)
    old_path = snapshot(root, "pre-0143-snapshot")
    post_path = snapshot(root, "post-0143-snapshot")
    if old_path.samefile(post_path):
        raise RestoreError("Expected separate original and post-write snapshots")

    with closing(connect(old_path, "ro")) as old, closing(connect(post_path, "ro")) as post:
        if (revision(old), revision(post)) != (LEGACY, CANDIDATE):
            raise RestoreError("Unexpected original or post-write revision")
        # Candidate authentication looks up the user; auth.active exists only
        # after the downgrade. The apply path also checks legacy eligibility.
        present = post.execute(
            "SELECT k.id,k.user_id,k.key,u.id IS NOT NULL FROM api_key k LEFT JOIN user u ON u.id=k.user_id"
        ).fetchall()
        archived = {uid for (uid,) in post.execute("SELECT id FROM user WHERE archived_at IS NOT NULL")}
        updates = old_key_updates(old, archived, present)
        if args.check_keys:
            print(f"Validated {len(updates)} matching active credential(s)")
            return

        return_path = snapshot(root, "returned-snapshot")
        if return_path.samefile(old_path) or return_path.samefile(post_path):
            raise RestoreError("Expected a separate return copy")

        with closing(connect(return_path, "rw")) as target:
            target.execute("BEGIN IMMEDIATE")
            with target:
                if revision(target) != LEGACY:
                    raise RestoreError("Unexpected return revision")
                returned_keys = legacy_credentials(target)
                if {row[:3] for row in returned_keys} != {row[:3] for row in present}:
                    raise RestoreError("Native downgrade unexpectedly changed API key identity")
                updates = old_key_updates(old, archived, returned_keys)
                media = verified_mp4_updates(old, post, target, return_path.parent, args.verified_mp4)
                target.executemany("UPDATE api_key SET key=? WHERE id=? AND user_id=? AND key=?", updates)
                settings = restore_config(old, target)
                restore_workspace(old, target)
                target.executemany("UPDATE file SET data=? WHERE id=?", media)
                if target.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                    raise RestoreError("Recovered database failed integrity check")

    print(
        f"Restored {len(updates)} matching active credential(s), {settings} legacy configuration row(s), "
        f"three Workspace objects and {len(media)} verified native MP4 transcript(s)"
    )


if __name__ == "__main__":
    try:
        main()
    except (RestoreError, OSError) as error:
        raise SystemExit(str(error)) from None
