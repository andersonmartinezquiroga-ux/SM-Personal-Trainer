"""REV240 Speech preattempt laboratory only. No HTTP, browser, real claim or receipt."""
from datetime import datetime
from threading import Lock
from authorization_gate import (
    load_shared_speech_fixture, shared_speech_fixture_digest,
    prepare_ypai_speech_authorization_handoff,
)

CONTRACT = "SJM-REV240-SPEECH-PREATTEMPT/1"
FIXTURE_ID = "SJM-REV240-YPAI-SPEECH-001"
FIXTURE_SHA256 = "fbb1c2dc1dc837ebc500807111cd42652dd06d69b251af38fbf72471cc78a639"
CASE_KEY = "radar240:synthetic:ypai-speech:shared-001"
APPLICATION_URL = "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co"
CLAIM_ID = "c4c1b396-2d9b-58ca-9215-31871995bec6"
IDENTITY = (FIXTURE_ID, FIXTURE_SHA256, CASE_KEY, APPLICATION_URL, CLAIM_ID)
SCOPES = ["terms_or_privacy"]


def _utc(value):
    if not isinstance(value, str):
        raise ValueError("invalid_timestamp")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("invalid_timestamp")
    return dt


class SpeechPreattemptHarness:
    """One isolated run; keep the same instance to test duplicate attempts.

    This does not confer real permission. The only positive effect is an
    ephemeral marker recording the exact synthetic UUID before the boundary.
    No callback, real reservation interface, or submit control is available.
    """
    def __init__(self):
        self._seen = set()
        self._lock = Lock()

    def run(self, handoff, authorization, *, claim_id, now):
        def result(reason, allowed=False):
            return {
                "contract": CONTRACT,
                "decision": "allow_synthetic_attempt" if allowed else "deny",
                "status": "synthetic_attempt_boundary_reached" if allowed else "blocked",
                "reason": reason,
                "fixture_id": FIXTURE_ID,
                "fixture_sha256": FIXTURE_SHA256,
                "case_key": CASE_KEY,
                "application_url": APPLICATION_URL,
                "claim_id": CLAIM_ID,
                "authorization_source": "synthetic_test_only",
                "reservation_mode": "in_memory_only" if allowed else "none",
                "claim_recorded_before_attempt": allowed,
                "attempt_boundary_reached": allowed,
                "submit_clicked": False,
                "submitted": False,
                "external_submission": False,
                "network_access": False,
                "owner_authorized": False,
                "consent_touched": False,
                "real_reservations": 0,
                "receipt_writes": 0,
            }

        if not isinstance(handoff, dict) or claim_id != CLAIM_ID or (
            handoff.get("fixture_id"), handoff.get("fixture_sha256"),
            handoff.get("case_key"), handoff.get("application_url"), claim_id
        ) != IDENTITY:
            return result("fixture_case_url_mismatch")
        try:
            if shared_speech_fixture_digest() != FIXTURE_SHA256:
                return result("fixture_digest_mismatch")
            f = load_shared_speech_fixture()
            if (f["fixture_id"], f["case_key"], f["application_url"]) != (
                FIXTURE_ID, CASE_KEY, APPLICATION_URL
            ):
                return result("fixture_case_url_mismatch")
            expected = prepare_ypai_speech_authorization_handoff(
                fixture_id=FIXTURE_ID, case_key=CASE_KEY,
                application_url=APPLICATION_URL, fields=f["form_fields"]
            )
        except (OSError, ValueError, KeyError, TypeError):
            return result("fixture_invalid")
        if expected.get("status") != "handoff_ready" or any(
            handoff.get(k) != v for k, v in expected.items() if k != "validated_form"
        ) or ("validated_form" in handoff and handoff["validated_form"] is not True):
            return result("handoff_contract_mismatch")
        if any(handoff.get(k) is not False for k in (
            "submitted", "submit_clicked", "consent_touched", "external_submission"
        )):
            return result("unsafe_transition_attempt")
        if not isinstance(authorization, dict):
            return result("authorization_missing")
        if (
            authorization.get("fixture_id"), authorization.get("fixture_sha256"),
            authorization.get("case_key"), authorization.get("application_url"),
            authorization.get("claim_id")
        ) != IDENTITY:
            return result("authorization_case_url_mismatch")
        if (authorization.get("authorization_source") != "synthetic_test_only"
            or authorization.get("decision") != "authorized_for_simulation_only"
            or authorization.get("scopes") != SCOPES
            or authorization.get("owner_authorized") is not False
            or authorization.get("zero_cost_verified") is not True):
            return result("synthetic_authorization_required")
        try:
            current = _utc(now)
            issued = _utc(authorization.get("issued_at"))
            expires = _utc(authorization.get("expires_at"))
        except (ValueError, TypeError, OverflowError):
            return result("authorization_timestamp_invalid")
        if not issued <= current < expires:
            return result("authorization_expired")
        with self._lock:
            if IDENTITY in self._seen:
                return result("duplicate_claim_case_url")
            self._seen.add(IDENTITY)
            return result("synthetic_authorization_valid", True)

    @property
    def synthetic_marker_count(self):
        with self._lock:
            return len(self._seen)
