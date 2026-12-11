"""One test-only interface joining the pinned REV240 Speech components.

Offline integration only. It does not authorize the owner, touch consent, submit,
contact YPAI, or persist outside SQLite :memory:. The synthetic portal evidence
builder is reused unchanged from Chat 10's pinned test module.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import speech_preattempt_lab as preattempt_lab
from speech_preattempt_lab import (
    SpeechPreattemptHarness,
    FIXTURE_ID as PREATTEMPT_FIXTURE_ID,
    FIXTURE_SHA256 as PREATTEMPT_FIXTURE_SHA256,
    CASE_KEY as PREATTEMPT_CASE_KEY,
    APPLICATION_URL as PREATTEMPT_APPLICATION_URL,
    CLAIM_ID as PREATTEMPT_CLAIM_ID,
)
import test_speech_receipt_restart as restart_lab


def _deny_network_audit(event, args):
    if event.startswith("socket."):
        raise AssertionError("network_forbidden_in_REV240_offline_integration")


sys.addaudithook(_deny_network_audit)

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
import chat9_applicant
import speech_diagnostic_adapter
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

    # 5) One SQLite :memory: instance and one reservation identity are used
    # for both paths. Reject tampered confirmation first (zero receipt), then
    # accept the unchanged synthetic confirmation and verify exact readback.
    lab = SpeechReceiptSQLiteLab(evidence_verifier=verify)
    try:
        reserved = lab.reserve(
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

        tampered = make_evidence()
        tampered["receipt_text"] += "\\nTAMPERED_TEST_ONLY"
        try:
            lab.record_receipt(tampered)
        except EvidenceRejected as exc:
            rejection_reason = str(exc)
        else:
            raise AssertionError("tampered_synthetic_confirmation_was_accepted")

        rejected_counts = lab.counts()
        rejected_state = lab._db.execute(
            "SELECT state FROM reservations WHERE claim_id=? AND case_key=? AND application_url=?",
            (CLAIM, CASE, URL),
        ).fetchone()[0]
        if (
            rejected_counts != {
                "reservations": 1,
                "receipts": 0,
                "audits": 0,
                "receipt_verified_reservations": 0,
            }
            or rejected_state != "reserved"
        ):
            raise AssertionError("rejected_confirmation_left_a_receipt")

        positive = lab.record_receipt(evidence)
        positive_counts = lab.counts()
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
        lab.close()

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
            "reservation_state_after_rejection": rejected_state,
            "counts_after_rejection": rejected_counts,
            "receipt_created": False,
            "audit_created": False,
            "same_reservation_as_positive_path": True,
            "database": "same SQLite :memory: reservation before positive commit",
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
        self.assertTrue(result["sqlite_rejection"]["same_reservation_as_positive_path"])
        self.assertEqual(result["sqlite_rejection"]["reservation_state_after_rejection"], "reserved")
        self.assertEqual(result["sqlite_rejection"]["counts_after_rejection"]["receipts"], 0)
        self.assertEqual(result["sqlite_rejection"]["counts_after_rejection"]["audits"], 0)
        self.assertEqual(result["side_effects"]["external_requests"], 0)
        self.assertEqual(result["side_effects"]["deployments"], 0)

    def test_shared_case_real_preattempt_gate_to_two_process_sqlite_recovery(self):
        # Verify that this runner materialized the exact new deliveries, not
        # similarly named files from the integration branch.
        def git_blob(path):
            raw = Path(path).read_bytes()
            header = b"blob " + str(len(raw)).encode() + b"\0"
            return hashlib.sha1(header + raw).hexdigest()

        self.assertEqual(
            git_blob(preattempt_lab.__file__),
            "c885b02065e53ba306890e103cff914a12676da2",
        )
        self.assertEqual(
            git_blob(restart_lab.__file__),
            "1ca3b17bf5fe9eee8a84200c695c2c299e7e6191",
        )
        restart_lab.verify_inputs()

        fixture = load_shared_speech_fixture()
        self.assertEqual(shared_speech_fixture_digest(), FIXTURE_SHA256)
        self.assertEqual(fixture["fixture_id"], PREATTEMPT_FIXTURE_ID)
        self.assertEqual(fixture["fixture_sha256"] if "fixture_sha256" in fixture else FIXTURE_SHA256,
                         PREATTEMPT_FIXTURE_SHA256)
        self.assertEqual(fixture["case_key"], PREATTEMPT_CASE_KEY)
        self.assertEqual(fixture["application_url"], PREATTEMPT_APPLICATION_URL)
        self.assertEqual(fixture["fixture_mode"], "synthetic_offline_only")
        self.assertIs(fixture["network_access"], False)
        self.assertIs(fixture["submit_allowed"], False)
        self.assertEqual(restart_lab.IDENTITY["fixture_id"], PREATTEMPT_FIXTURE_ID)
        self.assertEqual(restart_lab.IDENTITY["fixture_sha256"], PREATTEMPT_FIXTURE_SHA256)
        self.assertEqual(restart_lab.IDENTITY["case_key"], PREATTEMPT_CASE_KEY)
        self.assertEqual(restart_lab.IDENTITY["application_url"], PREATTEMPT_APPLICATION_URL)
        self.assertEqual(restart_lab.IDENTITY["claim_id"], PREATTEMPT_CLAIM_ID)
        self.assertEqual(PREATTEMPT_FIXTURE_ID, FIXTURE_ID)
        self.assertEqual(PREATTEMPT_FIXTURE_SHA256, FIXTURE_SHA256)
        self.assertEqual(PREATTEMPT_CASE_KEY, CASE)
        self.assertEqual(PREATTEMPT_APPLICATION_URL, URL)
        self.assertEqual(PREATTEMPT_CLAIM_ID, CLAIM)

        handoff = prepare_ypai_speech_authorization_handoff(
            fixture_id=FIXTURE_ID,
            case_key=CASE,
            application_url=URL,
            fields=fixture["form_fields"],
            consent_touched=False,
            submit_clicked=False,
            submitted=False,
        )
        now = "2026-12-10T05:15:00+00:00"
        authorization = {
            "fixture_id": PREATTEMPT_FIXTURE_ID,
            "fixture_sha256": PREATTEMPT_FIXTURE_SHA256,
            "case_key": PREATTEMPT_CASE_KEY,
            "application_url": PREATTEMPT_APPLICATION_URL,
            "claim_id": PREATTEMPT_CLAIM_ID,
            "authorization_source": "synthetic_test_only",
            "decision": "authorized_for_simulation_only",
            "scopes": ["terms_or_privacy"],
            "owner_authorized": False,
            "zero_cost_verified": True,
            "issued_at": "2026-12-10T05:10:00+00:00",
            "expires_at": "2026-12-10T05:20:00+00:00",
        }

        harness = SpeechPreattemptHarness()
        with tempfile.TemporaryDirectory(prefix="rev240-speech-") as directory:
            db_path = Path(directory) / "speech.sqlite"
            simulator_calls = []

            def invoke_synthetic_simulator():
                simulator_calls.append("synthetic_receipt_simulator")
                completed = subprocess.run(
                    [
                        sys.executable,
                        str(restart_lab.__file__),
                        "write",
                        str(db_path),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                return json.loads(completed.stdout)

            # Negative path: call the real Chat 9 preattempt harness with no
            # authorization. The simulator subprocess must not be invoked and
            # no SQLite database or receipt may be created.
            denied = harness.run(
                handoff, None, claim_id=PREATTEMPT_CLAIM_ID, now=now
            )
            self.assertEqual(denied["reason"], "authorization_missing")
            self.assertEqual(denied["decision"], "deny")
            self.assertEqual(denied["status"], "blocked")
            self.assertIs(denied["attempt_boundary_reached"], False)
            self.assertIs(denied["claim_recorded_before_attempt"], False)
            self.assertIs(denied["owner_authorized"], False)
            self.assertIs(denied["consent_touched"], False)
            self.assertEqual(denied["receipt_writes"], 0)
            self.assertEqual(harness.synthetic_marker_count, 0)
            self.assertEqual(simulator_calls, [])
            self.assertFalse(db_path.exists(), "missing authorization created a SQLite file")

            # Positive path: the same harness instance validates the exact,
            # time-bounded synthetic authorization before the simulator starts.
            allowed = harness.run(
                handoff,
                authorization,
                claim_id=PREATTEMPT_CLAIM_ID,
                now=now,
            )
            self.assertEqual(allowed["reason"], "synthetic_authorization_valid")
            self.assertEqual(allowed["decision"], "allow_synthetic_attempt")
            self.assertEqual(allowed["status"], "synthetic_attempt_boundary_reached")
            self.assertIs(allowed["attempt_boundary_reached"], True)
            self.assertIs(allowed["claim_recorded_before_attempt"], True)
            self.assertIs(allowed["owner_authorized"], False)
            self.assertIs(allowed["consent_touched"], False)
            self.assertEqual(allowed["reservation_mode"], "in_memory_only")
            self.assertEqual(harness.synthetic_marker_count, 1)

            # Only the real preattempt control's positive result reaches the
            # existing Chat 10 synthetic writer process.
            first = invoke_synthetic_simulator()
            self.assertEqual(simulator_calls, ["synthetic_receipt_simulator"])
            self.assertEqual(first["phase"], "write")
            self.assertTrue(first["first_write"])
            self.assertEqual(first["counts"], restart_lab.COUNTS)
            self.assertEqual(first["rows"]["reservations"]["state"], "receipt_verified")
            self.assertEqual(
                first["rows"]["official_receipts"]["receipt_origin"],
                "synthetic_fixture",
            )
            self.assertEqual(
                first["rows"]["official_receipts"]["employer_reference"],
                "SPEECH-SYNTH-REF-001",
            )
            self.assertEqual(first["rows"]["receipt_audit"]["event"], "official_receipt_recorded")
            self.assertTrue(db_path.is_file())
            self.assertGreater(db_path.stat().st_size, 4096)

            # The writer process has exited. A second independent process opens
            # the same file, reads the committed receipt and must reject a new
            # reservation for this exact UUID/case/URL without changing bytes.
            before_recovery = db_path.read_bytes()
            recovered_process = subprocess.run(
                [
                    sys.executable,
                    str(restart_lab.__file__),
                    "recover",
                    str(db_path),
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=30,
            )
            second = json.loads(recovered_process.stdout)
            after_recovery = db_path.read_bytes()

            self.assertNotEqual(first["pid"], second["pid"])
            self.assertNotEqual(first["pid"], os.getpid())
            self.assertNotEqual(second["pid"], os.getpid())
            self.assertEqual(second["phase"], "recover")
            self.assertEqual(second["rows"], first["rows"])
            self.assertEqual(second["counts"], restart_lab.COUNTS)
            self.assertEqual(
                second["same_reservation_blocked"],
                "persisted_receipt_blocks_new_reservation",
            )
            self.assertEqual(
                second["changed_timestamp_blocked"],
                "reservation_replay_mismatch",
            )
            self.assertTrue(second["identical_receipt_readback_only"])
            self.assertTrue(second["contradictory_receipt_blocked"])
            self.assertEqual(before_recovery, after_recovery)
            self.assertEqual(
                second["rows"]["official_receipts"]["receipt_origin"],
                "synthetic_fixture",
            )
            self.assertEqual(
                second["rows"]["official_receipts"]["claim_id"],
                PREATTEMPT_CLAIM_ID,
            )
            self.assertEqual(
                second["rows"]["official_receipts"]["case_key"],
                PREATTEMPT_CASE_KEY,
            )
            self.assertEqual(
                second["rows"]["official_receipts"]["application_url"],
                PREATTEMPT_APPLICATION_URL,
            )
            self.assertEqual(simulator_calls, ["synthetic_receipt_simulator"])

        # TemporaryDirectory removed the same SQLite file after both processes
        # completed. No persistent data, owner information or portal was used.
        self.assertFalse(db_path.exists())
        self.assertEqual(harness.synthetic_marker_count, 1)


    def test_chat9_applicant_diagnostic_finalizer_hands_observed_schema_to_chat8_gate(self):
        def git_blob(path):
            raw = Path(path).read_bytes()
            header = b"blob " + str(len(raw)).encode() + b"\\0"
            return hashlib.sha1(header + raw).hexdigest()

        self.assertEqual(
            git_blob(chat9_applicant.__file__),
            "313a00f2fdb60e4433fdfdb586fd74a404a3fc25",
        )
        self.assertEqual(
            git_blob(speech_diagnostic_adapter.__file__),
            "1d31c0f19c2262b4cdecf8688012cd52befecd92",
        )
        fixture = load_shared_speech_fixture()
        probe = {
            "form_url": fixture["application_url"],
            "offline": True,
            "form_schema_verified": True,
            "required_fields": ["name", "email", "consent"],
            "verified_fields": ["name", "email"],
            "verified_form_fields": [dict(row) for row in fixture["form_fields"]],
            "stop_reason": "owner_consent_required",
            "ready_to_submit": False,
            "consent_touched": False,
            "submit_clicked": False,
            "submitted": False,
            "external_submission": False,
        }
        finalized = chat9_applicant.finalize_ypai_speech_offline_probe(probe)
        handoff = finalized["authorization_handoff"]
        self.assertEqual(handoff["status"], "handoff_ready")
        self.assertEqual(handoff["fixture_id"], fixture["fixture_id"])
        self.assertEqual(handoff["case_key"], fixture["case_key"])
        self.assertEqual(handoff["application_url"], fixture["application_url"])
        self.assertEqual(handoff["authorization_gate"]["decision"], "awaiting_owner")
        self.assertEqual(
            handoff["authorization_gate"]["required_scopes"],
            ["terms_or_privacy"],
        )
        self.assertFalse(handoff["consent_touched"])
        self.assertFalse(handoff["submit_clicked"])
        self.assertFalse(handoff["submitted"])
        self.assertFalse(handoff["external_submission"])
        self.assertFalse(handoff.get("owner_authorized", False))


if __name__ == "__main__":
    unittest.main(verbosity=2)
