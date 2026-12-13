"""SQLCipher disk-protection acceptance; synthetic data only, no Qwen or network."""
import io
import json
import logging
import os
from pathlib import Path
import secrets
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager

from sqlcipher3 import dbapi2 as sqlcipher
from private_chat_memory import PrivateChatMemory
from private_chat_memory_sqlcipher import SQLCipherPrivateChatMemory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from local_chat import make_chat

KEY = bytes(range(32))  # Synthetic fixture key only; never a production key.
THREAD = "0123456789abcdef0123456789abcdef"


def raw_connection(path, key):
    conn = sqlcipher.connect(path.as_uri() + "?mode=rw", uri=True, timeout=5)
    conn.execute("PRAGMA key = '" + key.hex() + "'")
    conn.execute("PRAGMA temp_store = MEMORY")
    if "TEMP_STORE=2" not in {r[0] for r in conn.execute("PRAGMA compile_options")}:
        conn.close()
        raise AssertionError("SQLCipher build allows file-backed temporary storage")
    conn.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
    return conn


class SQLCipherDiskAcceptance(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="sc360-sqlcipher-synthetic-")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "private-root"
        self.root.mkdir(mode=0o700)
        self.temp_dir = self.base / "sqlite-temp"
        self.temp_dir.mkdir(mode=0o700)
        os.environ["SQLITE_TMPDIR"] = str(self.temp_dir)
        os.environ["TMPDIR"] = str(self.temp_dir)
        self.marker = "SJM360-SYNTHETIC-" + secrets.token_hex(16)
        self.question = "synthetic question " + self.marker
        self.answer = "synthetic answer " + self.marker
        self.memory = SQLCipherPrivateChatMemory(self.root, KEY)
        self.log_path = self.base / "application.log"
        self.logger = logging.getLogger("private_chat_memory_sqlcipher")
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
        self.handler = logging.FileHandler(self.log_path, encoding="utf-8")
        self.handler.setFormatter(logging.Formatter("%(message)s"))
        self.logger.addHandler(self.handler)
        self.addCleanup(self._close_logger)
        self.logger.info("synthetic_lab_started")

    def _close_logger(self):
        self.logger.removeHandler(self.handler)
        self.handler.close()

    def files(self):
        return [p for p in self.base.rglob("*") if p.is_file()]

    def assert_no_plaintext(self):
        needle = self.marker.encode("utf-8")
        for path in self.files():
            self.assertNotIn(needle, path.read_bytes(), "synthetic phrase found in a disk artifact")

    def snapshot(self):
        # Audit logs may append generic failure codes; compare only database/temp artifacts.
        return {str(p.relative_to(self.base)): p.read_bytes()
                for p in self.files() if p.suffix != ".log"}

    @contextmanager
    def capture_native_stderr(self, filename):
        # SQLCipher's C layer can emit generic HMAC/key-rejection diagnostics to fd 2.
        # Capture them as a file so the synthetic phrase/key can be scanned, not streamed.
        path = self.base / filename
        sys.stderr.flush()
        saved = os.dup(2)
        fd = os.open(path, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
        os.dup2(fd, 2)
        os.close(fd)
        try:
            yield path
        finally:
            sys.stderr.flush()
            os.dup2(saved, 2)
            os.close(saved)

    def test_wal_temp_files_logs_and_restart_recovery(self):
        self.assertIsInstance(self.memory, PrivateChatMemory)
        with self.memory._database(write=True, create=True) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
            self.assertEqual(db.execute("PRAGMA temp_store").fetchone()[0], 2)
            self.assertIn("TEMP_STORE=2", {r[0] for r in db.execute("PRAGMA compile_options")})
            db.execute("PRAGMA wal_autocheckpoint = 0")
            db.execute(
                "INSERT INTO lab_chat_turns(namespace,thread,question,answer) VALUES (?,?,?,?)",
                (self.memory.namespace, THREAD, self.question, self.answer),
            )
            db.commit()
            wal = Path(str(self.memory.path) + "-wal")
            self.assertTrue(wal.is_file() and wal.stat().st_size > 32)
            self.assertNotIn(self.marker.encode(), self.memory.path.read_bytes())
            self.assertNotIn(self.marker.encode(), wal.read_bytes())
            shm = Path(str(self.memory.path) + "-shm")
            if shm.exists():
                self.assertNotIn(self.marker.encode(), shm.read_bytes())

            # Force a temporary sort and temp-table workload. TEMP_STORE=2 and
            # temp_store=MEMORY must keep it out of all filesystem temp artifacts.
            db.execute("CREATE TEMP TABLE synthetic_temp_probe(value TEXT)")
            db.executemany(
                "INSERT INTO synthetic_temp_probe(value) VALUES (?)",
                [(self.marker + "-temp-" + str(i),) for i in range(64)],
            )
            db.execute("SELECT value FROM synthetic_temp_probe ORDER BY value DESC").fetchall()
            self.assertEqual(list(self.temp_dir.iterdir()), [])

        # The existing chat runtime accepts this subclass without changing its API.
        captured = []
        def fixture_send(route, payload=None):
            if route == "/api/tags":
                return {"models": [{"name": "qwen3:4b"}]}
            captured.extend(payload["messages"])
            return {
                "model": "qwen3:4b", "done": True, "done_reason": "stop",
                "message": {"content": json.dumps({"answer": "fixture response"})},
            }
        chat = make_chat("qwen3:4b", send=fixture_send, memory=self.memory)
        result = chat("synthetic continuation", conversation=THREAD, use_memory=True)
        self.assertEqual(result["answer"], "fixture response")
        self.assertTrue(any(self.marker in item.get("content", "") for item in captured))
        self.logger.info("encrypted_memory_read_and_write_ok")
        self.assert_no_plaintext()

        # Restart a new Python process. Key and expected synthetic marker travel
        # only over stdin; neither is put in argv, environment, stdout or logs.
        child = """
import json, sys
from private_chat_memory_sqlcipher import SQLCipherPrivateChatMemory
v=json.loads(sys.stdin.read())
m=SQLCipherPrivateChatMemory(v["root"], bytes.fromhex(v["key"]))
rows=m.read(v["thread"])
ok=(len(rows)==1 and rows[0]["question"]==v["question"] and rows[0]["answer"]==v["answer"])
if not ok: raise SystemExit(17)
print("RECOVERY_OK")
"""
        payload = json.dumps({
            "root": str(self.root), "key": KEY.hex(), "thread": THREAD,
            "question": self.question, "answer": self.answer,
        })
        proc = subprocess.run(
            [sys.executable, "-c", child], cwd=HERE, input=payload,
            capture_output=True, text=True, timeout=20, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-1000:])
        self.assertEqual(proc.stdout.strip(), "RECOVERY_OK")
        self.assertNotIn(self.marker, proc.stdout + proc.stderr)
        self.assert_no_plaintext()

    def test_wrong_or_absent_key_never_reads_or_mutates_existing_database(self):
        self.memory.remember(THREAD, self.question, self.answer, consent=True)
        before = self.snapshot()
        self.assertNotIn(self.marker.encode(), self.memory.path.read_bytes())

        wrong = SQLCipherPrivateChatMemory(self.root, bytes(reversed(KEY)))
        with self.capture_native_stderr("wrong-key-native.log") as native_log:
            with self.assertRaises(Exception) as rejected:
                wrong.read(THREAD)
        self.assertNotIn(self.marker, str(rejected.exception))
        self.assertNotIn(self.marker.encode(), native_log.read_bytes())
        self.assertNotIn(KEY.hex().encode(), native_log.read_bytes())
        after_wrong_key = self.snapshot()
        for relative_path, content in before.items():
            self.assertEqual(after_wrong_key.get(relative_path), content)
        self.logger.warning("encrypted_memory_wrong_key_rejected")

        with self.assertRaises(ValueError):
            SQLCipherPrivateChatMemory(self.root, None)
        after_missing_key = self.snapshot()
        for relative_path, content in before.items():
            self.assertEqual(after_missing_key.get(relative_path), content)
        no_key_root = self.base / "missing-key-root"
        no_key_root.mkdir(mode=0o700)
        with self.assertRaises(ValueError):
            SQLCipherPrivateChatMemory(no_key_root, None)
        self.assertFalse((no_key_root / ".sc360-private-chat-sqlcipher" / "memory.sqlite").exists())
        self.assertEqual(self.memory.read(THREAD), [
            {"question": self.question, "answer": self.answer}
        ])
        self.assert_no_plaintext()

    def test_rollback_journal_pages_are_encrypted(self):
        path = self.memory.directory / "rollback-probe.sqlite"
        self.memory.directory.mkdir(mode=0o700, exist_ok=True)
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        db = raw_connection(path, KEY)
        try:
            self.assertEqual(db.execute("PRAGMA journal_mode = DELETE").fetchone()[0].lower(), "delete")
            db.execute("CREATE TABLE rollback_probe(value TEXT)")
            db.execute("INSERT INTO rollback_probe(value) VALUES (?)", (self.marker,))
            db.commit()
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE rollback_probe SET value=?", (self.marker + "-updated",))
            journal = Path(str(path) + "-journal")
            self.assertTrue(journal.is_file() and journal.stat().st_size > 0)
            self.assertNotIn(self.marker.encode(), path.read_bytes())
            self.assertNotIn(self.marker.encode(), journal.read_bytes())
            db.rollback()
        finally:
            db.close()
        self.assert_no_plaintext()

    def test_wrong_key_failure_does_not_log_prompt_or_key(self):
        self.memory.remember(THREAD, self.question, self.answer, consent=True)
        wrong = SQLCipherPrivateChatMemory(self.root, bytes(reversed(KEY)))
        with self.capture_native_stderr("wrong-key-native.log") as native_log:
            with self.assertRaises(Exception):
                wrong.read(THREAD)
        self.assertNotIn(self.marker.encode(), native_log.read_bytes())
        self.assertNotIn(KEY.hex().encode(), native_log.read_bytes())
        self.handler.flush()
        log_bytes = self.log_path.read_bytes()
        self.assertNotIn(self.marker.encode(), log_bytes)
        self.assertNotIn(KEY.hex().encode(), log_bytes)
        self.assertNotIn(bytes(KEY), log_bytes)
        for path in self.files():
            content = path.read_bytes()
            self.assertNotIn(KEY.hex().encode(), content)
            self.assertNotIn(bytes(KEY), content)
        self.assert_no_plaintext()


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(SQLCipherDiskAcceptance)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    print(json.dumps({
        "status": "PASS",
        "engine": sqlcipher.sqlite_version,
        "cipher_version": sqlcipher.connect(":memory:").execute("PRAGMA cipher_version").fetchone()[0],
        "driver": "sqlcipher3==0.6.5",
        "checks": [
            "main SQLite file contains no synthetic phrase",
            "WAL and SHM sidecars contain no synthetic phrase",
            "rollback journal page data contains no synthetic phrase",
            "TEMP_STORE=2 and temp_store=MEMORY; no SQLite temp files created",
            "application log and child stdout/stderr contain no synthetic phrase or key",
            "same encrypted database recovers after a fresh Python process restart",
            "wrong key rejected on first page read without changing database bytes",
            "missing key rejected before database access or creation",
            "existing local_chat API accepts encrypted adapter using synthetic fixture only",
        ],
        "production": False,
        "qwen_tests_repeated": False,
        "radar_touched": False,
        "personal_data": False,
    }, sort_keys=True))
