"""Non-invasive acceptance of the 5e75209 receipt store and queue handoff.

Runs only against a deliberately named, disposable loopback PostgreSQL database.
No portal, Supabase, Render, production credentials, candidates, or real submissions.
"""
from datetime import datetime, timedelta, timezone
import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from pathlib import Path
import unittest
from urllib.parse import urlparse

import psycopg

from official_receipt_store import (
    APPLICATION_URL,
    CASE_KEY,
    ROLE_LABEL,
    SUBMIT_ENDPOINT,
    capture_verified_receipt,
    persist_official_receipt,
)

DSN = os.environ.get("TEST_DATABASE_URL", "")
ALLOW_DESTRUCTIVE = os.environ.get("SJM_ACCEPTANCE_ALLOW_DESTRUCTIVE") == "YES"
parsed_dsn = urlparse(DSN) if DSN else None
if (
    not DSN
    or parsed_dsn.hostname not in ("127.0.0.1", "localhost", "::1")
    or parsed_dsn.username != "postgres"
    or parsed_dsn.path != "/sjm_acceptance"
    or not ALLOW_DESTRUCTIVE
):
    raise unittest.SkipTest(
        "requires disposable loopback postgres/sjm_acceptance and "
        "SJM_ACCEPTANCE_ALLOW_DESTRUCTIVE=YES"
    )

HERE = Path(__file__).resolve().parent
RECEIPT_MIGRATION = HERE / "sql" / "official_receipt_writer_v1.sql"
QUEUE_BRIDGE_SQL = HERE / "sql" / "sjm_control360_main_queue_to_browser_bridge_20261018.sql"
SYNTHETIC_TOKEN = "SJM-ACCEPTANCE-ONLY-NOT-A-PRODUCTION-CREDENTIAL"
NEXT_CASE_KEY = "SJM-ACCEPTANCE-NEXT-WORK-001"
NEXT_URL = "https://example.invalid/sjm-acceptance/next-work-item"
SYNTHETIC_REFERENCE = "SJM-ACCEPTANCE-REF-0001"
SYNTHETIC_CLAIM_ID = "00000000-0000-4000-8000-000000000123"


def connect():
    return psycopg.connect(DSN)


class _VisibleLocator:
    first = None

    def __init__(self):
        self.first = self

    def count(self):
        return 1

    def is_visible(self):
        return True


class _BodyLocator:
    def __init__(self, text):
        self.text = text

    def inner_text(self, timeout=3000):
        return self.text


class _SyntheticPage:
    url = APPLICATION_URL

    def __init__(self):
        self.visible_text = (
            "Application received\n"
            "Thank you for applying for " + ROLE_LABEL + ".\n"
            "Application ID: " + SYNTHETIC_REFERENCE
        )

    def get_by_text(self, text, exact=False):
        expected = (
            "Application received"
            if exact
            else "Thank you for applying for " + ROLE_LABEL + "."
        )
        if text != expected:
            raise AssertionError("unexpected synthetic receipt selector")
        return _VisibleLocator()

    def locator(self, selector):
        if selector != "body":
            raise AssertionError("only synthetic body readback is allowed")
        return _BodyLocator(self.visible_text)


class _SyntheticRequest:
    method = "POST"


class _SyntheticResponse:
    request = _SyntheticRequest()
    url = SUBMIT_ENDPOINT
    status = 201


def _create_ephemeral_schema():
    with connect() as conn:
        conn.execute("DROP SCHEMA IF EXISTS sjm_ops CASCADE")
        conn.execute("DROP SCHEMA IF EXISTS vault CASCADE")
        conn.execute("CREATE SCHEMA sjm_ops")
        conn.execute("CREATE SCHEMA vault")
        conn.execute("""
          DO $roles$
          BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname='anon')
              THEN CREATE ROLE anon NOLOGIN; END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname='authenticated')
              THEN CREATE ROLE authenticated NOLOGIN; END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname='service_role')
              THEN CREATE ROLE service_role NOLOGIN; END IF;
          END
          $roles$;

          CREATE TABLE vault.decrypted_secrets(
            name text PRIMARY KEY,
            decrypted_secret text NOT NULL
          );
          CREATE TABLE sjm_ops.cases(
            case_key text PRIMARY KEY,
            source_url text NOT NULL,
            status text NOT NULL,
            project_key text NOT NULL,
            lane text NOT NULL
          );
          CREATE TABLE sjm_ops.application_submission_claims_v1(
            case_key text PRIMARY KEY,
            application_url text NOT NULL UNIQUE,
            claim_id uuid NOT NULL UNIQUE,
            claimed_at timestamptz NOT NULL DEFAULT pg_catalog.now(),
            state text NOT NULL DEFAULT 'reserved'
              CHECK (state IN ('reserved','receipt_verified','manual_review'))
          );
          CREATE TABLE sjm_ops.official_application_receipts_v1(
            application_url text PRIMARY KEY,
            case_key text NOT NULL UNIQUE,
            role_label text NOT NULL,
            receipt_origin text NOT NULL
              CHECK (receipt_origin IN ('verified_employer_email','site_confirmation')),
            gmail_message_id text,
            employer_reference text,
            received_at timestamptz NOT NULL,
            recorded_at timestamptz NOT NULL DEFAULT pg_catalog.clock_timestamp(),
            CHECK (application_url LIKE 'https://freelancer.ypai.ai/jobs/openings/%')
          );
          ALTER TABLE sjm_ops.application_submission_claims_v1 ENABLE ROW LEVEL SECURITY;
          ALTER TABLE sjm_ops.official_application_receipts_v1 ENABLE ROW LEVEL SECURITY;

          CREATE TABLE sjm_ops.public_job_site_allowlist(
            url text PRIMARY KEY,
            enabled boolean NOT NULL DEFAULT true
          );
          CREATE TABLE sjm_ops.work_queue(
            id bigserial PRIMARY KEY,
            dedupe_key text NOT NULL UNIQUE,
            kind text NOT NULL,
            state text NOT NULL,
            source_key text NOT NULL,
            source_digest text NOT NULL,
            evidence_url text NOT NULL,
            scheduled_at timestamptz NOT NULL,
            is_test boolean NOT NULL DEFAULT false,
            max_attempts integer NOT NULL DEFAULT 1,
            attempts integer NOT NULL DEFAULT 0,
            created_at timestamptz NOT NULL DEFAULT pg_catalog.now(),
            updated_at timestamptz NOT NULL DEFAULT pg_catalog.now(),
            claimed_at timestamptz,
            completed_at timestamptz,
            last_error text
          );
          CREATE TABLE sjm_ops.browser_jobs(
            id bigserial PRIMARY KEY,
            job_key text NOT NULL UNIQUE,
            operation text NOT NULL,
            target_url text NOT NULL,
            state text NOT NULL,
            last_error text,
            completed_at timestamptz,
            response_summary jsonb
          );
        """)
        conn.execute(
            "INSERT INTO vault.decrypted_secrets(name,decrypted_secret) VALUES (%s,%s)",
            ("sjm_ypai_submit_token_20261017", SYNTHETIC_TOKEN),
        )
        conn.execute(RECEIPT_MIGRATION.read_text(encoding="utf-8"))

        # Exactly two synthetic work cases. The first has an application receipt
        # and is intentionally ineligible for the public-inspection queue.
        conn.execute("""
          INSERT INTO sjm_ops.cases(case_key,source_url,status,project_key,lane)
          VALUES (%s,%s,'application_sent','commercial','radar'),
                 (%s,%s,'identified','commercial','radar')
        """, (CASE_KEY, APPLICATION_URL, NEXT_CASE_KEY, NEXT_URL))
        conn.execute(
            "INSERT INTO sjm_ops.public_job_site_allowlist(url,enabled) VALUES (%s,true),(%s,true)",
            (APPLICATION_URL, NEXT_URL),
        )
        conn.execute("""
          INSERT INTO sjm_ops.application_submission_claims_v1
            (case_key,application_url,claim_id,claimed_at,state)
          VALUES (%s,%s,%s,%s,'reserved')
        """, (
            CASE_KEY,
            APPLICATION_URL,
            SYNTHETIC_CLAIM_ID,
            datetime.now(timezone.utc) - timedelta(minutes=3),
        ))

        # Reuse the deployed bridge function body verbatim, excluding only its
        # REVOKE/GRANT and pg_cron schedule tail. No permissions or schedules
        # are changed or created in this acceptance database.
        queue_sql = QUEUE_BRIDGE_SQL.read_text(encoding="utf-8")
        marker = "\nrevoke all on function sjm_ops.safe_job_queue_bridge_v1()"
        split_at = queue_sql.lower().find(marker)
        if split_at < 0:
            raise AssertionError("queue bridge tail marker not found")
        conn.execute(queue_sql[:split_at])


def _call_writer(data):
    with connect() as conn:
        conn.execute("SET ROLE service_role")
        return conn.execute(
            "SELECT public.sjm_c360_official_receipt_writer_v1(%s,%s::jsonb)",
            (SYNTHETIC_TOKEN, json.dumps(data, ensure_ascii=False)),
        ).fetchone()[0]


def _call_queue_bridge():
    with connect() as conn:
        return conn.execute(
            "SELECT sjm_ops.safe_job_queue_bridge_v1()"
        ).fetchone()[0]


def _capture_payload(claim_id=SYNTHETIC_CLAIM_ID):
    return capture_verified_receipt(
        claim_id=claim_id,
        case_key=CASE_KEY,
        application_url=APPLICATION_URL,
        role_label=ROLE_LABEL,
        attempt_started_at=datetime.now(timezone.utc) - timedelta(seconds=45),
        outgoing_post_count=1,
        response=_SyntheticResponse(),
        page=_SyntheticPage(),
    )


class RadarQueueAcceptance(unittest.TestCase):
    def setUp(self):
        # Each test receives a fresh schema inside the disposable PostgreSQL DB.
        _create_ephemeral_schema()

    def test_concurrent_identical_writes_create_one_receipt(self):
        payload = _capture_payload()
        barrier = Barrier(2)
        rpc_responses = []

        def attempt():
            barrier.wait(timeout=10)
            def transport(data):
                response = _call_writer(data)
                rpc_responses.append(response)
                return response
            return persist_official_receipt(payload, transport=transport)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: attempt(), range(2)))

        self.assertTrue(all(result["official_receipt_recorded"] for result in results), msg="synthetic writer outcomes: " + repr(results) + "; RPC responses: " + repr(rpc_responses) + "; payload received_at: " + repr(payload.to_dict()["received_at"]))
        self.assertTrue(all(result["receipt_writeback_verified"] for result in results), msg="synthetic writer outcomes: " + repr(results))
        with connect() as conn:
            counts = conn.execute("""
              SELECT
                (SELECT count(*) FROM sjm_ops.official_application_receipts_v1),
                (SELECT count(*) FROM sjm_ops.official_application_receipt_evidence_v1),
                (SELECT count(*) FROM sjm_ops.application_submission_claims_v1
                  WHERE state='receipt_verified')
            """).fetchone()
            identity = conn.execute("""
              SELECT claim_id::text,case_key,application_url,state
              FROM sjm_ops.application_submission_claims_v1
              WHERE claim_id=%s
            """, (SYNTHETIC_CLAIM_ID,)).fetchone()
        self.assertEqual(counts, (1, 1, 1))
        self.assertEqual(identity, (
            SYNTHETIC_CLAIM_ID, CASE_KEY, APPLICATION_URL, "receipt_verified"
        ))

    def test_mismatched_uuid_and_foreign_reference_are_rejected(self):
        wrong_uuid_payload = _capture_payload(
            claim_id="00000000-0000-4000-8000-000000000124"
        )
        wrong_uuid = _call_writer(wrong_uuid_payload.to_dict())
        self.assertFalse(wrong_uuid["recorded"])
        self.assertEqual(wrong_uuid["reason"], "exact_reserved_claim_not_found")

        # A receipt reference already bound to a different synthetic expediente.
        foreign_url = "https://freelancer.ypai.ai/jobs/openings/sjm-acceptance-foreign-case"
        with connect() as conn:
            conn.execute("""
              INSERT INTO sjm_ops.official_application_receipts_v1
                (application_url,case_key,role_label,receipt_origin,
                 gmail_message_id,employer_reference,received_at)
              VALUES (%s,%s,%s,'site_confirmation',NULL,%s,%s)
            """, (
                foreign_url,
                "SJM-ACCEPTANCE-FOREIGN-CASE",
                ROLE_LABEL,
                SYNTHETIC_REFERENCE,
                datetime.now(timezone.utc),
            ))

        correct_uuid_payload = _capture_payload()
        foreign_reference = _call_writer(correct_uuid_payload.to_dict())
        self.assertFalse(foreign_reference["recorded"])
        self.assertEqual(
            foreign_reference["reason"],
            "employer_reference_bound_to_another_case",
        )
        with connect() as conn:
            counts = conn.execute("""
              SELECT
                (SELECT count(*) FROM sjm_ops.official_application_receipts_v1),
                (SELECT count(*) FROM sjm_ops.official_application_receipt_evidence_v1),
                (SELECT state FROM sjm_ops.application_submission_claims_v1
                  WHERE claim_id=%s)
            """, (SYNTHETIC_CLAIM_ID,)).fetchone()
        self.assertEqual(counts, (1, 0, "reserved"))

    def test_audit_insert_failure_rolls_back_entire_receipt(self):
        with connect() as conn:
            conn.execute("""
              CREATE FUNCTION sjm_ops.synthetic_audit_failure_v1()
              RETURNS trigger
              LANGUAGE plpgsql
              AS $trigger$
              BEGIN
                RAISE EXCEPTION 'synthetic_audit_failure';
              END;
              $trigger$;
              CREATE TRIGGER synthetic_audit_failure_v1
              BEFORE INSERT ON sjm_ops.official_application_receipt_evidence_v1
              FOR EACH ROW EXECUTE FUNCTION sjm_ops.synthetic_audit_failure_v1();
            """)

        payload = _capture_payload()
        with self.assertRaises(psycopg.Error):
            _call_writer(payload.to_dict())

        # New connection: the summary insert and state transition must both roll back.
        with connect() as conn:
            counts = conn.execute("""
              SELECT
                (SELECT count(*) FROM sjm_ops.official_application_receipts_v1),
                (SELECT count(*) FROM sjm_ops.official_application_receipt_evidence_v1),
                (SELECT state FROM sjm_ops.application_submission_claims_v1
                  WHERE claim_id=%s)
            """, (SYNTHETIC_CLAIM_ID,)).fetchone()
        self.assertEqual(counts, (0, 0, "reserved"))

    def test_saved_receipt_hands_off_to_exact_next_job_once(self):
        attempt_started = datetime.now(timezone.utc) - timedelta(seconds=45)
        payload = capture_verified_receipt(
            claim_id=SYNTHETIC_CLAIM_ID,
            case_key=CASE_KEY,
            application_url=APPLICATION_URL,
            role_label=ROLE_LABEL,
            attempt_started_at=attempt_started,
            outgoing_post_count=1,
            response=_SyntheticResponse(),
            page=_SyntheticPage(),
        )

        writer_responses = []

        def transport(data):
            response = _call_writer(data)
            writer_responses.append(response)
            return response

        saved = persist_official_receipt(payload, transport=transport)
        self.assertTrue(saved["official_receipt_recorded"], msg="synthetic save outcome: " + repr(saved) + "; RPC: " + repr(writer_responses[:1]))
        self.assertTrue(saved["receipt_writeback_verified"])
        self.assertTrue(saved["ready_for_followup"])
        self.assertEqual(saved["receipt_claim_id"], SYNTHETIC_CLAIM_ID)
        self.assertTrue(writer_responses[0]["readback_verified"])
        self.assertEqual(writer_responses[0]["case_key"], CASE_KEY)
        self.assertEqual(writer_responses[0]["application_url"], APPLICATION_URL)
        self.assertEqual(writer_responses[0]["claim_id"], SYNTHETIC_CLAIM_ID)
        self.assertFalse(writer_responses[0]["replayed"])

        # A separate connection proves durable storage and exact identity.
        with connect() as conn:
            stored = conn.execute("""
              SELECT c.claim_id::text,c.case_key,c.application_url,c.state,
                     r.employer_reference,e.employer_reference_line,
                     (SELECT count(*) FROM sjm_ops.official_application_receipts_v1),
                     (SELECT count(*) FROM sjm_ops.official_application_receipt_evidence_v1)
              FROM sjm_ops.application_submission_claims_v1 c
              JOIN sjm_ops.official_application_receipts_v1 r
                ON r.case_key=c.case_key AND r.application_url=c.application_url
              JOIN sjm_ops.official_application_receipt_evidence_v1 e
                ON e.claim_id=c.claim_id AND e.case_key=c.case_key
               AND e.application_url=c.application_url
              WHERE c.claim_id=%s
            """, (SYNTHETIC_CLAIM_ID,)).fetchone()
        self.assertEqual(stored, (
            SYNTHETIC_CLAIM_ID, CASE_KEY, APPLICATION_URL, "receipt_verified",
            SYNTHETIC_REFERENCE, "Application ID: " + SYNTHETIC_REFERENCE, 1, 1,
        ))

        # Replay the identical payload: accepted as replay, never a second row.
        replay = persist_official_receipt(payload, transport=transport)
        self.assertTrue(replay["official_receipt_recorded"])
        self.assertTrue(replay["receipt_writeback_verified"])
        self.assertTrue(writer_responses[1]["replayed"])
        with connect() as conn:
            receipt_counts = conn.execute("""
              SELECT
                (SELECT count(*) FROM sjm_ops.official_application_receipts_v1),
                (SELECT count(*) FROM sjm_ops.official_application_receipt_evidence_v1),
                (SELECT count(*) FROM sjm_ops.application_submission_claims_v1
                  WHERE state='receipt_verified')
            """).fetchone()
        self.assertEqual(receipt_counts, (1, 1, 1))

        # The deployed read-only queue bridge must skip the already-sent first
        # case and hand off only the exact second synthetic case.
        first_bridge = _call_queue_bridge()
        self.assertEqual(first_bridge["status"], "ok")
        self.assertEqual(first_bridge["radar_tasks_added"], 1)
        self.assertEqual(first_bridge["browser_tasks_linked"], 1)
        self.assertEqual(first_bridge["employer_applications_submitted"], 0)

        with connect() as conn:
            queue_rows = conn.execute("""
              SELECT q.id,q.source_key,q.evidence_url,q.state,
                     b.job_key,b.target_url,b.state
              FROM sjm_ops.work_queue q
              JOIN sjm_ops.browser_jobs b
                ON b.job_key='jobinspect-workqueue-'||q.id::text
              ORDER BY q.id
            """).fetchall()
            receipt_case_queue_count = conn.execute(
                "SELECT count(*) FROM sjm_ops.work_queue WHERE source_key=%s",
                (CASE_KEY,),
            ).fetchone()[0]
        self.assertEqual(len(queue_rows), 1)
        queue_id, source_key, evidence_url, queue_state, job_key, target_url, job_state = queue_rows[0]
        self.assertEqual(source_key, NEXT_CASE_KEY)
        self.assertEqual(evidence_url, NEXT_URL)
        self.assertEqual(queue_state, "running")
        self.assertEqual(job_key, "jobinspect-workqueue-" + str(queue_id))
        self.assertEqual(target_url, NEXT_URL)
        self.assertEqual(job_state, "queued")
        self.assertEqual(receipt_case_queue_count, 0)

        # A second bridge pass must not duplicate either the central item or
        # its browser handoff while the same synthetic work remains queued.
        _call_queue_bridge()
        with connect() as conn:
            self.assertEqual(
                conn.execute("SELECT count(*) FROM sjm_ops.work_queue").fetchone()[0], 1
            )
            self.assertEqual(
                conn.execute("SELECT count(*) FROM sjm_ops.browser_jobs").fetchone()[0], 1
            )

        # Complete the second public inspection with an explicit non-submit
        # result; reconcile it, then prove another pass creates nothing.
        with connect() as conn:
            conn.execute("""
              UPDATE sjm_ops.browser_jobs
              SET state='done',completed_at=pg_catalog.now(),
                  response_summary='{"submitted":false}'::jsonb
              WHERE job_key=%s
            """, (job_key,))
        reconciled = _call_queue_bridge()
        self.assertEqual(reconciled["read_only_inspections_completed"], 1)
        with connect() as conn:
            self.assertEqual(
                conn.execute(
                    "SELECT state FROM sjm_ops.work_queue WHERE id=%s", (queue_id,)
                ).fetchone()[0],
                "done",
            )
        final_pass = _call_queue_bridge()
        self.assertEqual(final_pass["radar_tasks_added"], 0)
        with connect() as conn:
            final_counts = conn.execute("""
              SELECT
                (SELECT count(*) FROM sjm_ops.official_application_receipts_v1),
                (SELECT count(*) FROM sjm_ops.official_application_receipt_evidence_v1),
                (SELECT count(*) FROM sjm_ops.work_queue),
                (SELECT count(*) FROM sjm_ops.browser_jobs)
            """).fetchone()
        self.assertEqual(final_counts, (1, 1, 1, 1))

        print("RADAR_AUX10_ACCEPTANCE=" + json.dumps({
            "receipt_saved": True,
            "exact_identity_readback": {
                "claim_id": SYNTHETIC_CLAIM_ID,
                "case_key": CASE_KEY,
                "application_url": APPLICATION_URL,
                "employer_reference": SYNTHETIC_REFERENCE,
            },
            "identical_replay": "accepted_without_duplicate",
            "next_queue_case": NEXT_CASE_KEY,
            "next_queue_url": NEXT_URL,
            "receipt_case_requeued": False,
            "queue_rows": final_counts[2],
            "browser_jobs": final_counts[3],
            "read_only_inspection_submissions": 0,
            "production_touched": False,
            "portal_contacted": False,
        }, sort_keys=True), flush=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
