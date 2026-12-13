"""Opt-in encrypted lab memory adapter; separate from the existing plaintext pilot.

Uses the standard SQLCipher engine via sqlcipher3. It is intentionally not wired
into production. A 32-byte owner key must be supplied by an external key store;
this class never writes the key to disk, environment variables, or logs.
"""
from contextlib import closing, contextmanager
import logging
import os
from pathlib import Path

from private_chat_memory import PrivateChatMemory

try:
    from sqlcipher3 import dbapi2 as sqlcipher
except ImportError as exc:  # Fail closed; never fall back to stdlib sqlite3.
    raise RuntimeError("SQLCipher driver unavailable; encrypted memory is disabled") from exc


_LOG = logging.getLogger(__name__)


class SQLCipherPrivateChatMemory(PrivateChatMemory):
    """Drop-in lab subclass of PrivateChatMemory, with SQLCipher-encrypted pages."""
    encrypted = True

    def __init__(self, root, owner_key):
        # The parent validates a 32-byte key and derives the opaque owner namespace.
        super().__init__(root, owner_key)
        # Keep the encrypted pilot separate: never open, migrate, or overwrite the
        # existing unencrypted .sc360-private-chat/memory.sqlite file.
        self.directory = Path(root).resolve(strict=True) / ".sc360-private-chat-sqlcipher"
        self.path = self.directory / "memory.sqlite"
        # High-entropy 32-byte key material becomes a hex passphrase. SQLCipher
        # performs its documented PBKDF2-HMAC-SHA512 derivation with a per-DB salt.
        self._cipher_passphrase = owner_key.hex()

    @contextmanager
    def _database(self, *, write=False, create=False):
        if create:
            self.directory.mkdir(mode=0o700, exist_ok=True)
        try:
            self._private(self.directory, directory=True)
        except FileNotFoundError:
            if create:
                raise
            yield None
            return

        if create:
            flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0)
            try:
                fd = os.open(self.path, flags, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(fd)

        try:
            self._private(self.path, directory=False)
        except FileNotFoundError:
            if create:
                raise
            yield None
            return

        # mode=rw is deliberate: an absent key/database must never create a new
        # empty database over an existing path.
        uri = self.path.as_uri() + "?mode=rw"
        try:
            with closing(sqlcipher.connect(uri, uri=True, timeout=5)) as db:
                # This must be the first database operation on every connection.
                # The interpolated passphrase is hex-only and never logged.
                db.execute("PRAGMA key = '" + self._cipher_passphrase + "'")
                db.execute("PRAGMA temp_store = MEMORY")

                compile_options = {row[0] for row in db.execute("PRAGMA compile_options")}
                if "TEMP_STORE=2" not in compile_options:
                    raise RuntimeError("SQLCipher build must set SQLITE_TEMP_STORE=2")
                if db.execute("PRAGMA temp_store").fetchone()[0] != 2:
                    raise RuntimeError("SQLCipher file-based temp storage is not disabled")

                cipher_version = db.execute("PRAGMA cipher_version").fetchone()
                if not cipher_version or not cipher_version[0]:
                    raise RuntimeError("SQLCipher encryption engine not detected")

                # A real page read is required to reject an incorrect key.
                db.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()

                journal_mode = db.execute("PRAGMA journal_mode").fetchone()[0].lower()
                if create and journal_mode != "wal":
                    journal_mode = db.execute("PRAGMA journal_mode = WAL").fetchone()[0].lower()
                if journal_mode != "wal":
                    raise RuntimeError("encrypted memory requires WAL mode")

                with db:
                    if write:
                        db.execute("PRAGMA secure_delete = ON")
                        db.execute("BEGIN IMMEDIATE")
                    if create:
                        db.execute("""CREATE TABLE IF NOT EXISTS lab_chat_turns (
                            id INTEGER PRIMARY KEY,
                            namespace BLOB NOT NULL,
                            thread TEXT NOT NULL,
                            question TEXT NOT NULL,
                            answer TEXT NOT NULL
                        )""")
                        db.execute("""CREATE INDEX IF NOT EXISTS lab_chat_thread
                                      ON lab_chat_turns(namespace, thread, id)""")
                    elif not db.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='lab_chat_turns'"
                    ).fetchone():
                        yield None
                        return
                    yield db
        except Exception:
            # Generic event only: never log exception text, SQL parameters, keys,
            # prompts, answers, conversation IDs, or database contents.
            _LOG.warning("encrypted_memory_operation_failed")
            raise
