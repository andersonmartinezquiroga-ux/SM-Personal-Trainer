"""Fail-closed preflight for the existing laboratory task writer.

This performs no SQL writes, credential reads or grants. Call it only after
the gateway has independently authenticated the end-user and resolved an
existing database connection. It must not be exposed as a public auth check.
"""
from ia360_authenticated_intake_contract import prepare_task

AUTHORIZED_INTAKE_ROLE = "ia360_lab_planner_writer"
IMMUTABLE_TASK_COLUMNS = ("id", "owner_id", "idempotency_hash", "intent", "specialist")
REQUIRED_INSERT_COLUMNS = ("id", "owner_id", "idempotency_hash", "intent", "specialist", "approval_required", "status")


def writer_preflight(connection, verified_session_owner, configured_lab_owner):
    if (not isinstance(verified_session_owner, str)
            or not verified_session_owner
            or verified_session_owner != configured_lab_owner):
        raise PermissionError("lab_owner_mismatch")
    # Verify that the connection's CURRENT_USER already has table privileges.
    # Never grant or assume privileges based on the configured username.
    with connection.cursor() as cur:
        cur.execute("""SELECT current_user, session_user,
                       has_table_privilege(current_user,
                         'public.ia360_superbrain_tasks_lab','SELECT'),
                       """ + " AND ".join(
                           "has_column_privilege(current_user,"
                           "'public.ia360_superbrain_tasks_lab','" + col + "','INSERT')"
                           for col in REQUIRED_INSERT_COLUMNS
                       ) + """""")
        row = cur.fetchone()
    # A database owner or administrative/service role must never be treated
    # as an acceptable application writer even if it has INSERT and SELECT.
    # An approved lab role must be explicitly configured by the gateway.
    if (not row or row[0] != AUTHORIZED_INTAKE_ROLE
            or row[1] != AUTHORIZED_INTAKE_ROLE
            or row[2] is not True or row[3] is not True):
        return {"ready": False, "reason": "existing_writer_role_not_authorized"}
    # A compromised intake connection must not be able to rewrite task ownership
    # or idempotency. Check effective privileges, not merely explicit grants.
    with connection.cursor() as cur:
        cur.execute("SELECT " + " OR ".join(
            "has_column_privilege(current_user,"
            "'public.ia360_superbrain_tasks_lab','" + col + "','UPDATE')"
            for col in IMMUTABLE_TASK_COLUMNS))
        can_rewrite_identity = cur.fetchone()
    if not can_rewrite_identity or can_rewrite_identity[0] is not False:
        return {"ready": False, "reason": "intake_role_can_rewrite_task_identity"}
    return {"ready": True, "reason": "existing_writer_role_authorized"}


def preflight_payload(payload, verified_session_owner):
    """Reuse the strict intake validator without inserting any task."""
    return prepare_task(payload, verified_session_owner)
