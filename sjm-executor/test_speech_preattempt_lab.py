"""Offline-only contract and unchanged Motion guard regression."""
import json
import os
import sys
import types
import unittest
from unittest.mock import Mock, patch

# Disable networking even if a regression tries to open a socket.
def reject_socket(event, args):
    if event.startswith("socket."):
        raise AssertionError("network forbidden in REV240 lab")

sys.addaudithook(reject_socket)

# The test imports the real Motion module but never starts a browser.
pw = types.ModuleType("playwright")
api = types.ModuleType("playwright.sync_api")
api.sync_playwright = Mock(side_effect=AssertionError("browser forbidden"))
api.TimeoutError = TimeoutError
pw.sync_api = api
sys.modules["playwright"] = pw
sys.modules["playwright.sync_api"] = api

import submit_ypai as motion
from authorization_gate import load_shared_speech_fixture, prepare_ypai_speech_authorization_handoff
from speech_preattempt_lab import (
    SpeechPreattemptHarness, CONTRACT, FIXTURE_ID, FIXTURE_SHA256,
    CASE_KEY, APPLICATION_URL, CLAIM_ID,
)

NOW = "2026-12-10T05:15:00+00:00"
MOTION_CASE = "radar:commercial:ingresos-ypai-motion-performer-co-20261124"
MOTION_URL = "https://freelancer.ypai.ai/jobs/openings/motion-performer-co"
MOTION_UUID = "00000000-0000-4000-8000-000000000001"


def handoff():
    f = load_shared_speech_fixture()
    return prepare_ypai_speech_authorization_handoff(
        fixture_id=f["fixture_id"], case_key=f["case_key"],
        application_url=f["application_url"], fields=f["form_fields"]
    )


def authorization(**overrides):
    a = {
        "fixture_id": FIXTURE_ID, "fixture_sha256": FIXTURE_SHA256,
        "case_key": CASE_KEY, "application_url": APPLICATION_URL, "claim_id": CLAIM_ID,
        "authorization_source": "synthetic_test_only",
        "decision": "authorized_for_simulation_only", "scopes": ["terms_or_privacy"],
        "owner_authorized": False, "zero_cost_verified": True,
        "issued_at": "2026-12-10T05:10:00+00:00",
        "expires_at": "2026-12-10T05:20:00+00:00",
    }
    a.update(overrides)
    return a


class SpeechTests(unittest.TestCase):
    def setUp(self):
        self.lab = SpeechPreattemptHarness()

    def run_lab(self, h=None, a=None, claim=CLAIM_ID):
        return self.lab.run(handoff() if h is None else h,
                            authorization() if a is None else a,
                            claim_id=claim, now=NOW)

    def safe(self, r):
        for k in ("submit_clicked", "submitted", "external_submission", "network_access",
                  "owner_authorized", "consent_touched"):
            self.assertIs(r[k], False)
        self.assertEqual(r["real_reservations"], 0)
        self.assertEqual(r["receipt_writes"], 0)

    def denied(self, r, reason):
        self.safe(r)
        self.assertEqual((r["decision"], r["status"], r["reason"]), ("deny", "blocked", reason))
        self.assertIs(r["claim_recorded_before_attempt"], False)
        self.assertIs(r["attempt_boundary_reached"], False)
        self.assertEqual(r["reservation_mode"], "none")

    def test_valid_speech_boundary_only(self):
        r = self.run_lab()
        self.safe(r)
        self.assertEqual(r["contract"], CONTRACT)
        self.assertEqual(r["status"], "synthetic_attempt_boundary_reached")
        self.assertEqual(r["decision"], "allow_synthetic_attempt")
        self.assertEqual(r["reason"], "synthetic_authorization_valid")
        self.assertEqual((r["case_key"], r["application_url"], r["claim_id"]),
                         (CASE_KEY, APPLICATION_URL, CLAIM_ID))
        self.assertEqual(r["fixture_sha256"], FIXTURE_SHA256)
        self.assertTrue(r["claim_recorded_before_attempt"])
        self.assertTrue(r["attempt_boundary_reached"])
        self.assertEqual(self.lab.synthetic_marker_count, 1)

    def test_motion_handoff_rejected(self):
        h = dict(handoff(), case_key=MOTION_CASE, application_url=MOTION_URL)
        self.denied(self.run_lab(h=h), "fixture_case_url_mismatch")
        self.assertEqual(self.lab.synthetic_marker_count, 0)

    def test_motion_authorization_rejected(self):
        a = authorization(case_key=MOTION_CASE, application_url=MOTION_URL, claim_id=MOTION_UUID)
        self.denied(self.run_lab(a=a), "authorization_case_url_mismatch")
        self.assertEqual(self.lab.synthetic_marker_count, 0)

    def test_expired_at_boundary(self):
        self.denied(self.run_lab(a=authorization(expires_at=NOW)), "authorization_expired")
        self.assertEqual(self.lab.synthetic_marker_count, 0)

    def test_wrong_uuid_rejected(self):
        self.denied(self.run_lab(claim=MOTION_UUID), "fixture_case_url_mismatch")
        self.assertEqual(self.lab.synthetic_marker_count, 0)

    def test_duplicate_no_new_marker(self):
        self.assertTrue(self.run_lab()["attempt_boundary_reached"])
        self.denied(self.run_lab(), "duplicate_claim_case_url")
        self.assertEqual(self.lab.synthetic_marker_count, 1)

    def test_owner_handoff_is_not_authorization(self):
        r = self.lab.run(handoff(), None, claim_id=CLAIM_ID, now=NOW)
        self.denied(r, "authorization_missing")
        self.assertEqual(self.lab.synthetic_marker_count, 0)

    def test_cost_not_verified(self):
        self.denied(self.run_lab(a=authorization(zero_cost_verified=False)), "synthetic_authorization_required")
        self.assertEqual(self.lab.synthetic_marker_count, 0)

    def test_unsafe_handoff_rejected(self):
        self.denied(self.run_lab(h=dict(handoff(), submitted=True)), "handoff_contract_mismatch")
        self.assertEqual(self.lab.synthetic_marker_count, 0)


def response(body):
    r = Mock()
    r.status = 200
    r.read.return_value = json.dumps(body).encode()
    manager = Mock()
    manager.__enter__ = Mock(return_value=r)
    manager.__exit__ = Mock(return_value=False)
    return manager


def readiness(case):
    return {"read_only": True, "external_submission": False,
            "claim_reserved": False, "case_key": case, "safe_to_submit": True,
            "final_form_preflight_verified": True,
            "identity_digest_matches_reviewed_applicant": True}


class MotionRegressionTests(unittest.TestCase):
    def test_speech_response_rejected_by_unchanged_motion_guard(self):
        opener = Mock()
        opener.open.return_value = response(readiness(CASE_KEY))
        record, boundary = Mock(), Mock()
        with patch.dict(os.environ, {"SUBMISSION_TOKEN": "synthetic-token-" + "x"*32}), \
             patch.object(motion, "build_opener", return_value=opener):
            with self.assertRaisesRegex(motion.MotionSubmissionGuardRejected, "readiness_response_invalid"):
                motion.authorize_and_click_motion_once("Synthetic Person", "fixture@example.invalid", record, boundary)
        self.assertEqual(opener.open.call_count, 1)
        record.assert_not_called()
        boundary.assert_not_called()

    def test_normal_motion_unchanged_order(self):
        events = []
        opener = Mock()
        def open_stub(req, **kwargs):
            if req.full_url.endswith("sjm_c360_motion_readiness_bridge_v1"):
                events.append("motion_readiness")
                return response(readiness(MOTION_CASE))
            self.assertTrue(req.full_url.endswith("sjm_c360_motion_claim_bridge_v1"))
            events.append("motion_claim_stub")
            return response({"reserved": True, "form_submitted": False, "claim_id": MOTION_UUID})
        opener.open.side_effect = open_stub
        with patch.dict(os.environ, {"SUBMISSION_TOKEN": "synthetic-token-" + "x"*32}), \
             patch.object(motion, "build_opener", return_value=opener):
            got = motion.authorize_and_click_motion_once(
                "Synthetic Person", "fixture@example.invalid",
                lambda uuid: events.append(("record", uuid)),
                lambda: events.append("simulated_boundary")
            )
        self.assertEqual(got, MOTION_UUID)
        self.assertEqual(events, ["motion_readiness", "motion_claim_stub",
                                  ("record", MOTION_UUID), "simulated_boundary"])
        self.assertEqual(opener.open.call_count, 2)
        api.sync_playwright.assert_not_called()

if __name__ == "__main__":
    unittest.main(verbosity=2)
