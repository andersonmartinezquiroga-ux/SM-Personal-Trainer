"""Offline public-evidence contract for YPAI Spanish Conversation Video Participant.

This validates a public-source evidence packet only. It does not read or write
Supabase, authenticate an applicant, create an application, or authorize video
recording or submission.
"""
from __future__ import annotations

from urllib.parse import urlsplit

CONTRACT = "SJM-REV240-YPAI-VIDEO-PUBLIC-EVIDENCE/1"
CASE_KEY = "radar3:employment:ypai-spanish-conversation-video-co-20261125"
OFFICIAL_URL = (
    "https://freelancer.ypai.ai/jobs/openings/conversation-video-spanish-co"
)
TERMS_URL = "https://freelancer.ypai.ai/learn/terms/"
PRIVACY_URL = "https://ypai.ai/privacy/"
REGISTRY_URL = "https://virksomhet.brreg.no/en/oppslag/enheter/933915778"

REQUIRED_EVIDENCE_URLS = frozenset(
    {OFFICIAL_URL, TERMS_URL, PRIVACY_URL, REGISTRY_URL}
)
_REQUIRED_PAYMENT_METHODS = frozenset({"PayPal", "Wise", "bank transfer"})
_ALLOWED_FIELDS = frozenset(
    {
        "contract",
        "case_key",
        "official_url",
        "application_open",
        "country_colombia_supported",
        "online_service_supported",
        "spanish_language_supported",
        "free_participation_path",
        "mandatory_upfront_fee",
        "account_cost_free",
        "company_registration_verified",
        "typical_pay_min_cop",
        "typical_pay_max_cop",
        "payment_methods",
        "minimum_age",
        "cv_optional",
        "application_creates_profile",
        "application_privacy_consent_required",
        "recording_separate_consent_required",
        "project_specific_recording_notice_required",
        "evidence_refs",
    }
)


def _blocked(reason: str) -> dict:
    return {
        "contract": CONTRACT,
        "decision": "deny",
        "status": "blocked",
        "reason": reason,
        "case_key": CASE_KEY,
        "official_url": OFFICIAL_URL,
        "public_evidence_packet_validated": False,
        "database_stage5_passed": False,
        "applicant_qualification_verified": False,
        "application_ready": False,
        "application_submitted": False,
        "claim_allowed": False,
        "submit_allowed": False,
        "recording_allowed": False,
        "recording_started": False,
        "external_submission": False,
    }


def validate_public_evidence_packet(packet: object) -> dict:
    """Validate a source-pinned public evidence packet, never applicant readiness.

    The four URLs have distinct roles: exact vacancy, account terms, privacy
    notice, and Norwegian government company register. A pass means only that
    this offline packet matches the reviewed public-source facts and provenance.
    It does not assert that the owner qualifies, that a project is assigned, or
    that the database's Station 5 event has passed.
    """
    if not isinstance(packet, dict):
        return _blocked("invalid_packet")
    if set(packet) != _ALLOWED_FIELDS:
        return _blocked("unexpected_or_missing_fields")
    if packet.get("contract") != CONTRACT:
        return _blocked("contract_mismatch")
    if packet.get("case_key") != CASE_KEY:
        return _blocked("case_key_mismatch")
    if packet.get("official_url") != OFFICIAL_URL:
        return _blocked("official_url_mismatch")

    required_true = (
        "application_open",
        "country_colombia_supported",
        "online_service_supported",
        "spanish_language_supported",
        "free_participation_path",
        "account_cost_free",
        "company_registration_verified",
        "cv_optional",
        "application_creates_profile",
        "application_privacy_consent_required",
        "recording_separate_consent_required",
        "project_specific_recording_notice_required",
    )
    for field in required_true:
        if packet.get(field) is not True:
            return _blocked(f"{field}_not_verified")
    if packet.get("mandatory_upfront_fee") is not False:
        return _blocked("mandatory_upfront_fee_not_excluded")

    if packet.get("typical_pay_min_cop") != 25000:
        return _blocked("typical_pay_minimum_mismatch")
    if packet.get("typical_pay_max_cop") != 35000:
        return _blocked("typical_pay_maximum_mismatch")
    if packet.get("minimum_age") != 18:
        return _blocked("minimum_age_mismatch")

    payment_methods = packet.get("payment_methods")
    if (
        not isinstance(payment_methods, list)
        or any(not isinstance(method, str) for method in payment_methods)
        or not _REQUIRED_PAYMENT_METHODS.issubset(set(payment_methods))
    ):
        return _blocked("payment_methods_incomplete")

    refs = packet.get("evidence_refs")
    if (
        not isinstance(refs, list)
        or any(not isinstance(ref, str) for ref in refs)
        or len(refs) != len(set(refs))
    ):
        return _blocked("evidence_refs_invalid_or_duplicated")
    if not REQUIRED_EVIDENCE_URLS.issubset(set(refs)):
        return _blocked("required_public_sources_missing")

    hosts = {urlsplit(ref).netloc.lower() for ref in refs}
    if len(hosts) < 3:
        return _blocked("independent_source_domains_insufficient")

    return {
        "contract": CONTRACT,
        "decision": "public_evidence_packet_validated_only",
        "status": "public_sources_documented",
        "reason": None,
        "case_key": CASE_KEY,
        "official_url": OFFICIAL_URL,
        "public_evidence_packet_validated": True,
        "database_stage5_passed": False,
        "applicant_qualification_verified": False,
        "application_ready": False,
        "application_submitted": False,
        "claim_allowed": False,
        "submit_allowed": False,
        "recording_allowed": False,
        "recording_started": False,
        "external_submission": False,
        "owner_review_required": True,
        "project_specific_recording_notice_required": True,
    }
