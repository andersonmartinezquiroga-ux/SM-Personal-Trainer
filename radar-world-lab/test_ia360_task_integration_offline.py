"""Offline end-to-end integration of real intake, receipt and recovery adapters.

Uses a stateful fake SQL connection, not mocks of the adapters themselves.
No Neon credentials, network, external submissions or production writes.
"""
import sys
import uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from ia360_authenticated_task_service import submit_and_read_receipt, recover_http_receipt


class FakeCursor:
    def __init__(self, connection):
        self.connection = connection
        self.row = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params):
        db = self.connection
        if "INSERT INTO public.ia360_superbrain_tasks_lab" in sql:
            assert params["owner_id"] == db.owner
            assert params["approval_required"] is True
            assert params["status"] == "queued"
            key = (params["owner_id"], params["idempotency_hash"])
            if key in db.records:
                self.row = None
            else:
                task_id = str(uuid.uuid4())
                db.records[key] = [task_id, "queued", 0, 0, None, None]
                self.row = (task_id,)
        elif "WHERE owner_id=%s AND idempotency_hash=%s" in sql:
            item = db.records.get(tuple(params))
            self.row = (item[0],) if item else None
        elif "WHERE id=%s AND owner_id=%s" in sql:
            task_id, owner = params
            item = next((v for (o, _), v in db.records.items()
                         if o == owner and v[0] == task_id), None)
            self.row = tuple(item) if item else None
        else:
            raise AssertionError("Unexpected SQL: " + sql)

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, owner):
        self.owner = owner
        self.records = {}
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def main():
    owner = "sjm-radar-lab-isolated"
    db = FakeConnection(owner)
    payload = {"specialist": "radar", "intent": "synthetic offline smoke",
               "idempotency_key": "smoke-20261219-001"}
    first = submit_and_read_receipt(db, payload, owner, owner)
    second = submit_and_read_receipt(db, payload, owner, owner)
    assert first["created"] is True
    assert second["created"] is False
    assert first["id"] == second["id"]
    assert len(db.records) == 1
    assert db.commits == 2 and db.rollbacks == 0
    receipt = recover_http_receipt(db, first["id"], owner, owner)
    assert receipt["http_status"] == 200
    assert receipt["body"]["state"] == "pending"
    assert receipt["body"]["resubmit"] is False
    assert len(db.records) == 1
    # Simulate the Render worker persisting a hold-for-approval state.
    stored = next(iter(db.records.values()))
    stored[1] = "needs_approval"
    stored[2] = 1
    stored[3] = 1
    stored[5] = "owner_approval_required"
    reopened = recover_http_receipt(db, first["id"], owner, owner)
    assert reopened["http_status"] == 200
    assert reopened["body"]["state"] == "needs_approval"
    assert reopened["body"]["resubmit"] is False
    assert len(db.records) == 1
    # A finished task must also be recoverable without resubmission.
    stored[1] = "succeeded"
    completed = recover_http_receipt(db, first["id"], owner, owner)
    assert completed["body"]["state"] == "complete"
    assert completed["body"]["resubmit"] is False
    assert recover_http_receipt(db, first["id"], "other", owner)["http_status"] == 401
    assert recover_http_receipt(db, "bad-uuid", owner, owner)["http_status"] == 400
    assert recover_http_receipt(db, str(uuid.uuid4()), owner, owner)["http_status"] == 404
    # Exercise status aliases emitted by independent cloud workers.
    for worker_state, expected in (
        ("leased", "pending"),
        ("running", "pending"),
        ("approval_required", "needs_approval"),
        ("completed", "complete"),
        ("failed", "failed"),
        ("dead_letter", "failed"),
    ):
        stored[1] = worker_state
        status = recover_http_receipt(db, first["id"], owner, owner)
        assert status["http_status"] == 200
        assert status["body"]["state"] == expected
        assert status["body"]["resubmit"] is False
    assert len(db.records) == 1
    print("authenticated real-adapter offline integration: OK")


if __name__ == "__main__":
    main()
