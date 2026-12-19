"""No privileged connection or unverified session can enqueue lab work."""
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import ia360_lab_intake_gateway as gateway

OWNER="sjm-radar-lab-isolated"
PAYLOAD={"specialist":"radar","intent":"synthetic no external actions","idempotency_key":"synthetic-test-0001"}

def main():
    with patch.object(gateway,"writer_preflight") as preflight, patch.object(gateway,"submit_and_read_receipt") as submit:
        assert gateway.accept_lab_task(object(),PAYLOAD,"unverified",OWNER)["http_status"]==401
        assert gateway.accept_lab_task(object(),PAYLOAD,"",OWNER)["http_status"]==401
        assert gateway.accept_lab_task(object(),PAYLOAD,None,OWNER)["http_status"]==401
        assert gateway.accept_lab_task(object(),PAYLOAD,{"owner_id":OWNER},OWNER)["http_status"]==401
        assert gateway.accept_lab_task(object(),PAYLOAD,OWNER,"other-lab-owner")["http_status"]==401
        assert gateway.accept_lab_task(object(),{"owner_id":OWNER},OWNER,OWNER)["http_status"]==400
        preflight.assert_not_called()
        submit.assert_not_called()
        preflight.return_value={"ready":False}
        assert gateway.accept_lab_task(object(),PAYLOAD,OWNER,OWNER)["http_status"]==503
        submit.assert_not_called()
        for malformed in (None, False, [], {"ready": "true"}, {"ready": 1}):
            preflight.return_value=malformed
            assert gateway.accept_lab_task(object(),PAYLOAD,OWNER,OWNER)["http_status"]==503
            submit.assert_not_called()
        preflight.side_effect=RuntimeError("database_unavailable")
        assert gateway.accept_lab_task(object(),PAYLOAD,OWNER,OWNER)=={
            "http_status":503,"body":{"error":"writer_preflight_unavailable","resubmit":False}}
        submit.assert_not_called()
        preflight.side_effect=None
        preflight.return_value={"ready":True}
        submit.return_value={"id":"synthetic-id","created":True,"receipt":{"state":"queued"},"external_submission":False}
        assert gateway.accept_lab_task(object(),PAYLOAD,OWNER,OWNER)["http_status"]==201
        assert submit.call_count==1
        submit.side_effect=RuntimeError("commit_status_unknown")
        assert gateway.accept_lab_task(object(),PAYLOAD,OWNER,OWNER)=={
            "http_status":503,"body":{"error":"task_commit_unconfirmed","resubmit":False}}
        submit.side_effect=PermissionError("session_expired")
        assert gateway.accept_lab_task(object(),PAYLOAD,OWNER,OWNER)=={
            "http_status":401,"body":{"error":"session_required","resubmit":False}}
        submit.side_effect=ValueError("invalid_task")
        assert gateway.accept_lab_task(object(),PAYLOAD,OWNER,OWNER)=={
            "http_status":400,"body":{"error":"invalid_task","resubmit":False}}
        submit.side_effect=None
        submit.return_value["created"]=False
        assert gateway.accept_lab_task(object(),PAYLOAD,OWNER,OWNER)["http_status"]==200
    print("fail-closed intake gateway: OK")

if __name__=="__main__":main()
