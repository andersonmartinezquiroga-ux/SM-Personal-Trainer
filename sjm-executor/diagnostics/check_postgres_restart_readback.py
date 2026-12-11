"""Consume the synthetic PostgreSQL execution output in a fresh process."""
import json
import sys
from datetime import datetime, timedelta

from rev240_deployed_receipt_followup import AuthenticatedGmailReply, _IDENTITY_SEAL
from rev240_exact_followup_adapter import resume_exact_reader

lines = [line.split("EXACT_RESTART_JSON:", 1)[1].strip()
         for line in sys.stdin if "EXACT_RESTART_JSON:" in line]
bundles = []
for line in lines:
    try:
        bundles.append(json.loads(line))
    except json.JSONDecodeError:
        pass  # Single-user may echo the SQL statement as well as the NOTICE.
assert len(bundles) == 1, "expected one PostgreSQL readback"
bundle = bundles[0]
bundle["fixture_mode"] = "synthetic_test_only"
claim = bundle["claims"][0]
receipt = bundle["receipts"][0]
mid = "b0123456789abcde"
assert bundle["checked_message_id"] == mid
reference = "YPAI-CI-SYNTH-REV240-008"
assert receipt["employer_reference"] == reference


def read_exact(uuid, case, url, message_id):
    assert (uuid, case, url, message_id) == (
        claim["claim_id"], claim["case_key"], claim["application_url"], mid)
    return bundle


class OfflineIdentity:
    def authenticate(self, message_id):
        assert message_id == mid
        received = datetime.fromisoformat(receipt["received_at"]) + timedelta(seconds=1)
        return AuthenticatedGmailReply(
            "gmail", mid, "synthetic-thread", "sender@example.invalid",
            "example.invalid", "recipient@example.invalid", received.isoformat(),
            "Application update",
            f"Application ID: {reference}\nYour application has been shortlisted.",
            _seal=_IDENTITY_SEAL,
        )


result = resume_exact_reader(read_exact, claim["claim_id"], mid, OfflineIdentity())
assert result["status"] == "read_only_followup_candidate"
assert result["synthetic_only"] is True
assert result["production_followup_allowed"] is False
assert result["storage_writes"] == 0
print("PostgreSQL durable readback consumed in fresh process; zero writes.")
