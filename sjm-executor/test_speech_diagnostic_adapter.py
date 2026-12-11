"""Offline compatibility tests; no browser, network, consent or portal calls."""
import sys
import types
import unittest

# Import the real applicant module without making a browser available.
if "playwright.sync_api" not in sys.modules:
    _playwright = types.ModuleType("playwright")
    _sync_api = types.ModuleType("playwright.sync_api")

    def _browser_forbidden(*args, **kwargs):
        raise AssertionError("browser_forbidden_in_offline_compatibility_test")

    _sync_api.sync_playwright = _browser_forbidden
    _sync_api.TimeoutError = TimeoutError
    _playwright.sync_api = _sync_api
    sys.modules["playwright"] = _playwright
    sys.modules["playwright.sync_api"] = _sync_api

import applicant
from authorization_gate import load_shared_speech_fixture
from speech_diagnostic_adapter import prepare_handoff_from_speech_diagnostic

FIXTURE = load_shared_speech_fixture()


def good_probe():
    return {
        "form_url": FIXTURE["application_url"],
        "offline": True,
        "form_schema_verified": True,
        "required_fields": ["name", "email", "consent"],
        "verified_fields": ["name", "email"],
        "verified_form_fields": [dict(row) for row in FIXTURE["form_fields"]],
        "stop_reason": "owner_consent_required",
        "ready_to_submit": False,
        "consent_touched": False,
        "submit_clicked": False,
        "submitted": False,
        "external_submission": False,
    }


def handoff(probe=None, **overrides):
    args = {
        "fixture_id": FIXTURE["fixture_id"],
        "case_key": FIXTURE["case_key"],
        "application_url": FIXTURE["application_url"],
    }
    args.update(overrides)
    return prepare_handoff_from_speech_diagnostic(
        good_probe() if probe is None else probe, **args
    )


class SpeechDiagnosticCompatibilityTests(unittest.TestCase):
    def test_exact_observed_offline_form_reaches_owner_gate_only(self):
        result = handoff()
        self.assertEqual(result["status"], "handoff_ready")
        self.assertTrue(result["validated_form"])
        self.assertTrue(result["diagnostic_offline"])
        self.assertTrue(result["observed_schema_matches_shared_fixture"])
        self.assertEqual(result["authorization_gate"]["decision"], "awaiting_owner")
        self.assertEqual(result["authorization_gate"]["required_scopes"], ["terms_or_privacy"])
        self.assertEqual(result["verified_fields"], ["name", "email"])
        self.assertFalse(result["consent_touched"])
        self.assertFalse(result["submit_clicked"])
        self.assertFalse(result["submitted"])
        self.assertFalse(result["external_submission"])

    def test_missing_diagnostic_is_blocked(self):
        result = prepare_handoff_from_speech_diagnostic(
            None,
            fixture_id=FIXTURE["fixture_id"],
            case_key=FIXTURE["case_key"],
            application_url=FIXTURE["application_url"],
        )
        self.assertEqual(result.get("reason"), "diagnostic_missing")

    def test_online_diagnostic_is_blocked(self):
        probe = good_probe()
        probe["offline"] = False
        self.assertEqual(handoff(probe).get("reason"), "diagnostic_not_complete_or_not_fail_closed")

    def test_incomplete_diagnostic_is_blocked(self):
        probe = good_probe()
        probe["stop_reason"] = "diagnostic_error"
        self.assertEqual(handoff(probe).get("reason"), "diagnostic_not_complete_or_not_fail_closed")

    def test_ready_to_submit_true_is_blocked(self):
        probe = good_probe()
        probe["ready_to_submit"] = True
        self.assertEqual(handoff(probe).get("reason"), "diagnostic_not_complete_or_not_fail_closed")

    def test_consent_touch_is_blocked_and_reported(self):
        probe = good_probe()
        probe["consent_touched"] = True
        result = handoff(probe)
        self.assertEqual(result["reason"], "unsafe_diagnostic_transition")
        self.assertTrue(result["consent_touched"])

    def test_submit_click_is_blocked_and_reported(self):
        probe = good_probe()
        probe["submit_clicked"] = True
        result = handoff(probe)
        self.assertEqual(result["reason"], "unsafe_diagnostic_transition")
        self.assertTrue(result["submit_clicked"])

    def test_external_submission_is_blocked_and_reported(self):
        probe = good_probe()
        probe["external_submission"] = True
        result = handoff(probe)
        self.assertEqual(result["reason"], "unsafe_diagnostic_transition")
        self.assertTrue(result["external_submission"])

    def test_submitted_state_is_blocked_and_reported(self):
        probe = good_probe()
        probe["submitted"] = True
        result = handoff(probe)
        self.assertEqual(result["reason"], "unsafe_diagnostic_transition")
        self.assertTrue(result["submitted"])

    def test_real_applicant_diagnostic_finalizer_attaches_non_authorizing_handoff(self):
        result = applicant.finalize_ypai_speech_offline_probe(good_probe())
        handoff_result = result["authorization_handoff"]
        self.assertEqual(handoff_result["status"], "handoff_ready")
        self.assertEqual(handoff_result["authorization_gate"]["decision"], "awaiting_owner")
        self.assertFalse(handoff_result["consent_touched"])
        self.assertFalse(handoff_result["submit_clicked"])
        self.assertFalse(handoff_result["submitted"])
        self.assertFalse(handoff_result["external_submission"])

    def test_diagnostic_finalizer_preserves_unsafe_flags(self):
        probe = good_probe()
        probe["submitted"] = True
        result = applicant.finalize_ypai_speech_offline_probe(probe)
        self.assertTrue(result["submitted"])
        self.assertEqual(
            result["authorization_handoff"]["reason"],
            "unsafe_diagnostic_transition",
        )
        self.assertTrue(result["authorization_handoff"]["submitted"])

    def test_extra_required_field_is_blocked(self):
        probe = good_probe()
        probe["verified_form_fields"].append({
            "name": "phone", "type": "tel", "required": True, "label": "Phone"
        })
        self.assertEqual(handoff(probe).get("reason"), "observed_form_schema_mismatch")

    def test_changed_field_type_is_blocked(self):
        probe = good_probe()
        probe["verified_form_fields"][1]["type"] = "text"
        self.assertEqual(handoff(probe).get("reason"), "observed_form_schema_mismatch")

    def test_changed_consent_label_is_blocked(self):
        probe = good_probe()
        probe["verified_form_fields"][2]["label"] = "I agree to all terms"
        self.assertEqual(handoff(probe).get("reason"), "observed_form_schema_mismatch")

    def test_wrong_case_or_url_is_blocked(self):
        result = handoff(case_key="radar240:synthetic:ypai-speech:wrong-case")
        self.assertEqual(result.get("reason"), "fixture_case_url_mismatch")

    def test_missing_field_metadata_is_blocked(self):
        probe = good_probe()
        probe["verified_form_fields"] = []
        self.assertEqual(handoff(probe).get("reason"), "observed_form_schema_mismatch")


if __name__ == "__main__":
    unittest.main(verbosity=2)
