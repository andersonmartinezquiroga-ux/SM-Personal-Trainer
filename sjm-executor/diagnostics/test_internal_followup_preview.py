"""Offline acceptance of the exact internal api_v2 entry (no HTTP server)."""
import ast
from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import test_rev240_deployed_receipt_followup as fixtures

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
entry = next(n for n in ast.parse((ROOT / "api_v2.py").read_text()).body
             if isinstance(n, ast.FunctionDef) and n.name == "internal_followup_preview")
namespace = {}
exec(compile(ast.Module(body=[entry], type_ignores=[]), "api_v2.py", "exec"), namespace)
preview = namespace["internal_followup_preview"]


class InternalPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.DeployedReceiptFollowupTests.setUpClass()

    def setUp(self):
        fx = fixtures.DeployedReceiptFollowupTests()
        fx.setUp()
        self.message_id = "b0123456789abcde"
        self.claim = fx.writer_summary["receipt_claim_id"]
        self.bundle = deepcopy(fx.receipt_readback)
        self.bundle.update(ok=True, contract="sjm.rev240.exact-receipt-read/1",
                           checked_message_id=self.message_id, existing_events=[])
        message = fx.fixture_message("positive", message_id=self.message_id)
        self.mail = fixtures.SyntheticGmailReader(fx.signed_provider_result(message))
        self.rpc_calls = []
        def receipt_read(*args):
            self.rpc_calls.append(args)
            return deepcopy(self.bundle)
        self.host = SimpleNamespace(
            read_persisted_receipt=receipt_read,
            read_authenticated_message=self.mail,
            read_authenticated_profile=fixtures.SyntheticGmailProfile(),
            trusted_sender_domains=("example.invalid",),
            sender_dns_resolver=fx.dnsfunc,
        )

    def test_unconfigured_never_reads(self):
        self.assertEqual(preview(self.claim, self.message_id)["status"], "blocked")
        self.assertEqual(preview(self.claim, self.message_id, host_clients=SimpleNamespace())["status"], "blocked")
        self.assertEqual(self.rpc_calls, [])
        self.assertEqual(self.mail.calls, [])

    def test_exact_restart_preview_not_exposing_mail_or_writing(self):
        r = preview(self.claim, self.message_id, host_clients=self.host)
        self.assertEqual(r, {
            "status":"read_only_followup_candidate", "production_followup_allowed":False,
            "storage_writes":0, "automatic_retry_allowed":False,
        })
        self.assertEqual(len(self.rpc_calls), 1)
        self.assertEqual(self.mail.calls, [(self.message_id, True)])

    def test_wrong_message_stops_before_mail(self):
        self.bundle["checked_message_id"] = "aaaaaaaaaaaaaaaa"
        r = preview(self.claim, self.message_id, host_clients=self.host)
        self.assertEqual(r["status"], "blocked")
        self.assertEqual(self.mail.calls, [])
