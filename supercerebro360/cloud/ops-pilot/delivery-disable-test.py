"""Only the kill switch. Never starts the worker or submits any job."""
import runpy
import sqlite3
import tempfile
from pathlib import Path

if not __debug__: raise RuntimeError()
Lab=runpy.run_path(str(Path(__file__).with_name('delivery-acceptance.py')))['Lab']
with tempfile.TemporaryDirectory() as tmp:
    lab=Lab(tmp)
    assert lab.call('rollback','00'*32)=='denied'
    assert lab.call('read')=='ready'
    assert lab.call('rollback')=='disabled'
    lab.close()
    reopened=Lab(tmp)
    assert reopened.call('read')=='disabled'
    assert reopened.call('click')=='disabled'
    reopened.close()
    with sqlite3.connect(tmp+'/queue.db') as db:
        assert db.execute('SELECT count(*) FROM command_jobs').fetchone()==(0,)
    print('PASS rollback persists across restart; 0 admissions')
