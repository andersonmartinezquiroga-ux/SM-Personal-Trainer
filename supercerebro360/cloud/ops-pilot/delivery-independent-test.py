"""Real local process, SQLite and file tests for the isolated WORK01 handoff."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import secrets
import select
import signal
import sqlite3
import subprocess
import tempfile
import threading
import time
import unittest

HERE=Path(__file__).resolve().parent
def now():return time.time_ns()//1_000_000

class Intake:
    def __init__(self, root, expiry=None, delay=0, extra=()):
        self.secret=secrets.token_hex(32)
        self.p=subprocess.Popen(['node','delivery-lab.mjs',str(root),'--independent-queue',
          f'--authority-until-ms={expiry if expiry is not None else now()+60000}',f'--lab-delay-reply-ms={delay}',*extra],
          cwd=HERE,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
        self.send(self.secret)
    def send(self, line):
        self.p.stdin.write(line+'\n');self.p.stdin.flush()
    def request(self,op,key=None):
        self.send(json.dumps(dict(key=key or self.secret,op=op)))
    def receive(self,timeout=4):
        if not select.select([self.p.stdout],[],[],timeout)[0]:
            raise TimeoutError('intake deadline')
        line=self.p.stdout.readline()
        if not line:raise RuntimeError(self.p.stderr.read())
        return json.loads(line)
    def call(self,op,key=None):
        self.request(op,key);return self.receive()
    def close(self):
        if self.p.poll() is None:
            self.p.stdin.close();assert self.p.wait(timeout=4)==0
        self.p.stdout.close();self.p.stderr.close()
    def kill(self):
        if self.p.poll() is None:
            self.p.kill();self.p.wait(timeout=4)
        self.p.stdin.close();self.p.stdout.close();self.p.stderr.close()

class Fixture:
    def __init__(self, test):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        (self.root/'lab-only').touch()
        (self.root/'independent-work-lab').touch()
        self.clients=[];self.workers=[]
        test.addCleanup(self.close)
    def intake(self,**kw):
        c=Intake(self.root,**kw);self.clients.append(c);return c
    def admit(self,**kw):
        c=self.intake(**kw);assert c.call('click')['state']=='queued';c.close()
        return self.row()
    def row(self):
        with sqlite3.connect(self.root/'queue.db') as db:
            db.row_factory=sqlite3.Row
            rows=db.execute('SELECT * FROM command_jobs').fetchall()
            assert len(rows)==1
            return dict(rows[0])
    def count(self):
        with sqlite3.connect(self.root/'queue.db') as db:
            return db.execute('SELECT count(*) FROM command_jobs').fetchone()[0]
    def worker(self,hold=None,seconds=6):
        args=['python3','-B','delivery-worker.py',str(self.root),'--independent-serve',f'--seconds={seconds}']
        if hold:args.append('--lab-hold='+hold)
        p=subprocess.Popen(args,cwd=HERE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
        self.workers.append(p)
        return p
    def complete(self,p=None):
        p=p or self.worker()
        out,err=p.communicate(timeout=12)
        assert p.returncode==0,(out,err,p.returncode)
        assert 'LAB_WORKER_TERMINAL' in out
        return self.row()
    def hold(self,p,stage):
        end=time.monotonic()+6
        while time.monotonic()<end:
            if not select.select([p.stdout],[],[],.15)[0]:continue
            line=p.stdout.readline()
            if 'LAB_HOLD '+stage in line:return
            if not line:break
        raise AssertionError('worker did not reach '+stage)
    def proof(self):
        c=self.intake();r=c.call('read');c.close()
        assert r['state']=='verified',r
        proof=r['receipt'];assert len(proof['receiptId'])==64
        assert hashlib.sha256(self.artifact().read_bytes()).hexdigest()==proof['sha256']
        return proof
    def artifact(self):
        paths=list(self.root.glob('deliverables/*/*/documento.txt'))
        assert len(paths)==1,paths
        return paths[0]
    def close(self):
        for c in self.clients:
            if c.p.poll() is None:c.kill()
        for p in self.workers:
            if p.poll() is None:p.kill();p.wait(timeout=4)
            if p.stdout and not p.stdout.closed:p.stdout.close()
            if p.stderr and not p.stderr.closed:p.stderr.close()
        self.temp.cleanup()

class IndependentTests(unittest.TestCase):
    def test_disconnected_intake_then_independent_process_and_same_receipt(self):
        f=Fixture(self);r=f.admit();assert r['started_at'] is None
        pre=json.loads(r['result']);assert pre['dispatch_state']=='claimed_once'
        self.assertTrue(all(c.p.poll() is not None for c in f.clients))
        f.complete()
        proof=f.proof();self.assertEqual(proof['attemptId'],pre['dispatch_attempt'])
        mtime=f.artifact().stat().st_mtime_ns
        c=f.intake();self.assertEqual(c.call('click')['receipt'],proof);c.close()
        f.complete();self.assertEqual(f.proof(),proof)
        self.assertEqual(f.artifact().stat().st_mtime_ns,mtime)
        self.assertEqual(f.count(),1)
        with sqlite3.connect(f.root/'queue.db') as db:
            self.assertEqual(db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),[('command_jobs',)])
        self.assertFalse((f.root/'work.sqlite').exists())

    def test_simultaneous_clients_and_two_independent_workers(self):
        f=Fixture(self);a,b=f.intake(),f.intake();barrier=threading.Barrier(2)
        def click(c):barrier.wait(timeout=4);return c.call('click')
        with concurrent.futures.ThreadPoolExecutor(2) as ex:
            replies=list(ex.map(click,[a,b]))
        self.assertIn('queued',[x['state'] for x in replies])
        a.close();b.close()
        before=f.row();w1,w2=f.worker(),f.worker()
        f.complete(w1);f.complete(w2)
        self.assertEqual(f.count(),1);proof=f.proof()
        self.assertEqual(proof['attemptId'],json.loads(before['result'])['dispatch_attempt'])
        self.assertEqual(json.loads(f.row()['result'])['recoveryCount'],0)
        self.assertEqual(f.proof(),proof)

    def test_actual_ack_timeout_kill_intake_then_same_reservation(self):
        f=Fixture(self);c=f.intake(delay=1500);c.request('click')
        # Wait for the committed witness while the acknowledgement is withheld.
        deadline=time.monotonic()+4
        while time.monotonic()<deadline:
            try:
                before=f.row()
                if before['result']:break
            except (sqlite3.Error,AssertionError):pass
            time.sleep(.03)
        else:self.fail('reservation not committed')
        with self.assertRaises(TimeoutError):c.receive(.05)
        c.kill()
        d=f.intake();self.assertEqual(d.call('click')['state'],'queued');d.close()
        f.complete()
        self.assertEqual(f.proof()['attemptId'],json.loads(before['result'])['dispatch_attempt'])
        self.assertEqual(f.count(),1)

    def test_worker_already_polling_without_a_client(self):
        f=Fixture(self);w=f.worker()
        self.assertIsNone(w.poll())
        f.admit();f.complete(w)
        self.assertEqual(f.proof()['commandId'],f.row()['id'])

    def test_expired_session_and_wrong_key_cannot_admit(self):
        f=Fixture(self);c=f.intake(expiry=now()-10)
        self.assertEqual(c.call('click')['state'],'denied');c.close()
        d=f.intake();self.assertEqual(d.call('click','0'*64)['state'],'denied');d.close()
        self.assertEqual(f.count(),0);self.assertFalse((f.root/'single-attempt.json').exists())

    def test_expiry_after_admission_before_claim(self):
        f=Fixture(self);end=now()+1000;f.admit(expiry=end)
        time.sleep(max(0,(end-now())/1000)+.07)
        f.complete()
        self.assertEqual(f.row()['status'],'blocked')
        c=f.intake();self.assertEqual(c.call('read')['state'],'authorization_expired')
        self.assertEqual(c.call('click')['state'],'authorization_expired');c.close()
        self.assertFalse((f.root/'deliverables').exists());self.assertEqual(f.count(),1)

    def test_sigkill_after_claim_and_recovery_same_attempt(self):
        f=Fixture(self);before=f.admit();w=f.worker('after-claim')
        f.hold(w,'after-claim');w.kill();w.wait(timeout=4)
        self.assertEqual(w.returncode,-signal.SIGKILL)
        self.assertFalse((f.root/'deliverables').exists())
        midway=f.row();self.assertEqual(json.loads(midway['result'])['dispatch_state'],'local_running')
        f.complete()
        self.assertEqual(f.proof()['attemptId'],json.loads(before['result'])['dispatch_attempt'])
        self.assertEqual(f.row()['started_at'],midway['started_at'])
        self.assertEqual(json.loads(f.row()['result'])['recoveryCount'],1)

    def test_sigkill_after_artifact_reconciles_even_after_expiry_without_rewrite(self):
        f=Fixture(self);end=now()+2000;before=f.admit(expiry=end)
        w=f.worker('after-artifact');f.hold(w,'after-artifact')
        p=f.artifact();stamp=(p.stat().st_ino,p.stat().st_mtime_ns,p.read_bytes())
        w.kill();w.wait(timeout=4)
        self.assertEqual(w.returncode,-signal.SIGKILL)
        self.assertIsNone(f.row()['evidence'])
        time.sleep(max(0,(end-now())/1000)+.05)
        f.complete()
        self.assertEqual((p.stat().st_ino,p.stat().st_mtime_ns,p.read_bytes()),stamp)
        self.assertEqual(f.proof()['attemptId'],json.loads(before['result'])['dispatch_attempt'])
        self.assertEqual(json.loads(f.row()['result'])['recoveryCount'],0)

    def test_sigkill_then_expired_authority_does_not_restart_execution(self):
        f=Fixture(self);end=now()+1800;f.admit(expiry=end)
        w=f.worker('after-claim');f.hold(w,'after-claim');w.kill();w.wait(timeout=4)
        time.sleep(max(0,(end-now())/1000)+.05)
        f.complete();self.assertEqual(f.row()['status'],'blocked')
        self.assertFalse((f.root/'deliverables').exists())

    def test_foreign_receipt_and_tampered_artifact_are_rejected(self):
        f=Fixture(self);f.admit();f.complete();proof=f.proof()
        original=f.row()['evidence'];other=json.loads(original)
        other['attempt']='aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa'
        with sqlite3.connect(f.root/'queue.db') as db:
            db.execute('UPDATE command_jobs SET evidence=?',(json.dumps(other),))
        c=f.intake();self.assertEqual(c.call('read')['state'],'readback_required');c.close()
        with sqlite3.connect(f.root/'queue.db') as db:
            db.execute('UPDATE command_jobs SET evidence=?',(original,))
        p=f.artifact();data=p.read_bytes();p.write_bytes(b'x'*len(data))
        c=f.intake();r=c.call('read');self.assertEqual(r['state'],'readback_required');self.assertNotIn('receipt',r);c.close()
        p.write_bytes(data)
        self.assertEqual(f.proof(),proof)

    def test_lost_queue_with_durable_witness_cannot_recreate_order(self):
        f=Fixture(self);f.admit();before=(f.root/'single-attempt.json').read_bytes()
        with sqlite3.connect(f.root/'queue.db') as db:db.execute('DELETE FROM command_jobs')
        c=f.intake();self.assertEqual(c.call('click')['state'],'readback_required');c.close()
        self.assertEqual(f.count(),0);self.assertEqual((f.root/'single-attempt.json').read_bytes(),before)
        self.assertFalse((f.root/'deliverables').exists())

    def test_modified_witness_never_runs(self):
        f=Fixture(self);f.admit()
        witness=f.root/'single-attempt.json';record=json.loads(witness.read_bytes());record['job']='0'*64
        witness.write_text(json.dumps(record))
        p=f.worker(seconds=1);p.communicate(timeout=5);self.assertEqual(p.returncode,2)
        c=f.intake();self.assertEqual(c.call('read')['state'],'readback_required');c.close()
        self.assertIsNone(f.row()['started_at']);self.assertFalse((f.root/'deliverables').exists())

    def test_transaction_abort_not_misreported_as_durable_admission(self):
        f=Fixture(self);c=f.intake(extra=['--abort-reservation'])
        self.assertEqual(c.call('click')['state'],'readback_required');c.close()
        self.assertIsNone(f.row()['result'])
        d=f.intake();self.assertEqual(d.call('click')['state'],'readback_required');d.close()
        self.assertFalse((f.root/'single-attempt.json').exists())
        self.assertFalse((f.root/'deliverables').exists())

    def test_second_interruption_never_creates_third_computation(self):
        f=Fixture(self);f.admit()
        for _ in range(2):
            w=f.worker('after-claim');f.hold(w,'after-claim');w.kill();w.wait(timeout=4)
        r=f.row();self.assertEqual(json.loads(r['result'])['recoveryCount'],1)
        w=f.worker(seconds=1);w.communicate(timeout=5);self.assertEqual(w.returncode,2)
        self.assertEqual(f.row(),r);self.assertFalse((f.root/'deliverables').exists())
        c=f.intake();self.assertEqual(c.call('read')['state'],'readback_required');c.close()

    def test_unknown_admission_is_held_no_worker_dispatch(self):
        f=Fixture(self);c=f.intake(extra=['--missing'])
        self.assertEqual(c.call('click')['state'],'readback_required');c.close()
        before=f.row();self.assertEqual(json.loads(before['result'])['dispatch_state'],'native_admission_unknown')
        w=f.worker(seconds=1);w.communicate(timeout=5);self.assertEqual(w.returncode,2)
        self.assertEqual(f.row(),before)
        c=f.intake();self.assertEqual(c.call('click')['state'],'readback_required');c.close()
        self.assertFalse((f.root/'deliverables').exists())

    def test_deleted_queue_file_with_witness_is_not_recreated(self):
        f=Fixture(self);f.admit()
        (f.root/'queue.db').unlink()
        p=subprocess.run(['python3','-B','delivery-independent-cli.py',str(f.root),'read'],
          cwd=HERE,text=True,capture_output=True,timeout=12)
        self.assertEqual(p.returncode,2)
        self.assertEqual(json.loads(p.stdout),{'state':'readback_required'})
        self.assertFalse((f.root/'queue.db').exists())
        self.assertTrue((f.root/'single-attempt.json').exists())

if __name__=='__main__':
    if not __debug__:raise SystemExit('assertions required')
    unittest.main(verbosity=2)
