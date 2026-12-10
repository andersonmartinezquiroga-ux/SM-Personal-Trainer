#!/usr/bin/env python3
"""Run the exact America assignment migration against an ephemeral PostgreSQL database."""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import subprocess
import sys
import traceback
from datetime import datetime, timedelta, timezone

import psycopg
from psycopg.rows import dict_row

ROOT = pathlib.Path(__file__).resolve().parents[2]
MIGRATION_REL = "sjm-control360/sql/candidates/20261210_america_relay_assignment_gate_candidate.sql"
MIGRATION = ROOT / MIGRATION_REL
REPORT = ROOT / "sjm-control360/evidence/america-postgres-validation.json"
TARGET_COMMIT = "5e19293b68381b787d56aa690542f40f71db7233"
EXPECTED_BLOB = "757eb450840a10818f52b23c0441d3a8335edd3e"
DB_NAME = "sjm_america_pg_validation"

assertions: list[dict] = []
database_created = False
database_dropped = False
failure: str | None = None
admin = None
conn = None

def check(name: str, ok: bool, detail: object = None) -> None:
    assertions.append({"name": name, "passed": bool(ok), "detail": detail})
    if not ok:
        raise AssertionError(f"{name}: {detail}")

def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

def rows(function: str, route: str) -> list[dict]:
    if function not in ("radar_mundial_operational_batch_v2", "radar_mundial_relevo_lote_v1"):
        raise ValueError("Unexpected function name")
    return conn.execute(
        f"SELECT * FROM sjm_ops.{function}(%s) ORDER BY order_id",
        (route,),
    ).fetchall()

def ids(result: list[dict]) -> list[int]:
    return [int(row["order_id"]) for row in result]

def add_assignment(state: str, assignment_ref: str) -> int:
    row = conn.execute(
        """
        INSERT INTO sjm_ops.c360_route_assignment_events_v1
            (route, state, worker, valid_from, valid_until, assignment_ref)
        VALUES
            ('america', %s, 'cierre',
             pg_catalog.clock_timestamp() - interval '2 minutes',
             pg_catalog.clock_timestamp() + interval '2 hours',
             %s)
        RETURNING assignment_event_id
        """,
        (state, assignment_ref),
    ).fetchone()
    return int(row["assignment_event_id"])

try:
    check("migration file exists", MIGRATION.is_file(), str(MIGRATION))
    migration_text = MIGRATION.read_text(encoding="utf-8")
    migration_sha256 = hashlib.sha256(migration_text.encode("utf-8")).hexdigest()

    check(
        "target commit is an ancestor of the CI checkout",
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", TARGET_COMMIT, "HEAD"],
            cwd=ROOT,
        ).returncode == 0,
        {"target_commit": TARGET_COMMIT, "ci_head": git("rev-parse", "HEAD")},
    )
    target_blob = git("rev-parse", f"{TARGET_COMMIT}:{MIGRATION_REL}")
    head_blob = git("rev-parse", f"HEAD:{MIGRATION_REL}")
    check(
        "CI migration bytes exactly match commit 5e19293",
        target_blob == EXPECTED_BLOB and head_blob == EXPECTED_BLOB and target_blob == head_blob,
        {"target_blob": target_blob, "head_blob": head_blob, "expected_blob": EXPECTED_BLOB},
    )

    admin = psycopg.connect(dbname="postgres", autocommit=True)
    admin.execute(
        "SELECT pg_catalog.pg_terminate_backend(pid) "
        "FROM pg_catalog.pg_stat_activity "
        "WHERE datname = %s AND pid <> pg_catalog.pg_backend_pid()",
        (DB_NAME,),
    )
    admin.execute(f"DROP DATABASE IF EXISTS {DB_NAME} WITH (FORCE)")
    admin.execute(f"CREATE DATABASE {DB_NAME} TEMPLATE template0")
    database_created = True

    conn = psycopg.connect(dbname=DB_NAME, autocommit=True, row_factory=dict_row)
    conn.execute("CREATE SCHEMA sjm_ops")

    # Minimal, synthetic dependency schema. No Supabase objects or credentials.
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

    # The old key is present only in a historical synthetic note; the latest
    # general note is ordinary progress without that key.
    conn.execute(
        "INSERT INTO sjm_ops.control_continuity_checkpoints_v1(revision, summary) "
        "VALUES (%s, %s::jsonb)",
        (497, json.dumps({"america_exclusive_assignment_v1": {"state": "active", "worker": "cierre"}})),
    )
    conn.execute(
        "INSERT INTO sjm_ops.control_continuity_checkpoints_v1(revision, summary) "
        "VALUES (%s, %s::jsonb)",
        (519, json.dumps({"progress": "synthetic routine note; no route assignment key"})),
    )

    now = datetime.now(timezone.utc)
    america = [
        (1001, 1), (1002, 2), (1003, 7),
        (1004, 9), (1005, 11), (1006, 14),
    ]
    other = [
        (2001, 1, "cierre"),
        (2002, 2, "cierre"),
        (3001, 3, "europa_mena"),
        (4001, 5, "asia_africa"),
    ]
    for index, (order_id, radar_id) in enumerate(america, start=1):
        conn.execute(
            """
            INSERT INTO sjm_ops.c360_mando18_routing_v1
                (order_id, radar_id, mission, tarea, route, last_evidence_at, route_priority)
            VALUES (%s, %s, %s, 'pendientes', 'america', %s, %s)
            """,
            (order_id, radar_id, f"Synthetic America order {index}", now - timedelta(minutes=index), index),
        )
        conn.execute(
            "INSERT INTO sjm_ops.mando18_disponibles(id, radar) VALUES (%s, %s)",
            (order_id, radar_id),
        )
        conn.execute(
            "INSERT INTO sjm_ops.mando18_avances(orden, fecha, referencia, detalle) "
            "VALUES (%s, %s, %s, %s)",
            (order_id, now - timedelta(minutes=index), f"SYNTH-{order_id}", "synthetic progress only"),
        )
    for index, (order_id, radar_id, route) in enumerate(other, start=1):
        conn.execute(
            """
            INSERT INTO sjm_ops.c360_mando18_routing_v1
                (order_id, radar_id, mission, tarea, route, last_evidence_at, route_priority)
            VALUES (%s, %s, %s, 'pendientes', %s, %s, %s)
            """,
            (order_id, radar_id, f"Synthetic {route} order {index}", route, now - timedelta(minutes=index), index),
        )
        conn.execute(
            "INSERT INTO sjm_ops.mando18_disponibles(id, radar) VALUES (%s, %s)",
            (order_id, radar_id),
        )
        conn.execute(
            "INSERT INTO sjm_ops.mando18_avances(orden, fecha, referencia, detalle) "
            "VALUES (%s, %s, %s, %s)",
            (order_id, now - timedelta(minutes=index), f"SYNTH-{order_id}", "synthetic progress only"),
        )

    # Execute the exact committed migration text, unchanged, on PostgreSQL 16.
    conn.execute(migration_text, prepare=False)
    version = conn.execute("SHOW server_version").fetchone()["server_version"]
    check("server is real PostgreSQL 16+", int(version.split(".")[0]) >= 16, version)

    table_count = conn.execute(
        "SELECT count(*) AS n FROM sjm_ops.c360_route_assignment_events_v1"
    ).fetchone()["n"]
    check("migration alone creates no active assignment event", table_count == 0, table_count)
    check(
        "migration alone keeps both America selectors empty",
        rows("radar_mundial_operational_batch_v2", "america") == []
        and rows("radar_mundial_relevo_lote_v1", "america") == [],
        {"operational": 0, "relay": 0},
    )

    # Establish unchanged non-America baselines before any assignment events.
    cierre_operational_before = rows("radar_mundial_operational_batch_v2", "cierre")
    cierre_relay_before = rows("radar_mundial_relevo_lote_v1", "cierre")
    europe_operational_before = rows("radar_mundial_operational_batch_v2", "europa_mena")
    check("Cierre baseline returns its two synthetic orders", len(cierre_operational_before) == 2, ids(cierre_operational_before))
    check("Cierre relay baseline returns its two synthetic orders", len(cierre_relay_before) == 2, ids(cierre_relay_before))
    check("Europe/MENA baseline returns its synthetic order", len(europe_operational_before) == 1, ids(europe_operational_before))
    check(
        "revision column is checkpoint revision before assignment",
        {r["revision"] for r in cierre_relay_before} == {519},
        [r["revision"] for r in cierre_relay_before],
    )

    expected_america_ids = [1001, 1002, 1003, 1004, 1005, 1006]
    active_event_id = add_assignment("active", "SYNTHETIC-AUTH-001")
    america_operational = rows("radar_mundial_operational_batch_v2", "america")
    america_relay = rows("radar_mundial_relevo_lote_v1", "america")
    check("six America synthetic orders selected by operational function", ids(america_operational) == expected_america_ids, ids(america_operational))
    check("six America synthetic orders selected by relay function", ids(america_relay) == expected_america_ids, ids(america_relay))
    check(
        "America revision column remains checkpoint revision, not assignment event ID",
        {r["revision"] for r in america_relay} == {519}
        and all(r["revision"] != active_event_id for r in america_relay),
        {"revision_values": [r["revision"] for r in america_relay], "assignment_event_id": active_event_id},
    )

    # A later progress note without the assignment key must not replace the
    # independent, explicit assignment event.
    conn.execute(
        "INSERT INTO sjm_ops.control_continuity_checkpoints_v1(revision, summary) "
        "VALUES (%s, %s::jsonb)",
        (520, json.dumps({"progress": "new synthetic progress note; no assignment key"})),
    )
    after_note_operational = rows("radar_mundial_operational_batch_v2", "america")
    after_note_relay = rows("radar_mundial_relevo_lote_v1", "america")
    check("progress note without assignment key preserves six America orders", ids(after_note_operational) == expected_america_ids and ids(after_note_relay) == expected_america_ids, {"operational": ids(after_note_operational), "relay": ids(after_note_relay)})
    check(
        "revision advances with the general checkpoint and keeps its meaning",
        {r["revision"] for r in after_note_relay} == {520}
        and all(r["revision"] != active_event_id for r in after_note_relay),
        {"revision_values": [r["revision"] for r in after_note_relay], "assignment_event_id": active_event_id},
    )

    # Compare non-America function outputs across America assignment transitions.
    cierre_operational_baseline = rows("radar_mundial_operational_batch_v2", "cierre")
    cierre_relay_baseline = rows("radar_mundial_relevo_lote_v1", "cierre")
    europe_operational_baseline = rows("radar_mundial_operational_batch_v2", "europa_mena")

    pause_id = add_assignment("paused", "SYNTHETIC-PAUSE-002")
    check(
        "later pause immediately yields zero America work in both selectors",
        rows("radar_mundial_operational_batch_v2", "america") == []
        and rows("radar_mundial_relevo_lote_v1", "america") == [],
        {"pause_event_id": pause_id},
    )

    # Reactivation exists only as a synthetic fixture event to prove that a
    # subsequent revocation wins; nothing is written to any live environment.
    active_again_id = add_assignment("active", "SYNTHETIC-AUTH-003")
    check(
        "explicit later synthetic active event restores only test-fixture selection",
        ids(rows("radar_mundial_operational_batch_v2", "america")) == expected_america_ids
        and ids(rows("radar_mundial_relevo_lote_v1", "america")) == expected_america_ids,
        {"synthetic_event_id": active_again_id},
    )
    revoke_id = add_assignment("revoked", "SYNTHETIC-REVOKE-004")
    check(
        "later revocation immediately yields zero America work in both selectors",
        rows("radar_mundial_operational_batch_v2", "america") == []
        and rows("radar_mundial_relevo_lote_v1", "america") == [],
        {"revocation_event_id": revoke_id},
    )

    check(
        "Cierre selectors unchanged by America active/pause/revocation events",
        rows("radar_mundial_operational_batch_v2", "cierre") == cierre_operational_baseline
        and rows("radar_mundial_relevo_lote_v1", "cierre") == cierre_relay_baseline,
        {"operational_ids": ids(rows("radar_mundial_operational_batch_v2", "cierre")),
         "relay_ids": ids(rows("radar_mundial_relevo_lote_v1", "cierre"))},
    )
    check(
        "Europe/MENA operational selector unchanged by America events",
        rows("radar_mundial_operational_batch_v2", "europa_mena") == europe_operational_baseline,
        ids(rows("radar_mundial_operational_batch_v2", "europa_mena")),
    )
    check(
        "relay selector retains existing zero-row behavior for non-Cierre routes",
        rows("radar_mundial_relevo_lote_v1", "europa_mena") == []
        and rows("radar_mundial_relevo_lote_v1", "asia_africa") == [],
        "both returned zero rows",
    )

    # Explicitly prove that the table cannot be rewritten in place.
    append_only_blocked = False
    try:
        conn.execute(
            "UPDATE sjm_ops.c360_route_assignment_events_v1 "
            "SET state = 'active' WHERE assignment_event_id = %s",
            (revoke_id,),
        )
    except psycopg.Error:
        append_only_blocked = True
    check("assignment events reject in-place UPDATE", append_only_blocked, "trigger rejected UPDATE")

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
                (DB_NAME,),
            )
            admin.execute(f"DROP DATABASE IF EXISTS {DB_NAME} WITH (FORCE)")
            database_dropped = True
        except Exception as cleanup_exc:
            failure = failure or f"CleanupError: {type(cleanup_exc).__name__}: {cleanup_exc}"
            traceback.print_exc()
        finally:
            admin.close()

REPORT.parent.mkdir(parents=True, exist_ok=True)
report_data = {
    "status": "passed" if failure is None and database_dropped else "failed",
    "engine": "PostgreSQL 16 service container",
    "target_commit": TARGET_COMMIT,
    "ci_head_commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, capture_output=True).stdout.strip(),
    "migration_path": MIGRATION_REL,
    "migration_git_blob": EXPECTED_BLOB,
    "migration_sha256": hashlib.sha256(MIGRATION.read_bytes()).hexdigest() if MIGRATION.exists() else None,
    "database_name": DB_NAME,
    "database_created": database_created,
    "database_dropped_after_test": database_dropped,
    "production_supabase_connection": False,
    "checkpoint_table_written": False,
    "q_priority_changed": False,
    "assertion_count": len(assertions),
    "assertions": assertions,
    "failure": failure,
    "generated_at_utc": datetime.now(timezone.utc).isoformat(),
}
REPORT.write_text(json.dumps(report_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report_data, ensure_ascii=False, indent=2))
if failure is not None or not database_dropped:
    sys.exit(1)
