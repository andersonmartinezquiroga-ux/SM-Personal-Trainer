"""Read-only Neon schema gate; never migrates, inserts, or contacts external portals.

Run against existing lab connection using a caller-provided DB-API connection.
"""
REQUIRED_COLUMNS = {
    "id", "owner_id", "idempotency_hash", "intent", "specialist",
    "approval_required", "status", "attempt_count", "max_attempts",
    "lease_owner", "lease_until", "result_ref", "error_code",
}
REQUIRED_STATUSES = {"queued", "running", "succeeded", "failed", "needs_approval"}

def inspect(connection):
    with connection.cursor() as cur:
        cur.execute("""SELECT column_name FROM information_schema.columns
            WHERE table_schema=%s AND table_name=%s""",
            ("public", "ia360_superbrain_tasks_lab"))
        columns = {row[0] for row in cur.fetchall()}
        cur.execute("""SELECT pg_get_constraintdef(oid) FROM pg_constraint
            WHERE conrelid=%s::regclass AND contype=%s""",
            ("public.ia360_superbrain_tasks_lab", "c"))
        constraints = " ".join(str(row[0]) for row in cur.fetchall())
    missing = sorted(REQUIRED_COLUMNS - columns)
    missing_statuses = sorted(s for s in REQUIRED_STATUSES if s not in constraints)
    return {"table_found": bool(columns), "missing_columns": missing,
            "missing_statuses": missing_statuses,
            "fencing_migration_needed": "lease_token" not in columns,
            "ready_for_existing_adapter": not missing and not missing_statuses
                and "lease_token" in columns}
