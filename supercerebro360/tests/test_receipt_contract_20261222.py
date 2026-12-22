"""Offline acceptance checks for IA360 -> Súpercerebro -> Kairós receipts.

No network, secrets, external submissions or database writes. Run:
python -m unittest discover -s supercerebro360/tests -p 'test_receipt_contract_20261222.py'
"""
import unittest
from datetime import datetime, timezone

REQUIRED = ("correlation_id", "command_id", "actor", "status", "timestamp", "evidence_sha256")
VALID = {"accepted", "running", "succeeded", "failed", "blocked"}

def validate_receipt(receipt, expected_command_id):
    if not isinstance(receipt, dict) or any(not receipt.get(k) for k in REQUIRED):
        return False
    if receipt["command_id"] != expected_command_id or receipt["status"] not in VALID:
        return False
    digest = receipt["evidence_sha256"]
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        return False
    try:
        stamp = datetime.fromisoformat(receipt["timestamp"].replace("Z", "+00:00"))
        return stamp.tzinfo is not None and stamp.utcoffset() is not None
    except (ValueError, TypeError, AttributeError):
        return False

class ReceiptContractTests(unittest.TestCase):
    def setUp(self):
        self.receipt = dict(correlation_id="c-1", command_id="cmd-1", actor="kairos",
                            status="succeeded", timestamp="2026-12-22T12:00:00Z",
                            evidence_sha256="a"*64)

    def test_valid_receipt(self):
        self.assertTrue(validate_receipt(self.receipt, "cmd-1"))

    def test_rejects_foreign_command(self):
        self.assertFalse(validate_receipt(self.receipt, "cmd-2"))

    def test_rejects_missing_evidence(self):
        self.receipt.pop("evidence_sha256")
        self.assertFalse(validate_receipt(self.receipt, "cmd-1"))

    def test_rejects_invalid_status(self):
        self.receipt["status"] = "done-ish"
        self.assertFalse(validate_receipt(self.receipt, "cmd-1"))

    def test_rejects_missing_correlation(self):
        self.receipt["correlation_id"] = ""
        self.assertFalse(validate_receipt(self.receipt, "cmd-1"))

    def test_rejects_empty_actor(self):
        self.receipt["actor"] = ""
        self.assertFalse(validate_receipt(self.receipt, "cmd-1"))

    def test_rejects_uppercase_digest(self):
        self.receipt["evidence_sha256"] = "A" * 64
        self.assertFalse(validate_receipt(self.receipt, "cmd-1"))

    def test_rejects_nonstring_timestamp(self):
        self.receipt["timestamp"] = 12345
        self.assertFalse(validate_receipt(self.receipt, "cmd-1"))

    def test_rejects_malformed_digest(self):
        self.receipt["evidence_sha256"] = "g" * 64
        self.assertFalse(validate_receipt(self.receipt, "cmd-1"))

    def test_rejects_naive_timestamp(self):
        self.receipt["timestamp"] = "2026-12-22T12:00:00"
        self.assertFalse(validate_receipt(self.receipt, "cmd-1"))

if __name__ == "__main__":
    unittest.main()
