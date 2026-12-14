"""Exercise the unmodified five process pool and two scoped clients."""
import concurrent.futures
import resource
import secrets
import tempfile
import threading
import time
from pathlib import Path
from acceptance_integral_lab import until, serving, post
from integral_lab import Worker, fleet, supervise, status_api


def exercise(root):
    w = Worker(root/'one')
    other = Worker(root/'two')
    start = time.monotonic()
    pool = fleet(w.root)
    stop = threading.Event()
    thread = threading.Thread(target=supervise, args=(pool,stop))
    thread.start()
    try:
        until(lambda: all(s.child is not None for s in pool.values()))
        # Two different processes exit during idle polling.
        for r in ['02','other']:
            pool[r].child.kill()
        until(lambda: sum(s.restarts for s in pool.values())==2)
        jobs = {w.submit_calculator('sum')}
        for i in range(12):
            jobs.update([w.submit('Lab '+str(i),'Synthetic'),
                         w.submit_research('synthetic',[{'id':str(i),'text':'synthetic'}]),
                         w.submit_data('n,value\n1,'+str(i)+'\n'),
                         w.submit_diagnostic('%032x'%i)])
        with concurrent.futures.ThreadPoolExecutor(8) as ex:
            ids=list(ex.map(lambda _:w.submit('Lab 0','Synthetic'),range(80)))
        assert len(set(ids))==1 and ids[0] in jobs
        until(lambda: all(w.status(j)['status']=='complete' for j in jobs))
        assert all(w.status(j)['attempts']==1 for j in jobs)
        with w.tx() as db:
            assert db.execute('SELECT count(*) FROM jobs').fetchone()==(49,)
        assert thread.is_alive() and all(s.child.poll() is None for s in pool.values())
        print('PASS roles=5 jobs=49 duplicate_submissions=80 idle_restarts=2')
        k1,k2=secrets.token_urlsafe(40),secrets.token_urlsafe(40)
        with serving(status_api(w,k1)) as a, serving(status_api(other,k2)) as b:
            msg=dict(jsonrpc='2.0',id=2,method='tools/call',
                     params=dict(name='work_status',arguments=dict(job=ids[0])))
            assert post(a,k2,msg)[0]==post(b,k1,msg)[0]==401
            assert post(b,k2,msg)[1]['result']['content'][0]['text']=='unknown'
            assert post(a,k1,msg)[1]['result']['content'][0]['text']=='complete'
            print('PASS isolated_applications=2')
    finally:
        stop.set()
        thread.join()
    assert all(s.exhausted for s in pool.values())
    print('seconds=%.3f max_child_kib=%d' % (time.monotonic()-start,
          resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss))


if __name__=='__main__':
    if not __debug__: raise RuntimeError('assertions required')
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp))
