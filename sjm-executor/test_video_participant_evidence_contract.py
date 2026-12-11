"""Offline tests for YPAI Spanish video public facts and material terms."""
import sys
import unittest

def _deny_network(event, args):
    if event in {"socket.getaddrinfo", "socket.connect", "socket.sendto"}:
        raise AssertionError("network_forbidden_in_video_evidence_contract_tests")

sys.addaudithook(_deny_network)

from video_participant_evidence_contract import (
    CONTRACT,
    CASE_KEY,
    OFFICIAL_URL,
    TERMS_URL,
    PRIVACY_URL,
    REGISTRY_URL,
    validate_public_evidence_packet,
)


def valid_packet():
    return {
        "contract": CONTRACT,
        "case_key": CASE_KEY,
        "official_url": OFFICIAL_URL,
        "application_open": True,
        "country_colombia_supported": True,
        "online_service_supported": True,
        "spanish_language_supported": True,
        "vacancy_no_fee_to_applicant": True,
        "mandatory_upfront_fee": False,
        "company_registration_verified": True,
        "typical_pay_min_cop": 25000,
        "typical_pay_max_cop": 35000,
        "payment_methods": ["PayPal", "Wise", "bank transfer"],
        "minimum_age": 18,
        "cv_optional": True,
        "application_creates_profile": True,
        "application_privacy_consent_required": True,
        "recording_separate_consent_required": True,
        "project_specific_recording_notice_required": True,
        "independent_contractor_terms": True,
        "no_guaranteed_work": True,
        "provider_and_bank_fees_excluded": True,
        "taxes_are_contributor_responsibility": True,
        "worldwide_perpetual_irrevocable_contribution_license": True,
        "sublicensable_to_customers_and_licensees": True,
        "no_additional_royalties_after_initial_payment": True,
        "commercial_ai_training_and_dataset_distribution_allowed": True,
        "withdrawal_does_not_recall_prior_processing_or_trained_models": True,
        "accepted_contribution_license_survives_account_closure": True,
        "norwegian_law_and_oslo_venue_terms": True,
        "evidence_refs": [OFFICIAL_URL, TERMS_URL, PRIVACY_URL, REGISTRY_URL],
    }


class VideoParticipantEvidenceContractTests(unittest.TestCase):
    def assert_blocked(self, packet, reason):
        result = validate_public_evidence_packet(packet)
        self.assertEqual(result["decision"], "deny")
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["reason"], reason)
        self.assertFalse(result["public_evidence_packet_validated"])
        self.assertFalse(result["material_terms_documented"])
        self.assertTrue(result["owner_review_required"])
        self.assertFalse(result["owner_acceptance_of_terms"])
        self.assertFalse(result["database_stage5_passed"])
        self.assertFalse(result["applicant_qualification_verified"])
        self.assertFalse(result["application_ready"])
        self.assertFalse(result["application_submitted"])
        self.assertFalse(result["claim_allowed"])
        self.assertFalse(result["submit_allowed"])
        self.assertFalse(result["recording_allowed"])
        self.assertFalse(result["recording_started"])
        self.assertFalse(result["external_submission"])

    def test_exact_public_packet_validates_but_grants_no_action_or_acceptance(self):
        result = validate_public_evidence_packet(valid_packet())
        self.assertEqual(result["decision"], "public_evidence_packet_validated_only")
        self.assertTrue(result["public_evidence_packet_validated"])
        self.assertTrue(result["material_terms_documented"])
        self.assertTrue(result["owner_review_required"])
        self.assertFalse(result["owner_acceptance_of_terms"])
        self.assertFalse(result["database_stage5_passed"])
        self.assertFalse(result["application_ready"])
        self.assertFalse(result["submit_allowed"])
        self.assertFalse(result["recording_allowed"])

    def test_wrong_case_is_rejected(self):
        packet = valid_packet()
        packet["case_key"] = "radar3:employment:ypai-conversational-speech-contributor-co-20261125"
        self.assert_blocked(packet, "case_key_mismatch")

    def test_wrong_official_url_is_rejected(self):
        packet = valid_packet()
        packet["official_url"] = "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co"
        self.assert_blocked(packet, "official_url_mismatch")

    def test_old_terms_url_is_not_accepted_as_current_source(self):
        packet = valid_packet()
        packet["evidence_refs"].remove(TERMS_URL)
        packet["evidence_refs"].append("https://freelancer.ypai.ai/learn/terms/")
        self.assert_blocked(packet, "required_public_sources_missing")

    def test_missing_government_registry_source_is_rejected(self):
        packet = valid_packet()
        packet["evidence_refs"].remove(REGISTRY_URL)
        self.assert_blocked(packet, "required_public_sources_missing")

    def test_duplicate_source_reference_is_rejected(self):
        packet = valid_packet()
        packet["evidence_refs"].append(OFFICIAL_URL)
        self.assert_blocked(packet, "evidence_refs_invalid_or_duplicated")

    def test_non_string_payment_method_is_rejected_without_exception(self):
        packet = valid_packet()
        packet["payment_methods"] = ["PayPal", {}, "bank transfer"]
        self.assert_blocked(packet, "payment_methods_incomplete")

    def test_unverified_spanish_support_is_rejected(self):
        packet = valid_packet()
        packet["spanish_language_supported"] = None
        self.assert_blocked(packet, "spanish_language_supported_not_verified")

    def test_fee_unknown_or_present_is_rejected(self):
        for value in (None, True):
            with self.subTest(value=value):
                packet = valid_packet()
                packet["mandatory_upfront_fee"] = value
                self.assert_blocked(packet, "mandatory_upfront_fee_not_excluded")

    def test_perpetual_license_terms_must_be_disclosed(self):
        packet = valid_packet()
        packet["worldwide_perpetual_irrevocable_contribution_license"] = False
        self.assert_blocked(packet, "worldwide_perpetual_irrevocable_contribution_license_not_verified")

    def test_sublicensing_terms_must_be_disclosed(self):
        packet = valid_packet()
        packet["sublicensable_to_customers_and_licensees"] = False
        self.assert_blocked(packet, "sublicensable_to_customers_and_licensees_not_verified")

    def test_withdrawal_limits_must_be_disclosed(self):
        packet = valid_packet()
        packet["withdrawal_does_not_recall_prior_processing_or_trained_models"] = False
        self.assert_blocked(packet, "withdrawal_does_not_recall_prior_processing_or_trained_models_not_verified")

    def test_tax_and_provider_fee_terms_must_be_disclosed(self):
        packet = valid_packet()
        packet["taxes_are_contributor_responsibility"] = None
        self.assert_blocked(packet, "taxes_are_contributor_responsibility_not_verified")

    def test_missing_recording_consent_requirement_is_rejected(self):
        packet = valid_packet()
        packet["recording_separate_consent_required"] = False
        self.assert_blocked(packet, "recording_separate_consent_required_not_verified")

    def test_pii_or_owner_acceptance_fields_are_rejected(self):
        for field in ("full_name", "email", "phone", "application_submitted", "recording_consent", "owner_acceptance_of_terms"):
            with self.subTest(field=field):
                packet = valid_packet()
                packet[field] = "synthetic"
                self.assert_blocked(packet, "unexpected_or_missing_fields")

    def test_non_object_is_rejected(self):
        self.assert_blocked(None, "invalid_packet")


if __name__ == "__main__":
    unittest.main(verbosity=2)
