"""Local-only SQLite fixture tests for the America relay assignment gate.

These tests execute the selector predicates against synthetic tables in memory.
They never connect to Supabase or GitHub. Static checks bind the fixture logic
back to the candidate PostgreSQL migration so the two selector functions use
one dedicated assignment helper and do not read checkpoint JSON as config.
"""
from __future__ import annotations

import pathlib
import sqlite3
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
MIGRATION = ROOT / "sjm-control360/sql/candidates/20261210_america_relay_assignment_gate_candidate.sql"

# SQLite-compatible form of the same latest-event-first predicate used by the
# PostgreSQL helper. Validation occurs AFTER selecting the newest event.
ASSIGNMENT_CTES = """
WITH latest_assignment AS MATERIALIZED (
    SELECT assignment_event_id, state, worker, valid_from, valid_until, assignment_ref
    FROM route_assignment_events
    WHERE route = 'america'
    ORDER BY recorded_at DESC, assignment_event_id DESC
    LIMIT 1
), america_gate AS MATERIALIZED (
    SELECT assignment_event_id
    FROM latest_assignment a
    WHERE a.state = 'active'
      AND a.worker = 'cierre'
      AND a.assignment_ref IS NOT NULL
      AND trim(a.assignment_ref) <> ''
      AND a.valid_from <= :now
      AND a.valid_until > :now
      AND a.valid_until > a.valid_from
)
"""

OPERATIONAL_SELECTOR = ASSIGNMENT_CTES + """
SELECT order_id, radar_id, route
FROM routing_orders
WHERE route = :route
  AND CASE
        WHEN :route = 'america' THEN EXISTS (SELECT 1 FROM america_gate)
        WHEN :route IN ('cierre', 'europa_mena', 'asia_africa')
             THEN EXISTS (SELECT 1 FROM checkpoint_notes)
        ELSE 0
      END
ORDER BY route_priority, order_id
LIMIT 6
"""

RELAY_SELECTOR = ASSIGNMENT_CTES + """
, latest_checkpoint AS MATERIALIZED (
    SELECT revision FROM checkpoint_notes ORDER BY revision DESC LIMIT 1
)
SELECT order_id, radar_id, route,
       CASE WHEN :route = 'america'
            THEN (SELECT assignment_event_id FROM america_gate)
            ELSE (SELECT revision FROM latest_checkpoint)
       END AS revision
FROM routing_orders
WHERE route = :route
  AND CASE
        WHEN :route = 'cierre' THEN EXISTS (SELECT 1 FROM latest_checkpoint)
        WHEN :route = 'america' THEN EXISTS (SELECT 1 FROM america_gate)
        ELSE 0
      END
ORDER BY route_priority, order_id
LIMIT 6
"""


class AmericaRelayAssignmentGateTests(unittest.TestCase):
    NOW = "2026-12-10T08:15:00Z"
    FUTURE = "2026-12-11T00:00:00Z"
    PAST = "2026-12-09T00:00:00Z"
    EXPIRY = "2026-12-11T08:15:00Z"

    def setUp(self) -> None:
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(
            """
            CREATE TABLE route_assignment_events (
                assignment_event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                route TEXT,
                state TEXT,
                worker TEXT,
                valid_from TEXT,
                valid_until TEXT,
                assignment_ref TEXT,
                recorded_at TEXT
            );
            CREATE TABLE checkpoint_notes (
                revision INTEGER PRIMARY KEY,
                summary TEXT
            );
            CREATE TABLE routing_orders (
                order_id INTEGER PRIMARY KEY,
                radar_id INTEGER NOT NULL,
                route TEXT NOT NULL,
                route_priority INTEGER NOT NULL
            );
            INSERT INTO checkpoint_notes(revision, summary)
            VALUES (519, '{"progress":"routine note without route assignment"}');
            INSERT INTO routing_orders VALUES
                (1001, 14, 'america', 1),
                (1002, 7,  'america', 2),
                (1003, 11, 'america', 3),
                (1004, 9,  'america', 4),
                (1005, 1,  'america', 5),
                (1006, 2,  'america', 6),
                (2001, 2,  'cierre', 1),
                (2002, 4,  'cierre', 2),
                (3001, 3,  'europa_mena', 1),
                (3002, 4,  'europa_mena', 2),
                (4001, 5,  'asia_africa', 1),
                (4002, 6,  'asia_africa', 2);
            """
        )

    def tearDown(self) -> None:
        self.db.close()

    def add_event(
        self,
        *,
        state: str = "active",
        worker: str = "cierre",
        valid_from: str = PAST,
        valid_until: str = EXPIRY,
        assignment_ref: str = "AUTH-TEST-001",
        recorded_at: str | None = None,
    ) -> int:
        if recorded_at is None:
            recorded_at = f"2026-12-10T08:15:{self.db.execute('SELECT count(*) FROM route_assignment_events').fetchone()[0]:02d}Z"
        cur = self.db.execute(
            """INSERT INTO route_assignment_events
               (route,state,worker,valid_from,valid_until,assignment_ref,recorded_at)
               VALUES ('america',?,?,?,?,?,?)""",
            (state, worker, valid_from, valid_until, assignment_ref, recorded_at),
        )
        return int(cur.lastrowid)

    def select(self, sql: str, route: str) -> list[sqlite3.Row]:
        return list(self.db.execute(sql, {"route": route, "now": self.NOW}).fetchall())

    def assert_both_empty(self) -> None:
        self.assertEqual(self.select(OPERATIONAL_SELECTOR, "america"), [])
        self.assertEqual(self.select(RELAY_SELECTOR, "america"), [])

    def test_six_synthetic_orders_only_with_current_assignment_to_cierre(self) -> None:
        self.assert_both_empty()
        event_id = self.add_event()
        operational = self.select(OPERATIONAL_SELECTOR, "america")
        relay = self.select(RELAY_SELECTOR, "america")
        expected_ids = [1001, 1002, 1003, 1004, 1005, 1006]
        self.assertEqual([r["order_id"] for r in operational], expected_ids)
        self.assertEqual([r["order_id"] for r in relay], expected_ids)
        self.assertEqual([r["revision"] for r in relay], [event_id] * 6)

    def test_progress_note_without_assignment_key_does_not_replace_explicit_assignment(self) -> None:
        self.add_event()
        self.db.execute(
            "INSERT INTO checkpoint_notes(revision,summary) VALUES (?,?)",
            (520, '{"progress":"new note","other":"no assignment key"}'),
        )
        self.assertEqual(len(self.select(OPERATIONAL_SELECTOR, "america")), 6)
        self.assertEqual(len(self.select(RELAY_SELECTOR, "america")), 6)

    def test_historical_checkpoint_key_does_not_grant_when_dedicated_config_is_absent(self) -> None:
        self.db.execute(
            "INSERT INTO checkpoint_notes(revision,summary) VALUES (?,?)",
            (520, '{"america_exclusive_assignment_v1":{"state":"active","worker":"cierre"}}'),
        )
        self.assert_both_empty()

    def test_active_assignment_does_not_require_any_checkpoint_row(self) -> None:
        self.db.execute("DELETE FROM checkpoint_notes")
        self.add_event()
        self.assertEqual(len(self.select(OPERATIONAL_SELECTOR, "america")), 6)
        self.assertEqual(len(self.select(RELAY_SELECTOR, "america")), 6)

    def test_later_pause_overrides_active_assignment(self) -> None:
        self.add_event()
        self.add_event(state="paused", assignment_ref="AUTH-PAUSE-002")
        self.assert_both_empty()

    def test_later_revocation_overrides_active_assignment(self) -> None:
        self.add_event()
        self.add_event(state="revoked", assignment_ref="AUTH-REVOKE-002")
        self.assert_both_empty()

    def test_missing_invalid_or_expired_latest_configuration_fails_closed(self) -> None:
        invalid_events = [
            {"worker": "radar_01"},
            {"state": "ACTIVE"},
            {"assignment_ref": "   "},
            {"valid_from": self.FUTURE},
            {"valid_from": self.EXPIRY, "valid_until": self.PAST},
            {"valid_until": self.PAST},
        ]
        for invalid in invalid_events:
            with self.subTest(invalid=invalid):
                self.db.execute("DELETE FROM route_assignment_events")
                values = {
                    "state": "active",
                    "worker": "cierre",
                    "valid_from": self.PAST,
                    "valid_until": self.EXPIRY,
                    "assignment_ref": "AUTH-TEST-001",
                }
                values.update(invalid)
                self.add_event(**values)
                self.assert_both_empty()

    def test_newest_invalid_event_does_not_fall_back_to_older_active(self) -> None:
        self.add_event()
        self.add_event(state="paused", valid_until=self.PAST, assignment_ref="expired-pause")
        self.assert_both_empty()

    def test_non_america_routes_are_unchanged_with_or_without_america_config(self) -> None:
        routes = ("cierre", "europa_mena", "asia_africa")
        baseline = {
            route: [tuple(r) for r in self.select(OPERATIONAL_SELECTOR, route)]
            for route in routes
        }
        closure_relay_baseline = [tuple(r) for r in self.select(RELAY_SELECTOR, "cierre")]
        self.add_event()
        for route in routes:
            self.assertEqual(
                [tuple(r) for r in self.select(OPERATIONAL_SELECTOR, route)],
                baseline[route],
            )
        self.assertEqual(
            [tuple(r) for r in self.select(RELAY_SELECTOR, "cierre")],
            closure_relay_baseline,
        )
        self.assertEqual(self.select(RELAY_SELECTOR, "europa_mena"), [])
        self.assertEqual(self.select(RELAY_SELECTOR, "asia_africa"), [])

    def test_static_migration_guards_and_two_function_wiring(self) -> None:
        sql = MIGRATION.read_text(encoding="utf-8")
        helper_start = sql.index("CREATE OR REPLACE FUNCTION sjm_ops.c360_america_relay_assignment_event_v1()")
        helper_end = sql.index("$function$;", helper_start) + len("$function$;")
        helper = sql[helper_start:helper_end]
        self.assertNotIn("control_continuity_checkpoints_v1", helper)
        self.assertNotIn("america_exclusive_assignment_v1", helper)
        self.assertIn("ORDER BY recorded_at DESC, assignment_event_id DESC", helper)
        self.assertIn("a.state = 'active'", helper)
        self.assertIn("a.worker = 'cierre'", helper)
        self.assertIn("a.valid_until > pg_catalog.statement_timestamp()", helper)
        self.assertEqual(sql.count("sjm_ops.c360_america_relay_assignment_event_v1()"), 3)
        self.assertIn("CREATE OR REPLACE FUNCTION sjm_ops.radar_mundial_operational_batch_v2(p_route text)", sql)
        self.assertIn("CREATE OR REPLACE FUNCTION sjm_ops.radar_mundial_relevo_lote_v1(p_route text)", sql)
        self.assertNotIn("q.priority", sql)
        self.assertNotIn("priority_order", sql)
        self.assertNotIn("INSERT INTO sjm_ops.c360_route_assignment_events_v1", sql)
        self.assertNotIn("GRANT ", sql.upper())
        self.assertNotIn("REVOKE ", sql.upper())


if __name__ == "__main__":
    unittest.main(verbosity=2)
