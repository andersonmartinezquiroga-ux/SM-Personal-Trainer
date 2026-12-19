"""Offline regression of the read-only writer privilege preflight."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from ia360_writer_preflight import writer_preflight, preflight_payload


class Cursor:
    def __init__(self, privileges):
        self.privileges = privileges
        self.executed = []
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def execute(self, sql):
        assert sql.strip().upper().startswith("SELECT ")
        assert "has_table_privilege" in sql
        self.executed.append(sql)
    def fetchone(self):
        return ("existing_role", *self.privileges)


class Connection:
    def __init__(self, privileges):
        self.c = Cursor(privileges)
    def cursor(self): return self.c


def main():
    owner = "sjm-radar-lab-isolated"
    db = Connection((True, True))
    assert writer_preflight(db, owner, owner)["ready"] is True
    assert len(db.c.executed) == 1
    db = Connection((False, True))
    assert writer_preflight(db, owner, owner)["ready"] is False
    db = Connection((True, False))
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
