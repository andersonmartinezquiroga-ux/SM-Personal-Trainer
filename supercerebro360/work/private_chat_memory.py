"""Opt-in private lab conversation memory, with no storage until an explicit write.

Use a private working root and a stable 32-byte owner key kept outside Git.
SQLite permissions and owner namespaces are not encryption at rest. This pilot
does not authorize retention of personal data or sharing the store with a server.
"""
from contextlib import closing, contextmanager
import hashlib
import hmac
import os
from pathlib import Path
import re
import sqlite3
import stat


MAX_TURNS_PER_THREAD = 12
MAX_TURNS_PER_OWNER = 120


class PrivateChatMemory:
    """A scoped, in-process SQLite store; no HTTP routes, telemetry or auto-save."""

    def __init__(self, root, owner_key):
        if not isinstance(owner_key, bytes) or len(owner_key) != 32:
            raise ValueError('a 32-byte local owner key is required')
        self.directory = Path(root).resolve(strict=True) / '.sc360-private-chat'
        self.path = self.directory / 'memory.sqlite'
        self.namespace = hmac.digest(owner_key, b'sc360:private-chat-owner:v1', hashlib.sha256)

    @staticmethod
    def validate_thread(thread):
        if not isinstance(thread, str) or re.fullmatch(r'[0-9a-f]{32}', thread) is None:
            raise ValueError('an opaque local chat ID is required')
        return thread

    @staticmethod
    def _private(path, *, directory):
        info = path.lstat()
        matches = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
        if (not matches or info.st_mode & 0o077 or
                (hasattr(os, 'geteuid') and info.st_uid != os.geteuid()) or
                (not directory and info.st_nlink != 1)):
            raise PermissionError('unsafe local chat storage')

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
            flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os,'O_NOFOLLOW',0)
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
        mode = 'rw' if write else 'ro'
        with closing(sqlite3.connect(self.path.as_uri()+'?mode='+mode, uri=True, timeout=5)) as db, db:
            if write:
                db.execute('PRAGMA secure_delete=ON')
                db.execute('BEGIN IMMEDIATE')
            if create:
                db.execute("""CREATE TABLE IF NOT EXISTS lab_chat_turns (
                    id INTEGER PRIMARY KEY, namespace BLOB NOT NULL, thread TEXT NOT NULL,
                    question TEXT NOT NULL, answer TEXT NOT NULL)""")
                db.execute('CREATE INDEX IF NOT EXISTS lab_chat_thread ON lab_chat_turns(namespace,thread,id)')
            elif not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='lab_chat_turns'").fetchone():
                yield None
                return
            yield db

    def remember(self, thread, question, answer, *, consent=False):
        if consent is not True:
            raise PermissionError('explicit memory consent required')
        thread = self.validate_thread(thread)
        for value,maximum in ((question,3000),(answer,12000)):
            if not isinstance(value,str) or not value.strip() or len(value)>maximum or '\0' in value:
                raise ValueError('invalid local conversation text')
        with self._database(write=True, create=True) as db:
            db.execute('INSERT INTO lab_chat_turns(namespace,thread,question,answer) VALUES (?,?,?,?)',
                       (self.namespace,thread,question,answer))
            db.execute('DELETE FROM lab_chat_turns WHERE namespace=? AND thread=? AND id NOT IN '
                       '(SELECT id FROM lab_chat_turns WHERE namespace=? AND thread=? ORDER BY id DESC LIMIT ?)',
                       (self.namespace,thread,self.namespace,thread,MAX_TURNS_PER_THREAD))
            db.execute('DELETE FROM lab_chat_turns WHERE namespace=? AND id NOT IN '
                       '(SELECT id FROM lab_chat_turns WHERE namespace=? ORDER BY id DESC LIMIT ?)',
                       (self.namespace,self.namespace,MAX_TURNS_PER_OWNER))

    def read(self, thread):
        thread = self.validate_thread(thread)
        with self._database() as db:
            if db is None:
                return []
            rows = db.execute('SELECT question,answer FROM lab_chat_turns WHERE namespace=? AND thread=? '
                              'ORDER BY id DESC LIMIT ?', (self.namespace,thread,MAX_TURNS_PER_THREAD)).fetchall()
        return [{'question':q,'answer':a} for q,a in reversed(rows)]

    def bounded_context(self, thread):
        return [message for item in self.read(thread)[-2:] for message in
                ({'role':'user','content':item['question'][:500]},
                 {'role':'assistant','content':item['answer'][:500]})]

    def forget(self, thread, *, consent=False):
        if consent is not True:
            raise PermissionError('explicit deletion consent required')
        thread = self.validate_thread(thread)
        with self._database(write=True) as db:
            if db is None:
                return 0
            return db.execute('DELETE FROM lab_chat_turns WHERE namespace=? AND thread=?',
                              (self.namespace,thread)).rowcount
