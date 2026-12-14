"""Cross-process acceptance of the limited WORK status contract."""
import json
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path
from acceptance_integral_lab import serving
from integral_lab import Worker,status_api
from operativo_status_client import WorkStatusClient

def child():
    cfg=json.load(sys.stdin)
    client=WorkStatusClient(cfg["port"],cfg["token"])
    client.connect()
    return {j:client.status(j) for j in cfg["jobs"]}

def ask(port,token,jobs,ok=True):
    data=json.dumps(dict(port=port,token=token,jobs=jobs))
    proc=subprocess.run([sys.executable,str(Path(__file__).resolve()),"--client"],
                        input=data,text=True,capture_output=True,timeout=12)
    if not ok:
        assert proc.returncode!=0 and token not in proc.stdout+proc.stderr
        return
    assert proc.returncode==0,proc.stderr
    return json.loads(proc.stdout)

def main():
    assert __debug__
    with tempfile.TemporaryDirectory(prefix="sc360-mcp061-") as tmp:
        a,b=(Worker(Path(tmp)/n) for n in ("one","two"))
        done=a.submit("Synthetic one","No real personal data")
        waiting=a.submit("Synthetic two","Pending")
        paused=a.submit("Synthetic three","Paused")
        assert a.control(paused,"pause")
        assert a.run_once(role="04")==done
        other=b.submit("Other application","Private synthetic fixture")
        k1,k2=secrets.token_urlsafe(40),secrets.token_urlsafe(40)
        jobs=[done,waiting,paused,other]
        before=[a.status(j) for j in jobs]
        with serving(status_api(a,k1)) as port1, serving(status_api(b,k2)) as port2:
            assert ask(port1,k1,jobs)=={done:"complete",waiting:"queued",paused:"paused",other:"unknown"}
            assert ask(port2,k2,jobs)=={done:"unknown",waiting:"unknown",paused:"unknown",other:"queued"}
            ask(port1,k2,jobs,False)
            ask(port2,k1,jobs,False)
            ask(port1,k1,["../invalid"],False)
            c=WorkStatusClient(port1,k1)
            try: c.status(done)
            except RuntimeError: pass
            else: raise AssertionError("handshake bypass")
            c.connect()
            assert a.run_once(role="04")==waiting
            assert c.status(waiting)=="complete"
            assert c.status(done)=="complete"
        assert a.status(done)==before[0] and a.status(paused)==before[2]
        assert b.status(other)["status"]=="queued"
        print("PASS independent_client_processes=5 scoped_apps=2 cross_tokens_denied=2 invalid_job_denied=1 handshake_required=1 live_status_transition=1 read_only=1")

if __name__=="__main__":
    if sys.argv[1:]==["--client"]: print(json.dumps(child()))
    elif not sys.argv[1:]: main()
    else: raise ValueError("invalid arguments")
