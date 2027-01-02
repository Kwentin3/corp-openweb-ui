"""Offline rollback keeps post-cutover writes and rejects unknown credentials."""

from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "restore-openwebui-0122-access.py"
OLD_KEY = "sk-synthetic-original"
FILE_ID = "post-cutover-mp4"
TOOL = "corporate_document_delegation"
FILTER = "stage2_audio_context_filter"
SNAPSHOTS = ("pre-0143-snapshot", "post-0143-snapshot", "returned-snapshot")


class RestoreAccessTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for name in SNAPSHOTS:
            (self.root / name).mkdir()
            with closing(sqlite3.connect(self.db(name))) as db, db:
                db.executescript("""
                    CREATE TABLE alembic_version(version_num TEXT);
                    CREATE TABLE user(id TEXT,archived_at INTEGER);
                    CREATE TABLE auth(id TEXT,active BOOLEAN);
                    CREATE TABLE api_key(id TEXT PRIMARY KEY,user_id TEXT,key TEXT);
                    CREATE TABLE config(key TEXT PRIMARY KEY,value JSON NOT NULL,updated_at INTEGER);
                    CREATE TABLE function(id TEXT PRIMARY KEY,content TEXT,valves JSON,is_active BOOLEAN,is_global BOOLEAN);
                    CREATE TABLE tool(id TEXT PRIMARY KEY,user_id TEXT,content TEXT,valves JSON);
                    CREATE TABLE access_grant(id TEXT PRIMARY KEY,resource_type TEXT,resource_id TEXT,principal_id TEXT);
                    CREATE TABLE file(id TEXT PRIMARY KEY,user_id TEXT,path TEXT,data JSON,meta JSON);
                    CREATE TABLE chat(id TEXT PRIMARY KEY,body TEXT);
                """)
                baseline = name == SNAPSHOTS[0]
                revision = "a8c3e5f2d917" if name == SNAPSHOTS[1] else "0bd252b206fb"
                db.execute("INSERT INTO alembic_version VALUES (?)", (revision,))
                db.executescript("INSERT INTO user VALUES ('employee',NULL); INSERT INTO auth VALUES ('employee',1);")
                key = OLD_KEY if baseline else sha256(OLD_KEY.encode()).hexdigest()
                db.execute("INSERT INTO api_key VALUES ('key','employee',?)", (key,))
                db.executemany("INSERT INTO config VALUES (?,?,?)", (
                    ("task.model", '"old"' if baseline else '"new"', 0),
                    ("rag.file.max_count", 7 if baseline else "null", 15 if baseline else 20),
                    ("audio.stt.supported_content_types",
                     '["audio/*","video/webm"]' if baseline else '["audio/*","video/webm","video/mp4"]',
                     16 if baseline else 21),
                    ("chat.keep_me", '"same"', 0),
                ))
                audio_valves = json.dumps({"native_upload_transcription": not baseline, "fixture": 832 if baseline else 13})
                db.executemany("INSERT INTO function VALUES (?,?,?,?,1)", (
                    ("stage2_media_intake", "sealed intake" if baseline else "candidate", "{}", int(baseline)),
                    (FILTER, "sealed filter" if baseline else "candidate", audio_valves, 1),
                ))
                db.execute("INSERT INTO tool VALUES (?,'admin',?,'{}')", (TOOL, "sealed tool" if baseline else "candidate"))
                db.execute("INSERT INTO access_grant VALUES ('delegation','tool',?,?)", (TOOL, "employee" if baseline else "peer"))
                db.execute("INSERT INTO access_grant VALUES ('keep','tool','other','unrelated')")
                if not baseline:
                    db.execute("INSERT INTO chat VALUES ('new-chat','saved Word and MP4')")
                    db.execute("INSERT INTO file VALUES (?,'employee',?,?,?)", (
                        FILE_ID, "/app/backend/data/uploads/fixture.mp4",
                        '{"status":"completed","content":"native words"}', '{"content_type":"video/mp4"}',
                    ))
                    db.execute("INSERT INTO file VALUES ('unselected','employee',?,?,?)", (
                        "/app/backend/data/uploads/other.mp4",
                        '{"status":"completed","content":"another native transcript"}', '{"content_type":"video/mp4"}',
                    ))
                if name == SNAPSHOTS[1]:
                    db.execute("ALTER TABLE auth DROP COLUMN active")
        self.media = self.root / SNAPSHOTS[2] / "uploads" / "fixture.mp4"
        self.media.parent.mkdir()
        self.media.write_bytes(b"\x00\x00\x00\x18ftypmp42")
        (self.media.parent / "other.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42")
        self.receipt = self.root / "native-mp4.safe.json"
        self.receipt.write_text(json.dumps({
            "file_id": FILE_ID, "file_owner": "employee", "blob_sha256": sha256(self.media.read_bytes()).hexdigest(),
            "transcript_sha256": sha256(b"native words").hexdigest(),
        }), encoding="utf-8")

    def db(self, name):
        return self.root / name / "webui.db"

    def invoke(self, *args):
        return subprocess.run([sys.executable, SCRIPT, self.root, *args], capture_output=True, text=True, check=False)

    def test_restores_exact_workspace_and_reuses_post_write_transcript(self):
        sources = [self.db(name).read_bytes() for name in SNAPSHOTS[:2]]
        check = self.invoke("--check-keys")
        self.assertEqual(check.returncode, 0, check.stderr)
        result = self.invoke("--verified-mp4", self.receipt)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(OLD_KEY, result.stdout + result.stderr)
        self.assertEqual([self.db(name).read_bytes() for name in SNAPSHOTS[:2]], sources)
        with closing(sqlite3.connect(self.db(SNAPSHOTS[2]))) as db:
            self.assertEqual(db.execute("SELECT key FROM api_key").fetchone(), (OLD_KEY,))
            self.assertEqual(db.execute(
                "SELECT key,value,updated_at FROM config "
                "WHERE key IN ('audio.stt.supported_content_types', 'rag.file.max_count') ORDER BY key"
            ).fetchall(), [
                ("audio.stt.supported_content_types", '["audio/*","video/webm"]', 16),
                ("rag.file.max_count", 7, 15),
            ])
            self.assertEqual(db.execute("SELECT value FROM config WHERE key='chat.keep_me'").fetchone(), ('"same"',))
            self.assertEqual(db.execute("SELECT id,content,is_active FROM function ORDER BY id").fetchall(), [
                (FILTER, "sealed filter", 1), ("stage2_media_intake", "sealed intake", 1),
            ])
            self.assertEqual(json.loads(db.execute("SELECT valves FROM function WHERE id=?", (FILTER,)).fetchone()[0]),
                             {"native_upload_transcription": False, "fixture": 832})
            self.assertEqual(db.execute("SELECT id,user_id,content FROM tool").fetchone(), (TOOL, "admin", "sealed tool"))
            self.assertEqual(db.execute("SELECT id,principal_id FROM access_grant ORDER BY id").fetchall(),
                             [("delegation", "employee"), ("keep", "unrelated")])
            self.assertEqual(db.execute("SELECT body FROM chat").fetchone(), ("saved Word and MP4",))
            self.assertNotIn(FILTER, json.loads(db.execute("SELECT data FROM file WHERE id='unselected'").fetchone()[0]))
            owner, data = db.execute("SELECT user_id,data FROM file WHERE id=?", (FILE_ID,)).fetchone()
            self.assertEqual(owner, "employee")
            self.assertEqual(json.loads(data), {
                "status": "completed", "content": "native words",
                FILTER: {"state": "transcribed-v1", "transcript": "native words", "display_transcript": "native words"},
            })
        self.assertEqual(self.media.read_bytes(), b"\x00\x00\x00\x18ftypmp42")

    def test_removes_candidate_portal_settings_absent_from_original(self):
        affected = "key IN ('audio.stt.supported_content_types', 'rag.file.max_count')"
        with closing(sqlite3.connect(self.db(SNAPSHOTS[0]))) as db, db:
            db.execute(f"DELETE FROM config WHERE {affected}")
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        with closing(sqlite3.connect(self.db(SNAPSHOTS[2]))) as db:
            self.assertEqual(db.execute(f"SELECT key FROM config WHERE {affected}").fetchall(), [])
            self.assertEqual(db.execute("SELECT value FROM config WHERE key='task.model'").fetchone(), ('"old"',))
            self.assertEqual(db.execute("SELECT value FROM config WHERE key='chat.keep_me'").fetchone(), ('"same"',))

    def test_new_and_rotated_active_keys_stop_before_mutation(self):
        for mutation in ("new", "rotated"):
            with self.subTest(mutation=mutation):
                fingerprint = sha256(b"sk-synthetic-unknown").hexdigest()
                for name in SNAPSHOTS[1:]:
                    with closing(sqlite3.connect(self.db(name))) as db, db:
                        db.execute("DELETE FROM api_key WHERE id='new'")
                        if mutation == "new":
                            db.execute("INSERT INTO api_key VALUES ('new','employee',?)", (fingerprint,))
                        else:
                            db.execute("UPDATE api_key SET key=? WHERE id='key'", (fingerprint,))
                original_bytes = [self.db(name).read_bytes() for name in SNAPSHOTS]
                for mode in (("--check-keys",), ()):
                    result = self.invoke(*mode)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("New or rotated active API key", result.stderr)
                    self.assertNotIn(fingerprint, result.stdout + result.stderr)
                    self.assertNotIn(OLD_KEY, result.stdout + result.stderr)
                    self.assertEqual([self.db(name).read_bytes() for name in SNAPSHOTS], original_bytes)


    def test_rejects_changed_mp4_transcript_without_mutation(self):
        for name in SNAPSHOTS[1:]:
            with closing(sqlite3.connect(self.db(name))) as db, db:
                db.execute("UPDATE file SET data=? WHERE id=?", (
                    '{"status":"completed","content":"edited after native upload"}', FILE_ID,
                ))
        before = [self.db(name).read_bytes() for name in SNAPSHOTS]
        result = self.invoke("--verified-mp4", self.receipt)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("verified MP4 transcript digest differs", result.stderr)
        self.assertEqual([self.db(name).read_bytes() for name in SNAPSHOTS], before)

    def test_legacy_inactive_key_cannot_be_restored_as_active(self):
        with closing(sqlite3.connect(self.db(SNAPSHOTS[0]))) as db, db:
            db.execute("UPDATE auth SET active=0 WHERE id='employee'")
        before = [self.db(name).read_bytes() for name in SNAPSHOTS]
        for mode in (("--check-keys",), ()):
            result = self.invoke(*mode)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("inactive in the sealed legacy snapshot", result.stderr)
            self.assertNotIn(OLD_KEY, result.stdout + result.stderr)
            self.assertEqual([self.db(name).read_bytes() for name in SNAPSHOTS], before)


if __name__ == "__main__":
    unittest.main()
