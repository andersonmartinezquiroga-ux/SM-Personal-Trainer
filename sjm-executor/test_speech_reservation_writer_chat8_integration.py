"""Full synthetic reservation -> PostgreSQL receipt -> Chat 8 readback chain.

All database objects live in disposable loopback PostgreSQL. The Speech claim
core is a synthetic fixture with the same safe-to-reserve response contract.
No portal, Gmail, browser, applicant data, production DB or external request.
"""
import os
import unittest
from pathlib import Path
from urllib.parse import urlparse

import psycopg

DSN = os.environ.get("TEST_DATABASE_URL", "")
if not DSN:
    raise unittest.SkipTest("TEST_DATABASE_URL not configured; no database touched")
if urlparse(DSN).hostname not in ("127.0.0.1", "localhost", "::1"):
    raise RuntimeError("refusing non-loopback database; disposable PostgreSQL only")

HERE = Path(__file__).resolve().parent
CLAIM_PROPOSAL = HERE / "sql" / "speech_claim_bridge_v1.sql.proposal"
WRITER_PROPOSAL = HERE / "sql" / "speech_official_receipt_writer_v1.sql.proposal"
TOKEN = "CI-SYNTHETIC-SPEECH-RECEIPT-TOKEN-NOT-FOR-PRODUCTION"
CASE = "radar3:employment:ypai-conversational-speech-contributor-co-20261125"
URL = "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co"
READY = "a" * 64
NOT_READY = "b" * 64


def connect():
    return psycopg.connect(DSN)


def claim_bridge(digest):
    with connect() as conn:
        conn.execute("SET ROLE service_role")
        return conn.execute(
            "SELECT public.sjm_c360_speech_claim_bridge_v1(%s,%s)",
            (TOKEN, digest),
        ).fetchone()[0]


def reset_case():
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


def counts():
    with connect() as conn:
        return conn.execute("""
          SELECT
            (SELECT count(*) FROM sjm_ops.application_submission_claims_v1),
            (SELECT count(*) FROM sjm_ops.official_application_receipts_v1),
            (SELECT count(*) FROM sjm_ops.official_application_speech_receipt_evidence_v1),
            (SELECT state FROM sjm_ops.application_submission_claims_v1 WHERE case_key=%s)
        """, (CASE,)).fetchone()


class SpeechReservationWriterChat8IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not CLAIM_PROPOSAL.is_file() or not WRITER_PROPOSAL.is_file():
            raise RuntimeError("Speech proposal SQL missing")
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
                claim_id uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(),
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
              CREATE FUNCTION sjm_ops.radar_ypai_speech_claim_core_v1(p_identity_digest text)
              RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY INVOKER SET search_path TO ''
              AS $core$
              DECLARE v_claim uuid;
              BEGIN
                IF p_identity_digest=repeat('b',64) THEN
                  RETURN pg_catalog.jsonb_build_object(
                    'case_key','radar3:employment:ypai-conversational-speech-contributor-co-20261125',
                    'official_url','https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co',
                    'safe_to_submit',false,'reserved',false,'external_submission',false,
                    'reason','exact_review_eligibility_permission_or_identity_missing');
                END IF;
                INSERT INTO sjm_ops.application_submission_claims_v1
                  (case_key,application_url,claimed_at)
                VALUES (
                  'radar3:employment:ypai-conversational-speech-contributor-co-20261125',
                  'https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co',
                  pg_catalog.clock_timestamp()-interval '1 minute'
                )
                ON CONFLICT DO NOTHING RETURNING claim_id INTO v_claim;
                IF v_claim IS NULL THEN
                  RETURN pg_catalog.jsonb_build_object(
                    'case_key','radar3:employment:ypai-conversational-speech-contributor-co-20261125',
                    'official_url','https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co',
                    'safe_to_submit',false,'reserved',false,'external_submission',false,
                    'reason','already_reserved_manual_review_required');
                END IF;
                RETURN pg_catalog.jsonb_build_object(
                  'case_key','radar3:employment:ypai-conversational-speech-contributor-co-20261125',
                  'official_url','https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co',
                  'safe_to_submit',true,'reserved',true,'external_submission',false,
                  'claim_id',v_claim,'reason','reservation_only_live_form_review_required');
              END;
              $core$;
              REVOKE ALL ON FUNCTION sjm_ops.radar_ypai_speech_claim_core_v1(text)
                FROM PUBLIC, anon, authenticated, service_role;
            """)
            conn.execute(CLAIM_PROPOSAL.read_text(encoding="utf-8"))
            conn.execute(WRITER_PROPOSAL.read_text(encoding="utf-8"))

    def setUp(self):
        reset_case()

    def test_reservation_receipt_and_chat8_readback_complete_without_submission(self):
        from test_speech_official_receipt_writer_postgres import make_payload, call_writer
        from speech_production_receipt_readback import validate_production_speech_receipt_readback

        reservation = claim_bridge(READY)
        self.assertTrue(reservation["reserved"])
        self.assertTrue(reservation["reservation_performed"])
        self.assertTrue(reservation["live_form_review_required"])
        self.assertFalse(reservation["external_submission"])
        self.assertFalse(reservation["submit_allowed"])

        payload = make_payload(claim_id=reservation["claim_id"])
        writer_response = call_writer(payload)
        readback = validate_production_speech_receipt_readback(writer_response)

        self.assertTrue(readback["production_receipt_persisted"])
        self.assertFalse(readback["production_followup_allowed"])
        self.assertEqual(readback["claim_id"], reservation["claim_id"])
        self.assertEqual(readback["employer_reference"], payload["employer_reference"])
        self.assertEqual(readback["payload_sha256"], payload["payload_sha256"])
        self.assertEqual(counts(), (1, 1, 1, "receipt_verified"))
        self.assertEqual(readback["storage_writes"], 0)
        self.assertEqual(readback["portal_calls"], 0)
        self.assertEqual(readback["notifications_created"], 0)

    def test_readiness_block_prevents_claim_and_receipt(self):
        result = claim_bridge(NOT_READY)
        self.assertFalse(result["reserved"])
        self.assertFalse(result["reservation_performed"])
        self.assertFalse(result["external_submission"])
        self.assertFalse(result["submit_allowed"])
        self.assertEqual(counts(), (0, 0, 0, None))


if __name__ == "__main__":
    unittest.main(verbosity=2)
