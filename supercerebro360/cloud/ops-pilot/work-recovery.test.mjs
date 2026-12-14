import {test} from 'node:test';
import assert from 'node:assert/strict';
import {fork,spawn} from 'node:child_process';
import {once} from 'node:events';
import {createInterface} from 'node:readline';
import {DatabaseSync} from 'node:sqlite';
import {mkdtempSync,readFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {fileURLToPath} from 'node:url';
import {randomUUID,createHash} from 'node:crypto';
import {recoverOne} from './work-recovery.mjs';

const file=fileURLToPath(import.meta.url);
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const root=t=>{
  const dir=mkdtempSync(join(tmpdir(),'ops-single-'));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  return dir;
};
function binding(orderId=sha(randomUUID())){
  return {slot:1,threadId:randomUUID(),turnId:randomUUID(),orderId,
    batch:randomUUID(),dispatchedAt:10,artifactKind:'work_document_text'};
}
function sample(b,state,artifact){
  const done=state==='completed',run=done||state==='running';
  const receipt=run?(done?'work01-result:':'work01-claim:')+b.orderId:
    state==='received'?'native:'+b.turnId:null;
  const result=done?{resultDigest:sha(artifact),resultRef:'deliverables/'+b.orderId+'/1/documento.txt'}:{};
  const turn={id:b.turnId,orderId:b.orderId,batch:b.batch,receivedAt:11,
    status:run?state:state==='received'?'queued':'failed'};
  if(run)turn.startedAt=12;
  if(done)turn.completedAt=16;
  if(state==='blocked_quota')turn.errorCode='usage_limit';
  return {panel:{...b,state,receipt,...result},native:{threadId:b.threadId,latestTurn:turn},
    runtime:run?{...b,receipt,state,attempts:1,startedAt:13,...result,...(done?{finishedAt:15}:{})}:null,
    artifact,observedAt:done?17:run?14:11};
}

// A private IPC server per open. Faults stop the real Node process at the SQLite boundary.
if(process.argv[2]==='--server'){
  const db=new DatabaseSync(process.argv[3]);
  let link,crash=false;
  const storage={
    get isTransaction(){return db.isTransaction;},
    prepare:sql=>db.prepare(sql),
    exec(sql){
      if(crash&&sql==='COMMIT')process.kill(process.pid,'SIGKILL');
      db.exec(sql);
    }
  };
  process.on('message',async msg=>{
    if(msg.op==='open'){
      link=recoverOne(storage,msg.b,{initialize:msg.init});
      process.send(link.current());
    }else if(msg.op==='close'){
      db.close(); process.disconnect();
    }else if(msg.op==='timeout'){
      process.send(await link.reconcile(async()=>{throw Error('ambiguous');}));
    }else{
      crash=msg.op==='before';
      const result=msg.op==='read'?await link.reconcile(async()=>msg.e):link.accept(msg.e);
      if(msg.op==='after')process.kill(process.pid,'SIGKILL');
      else process.send(result);
    }
  });
}else{
  async function open(t,path,b,init=false){
    const child=fork(file,['--server',path],{serialization:'advanced',execArgv:['--no-warnings']});
    t.after(()=>{if(child.exitCode===null&&child.signalCode===null)child.kill();});
    async function call(op,e){
      const reply=once(child,['close','before','after'].includes(op)?'exit':'message');
      child.send({op,e,b,init});
      const [value,signal]=await reply;
      if(op==='before'||op==='after')assert.equal(signal,'SIGKILL');
      if(op==='close')assert.equal(value,0);
      return value;
    }
    return {call,view:await call('open')};
  }
  const python=String.raw`
from work01 import Worker
from deliverables import read_verified
import sys,json
class One(Worker):
    def claim(self,role=None):
        item=super().claim(role)
        assert item and item[0]==job and self.status(job)['status']=='running'
        print(json.dumps(dict(state='running',job=item[0])),flush=True)
        assert input()=='finish'
        return item
w=One(sys.argv[1])
job=w.submit_document('Continuidad local','Una sola orden de texto de laboratorio')
assert w.status(job)['status']=='queued'
print(json.dumps(dict(state='received',job=job)),flush=True)
assert input()=='claim'
assert w.run_once(role='06')==job
s=w.status(job)
assert s['status']=='complete' and s['attempts']==1
assert read_verified(w,job)[0]=='documento.txt'
with w.tx() as db:
    assert db.execute('select count(*),sum(attempts) from jobs').fetchone()==(1,1)
print(json.dumps(dict(state='completed',job=job,proof=s['evidence'])),flush=True)
`;
  test('one WORK01 text job; graceful restart, timeout, crash before commit, lost ack after commit', {timeout:20000},async t=>{
    const dir=root(t),path=join(dir,'state.db');
    const child=spawn('python3',['-B','-u','-c',python,dir],{
      cwd:new URL('../../work/',import.meta.url),stdio:['pipe','pipe','inherit'],
      env:{PATH:process.env.PATH,PYTHONPATH:'..',PYTHONOPTIMIZE:'0'}});
    t.after(()=>{if(child.exitCode===null)child.kill();});
    const exit=once(child,'exit');
    const lines=createInterface({input:child.stdout})[Symbol.asyncIterator]();
    const next=async()=>JSON.parse((await lines.next()).value);
    const first=await next(),b=binding(first.job);
    let svc=await open(t,path,b,true);
    assert.equal((await svc.call('accept',sample(b,first.state))).state,'received');
    await svc.call('close');
    child.stdin.write('claim\n');
    const claim=await next();
    assert.ok(claim.job===first.job);
    svc=await open(t,path,b);
    assert.equal(svc.view.state,'received');
    const running=sample(b,claim.state);
    assert.equal((await svc.call('read',running)).state,'running');
    assert.equal((await svc.call('timeout')).readbackRequired,true);
    await svc.call('close');
    child.stdin.end('finish\n');
    const end=await next();
    assert.equal((await exit)[0],0);
    assert.ok(end.job===first.job);
    const artifact=readFileSync(join(dir,'deliverables',b.orderId,'1','documento.txt'));
    const done=sample(b,end.state,artifact);
    assert.ok(done.runtime.resultRef===end.proof.path&&done.runtime.resultDigest===end.proof.sha256);
    svc=await open(t,path,b);
    assert.equal(svc.view.readbackRequired,true);
    await svc.call('before',done);
    svc=await open(t,path,b);
    assert.equal(svc.view.state,'running');
    assert.equal(svc.view.readbackRequired,true);
    const changed=structuredClone(done);
    changed.artifact=artifact;
    changed.runtime.turnId=randomUUID();
    assert.equal((await svc.call('read',changed)).resultVerified,false);
    await svc.call('after',done);
    svc=await open(t,path,b);
    assert.equal(svc.view.state,'completed');
    assert.equal(svc.view.resultVerified,true);
    assert.equal(svc.view.readbackRequired,false);
    assert.equal((await svc.call('accept',done)).action,'duplicate');
    running.observedAt=100;
    assert.equal((await svc.call('accept',running)).action,'ignored');
    assert.equal((await svc.call('accept',sample(b,'completed',Buffer.from('changed')))).action,'ignored');
    assert.equal((await svc.call('timeout')).revision,svc.view.revision);
    await svc.call('close');
    const bytes=readFileSync(path);
    for(const item of [b.threadId,b.turnId,b.orderId,b.batch,artifact])assert.ok(!bytes.includes(item));
    console.log('WORK01 orders=1 attempts=1 outputs=1 IPC_processes=5 forced_crashes=2');
  });
  test('quota stays non-executed across restart; binding cannot be replaced',async t=>{
    const path=join(root(t),'limit.db'),b=binding();
    let svc=await open(t,path,b,true);
    await svc.call('accept',sample(b,'received'));
    await svc.call('read',sample(b,'blocked_quota'));
    await svc.call('close');
    svc=await open(t,path,b);
    assert.equal(svc.view.state,'blocked_quota');
    assert.equal(svc.view.executionVerified,false);
    assert.equal((await svc.call('accept',sample(b,'running'))).executionVerified,false);
    await svc.call('close');
    const db=new DatabaseSync(path);
    try{
      for(const field of ['threadId','turnId','orderId','batch','artifactKind']){
        const alt={...b,[field]:field==='artifactKind'?'work01_html':sha(randomUUID())};
        assert.throws(()=>recoverOne(db,alt,{initialize:true}),/binding_unavailable/);
      }
    }finally{db.close();}
  });
  test('two connections, delayed readback cannot undo closure or trigger another read',async t=>{
    const path=join(root(t),'race.db'),b=binding();
    const a=new DatabaseSync(path),c=new DatabaseSync(path);
    try{
      assert.throws(()=>recoverOne(a,b));
      const left=recoverOne(a,b,{initialize:true}),right=recoverOne(c,b);
      let release,reads=0;
      const delayed=left.reconcile(()=>{reads++;return new Promise(r=>{release=r;});});
      const final=right.accept(sample(b,'completed',Buffer.from('ok')));
      release(sample(b,'received'));
      assert.equal((await delayed).revision,final.revision);
      await left.reconcile(()=>{reads++;});
      assert.equal(reads,1);
      assert.equal(left.current().state,'completed');
      assert.equal(a.prepare('SELECT count(*) n FROM work_recovery').get().n,1);
    }finally{a.close();c.close();}
  });

  test('stale timeout cannot reopen a newer confirmation; inconsistent quota never starts',async t=>{
    const db=new DatabaseSync(join(root(t),'delay.db')),b=binding();
    try{
      const link=recoverOne(db,b,{initialize:true});
      let reject;
      const slow=link.reconcile(()=>new Promise((_,r)=>{reject=r;}));
      const bad=sample(b,'running');
      bad.native.latestTurn.error="You've hit your usage limit";
      assert.equal(link.accept(bad).executionVerified,false);
      const good=await link.reconcile(async()=>sample(b,'received'));
      reject(Error('late timeout'));
      const after=await slow;
      assert.equal(after.action,'superseded');
      assert.equal(after.revision,good.revision);
      assert.equal(after.readbackRequired,false);
      assert.equal(after.executionVerified,false);
    }finally{db.close();}
  });
  test('reopened running checkpoint rejects changed start time and receipt',t=>{
    const path=join(root(t),'timeline.db'),b=binding();
    const first=new DatabaseSync(path);
    recoverOne(first,b,{initialize:true}).accept(sample(b,'running'));
    first.close();
    const second=new DatabaseSync(path);
    try{
      const link=recoverOne(second,b);
      const altered=sample(b,'completed',Buffer.from('text'));
      altered.runtime.startedAt++;
      assert.equal(link.accept(altered).action,'ignored');
      altered.runtime.startedAt--;
      altered.runtime.receipt=altered.panel.receipt='other';
      assert.equal(link.accept(altered).readbackRequired,true);
      assert.equal(link.current().state,'running');
    }finally{second.close();}
  });
}
