"""WORK062: combined coordinator restart, document queue and independent status client."""
import hashlib
import secrets
import tempfile
from pathlib import Path
from integral_lab import Worker,status_api
from acceptance_integral_lab import serving,until
from acceptance_coordinator_recovery_059 import launch,stop_group
from operativo_status_client import WorkStatusClient

def main():
    assert __debug__
    with tempfile.TemporaryDirectory(prefix="sc360-work062-") as tmp:
        root=Path(tmp)
        w=Worker(root)
        first=second=None
        done=w.submit_document("SJM360","Lista de control sintetica.")
        running=w.submit_calculator("sum",priority=10)
        token=secrets.token_urlsafe(40)
        try:
            first=launch(root,True)
            until(lambda:(root/"claim-held").exists() and (root/"claim-held").read_text()==running and w.status(done)["status"]=="complete")
            before=w.status(done)
            path=root/before["evidence"]["path"]
            raw=path.read_bytes()
            assert hashlib.sha256(raw).hexdigest()==before["evidence"]["sha256"]
            with serving(status_api(w,token)) as port:
                client=WorkStatusClient(port,token)
                client.connect()
                assert client.status(done)=="complete"
                assert client.status(running)=="running"
                stop_group(first,True)
                first=None
                second=launch(root)
                until(lambda:client.status(running)=="complete")
                assert client.status(done)=="complete"
            assert w.status(done)==before and path.read_bytes()==raw
            assert w.status(running)["attempts"]==2
            assert w.submit_document("SJM360","Lista de control sintetica.")==done
            with w.tx() as db:
                assert db.execute("SELECT count(*) FROM jobs").fetchone()==(2,)
            print("PASS integrated_coordinator_restart=1 mcp_observed_transition=1 document_preserved=1 stale_attempt_recovered=1 duplicate_jobs=0")
        finally:
            stop_group(first,True)
            stop_group(second)

if __name__=="__main__":
    main()
