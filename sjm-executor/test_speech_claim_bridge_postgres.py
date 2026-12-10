"""Disposable PostgreSQL tests for the Speech reservation-only bridge proposal."""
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
PROPOSAL = HERE / "sql" / "speech_claim_bridge_v1.sql.proposal"
TOKEN = "CI-SYNTHETIC-SPEECH-CLAIM-TOKEN-NOT-FOR-PRODUCTION"
CASE = "radar3:employment:ypai-conversational-speech-contributor-co-20261125"
URL = "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co"
READY = "a" * 64
NOT_READY = "b" * 64
WRONG_CASE_AFTER_INSERT = "c" * 64
BAD_UUID_AFTER_INSERT = "d" * 64
ERROR_AFTER_INSERT = "e" * 64


def connect():
    return psycopg.connect(DSN)


def call_bridge(digest=READY, secret=TOKEN):
    with connect() as conn:
        conn.execute("SET ROLE service_role")
        return conn.execute(
            "SELECT public.sjm_c360_speech_claim_bridge_v1(%s,%s)",
            (secret, digest),
        ).fetchone()[0]


def count_claims():
    with connect() as conn:
        return conn.execute(
            "SELECT count(*) FROM sjm_ops.application_submission_claims_v1"
        ).fetchone()[0]


def reset_claims():
    with connect() as conn:
        conn.execute("TRUNCATE sjm_ops.application_submission_claims_v1")


class SpeechClaimBridgePostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not PROPOSAL.is_file():
            raise RuntimeError("Speech claim bridge proposal missing")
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
              CREATE TABLE sjm_ops.application_submission_claims_v1(
                case_key text PRIMARY KEY,
                application_url text NOT NULL UNIQUE,
                claim_id uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(),
                claimed_at timestamptz NOT NULL DEFAULT now(),
                state text NOT NULL DEFAULT 'reserved'
                  CHECK (state IN ('reserved','receipt_verified','manual_review')),
                UNIQUE (claim_id,case_key,application_url)
              );
              ALTER TABLE sjm_ops.application_submission_claims_v1 ENABLE ROW LEVEL SECURITY;
            """)
            conn.execute("""
              CREATE FUNCTION sjm_ops.radar_ypai_speech_claim_core_v1(p_identity_digest text)
              RETURNS jsonb
              LANGUAGE plpgsql
              VOLATILE
              SECURITY INVOKER
              SET search_path TO ''
              AS $core$
              DECLARE v_claim uuid;
              BEGIN
                IF p_identity_digest = repeat('b',64) THEN
                  RETURN pg_catalog.jsonb_build_object(
                    'case_key','radar3:employment:ypai-conversational-speech-contributor-co-20261125',
                    'official_url','https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co',
                    'safe_to_submit',false,'reserved',false,'external_submission',false,
                    'reason','exact_review_eligibility_permission_or_identity_missing'
                  );
                ELSIF p_identity_digest = repeat('c',64) THEN
                  INSERT INTO sjm_ops.application_submission_claims_v1(case_key,application_url)
                  VALUES ('radar3:employment:ypai-conversational-speech-contributor-co-20261125',
                          'https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co');
                  RETURN pg_catalog.jsonb_build_object(
                    'case_key','synthetic:wrong-case',
                    'official_url','https://freelancer.ypai.ai/jobs/openings/wrong-case',
                    'safe_to_submit',true,'reserved',true,'external_submission',false,
                    'claim_id','00000000-0000-4000-8000-000000000111'
                  );
                ELSIF p_identity_digest = repeat('d',64) THEN
                  INSERT INTO sjm_ops.application_submission_claims_v1(case_key,application_url)
                  VALUES ('radar3:employment:ypai-conversational-speech-contributor-co-20261125',
                          'https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co');
                  RETURN pg_catalog.jsonb_build_object(
                    'case_key','radar3:employment:ypai-conversational-speech-contributor-co-20261125',
                    'official_url','https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co',
                    'safe_to_submit',true,'reserved',true,'external_submission',false,
                    'claim_id','not-a-uuid'
                  );
                ELSIF p_identity_digest = repeat('e',64) THEN
                  INSERT INTO sjm_ops.application_submission_claims_v1(case_key,application_url)
                  VALUES ('radar3:employment:ypai-conversational-speech-contributor-co-20261125',
                          'https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co');
                  RAISE EXCEPTION 'synthetic core failure after insert';
                END IF;

                INSERT INTO sjm_ops.application_submission_claims_v1(case_key,application_url)
                VALUES ('radar3:employment:ypai-conversational-speech-contributor-co-20261125',
                        'https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co')
                ON CONFLICT DO NOTHING RETURNING claim_id INTO v_claim;

                IF v_claim IS NULL THEN
                  RETURN pg_catalog.jsonb_build_object(
                    'case_key','radar3:employment:ypai-conversational-speech-contributor-co-20261125',
                    'official_url','https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co',
                    'safe_to_submit',false,'reserved',false,'external_submission',false,
                    'reason','already_reserved_manual_review_required'
                  );
                END IF;

                RETURN pg_catalog.jsonb_build_object(
                  'case_key','radar3:employment:ypai-conversational-speech-contributor-co-20261125',
                  'official_url','https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co',
                  'safe_to_submit',true,'reserved',true,'external_submission',false,
                  'claim_id',v_claim,'reason','reservation_only_live_form_review_required'
                );
              END;
              $core$;
              REVOKE ALL ON FUNCTION sjm_ops.radar_ypai_speech_claim_core_v1(text)
                FROM PUBLIC, anon, authenticated, service_role;
            """)
            conn.execute(PROPOSAL.read_text(encoding="utf-8"))

    def setUp(self):
        reset_claims()

    def test_safe_core_creates_one_reservation_and_bridge_never_authorizes_submit(self):
        result = call_bridge()
        self.assertTrue(result["authorized"])
        self.assertTrue(result["reserved"])
        self.assertTrue(result["reservation_performed"])
        self.assertTrue(result["live_form_review_required"])
        self.assertFalse(result["external_submission"])
        self.assertFalse(result["submit_allowed"])
        self.assertEqual(result["case_key"], CASE)
        self.assertEqual(result["official_url"], URL)
        self.assertEqual(count_claims(), 1)
        self.assertEqual(set(result), {
            "contract","authorized","reserved","reservation_performed",
            "external_submission","submit_allowed","live_form_review_required",
            "claim_id","case_key","official_url","reason",
        })

    def test_readiness_failure_creates_no_reservation(self):
        result = call_bridge(NOT_READY)
        self.assertFalse(result["reserved"])
        self.assertFalse(result["reservation_performed"])
        self.assertFalse(result["external_submission"])
        self.assertFalse(result["submit_allowed"])
        self.assertEqual(
            result["reason"],
            "exact_review_eligibility_permission_or_identity_missing",
        )
        self.assertEqual(count_claims(), 0)

    def test_duplicate_call_does_not_create_second_reservation(self):
        first = call_bridge()
        second = call_bridge()
        self.assertTrue(first["reserved"])
        self.assertFalse(second["reserved"])
        self.assertFalse(second["reservation_performed"])
        self.assertEqual(second["reason"], "already_reserved_manual_review_required")
        self.assertEqual(count_claims(), 1)

    def test_wrong_secret_or_invalid_digest_never_calls_claim_core(self):
        wrong_secret = call_bridge(READY, secret="incorrect-token-with-sufficient-length")
        self.assertFalse(wrong_secret["authorized"])
        self.assertEqual(wrong_secret["reason"], "unauthorized_executor")
        invalid_digest = call_bridge("not-a-digest")
        self.assertFalse(invalid_digest["reserved"])
        self.assertEqual(invalid_digest["reason"], "identity_digest_invalid")
        self.assertEqual(count_claims(), 0)

    def test_core_mismatch_or_exception_rolls_back_any_insert(self):
        for digest in (WRONG_CASE_AFTER_INSERT, BAD_UUID_AFTER_INSERT, ERROR_AFTER_INSERT):
            reset_claims()
            result = call_bridge(digest)
            self.assertFalse(result["reserved"])
            self.assertFalse(result["reservation_performed"])
            self.assertFalse(result["external_submission"])
            self.assertFalse(result["submit_allowed"])
            self.assertEqual(result["reason"], "speech_claim_core_execution_failed_no_reservation")
            self.assertEqual(count_claims(), 0)

    def test_service_role_can_execute_bridge_but_not_core_or_claim_table(self):
        with connect() as conn:
            privileges = conn.execute("""
              SELECT
                has_function_privilege('service_role',
                  'public.sjm_c360_speech_claim_bridge_v1(text,text)','EXECUTE'),
                has_function_privilege('anon',
                  'public.sjm_c360_speech_claim_bridge_v1(text,text)','EXECUTE'),
                has_function_privilege('authenticated',
                  'public.sjm_c360_speech_claim_bridge_v1(text,text)','EXECUTE'),
                has_function_privilege('service_role',
                  'sjm_ops.radar_ypai_speech_claim_core_v1(text)','EXECUTE'),
                has_table_privilege('service_role',
                  'sjm_ops.application_submission_claims_v1','INSERT'),
                has_table_privilege('service_role',
                  'sjm_ops.application_submission_claims_v1','SELECT')
            """).fetchone()
        self.assertEqual(privileges, (True, False, False, False, False, False))
        with connect() as conn:
            conn.execute("SET ROLE service_role")
            with self.assertRaises(psycopg.Error):
                conn.execute("SELECT * FROM sjm_ops.application_submission_claims_v1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
