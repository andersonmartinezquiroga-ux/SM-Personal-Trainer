"""Synthetic lab only. Owner-bound encrypted snapshots and a DB-API archive.

Requires cryptography. SQLCipher remains mandatory for real chat memory.
No connection discovery or migrations. Use a dedicated, isolated PostgreSQL
table created outside this module with columns
owner_id text, snapshot_id text, sealed bytea NOT NULL, PRIMARY KEY(owner_id,snapshot_id).
Use an owner-restricted session with RLS. No public or service role access.
The caller owns the transaction and separately retains the snapshot ID.
"""
import hashlib
import hmac
import json
import os
import re
from collections import Counter

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from private_chat_memory import PrivateChatMemory, MAX_TURNS_PER_THREAD, MAX_TURNS_PER_OWNER

DOMAIN = b'SJM360:vault058:v1:'
LIMIT = 12_000_000


def _require(consent):
    if consent is not True:
        raise PermissionError('explicit consent required')


def _validate(rows):
    if not isinstance(rows, list) or len(rows) > MAX_TURNS_PER_OWNER:
        raise ValueError('owner limit')
    counts = Counter()
    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) != 3:
            raise ValueError('turn shape')
        thread, question, answer = row
        counts[PrivateChatMemory.validate_thread(thread)] += 1
        if counts[thread] > MAX_TURNS_PER_THREAD:
            raise ValueError('thread limit')
        for text, size in ((question, 3000), (answer, 12000)):
            if not isinstance(text, str) or not text.strip() or '\0' in text or len(text) > size:
                raise ValueError('invalid turn')
            text.encode('utf8')


class Vault:
    def __init__(self, owner_key):
        if type(owner_key) is not bytes or len(owner_key) != 32:
            raise ValueError('owner key')
        self.namespace = hmac.digest(owner_key, b'sc360:private-chat-owner:v1', 'sha256')
        self.owner_id = hmac.digest(owner_key, DOMAIN+b'owner', 'sha256').hex()
        self._aad = DOMAIN + self.namespace
        self._cipher = AESGCM(hmac.digest(owner_key, DOMAIN+b'encryption', 'sha256'))

    def _check(self, memory):
        if not hmac.compare_digest(memory.namespace, self.namespace):
            raise PermissionError('owner mismatch')
        from private_chat_memory_sqlcipher import SQLCipherPrivateChatMemory
        if type(memory) is not SQLCipherPrivateChatMemory:
            raise TypeError('SQLCipher required')

    def _seal(self, rows):
        _validate(rows)
        raw = json.dumps(rows, ensure_ascii=False, separators=(',', ':')).encode()
        nonce = os.urandom(12)
        sealed = nonce + self._cipher.encrypt(nonce, raw, self._aad)
        if len(sealed) > LIMIT:
            raise ValueError('size limit')
        return sealed

    def _open(self, sealed):
        if type(sealed) is not bytes or not 28 <= len(sealed) <= LIMIT:
            raise ValueError('snapshot size')
        rows = json.loads(self._cipher.decrypt(sealed[:12], sealed[12:], self._aad))
        _validate(rows)
        return rows

    def export(self, memory, *, consent=False):
        _require(consent)
        self._check(memory)
        with memory._database() as db:
            if db is None:
                raise FileNotFoundError('no encrypted memory')
            rows = db.execute('SELECT thread,question,answer FROM lab_chat_turns '
                              'WHERE namespace=? ORDER BY id LIMIT ?',
                              (self.namespace, MAX_TURNS_PER_OWNER+1)).fetchall()
        return self._seal(rows)

    def restore(self, memory, sealed, *, consent=False):
        _require(consent)
        self._check(memory)
        rows = self._open(sealed)
        with memory._database(write=True, create=True) as db:
            if db.execute('SELECT 1 FROM lab_chat_turns LIMIT 1').fetchone():
                raise FileExistsError('restore requires empty memory')
            db.executemany('INSERT INTO lab_chat_turns(namespace,thread,question,answer) '
                           'VALUES(?,?,?,?)', [(self.namespace, *turn) for turn in rows])
        return len(rows)

    def retain(self, memory, keep, *, consent=False):
        _require(consent)
        if type(keep) is not int or not 0 <= keep <= MAX_TURNS_PER_OWNER:
            raise ValueError('retention limit')
        self._check(memory)
        with memory._database(write=True) as db:
            if db is None:
                return 0
            if db.execute('PRAGMA secure_delete').fetchone() != (1,):
                raise RuntimeError('secure_delete required')
            return db.execute('DELETE FROM lab_chat_turns WHERE namespace=? AND id NOT IN '
                              '(SELECT id FROM lab_chat_turns WHERE namespace=? ORDER BY id DESC LIMIT ?)',
                              (self.namespace, self.namespace, keep)).rowcount

    def archive(self, cursor, sealed, *, consent=False):
        _require(consent)
        self._open(sealed)
        digest = hashlib.sha256(sealed).hexdigest()
        cursor.execute('INSERT INTO vault058(owner_id,snapshot_id,sealed) VALUES(%s,%s,%s) '
                       'ON CONFLICT(owner_id,snapshot_id) DO NOTHING',
                       (self.owner_id, digest, sealed))
        if self.retrieve(cursor, digest, consent=True) != sealed:
            raise ValueError('archive verification failed')
        return digest

    def retrieve(self, cursor, digest, *, consent=False):
        _require(consent)
        if not re.fullmatch('[0-9a-f]{64}', digest):
            raise ValueError('snapshot identity')
        cursor.execute('SELECT sealed FROM vault058 WHERE owner_id=%s AND snapshot_id=%s',
                       (self.owner_id, digest))
        row = cursor.fetchone()
        if row is None:
            raise LookupError('snapshot missing')
        if not isinstance(row[0], (memoryview, bytes)) or len(row[0]) > LIMIT:
            raise ValueError('snapshot format')
        sealed = bytes(row[0])
        if not hmac.compare_digest(digest, hashlib.sha256(sealed).hexdigest()):
            raise ValueError('snapshot mismatch')
        self._open(sealed)
        return sealed
