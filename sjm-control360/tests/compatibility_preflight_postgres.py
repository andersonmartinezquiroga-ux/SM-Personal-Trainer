#!/usr/bin/env python3
"""Targeted PostgreSQL compatibility/ACL/rollback rehearsal.

This is deliberately NOT a replay of the earlier 22 assertions and NOT a
verification against the live service. It uses temporary synthetic roles and
the candidate migration in a disposable PostgreSQL database. The report keeps
real-service compatibility blocked until an approved schema/ACL snapshot exists.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import traceback
from datetime import datetime, timedelta, timezone

import psycopg
from psycopg.rows import dict_row

ROOT = pathlib.Path(__file__).resolve().parents[2]
MIGRATION_REL = "sjm-control360/sql/candidates/20261210_america_relay_assignment_gate_candidate.sql"
MIGRATION = ROOT / MIGRATION_REL
SNAPSHOT_SQL = ROOT / "sjm-control360/sql/diagnostics/20261210_sjm_ops_readonly_compatibility_snapshot.sql"
REPORT = ROOT / "sjm-control360/evidence/america-compatibility-preflight.json"
DB = "sjm_america_compat_preflight"
OWNER = "sjm_compat_owner"
RUNTIME = "sjm_compat_runtime"
INVOKER = "sjm_compat_invoker"

checks: list[dict] = []
blockers: list[str] = [
    "No sanitized schema-only export of the live sjm_ops service schema is present in the repository.",
    "No read-only snapshot of the live function owners, SECURITY mode, ACLs, default privileges, or runtime role is present.",
    "The live service was intentionally not contacted; real-service compatibility and full live rollback therefore remain unverified."
]
failure = None
admin = None
conn = None
database_created = False
database_dropped = False
roles_created = False
baseline = {}

def check(name: str, passed: bool, detail=None):
    checks.append({"name": name, "passed": bool(passed), "detail": detail})
    if not passed:
        raise AssertionError(f"{name}: {detail}")

def function_meta(signature: str) -> dict:
    return conn.execute(
        """
        SELECT p.proowner::regrole::text AS owner,
               p.proacl::text AS acl,
               p.prosecdef AS security_definer,
               p.proconfig AS config,
               pg_catalog.pg_get_functiondef(p.oid) AS definition
        FROM pg_catalog.pg_proc p
        WHERE p.oid = %s::regprocedure
        """,
        (signature,),
    ).fetchone()

def public_execute(signature: str) -> bool:
    return bool(conn.execute(
        """
        SELECT EXISTS (
            SELECT 1
            FROM pg_catalog.pg_proc p
            CROSS JOIN LATERAL pg_catalog.aclexplode(
                COALESCE(p.proacl, pg_catalog.acldefault('f', p.proowner))
            ) a
            WHERE p.oid = %s::regprocedure
              AND a.grantee = 0
              AND a.privilege_type = 'EXECUTE'
        )
        """,
        (signature,),
    ).fetchone()["exists"])

def public_table_access(regclass: str) -> list[str]:
    return conn.execute(
        """
        SELECT DISTINCT a.privilege_type
        FROM pg_catalog.pg_class c
        CROSS JOIN LATERAL pg_catalog.aclexplode(
            COALESCE(c.relacl, pg_catalog.acldefault('r', c.relowner))
        ) a
        WHERE c.oid = %s::regclass
          AND a.grantee = 0
        ORDER BY a.privilege_type
        """,
        (regclass,),
    ).fetchall()

def select_rows(function: str) -> list[dict]:
    if function not in (
        "sjm_ops.radar_mundial_operational_batch_v2(text)",
        "sjm_ops.radar_mundial_relevo_lote_v1(text)",
    ):
        raise ValueError("Unexpected selector")
    return conn.execute(
        f"SELECT * FROM {function.split('(')[0]}(%s) ORDER BY order_id",
        ("america",),
    ).fetchall()

def create_fixture():
    conn.execute(f"CREATE SCHEMA sjm_ops AUTHORIZATION {OWNER}")
    conn.execute(f"GRANT USAGE ON SCHEMA sjm_ops TO {RUNTIME}, {INVOKER}")
    conn.execute(f"SET ROLE {OWNER}")
    conn.execute("""
        CREATE TABLE sjm_ops.control_continuity_checkpoints_v1 (
            revision bigint PRIMARY KEY,
            summary jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT pg_catalog.clock_timestamp()
        )
    """)
    conn.execute("""
        CREATE TABLE sjm_ops.c360_mando18_routing_v1 (
            order_id bigint PRIMARY KEY,
            radar_id integer NOT NULL,
            mission text NOT NULL,
            tarea text NOT NULL,
            route text NOT NULL,
            last_evidence_at timestamptz,
            route_priority integer NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE sjm_ops.mando18_avances (
            orden bigint NOT NULL,
            fecha timestamptz NOT NULL,
            referencia text,
            detalle text
        )
    """)
    conn.execute("""
        CREATE TABLE sjm_ops.mando18_disponibles (
            id bigint PRIMARY KEY,
            radar integer NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE sjm_ops.control360_radar_queue_reconciled_v4 (
            source_system text,
            source_id text,
            resolved_radar integer,
            organization text,
            opportunity text,
            official_url text,
            next_action text,
            permiso_ejecucion text,
            deadline timestamptz,
            last_changed_at timestamptz,
            pendiente_de_gestion_corregido boolean
        )
    """)
    conn.execute("""
        CREATE FUNCTION sjm_ops.c360_radar_claim_gate_v1(text, text, integer)
        RETURNS boolean LANGUAGE sql IMMUTABLE
        AS $function$ SELECT true $function$
    """)
    conn.execute("""
        CREATE FUNCTION sjm_ops.radar_mundial_operational_batch_v2(p_route text)
        RETURNS TABLE(
            order_id bigint, radar_id integer, mission text, tarea text,
            route text, last_advance_at timestamptz, last_reference text,
            last_hint text, closure_candidates jsonb
        )
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO ''
        AS $function$
            SELECT NULL::bigint, NULL::integer, NULL::text, NULL::text,
                   NULL::text, NULL::timestamptz, NULL::text, NULL::text,
                   NULL::jsonb WHERE false
        $function$
    """)
    conn.execute("""
        CREATE FUNCTION sjm_ops.radar_mundial_relevo_lote_v1(p_route text)
        RETURNS TABLE(
            revision bigint, order_id bigint, radar_id integer, tarea text,
            last_at timestamptz, last_hint text
        )
        LANGUAGE sql STABLE SECURITY INVOKER SET search_path TO ''
        AS $function$
            SELECT NULL::bigint, NULL::bigint, NULL::integer, NULL::text,
                   NULL::timestamptz, NULL::text WHERE false
        $function$
    """)
    conn.execute("""
        REVOKE ALL ON FUNCTION sjm_ops.radar_mundial_operational_batch_v2(text) FROM PUBLIC;
        REVOKE ALL ON FUNCTION sjm_ops.radar_mundial_relevo_lote_v1(text) FROM PUBLIC;
    """)
    conn.execute(
        f"GRANT EXECUTE ON FUNCTION sjm_ops.radar_mundial_operational_batch_v2(text) TO {RUNTIME}"
    )
    conn.execute(
        f"GRANT EXECUTE ON FUNCTION sjm_ops.radar_mundial_relevo_lote_v1(text) TO {INVOKER}"
    )
    now = datetime.now(timezone.utc)
    conn.execute(
        "INSERT INTO sjm_ops.control_continuity_checkpoints_v1(revision, summary) "
        "VALUES (519, %s::jsonb)",
        (json.dumps({"progress": "synthetic pre-migration checkpoint"}),),
    )
    for i in range(1, 7):
        order_id = 1000 + i
        radar_id = [1, 2, 7, 9, 11, 14][i - 1]
        conn.execute(
            """
            INSERT INTO sjm_ops.c360_mando18_routing_v1
                (order_id, radar_id, mission, tarea, route, last_evidence_at, route_priority)
            VALUES (%s, %s, %s, 'pendientes', 'america', %s, %s)
            """,
            (order_id, radar_id, f"Synthetic America order {i}", now - timedelta(minutes=i), i),
        )
        conn.execute(
            "INSERT INTO sjm_ops.mando18_disponibles(id, radar) VALUES (%s, %s)",
            (order_id, radar_id),
        )
    conn.execute("RESET ROLE")
    conn.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA sjm_ops TO {INVOKER}")
    conn.execute(
        f"GRANT EXECUTE ON FUNCTION sjm_ops.c360_radar_claim_gate_v1(text, text, integer) TO {INVOKER}"
    )

try:
    check("candidate migration file exists", MIGRATION.is_file(), str(MIGRATION))
    migration_text = MIGRATION.read_text(encoding="utf-8")
    migration_sha = hashlib.sha256(migration_text.encode("utf-8")).hexdigest()

    admin = psycopg.connect(dbname="postgres", autocommit=True)
    admin.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")
    admin.execute(f"DROP ROLE IF EXISTS {INVOKER}")
    admin.execute(f"DROP ROLE IF EXISTS {RUNTIME}")
    admin.execute(f"DROP ROLE IF EXISTS {OWNER}")
    admin.execute(f"CREATE ROLE {OWNER} NOLOGIN")
    admin.execute(f"CREATE ROLE {RUNTIME} NOLOGIN")
    admin.execute(f"CREATE ROLE {INVOKER} NOLOGIN")
    roles_created = True
    admin.execute(f"CREATE DATABASE {DB} TEMPLATE template0")
    database_created = True

    conn = psycopg.connect(dbname=DB, autocommit=True, row_factory=dict_row)
    create_fixture()

    # Validate the read-only service snapshot query against this disposable fixture.
    snapshot_text = SNAPSHOT_SQL.read_text(encoding="utf-8")
    query = snapshot_text.split("-- SNAPSHOT_QUERY_BEGIN", 1)[1].split("-- SNAPSHOT_QUERY_END", 1)[0].strip()
    with conn.transaction():
        conn.execute("SET TRANSACTION READ ONLY")
        snapshot_row = conn.execute(query, prepare=False).fetchone()
        snapshot_json = json.loads(snapshot_row["snapshot"])
        read_only_state = conn.execute("SHOW transaction_read_only").fetchone()["transaction_read_only"]
    check(
        "read-only service snapshot query returns schema, selectors and role context",
        snapshot_json["schema"]["name"] == "sjm_ops"
        and len(snapshot_json["functions"]) >= 3
        and any(role["role"] == OWNER for role in snapshot_json["role_context"]),
        {"schema": snapshot_json["schema"]["name"], "functions": len(snapshot_json["functions"]), "roles": [role["role"] for role in snapshot_json["role_context"]]},
    )
    check(
        "service snapshot executes in a read-only PostgreSQL transaction",
        read_only_state == "on" and snapshot_json["capture"]["transaction_read_only"] == "on",
        {"show_transaction_read_only": read_only_state, "captured": snapshot_json["capture"]["transaction_read_only"]},
    )

    # Capture the exact pre-migration synthetic function definitions and ACLs.
    for sig in (
        "sjm_ops.radar_mundial_operational_batch_v2(text)",
        "sjm_ops.radar_mundial_relevo_lote_v1(text)",
    ):
        baseline[sig] = function_meta(sig)
    check(
        "synthetic baseline contains both SECURITY DEFINER and SECURITY INVOKER selector modes",
        baseline["sjm_ops.radar_mundial_operational_batch_v2(text)"]["security_definer"]
        and not baseline["sjm_ops.radar_mundial_relevo_lote_v1(text)"]["security_definer"],
        {k: v["security_definer"] for k, v in baseline.items()},
    )
    check(
        "synthetic selector ACLs are distinct and runtime role has no direct table SELECT",
        "sjm_compat_runtime=X" in (baseline["sjm_ops.radar_mundial_operational_batch_v2(text)"]["acl"] or "")
        and "sjm_compat_invoker=X" in (baseline["sjm_ops.radar_mundial_relevo_lote_v1(text)"]["acl"] or "")
        and not conn.execute(
            "SELECT pg_catalog.has_table_privilege(%s, 'sjm_ops.mando18_avances', 'SELECT')",
            (RUNTIME,),
        ).fetchone()["has_table_privilege"],
        {k: v["acl"] for k, v in baseline.items()},
    )

    # A PUBLIC-callable INVOKER selector cannot be kept working with a private
    # helper without widening the helper to PUBLIC. The migration must abort
    # before creating any candidate objects in this case.
    conn.execute(
        "GRANT EXECUTE ON FUNCTION sjm_ops.radar_mundial_relevo_lote_v1(text) TO PUBLIC"
    )
    conn.execute(f"SET ROLE {OWNER}")
    public_invoker_blocked = False
    public_invoker_error = None
    try:
        conn.execute(migration_text, prepare=False)
    except psycopg.Error as exc:
        public_invoker_error = exc.diag.message_primary if exc.diag else str(exc)
        public_invoker_blocked = "INVOKER selector is executable by PUBLIC" in public_invoker_error
        conn.execute("ROLLBACK")
    finally:
        conn.execute("RESET ROLE")
    conn.execute(
        "REVOKE EXECUTE ON FUNCTION sjm_ops.radar_mundial_relevo_lote_v1(text) FROM PUBLIC"
    )
    check(
        "candidate fails closed for PUBLIC EXECUTE on an INVOKER selector",
        public_invoker_blocked,
        public_invoker_error,
    )
    check(
        "failed PUBLIC/INVOKER preflight leaves no assignment objects",
        conn.execute(
            "SELECT pg_catalog.to_regclass('sjm_ops.c360_route_assignment_events_v1') IS NULL"
        ).fetchone()["?column?"],
        "assignment table absent after aborted transaction",
    )
    check(
        "failed PUBLIC/INVOKER preflight leaves selector owner, ACL and mode unchanged",
        all(
            function_meta(sig)["owner"] == baseline[sig]["owner"]
            and function_meta(sig)["acl"] == baseline[sig]["acl"]
            and function_meta(sig)["security_definer"] == baseline[sig]["security_definer"]
            for sig in baseline
        ),
        "both selector definitions retain their preflight metadata",
    )

    # Apply only to this disposable PostgreSQL database, never to the service.
    conn.execute(f"SET ROLE {OWNER}")
    conn.execute(migration_text, prepare=False)
    conn.execute("RESET ROLE")

    after = {
        sig: function_meta(sig)
        for sig in baseline
    }
    helper_sig = "sjm_ops.c360_america_relay_assignment_event_v1()"
    guard_sig = "sjm_ops.c360_route_assignment_event_guard_v1()"
    helper_public_execute = public_execute(helper_sig)
    guard_public_execute = public_execute(guard_sig)
    helper_acl = function_meta(helper_sig)["acl"] or ""
    public_table_privileges = public_table_access("sjm_ops.c360_route_assignment_events_v1")
    selector_acl_unchanged = all(
        after[sig]["acl"] == baseline[sig]["acl"] for sig in baseline
    )
    selector_security_unchanged = all(
        after[sig]["security_definer"] == baseline[sig]["security_definer"]
        for sig in baseline
    )

    check(
        "candidate preserves existing selector ACLs in the synthetic baseline",
        selector_acl_unchanged,
        {k: {"before": baseline[k]["acl"], "after": after[k]["acl"]} for k in baseline},
    )
    check(
        "new assignment table grants no PUBLIC data privileges under standard PostgreSQL defaults",
        public_table_privileges == [],
        public_table_privileges,
    )
    check(
        "new helper has no PUBLIC EXECUTE",
        not helper_public_execute,
        {"public_execute": helper_public_execute, "acl": helper_acl},
    )
    check(
        "new trigger guard has no PUBLIC EXECUTE",
        not guard_public_execute,
        {"public_execute": guard_public_execute, "acl": function_meta(guard_sig)["acl"]},
    )
    check(
        "helper EXECUTE is limited to selector owners and explicit INVOKER grantees",
        "sjm_compat_owner=X" in helper_acl
        and "sjm_compat_invoker=X" in helper_acl
        and "sjm_compat_runtime=X" not in helper_acl
        and "PUBLIC" not in helper_acl,
        helper_acl,
    )
    helper_meta = function_meta(helper_sig)
    invoker_table_select = conn.execute(
        "SELECT pg_catalog.has_table_privilege(%s, 'sjm_ops.c360_route_assignment_events_v1', 'SELECT')",
        (INVOKER,),
    ).fetchone()["has_table_privilege"]
    check(
        "assignment helper is SECURITY DEFINER and INVOKER caller has no direct assignment-table SELECT",
        helper_meta["security_definer"]
        and helper_meta["owner"] == OWNER
        and not invoker_table_select,
        {"helper_owner": helper_meta["owner"], "helper_security_definer": helper_meta["security_definer"], "invoker_table_select": invoker_table_select},
    )
    check(
        "selector SECURITY mode preservation audit",
        selector_security_unchanged,
        {k: {"before": baseline[k]["security_definer"], "after": after[k]["security_definer"]} for k in baseline},
    )

    # Invoke each selector under its pre-existing synthetic caller role.
    runtime_invocation = {"ok": False, "sqlstate": None, "message": None}
    conn.execute(f"SET ROLE {RUNTIME}")
    try:
        conn.execute(
            "SELECT * FROM sjm_ops.radar_mundial_operational_batch_v2('america')"
        ).fetchall()
        runtime_invocation["ok"] = True
    except psycopg.Error as exc:
        runtime_invocation["sqlstate"] = exc.sqlstate
        runtime_invocation["message"] = exc.diag.message_primary if exc.diag else str(exc)
    finally:
        conn.execute("RESET ROLE")
    check(
        "synthetic SECURITY DEFINER runtime-role invocation after replacement",
        runtime_invocation["ok"],
        runtime_invocation,
    )

    invoker_invocation = {"ok": False, "sqlstate": None, "message": None}
    conn.execute(f"SET ROLE {INVOKER}")
    try:
        conn.execute(
            "SELECT * FROM sjm_ops.radar_mundial_relevo_lote_v1('america')"
        ).fetchall()
        invoker_invocation["ok"] = True
    except psycopg.Error as exc:
        invoker_invocation["sqlstate"] = exc.sqlstate
        invoker_invocation["message"] = exc.diag.message_primary if exc.diag else str(exc)
    finally:
        conn.execute("RESET ROLE")
    check(
        "synthetic SECURITY INVOKER role receives only the helper EXECUTE needed by its selector",
        invoker_invocation["ok"],
        invoker_invocation,
    )

    # No assignment event exists after migration: default remains fail-closed.
    check(
        "migration alone does not reactivate America in either selector",
        select_rows("sjm_ops.radar_mundial_operational_batch_v2(text)") == []
        and select_rows("sjm_ops.radar_mundial_relevo_lote_v1(text)") == [],
        "both selectors returned zero America rows",
    )

    # Explicit synthetic authorization, then a new technical note, then pause.
    now = datetime.now(timezone.utc)
    conn.execute(
        """
        INSERT INTO sjm_ops.c360_route_assignment_events_v1
            (route, state, worker, valid_from, valid_until, assignment_ref)
        VALUES ('america', 'active', 'cierre', %s, %s, 'SYNTHETIC-AUTH-COMPAT-001')
        """,
        (now - timedelta(minutes=2), now + timedelta(hours=2)),
    )
    conn.execute(
        "INSERT INTO sjm_ops.control_continuity_checkpoints_v1(revision, summary) "
        "VALUES (520, %s::jsonb)",
        (json.dumps({"tipo": "nota_tecnica", "detalle": "nota técnica nueva sintética; no cambia asignación de ruta"}),),
    )
    op_after_note = select_rows("sjm_ops.radar_mundial_operational_batch_v2(text)")
    relay_after_note = select_rows("sjm_ops.radar_mundial_relevo_lote_v1(text)")
    check(
        "new technical note does not cut an explicitly assigned America route",
        len(op_after_note) == 6 and len(relay_after_note) == 6,
        {"operational_count": len(op_after_note), "relay_count": len(relay_after_note)},
    )
    check(
        "revision remains checkpoint metadata after technical note",
        {r["revision"] for r in relay_after_note} == {520},
        [r["revision"] for r in relay_after_note],
    )

    conn.execute(
        """
        INSERT INTO sjm_ops.c360_route_assignment_events_v1
            (route, state, worker, valid_from, valid_until, assignment_ref)
        VALUES ('america', 'paused', 'cierre', %s, %s, 'SYNTHETIC-PAUSE-COMPAT-002')
        """,
        (now - timedelta(minutes=1), now + timedelta(hours=2)),
    )
    check(
        "later pause overrides the active event without fallback",
        select_rows("sjm_ops.radar_mundial_operational_batch_v2(text)") == []
        and select_rows("sjm_ops.radar_mundial_relevo_lote_v1(text)") == [],
        "both selectors returned zero America rows after pause",
    )

    # Full synthetic rollback: restore original function DDL, remove candidate
    # helper/guard/table/index/triggers, then compare owners and ACLs.
    for sig, meta in baseline.items():
        conn.execute(meta["definition"])
    conn.execute(f"DROP FUNCTION {helper_sig}")
    conn.execute("DROP TABLE sjm_ops.c360_route_assignment_events_v1")
    conn.execute("DROP FUNCTION sjm_ops.c360_route_assignment_event_guard_v1()")

    restored = {
        sig: function_meta(sig)
        for sig in baseline
    }
    check(
        "synthetic rollback restores exact selector definitions",
        all(restored[sig]["definition"] == baseline[sig]["definition"] for sig in baseline),
        {k: restored[k]["definition"] == baseline[k]["definition"] for k in baseline},
    )
    check(
        "synthetic rollback restores selector owners, ACLs and SECURITY mode",
        all(
            restored[sig]["owner"] == baseline[sig]["owner"]
            and restored[sig]["acl"] == baseline[sig]["acl"]
            and restored[sig]["security_definer"] == baseline[sig]["security_definer"]
            for sig in baseline
        ),
        {
            k: {
                "owner_before": baseline[k]["owner"], "owner_after": restored[k]["owner"],
                "acl_before": baseline[k]["acl"], "acl_after": restored[k]["acl"],
                "security_before": baseline[k]["security_definer"],
                "security_after": restored[k]["security_definer"],
            }
            for k in baseline
        },
    )
    check(
        "synthetic rollback removes all candidate assignment objects",
        conn.execute(
            """
            SELECT pg_catalog.to_regclass('sjm_ops.c360_route_assignment_events_v1') IS NULL
               AND pg_catalog.to_regprocedure('sjm_ops.c360_america_relay_assignment_event_v1()') IS NULL
               AND pg_catalog.to_regprocedure('sjm_ops.c360_route_assignment_event_guard_v1()') IS NULL
            AS removed
            """
        ).fetchone()["removed"],
        "table, helper and trigger function absent",
    )

except Exception as exc:
    failure = f"{type(exc).__name__}: {exc}"
    traceback.print_exc()
finally:
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass
    if admin is not None:
        try:
            admin.execute(
                "SELECT pg_catalog.pg_terminate_backend(pid) "
                "FROM pg_catalog.pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_catalog.pg_backend_pid()",
                (DB,),
            )
            admin.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")
            database_dropped = True
        except Exception as exc:
            failure = failure or f"CleanupError: {type(exc).__name__}: {exc}"
            traceback.print_exc()
        try:
            if roles_created:
                admin.execute(f"DROP ROLE IF EXISTS {INVOKER}")
                admin.execute(f"DROP ROLE IF EXISTS {RUNTIME}")
                admin.execute(f"DROP ROLE IF EXISTS {OWNER}")
        except Exception as exc:
            failure = failure or f"RoleCleanupError: {type(exc).__name__}: {exc}"
            traceback.print_exc()
        admin.close()

REPORT.parent.mkdir(parents=True, exist_ok=True)
report = {
    "status": "diagnostic_completed_real_service_compatibility_blocked" if failure is None and database_dropped else "failed",
    "engine": "ephemeral PostgreSQL 16",
    "scope": "synthetic schema and synthetic NOLOGIN roles only",
    "migration_path": MIGRATION_REL,
    "migration_sha256": hashlib.sha256(MIGRATION.read_bytes()).hexdigest() if MIGRATION.exists() else None,
    "live_service_contacted": False,
    "supabase_production_contacted": False,
    "live_schema_snapshot_available": False,
    "live_runtime_role_snapshot_available": False,
    "database_created": database_created,
    "database_dropped": database_dropped,
    "synthetic_roles_dropped": roles_created,
    "q_priority_changed": False,
    "main_changed": False,
    "schedules_changed": False,
    "live_roles_changed": False,
    "global_checkpoints_written": False,
    "assertions": checks,
    "blockers": blockers,
    "failure": failure,
    "generated_at_utc": datetime.now(timezone.utc).isoformat(),
}
REPORT.parent.mkdir(parents=True, exist_ok=True)
REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
if failure is not None or not database_dropped:
    sys.exit(1)
