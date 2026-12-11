"""Run with the same exact writer checkout as the Chat 8 acceptance suite."""
from copy import deepcopy
import unittest

import test_rev240_deployed_receipt_followup as fixtures
from rev240_exact_followup_adapter import consume_exact_reader, resume_exact_reader
from rev240_deployed_receipt_followup import APPLICATION_URL, CASE_KEY, FollowupBlocked


class ExactReaderBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.DeployedReceiptFollowupTests.setUpClass()

    def setUp(self):
        self.fx = fixtures.DeployedReceiptFollowupTests()
        self.fx.setUp()
        message = self.fx.fixture_message("positive", message_id="b0123456789abcde")
        self.adapter, self.mail, _ = self.fx.identity_adapter(message)
        self.message_id = message["id"]
        self.claim_id = self.fx.writer_summary["receipt_claim_id"]
        self.bundle = deepcopy(self.fx.receipt_readback)
        self.bundle.update(ok=True, checked_message_id=self.message_id, existing_events=[])
        self.calls = []

    def read(self, *args):
        self.calls.append(args)
        return deepcopy(self.bundle)

    def consume(self):
        return consume_exact_reader(
            self.read, self.claim_id, self.message_id, self.fx.writer_summary, self.adapter
        )

    def test_exact_bundle_and_authenticated_fixture(self):
        result = self.consume()
        self.assertEqual(self.calls, [(self.claim_id, CASE_KEY, APPLICATION_URL, self.message_id)])
        self.assertTrue(result["synthetic_only"])
        self.assertFalse(result["production_followup_allowed"])
        self.assertEqual(result["storage_writes"], 0)
        self.assertEqual(len(self.mail.calls), 1)

    def test_checked_a_cannot_be_reused_to_read_b(self):
        self.bundle["checked_message_id"] = "aaaaaaaaaaaaaaaa"
        with self.assertRaisesRegex(FollowupBlocked, "exact_reader_checked_message_mismatch"):
            self.consume()
        self.assertEqual(self.mail.calls, [])

    def test_old_helper_without_echo_fails_closed(self):
        self.bundle.pop("checked_message_id")
        with self.assertRaisesRegex(FollowupBlocked, "exact_reader_checked_message_mismatch"):
            self.consume()
        self.assertEqual(self.mail.calls, [])

    def test_existing_event_does_not_produce_second_candidate(self):
        self.bundle["existing_events"] = [
            {"gmail_message_id": self.message_id, "case_key": CASE_KEY,
             "application_url": APPLICATION_URL}
        ]
        with self.assertRaises(FollowupBlocked):
            self.consume()

    def test_missing_fresh_writer_summary_cannot_be_fabricated(self):
        self.fx.writer_summary = None
        with self.assertRaisesRegex(FollowupBlocked, "deployed_writer_summary_missing"):
            self.consume()
        self.assertEqual(self.mail.calls, [])

    def test_restart_uses_only_persisted_bundle_and_checked_identity(self):
        self.fx.writer_summary = None
        self.bundle["contract"] = "sjm.rev240.exact-receipt-read/1"
        result = resume_exact_reader(self.read, self.claim_id, self.message_id, self.adapter)
        self.assertTrue(result["synthetic_only"])
        self.assertFalse(result["production_followup_allowed"])
        self.assertEqual(result["storage_writes"], 0)

    def test_restart_requires_exact_reader_contract(self):
        with self.assertRaisesRegex(FollowupBlocked, "durable_receipt_contract_invalid"):
            resume_exact_reader(self.read, self.claim_id, self.message_id, self.adapter)

    def test_restart_refuses_conflicting_receipt_and_never_reads_mail(self):
        self.bundle["contract"] = "sjm.rev240.exact-receipt-read/1"
        self.bundle["evidence"][0]["employer_reference"] = "OTHER-CLAIM-REF"
        with self.assertRaisesRegex(FollowupBlocked, "persisted_reference_rows_mismatch"):
            resume_exact_reader(self.read, self.claim_id, self.message_id, self.adapter)
        self.assertEqual(self.mail.calls, [])
