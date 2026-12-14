import assert from 'node:assert/strict';
import test from 'node:test';
import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';
import {mkdtempSync,readFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {createHash} from 'node:crypto';
import {once} from 'node:events';
import {normalizeWorkerReadback as read,summarizeWorkerBatch} from './operations-worker-readback.mjs';

const workDir=resolve(new URL('../../work/',import.meta.url).pathname);
const workerScript=String.raw`import json,sys,time,threading
from pathlib import Path
from work01 import Worker

root=Path(sys.argv[1])
started=threading.Event()
release=threading.Event()

class GatedWorker(Worker):
    def _run_locked(self, fail, role=None):
        started_at=int(time.time())
        print(json.dumps({"event":"started","startedAt":started_at}),flush=True)
        started.set()
        if not release.wait(12):
            raise RuntimeError("test gate timed out")
        return super()._run_locked(fail,role)

worker=GatedWorker(root)
dispatched_at=int(time.time())
job=worker.submit("OPS40 worker-order-result E2E","Synthetic local artifact; no external action.")
received_at=int(time.time())
print(json.dumps({"event":"received","job":job,"dispatchedAt":dispatched_at,"receivedAt":received_at}),flush=True)

result={}
def run():
    result["job"]=worker.run_once(role="04")
thread=threading.Thread(target=run)
thread.start()
if not started.wait(12):
    raise SystemExit("worker did not reach claimed/running state")
if sys.stdin.readline().strip() != "continue":
    raise SystemExit("test continuation missing")
release.set()
thread.join(12)
if thread.is_alive():
    raise SystemExit("worker did not finish")
status=worker.status(job)
completed_at=int(time.time())
print(json.dumps({"event":"completed","job":job,"completedAt":completed_at,
    "status":status["status"],"attempts":status["attempts"],"evidence":status["evidence"]}),flush=True)
if result.get("job") != job or status["status"] != "complete" or status["attempts"] != 1:
    raise SystemExit("worker result not complete")
`;
function readNext(iterator,stderr) {
  return Promise.race([
    iterator.next().then(x=>{if(x.done)throw new Error('worker exited before event: '+stderr());return JSON.parse(x.value);}),
    new Promise((_,reject)=>setTimeout(()=>reject(new Error('worker event timeout: '+stderr())),15000))
  ]);
}

test('one existing WORK01 executor completes the same bound order and artifact end to end',async t=>{
  const root=mkdtempSync(join(tmpdir(),'sjm-ops40-worker-e2e-'));
  const child=spawn('python3',['-u','-c',workerScript,root],{cwd:workDir,stdio:['pipe','pipe','pipe']});
  let err='';
  child.stderr.setEncoding('utf8');
  child.stderr.on('data',chunk=>{err+=chunk;});
  const lines=createInterface({input:child.stdout});
  const iterator=lines[Symbol.asyncIterator]();
  t.after(async()=>{
    if(child.exitCode===null&&child.signalCode===null){
      child.kill('SIGTERM');
      await once(child,'exit').catch(()=>{});
    }
    lines.close();
    rmSync(root,{recursive:true,force:true});
  });

  const received=await readNext(iterator,()=>err);
  assert.equal(received.event,'received');
  const threadId='work01-local-role04';
  const batch='ops40-link-e2e-local';
  const binding={slot:1,threadId,turnId:received.job,batch,dispatchedAt:received.dispatchedAt};

  const receivedOutcome=read(binding,{threadId,latestTurn:{
    id:received.job,status:'queued',receivedAt:received.receivedAt
  }},null,received.receivedAt);
  assert.equal(receivedOutcome.state,'received');
  assert.equal(receivedOutcome.receipt.state,'received');

  const started=await readNext(iterator,()=>err);
  assert.equal(started.event,'started');
  const runningOutcome=read(binding,{threadId,latestTurn:{
    id:received.job,status:'in_progress',startedAt:started.startedAt,completedAt:null
  }},{threadId,turnId:received.job,batch,state:'running',
    receipt:'work01-claim:'+received.job,startedAt:started.startedAt},started.startedAt);
  assert.equal(runningOutcome.state,'running');
  assert.equal(runningOutcome.receipt.state,'running');

  child.stdin.write('continue\n');
  const completed=await readNext(iterator,()=>err);
  assert.equal(completed.event,'completed');
  assert.equal(completed.job,received.job);
  assert.equal(completed.status,'complete');
  assert.equal(completed.attempts,1);
  const observedAt=completed.completedAt;
  const completedOutcome=read(binding,{threadId,latestTurn:{
    id:received.job,status:'complete',startedAt:started.startedAt,completedAt:completed.completedAt
  }},{threadId,turnId:received.job,batch,state:'completed',
    receipt:'work01-result:'+received.job,startedAt:started.startedAt,
    finishedAt:completed.completedAt,resultRef:completed.evidence.path,
    resultDigest:completed.evidence.sha256},observedAt);
  assert.equal(completedOutcome.state,'completed');
  assert.equal(completedOutcome.receipt.resultRef,completed.evidence.path);

  const artifact=readFileSync(join(root,completed.evidence.path));
  const digest=createHash('sha256').update(artifact).digest('hex');
  assert.equal(digest,completed.evidence.sha256);
  assert.equal(digest,completedOutcome.receipt.resultDigest);
  assert.match(completed.evidence.path,/index\.html$/);

  const exit=await once(child,'exit');
  assert.equal(exit[0],0,err);
  console.log('OPS40_WORKER_ORDER_RESULT_E2E_PASS='+JSON.stringify({
    executor:'existing WORK01 local runtime',slot:1,orderId:received.job,
    states:['received','running','completed'],attempts:1,
    artifact:completed.evidence.path,sha256:digest,
    liveChatThreadVerified:false,scope:'local_synthetic_order_no_external_action'
  }));
});

test('received is not started; quota refusal is a separate blocked state',()=>{
  const binding={slot:2,threadId:'worker-02',turnId:'turn-02',batch:'batch-40',dispatchedAt:100};
  const received=read(binding,{threadId:binding.threadId,latestTurn:{
    id:binding.turnId,status:'queued',receivedAt:101
  }},null,102);
  const blocked=read(binding,{threadId:binding.threadId,latestTurn:{
    id:binding.turnId,status:'failed',errorCode:'usage_limit',receivedAt:101
  }},null,102);
  assert.equal(received.state,'received');
  assert.equal(received.receipt.source,'authorized_native_readback');
  assert.equal(blocked.state,'blocked_quota');
  assert.equal(blocked.receipt,null);
  assert.equal(blocked.observation.reason,'usage_limit');
});

test('40-slot accounting separates receipt, execution, result and quota block',()=>{
  const batch={id:'batch-40',startedAt:100,observedAt:130,
    roster:Array.from({length:40},(_,i)=>({slot:i+1,worker:'worker-'+(i+1)}))};
  const b=(slot)=>({slot,threadId:'worker-'+slot,turnId:'turn-'+slot,batch:batch.id,dispatchedAt:101});
  const receivedBinding=b(1),runningBinding=b(2),completedBinding=b(3),blockedBinding=b(4);
  const received=read(receivedBinding,{threadId:receivedBinding.threadId,latestTurn:{
    id:receivedBinding.turnId,status:'queued',receivedAt:102
  }},null,103);
  const running=read(runningBinding,{threadId:runningBinding.threadId,latestTurn:{
    id:runningBinding.turnId,status:'in_progress',startedAt:110,completedAt:null
  }},{threadId:runningBinding.threadId,turnId:runningBinding.turnId,batch:batch.id,
    state:'running',receipt:'run-2',startedAt:111},112);
  const completed=read(completedBinding,{threadId:completedBinding.threadId,latestTurn:{
    id:completedBinding.turnId,status:'completed',startedAt:110,completedAt:120
  }},{threadId:completedBinding.threadId,turnId:completedBinding.turnId,batch:batch.id,
    state:'completed',receipt:'done-3',startedAt:111,finishedAt:119,
    resultRef:'artifact-3',resultDigest:'a'.repeat(64)},121);
  const blocked=read(blockedBinding,{threadId:blockedBinding.threadId,latestTurn:{
    id:blockedBinding.turnId,status:'failed',errorCode:'usage_limit',receivedAt:102
  }},null,103);
  const summary=summarizeWorkerBatch(batch,[received,running,completed,blocked]);
  assert.deepEqual(summary,{
    expected:40,received:1,started:2,running:1,completed:1,failed:0,
    blockedQuota:1,unverified:36,allStarted:false,allRunning:false,
    allCompleted:false,massStartEnabled:false
  });
});

test('mismatched thread, turn, batch, stale timestamps and missing artifact digest fail closed',()=>{
  const binding={slot:1,threadId:'worker-1',turnId:'turn-1',batch:'batch',dispatchedAt:100};
  const native={threadId:'worker-1',latestTurn:{id:'turn-1',status:'completed',startedAt:101,completedAt:103}};
  const runtime={threadId:'worker-1',turnId:'turn-1',batch:'batch',state:'completed',
    receipt:'r1',startedAt:102,finishedAt:102,resultRef:'artifact',resultDigest:'b'.repeat(64)};
  assert.equal(read(binding,{...native,threadId:'other'},runtime,104).state,'unbound_readback');
  assert.equal(read(binding,{threadId:'worker-1',latestTurn:{...native.latestTurn,id:'other'}},runtime,104).state,'unbound_readback');
  assert.equal(read(binding,native,{...runtime,batch:'other'},104).state,'unverified_execution');
  assert.equal(read(binding,native,{...runtime,resultDigest:null},104).state,'unverified_execution');
  assert.equal(read(binding,native,runtime,99).state,'invalid_binding');
});
