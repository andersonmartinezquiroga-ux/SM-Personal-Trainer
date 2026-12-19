"""Offline checks of the authenticated task composition boundary."""
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).parent))
import ia360_authenticated_task_service as svc


def test_submit_and_reopen():
    with patch.object(svc, "enqueue_authenticated", return_value={
        "id": "task-1", "created": True
    }) as submit, patch.object(svc, "read_authenticated_receipt", return_value={
        "id": "task-1", "state": "needs_approval"
    }) as read:
        result = svc.submit_and_read_receipt(object(), {"intent": "test"}, "owner", "owner")
        assert result["receipt"]["state"] == "needs_approval"
        assert result["external_submission"] is False
        assert submit.call_count == 1
        assert read.call_count == 1
        svc.reopen_receipt(object(), "task-1", "owner", "owner")
        assert submit.call_count == 1  # reopening cannot enqueue


def test_missing_receipt_fails_closed():
    with patch.object(svc, "enqueue_authenticated", return_value={
        "id": "task-2", "created": False
    }), patch.object(svc, "read_authenticated_receipt", return_value={
        "state": "not_found"
    }):
        try:
            svc.submit_and_read_receipt(object(), {}, "owner", "owner")
        except RuntimeError as exc:
            assert str(exc) == "committed_task_receipt_missing"
        else:
            raise AssertionError("Missing receipt must fail closed")


def test_invalid_owner_does_not_call_receipt():
    with patch.object(svc, "enqueue_authenticated", side_effect=PermissionError("lab_owner_mismatch")), patch.object(svc, "read_authenticated_receipt") as read:
        try:
            svc.submit_and_read_receipt(object(), {}, "other", "owner")
        except PermissionError:
            pass
        else:
            raise AssertionError("Owner mismatch must be rejected")
        read.assert_not_called()


def test_http_recovery_without_resubmission():
    with patch.object(svc, "enqueue_authenticated") as submit, patch.object(
        svc, "reopen_receipt", return_value={"state": "needs_approval"}
    ) as read:
        result = svc.recover_http_receipt(object(), "task-1", "owner", "owner")
        assert result["http_status"] == 200
        assert result["body"]["state"] == "needs_approval"
        assert result["body"]["resubmit"] is False
        assert read.call_count == 1
        submit.assert_not_called()
    with patch.object(svc, "reopen_receipt") as read:
        assert svc.recover_http_receipt(object(), "task-1", "", "owner")["http_status"] == 401
        read.assert_not_called()
    with patch.object(svc, "reopen_receipt", side_effect=PermissionError("lab_owner_mismatch")):
        result = svc.recover_http_receipt(object(), "task-1", "owner", "owner")
        assert result["http_status"] == 401
        assert result["body"]["resubmit"] is False
    with patch.object(svc, "reopen_receipt", side_effect=RuntimeError("db down")):
        result = svc.recover_http_receipt(object(), "task-1", "owner", "owner")
        assert result["http_status"] == 503
        assert result["body"]["resubmit"] is False
    with patch.object(svc, "reopen_receipt", side_effect=ValueError("invalid_task_id")):
        assert svc.recover_http_receipt(object(), "bad", "owner", "owner")["http_status"] == 400


if __name__ == "__main__":
    test_submit_and_reopen()
    test_missing_receipt_fails_closed()
    test_invalid_owner_does_not_call_receipt()
    test_http_recovery_without_resubmission()
    print("authenticated task composition: OK")
