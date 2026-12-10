"""Static checks for the isolated Speech receipt writer bridge and proposal."""
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "supabase" / "config.toml"
BRIDGE = ROOT / "supabase" / "functions" / "sjm_c360_speech_official_receipt_writer_v1" / "index.ts"
SQL = ROOT / "sjm-executor" / "sql" / "speech_official_receipt_writer_v1.sql.proposal"
CLAIM_BRIDGE = ROOT / "supabase" / "functions" / "sjm_c360_speech_claim_bridge_v1" / "index.ts"
CLAIM_SQL = ROOT / "sjm-executor" / "sql" / "speech_claim_bridge_v1.sql.proposal""


class SpeechReceiptBridgeConfigTests(unittest.TestCase):
    def test_only_two_writer_functions_have_scoped_gateway_jwt_bypass(self):
        config = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
        self.assertEqual(
            config.get("functions", {}),
            {
                "sjm_c360_official_receipt_writer_v1": {"verify_jwt": False},
                "sjm_c360_speech_official_receipt_writer_v1": {"verify_jwt": False},
                "sjm_c360_speech_claim_bridge_v1": {"verify_jwt": False},
            },
        )

    def test_bridge_authenticates_executor_and_calls_only_speech_rpc(self):
        source = BRIDGE.read_text(encoding="utf-8")
        self.assertIn('if (req.method !== "POST")', source)
        self.assertIn('bearer.startsWith("Bearer ")', source)
        self.assertIn("bearer.length < 32 || bearer.length > 519", source)
        self.assertIn('redirect: "error"', source)
        self.assertIn("sjm_c360_speech_official_receipt_writer_v1", source)
        self.assertIn('Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")', source)
        self.assertIn('Deno.env.get("SUPABASE_URL")', source)
        self.assertIn("writer_outcome_uncertain_no_retry", source)
        self.assertIn('payload.case_key !== "radar3:employment:ypai-conversational-speech-contributor-co-20261125"', source)
        self.assertNotIn("sjm_c360_official_receipt_writer_v1", source)
        self.assertNotIn("console.log", source)
        self.assertNotIn("console.error", source)


    def test_claim_bridge_is_reservation_only_and_calls_existing_core(self):
        edge = CLAIM_BRIDGE.read_text(encoding="utf-8")
        sql = CLAIM_SQL.read_text(encoding="utf-8")
        self.assertIn("sjm_c360_speech_claim_bridge_v1", edge)
        self.assertIn("identity_digest", edge)
        self.assertIn("sjm_c360_speech_claim_bridge_v1", sql)
        self.assertIn("sjm_ops.radar_ypai_speech_claim_core_v1", sql)
        self.assertNotIn("INSERT INTO sjm_ops.application_submission_claims_v1", sql)
        self.assertNotIn("sjm_c360_official_receipt_writer_v1", edge)
        self.assertNotIn("sjm_c360_official_receipt_writer_v1", sql)
        self.assertIn("'submit_allowed',false", sql)
        self.assertIn("'external_submission',false", sql)
        self.assertIn("'live_form_review_required',true", sql)
        self.assertIn("speech_claim_core_execution_failed_no_reservation", sql)
        self.assertIn("SECURITY DEFINER", sql)
        self.assertIn("SET search_path TO ''", sql)
        self.assertIn("GRANT EXECUTE ON FUNCTION public.sjm_c360_speech_claim_bridge_v1", sql)
        self.assertIn("claim_outcome_uncertain_no_retry", edge)

    def test_proposal_is_speech_only_and_never_creates_claims_or_submits(self):
        source = SQL.read_text(encoding="utf-8")
        self.assertIn("official_application_speech_receipt_evidence_v1", source)
        self.assertIn("sjm_c360_speech_official_receipt_writer_v1", source)
        self.assertNotIn("radar_ypai_speech_claim_core_v1", source)
        self.assertNotIn("INSERT INTO sjm_ops.application_submission_claims_v1", source)
        self.assertNotIn("sjm_ops.official_application_receipt_evidence_v1", source)
        self.assertIn("FROM PUBLIC, anon, authenticated, service_role", source)
        self.assertIn("GRANT EXECUTE ON FUNCTION public.sjm_c360_speech_official_receipt_writer_v1", source)
        self.assertIn("SECURITY DEFINER", source)
        self.assertIn("SET search_path TO ''", source)
        self.assertIn("receipt_verified", source)
        self.assertNotIn("external_submission", source)
        self.assertIn("DO NOT APPLY", source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
