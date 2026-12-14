"""40 local client identities. No claim of external agents or delivery."""
import secrets, tempfile, time, resource
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from operativo_status_client import WorkStatusClient
from integral_lab import Worker,status_api
from acceptance_integral_lab import serving
from deliverables import read_verified

def run(i):
    with tempfile.TemporaryDirectory() as d:
        w=Worker(Path(d))
        j=w.submit('Operativo '+str(i),'synthetic')
        token=secrets.token_urlsafe(40)
        with serving(status_api(w,token)) as port:
            client=WorkStatusClient(port,token)
            client.connect()
            assert client.status(j)=='queued'
            assert w.run_once(role='04')==j
            assert client.status(j)=='complete'
            assert read_verified(w,j)[0]=='index.html'
            return j
if __name__=='__main__':
    if not __debug__: raise RuntimeError()
    t=time.monotonic()
    with ThreadPoolExecutor(8) as pool:
        assert len(set(pool.map(run,range(40))))==40
    u=resource.getrusage(resource.RUSAGE_SELF)
    print('PASS 40 isolated OPERATIVO clients, 40 verified artifacts, seconds %.3f CPU %.3f peak KiB %d'%(time.monotonic()-t,u.ru_utime+u.ru_stime,u.ru_maxrss))
