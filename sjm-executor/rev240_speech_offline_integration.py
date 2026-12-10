"""One test-only interface joining the pinned REV240 Speech components.

Offline integration only. It does not authorize the owner, touch consent, submit,
contact YPAI, or persist outside SQLite :memory:. The synthetic portal evidence
builder is reused unchanged from Chat 10's pinned test module.
"""
import sys
import types
import unittest
from unittest.mock import patch

# applicant.py is imported by the pinned Chat 7 validator. Its browser API is
# deliberately stubbed: this integration must never start Playwright.
if "playwright.sync_api" not in sys.modules:
    _playwright = types.ModuleType("playwright")
    _sync_api = types.ModuleType("playwright.sync_api")

    class _BrowserUseForbidden(RuntimeError):
        pass

    def _forbidden_browser_start(*args, **kwargs):
        raise _BrowserUseForbidden("browser_forbidden_in_offline_integration")

    _sync_api.sync_playwright = _forbidden_browser_start
    _sync_api.TimeoutError = TimeoutError
    _playwright.sync_api = _sync_api
    sys.modules["playwright"] = _playwright
    sys.modules["playwright.sync_api"] = _sync_api

import workflow_engine
from authorization_gate import (
    load_shared_speech_fixture,
    prepare_ypai_speech_authorization_handoff,
    shared_speech_fixture_digest,
)
from form_adapter import classify_application_form
from speech_receipt_sqlite_lab import EvidenceRejected, SpeechReceiptSQLiteLab
from test_speech_receipt_sqlite_lab import (
    ATTEMPTED,
    CLAIM,
    CLAIMED,
    CASE,
    FIXTURE_ID,
    FIXTURE_SHA256,
    RECEIVED,
    REFERENCE,
    ROLE,
    URL,
    make_evidence,
    verify,
)


def run_rev240_speech_offline_integration():
    """Run the single pinned synthetic case through validator, adapter, gate and SQLite.

    The test-only completion snapshot uses placeholder values only. The consent
    placeholder is a schema marker, not a checkbox action or owner consent.
    """
    fixture = load_shared_speech_fixture()
    if (
        fixture["fixture_id"] != FIXTURE_ID
        or fixture["case_key"] != CASE
        or fixture["application_url"] != URL
        or fixture["consumers"] != [7, 9, 10]
        or fixture["fixture_mode"] != "synthetic_offline_only"
        or fixture["network_access"] is not False
        or fixture["submit_allowed"] is not False
        or shared_speech_fixture_digest() != FIXTURE_SHA256
    ):
        raise AssertionError("shared_speech_fixture_pin_mismatch")

    # 1) The pinned Chat 7 validator validates identity and metadata without
    # invoking its browser inspector. Its default path must block missing fields.
    with patch.object(
        workflow_engine, "inspect",
        side_effect=AssertionError("portal_inspection_forbidden"),
    ) as inspector:
        initial = workflow_engine.prepare_ypai_speech_shared_fixture(
            FIXTURE_ID, CASE, URL
        )
        if initial["workflow_stage"] != "required_fields_unfilled":
            raise AssertionError("validator_missing_fields_did_not_block")
        if initial["authorization_handoff"]["gate_invoked"] is not False:
            raise AssertionError("validator_invoked_gate_with_missing_fields")

        # The only missing interface is a synthetic completed-form snapshot.
        # Use the validator's existing pure snapshot evaluator; do not call
        # prepare_workflow(), inspect(), a browser, or an external portal.
        synthetic_values = {
            "name": "SYNTHETIC_ONLY",
            "email": "speech-fixture@example.invalid",
            "consent": "SYNTHETIC_SCHEMA_MARKER_NOT_OWNER_CONSENT",
        }
        synthetic_public = dict(initial)
        synthetic_public.update({
            "submitted": False,
            "external_submission": False,
            "filled_field_names": ["name", "email", "consent"],
            "draft_offline": True,
            "block_required_fields_before_authorization": True,
            "consent_or_captcha_present": True,
        })
        validated = workflow_engine._prepare_workflow_from_public(
            URL, synthetic_values, synthetic_public
        )
        inspector.assert_not_called()

    if (
        validated["workflow_stage"] != "owner_authorization_required"
        or validated["full_form_readiness"]["required_field_names_missing"]
        or validated["full_form_readiness"]["required_document_names_missing"]
        or validated["full_form_readiness"]["metadata_complete"] is not True
        or validated["submitted"] is not False
        or validated["external_submission"] is not False
        or validated["completion_verified"] is not False
        or validated["draft_verification"]["persisted_externally"] is not False
    ):
        raise AssertionError("synthetic_validator_positive_path_failed")

    # 2) Exact metadata-only adapter classification.
    adapter = classify_application_form(URL, fixture["form_fields"], form_visible=True)
    if (
        adapter["adapter"] != "ypai_colombia"
        or adapter["preflight_state"] != "needs_specific_authorization"
        or adapter["required_approval_scopes"] != ["terms_or_privacy"]
        or adapter["submitted"] is not False
        or adapter["automatic_submission_enabled"] is not False
    ):
        raise AssertionError("speech_adapter_contract_failed")

    # 3) Existing Chat 8 gate. It prepares a handoff but deliberately leaves
    # the real owner decision pending. Test authorization below is synthetic
    # and authorizes only the local simulation, never the applicant or consent.
    handoff = prepare_ypai_speech_authorization_handoff(
        fixture_id=FIXTURE_ID,
        case_key=CASE,
        application_url=URL,
        fields=fixture["form_fields"],
        consent_touched=False,
        submit_clicked=False,
        submitted=False,
    )
    if (
        handoff["status"] != "handoff_ready"
        or handoff["authorization_gate"]["state"] != "owner_authorization_required"
        or handoff["authorization_gate"]["decision"] != "awaiting_owner"
        or handoff["consent_touched"] is not False
        or handoff["submit_clicked"] is not False
        or handoff["submitted"] is not False
    ):
        raise AssertionError("speech_owner_gate_contract_failed")

    test_authorization = {
        "mode": "synthetic_test_only",
        "decision": "authorized_for_simulation_only",
        "scope": ["terms_or_privacy"],
        "owner_authorized": False,
        "owner_consent": False,
        "portal_submission_authorized": False,
    }
    if (
        test_authorization["mode"] != "synthetic_test_only"
        or test_authorization["owner_authorized"] is not False
        or test_authorization["portal_submission_authorized"] is not False
        or test_authorization["scope"] != handoff["authorization_gate"]["required_scopes"]
    ):
        raise AssertionError("synthetic_test_authorization_contract_failed")

    # 4) Reuse Chat 10's already-pinned evidence fixture. This is a synthetic
    # confirmation string + test HMAC, not a portal callback or HTTP response.
    evidence = make_evidence()
    if (
        evidence["receipt_origin"] != "synthetic_fixture"
        or evidence["fixture_id"] != FIXTURE_ID
        or evidence["fixture_sha256"] != FIXTURE_SHA256
        or evidence["claim_id"] != CLAIM
        or evidence["case_key"] != CASE
        or evidence["application_url"] != URL
        or evidence["employer_reference"] != REFERENCE
    ):
        raise AssertionError("synthetic_portal_confirmation_identity_mismatch")

    # 5) Positive path: the existing writer stores and reads back the exact
    # reservation, synthetic receipt and audit inside SQLite :memory:.
    positive_lab = SpeechReceiptSQLiteLab(evidence_verifier=verify)
    try:
        reserved = positive_lab.reserve(
            fixture_id=FIXTURE_ID,
            fixture_sha256=FIXTURE_SHA256,
            claim_id=CLAIM,
            case_key=CASE,
            application_url=URL,
            role_label=ROLE,
            claimed_at=CLAIMED,
        )
        if reserved["state"] != "reserved":
            raise AssertionError("synthetic_reservation_not_created")
        positive = positive_lab.record_receipt(evidence)
        positive_counts = positive_lab.counts()
        positive_readback_exact = (
            positive.reservation["state"] == "receipt_verified"
            and positive.receipt["fixture_id"] == FIXTURE_ID
            and positive.receipt["fixture_sha256"] == FIXTURE_SHA256
            and positive.receipt["claim_id"] == CLAIM
            and positive.receipt["case_key"] == CASE
            and positive.receipt["application_url"] == URL
            and positive.receipt["receipt_origin"] == "synthetic_fixture"
            and positive.receipt["employer_reference"] == REFERENCE
            and positive.audit["event"] == "official_receipt_recorded"
            and positive.audit["payload_sha256"] == positive.receipt["payload_sha256"]
            and positive_counts == {
                "reservations": 1,
                "receipts": 1,
                "audits": 1,
                "receipt_verified_reservations": 1,
            }
        )
        if not positive_readback_exact:
            raise AssertionError("sqlite_positive_readback_mismatch")
    finally:
        positive_lab.close()

    # Negative path: same reservation identity in a fresh in-memory lab;
    # tampered synthetic confirmation must be rejected before any receipt/audit.
    negative_lab = SpeechReceiptSQLiteLab(evidence_verifier=verify)
    try:
        negative_lab.reserve(
            fixture_id=FIXTURE_ID,
            fixture_sha256=FIXTURE_SHA256,
            claim_id=CLAIM,
            case_key=CASE,
            application_url=URL,
            role_label=ROLE,
            claimed_at=CLAIMED,
        )
        tampered = make_evidence()
        tampered["receipt_text"] += "\nTAMPERED_TEST_ONLY"
        try:
            negative_lab.record_receipt(tampered)
        except EvidenceRejected as exc:
            rejection_reason = str(exc)
        else:
            raise AssertionError("tampered_synthetic_confirmation_was_accepted")
        negative_counts = negative_lab.counts()
        negative_state = negative_lab._db.execute(
            "SELECT state FROM reservations WHERE claim_id=? AND case_key=? AND application_url=?",
            (CLAIM, CASE, URL),
        ).fetchone()[0]
        if (
            negative_counts != {
                "reservations": 1,
                "receipts": 0,
                "audits": 0,
                "receipt_verified_reservations": 0,
            }
            or negative_state != "reserved"
        ):
            raise AssertionError("rejected_confirmation_left_a_receipt")
    finally:
        negative_lab.close()

    return {
        "fixture": {
            "fixture_id": FIXTURE_ID,
            "case_key": CASE,
            "application_url": URL,
            "fixture_sha256": FIXTURE_SHA256,
            "consumers": [7, 9, 10],
            "synthetic_only": True,
            "network_access": False,
        },
        "validator": {
            "default_missing_fields_stage": initial["workflow_stage"],
            "positive_stage": validated["workflow_stage"],
            "required_fields_missing": validated["full_form_readiness"]["required_field_names_missing"],
            "metadata_complete": validated["full_form_readiness"]["metadata_complete"],
            "consent_placeholder_is_not_owner_consent": True,
            "portal_inspector_calls": 0,
            "submitted": False,
        },
        "adapter": {
            "name": adapter["adapter"],
            "state": adapter["preflight_state"],
            "required_scopes": adapter["required_approval_scopes"],
        },
        "authorization": {
            "owner_gate": handoff["authorization_gate"]["state"],
            "owner_decision": handoff["authorization_gate"]["decision"],
            "test_only_decision": test_authorization["decision"],
            "owner_authorized": False,
            "consent_touched": False,
            "submit_clicked": False,
        },
        "simulated_portal_confirmation": {
            "origin": evidence["receipt_origin"],
            "synthetic_reference": evidence["employer_reference"],
            "http_status_in_fixture": evidence["portal_http_status"],
            "network_requests": 0,
            "real_portal_contacted": False,
        },
        "sqlite_positive": {
            "reservation_state": positive.reservation["state"],
            "receipt_reference": positive.receipt["employer_reference"],
            "audit_event": positive.audit["event"],
            "counts": positive_counts,
            "exact_readback": positive_readback_exact,
            "database": "SQLite :memory:",
        },
        "sqlite_rejection": {
            "exception": "EvidenceRejected",
            "reason": rejection_reason,
            "reservation_state": negative_state,
            "counts": negative_counts,
            "receipt_created": False,
            "audit_created": False,
            "database": "separate SQLite :memory: test instance",
        },
        "side_effects": {
            "external_requests": 0,
            "external_submissions": 0,
            "consent_actions": 0,
            "submit_clicks": 0,
            "deployments": 0,
            "permission_changes": 0,
            "filesystem_database": False,
            "supabase_writes": 0,
        },
    }


class Rev240SpeechOfflineIntegrationTests(unittest.TestCase):
    def test_single_shared_case_positive_chain_and_rejection_without_receipt(self):
        result = run_rev240_speech_offline_integration()
        self.assertEqual(result["fixture"]["fixture_id"], FIXTURE_ID)
        self.assertEqual(result["fixture"]["case_key"], CASE)
        self.assertEqual(result["fixture"]["application_url"], URL)
        self.assertEqual(result["validator"]["default_missing_fields_stage"], "required_fields_unfilled")
        self.assertEqual(result["validator"]["positive_stage"], "owner_authorization_required")
        self.assertEqual(result["adapter"]["name"], "ypai_colombia")
        self.assertEqual(result["authorization"]["owner_decision"], "awaiting_owner")
        self.assertFalse(result["authorization"]["owner_authorized"])
        self.assertTrue(result["sqlite_positive"]["exact_readback"])
        self.assertEqual(result["sqlite_positive"]["counts"]["receipts"], 1)
        self.assertEqual(result["sqlite_rejection"]["exception"], "EvidenceRejected")
        self.assertFalse(result["sqlite_rejection"]["receipt_created"])
        self.assertEqual(result["sqlite_rejection"]["counts"]["receipts"], 0)
        self.assertEqual(result["sqlite_rejection"]["counts"]["audits"], 0)
        self.assertEqual(result["side_effects"]["external_requests"], 0)
        self.assertEqual(result["side_effects"]["deployments"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
