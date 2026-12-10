"""Offline tests for the one-shot Speech read-only RPC adapter."""
import unittest

from speech_readiness_client import (
    RPC_FUNCTION,
    make_supabase_rpc_call_once,
    speech_readiness_preflight_once,
)
from speech_readiness_contract import (
    CONTRACT,
    SOURCE_FUNCTION,
    PRODUCTION_CASE_KEY,
    PRODUCTION_URL,
    _TRUE_CORE_FLAGS,
    _FALSE_CORE_FLAGS,
)


SECRET = "SPEECH_SERVER_SECRET_FOR_TESTS_0123456789"
DIGEST = "b" * 64


def valid_envelope():
    core = {
        "case_key": PRODUCTION_CASE_KEY,
        "official_url": PRODUCTION_URL,
        "safe_to_submit": True,
        "reserved": False,
        "external_submission": False,
    }
    core.update({key: True for key in _TRUE_CORE_FLAGS})
    core.update({key: False for key in _FALSE_CORE_FLAGS})
    return {
        "contract": CONTRACT,
        "source_function": SOURCE_FUNCTION,
        "authorized": True,
        "read_only": True,
        "reservation_performed": False,
        "external_submission": False,
        "claim_allowed": False,
        "submit_allowed": False,
        "readiness": core,
    }


class SpeechReadinessClientTests(unittest.TestCase):
    def test_calls_only_exact_rpc_once_with_digest_and_secret(self):
        calls = []

        def rpc_once(function_name, params):
            calls.append((function_name, params))
            return valid_envelope()

        result = speech_readiness_preflight_once(rpc_once, DIGEST, SECRET)

        self.assertEqual(result["decision"], "preflight_passed_no_reservation")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], RPC_FUNCTION)
        self.assertEqual(set(calls[0][1]), {"p_secret", "p_identity_digest"})
        self.assertEqual(calls[0][1]["p_secret"], SECRET)
        self.assertEqual(calls[0][1]["p_identity_digest"], DIGEST)
        self.assertFalse(result["claim_allowed"])
        self.assertFalse(result["submit_allowed"])

    def test_supabase_adapter_executes_exact_rpc_once_and_unwraps_data(self):
        calls = []

        class FakeBuilder:
            def execute(self):
                calls.append("execute")
                return type("Response", (), {"data": valid_envelope(), "error": None})()

        class FakeSupabaseClient:
            def rpc(self, function_name, params):
                calls.append((function_name, params))
                return FakeBuilder()

        rpc_once = make_supabase_rpc_call_once(FakeSupabaseClient())
        result = speech_readiness_preflight_once(rpc_once, DIGEST, SECRET)

        self.assertEqual(result["decision"], "preflight_passed_no_reservation")
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][0], RPC_FUNCTION)
        self.assertEqual(set(calls[0][1]), {"p_secret", "p_identity_digest"})
        self.assertEqual(calls[1], "execute")

    def test_supabase_adapter_rejects_other_function_and_extra_params(self):
        calls = []

        class FakeSupabaseClient:
            def rpc(self, function_name, params):
                calls.append((function_name, params))
                return type("Builder", (), {"execute": lambda self: None})()

        rpc_once = make_supabase_rpc_call_once(FakeSupabaseClient())
        with self.assertRaisesRegex(ValueError, "speech_rpc_function_not_allowlisted"):
            rpc_once("sjm_ops.radar_ypai_speech_claim_core_v1", {})
        with self.assertRaisesRegex(ValueError, "speech_rpc_parameters_not_allowlisted"):
            rpc_once(RPC_FUNCTION, {"p_secret": SECRET, "p_identity_digest": DIGEST, "case_key": "x"})
        self.assertEqual(calls, [])

    def test_supabase_adapter_propagates_rpc_error_to_fail_closed_caller(self):
        calls = []

        class FakeBuilder:
            def execute(self):
                calls.append("execute")
                return type("Response", (), {"data": None, "error": "synthetic error"})()

        class FakeSupabaseClient:
            def rpc(self, function_name, params):
                calls.append(function_name)
                return FakeBuilder()

        rpc_once = make_supabase_rpc_call_once(FakeSupabaseClient())
        result = speech_readiness_preflight_once(rpc_once, DIGEST, SECRET)
        self.assertEqual(result["reason"], "readiness_rpc_unavailable_no_retry")
        self.assertEqual(calls, [RPC_FUNCTION, "execute"])

    def test_invalid_digest_never_calls_transport(self):
        calls = []
        result = speech_readiness_preflight_once(
            lambda *args: calls.append(args),
            "not-a-digest",
            SECRET,
        )
        self.assertEqual(result["reason"], "identity_digest_invalid")
        self.assertEqual(calls, [])
        self.assertFalse(result["claim_allowed"])
        self.assertFalse(result["submit_allowed"])

    def test_missing_or_short_secret_never_calls_transport(self):
        calls = []
        result = speech_readiness_preflight_once(
            lambda *args: calls.append(args),
            DIGEST,
            "short",
        )
        self.assertEqual(result["reason"], "server_credential_unavailable")
        self.assertEqual(calls, [])

    def test_transport_exception_is_terminal_and_not_retried(self):
        calls = []

        def unavailable(*args):
            calls.append(args)
            raise TimeoutError("synthetic timeout")

        result = speech_readiness_preflight_once(unavailable, DIGEST, SECRET)
        self.assertEqual(result["reason"], "readiness_rpc_unavailable_no_retry")
        self.assertEqual(len(calls), 1)
        self.assertFalse(result["claim_allowed"])
        self.assertFalse(result["submit_allowed"])

    def test_wrong_case_or_unapproved_envelope_is_blocked(self):
        def wrong_case(*args):
            envelope = valid_envelope()
            envelope["readiness"]["case_key"] = "radar240:synthetic:ypai-speech:shared-001"
            return envelope

        result = speech_readiness_preflight_once(wrong_case, DIGEST, SECRET)
        self.assertEqual(result["reason"], "production_case_url_mismatch")
        self.assertFalse(result["claim_allowed"])
        self.assertFalse(result["submit_allowed"])

    def test_transport_cannot_enable_claim_or_submit(self):
        for field in ("claim_allowed", "submit_allowed"):
            with self.subTest(field=field):
                def unsafe(*args):
                    envelope = valid_envelope()
                    envelope[field] = True
                    return envelope

                result = speech_readiness_preflight_once(unsafe, DIGEST, SECRET)
                expected = (
                    "claim_permission_not_disabled"
                    if field == "claim_allowed"
                    else "submit_permission_not_disabled"
                )
                self.assertEqual(result["reason"], expected)
                self.assertFalse(result["claim_allowed"])
                self.assertFalse(result["submit_allowed"])

    def test_no_personal_identity_fields_are_sent(self):
        captured = {}

        def rpc_once(function_name, params):
            captured["params"] = params
            return valid_envelope()

        speech_readiness_preflight_once(rpc_once, DIGEST, SECRET)
        self.assertEqual(set(captured["params"]), {"p_secret", "p_identity_digest"})
        serialized = repr(captured["params"]).lower()
        for forbidden in ("name", "email", "phone", "full_name"):
            self.assertNotIn(forbidden, serialized)


if __name__ == "__main__":
    unittest.main(verbosity=2)
