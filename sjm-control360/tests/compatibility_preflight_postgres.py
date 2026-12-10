#!/usr/bin/env python3
"""PostgreSQL 17 compatibility/ACL/rollback rehearsal.

The disposable fixture is shaped from a read-only live Supabase 17.11 catalog
snapshot: exact selector signatures, owners, SECURITY INVOKER modes, ACLs,
claim-gate return/signature, and relevant relation types. It uses synthetic
rows and NOLOGIN roles only; it never applies DDL or DML to production.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
import traceback
from datetime import datetime, timedelta, timezone

import psycopg
from psycopg.rows import dict_row

ROOT = pathlib.Path(__file__).resolve().parents[2]
MIGRATION_REL = "sjm-control360/sql/candidates/20261210_america_relay_assignment_gate_candidate.sql"
MIGRATION = ROOT / MIGRATION_REL
ROLLBACK_REL = "sjm-control360/sql/rollback/20261210_america_relay_assignment_gate_rollback.sql"
ROLLBACK = ROOT / ROLLBACK_REL
VERIFY_REL = "sjm-control360/sql/diagnostics/20261210_america_post_apply_verify.sql"
VERIFY_SQL = ROOT / VERIFY_REL
SNAPSHOT_SQL = ROOT / "sjm-control360/sql/diagnostics/20261210_sjm_ops_readonly_compatibility_snapshot.sql"
REPORT = ROOT / "sjm-control360/evidence/america-compatibility-preflight.json"
DB = "sjm_america_compat_preflight"
OWNER = "sjm_compat_owner"
RUNTIME = "sjm_compat_runtime"
INVOKER = "sjm_compat_invoker"

checks: list[dict] = []
blockers: list[str] = [
    "No production DDL has been applied; deployment and live rollback remain separate approval gates."
]
failure = None
admin = None
conn = None
database_created = False
database_dropped = False
roles_created = False
baseline = {}
candidate_selector_md5 = {}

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
               p.prosrc AS source,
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

def select_rows(function: str, route: str = "america") -> list[dict]:
    if function not in (
        "sjm_ops.radar_mundial_operational_batch_v2(text)",
        "sjm_ops.radar_mundial_relevo_lote_v1(text)",
    ):
        raise ValueError("Unexpected selector")
    return conn.execute(
        f"SELECT * FROM {function.split('(')[0]}(%s) ORDER BY order_id",
        (route,),
    ).fetchall()

def create_fixture():
    # Live-shaped PostgreSQL 17 catalog: postgres-owned SECURITY INVOKER
    # selectors; service_role has schema USAGE only.
    conn.execute(f"CREATE SCHEMA sjm_ops AUTHORIZATION {OWNER}")
    conn.execute(f"GRANT USAGE ON SCHEMA sjm_ops TO {RUNTIME}")
    conn.execute(f"SET ROLE {OWNER}")
    conn.execute("""
        CREATE TABLE sjm_ops.control_continuity_checkpoints_v1 (
            revision bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            created_at timestamptz NOT NULL DEFAULT pg_catalog.now(),
            source_chat text NOT NULL,
            summary jsonb NOT NULL,
            verified_evidence jsonb NOT NULL DEFAULT '{}'::jsonb,
            next_action text NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE sjm_ops.c360_mando18_routing_source (
            order_id bigint, radar_id integer, tarea text, creado timestamptz,
            mission text, worker_group text, worker_kind text,
            last_evidence_at timestamptz, route text, route_priority bigint
        )
    """)
    conn.execute("""
        CREATE VIEW sjm_ops.c360_mando18_routing_v1
        WITH (security_invoker=true) AS
        SELECT order_id, radar_id, tarea, creado, mission, worker_group,
               worker_kind, last_evidence_at, route, route_priority
        FROM sjm_ops.c360_mando18_routing_source
    """)
    conn.execute("""
        CREATE TABLE sjm_ops.mando18_disponibles_source (
            id bigint, radar integer, tarea text, creado timestamptz,
            evidencia text, finalizado timestamptz
        )
    """)
    conn.execute("""
        CREATE VIEW sjm_ops.mando18_disponibles AS
        SELECT id, radar, tarea, creado, evidencia, finalizado
        FROM sjm_ops.mando18_disponibles_source
    """)
    conn.execute("""
        CREATE TABLE sjm_ops.mando18_avances (
            orden bigint NOT NULL, referencia text NOT NULL,
            detalle text NOT NULL, fecha timestamptz NOT NULL DEFAULT pg_catalog.now()
        )
    """)
    conn.execute("""
        CREATE TABLE sjm_ops.control360_radar_queue_reconciled_source (
            source_system text, source_id text, resolved_radar smallint,
            organization text, opportunity text, raw_status text,
            review_stage text, verification_level text, deadline text,
            next_action text, recorded_evidence text, official_url text,
            last_changed_at timestamptz, accion_segura text,
            accion_reconciliada text, comprobante_conciliacion text,
            accion_final text, evidencia_final text, permiso_ejecucion text,
            motivo_control text, estado_conciliado_por_prueba text,
            case_key_conciliado text, gmail_comprobante_conciliado text,
            accion_por_conciliacion text, pendiente_de_gestion_corregido boolean
        )
    """)
    conn.execute("""
        CREATE VIEW sjm_ops.control360_radar_queue_reconciled_v4 AS
        SELECT source_system, source_id, resolved_radar, organization,
               opportunity, raw_status, review_stage, verification_level,
               deadline, next_action, recorded_evidence, official_url,
               last_changed_at, accion_segura, accion_reconciliada,
               comprobante_conciliacion, accion_final, evidencia_final,
               permiso_ejecucion, motivo_control, estado_conciliado_por_prueba,
               case_key_conciliado, gmail_comprobante_conciliado,
               accion_por_conciliacion, pendiente_de_gestion_corregido
        FROM sjm_ops.control360_radar_queue_reconciled_source
    """)
    conn.execute("""
        CREATE TABLE sjm_ops.c360_radar_directory_v1 (
            radar_id smallint PRIMARY KEY, division text NOT NULL,
            scope_key text NOT NULL, mission text NOT NULL,
            territorial boolean NOT NULL, execution_state text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT pg_catalog.now()
        )
    """)
    conn.execute("""
        CREATE TABLE sjm_ops.control360_registry_v1 (
            source_system text NOT NULL, source_id text NOT NULL,
            source_hash text NOT NULL, payload jsonb NOT NULL,
            detected_radar smallint, radar_method text NOT NULL DEFAULT 'unassigned',
            first_ingested_at timestamptz NOT NULL DEFAULT pg_catalog.now(),
            last_seen_at timestamptz NOT NULL DEFAULT pg_catalog.now(),
            last_changed_at timestamptz NOT NULL DEFAULT pg_catalog.now(),
            semantic_hash text, PRIMARY KEY (source_system, source_id)
        )
    """)
    conn.execute("""
        CREATE TABLE sjm_ops.c360_radar_case_aliases_v1 (
            source_system text NOT NULL, source_id text NOT NULL,
            case_key text NOT NULL, evidence text NOT NULL,
            PRIMARY KEY (source_system, source_id)
        )
    """)
    conn.execute("""
        CREATE TABLE sjm_ops.c360_radar_case_ownership_v1 (
            case_key text NOT NULL PRIMARY KEY, owner_radar_id smallint NOT NULL,
            source_system text NOT NULL, source_id text NOT NULL,
            identity_evidence text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT pg_catalog.now()
        )
    """)
    for table in (
        "control_continuity_checkpoints_v1", "c360_radar_directory_v1",
        "control360_registry_v1", "c360_radar_case_aliases_v1",
        "c360_radar_case_ownership_v1",
    ):
        conn.execute(f"ALTER TABLE sjm_ops.{table} ENABLE ROW LEVEL SECURITY")

    conn.execute("""
        CREATE FUNCTION sjm_ops.c360_radar_claim_gate_v1(
            p_source_system text, p_source_id text, p_radar_id smallint
        ) RETURNS text
        LANGUAGE sql STABLE SET search_path TO ''
        AS $function$
         select case
         when not exists(select 1 from sjm_ops.c360_radar_directory_v1 d where d.radar_id=p_radar_id) then 'unknown_radar'
         when not exists(select 1 from sjm_ops.control360_registry_v1 r where r.source_system=p_source_system and r.source_id=p_source_id) then 'unregistered_source'
         when exists(
         select 1 from sjm_ops.control360_radar_queue_reconciled_v4 q
         where ((q.source_system=p_source_system and q.source_id=p_source_id) or
         exists(select 1 from sjm_ops.c360_radar_case_aliases_v1 a join sjm_ops.c360_radar_case_aliases_v1 b using(case_key)
         where a.source_system=p_source_system and a.source_id=p_source_id and b.source_system=q.source_system and b.source_id=q.source_id))
         and (q.permiso_ejecucion in ('ARCHIVADO','BLOQUEADO','ACUSE_AUDITAR','SEGUIMIENTO_NO_DUPLICAR') or q.permiso_ejecucion like 'YA_ENVIADA%' or q.accion_por_conciliacion in ('NO_REENVIAR_SEGUIMIENTO','COMPROBAR_SIN_REENVIAR','VERIFICAR_Y_SEGUIR'))
         ) then 'no_new_submission'
         when not exists(select 1 from sjm_ops.c360_radar_case_aliases_v1 a where a.source_system=p_source_system and a.source_id=p_source_id) then 'identity_review_required'
         when exists(select 1 from sjm_ops.c360_radar_case_aliases_v1 a join sjm_ops.c360_radar_case_ownership_v1 o using(case_key) where a.source_system=p_source_system and a.source_id=p_source_id and o.owner_radar_id=p_radar_id) then 'owner_review_only'
         else 'other_radar_owns_case' end
        $function$
    """)
    conn.execute("""
        CREATE FUNCTION sjm_ops.radar_mundial_operational_batch_v2(p_route text)
        RETURNS TABLE(
            order_id bigint,
            radar_id integer,
            mission text,
            tarea text,
            route text,
            last_advance_at timestamp with time zone,
            last_reference text,
            last_hint text,
            closure_candidates jsonb
        )
        LANGUAGE sql
        STABLE
        SECURITY INVOKER
        SET search_path TO ''
        AS $function$
WITH latest AS MATERIALIZED (
 -- Preserve the latest explicitly recorded America assignment across unrelated global checkpoints.
 -- An explicit newer key with null/inactive values revokes the assignment; omission does not.
 SELECT
  summary->'america_exclusive_assignment_v1'->>'state' state,
  summary->'america_exclusive_assignment_v1'->>'worker' worker,
  summary->'america_exclusive_assignment_v1'->>'original_standby_verified' standby_verified
 FROM sjm_ops.control_continuity_checkpoints_v1
 WHERE summary ? 'america_exclusive_assignment_v1'
 ORDER BY revision DESC LIMIT 1
), orders AS MATERIALIZED (
 SELECT r.* FROM sjm_ops.c360_mando18_routing_v1 r
 JOIN sjm_ops.mando18_disponibles d ON d.id=r.order_id AND d.radar=r.radar_id
 LEFT JOIN latest l ON true
 WHERE r.route=p_route AND (p_route IN ('cierre','europa_mena','asia_africa') OR (p_route='america' AND l.state='active' AND l.worker='cierre' AND l.standby_verified='true'))
 ORDER BY r.last_evidence_at NULLS FIRST,r.route_priority,r.order_id LIMIT 6
), pending AS MATERIALIZED (
 SELECT q.source_system,q.source_id,q.resolved_radar,q.organization,q.opportunity,q.official_url,q.next_action,q.permiso_ejecucion,q.deadline,q.last_changed_at
 FROM sjm_ops.control360_radar_queue_reconciled_v4 q WHERE p_route='cierre' AND q.pendiente_de_gestion_corregido IS TRUE AND q.resolved_radar IN (SELECT o.radar_id FROM orders o)
)
SELECT o.order_id,o.radar_id,o.mission,o.tarea,o.route,a.fecha,a.referencia,left(a.detalle,240),
 CASE WHEN p_route='cierre' THEN coalesce((SELECT jsonb_agg(to_jsonb(x)) FROM (
 SELECT p.source_system,p.source_id,p.organization,left(p.opportunity,110) opportunity,p.official_url,left(p.next_action,200) next_action,p.permiso_ejecucion,p.deadline,
 sjm_ops.c360_radar_claim_gate_v1(p.source_system,p.source_id,p.resolved_radar) AS claim_gate
 FROM pending p WHERE p.resolved_radar=o.radar_id ORDER BY p.last_changed_at NULLS FIRST,p.source_id LIMIT 2
 ) x),'[]'::jsonb) ELSE '[]'::jsonb END
FROM orders o LEFT JOIN LATERAL (SELECT h.fecha,h.referencia,h.detalle FROM sjm_ops.mando18_avances h WHERE h.orden=o.order_id ORDER BY h.fecha DESC LIMIT 1)a ON true
ORDER BY a.fecha NULLS FIRST,o.route_priority,o.order_id
        $function$
    """)
    conn.execute("""
        CREATE FUNCTION sjm_ops.radar_mundial_relevo_lote_v1(p_route text)
        RETURNS TABLE(
            revision bigint,
            order_id bigint,
            radar_id integer,
            tarea text,
            last_at timestamp with time zone,
            last_hint text
        )
        LANGUAGE sql
        STABLE
        SECURITY INVOKER
        SET search_path TO ''
        AS $function$
 WITH latest AS MATERIALIZED (
   SELECT c.revision, c.summary->'america_exclusive_assignment_v1'->>'state' AS state,
          c.summary->'america_exclusive_assignment_v1'->>'worker' AS worker
   FROM sjm_ops.control_continuity_checkpoints_v1 c
   ORDER BY c.revision DESC LIMIT 1
 )
 SELECT k.revision::bigint,r.order_id::bigint,r.radar_id::integer,r.tarea::text,a.fecha,
        pg_catalog.left(a.detalle,200)
 FROM latest k
 JOIN sjm_ops.c360_mando18_routing_v1 r ON r.route=p_route
 JOIN sjm_ops.mando18_disponibles d ON d.id=r.order_id AND d.radar=r.radar_id
 LEFT JOIN LATERAL (
   SELECT h.fecha,h.detalle FROM sjm_ops.mando18_avances h WHERE h.orden=r.order_id
   ORDER BY h.fecha DESC LIMIT 1
 ) a ON true
 WHERE p_route='cierre' OR (p_route='america' AND k.state='active' AND k.worker='cierre')
 ORDER BY r.route_priority,r.order_id LIMIT 6
        $function$
    """)
    conn.execute("""
        REVOKE ALL ON FUNCTION sjm_ops.c360_radar_claim_gate_v1(text,text,smallint) FROM PUBLIC;
        REVOKE ALL ON FUNCTION sjm_ops.radar_mundial_operational_batch_v2(text) FROM PUBLIC;
        REVOKE ALL ON FUNCTION sjm_ops.radar_mundial_relevo_lote_v1(text) FROM PUBLIC;
    """)
    conn.execute("""
        INSERT INTO sjm_ops.control_continuity_checkpoints_v1
            (revision, source_chat, summary, verified_evidence, next_action)
        OVERRIDING SYSTEM VALUE
        VALUES (519, 'synthetic-live-shape', %s::jsonb, '{}'::jsonb, 'baseline fixture')
    """, (json.dumps({"progress": "synthetic pre-migration checkpoint"}),))

    for i, radar_id in enumerate([1, 2, 7, 9, 11, 14], start=1):
        order_id = 1000 + i
        now = datetime.now(timezone.utc)
        conn.execute("""
            INSERT INTO sjm_ops.c360_mando18_routing_source
                (order_id, radar_id, tarea, creado, mission, worker_group,
                 worker_kind, last_evidence_at, route, route_priority)
            VALUES (%s, %s, 'siga', %s, %s, 'radar', 'synthetic', %s, 'america', %s)
        """, (order_id, radar_id, now, f"Synthetic America order {i}",
              now - timedelta(minutes=i), i))
        conn.execute("""
            INSERT INTO sjm_ops.mando18_disponibles_source
                (id, radar, tarea, creado, evidencia, finalizado)
            VALUES (%s, %s, 'siga', %s, 'synthetic', NULL)
        """, (order_id, radar_id, now))

    # Deliberate orphan in the routing view: it has no matching available-order
    # row and must never be returned by either selector.
    orphan_time = datetime.now(timezone.utc)
    conn.execute("""
        INSERT INTO sjm_ops.c360_mando18_routing_source
            (order_id, radar_id, tarea, creado, mission, worker_group,
             worker_kind, last_evidence_at, route, route_priority)
        VALUES (999, 1, 'siga', %s, 'Synthetic orphan must be excluded',
                'radar', 'synthetic', %s, 'america', 0)
    """, (orphan_time, orphan_time - timedelta(hours=1)))

    now = datetime.now(timezone.utc)
    conn.execute("""
        INSERT INTO sjm_ops.c360_mando18_routing_source
            (order_id, radar_id, tarea, creado, mission, worker_group,
             worker_kind, last_evidence_at, route, route_priority)
        VALUES (2001, 7, 'siga', %s, 'Synthetic Cierre order',
                'cierre', 'synthetic', %s, 'cierre', 1)
    """, (now, now))
    conn.execute("""
        INSERT INTO sjm_ops.mando18_disponibles_source
            (id, radar, tarea, creado, evidencia, finalizado)
        VALUES (2001, 7, 'siga', %s, 'synthetic', NULL)
    """, (now,))
    conn.execute("""
        INSERT INTO sjm_ops.c360_radar_directory_v1
            (radar_id, division, scope_key, mission, territorial, execution_state)
        VALUES (7, 'global', 'radar-7', 'fitness', false, 'active')
    """)
    conn.execute("""
        INSERT INTO sjm_ops.control360_radar_queue_reconciled_source
            (source_system, source_id, resolved_radar, organization, opportunity,
             raw_status, review_stage, verification_level, deadline, next_action,
             recorded_evidence, official_url, last_changed_at, permiso_ejecucion,
             accion_por_conciliacion, pendiente_de_gestion_corregido)
        VALUES ('fixture', 'case-7-001', 7, 'Synthetic', 'Synthetic opportunity',
                'identified', 'review', 'public', '2026-12-31', 'Review',
                'synthetic evidence', 'https://example.invalid/role', pg_catalog.now(),
                'READY', 'NONE', true)
    """)
    conn.execute("RESET ROLE")

try:
    check("candidate migration file exists", MIGRATION.is_file(), str(MIGRATION))
    check("audit-preserving rollback SQL exists", ROLLBACK.is_file(), str(ROLLBACK))
    check("read-only post-application verification SQL exists", VERIFY_SQL.is_file(), str(VERIFY_SQL))
    migration_text = MIGRATION.read_text(encoding="utf-8")
    migration_sha = hashlib.sha256(migration_text.encode("utf-8")).hexdigest()
    rollback_text = ROLLBACK.read_text(encoding="utf-8")
    rollback_sha = hashlib.sha256(rollback_text.encode("utf-8")).hexdigest()
    verify_text = VERIFY_SQL.read_text(encoding="utf-8")
    verify_query = verify_text.split("-- VERIFY_QUERY_BEGIN", 1)[1].split("-- VERIFY_QUERY_END", 1)[0].strip()

    admin = psycopg.connect(dbname="postgres", autocommit=True)
    admin.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")
    admin.execute(f"DROP ROLE IF EXISTS {INVOKER}")
    admin.execute(f"DROP ROLE IF EXISTS {RUNTIME}")
    admin.execute(f"DROP ROLE IF EXISTS {OWNER}")
    admin.execute(f"CREATE ROLE {OWNER} NOLOGIN BYPASSRLS")
    admin.execute(f"CREATE ROLE {RUNTIME} NOLOGIN BYPASSRLS")
    admin.execute(f"CREATE ROLE {INVOKER} NOLOGIN")
    roles_created = True
    admin.execute(f"CREATE DATABASE {DB} TEMPLATE template0")
    database_created = True

    conn = psycopg.connect(dbname=DB, autocommit=True, row_factory=dict_row)
    create_fixture()
    server_major = conn.execute(
        "SELECT current_setting('server_version_num')::integer / 10000 AS major"
    ).fetchone()["major"]
    check(
        "isolated rehearsal runs on PostgreSQL 17, matching the live Supabase major version",
        server_major == 17,
        server_major,
    )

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
        "live-shaped baseline has two SECURITY INVOKER selectors owned by postgres-equivalent role",
        all(not v["security_definer"] and v["owner"] == OWNER for v in baseline.values()),
        {k: {"owner": v["owner"], "security_definer": v["security_definer"]} for k, v in baseline.items()},
    )
    check(
        "live-shaped selector ACLs are owner-only",
        all(f"{OWNER}=X" in (v["acl"] or "") and "PUBLIC" not in (v["acl"] or "") for v in baseline.values()),
        {k: v["acl"] for k, v in baseline.items()},
    )
    check(
        "service_role has schema USAGE only, no selector EXECUTE or direct table SELECT",
        conn.execute("SELECT pg_catalog.has_schema_privilege(%s,'sjm_ops','USAGE')", (RUNTIME,)).fetchone()["has_schema_privilege"]
        and not conn.execute("SELECT pg_catalog.has_function_privilege(%s,'sjm_ops.radar_mundial_operational_batch_v2(text)','EXECUTE')", (RUNTIME,)).fetchone()["has_function_privilege"]
        and not conn.execute("SELECT pg_catalog.has_function_privilege(%s,'sjm_ops.radar_mundial_relevo_lote_v1(text)','EXECUTE')", (RUNTIME,)).fetchone()["has_function_privilege"]
        and not conn.execute("SELECT pg_catalog.has_table_privilege(%s,'sjm_ops.mando18_avances','SELECT')", (RUNTIME,)).fetchone()["has_table_privilege"],
        "schema USAGE true; function EXECUTE and table SELECT false",
    )
    check(
        "authenticated has no sjm_ops schema USAGE",
        not conn.execute("SELECT pg_catalog.has_schema_privilege(%s,'sjm_ops','USAGE')", (INVOKER,)).fetchone()["has_schema_privilege"],
        "no schema usage grant",
    )
    gate_meta = function_meta("sjm_ops.c360_radar_claim_gate_v1(text,text,smallint)")
    check(
        "claim gate contract matches live (text,text,smallint) RETURNS text",
        gate_meta["owner"] == OWNER and not gate_meta["security_definer"]
        and conn.execute("SELECT pg_catalog.pg_get_function_result('sjm_ops.c360_radar_claim_gate_v1(text,text,smallint)'::regprocedure) AS result").fetchone()["result"] == "text",
        {"owner": gate_meta["owner"], "security_definer": gate_meta["security_definer"]},
    )
    check(
        "live queue radar type and routing priority match PostgreSQL catalog",
        conn.execute("SELECT pg_catalog.format_type(a.atttypid,a.atttypmod) AS t FROM pg_catalog.pg_attribute a WHERE a.attrelid='sjm_ops.control360_radar_queue_reconciled_v4'::regclass AND a.attname='resolved_radar'").fetchone()["t"] == "smallint"
        and conn.execute("SELECT pg_catalog.format_type(a.atttypid,a.atttypmod) AS t FROM pg_catalog.pg_attribute a WHERE a.attrelid='sjm_ops.c360_mando18_routing_v1'::regclass AND a.attname='route_priority'").fetchone()["t"] == "bigint",
        "resolved_radar smallint; route_priority bigint",
    )
    pre_migration_operational = select_rows("sjm_ops.radar_mundial_operational_batch_v2(text)", "america")
    pre_migration_relay = select_rows("sjm_ops.radar_mundial_relevo_lote_v1(text)", "america")
    check(
        "captured live selector bodies keep America closed when the latest checkpoint has no assignment key",
        len(pre_migration_operational) == 0 and len(pre_migration_relay) == 0,
        {"operational_rows": len(pre_migration_operational), "relay_rows": len(pre_migration_relay)},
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
    candidate_selector_md5 = {
        sig: hashlib.md5(after[sig]["definition"].encode("utf-8")).hexdigest()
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
        "helper EXECUTE is limited to the existing postgres selector owner",
        f"{OWNER}=X" in helper_acl and RUNTIME not in helper_acl
        and INVOKER not in helper_acl and "PUBLIC" not in helper_acl,
        helper_acl,
    )
    helper_meta = function_meta(helper_sig)
    service_table_select = conn.execute(
        "SELECT pg_catalog.has_table_privilege(%s,'sjm_ops.c360_route_assignment_events_v1','SELECT')",
        (RUNTIME,),
    ).fetchone()["has_table_privilege"]
    auth_table_select = conn.execute(
        "SELECT pg_catalog.has_table_privilege(%s,'sjm_ops.c360_route_assignment_events_v1','SELECT')",
        (INVOKER,),
    ).fetchone()["has_table_privilege"]
    check(
        "assignment helper is private; service_role and authenticated receive no table SELECT",
        helper_meta["security_definer"] and helper_meta["owner"] == OWNER
        and not service_table_select and not auth_table_select,
        {"helper_owner": helper_meta["owner"], "security_definer": helper_meta["security_definer"], "service_role_select": service_table_select, "authenticated_select": auth_table_select},
    )
    check(
        "new assignment table has RLS enabled",
        conn.execute("SELECT c.relrowsecurity FROM pg_catalog.pg_class c WHERE c.oid='sjm_ops.c360_route_assignment_events_v1'::regclass").fetchone()["relrowsecurity"],
        "RLS enabled; no public policy or table grant",
    )
    check(
        "selector SECURITY mode preservation audit",
        selector_security_unchanged,
        {k: {"before": baseline[k]["security_definer"], "after": after[k]["security_definer"]} for k in baseline},
    )

    # Execute the exact operator-facing verification query in a read-only
    # transaction against the synthetic post-migration database.
    conn.execute(f"SET ROLE {OWNER}")
    with conn.transaction():
        conn.execute("SET TRANSACTION READ ONLY")
        verify_row = conn.execute(verify_query, prepare=False).fetchone()
        verify_read_only = conn.execute("SHOW transaction_read_only").fetchone()["transaction_read_only"]
    conn.execute("RESET ROLE")
    verify_report = json.loads(verify_row["jsonb_pretty"])
    check(
        "operator post-application verification SQL is read-only and reports the expected owner",
        verify_read_only == "on"
        and verify_report["transaction_read_only"] == "on"
        and verify_report["current_user"] == OWNER
        and verify_report["server_version"].startswith("17."),
        {"read_only": verify_read_only, "current_user": verify_report["current_user"], "server_version": verify_report["server_version"]},
    )
    check(
        "operator verification SQL confirms closed America, available Cierre and an empty assignment log",
        verify_report["assignment_table"]["row_count"] == 0
        and verify_report["assignment_table"]["rls_enabled"] is True
        and verify_report["assignment_table"]["policy_count"] == 0
        and verify_report["assignment_table"]["non_owner_grants"] == []
        and verify_report["selector_row_counts"]["operational_america"] == 0
        and verify_report["selector_row_counts"]["relay_america"] == 0
        and verify_report["selector_row_counts"]["operational_cierre"] == 1
        and verify_report["selector_row_counts"]["relay_cierre"] == 1,
        {"assignment_table": verify_report["assignment_table"], "selector_row_counts": verify_report["selector_row_counts"]},
    )
    check(
        "operator verification SQL confirms private helper/guard and available-order join",
        all(x["owner"] == OWNER for x in verify_report["private_functions"])
        and all(not x["public_execute"] for x in verify_report["private_functions"])
        and all(x["calls_assignment_helper"] for x in verify_report["selectors"])
        and all(x["preserves_available_order_join"] for x in verify_report["selectors"]),
        {"private_functions": verify_report["private_functions"], "selectors": verify_report["selectors"]},
    )

    postgres_invocation = {"ok": False, "sqlstate": None, "message": None}
    conn.execute(f"SET ROLE {OWNER}")
    try:
        conn.execute("SELECT * FROM sjm_ops.radar_mundial_operational_batch_v2('america')").fetchall()
        postgres_invocation["ok"] = True
    except psycopg.Error as exc:
        postgres_invocation["sqlstate"] = exc.sqlstate
        postgres_invocation["message"] = exc.diag.message_primary if exc.diag else str(exc)
    finally:
        conn.execute("RESET ROLE")
    check(
        "postgres-equivalent owner can invoke SECURITY INVOKER operational selector",
        postgres_invocation["ok"], postgres_invocation,
    )

    service_invocation = {"ok": False, "sqlstate": None, "message": None}
    conn.execute(f"SET ROLE {RUNTIME}")
    try:
        conn.execute("SELECT * FROM sjm_ops.radar_mundial_operational_batch_v2('america')").fetchall()
        service_invocation["ok"] = True
    except psycopg.Error as exc:
        service_invocation["sqlstate"] = exc.sqlstate
        service_invocation["message"] = exc.diag.message_primary if exc.diag else str(exc)
    finally:
        conn.execute("RESET ROLE")
    check(
        "service_role cannot invoke owner-only operational selector",
        not service_invocation["ok"] and service_invocation["sqlstate"] == "42501",
        service_invocation,
    )

    auth_invocation = {"ok": False, "sqlstate": None, "message": None}
    conn.execute(f"SET ROLE {INVOKER}")
    try:
        conn.execute("SELECT * FROM sjm_ops.radar_mundial_relevo_lote_v1('america')").fetchall()
        auth_invocation["ok"] = True
    except psycopg.Error as exc:
        auth_invocation["sqlstate"] = exc.sqlstate
        auth_invocation["message"] = exc.diag.message_primary if exc.diag else str(exc)
    finally:
        conn.execute("RESET ROLE")
    check(
        "authenticated cannot invoke owner-only relay selector",
        not auth_invocation["ok"] and auth_invocation["sqlstate"] == "42501",
        auth_invocation,
    )

    relay_owner_invocation = {"ok": False, "sqlstate": None, "message": None}
    conn.execute(f"SET ROLE {OWNER}")
    try:
        conn.execute("SELECT * FROM sjm_ops.radar_mundial_relevo_lote_v1('america')").fetchall()
        relay_owner_invocation["ok"] = True
    except psycopg.Error as exc:
        relay_owner_invocation["sqlstate"] = exc.sqlstate
        relay_owner_invocation["message"] = exc.diag.message_primary if exc.diag else str(exc)
    finally:
        conn.execute("RESET ROLE")
    check(
        "postgres-equivalent owner can invoke SECURITY INVOKER relay selector",
        relay_owner_invocation["ok"], relay_owner_invocation,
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
        "INSERT INTO sjm_ops.control_continuity_checkpoints_v1"
        "(revision, source_chat, summary, verified_evidence, next_action) "
        "OVERRIDING SYSTEM VALUE "
        "VALUES (520, 'synthetic-live-shape', %s::jsonb, '{}'::jsonb, 'technical note fixture')",
        (json.dumps({"tipo": "nota_tecnica", "detalle": "nota técnica nueva sintética; no cambia asignación de ruta"}),),
    )
    op_after_note = select_rows("sjm_ops.radar_mundial_operational_batch_v2(text)")
    relay_after_note = select_rows("sjm_ops.radar_mundial_relevo_lote_v1(text)")
    check(
        "new technical note does not cut an explicitly assigned America route",
        len(op_after_note) == 6 and len(relay_after_note) == 6,
        {"operational_count": len(op_after_note), "relay_count": len(relay_after_note)},
    )
    expected_available_ids = {1001, 1002, 1003, 1004, 1005, 1006}
    check(
        "both selectors preserve the live available-order join and exclude an orphan routing row",
        {r["order_id"] for r in op_after_note} == expected_available_ids
        and {r["order_id"] for r in relay_after_note} == expected_available_ids,
        {
            "operational_ids": sorted(r["order_id"] for r in op_after_note),
            "relay_ids": sorted(r["order_id"] for r in relay_after_note),
            "orphan_id": 999,
        },
    )
    check(
        "revision remains checkpoint metadata after technical note",
        {r["revision"] for r in relay_after_note} == {520},
        [r["revision"] for r in relay_after_note],
    )
    cierre_rows = conn.execute(
        "SELECT * FROM sjm_ops.radar_mundial_operational_batch_v2('cierre')"
    ).fetchall()
    closure_payload = cierre_rows[0]["closure_candidates"] if cierre_rows else []
    check(
        "Cierre selector calls the live smallint claim-gate signature and keeps its text result",
        len(cierre_rows) == 1 and len(closure_payload) == 1
        and closure_payload[0]["claim_gate"] == "unregistered_source",
        closure_payload,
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

    # Run the exact operator rollback artifact against the disposable database.
    conn.execute(f"SET ROLE {OWNER}")
    conn.execute(rollback_text, prepare=False)
    conn.execute("RESET ROLE")

    restored = {
        sig: function_meta(sig)
        for sig in baseline
    }
    check(
        "operator rollback SQL restores captured selector source logic (whitespace-normalized)",
        all(
            re.sub(r"\s+", " ", restored[sig]["source"]).strip()
            == re.sub(r"\s+", " ", baseline[sig]["source"]).strip()
            for sig in baseline
        ),
        {
            k: {
                "source_equal_after_whitespace_normalization":
                    re.sub(r"\s+", " ", restored[k]["source"]).strip()
                    == re.sub(r"\s+", " ", baseline[k]["source"]).strip(),
                "baseline_source_md5": hashlib.md5(baseline[k]["source"].encode("utf-8")).hexdigest(),
                "restored_source_md5": hashlib.md5(restored[k]["source"].encode("utf-8")).hexdigest(),
                "baseline_source_head": baseline[k]["source"][:160],
                "restored_source_head": restored[k]["source"][:160],
            }
            for k in baseline
        },
    )
    check(
        "operator rollback SQL restores selector owners, ACLs and SECURITY mode",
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
    rollback_state = conn.execute(
        """
        SELECT
            pg_catalog.to_regclass('sjm_ops.c360_route_assignment_events_v1') IS NOT NULL AS table_kept,
            pg_catalog.to_regprocedure('sjm_ops.c360_america_relay_assignment_event_v1()') IS NULL AS helper_removed,
            pg_catalog.to_regprocedure('sjm_ops.c360_route_assignment_event_guard_v1()') IS NOT NULL AS guard_kept,
            c.relrowsecurity AS rls_enabled,
            (SELECT count(*) FROM sjm_ops.c360_route_assignment_events_v1) AS event_count,
            (SELECT state FROM sjm_ops.c360_route_assignment_events_v1 ORDER BY recorded_at DESC, assignment_event_id DESC LIMIT 1) AS latest_state,
            EXISTS (
                SELECT 1 FROM pg_catalog.pg_trigger t
                WHERE t.tgrelid = c.oid
                  AND t.tgname = 'c360_route_assignment_events_guard_v1'
                  AND t.tgenabled IN ('O','A')
            ) AS append_only_trigger_enabled
        FROM pg_catalog.pg_class c
        WHERE c.oid='sjm_ops.c360_route_assignment_events_v1'::regclass
        """
    ).fetchone()
    check(
        "rollback preserves append-only event history and appends a final PAUSED event",
        rollback_state["table_kept"] and rollback_state["helper_removed"]
        and rollback_state["guard_kept"] and rollback_state["rls_enabled"]
        and rollback_state["event_count"] == 3
        and rollback_state["latest_state"] == "paused"
        and rollback_state["append_only_trigger_enabled"],
        rollback_state,
    )
    check(
        "legacy selectors remain fail-closed for America after rollback",
        select_rows("sjm_ops.radar_mundial_operational_batch_v2(text)") == []
        and select_rows("sjm_ops.radar_mundial_relevo_lote_v1(text)") == [],
        "both restored selectors returned zero America rows",
    )
    check(
        "Cierre remains available after functional rollback",
        len(select_rows("sjm_ops.radar_mundial_operational_batch_v2(text)", "cierre")) == 1
        and len(select_rows("sjm_ops.radar_mundial_relevo_lote_v1(text)", "cierre")) == 1,
        "both restored selectors still return the synthetic Cierre order",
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
    "status": "live_schema_shape_postgres17_rehearsal_passed_not_deployed" if failure is None and database_dropped else "failed",
    "engine": "ephemeral PostgreSQL 17",
    "scope": "synthetic schema and synthetic NOLOGIN roles only",
    "migration_path": MIGRATION_REL,
    "migration_sha256": hashlib.sha256(MIGRATION.read_bytes()).hexdigest() if MIGRATION.exists() else None,
    "rollback_path": ROLLBACK_REL,
    "rollback_sha256": hashlib.sha256(ROLLBACK.read_bytes()).hexdigest() if ROLLBACK.exists() else None,
    "post_apply_verify_path": VERIFY_REL,
    "post_apply_verify_sha256": hashlib.sha256(VERIFY_SQL.read_bytes()).hexdigest() if VERIFY_SQL.exists() else None,
    "candidate_selector_definition_md5": candidate_selector_md5,
    "ci_test_contacted_live_service": False,
    "supabase_production_modified": False,
    "live_schema_snapshot_available": True,
    "live_runtime_role_snapshot_available": True,
    "live_snapshot_capture": {"captured_at_utc": "2026-12-10T16:13:44.320845+00:00", "server_version": "17.11", "session_user": "postgres", "current_user": "postgres", "transaction_read_only": "on", "cron_runtime_verified": True},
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
