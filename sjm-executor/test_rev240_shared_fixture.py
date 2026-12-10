"""REV240 shared Speech fixture -> authorization gate contract tests.

Pure offline integration tests. No browser, network, consent click, submit, or receipt write.
"""
import unittest

from authorization_gate import (
    load_shared_speech_fixture,
    prepare_ypai_speech_authorization_handoff,
    shared_speech_fixture_digest,
)


class SharedYPAISpeechAuthorizationHandoffTests(unittest.TestCase):
    def setUp(self):
        self.fixture = load_shared_speech_fixture()

    def _handoff(self, **overrides):
        args = {
            "fixture_id": self.fixture["fixture_id"],
            "case_key": self.fixture["case_key"],
            "application_url": self.fixture["application_url"],
            "fields": self.fixture["form_fields"],
        }
        args.update(overrides)
        return prepare_ypai_speech_authorization_handoff(**args)

    def test_one_shared_fixture_hands_validated_adapter_form_to_owner_gate(self):
        self.assertEqual(self.fixture["consumers"], [7, 9, 10])
        self.assertEqual(shared_speech_fixture_digest(), "fbb1c2dc1dc837ebc500807111cd42652dd06d69b251af38fbf72471cc78a639")
        result = self._handoff()
        self.assertEqual(result["status"], "handoff_ready")
        self.assertEqual(result["fixture_sha256"], "fbb1c2dc1dc837ebc500807111cd42652dd06d69b251af38fbf72471cc78a639")
        self.assertTrue(result["validated_form"])
        self.assertEqual(result["authorization_gate"]["state"], "owner_authorization_required")
        self.assertEqual(result["authorization_gate"]["decision"], "awaiting_owner")
        self.assertEqual(result["authorization_gate"]["required_scopes"], ["terms_or_privacy"])
        self.assertEqual(result["form_schema"]["required_fields"], ["name", "email", "consent"])
        self.assertEqual(result["form_schema"]["optional_fields"], ["cv"])
        self.assertFalse(result["consent_touched"])
        self.assertFalse(result["submit_clicked"])
        self.assertFalse(result["submitted"])
        self.assertFalse(result["external_submission"])

    def test_added_field_blocks_handoff(self):
        changed = list(self.fixture["form_fields"]) + [
            {"name": "phone", "type": "tel", "required": True, "label": "Phone"}
        ]
        result = self._handoff(fields=changed)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["reason"], "form_schema_mismatch")
        self.assertFalse(result["submit_clicked"])
        self.assertFalse(result["external_submission"])

    def test_wrong_case_or_url_blocks_handoff(self):
        for key, value in (
            ("case_key", "radar240:synthetic:ypai-video:wrong-case"),
            ("application_url", "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-us"),
        ):
            with self.subTest(key=key):
                result = self._handoff(**{key: value})
                self.assertEqual(result["status"], "blocked")
                self.assertEqual(result["reason"], "fixture_case_url_mismatch")
                self.assertFalse(result["submit_clicked"])

    def test_gate_rejects_consent_or_submit_activity(self):
        for key in ("consent_touched", "submit_clicked", "submitted"):
            with self.subTest(key=key):
                result = self._handoff(**{key: True})
                self.assertEqual(result["status"], "blocked")
                self.assertEqual(result["reason"], "unsafe_transition_attempt")
                self.assertFalse(result["external_submission"])


if __name__ == "__main__":
    unittest.main()
