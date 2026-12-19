"""Offline tests for bounded receipt restoration after IA 360 reopening."""
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).parent))
import ia360_receipt_batch_recovery as batch

IDS = ["ad70b7ee-9327-425b-a88c-7e46a80ae1dd",
       "63d0f01c-e6cc-4010-b833-4ce08c82220a"]


def main():
    with patch.object(batch, "recover_http_receipt", return_value={
        "http_status": 200, "body": {"state": "needs_approval", "resubmit": False}
    }) as read:
        result = batch.recover_receipt_batch(object(), IDS, "owner", "owner")
        assert result["http_status"] == 200
        assert len(result["body"]["receipts"]) == 2
        assert read.call_count == 2
        assert result["body"]["resubmit"] is False
    with patch.object(batch, "recover_http_receipt") as read:
        for values in ([], IDS * 11, IDS[:1] * 2, ["bad-uuid"], "bad"):
            assert batch.recover_receipt_batch(object(), values, "owner", "owner")["http_status"] == 400
        assert batch.recover_receipt_batch(object(), IDS, "other", "owner")["http_status"] == 401
        read.assert_not_called()
    with patch.object(batch, "recover_http_receipt", side_effect=[
        {"http_status": 200, "body": {"state": "pending", "resubmit": False}},
        {"http_status": 503, "body": {"error": "receipt_temporarily_unavailable", "resubmit": False}}
    ]):
        assert batch.recover_receipt_batch(object(), IDS, "owner", "owner")["http_status"] == 503
    print("bounded receipt recovery: OK")


if __name__ == "__main__":
    main()
