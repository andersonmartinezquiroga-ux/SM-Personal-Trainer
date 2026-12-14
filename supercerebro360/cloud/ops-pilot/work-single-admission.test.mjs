import test from 'node:test';
import {Worker,isMainThread,parentPort,workerData} from 'node:worker_threads';
import {once} from 'node:events';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {createHash,randomUUID} from 'node:crypto';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {onePilot,pilotKey,fromOwnerSurface} from './work-single-admission.mjs';

const request={action:'request',requestKey:pilotKey};
const receipt={...request,action:'receipt'};
const sha=x=>createHash('sha256').update(x).digest('hex');
function fixture(t){
  const dir=mkdtempSync(join(tmpdir(),'ops40-admission-'));
  const path=join(dir,'queue.sqlite');
  const handles=[];
  t.after(()=>{for(const db of handles)if(db.isOpen)db.close();rmSync(dir,{recursive:true,force:true});});
  const owner={authenticated:true,subject:'owner-fixture',allowedSubject:'owner-fixture',
    sessionActive:true,emailConfirmed:true,uniqueAllowedOwner:true};
  const gate={paused:false,enabled:true,ownerApproved:true,costCOP:0,externalAction:false};
  const worker=randomUUID();
  const context={owner,gate,worker,path};
  function connect(){
    const db=new DatabaseSync(join(dir,'recovery.sqlite'));
    handles.push(db);
    db.prepare('ATTACH DATABASE ? AS sjm_ops').run(path);
    db.exec('PRAGMA busy_timeout=3000');
    const api=onePilot({db,verifiedOwner:()=>owner,policy:()=>gate,worker,
      readMapping:()=>context.mapping});
    return {db,...api};
  }
  const first=connect();
  // This is the only queue. Its relevant columns and CHECK match command_jobs.
  first.db.exec(`CREATE TABLE sjm_ops.command_jobs(
    id INTEGER PRIMARY KEY, request_key TEXT UNIQUE NOT NULL CHECK(length(request_key) BETWEEN 3 AND 150),
    instruction TEXT NOT NULL CHECK(length(instruction) BETWEEN 3 AND 1000),
    intent TEXT NOT NULL,tool_code TEXT,action_code TEXT NOT NULL,target_scope TEXT,
    authorization_level TEXT,status TEXT NOT NULL CHECK(status IN
      ('queued','awaiting_external','completed','needs_authorization','blocked','failed'))) STRICT;
    INSERT INTO sjm_ops.command_jobs(id,request_key,instruction,intent,action_code,status)
      VALUES(70,'control-fixture','diagnostic','diagnostic','diagnostic','completed')`);
  return Object.assign(context,first,{connect});
}
const count=db=>db.prepare('SELECT count(*) AS n FROM sjm_ops.command_jobs').get().n;

if(!isMainThread){
  const {path,worker,gate,owner,barrier}=workerData;
  const db=new DatabaseSync(':memory:');
  db.exec('PRAGMA busy_timeout=4000');
  db.prepare('ATTACH DATABASE ? AS sjm_ops').run(path);
  const api=onePilot({db,worker,verifiedOwner:()=>owner,policy:()=>gate});
  const sync=new Int32Array(barrier);
  Atomics.add(sync,0,1);Atomics.notify(sync,0);
  if(Atomics.wait(sync,0,1,3000)==='timed-out')throw Error('race setup');
  const reply=api.read(request);
  db.close();parentPort.postMessage(reply);
}else{
test('owner gate required on request and readback; only one fixed command',t=>{
  const f=fixture(t);
  for(const k of ['authenticated','sessionActive','emailConfirmed','uniqueAllowedOwner']){
    f.owner[k]=false;
    for(const msg of [request,receipt])assert.throws(()=>f.read(msg),/pilot_denied/);
    f.owner[k]=true;
  }
  for(const [key,value] of Object.entries({paused:true,costCOP:1,externalAction:true,enabled:false,ownerApproved:false})){
    const old=f.gate[key];f.gate[key]=value;
    assert.throws(()=>f.read(request),/pilot_denied/);f.gate[key]=old;
  }
  assert.equal(count(f.db),1);
  const accepted=f.read(request);
  assert.equal(accepted.commandId,71);
  assert.equal(accepted.state,'queued');
  assert.equal(accepted.executionVerified,false);
  for(const field of [{owner:true},{slot:2},{instruction:'another'},{action:'run'},
    {requestKey:randomUUID()},{requestKey:"anything' OR 1=1"}]){
    assert.throws(()=>f.read({...request,...field}),/pilot_denied/);
  }
  assert.equal(f.connect().read(request).commandId,71);
  assert.equal(count(f.db),2);
  assert.equal(f.db.prepare('SELECT status FROM sjm_ops.command_jobs WHERE id=70').get().status,'completed');
});

test('commit then timeout: reopen and read same ID only; absent reply never resends',async t=>{
  const f=fixture(t),calls=[];
  let committed,reader;
  const answer=await fromOwnerSurface(async msg=>{
    calls.push(msg);
    if(msg.action==='request'){
      committed=f.read(msg).commandId;
      f.db.close();
      reader=f.connect();
      throw Error('timeout after commit');
    }
    return reader.read(msg);
  });
  assert.deepEqual(calls,[request,receipt]);
  assert.equal(answer.commandId,committed);
  assert.equal(count(reader.db),2);
  const reopened=await fromOwnerSurface(msg=>reader.read(msg),{resume:true});
  assert.deepEqual(reopened,answer);
  const unknown=[];
  assert.equal((await fromOwnerSurface(msg=>{unknown.push(msg);throw Error('timeout');})).state,'readback_required');
  assert.deepEqual(unknown,[request,receipt]);
});

test('existing different command at fixed key fails closed; rollback leaves no new order',t=>{
  const f=fixture(t);
  f.db.exec("CREATE TRIGGER sjm_ops.fail BEFORE INSERT ON command_jobs BEGIN SELECT RAISE(ABORT,'fixture failure'); END");
  assert.throws(()=>f.read(request),/fixture failure/);
  assert.equal(f.db.isTransaction,false);
  assert.equal(f.read(receipt).state,'not_found');
  f.db.prepare('UPDATE sjm_ops.command_jobs SET request_key=? WHERE id=70').run(pilotKey);
  assert.throws(()=>f.read(request),/pilot_denied/);
  assert.throws(()=>f.read(receipt),/pilot_denied/);
  assert.equal(count(f.db),1);
});

test('one numeric command binds one worker proof; queue status alone cannot certify completion',async t=>{
  const f=fixture(t);
  const {commandId}=f.read(request);
  f.db.prepare("UPDATE sjm_ops.command_jobs SET status='completed' WHERE id=?").run(commandId);
  assert.equal(f.read(receipt).state,'readback_required');
  assert.equal(f.read(receipt).resultVerified,false);
  const orderId=sha(randomUUID()),turnId=randomUUID(),batch=pilotKey+':'+commandId;
  const b={threadId:f.worker,turnId,orderId,slot:1,batch,requestId:pilotKey,
    dispatchedAt:2,artifactKind:'work_document_text'};
  f.mapping={id:orderId,requestId:pilotKey,commandId,worker:f.worker,slot:1,batch,
    receivedAt:1,ownerApproved:true,scope:'bounded_worker_pilot',binding:b};
  const native={threadId:f.worker,latestTurn:{id:turnId,orderId,batch,startedAt:3,status:'running'}};
  const claim='work01-claim:'+orderId;
  const e={panel:{...b,commandId,state:'running',receipt:claim},native,observedAt:5,
    runtime:{...b,receipt:claim,state:'running',startedAt:4,attempts:1}};
  assert.throws(()=>f.correlate({...e,panel:{...e.panel,commandId:70}}),/pilot_denied/);
  const running=f.correlate(e);
  assert.equal(running.executionVerified,true);
  assert.equal(running.resultVerified,false);
  assert.equal((await fromOwnerSurface(f.read,{resume:true})).state,'running');
  const bytes=Buffer.from('offline text');
  const resultRef='deliverables/'+orderId+'/1/documento.txt';
  const result={receipt:'work01-result:'+orderId,state:'completed',resultRef,resultDigest:sha(bytes)};
  Object.assign(e.panel,result);
  Object.assign(e.runtime,result,{finishedAt:6});
  Object.assign(native.latestTurn,{status:'completed',completedAt:7});
  Object.assign(e,{observedAt:8,artifact:bytes});
  const proof={worker:f.worker,orderId,turnId,resultRef,sha256:sha(bytes),bytes:bytes.length,observedAt:8};
  assert.throws(()=>f.correlate(e,{...proof,turnId:randomUUID()}),/pilot_denied/);
  const done=f.correlate(e,proof);
  assert.equal(done.commandId,commandId);
  assert.equal(done.resultVerified,true);
  assert.equal(done.massStartEnabled,false);
  f.db.close();
  const reader=f.connect();
  const reopened=await fromOwnerSurface(reader.read,{resume:true});
  assert.deepEqual(reopened,done);
  assert.deepEqual(reader.read(request),done);
  reader.db.prepare('UPDATE sjm_ops.command_jobs SET id=72 WHERE id=?').run(commandId);
  assert.throws(()=>reader.read(receipt),/pilot_denied/);
  f.mapping.commandId=72;
  f.mapping.batch=f.mapping.binding.batch=pilotKey+':72';
  assert.throws(()=>reader.read(receipt),/binding_unavailable_or_changed/);
  assert.equal(count(reader.db),2);
});
test('two simultaneous owner requests share a unique row, no second enqueue',async t=>{
  const {path,worker,gate,owner,db}=fixture(t);
  const barrier=new SharedArrayBuffer(4);
  const replies=await Promise.all([0,1].map(async()=>{
    const w=new Worker(new URL(import.meta.url),{workerData:{path,worker,gate,owner,barrier}});
    const [result]=await once(w,'message');
    return result;
  }));
  assert.deepEqual(replies[0],replies[1]);
  assert.equal(replies[0].commandId,71);
  assert.equal(count(db),2);
});
test('surface refuses unrelated or contradictory readback after lost response',async()=>{
  for(const change of [{requestKey:'other'},{resultVerified:true},{massStartEnabled:true}]){
    const calls=[];
    const reply=await fromOwnerSurface(msg=>{
      calls.push(msg.action);
      return {requestKey:pilotKey,state:'queued',commandId:71,executionVerified:false,
        resultVerified:false,massStartEnabled:false,...change};
    });
    assert.deepEqual(calls,['request','receipt']);
    assert.equal(reply.commandId,null);
    assert.equal(reply.executionVerified,false);
    assert.equal(reply.state,'readback_required');
  }
});
}
