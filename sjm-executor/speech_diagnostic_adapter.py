"""Offline-only bridge from the real YPAI Speech diagnostic contract to owner handoff.

This adapter accepts observed public field metadata only. It cannot authorize an
owner, touch consent, submit an application, create claims, or write receipts.
"""
from authorization_gate import (
    load_shared_speech_fixture,
    prepare_ypai_speech_authorization_handoff,
)

_EXPECTED_URL = (
    "https://freelancer.ypai.ai/jobs/openings/"
    "conversational-speech-contributor-co"
)


def _blocked(reason, probe=None):
    probe = probe if isinstance(probe, dict) else {}
    return {
        "status": "blocked",
        "reason": reason,
        "validated_form": False,
        "consent_touched": probe.get("consent_touched") is True,
        "submit_clicked": probe.get("submit_clicked") is True,
        "submitted": probe.get("submitted") is True,
        "external_submission": probe.get("external_submission") is True,
        "owner_authorization": "awaiting_owner",
    }


def _schema_signature(rows):
    if not isinstance(rows, list) or not rows or len(rows) > 45:
        return None
    signature = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            return None
        name = row.get("name")
        field_type = row.get("type")
        required = row.get("required")
        label = row.get("label")
        if (
            not isinstance(name, str) or not name.strip()
            or not isinstance(field_type, str) or not field_type.strip()
            or type(required) is not bool
            or not isinstance(label, str) or not label.strip()
            or name in seen
        ):
            return None
        seen.add(name)
        # Consent copy is part of the reviewed contract, not decorative text.
        signature.append((name, field_type, required, label))
    return tuple(sorted(signature))


def prepare_handoff_from_speech_diagnostic(
    probe, *, fixture_id, case_key, application_url
):
    """Convert a completed offline diagnostic into a non-authorizing handoff."""
    if not isinstance(probe, dict):
        return _blocked("diagnostic_missing")

    if application_url != _EXPECTED_URL or probe.get("form_url") != _EXPECTED_URL:
        return _blocked("diagnostic_case_url_mismatch", probe)

    if (
        probe.get("offline") is not True
        or probe.get("form_schema_verified") is not True
        or probe.get("stop_reason") != "owner_consent_required"
        or probe.get("ready_to_submit") is not False
        or probe.get("required_fields") != ["name", "email", "consent"]
        or probe.get("verified_fields") != ["name", "email"]
    ):
        return _blocked("diagnostic_not_complete_or_not_fail_closed", probe)

    if any(
        probe.get(key) is not False
        for key in ("consent_touched", "submit_clicked", "submitted", "external_submission")
    ):
        return _blocked("unsafe_diagnostic_transition", probe)

    fixture = load_shared_speech_fixture()
    if (
        fixture.get("fixture_id") != fixture_id
        or fixture.get("case_key") != case_key
        or fixture.get("application_url") != application_url
    ):
        return _blocked("fixture_case_url_mismatch", probe)

    expected = _schema_signature(fixture.get("form_fields"))
    observed = _schema_signature(probe.get("verified_form_fields"))
    if expected is None or observed != expected:
        return _blocked("observed_form_schema_mismatch", probe)

    handoff = prepare_ypai_speech_authorization_handoff(
        fixture_id=fixture_id,
        case_key=case_key,
        application_url=application_url,
        fields=probe["verified_form_fields"],
        consent_touched=False,
        submit_clicked=False,
        submitted=False,
    )
    if handoff.get("status") != "handoff_ready":
        return _blocked(
            "owner_handoff_gate_rejected:" + str(handoff.get("reason", "unknown")),
            probe,
        )

    return {
        **handoff,
        "diagnostic_contract": "SJM-REV240-YPAI-SPEECH-DIAGNOSTIC/1",
        "diagnostic_offline": True,
        "observed_schema_matches_shared_fixture": True,
        "verified_fields": list(probe["verified_fields"]),
        "owner_authorization": "awaiting_owner",
        "consent_touched": False,
        "submit_clicked": False,
        "submitted": False,
        "external_submission": False,
    }
