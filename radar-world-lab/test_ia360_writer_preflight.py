"""Offline regression of the read-only writer privilege preflight."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from ia360_writer_preflight import writer_preflight, preflight_payload


class Cursor:
    def __init__(self, privileges, role="ia360_lab_planner_writer", session_role=None, can_rewrite=False):
        self.privileges = privileges
        self.role = role
        self.session_role = session_role if session_role is not None else role
        self.executed = []
        self.can_rewrite = can_rewrite
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def execute(self, sql):
        assert sql.strip().upper().startswith("SELECT ")
        if not self.executed:
            assert "has_table_privilege" in sql
            assert sql.count("has_column_privilege") == 7
        else:
            assert sql.count("has_column_privilege") == 5
            assert "'UPDATE'" in sql
        self.executed.append(sql)
    def fetchone(self):
        return (self.role, self.session_role, *self.privileges) if len(self.executed) == 1 else (self.can_rewrite,)


class Connection:
    def __init__(self, privileges, role="ia360_lab_planner_writer", session_role=None, can_rewrite=False):
        self.c = Cursor(privileges, role, session_role, can_rewrite)
    def cursor(self): return self.c


def main():
    owner = "sjm-radar-lab-isolated"
    db = Connection((True, True))
    assert writer_preflight(db, owner, owner)["ready"] is True
    assert len(db.c.executed) == 2
    db = Connection((True, True), can_rewrite=True)
    assert writer_preflight(db, owner, owner)["reason"] == "intake_role_can_rewrite_task_identity"
    db = Connection((False, True))
    assert writer_preflight(db, owner, owner)["ready"] is False
    db = Connection((True, False))
    assert writer_preflight(db, owner, owner)["ready"] is False
    for administrative_role in ("neondb_owner", "cloud_admin", "neon_service", "other_writer"):
        db = Connection((True, True), administrative_role)
        assert writer_preflight(db, owner, owner)["ready"] is False
    db = Connection((True, True), session_role="neondb_owner")
    assert writer_preflight(db, owner, owner)["ready"] is False
    db = Connection((True, True))
    try:
        writer_preflight(db, "other", owner)
    except PermissionError:
        pass
    else:
        raise AssertionError("must reject mismatched owner")
    assert not db.c.executed
    payload = {"specialist":"radar", "intent":"synthetic smoke",
               "idempotency_key":"writer-preflight-001"}
    assert preflight_payload(payload, owner)["status"] == "queued"
    print("read-only writer preflight: OK")


if __name__ == "__main__":
    main()
