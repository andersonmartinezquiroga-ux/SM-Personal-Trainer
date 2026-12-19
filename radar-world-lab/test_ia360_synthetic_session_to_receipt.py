"""Synthetic end-to-end intake -> idempotent queue -> receipt recovery.

No external services, credentials, or real task execution. The fake database
enforces owner filtering and mimics only the SQL statements in this contract.
"""
import unittest
import uuid
from unittest.mock import patch
from ia360_private_session_boundary import (
    submit_from_verified_session, read_from_verified_session
)

OWNER = "synthetic-owner-360"
PAYLOAD = {
    "specialist": "radar",
    "intent": "Synthetic review; do not contact anyone",
    "idempotency_key": "synthetic-receipt-0001",
}


class FakeCursor:
    def __init__(self, db):
        self.db = db
        self.row = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        if "INSERT INTO public.ia360_superbrain_tasks_lab" in sql:
            key = (params["owner_id"], params["idempotency_hash"])
            if key in self.db.by_key:
                self.row = None
            else:
                task_id = str(uuid.uuid4())
                self.db.by_key[key] = task_id
                self.db.rows[task_id] = (task_id, "queued", 0, None, None, key[0])
                self.row = (task_id,)
        elif "WHERE owner_id=%s AND idempotency_hash=%s" in sql:
            task_id = self.db.by_key.get(tuple(params))
            self.row = (task_id,) if task_id else None
        elif "WHERE id=%s AND owner_id=%s" in sql:
            row = self.db.rows.get(params[0])
            self.row = row[:5] if row and row[5] == params[1] else None
        else:
            raise AssertionError("unexpected SQL")

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self):
        self.by_key = {}
        self.rows = {}
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class SyntheticEndToEndTests(unittest.TestCase):
    def test_submit_retry_and_reopen_without_duplicate(self):
        db = FakeConnection()
        with patch("ia360_lab_intake_gateway.writer_preflight",
                   return_value={"ready": True}):
            first = submit_from_verified_session(db, {}, PAYLOAD,
                                                 lambda _: OWNER, OWNER)
            self.assertEqual(first["http_status"], 201)
            self.assertTrue(first["body"]["created"])
            task_id = first["body"]["id"]
            retry = submit_from_verified_session(db, {}, PAYLOAD,
                                                 lambda _: OWNER, OWNER)
            self.assertEqual(retry["http_status"], 200)
            self.assertFalse(retry["body"]["created"])
            self.assertEqual(retry["body"]["id"], task_id)
        reopened = read_from_verified_session(db, {}, task_id,
                                              lambda _: OWNER, OWNER)
        self.assertEqual(reopened["http_status"], 200)
        self.assertEqual(reopened["body"]["receipt"]["state"] if "receipt" in reopened["body"] else reopened["body"].get("state"), "queued")
        self.assertEqual(len(db.rows), 1)
        self.assertEqual(db.commits, 2)

    def test_wrong_session_cannot_read_or_submit(self):
        db = FakeConnection()
        with patch("ia360_lab_intake_gateway.writer_preflight",
                   return_value={"ready": True}):
            created = submit_from_verified_session(db, {}, PAYLOAD,
                                                   lambda _: OWNER, OWNER)
        task_id = created["body"]["id"]
        denied = read_from_verified_session(db, {}, task_id,
                                            lambda _: "another-owner", OWNER)
        self.assertEqual(denied["http_status"], 401)
        self.assertEqual(len(db.rows), 1)


if __name__ == "__main__":
    unittest.main()
