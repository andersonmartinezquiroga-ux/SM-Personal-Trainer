"""Execute the read-only compatibility preflight as a restricted role on disposable CI PostgreSQL."""
import os
import unittest
from pathlib import Path

import psycopg

DSN = os.environ.get("TEST_DATABASE_URL")
SCRIPT = Path(__file__).parent / "sql" / "official_receipt_writer_compatibility_preflight.sql"

EXPECTED_COLUMNS = (
    ("sjm_ops", "cases", "case_key", "text"),
    ("sjm_ops", "cases", "source_url", "text"),
    ("sjm_ops", "cases", "status", "text"),
    ("sjm_ops", "application_submission_claims_v1", "claim_id", "uuid"),
    ("sjm_ops", "application_submission_claims_v1", "case_key", "text"),
    ("sjm_ops", "application_submission_claims_v1", "application_url", "text"),
    ("sjm_ops", "application_submission_claims_v1", "claimed_at", "timestamp with time zone"),
    ("sjm_ops", "application_submission_claims_v1", "state", "text"),
    ("sjm_ops", "official_application_receipts_v1", "application_url", "text"),
    ("sjm_ops", "official_application_receipts_v1", "case_key", "text"),
    ("sjm_ops", "official_application_receipts_v1", "role_label", "text"),
    ("sjm_ops", "official_application_receipts_v1", "receipt_origin", "text"),
    ("sjm_ops", "official_application_receipts_v1", "gmail_message_id", "text"),
    ("sjm_ops", "official_application_receipts_v1", "employer_reference", "text"),
    ("sjm_ops", "official_application_receipts_v1", "received_at", "timestamp with time zone"),
    ("sjm_ops", "official_application_receipts_v1", "recorded_at", "timestamp with time zone"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "claim_id", "uuid"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "case_key", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "application_url", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "role_label", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "receipt_origin", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "employer_reference", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "employer_reference_line", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "attempt_started_at", "timestamp with time zone"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "received_at", "timestamp with time zone"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "portal_response_url", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "portal_response_method", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "portal_page_url", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "portal_page_origin", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "portal_http_status", "integer"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "outgoing_post_count", "integer"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "receipt_marker", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "confirmation_text", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "receipt_evidence_sha256", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "payload_sha256", "text"),
    ("sjm_ops", "official_application_receipt_evidence_v1", "recorded_at", "timestamp with time zone"),
    ("vault", "decrypted_secrets", "name", "text"),
    ("vault", "decrypted_secrets", "decrypted_secret", "text"),
)

REQUIRED_INDEXES = {
    "application_submission_claims_v1_receipt_identity_uq",
    "official_application_receipts_v1_case_url_uq",
    "official_application_receipts_v1_site_reference_uq",
    "official_application_receipt_evidence_v1_pkey",
    "official_application_receipt_evidence_case_url_uq",
}

REQUIRED_CONSTRAINTS = {
    "official_application_receipt_evidence_claim_fk",
    "official_application_receipt_evidence_receipt_fk",
    "official_application_receipt_reference_line_ck",
}

REQUIRED_TRIGGERS = {
    "official_site_receipt_immutable_v1",
    "official_receipt_evidence_immutable_v1",
}


class CompatibilityPreflightTests(unittest.TestCase):
    def test_preflight_is_read_only_and_reports_presence_boolean_only(self):
        self.assertTrue(DSN, "TEST_DATABASE_URL is required; no fallback")
        notices = []
        privileged_notices = []
        with psycopg.connect(DSN, autocommit=True) as conn:
            # The fixture owner creates a deliberately limited metadata reader.
            conn.execute("""
              DO $role$
              BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles
                               WHERE rolname='sjm_preflight_reader') THEN
                  CREATE ROLE sjm_preflight_reader NOLOGIN;
                END IF;
              END
              $role$;
            """)
            conn.execute("""
              -- Metadata-only role: schema visibility, no table-row access.
              GRANT USAGE ON SCHEMA sjm_ops, vault, public TO sjm_preflight_reader;
            """)

            before = conn.execute("""
                SELECT
                  (SELECT count(*) FROM sjm_ops.cases),
                  (SELECT count(*) FROM sjm_ops.application_submission_claims_v1),
                  (SELECT count(*) FROM sjm_ops.official_application_receipts_v1),
                  (SELECT count(*) FROM sjm_ops.official_application_receipt_evidence_v1)
            """).fetchone()

            conn.add_notice_handler(lambda diag: notices.append(diag.message_primary.lower()))
            script = SCRIPT.read_text(encoding="utf-8")
            self.assertTrue(script.lstrip().startswith("-- READ-ONLY"))
            self.assertIn("BEGIN READ ONLY;", script)
            conn.execute("SET ROLE sjm_preflight_reader")
            conn.execute("SET default_transaction_read_only = on")
            conn.execute(script)

            self.assertEqual(conn.execute("SELECT current_user").fetchone()[0],
                             "sjm_preflight_reader")
            self.assertEqual(conn.execute("SHOW transaction_read_only").fetchone()[0],
                             "on")
            self.assertTrue(
                any("expected_writer_secret_present=unknown" in notice
                    for notice in notices),
                "metadata-only reader must not read the Vault secret: "
                + repr(notices),
            )
            self.assertTrue(
                any("duplicate_index_preconditions=unknown" in notice
                    for notice in notices),
                "RLS-restricted role must report duplicate counts as UNKNOWN: "
                + repr(notices),
            )

            # Assert the complete column/type contract, not merely SQL execution.
            values_sql = ",".join(["(%s,%s,%s,%s)"] * len(EXPECTED_COLUMNS))
            params = [value for row in EXPECTED_COLUMNS for value in row]
            actual = conn.execute(f"""
                WITH expected(schema_name, relation_name, column_name, expected_type) AS (
                  VALUES {values_sql}
                )
                SELECT e.schema_name, e.relation_name, e.column_name,
                       e.expected_type, format_type(a.atttypid, a.atttypmod),
                       a.attnum IS NOT NULL
                FROM expected e
                LEFT JOIN pg_catalog.pg_namespace n ON n.nspname=e.schema_name
                LEFT JOIN pg_catalog.pg_class c
                  ON c.relnamespace=n.oid AND c.relname=e.relation_name
                LEFT JOIN pg_catalog.pg_attribute a
                  ON a.attrelid=c.oid AND a.attname=e.column_name
                 AND a.attnum>0 AND NOT a.attisdropped
                ORDER BY e.schema_name,e.relation_name,e.column_name
            """, params).fetchall()
            mismatches = [
                row for row in actual
                if not row[5] or row[3] != row[4]
            ]
            self.assertEqual(mismatches, [])

            summary_contract = conn.execute("""
                SELECT tbl.relname, a.attname, a.attnotnull, d.oid IS NOT NULL
                FROM pg_catalog.pg_class tbl
                JOIN pg_catalog.pg_namespace ns ON ns.oid=tbl.relnamespace
                JOIN pg_catalog.pg_attribute a ON a.attrelid=tbl.oid
                LEFT JOIN pg_catalog.pg_attrdef d
                  ON d.adrelid=a.attrelid AND d.adnum=a.attnum
                WHERE ns.nspname='sjm_ops'
                  AND tbl.relname IN (
                    'official_application_receipts_v1',
                    'official_application_receipt_evidence_v1'
                  )
                  AND a.attnum>0 AND NOT a.attisdropped
                  AND (
                    (tbl.relname='official_application_receipts_v1'
                      AND a.attname IN ('gmail_message_id','recorded_at'))
                    OR
                    (tbl.relname='official_application_receipt_evidence_v1'
                      AND a.attname='recorded_at')
                  )
            """).fetchall()
            summary_by_name = {
                (row[0], row[1]): (row[2], row[3]) for row in summary_contract
            }
            self.assertEqual(summary_by_name, {
                ("official_application_receipts_v1", "gmail_message_id"): (False, False),
                ("official_application_receipts_v1", "recorded_at"): (True, True),
                ("official_application_receipt_evidence_v1", "recorded_at"): (True, True),
            }, "site receipt requires nullable Gmail ID and automatic timestamps on both tables")
            claim_timestamp = conn.execute("""
                SELECT attnotnull
                FROM pg_catalog.pg_attribute
                WHERE attrelid='sjm_ops.application_submission_claims_v1'::regclass
                  AND attname='claimed_at' AND attnum>0 AND NOT attisdropped
            """).fetchone()
            self.assertEqual(claim_timestamp, (True,),
                             "claim timestamp must be NOT NULL for reservation ordering")

            index_rows = conn.execute("""
                SELECT idx.relname, i.indisunique, i.indisvalid,
                       i.indpred IS NOT NULL,
                       pg_catalog.pg_get_indexdef(idx.oid)
                FROM pg_catalog.pg_index i
                JOIN pg_catalog.pg_class idx ON idx.oid=i.indexrelid
                JOIN pg_catalog.pg_class tbl ON tbl.oid=i.indrelid
                JOIN pg_catalog.pg_namespace ns ON ns.oid=tbl.relnamespace
                WHERE ns.nspname='sjm_ops'
            """).fetchall()
            index_by_name = {row[0]: row[1:] for row in index_rows}
            self.assertTrue(REQUIRED_INDEXES.issubset(index_by_name),
                            "required indexes missing: " + repr(REQUIRED_INDEXES - set(index_by_name)))
            self.assertTrue(all(index_by_name[name][0] and index_by_name[name][1]
                                for name in REQUIRED_INDEXES),
                            "all required indexes must be unique and valid")
            expected_index_columns = {
                "application_submission_claims_v1_receipt_identity_uq":
                    ("claim_id", "case_key", "application_url"),
                "official_application_receipts_v1_case_url_uq":
                    ("case_key", "application_url"),
                "official_application_receipts_v1_site_reference_uq":
                    ("employer_reference",),
                "official_application_receipt_evidence_v1_pkey":
                    ("claim_id",),
                "official_application_receipt_evidence_case_url_uq":
                    ("case_key", "application_url"),
            }
            for index_name, columns in expected_index_columns.items():
                definition = index_by_name[index_name][3].lower()
                for column in columns:
                    self.assertIn(column, definition,
                                  index_name + " has an unexpected key definition")

            site_ref_index = index_by_name["official_application_receipts_v1_site_reference_uq"]
            self.assertTrue(site_ref_index[2], "site reference index must be partial")
            self.assertIn("receipt_origin", site_ref_index[3])
            self.assertIn("site_confirmation", site_ref_index[3])
            self.assertIn("employer_reference", site_ref_index[3])
            self.assertIn("is not null", site_ref_index[3].lower())

            constraint_rows = conn.execute("""
                SELECT conname, convalidated FROM pg_catalog.pg_constraint con
                JOIN pg_catalog.pg_class tbl ON tbl.oid=con.conrelid
                JOIN pg_catalog.pg_namespace ns ON ns.oid=tbl.relnamespace
                WHERE ns.nspname='sjm_ops'
                  AND tbl.relname='official_application_receipt_evidence_v1'
            """).fetchall()
            constraints = {row[0]: row[1] for row in constraint_rows}
            self.assertTrue(REQUIRED_CONSTRAINTS.issubset(constraints),
                            "required constraints missing: " + repr(REQUIRED_CONSTRAINTS - set(constraints)))
            self.assertTrue(all(constraints[name] for name in REQUIRED_CONSTRAINTS),
                            "all required constraints must be validated")

            trigger_rows = conn.execute("""
                SELECT tgname, tgenabled FROM pg_catalog.pg_trigger
                WHERE NOT tgisinternal AND tgname = ANY(%s)
            """, (list(REQUIRED_TRIGGERS),)).fetchall()
            triggers = {row[0]: row[1] for row in trigger_rows}
            self.assertEqual(set(triggers), REQUIRED_TRIGGERS)
            self.assertTrue(all(state == "O" for state in triggers.values()),
                            "both append-only triggers must be enabled")

            rls = {
                row[0]: row[1] for row in conn.execute("""
                    SELECT relname, relrowsecurity
                    FROM pg_catalog.pg_class c
                    JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
                    WHERE n.nspname='sjm_ops'
                      AND relname = ANY(%s)
                """, ([
                    "application_submission_claims_v1",
                    "official_application_receipts_v1",
                    "official_application_receipt_evidence_v1",
                ],)).fetchall()
            }
            self.assertEqual(set(rls), {
                "application_submission_claims_v1",
                "official_application_receipts_v1",
                "official_application_receipt_evidence_v1",
            })
            self.assertTrue(all(rls.values()), "RLS must remain enabled on all receipt tables")

            function = conn.execute("""
                SELECT prosecdef, proconfig
                FROM pg_catalog.pg_proc p
                JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
                WHERE n.nspname='public'
                  AND p.proname='sjm_c360_official_receipt_writer_v1'
                  AND pg_catalog.pg_get_function_identity_arguments(p.oid)='p_secret text, p_payload jsonb'
            """).fetchone()
            self.assertIsNotNone(function, "writer function missing")
            self.assertTrue(function[0], "writer must remain SECURITY DEFINER")
            self.assertTrue(
                any(setting.replace(" ", "") == 'search_path=""'
                    for setting in (function[1] or [])),
                "writer search_path must remain empty",
            )

            owner_capabilities = conn.execute("""
                SELECT r.rolsuper, r.rolbypassrls,
                       pg_catalog.has_schema_privilege(p.proowner, 'sjm_ops', 'USAGE'),
                       pg_catalog.has_table_privilege(p.proowner, 'sjm_ops.cases', 'SELECT'),
                       pg_catalog.has_table_privilege(p.proowner, 'sjm_ops.application_submission_claims_v1', 'SELECT'),
                       pg_catalog.has_table_privilege(p.proowner, 'sjm_ops.application_submission_claims_v1', 'UPDATE'),
                       pg_catalog.has_table_privilege(p.proowner, 'sjm_ops.official_application_receipts_v1', 'SELECT'),
                       pg_catalog.has_table_privilege(p.proowner, 'sjm_ops.official_application_receipts_v1', 'INSERT'),
                       pg_catalog.has_table_privilege(p.proowner, 'sjm_ops.official_application_receipt_evidence_v1', 'SELECT'),
                       pg_catalog.has_table_privilege(p.proowner, 'sjm_ops.official_application_receipt_evidence_v1', 'INSERT'),
                       pg_catalog.has_table_privilege(p.proowner, 'vault.decrypted_secrets', 'SELECT')
                FROM pg_catalog.pg_proc p
                JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
                JOIN pg_catalog.pg_roles r ON r.oid=p.proowner
                WHERE n.nspname='public'
                  AND p.proname='sjm_c360_official_receipt_writer_v1'
            """).fetchone()
            self.assertIsNotNone(owner_capabilities, "writer owner capability row missing")
            self.assertTrue(owner_capabilities[0] or owner_capabilities[1],
                            "SECURITY DEFINER owner must bypass RLS")
            self.assertTrue(all(owner_capabilities[2:]),
                            "SECURITY DEFINER owner lacks a required schema/table privilege")

            required_roles = {
                row[0] for row in conn.execute("""
                    SELECT rolname FROM pg_catalog.pg_roles
                    WHERE rolname = ANY(%s)
                """, (["anon", "authenticated", "service_role"],)).fetchall()
            }
            self.assertEqual(required_roles, {"anon", "authenticated", "service_role"})

            self.assertTrue(conn.execute("""
                SELECT has_function_privilege(
                  'service_role',
                  'public.sjm_c360_official_receipt_writer_v1(text,jsonb)',
                  'EXECUTE'
                )
            """).fetchone()[0])
            for role in ("anon", "authenticated", "sjm_preflight_reader"):
                self.assertFalse(conn.execute("""
                    SELECT has_function_privilege(
                      %s,
                      'public.sjm_c360_official_receipt_writer_v1(text,jsonb)',
                      'EXECUTE'
                    )
                """, (role,)).fetchone()[0])

            for relation in (
                "sjm_ops.cases",
                "sjm_ops.application_submission_claims_v1",
                "sjm_ops.official_application_receipts_v1",
                "sjm_ops.official_application_receipt_evidence_v1",
                "vault.decrypted_secrets",
            ):
                self.assertFalse(
                    conn.execute(
                        "SELECT has_table_privilege('sjm_preflight_reader', %s, 'SELECT')",
                        (relation,),
                    ).fetchone()[0],
                    "metadata-only reader must not have SELECT on " + relation,
                )

            self.assertFalse(conn.execute("""
                SELECT has_schema_privilege('sjm_preflight_reader','sjm_ops','CREATE')
            """).fetchone()[0])
            for privilege in ("INSERT", "UPDATE", "DELETE"):
                self.assertFalse(conn.execute(
                    "SELECT has_table_privilege('sjm_preflight_reader', "
                    "'sjm_ops.official_application_receipt_evidence_v1', %s)",
                    (privilege,),
                ).fetchone()[0])

            conn.execute("RESET ROLE")
            # The superuser run can see through RLS and must report real aggregate
            # duplicate counts, still inside the session's read-only default.
            conn.add_notice_handler(
                lambda diag: privileged_notices.append(diag.message_primary.lower())
            )
            conn.execute(script)
            self.assertTrue(
                any("duplicate_claim_identity_groups=0" in notice
                    for notice in privileged_notices),
                "RLS-bypassing preflight must report claim duplicate count: "
                + repr(privileged_notices),
            )
            self.assertTrue(
                any("duplicate_receipt_case_url_groups=0" in notice
                    for notice in privileged_notices),
                "RLS-bypassing preflight must report receipt identity duplicates: "
                + repr(privileged_notices),
            )
            self.assertTrue(
                any("duplicate_site_reference_groups=0" in notice
                    for notice in privileged_notices),
                "RLS-bypassing preflight must report site-reference duplicates: "
                + repr(privileged_notices),
            )
            self.assertTrue(
                any(("expected_writer_secret_present=true" in notice
                     or "expected_writer_secret_present=t" in notice)
                    for notice in privileged_notices),
                "privileged read-only pass must report Vault presence only: "
                + repr(privileged_notices),
            )
            self.assertEqual(conn.execute("SHOW transaction_read_only").fetchone()[0],
                             "on")
            after = conn.execute("""
                SELECT
                  (SELECT count(*) FROM sjm_ops.cases),
                  (SELECT count(*) FROM sjm_ops.application_submission_claims_v1),
                  (SELECT count(*) FROM sjm_ops.official_application_receipts_v1),
                  (SELECT count(*) FROM sjm_ops.official_application_receipt_evidence_v1)
            """).fetchone()
            self.assertEqual(before, after, "preflight must not change any fixture row counts")

            # A missing required relation should be reported as UNKNOWN/MISSING,
            # not abort the read-only preflight at a ::regclass cast.
            conn.execute("RESET default_transaction_read_only")
            conn.execute("""
                ALTER TABLE sjm_ops.application_submission_claims_v1
                RENAME TO application_submission_claims_v1_missing_fixture
            """)
            missing_notices = []
            conn.add_notice_handler(
                lambda diag: missing_notices.append(diag.message_primary.lower())
            )
            conn.execute("SET default_transaction_read_only = on")
            conn.execute(script)
            self.assertTrue(
                any("duplicate_index_preconditions=unknown (required_relation_missing)" in notice
                    for notice in missing_notices),
                "missing claim table must be reported as UNKNOWN, not abort: "
                + repr(missing_notices),
            )
            conn.execute("RESET default_transaction_read_only")
            conn.execute("""
                ALTER TABLE sjm_ops.application_submission_claims_v1_missing_fixture
                RENAME TO application_submission_claims_v1
            """)


if __name__ == "__main__":
    unittest.main(verbosity=2)
