"""Offline regression of session-scoped receipt restore batch."""
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).parent))
import ia360_receipt_restore_batch as batch


def main():
    owner = "sjm-radar-lab-isolated"
    ids = ["ad70b7ee-9327-425b-a88c-7e46a80ae1dd",
           "63d0f01c-e6cc-4010-b833-4ce08c82220a"]
    with patch.object(batch, "recover_http_receipt", return_value={
        "http_status": 200, "body": {"state": "needs_approval", "resubmit": False}
    }) as read:
        result = batch.restore_receipts(object(), ids + [ids[0]], owner, owner)
        assert result["http_status"] == 200
        assert len(result["body"]["receipts"]) == 2
        assert read.call_count == 2
        assert result["body"]["resubmit"] is False
    with patch.object(batch, "recover_http_receipt") as read:
        assert batch.restore_receipts(object(), ids, "other", owner)["http_status"] == 401
        assert batch.restore_receipts(object(), [], owner, owner)["http_status"] == 400
        assert batch.restore_receipts(object(), ids * 11, owner, owner)["http_status"] == 400
        assert batch.restore_receipts(object(), [ids[0], "invalid-uuid"], owner, owner)["http_status"] == 400
        read.assert_not_called()
    with patch.object(batch, "recover_http_receipt", side_effect=[
        {"http_status": 200, "body": {"state": "pending"}},
        {"http_status": 503, "body": {"error": "receipt_temporarily_unavailable", "resubmit": False}}
    ]):
        result = batch.restore_receipts(object(), ids, owner, owner)
        assert result["http_status"] == 503
        assert "receipts" not in result["body"]
    print("authenticated receipt restore batch: OK")


if __name__ == "__main__":
    main()
