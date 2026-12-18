"""Static regression for staged Neon migration. No DB access, no secrets."""
from pathlib import Path

def test_migration_contract():
    sql = (Path(__file__).parent / "neon_reuse_existing_tasks_lab.sql").read_text()
    expected = (
        "ALTER TABLE public.ia360_superbrain_tasks_lab",
        "ADD COLUMN IF NOT EXISTS lease_token",
        "FOR UPDATE SKIP LOCKED",
        "attempt_count<t.max_attempts",
        "lease_token=t.lease_token+1",
        "lease_token=p_token",
        "lease_until>now()",
        "owner_id=p_owner",
        "p_status NOT IN ('succeeded','failed','needs_approval')",
    )
    for token in expected:
        assert token in sql, token
    assert "DROP TABLE" not in sql.upper()
    assert "TRUNCATE" not in sql.upper()
    assert "DELETE FROM" not in sql.upper()

if __name__ == "__main__":
    test_migration_contract()
    print("migration contract: PASS")
