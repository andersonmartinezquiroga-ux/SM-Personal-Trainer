"""Exact-case handoff from a validated synthetic YPAI Speech form to owner authorization.

This module does not grant authorization, change consent, submit, or write receipts.
The single JSON fixture is the shared contract for chats 7, 9 and 10.
"""
import hashlib
import json
from pathlib import Path

from form_adapter import classify_application_form

_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "rev240_ypai_speech_shared.json"


def shared_speech_fixture_digest():
    return hashlib.sha256(_FIXTURE_PATH.read_bytes()).hexdigest()


def load_shared_speech_fixture():
    with _FIXTURE_PATH.open("r", encoding="utf-8") as stream:
        fixture = json.load(stream)
    if (fixture.get("fixture_mode") != "synthetic_offline_only"
            or fixture.get("network_access") is not False
            or fixture.get("submit_allowed") is not False):
        raise ValueError("unsafe_shared_fixture_configuration")
    return fixture


def _field_signature(fields):
    if not isinstance(fields, list) or not fields or len(fields) > 45:
        return None
    signature = []
    names = set()
    for row in fields:
        if not isinstance(row, dict):
            return None
        name, field_type, required = row.get("name"), row.get("type"), row.get("required")
        if (not isinstance(name, str) or not name.strip()
                or not isinstance(field_type, str) or not field_type.strip()
                or type(required) is not bool or name in names):
            return None
        names.add(name)
        signature.append((name, field_type, required))
    return tuple(sorted(signature))


def prepare_ypai_speech_authorization_handoff(
    *, fixture_id, case_key, application_url, fields,
    consent_touched=False, submit_clicked=False, submitted=False,
):
    """Validate exact fixture -> adapter result -> owner authorization gate.

    Returns a handoff only. The gate remains awaiting the owner's decision.
    """
    fixture = load_shared_speech_fixture()
    base = {
        "fixture_id": fixture["fixture_id"],
        "case_key": fixture["case_key"],
        "application_url": fixture["application_url"],
        "fixture_sha256": shared_speech_fixture_digest(),
        "external_submission": False,
        "submit_clicked": submit_clicked is True,
        "submitted": submitted is True,
        "consent_touched": consent_touched is True,
    }
    if (fixture_id != fixture["fixture_id"]
            or case_key != fixture["case_key"]
            or application_url != fixture["application_url"]):
        return {**base, "status": "blocked", "reason": "fixture_case_url_mismatch"}

    expected = _field_signature(fixture["form_fields"])
    actual = _field_signature(fields)
    if expected is None or actual != expected:
        return {**base, "status": "blocked", "reason": "form_schema_mismatch"}

    if consent_touched is not False or submit_clicked is not False or submitted is not False:
        return {**base, "status": "blocked", "reason": "unsafe_transition_attempt"}

    adapter_result = classify_application_form(
        application_url, fields, form_visible=True
    )
    if (adapter_result.get("adapter") != "ypai_colombia"
            or adapter_result.get("preflight_state") != "needs_specific_authorization"
            or adapter_result.get("required_approval_scopes") != fixture["authorization_scopes"]
            or adapter_result.get("submitted") is not False
            or adapter_result.get("automatic_submission_enabled") is not False):
        return {**base, "status": "blocked", "reason": "adapter_gate_contract_mismatch"}

    return {
        **base,
        "status": "handoff_ready",
        "validated_form": True,
        "adapter": adapter_result["adapter"],
        "authorization_gate": {
            "state": fixture["expected_gate_state"],
            "decision": "awaiting_owner",
            "required_scopes": list(fixture["authorization_scopes"]),
        },
        "form_schema": {
            "required_fields": ["name", "email", "consent"],
            "optional_fields": ["cv"],
            "schema_validated": True,
        },
        "consent_touched": False,
        "submit_clicked": False,
        "submitted": False,
        "external_submission": False,
    }
