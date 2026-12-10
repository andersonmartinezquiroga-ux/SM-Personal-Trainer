"""Offline tests for the proposed Speech read-only readiness envelope."""
import sys
import unittest
import types

# No external network or portal/browser access. The only permitted socket
# destination is the disposable PostgreSQL service on loopback in CI.
_ALLOWED_LOOPBACK = {"127.0.0.1", "localhost", "::1"}

def _deny_network(event, args):
    if event == "socket.getaddrinfo":
        host = args[0] if args else None
        if host in _ALLOWED_LOOPBACK:
            return
        raise AssertionError("external_network_forbidden_in_readiness_contract_tests")
    if event == "socket.connect":
        address = args[1] if len(args) > 1 else None
        if isinstance(address, tuple) and address and address[0] in _ALLOWED_LOOPBACK:
            return
        raise AssertionError("non_loopback_network_forbidden_in_readiness_contract_tests")
    if event == "socket.sendto":
        address = args[1] if len(args) > 1 else None
        if isinstance(address, tuple) and address and address[0] in _ALLOWED_LOOPBACK:
            return
        raise AssertionError("non_loopback_network_forbidden_in_readiness_contract_tests")

sys.addaudithook(_deny_network)

from speech_readiness_contract import (
    CONTRACT,
    SOURCE_FUNCTION,
    PRODUCTION_CASE_KEY,
    PRODUCTION_URL,
    SYNTHETIC_FIXTURE_CASE_KEY,
    MOTION_CASE_KEY,
    MOTION_URL,
    validate_speech_readiness_envelope,
    _TRUE_CORE_FLAGS,
    _FALSE_CORE_FLAGS,
)


def valid_core():
    core = {
        "case_key": PRODUCTION_CASE_KEY,
        "official_url": PRODUCTION_URL,
        "safe_to_submit": True,
        "reserved": False,
        "external_submission": False,
    }
    core.update({key: True for key in _TRUE_CORE_FLAGS})
    core.update({key: False for key in _FALSE_CORE_FLAGS})
    return core


def valid_envelope():
    return {
        "contract": CONTRACT,
        "source_function": SOURCE_FUNCTION,
        "authorized": True,
        "read_only": True,
        "reservation_performed": False,
        "external_submission": False,
        "claim_allowed": False,
        "submit_allowed": False,
        "readiness": valid_core(),
    }


class SpeechReadinessContractTests(unittest.TestCase):
    def assert_denied(self, envelope, reason):
        result = validate_speech_readiness_envelope(envelope)
        self.assertEqual(result["decision"], "deny")
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["reason"], reason)
        self.assertFalse(result["readiness_verified"])
        self.assertFalse(result["reservation_performed"])
        self.assertFalse(result["external_submission"])
        self.assertFalse(result["claim_allowed"])
        self.assertFalse(result["submit_allowed"])

    def test_exact_production_speech_core_passes_read_only_only(self):
        result = validate_speech_readiness_envelope(valid_envelope())
        self.assertEqual(result["decision"], "preflight_passed_no_reservation")
        self.assertEqual(result["status"], "readiness_verified")
        self.assertTrue(result["readiness_verified"])
        self.assertFalse(result["reservation_performed"])
        self.assertFalse(result["external_submission"])
        self.assertFalse(result["claim_allowed"])
        self.assertFalse(result["submit_allowed"])
        self.assertNotIn("claim_id", result)

    def test_shared_synthetic_fixture_case_is_not_production_case(self):
        envelope = valid_envelope()
        envelope["readiness"]["case_key"] = SYNTHETIC_FIXTURE_CASE_KEY
        self.assert_denied(envelope, "production_case_url_mismatch")

    def test_motion_case_and_url_are_not_speech(self):
        envelope = valid_envelope()
        envelope["readiness"]["case_key"] = MOTION_CASE_KEY
        envelope["readiness"]["official_url"] = MOTION_URL
        self.assert_denied(envelope, "production_case_url_mismatch")

    def test_speech_case_with_motion_url_is_denied(self):
        envelope = valid_envelope()
        envelope["readiness"]["official_url"] = MOTION_URL
        self.assert_denied(envelope, "production_case_url_mismatch")

    def test_motion_case_with_speech_url_is_denied(self):
        envelope = valid_envelope()
        envelope["readiness"]["case_key"] = MOTION_CASE_KEY
        self.assert_denied(envelope, "production_case_url_mismatch")

    def test_unknown_contract_is_denied(self):
        envelope = valid_envelope()
        envelope["contract"] = "SJM-REV240-MOTION/1"
        self.assert_denied(envelope, "contract_mismatch")

    def test_wrong_source_function_is_denied(self):
        envelope = valid_envelope()
        envelope["source_function"] = "sjm_ops.radar_ypai_speech_claim_core_v1"
        self.assert_denied(envelope, "source_function_mismatch")

    def test_unauthorized_executor_is_denied(self):
        envelope = valid_envelope()
        envelope["authorized"] = False
        self.assert_denied(envelope, "executor_not_authorized")

    def test_missing_executor_authorization_is_denied(self):
        envelope = valid_envelope()
        del envelope["authorized"]
        self.assert_denied(envelope, "executor_not_authorized")

    def test_string_true_is_not_executor_authorization(self):
        envelope = valid_envelope()
        envelope["authorized"] = "true"
        self.assert_denied(envelope, "executor_not_authorized")

    def test_non_read_only_envelope_is_denied(self):
        envelope = valid_envelope()
        envelope["read_only"] = False
        self.assert_denied(envelope, "read_only_not_verified")

    def test_reservation_side_effect_is_denied(self):
        envelope = valid_envelope()
        envelope["reservation_performed"] = True
        self.assert_denied(envelope, "reservation_side_effect_detected")

    def test_external_submission_is_denied(self):
        envelope = valid_envelope()
        envelope["external_submission"] = True
        self.assert_denied(envelope, "external_submission_detected")

    def test_missing_claim_permission_flag_is_denied(self):
        envelope = valid_envelope()
        del envelope["claim_allowed"]
        self.assert_denied(envelope, "claim_permission_not_disabled")

    def test_true_claim_permission_flag_is_denied(self):
        envelope = valid_envelope()
        envelope["claim_allowed"] = True
        self.assert_denied(envelope, "claim_permission_not_disabled")

    def test_missing_submit_permission_flag_is_denied(self):
        envelope = valid_envelope()
        del envelope["submit_allowed"]
        self.assert_denied(envelope, "submit_permission_not_disabled")

    def test_true_submit_permission_flag_is_denied(self):
        envelope = valid_envelope()
        envelope["submit_allowed"] = True
        self.assert_denied(envelope, "submit_permission_not_disabled")

    def test_claim_id_is_denied_even_when_other_flags_pass(self):
        envelope = valid_envelope()
        envelope["claim_id"] = "synthetic-claim"
        self.assert_denied(envelope, "claim_identifier_must_not_exist")

    def test_missing_readiness_payload_is_denied(self):
        envelope = valid_envelope()
        del envelope["readiness"]
        self.assert_denied(envelope, "readiness_payload_missing")

    def test_core_reservation_is_denied(self):
        envelope = valid_envelope()
        envelope["readiness"]["reserved"] = True
        self.assert_denied(envelope, "core_reservation_side_effect_detected")

    def test_core_external_submission_is_denied(self):
        envelope = valid_envelope()
        envelope["readiness"]["external_submission"] = True
        self.assert_denied(envelope, "core_external_submission_detected")

    def test_core_claim_id_is_denied(self):
        envelope = valid_envelope()
        envelope["readiness"]["claim_id"] = "synthetic-claim"
        self.assert_denied(envelope, "core_claim_identifier_must_not_exist")

    def test_safe_to_submit_false_is_denied(self):
        envelope = valid_envelope()
        envelope["readiness"]["safe_to_submit"] = False
        result = validate_speech_readiness_envelope(envelope)
        self.assertEqual(result["reason"], "readiness_gate_denied")
        self.assertIn("safe_to_submit", result["failed_checks"])
        self.assertFalse(result["claim_allowed"])
        self.assertFalse(result["submit_allowed"])

    def test_every_positive_core_flag_is_mandatory(self):
        for flag in _TRUE_CORE_FLAGS:
            with self.subTest(flag=flag):
                envelope = valid_envelope()
                envelope["readiness"][flag] = False
                result = validate_speech_readiness_envelope(envelope)
                expected_reason = {
                    "reserved": "core_reservation_side_effect_detected",
                    "external_submission": "core_external_submission_detected",
                }.get(flag, "readiness_gate_denied")
                self.assertEqual(result["reason"], expected_reason)
                if expected_reason == "readiness_gate_denied":
                    self.assertIn(flag, result["failed_checks"])
                self.assertFalse(result["claim_allowed"])
                self.assertFalse(result["submit_allowed"])

    def test_every_negative_core_flag_must_remain_false(self):
        for flag in _FALSE_CORE_FLAGS:
            with self.subTest(flag=flag):
                envelope = valid_envelope()
                envelope["readiness"][flag] = True
                result = validate_speech_readiness_envelope(envelope)
                expected_reason = {
                    "reserved": "core_reservation_side_effect_detected",
                    "external_submission": "core_external_submission_detected",
                }.get(flag, "readiness_gate_denied")
                self.assertEqual(result["reason"], expected_reason)
                if expected_reason == "readiness_gate_denied":
                    self.assertIn(flag, result["failed_checks"])
                self.assertFalse(result["claim_allowed"])
                self.assertFalse(result["submit_allowed"])

    def test_missing_boolean_is_fail_closed(self):
        envelope = valid_envelope()
        del envelope["readiness"]["zero_cost_verified"]
        result = validate_speech_readiness_envelope(envelope)
        self.assertEqual(result["reason"], "core_boolean_contract_incomplete")
        self.assertIn("zero_cost_verified", result["failed_checks"])

    def test_null_is_not_accepted_as_false(self):
        envelope = valid_envelope()
        envelope["readiness"]["duplicate_or_claim"] = None
        result = validate_speech_readiness_envelope(envelope)
        self.assertEqual(result["reason"], "core_boolean_contract_incomplete")

    def test_non_object_input_is_denied(self):
        self.assert_denied(None, "invalid_envelope")


if __name__ == "__main__":
    unittest.main(verbosity=2)
