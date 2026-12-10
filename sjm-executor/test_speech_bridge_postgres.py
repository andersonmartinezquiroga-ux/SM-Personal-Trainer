"""Execute the un-applied Speech bridge proposal on an ephemeral PostgreSQL DB."""
import os
import unittest

import psycopg

from speech_readiness_contract import validate_speech_readiness_envelope

DATABASE_URL = os.environ.get("DATABASE_URL")
SECRET = "SPEECH_TEST_SERVER_SECRET_0123456789abcdef"
DIGEST = "a" * 64
CASE_KEY = "radar3:employment:ypai-conversational-speech-contributor-co-20261125"
OFFICIAL_URL = (
    "https://freelancer.ypai.ai/jobs/openings/"
    "conversational-speech-contributor-co"
)


@unittest.skipUnless(DATABASE_URL, "ephemeral PostgreSQL DATABASE_URL is required")
class SpeechBridgePostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = psycopg.connect(DATABASE_URL, autocommit=True)

        setup_sql = f"""
        CREATE ROLE anon NOLOGIN;
        CREATE ROLE authenticated NOLOGIN;
        CREATE ROLE service_role NOLOGIN;

        CREATE SCHEMA vault;
        CREATE TABLE vault.decrypted_secrets (
            name text PRIMARY KEY,
            decrypted_secret text NOT NULL
        );
        INSERT INTO vault.decrypted_secrets(name, decrypted_secret)
        VALUES ('sjm_ypai_submit_token_20261017', '{SECRET}');

        CREATE SCHEMA sjm_ops;
        GRANT USAGE ON SCHEMA sjm_ops TO service_role;

        CREATE FUNCTION sjm_ops.radar_ypai_speech_readiness_core_v1(
            p_identity_digest text
        )
        RETURNS jsonb
        LANGUAGE sql
        STABLE
        SECURITY INVOKER
        SET search_path TO ''
        AS $function$
            SELECT pg_catalog.jsonb_build_object(
                'case_key', '{CASE_KEY}',
                'official_url', '{OFFICIAL_URL}',
                'case_valid', true,
                'hold_or_pause', false,
                'duplicate_or_claim', false,
                'eligibility_verified', true,
                'fresh_form_verified', true,
                'fresh_permissions', true,
                'zero_cost_verified', true,
                'identity_digest_matches_reviewed_applicant', true,
                'existing_profile_confirmed', true,
                'exact_role_deduplicated', true,
                'application_privacy_only', true,
                'safe_to_submit', true,
                'reserved', false,
                'external_submission', false
            )
        $function$;

        ALTER FUNCTION sjm_ops.radar_ypai_speech_readiness_core_v1(text)
            OWNER TO postgres;
        REVOKE ALL ON FUNCTION sjm_ops.radar_ypai_speech_readiness_core_v1(text)
            FROM PUBLIC, anon, authenticated, service_role;
        GRANT EXECUTE ON FUNCTION sjm_ops.radar_ypai_speech_readiness_core_v1(text)
            TO postgres;
        """
        cls.conn.execute(setup_sql, prepare=False)

        proposal_path = (
            os.path.dirname(os.path.dirname(__file__))
            + "/docs/proposals/REV240-SPEECH-READINESS-BRIDGE.sql.proposal"
        )
        with open(proposal_path, "r", encoding="utf-8") as handle:
            proposal_sql = handle.read()
        cls.conn.execute(proposal_sql, prepare=False)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def call_as_service_role(self, secret, digest):
        with self.conn.transaction():
            self.conn.execute("SET ROLE service_role")
            result = self.conn.execute(
                "SELECT public.sjm_c360_speech_readiness_bridge_v1(%s, %s)",
                (secret, digest),
            ).fetchone()[0]
            self.conn.execute("RESET ROLE")
            return result

    def test_valid_server_secret_returns_read_only_envelope_and_python_accepts(self):
        envelope = self.call_as_service_role(SECRET, DIGEST)
        self.assertIs(envelope["authorized"], True)
        self.assertIs(envelope["read_only"], True)
        self.assertIs(envelope["reservation_performed"], False)
        self.assertIs(envelope["external_submission"], False)
        self.assertIs(envelope["claim_allowed"], False)
        self.assertIs(envelope["submit_allowed"], False)
        self.assertEqual(envelope["readiness"]["case_key"], CASE_KEY)
        self.assertEqual(envelope["readiness"]["official_url"], OFFICIAL_URL)

        normalized = validate_speech_readiness_envelope(envelope)
        self.assertEqual(normalized["decision"], "preflight_passed_no_reservation")
        self.assertIs(normalized["claim_allowed"], False)
        self.assertIs(normalized["submit_allowed"], False)

    def test_invalid_server_secret_fails_closed(self):
        envelope = self.call_as_service_role("wrong-secret-value-long-enough-123456", DIGEST)
        self.assertIs(envelope["authorized"], False)
        self.assertIsNone(envelope["readiness"])
        normalized = validate_speech_readiness_envelope(envelope)
        self.assertEqual(normalized["reason"], "executor_not_authorized")
        self.assertIs(normalized["claim_allowed"], False)
        self.assertIs(normalized["submit_allowed"], False)

    def test_invalid_identity_digest_fails_closed(self):
        envelope = self.call_as_service_role(SECRET, "not-a-sha256-digest")
        self.assertIs(envelope["authorized"], False)
        self.assertEqual(envelope["reason"], "identity_digest_invalid")
        normalized = validate_speech_readiness_envelope(envelope)
        self.assertEqual(normalized["reason"], "executor_not_authorized")

    def test_service_role_can_call_bridge_but_not_private_core_directly(self):
        row = self.conn.execute(
            """
            SELECT
              has_function_privilege(
                'service_role',
                'public.sjm_c360_speech_readiness_bridge_v1(text,text)',
                'EXECUTE'
              ),
              has_function_privilege(
                'service_role',
                'sjm_ops.c360_speech_readiness_for_executor_v1(text,text)',
                'EXECUTE'
              ),
              has_function_privilege(
                'service_role',
                'sjm_ops.radar_ypai_speech_readiness_core_v1(text)',
                'EXECUTE'
              ),
              has_function_privilege(
                'anon',
                'public.sjm_c360_speech_readiness_bridge_v1(text,text)',
                'EXECUTE'
              ),
              has_function_privilege(
                'authenticated',
                'public.sjm_c360_speech_readiness_bridge_v1(text,text)',
                'EXECUTE'
              )
            """
        ).fetchone()
        self.assertEqual(row, (True, True, False, False, False))

    def test_function_security_modes_and_owners(self):
        row = self.conn.execute(
            """
            SELECT
              helper.prosecdef,
              helper.provolatile,
              pg_catalog.pg_get_userbyid(helper.proowner),
              wrapper.prosecdef,
              wrapper.provolatile,
              pg_catalog.pg_get_userbyid(wrapper.proowner)
            FROM pg_catalog.pg_proc helper
            JOIN pg_catalog.pg_namespace helper_ns
              ON helper_ns.oid = helper.pronamespace
            JOIN pg_catalog.pg_proc wrapper
              ON wrapper.proname = 'sjm_c360_speech_readiness_bridge_v1'
            JOIN pg_catalog.pg_namespace wrapper_ns
              ON wrapper_ns.oid = wrapper.pronamespace
            WHERE helper_ns.nspname = 'sjm_ops'
              AND helper.proname = 'c360_speech_readiness_for_executor_v1'
              AND wrapper_ns.nspname = 'public'
            """
        ).fetchone()
        self.assertEqual(row, (True, "s", "postgres", False, "s", "postgres"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
