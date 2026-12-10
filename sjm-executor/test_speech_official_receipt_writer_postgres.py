"""Disposable PostgreSQL acceptance tests for the Speech-only writer proposal."""
import hashlib
import json
import os
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import psycopg

DSN = os.environ.get("TEST_DATABASE_URL", "")
if not DSN:
    raise unittest.SkipTest("TEST_DATABASE_URL not configured; no database touched")
if urlparse(DSN).hostname not in ("127.0.0.1", "localhost", "::1"):
    raise RuntimeError("refusing non-loopback database; this suite is for ephemeral PostgreSQL only")

HERE = Path(__file__).resolve().parent
PROPOSAL = HERE / "sql" / "speech_official_receipt_writer_v1.sql.proposal"
TOKEN = "CI-SYNTHETIC-SPEECH-RECEIPT-TOKEN-NOT-FOR-PRODUCTION"
CASE = "radar3:employment:ypai-conversational-speech-contributor-co-20261125"
URL = "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co"
ROLE = "Conversational Speech Contributor"
ENDPOINT = "https://freelancer.ypai.ai/api/jobs/apply"
REFERENCE = "SPEECH-CI-SYNTH-1234"
CLAIM = "00000000-0000-4000-8000-000000000123"
OTHER_CLAIM = "00000000-0000-4000-8000-000000000999"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def resign(payload):
    unsigned = {k: v for k, v in payload.items() if k != "payload_sha256"}
    payload["payload_sha256"] = hashlib.sha256(canonical(unsigned).encode()).hexdigest()
    return payload


def make_payload(claim_id=CLAIM, reference=REFERENCE):
    now = datetime.now(timezone.utc)
    attempt = now - timedelta(seconds=8)
    received = now - timedelta(seconds=2)
    line = "Application ID: " + reference
    visible = "Application received\nThank you for applying for " + ROLE + ".\n" + line
    payload = {
        "contract": "sjm_speech_official_receipt_writer_v1",
        "claim_id": claim_id,
        "case_key": CASE,
        "application_url": URL,
        "role_label": ROLE,
        "receipt_origin": "site_confirmation",
        "employer_reference": reference,
        "employer_reference_line": line,
        "attempt_started_at": attempt.isoformat(),
        "received_at": received.isoformat(),
        "portal_response_url": ENDPOINT,
        "portal_response_method": "POST",
        "portal_page_url": URL,
        "portal_page_origin": "https://freelancer.ypai.ai",
        "portal_http_status": 200,
        "outgoing_post_count": 1,
        "receipt_marker": "Application received",
        "confirmation_text": "Thank you for applying for " + ROLE + ".",
        "receipt_evidence_sha256": hashlib.sha256(visible.encode()).hexdigest(),
    }
    return resign(payload)


def connect():
    return psycopg.connect(DSN)


def call_writer(payload, secret=TOKEN, fail_trigger=False):
    with connect() as conn:
        conn.execute("SET ROLE service_role")
        if fail_trigger:
            conn.execute("SELECT set_config('sjm.test_fail_speech_evidence', 'on', true)")
        return conn.execute(
            "SELECT public.sjm_c360_speech_official_receipt_writer_v1(%s, %s::jsonb)",
            (secret, json.dumps(payload)),
        ).fetchone()[0]


def counts():
    with connect() as conn:
        return conn.execute("""
          SELECT
            (SELECT count(*) FROM sjm_ops.official_application_receipts_v1),
            (SELECT count(*) FROM sjm_ops.official_application_speech_receipt_evidence_v1),
            (SELECT count(*) FROM sjm_ops.application_submission_claims_v1 WHERE state='receipt_verified'),
            (SELECT count(*) FROM sjm_ops.application_submission_claims_v1)
        """).fetchone()


def reset_case(*, with_claim=True, claim_id=CLAIM):
    with connect() as conn:
        conn.execute("""
          TRUNCATE sjm_ops.official_application_speech_receipt_evidence_v1,
                   sjm_ops.official_application_receipts_v1,
                   sjm_ops.application_submission_claims_v1,
                   sjm_ops.cases CASCADE
        """)
        conn.execute(
            "INSERT INTO sjm_ops.cases(case_key,source_url,status) VALUES (%s,%s,'draft')",
            (CASE, URL),
        )
        if with_claim:
            conn.execute(
                """INSERT INTO sjm_ops.application_submission_claims_v1
                   (case_key,application_url,claim_id,claimed_at,state)
                   VALUES (%s,%s,%s,%s,'reserved')""",
                (CASE, URL, claim_id, datetime.now(timezone.utc) - timedelta(minutes=1)),
            )


class SpeechOfficialReceiptPostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not PROPOSAL.is_file():
            raise RuntimeError("Speech writer proposal missing")
        with connect() as conn:
            conn.execute("DROP SCHEMA IF EXISTS sjm_ops CASCADE")
            conn.execute("DROP SCHEMA IF EXISTS vault CASCADE")
            conn.execute("CREATE SCHEMA sjm_ops")
            conn.execute("CREATE SCHEMA vault")
            conn.execute("""
              DO $roles$
              BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='anon') THEN CREATE ROLE anon NOLOGIN; END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='authenticated') THEN CREATE ROLE authenticated NOLOGIN; END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='service_role') THEN CREATE ROLE service_role NOLOGIN; END IF;
              END
              $roles$;
            """)
            conn.execute("""
              CREATE TABLE vault.decrypted_secrets(
                name text PRIMARY KEY, decrypted_secret text NOT NULL
              );
            """)
            conn.execute(
                "INSERT INTO vault.decrypted_secrets VALUES ('sjm_ypai_submit_token_20261017',%s)",
                (TOKEN,),
            )
            conn.execute("""
              CREATE TABLE sjm_ops.cases(
                case_key text PRIMARY KEY, source_url text NOT NULL, status text NOT NULL
              );
              CREATE TABLE sjm_ops.application_submission_claims_v1(
                case_key text PRIMARY KEY,
                application_url text NOT NULL UNIQUE,
                claim_id uuid NOT NULL UNIQUE,
                claimed_at timestamptz NOT NULL DEFAULT now(),
                state text NOT NULL DEFAULT 'reserved'
                  CHECK (state IN ('reserved','receipt_verified','manual_review')),
                UNIQUE (claim_id,case_key,application_url)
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
                recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
                UNIQUE (case_key,application_url),
                CHECK (application_url LIKE 'https://freelancer.ypai.ai/jobs/openings/%')
              );
              CREATE UNIQUE INDEX application_submission_claims_v1_receipt_identity_uq
                ON sjm_ops.application_submission_claims_v1(claim_id,case_key,application_url);
              CREATE UNIQUE INDEX official_application_receipts_v1_case_url_uq
                ON sjm_ops.official_application_receipts_v1(case_key,application_url);
              CREATE UNIQUE INDEX official_application_receipts_v1_site_reference_uq
                ON sjm_ops.official_application_receipts_v1(employer_reference)
                WHERE receipt_origin='site_confirmation' AND employer_reference IS NOT NULL;
              ALTER TABLE sjm_ops.application_submission_claims_v1 ENABLE ROW LEVEL SECURITY;
              ALTER TABLE sjm_ops.official_application_receipts_v1 ENABLE ROW LEVEL SECURITY;
              CREATE FUNCTION sjm_ops.reject_site_receipt_mutation_v1()
              RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path TO ''
              AS $trigger$
              BEGIN
                IF OLD.receipt_origin='site_confirmation' THEN
                  RAISE EXCEPTION 'site_confirmation_receipt_is_append_only';
                END IF;
                IF TG_OP='DELETE' THEN RETURN OLD; END IF;
                RETURN NEW;
              END;
              $trigger$;
              CREATE TRIGGER official_site_receipt_immutable_v1
                BEFORE UPDATE OR DELETE ON sjm_ops.official_application_receipts_v1
                FOR EACH ROW EXECUTE FUNCTION sjm_ops.reject_site_receipt_mutation_v1();
            """)
            conn.execute(PROPOSAL.read_text(encoding="utf-8"))

    def setUp(self):
        reset_case()

    def test_atomic_write_and_exact_readback_from_new_connection(self):
        payload = make_payload()
        result = call_writer(payload)
        self.assertTrue(result["recorded"])
        self.assertTrue(result["readback_verified"])
        self.assertEqual(result["claim_state"], "receipt_verified")
        self.assertFalse(result["replayed"])
        for key, value in payload.items():
            if key in ("attempt_started_at", "received_at"):
                self.assertEqual(datetime.fromisoformat(result[key]), datetime.fromisoformat(value))
            else:
                self.assertEqual(result[key], value)
        with connect() as conn:
            summary = conn.execute(
                "SELECT case_key,application_url,role_label,employer_reference,received_at "
                "FROM sjm_ops.official_application_receipts_v1 WHERE case_key=%s",
                (CASE,),
            ).fetchone()
            evidence = conn.execute(
                """SELECT claim_id,case_key,application_url,role_label,employer_reference,
                          attempt_started_at,received_at,payload_sha256,receipt_evidence_sha256
                   FROM sjm_ops.official_application_speech_receipt_evidence_v1 WHERE case_key=%s""",
                (CASE,),
            ).fetchone()
            claim_state = conn.execute(
                "SELECT state FROM sjm_ops.application_submission_claims_v1 WHERE case_key=%s",
                (CASE,),
            ).fetchone()[0]
        self.assertEqual(summary[0:4], (CASE, URL, ROLE, REFERENCE))
        self.assertEqual((str(evidence[0]), evidence[1], evidence[2], evidence[3]), (CLAIM, CASE, URL, ROLE))
        self.assertEqual(evidence[4], REFERENCE)
        self.assertEqual(evidence[7], payload["payload_sha256"])
        self.assertEqual(evidence[8], payload["receipt_evidence_sha256"])
        self.assertEqual(claim_state, "receipt_verified")
        self.assertEqual(counts(), (1, 1, 1, 1))

    def test_payload_digest_is_recomputed_and_tampering_rejected(self):
        payload = make_payload()
        payload["portal_http_status"] = 201
        result = call_writer(payload)
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "payload_digest_mismatch")
        self.assertEqual(counts(), (0, 0, 0, 1))

    def test_identical_replay_is_idempotent(self):
        payload = make_payload()
        self.assertTrue(call_writer(payload)["recorded"])
        replay = call_writer(payload)
        self.assertTrue(replay["recorded"])
        self.assertTrue(replay["replayed"])
        self.assertEqual(counts(), (1, 1, 1, 1))

    def test_changed_reference_or_attempt_timestamp_is_conflict_not_overwrite(self):
        payload = make_payload()
        self.assertTrue(call_writer(payload)["recorded"])
        changed = make_payload(reference="SPEECH-CI-SYNTH-9999")
        result = call_writer(changed)
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "existing_receipt_conflict")
        changed_time = dict(payload)
        changed_time["attempt_started_at"] = (
            datetime.fromisoformat(payload["attempt_started_at"]) + timedelta(seconds=1)
        ).isoformat()
        resign(changed_time)
        result = call_writer(changed_time)
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "existing_receipt_conflict")
        self.assertEqual(counts(), (1, 1, 1, 1))

    def test_wrong_uuid_case_url_or_role_fails_closed(self):
        for payload in (
            make_payload(claim_id=OTHER_CLAIM),
            resign({**make_payload(), "case_key": "other-case"}),
            resign({**make_payload(), "application_url": "https://example.invalid/apply"}),
            resign({**make_payload(), "role_label": "Motion and Gesture Performer"}),
        ):
            result = call_writer(payload)
            self.assertFalse(result["recorded"])
            self.assertEqual(counts(), (0, 0, 0, 1))

    def test_wrong_secret_fails_closed(self):
        result = call_writer(make_payload(), secret="wrong-token-value-that-is-long-enough")
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "unauthorized_executor")
        self.assertEqual(counts(), (0, 0, 0, 1))

    def test_writer_never_creates_or_reserves_a_claim(self):
        reset_case(with_claim=False)
        result = call_writer(make_payload())
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "exact_reserved_claim_not_found")
        self.assertEqual(counts(), (0, 0, 0, 0))

    def test_claim_must_be_reserved_and_attempt_must_follow_claimed_at(self):
        with connect() as conn:
            conn.execute(
                "UPDATE sjm_ops.application_submission_claims_v1 SET state='manual_review' WHERE case_key=%s",
                (CASE,),
            )
        result = call_writer(make_payload())
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "claim_not_reserved")
        self.assertEqual(counts(), (0, 0, 0, 1))

        reset_case()
        payload = make_payload()
        payload["attempt_started_at"] = (
            datetime.now(timezone.utc) - timedelta(minutes=2)
        ).isoformat()
        resign(payload)
        result = call_writer(payload)
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "attempt_predates_reservation")
        self.assertEqual(counts(), (0, 0, 0, 1))

    def test_foreign_expediente_uuid_is_rejected(self):
        with connect() as conn:
            conn.execute(
                "INSERT INTO sjm_ops.cases(case_key,source_url,status) VALUES (%s,%s,'draft')",
                ("synthetic:other-case", "https://freelancer.ypai.ai/jobs/openings/other-case"),
            )
            conn.execute(
                """INSERT INTO sjm_ops.application_submission_claims_v1
                   (case_key,application_url,claim_id,claimed_at,state)
                   VALUES (%s,%s,%s,%s,'reserved')""",
                ("synthetic:other-case", "https://freelancer.ypai.ai/jobs/openings/other-case",
                 OTHER_CLAIM, datetime.now(timezone.utc) - timedelta(minutes=1)),
            )
        result = call_writer(make_payload(claim_id=OTHER_CLAIM))
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "exact_reserved_claim_not_found")
        self.assertEqual(counts(), (0, 0, 0, 2))

    def test_foreign_site_reference_is_rejected(self):
        with connect() as conn:
            conn.execute(
                "INSERT INTO sjm_ops.official_application_receipts_v1"
                "(application_url,case_key,role_label,receipt_origin,gmail_message_id,employer_reference,received_at)"
                " VALUES (%s,%s,%s,'site_confirmation',NULL,%s,%s)",
                ("https://freelancer.ypai.ai/jobs/openings/other-case",
                 "synthetic:other-case", "Other role", REFERENCE,
                 datetime.now(timezone.utc) - timedelta(minutes=2)),
            )
        result = call_writer(make_payload())
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "employer_reference_bound_to_another_case")
        self.assertEqual(counts(), (1, 0, 0, 1))

    def test_failure_after_summary_insert_rolls_back_everything(self):
        with connect() as conn:
            conn.execute("""
              CREATE FUNCTION sjm_ops.test_fail_speech_evidence_insert_v1()
              RETURNS trigger LANGUAGE plpgsql SET search_path TO ''
              AS $trigger$
              BEGIN
                IF current_setting('sjm.test_fail_speech_evidence',true)='on' THEN
                  RAISE EXCEPTION 'synthetic_evidence_insert_failure';
                END IF;
                RETURN NEW;
              END;
              $trigger$;
              CREATE TRIGGER test_fail_speech_evidence_insert
                BEFORE INSERT ON sjm_ops.official_application_speech_receipt_evidence_v1
                FOR EACH ROW EXECUTE FUNCTION sjm_ops.test_fail_speech_evidence_insert_v1();
            """)
        with self.assertRaises(psycopg.Error):
            call_writer(make_payload(), fail_trigger=True)
        self.assertEqual(counts(), (0, 0, 0, 1))
        with connect() as conn:
            state = conn.execute(
                "SELECT state FROM sjm_ops.application_submission_claims_v1 WHERE case_key=%s",
                (CASE,),
            ).fetchone()[0]
        self.assertEqual(state, "reserved")

    def test_concurrent_duplicate_attempts_create_one_summary_and_one_evidence(self):
        payload = make_payload()
        barrier = threading.Barrier(2)
        def run():
            barrier.wait(timeout=10)
            return call_writer(payload)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: run(), range(2)))
        self.assertTrue(all(x["recorded"] and x["readback_verified"] for x in results))
        self.assertEqual(sum(bool(x["replayed"]) for x in results), 1)
        self.assertEqual(counts(), (1, 1, 1, 1))

    def test_evidence_and_site_summary_are_append_only(self):
        payload = make_payload()
        self.assertTrue(call_writer(payload)["recorded"])
        with connect() as conn:
            with self.assertRaises(psycopg.Error):
                conn.execute(
                    "UPDATE sjm_ops.official_application_speech_receipt_evidence_v1 "
                    "SET employer_reference='SPEECH-CI-TAMPER' WHERE case_key=%s",
                    (CASE,),
                )
        with connect() as conn:
            with self.assertRaises(psycopg.Error):
                conn.execute(
                    "DELETE FROM sjm_ops.official_application_speech_receipt_evidence_v1 WHERE case_key=%s",
                    (CASE,),
                )
        with connect() as conn:
            with self.assertRaises(psycopg.Error):
                conn.execute(
                    "UPDATE sjm_ops.official_application_receipts_v1 "
                    "SET employer_reference='SPEECH-CI-TAMPER' WHERE case_key=%s",
                    (CASE,),
                )
        replay = call_writer(payload)
        self.assertTrue(replay["recorded"] and replay["replayed"])
        self.assertEqual(counts(), (1, 1, 1, 1))

    def test_service_role_can_execute_rpc_but_cannot_access_tables(self):
        with connect() as conn:
            grants = conn.execute("""
              SELECT
                has_function_privilege('service_role',
                  'public.sjm_c360_speech_official_receipt_writer_v1(text,jsonb)','EXECUTE'),
                has_function_privilege('anon',
                  'public.sjm_c360_speech_official_receipt_writer_v1(text,jsonb)','EXECUTE'),
                has_function_privilege('authenticated',
                  'public.sjm_c360_speech_official_receipt_writer_v1(text,jsonb)','EXECUTE'),
                has_table_privilege('service_role',
                  'sjm_ops.official_application_speech_receipt_evidence_v1','SELECT'),
                has_table_privilege('service_role',
                  'sjm_ops.official_application_speech_receipt_evidence_v1','INSERT')
            """).fetchone()
        self.assertEqual(grants, (True, False, False, False, False))
        with connect() as conn:
            conn.execute("SET ROLE service_role")
            with self.assertRaises(psycopg.Error):
                conn.execute("SELECT * FROM sjm_ops.official_application_speech_receipt_evidence_v1")

    def test_no_raw_body_or_personal_fields_are_part_of_payload_contract(self):
        payload = make_payload()
        self.assertEqual(set(payload), {
            "contract","claim_id","case_key","application_url","role_label",
            "receipt_origin","employer_reference","employer_reference_line",
            "attempt_started_at","received_at","portal_response_url",
            "portal_response_method","portal_page_url","portal_page_origin",
            "portal_http_status","outgoing_post_count","receipt_marker",
            "confirmation_text","receipt_evidence_sha256","payload_sha256",
        })
        for forbidden in ("name","email","phone","receipt_text","raw_body"):
            self.assertNotIn(forbidden, payload)


if __name__ == "__main__":
    unittest.main(verbosity=2)
