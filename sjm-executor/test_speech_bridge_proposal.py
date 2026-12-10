"""Static safety checks for the un-applied Speech bridge proposal."""
from pathlib import Path
import re
import unittest

PROPOSAL = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "proposals"
    / "REV240-SPEECH-READINESS-BRIDGE.sql.proposal"
)
SQL = PROPOSAL.read_text(encoding="utf-8")


class SpeechBridgeProposalTests(unittest.TestCase):
    def test_artifact_is_explicitly_proposal_only(self):
        self.assertIn("PROPOSAL ONLY", SQL)
        self.assertIn("DO NOT APPLY", SQL)

    def test_private_bridge_is_stable_security_definer_with_empty_search_path(self):
        self.assertRegex(
            SQL,
            r"FUNCTION\s+sjm_ops\.c360_speech_readiness_for_executor_v1",
        )
        self.assertIn("STABLE", SQL)
        self.assertIn("SECURITY DEFINER", SQL)
        self.assertIn("SET search_path TO ''", SQL)

    def test_secret_and_identity_digest_are_checked(self):
        self.assertIn("vault.decrypted_secrets", SQL)
        self.assertIn("sjm_ypai_submit_token_20261017", SQL)
        self.assertIn("pg_catalog.sha256", SQL)
        self.assertIn("p_identity_digest !~ '^[a-f0-9]{64}$'", SQL)

    def test_only_readiness_core_is_called(self):
        self.assertIn(
            "sjm_ops.radar_ypai_speech_readiness_core_v1(p_identity_digest)",
            SQL,
        )
        self.assertNotIn("radar_ypai_speech_claim_core_v1", SQL)
        self.assertNotRegex(SQL, r"(?im)^\s*(INSERT\s+INTO|UPDATE\s+\w|DELETE\s+FROM)\b")

    def test_public_bridge_is_invoker_and_service_role_scoped(self):
        self.assertIn("FUNCTION public.sjm_c360_speech_readiness_bridge_v1", SQL)
        self.assertIn("SECURITY INVOKER", SQL)
        self.assertEqual(
            len(re.findall(r"(?is)GRANT EXECUTE[\\s\\S]*?TO service_role;", SQL)),
            2,
        )
        self.assertEqual(
            len(re.findall(r"(?is)REVOKE ALL[\\s\\S]*?FROM PUBLIC, anon, authenticated, service_role;", SQL)),
            2,
        )
        self.assertNotRegex(SQL, r"(?i)GRANT\s+.*\bTO\s+(PUBLIC|anon|authenticated)\b")

    def test_envelope_is_explicitly_read_only_and_no_submit(self):
        self.assertIn("'authorized', true", SQL)
        self.assertIn("'read_only', true", SQL)
        self.assertIn("'reservation_performed', false", SQL)
        self.assertIn("'external_submission', false", SQL)
        self.assertIn("'claim_allowed', false", SQL)
        self.assertIn("'submit_allowed', false", SQL)


if __name__ == "__main__":
    unittest.main(verbosity=2)
