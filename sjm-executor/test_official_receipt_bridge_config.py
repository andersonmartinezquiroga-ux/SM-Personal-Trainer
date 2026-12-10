"""Static safety checks for the Supabase private receipt-writer bridge."""
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "supabase" / "config.toml"
BRIDGE = ROOT / "supabase" / "functions" / "sjm_c360_official_receipt_writer_v1" / "index.ts"


class OfficialReceiptBridgeConfigTests(unittest.TestCase):
    def test_only_receipt_writer_disables_supabase_gateway_jwt(self):
        config = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
        functions = config.get("functions", {})
        self.assertEqual(
            functions,
            {"sjm_c360_official_receipt_writer_v1": {"verify_jwt": False}},
        )

    def test_bridge_requires_executor_bearer_and_posts_only_to_private_rpc(self):
        source = BRIDGE.read_text(encoding="utf-8")
        self.assertIn('if (req.method !== "POST")', source)
        self.assertIn('bearer.startsWith("Bearer ")', source)
        self.assertIn("bearer.length < 32 || bearer.length > 519", source)
        self.assertIn('redirect: "error"', source)
        self.assertIn('p_secret: bearer.slice(7), p_payload: payload', source)
        self.assertIn('Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")', source)
        self.assertIn('Deno.env.get("SUPABASE_URL")', source)
        self.assertIn("writer_outcome_uncertain_no_retry", source)
        self.assertNotIn("console.log", source)
        self.assertNotIn("console.error", source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
