"""No network. In-memory SQL contract only unless SQLCipher is installed."""
from contextlib import closing
import importlib.util
import os
import sqlite3
import tempfile
import unittest
from cryptography.exceptions import InvalidTag
from vault058 import Vault


class LocalCursor:
    def __init__(self, db):
        self.cursor = db.cursor()

    def execute(self, sql, params):
        self.cursor.execute(sql.replace('%s', '?'), params)

    def fetchone(self):
        return self.cursor.fetchone()


class Tests(unittest.TestCase):
    def setUp(self):
        self.key = os.urandom(32)
        self.vault = Vault(self.key)
        self.rows = [['a'*32, 'SYNTHETIC-QUESTION', 'SYNTHETIC-ANSWER']]
        self.sealed = self.vault._seal(self.rows)

    def test_crypto(self):
        self.assertNotIn(b'SYNTHETIC', self.sealed)
        self.assertNotEqual(self.sealed, self.vault._seal(self.rows))
        self.assertEqual(self.vault._open(self.sealed), self.rows)
        with self.assertRaises(InvalidTag):
            Vault(os.urandom(32))._open(self.sealed)
        with self.assertRaises(InvalidTag):
            self.vault._open(self.sealed[:-1]+bytes([self.sealed[-1]^1]))

    def test_consent_and_limits(self):
        with self.assertRaises(PermissionError):
            self.vault.export(None)
        with self.assertRaises(PermissionError):
            self.vault.restore(None, self.sealed, consent=1)
        with self.assertRaises(PermissionError):
            self.vault.archive(None, self.sealed)
        with self.assertRaises(PermissionError):
            self.vault.retain(None, 0)
        with self.assertRaises(ValueError):
            self.vault._seal(self.rows*13)
        with self.assertRaises(ValueError):
            self.vault._seal(self.rows*121)

    def test_sql_contract(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('CREATE TABLE vault058(owner_id text,snapshot_id text,sealed blob NOT NULL,'
                       'PRIMARY KEY(owner_id,snapshot_id))')
            cur = LocalCursor(db)
            digest = self.vault.archive(cur, self.sealed, consent=True)
            self.assertEqual(digest, self.vault.archive(cur, self.sealed, consent=True))
            self.assertEqual(db.execute('SELECT count(*) FROM vault058').fetchone(), (1,))
            with self.assertRaises(LookupError):
                Vault(os.urandom(32)).retrieve(cur,digest,consent=True)
            db.execute('UPDATE vault058 SET sealed=?', (self.vault._seal(self.rows),))
            with self.assertRaises(ValueError):
                self.vault.retrieve(cur,digest,consent=True)

    @unittest.skipUnless(importlib.util.find_spec('sqlcipher3'), 'sqlcipher3 unavailable')
    def test_cipher(self):
        from private_chat_memory_sqlcipher import SQLCipherPrivateChatMemory
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            original = SQLCipherPrivateChatMemory(first,self.key)
            target = SQLCipherPrivateChatMemory(second,self.key)
            original.remember(*self.rows[0],consent=True)
            sealed = self.vault.export(original,consent=True)
            self.assertEqual(self.vault.restore(target,sealed,consent=True),1)
            self.assertEqual(original.read('a'*32),target.read('a'*32))
            with self.assertRaises(FileExistsError):
                self.vault.restore(target,sealed,consent=True)
            self.assertEqual(self.vault.retain(target,0,consent=True),1)
            self.assertEqual(target.read('a'*32),[])
