"""Offline replay of actual read-only Neon laboratory receipt shapes.

The two fixture rows were observed through the existing restricted worker role.
No network, credentials, task creation, updates or external submissions.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from ia360_authenticated_task_service import recover_http_receipt


class Cursor:
    def __init__(self, db):
        self.db = db
        self.row = None
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def execute(self, sql, params):
        assert sql.strip().upper().startswith("SELECT ")
        assert "WHERE id=%s AND owner_id=%s" in sql
        assert len(params) == 2
        self.db.reads += 1
        self.row = self.db.rows.get(tuple(params))
    def fetchone(self): return self.row


class DB:
    def __init__(self, rows):
        self.rows = rows
        self.reads = 0
    def cursor(self): return Cursor(self)


def main():
    owner = "sjm-radar-lab-isolated"
    ids = ("ad70b7ee-9327-425b-a88c-7e46a80ae1dd",
           "63d0f01c-e6cc-4010-b833-4ce08c82220a")
    rows = {(task_id, owner): (task_id, "needs_approval", 1, 1, None,
                               "owner_approval_required") for task_id in ids}
    db = DB(rows)
    for task_id in ids:
        response = recover_http_receipt(db, task_id, owner, owner)
        assert response["http_status"] == 200
        assert response["body"]["state"] == "needs_approval"
        assert response["body"]["resubmit"] is False
    assert db.reads == 2
    assert recover_http_receipt(db, ids[0], "unverified", owner)["http_status"] == 401
    assert db.reads == 2
    assert recover_http_receipt(db, ids[0], owner, "another-owner")["http_status"] == 401
    assert db.reads == 2
    assert recover_http_receipt(db, "not-a-uuid", owner, owner)["http_status"] == 400
    assert db.reads == 2
    print("observed Neon lab receipt replay: OK")


if __name__ == "__main__":
    main()
