"""Fail-closed normalizer for a future Speech read-only readiness bridge.

This module is a contract validator only. It does not call Supabase, reserve a
claim, touch a receipt writer, open a browser, or authorize submission.
"""
from __future__ import annotations

CONTRACT = "SJM-REV240-SPEECH-READINESS/1"
SOURCE_FUNCTION = "sjm_ops.radar_ypai_speech_readiness_core_v1"

# This is the production Speech case. It is intentionally NOT the shared
# synthetic fixture key used by the offline Chat 7/8/9/10 test chain.
PRODUCTION_CASE_KEY = (
    "radar3:employment:ypai-conversational-speech-contributor-co-20261125"
)
PRODUCTION_URL = (
    "https://freelancer.ypai.ai/jobs/openings/"
    "conversational-speech-contributor-co"
)

# The synthetic fixture and Motion are never interchangeable with production
# Speech. Explicit constants make cross-wiring tests readable.
SYNTHETIC_FIXTURE_CASE_KEY = "radar240:synthetic:ypai-speech:shared-001"
MOTION_CASE_KEY = "radar:commercial:ingresos-ypai-motion-performer-co-20261124"
MOTION_URL = "https://freelancer.ypai.ai/jobs/openings/motion-performer-co"

_TRUE_CORE_FLAGS = (
    "case_valid",
    "eligibility_verified",
    "fresh_form_verified",
    "fresh_permissions",
    "zero_cost_verified",
    "identity_digest_matches_reviewed_applicant",
    "existing_profile_confirmed",
    "exact_role_deduplicated",
    "application_privacy_only",
)
_FALSE_CORE_FLAGS = (
    "hold_or_pause",
    "duplicate_or_claim",
    "reserved",
    "external_submission",
)


def _blocked(reason: str, failed_checks: tuple[str, ...] = ()) -> dict:
    return {
        "contract": CONTRACT,
        "decision": "deny",
        "status": "blocked",
        "reason": reason,
        "failed_checks": list(failed_checks),
        "case_key": PRODUCTION_CASE_KEY,
        "official_url": PRODUCTION_URL,
        "readiness_verified": False,
        "reservation_performed": False,
        "external_submission": False,
        "claim_allowed": False,
        "submit_allowed": False,
    }


def validate_speech_readiness_envelope(envelope: object) -> dict:
    """Validate the proposed server envelope around the existing read-only core.

    Required envelope:
      contract, source_function, authorized=True, read_only=True,
      reservation_performed=False, external_submission=False,
      claim_allowed=False, submit_allowed=False,
      readiness=<exact core result>

    A positive result means ONLY that the read-only preflight passed. This
    validator never grants permission to call the separate claim function.
    """
    if not isinstance(envelope, dict):
        return _blocked("invalid_envelope")
    if envelope.get("contract") != CONTRACT:
        return _blocked("contract_mismatch")
    if envelope.get("source_function") != SOURCE_FUNCTION:
        return _blocked("source_function_mismatch")
    if envelope.get("authorized") is not True:
        return _blocked("executor_not_authorized")
    if envelope.get("read_only") is not True:
        return _blocked("read_only_not_verified")
    if envelope.get("reservation_performed") is not False:
        return _blocked("reservation_side_effect_detected")
    if envelope.get("external_submission") is not False:
        return _blocked("external_submission_detected")
    if envelope.get("claim_allowed") is not False:
        return _blocked("claim_permission_not_disabled")
    if envelope.get("submit_allowed") is not False:
        return _blocked("submit_permission_not_disabled")
    if envelope.get("claim_id") not in (None, ""):
        return _blocked("claim_identifier_must_not_exist")

    core = envelope.get("readiness")
    if not isinstance(core, dict):
        return _blocked("readiness_payload_missing")

    # Exact production identity prevents Motion or the shared synthetic
    # fixture from being accepted as the live Speech case.
    if (
        core.get("case_key") != PRODUCTION_CASE_KEY
        or core.get("official_url") != PRODUCTION_URL
    ):
        return _blocked("production_case_url_mismatch")

    if core.get("reserved") is not False:
        return _blocked("core_reservation_side_effect_detected")
    if core.get("external_submission") is not False:
        return _blocked("core_external_submission_detected")
    if core.get("claim_id") not in (None, ""):
        return _blocked("core_claim_identifier_must_not_exist")

    missing = tuple(
        key for key in (*_TRUE_CORE_FLAGS, *_FALSE_CORE_FLAGS, "safe_to_submit")
        if key not in core or type(core.get(key)) is not bool
    )
    if missing:
        return _blocked("core_boolean_contract_incomplete", missing)

    failed = tuple(
        key for key in _TRUE_CORE_FLAGS if core.get(key) is not True
    ) + tuple(
        key for key in _FALSE_CORE_FLAGS if core.get(key) is not False
    )
    if core.get("safe_to_submit") is not True:
        failed = (*failed, "safe_to_submit")
    if failed:
        return _blocked("readiness_gate_denied", failed)

    # Deliberately no claim ID and no submit permission in the positive shape.
    return {
        "contract": CONTRACT,
        "decision": "preflight_passed_no_reservation",
        "status": "readiness_verified",
        "reason": "all_read_only_speech_checks_passed",
        "failed_checks": [],
        "case_key": PRODUCTION_CASE_KEY,
        "official_url": PRODUCTION_URL,
        "source_function": SOURCE_FUNCTION,
        "readiness_verified": True,
        "reservation_performed": False,
        "external_submission": False,
        "claim_allowed": False,
        "submit_allowed": False,
    }
