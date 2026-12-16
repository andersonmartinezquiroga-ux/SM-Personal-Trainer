import unittest
from dataclasses import dataclass
from private_motor_route import (
    TrustedAgeGate, select_qwen_local, invoke_qwen_local_once,
    invoke_existing_gemini_synthetic_once,
)

@dataclass
class FakeAdapter:
    name: str
    verified_free: bool
    external: bool
    response: str = "OK"
    calls: int = 0
    def invoke(self, role, prompt):
        self.calls += 1
        if self.response == "RAISE":
            raise RuntimeError("synthetic failure")
        return self.response

class PrivateMotorRouteTests(unittest.TestCase):
    def test_qwen_explicitly_selected_ahead_of_remote_adapters(self):
        groq = FakeAdapter("groq:model", True, True)
        qwen = FakeAdapter("local:qwen-4b", True, False)
        self.assertEqual(select_qwen_local([groq, qwen]), (qwen,))
        result = invoke_qwen_local_once([groq, qwen], "ingeniero", "prueba")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(qwen.calls, 1)
        self.assertEqual(groq.calls, 0)
        self.assertFalse(result["external"])

    def test_qwen_failure_has_no_remote_fallback(self):
        groq = FakeAdapter("groq:model", True, True)
        qwen = FakeAdapter("local:qwen-4b", True, False, "RAISE")
        result = invoke_qwen_local_once([groq, qwen], "ingeniero", "prueba")
        self.assertEqual(result["reason"], "local_qwen_failed_no_fallback")
        self.assertEqual(groq.calls, 0)

    def test_unverified_or_nonlocal_qwen_is_rejected(self):
        self.assertEqual(select_qwen_local([FakeAdapter("local:qwen", False, False)]), ())
        self.assertEqual(select_qwen_local([FakeAdapter("local:qwen", True, True)]), ())

    def test_gemini_requires_trusted_age_and_free_verification(self):
        gemini = FakeAdapter("gemini-synthetic", True, True)
        prompt = "Responde solamente: prueba sintética Gemini gratuita."
        self.assertEqual(invoke_existing_gemini_synthetic_once(gemini, prompt, True, free_verified=True)["reason"], "trusted_18_plus_gate_required")
        gate = TrustedAgeGate(True, "trusted-server:account-age-check")
        self.assertEqual(invoke_existing_gemini_synthetic_once(gemini, prompt, gate, free_verified=False)["reason"], "free_tier_not_verified")
        self.assertEqual(gemini.calls, 0)

    def test_gemini_existing_adapter_invoked_once_only(self):
        gemini = FakeAdapter("gemini-synthetic", True, True)
        gate = TrustedAgeGate(True, "trusted-server:account-age-check")
        result = invoke_existing_gemini_synthetic_once(gemini, "Responde solamente: prueba sintética Gemini gratuita.", gate, free_verified=True)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(gemini.calls, 1)
        self.assertEqual(result["attempts"], 1)

    def test_wrong_prompt_or_missing_adapter_never_invokes(self):
        gate = TrustedAgeGate(True, "trusted-server:account-age-check")
        gemini = FakeAdapter("gemini-synthetic", True, True)
        self.assertEqual(invoke_existing_gemini_synthetic_once(gemini, "hola", gate, free_verified=True)["attempts"], 0)
        self.assertEqual(invoke_existing_gemini_synthetic_once(None, "Responde solamente: prueba sintética Gemini gratuita.", gate, free_verified=True)["reason"], "existing_gemini_adapter_not_found")
        self.assertEqual(gemini.calls, 0)

if __name__ == "__main__":
    unittest.main()
