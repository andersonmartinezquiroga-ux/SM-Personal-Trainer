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

def test_scoped_radar_claim_contract():
    sql = (Path(__file__).parent / "neon_radar_scoped_claim_staged.sql").read_text()
    for token in (
        "CREATE OR REPLACE FUNCTION public.ia360_claim_radar_task_lab(",
        "t.owner_id=p_owner AND t.specialist='radar'",
        "FOR UPDATE SKIP LOCKED",
        "attempt_count<t.max_attempts",
        "lease_token=t.lease_token+1",
        "p_seconds NOT BETWEEN 30 AND 600",
    ):
        assert token in sql, token
    assert "CREATE OR REPLACE FUNCTION public.ia360_claim_task_lab(" not in sql
    for forbidden in ("DROP TABLE", "TRUNCATE", "DELETE FROM", "GRANT ", "SECURITY DEFINER"):
        assert forbidden not in sql.upper(), forbidden

if __name__ == "__main__":
    test_migration_contract()
    test_scoped_radar_claim_contract()
    print("migration contract: PASS")
