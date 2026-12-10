"""Unit tests for role-specific YPAI safety gates; NEVER contacts YPAI."""
import unittest
from unittest.mock import Mock, patch

from submit_ypai import (
    clean_person, validate_role_request, role_url, YPAI_URL, ROLE_CONFIG,
    MotionSubmissionGuardRejected, authorize_and_click_motion_once,
    verified_submit_endpoint,
)

class YpaiGateTests(unittest.TestCase):
    def test_old_data_target_is_stable_and_locked(self):
        self.assertEqual(
            YPAI_URL,
            "https://freelancer.ypai.ai/jobs/openings/data-annotator-co",
        )
        self.assertTrue(ROLE_CONFIG["data-annotator-co"]["already_submitted"])

    def test_valid_consent(self):
        self.assertEqual(
            clean_person("Test Person", "test@example.invalid", "Colombia", True, True),
            ("Test Person", "test@example.invalid"),
        )

    def test_all_historically_submitted_roles_are_locked(self):
        case_keys = {
            "data-annotator-co": "radar:commercial:ingresos-ypai-data-annotator-co-20261016",
            "text-annotator-co": "radar:commercial:ingresos-ypai-text-annotator-co-20261016",
            "model-evaluator-co": "radar:commercial:ingresos-ypai-model-evaluator-co-20261016",
            "pose-keypoint-annotator-co": "radar:commercial:ingresos-ypai-pose-keypoint-co-20261016",
        }
        for slug, key in case_keys.items():
            with self.subTest(role=slug):
                self.assertTrue(ROLE_CONFIG[slug]["already_submitted"])
                with self.assertRaisesRegex(ValueError, "application_already_submitted"):
                    validate_role_request(slug, key)

    def test_role_case_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            validate_role_request(
                "text-annotator-co",
                "radar:commercial:ingresos-ypai-model-evaluator-co-20261016",
            )

    def test_already_submitted_data_role_rejected(self):
        with self.assertRaises(ValueError):
            validate_role_request(
                "data-annotator-co",
                "radar:commercial:ingresos-ypai-data-annotator-co-20261016",
            )

    def test_speech_case_is_not_routable_through_motion_runner(self):
        speech_slug = "conversational-speech-contributor-co"
        speech_case = (
            "radar3:employment:ypai-conversational-speech-contributor-co-20261125"
        )
        self.assertNotIn(speech_slug, ROLE_CONFIG)
        with self.assertRaisesRegex(ValueError, "role_not_allowlisted"):
            validate_role_request(speech_slug, speech_case)
        with self.assertRaisesRegex(ValueError, "role_not_allowlisted"):
            role_url(speech_slug)
        # The submit endpoint guard rejects non-Motion roles before reading
        # any environment variable or making a network request.
        with self.assertRaisesRegex(ValueError, "role_submission_disabled"):
            verified_submit_endpoint(speech_slug)

    def test_unknown_role_rejected(self):
        with self.assertRaises(ValueError):
            role_url("arbitrary-role")

    def test_wrong_country_rejected(self):
        with self.assertRaises(ValueError):
            clean_person("Test Person", "test@example.invalid", "USA", True, True)

    def test_missing_privacy_consent_rejected(self):
        with self.assertRaises(ValueError):
            clean_person("Test Person", "test@example.invalid", "Colombia", False, True)

    def test_missing_terms_rejected(self):
        with self.assertRaises(ValueError):
            clean_person("Test Person", "test@example.invalid", "Colombia", True, False)

    def test_empty_email_rejected(self):
        with self.assertRaises(ValueError):
            clean_person("Test Person", "", "Colombia", True, True)

class YpaiFinalExecutorGuardTests(unittest.TestCase):
    def test_final_guard_orders_fresh_readiness_claim_then_click(self):
        events = []

        def readiness(name, email):
            events.append("fresh_authorization")

        def reserve():
            events.append("durable_claim")
            return "00000000-0000-4000-8000-000000000001"

        recorded_claims = []

        def record_claim(claim_id):
            events.append("record_claim")
            recorded_claims.append(claim_id)

        def click():
            events.append("single_click")

        with patch("submit_ypai.motion_readiness_before_browser", side_effect=readiness), \
             patch("submit_ypai.reserve_motion_once", side_effect=reserve):
            claim_id = authorize_and_click_motion_once(
                "Example Person", "example@example.invalid", record_claim, click
            )

        self.assertEqual(claim_id, "00000000-0000-4000-8000-000000000001")
        self.assertEqual(recorded_claims, [claim_id])
        self.assertEqual(
            events, ["fresh_authorization", "durable_claim", "record_claim", "single_click"]
        )

    def test_missing_case_specific_authorization_blocks_before_claim_and_click(self):
        click = Mock()
        record_claim = Mock()
        with patch(
            "submit_ypai.motion_readiness_before_browser",
            side_effect=ValueError("owner_reviewed_exact_final_form_preflight_required"),
        ), patch("submit_ypai.reserve_motion_once") as reserve:
            with self.assertRaises(MotionSubmissionGuardRejected) as caught:
                authorize_and_click_motion_once(
                    "Example Person", "example@example.invalid", record_claim, click
                )

        self.assertEqual(caught.exception.stage, "readiness")
        reserve.assert_not_called()
        record_claim.assert_not_called()
        click.assert_not_called()

    def test_zero_cost_gate_denial_blocks_click(self):
        click = Mock()
        record_claim = Mock()
        with patch("submit_ypai.motion_readiness_before_browser"), patch(
            "submit_ypai.reserve_motion_once",
            side_effect=ValueError("claim_denied_or_uncertain_no_retry"),
        ) as reserve:
            with self.assertRaises(MotionSubmissionGuardRejected) as caught:
                authorize_and_click_motion_once(
                    "Example Person", "example@example.invalid", record_claim, click
                )

        self.assertEqual(caught.exception.stage, "claim")
        reserve.assert_called_once_with()
        record_claim.assert_not_called()
        click.assert_not_called()

    def test_existing_claim_rejects_second_attempt_without_retry_click(self):
        click = Mock()
        record_claim = Mock()
        reserve = Mock(side_effect=[
            "00000000-0000-4000-8000-000000000001",
            ValueError("claim_denied_or_uncertain_no_retry"),
        ])
        with patch("submit_ypai.motion_readiness_before_browser") as readiness, patch(
            "submit_ypai.reserve_motion_once", reserve
        ):
            first_claim = authorize_and_click_motion_once(
                "Example Person", "example@example.invalid", record_claim, click
            )
            with self.assertRaises(MotionSubmissionGuardRejected) as caught:
                authorize_and_click_motion_once(
                    "Example Person", "example@example.invalid", record_claim, click
                )

        self.assertEqual(first_claim, "00000000-0000-4000-8000-000000000001")
        self.assertEqual(caught.exception.stage, "claim")
        self.assertEqual(readiness.call_count, 2)
        self.assertEqual(reserve.call_count, 2)
        record_claim.assert_called_once_with(first_claim)
        click.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
