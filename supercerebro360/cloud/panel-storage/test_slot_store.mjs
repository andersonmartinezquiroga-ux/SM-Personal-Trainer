import assert from 'node:assert/strict';
import {test} from 'node:test';
import {readFileSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Worker,workerData,isMainThread,parentPort} from 'node:worker_threads';
import {open} from './sqlite_fixture.mjs';
const a="70e741a6-607b-427a-b363-82066a4a832e",b="2707e742-3a2c-4ef5-911f-2891455ba799";
if(!isMainThread){
  const {db,store}=open(workerData.file);
  const ready=new Int32Array(workerData.gate);
  Atomics.add(ready,0,1);Atomics.notify(ready,0);
  while(Atomics.load(ready,0)<2)Atomics.wait(ready,0,1,5000);
  try{parentPort.postMessage(await store.request(workerData.key));}finally{db.close();}
}else test('one durable order under concurrent clicks, restart, exact receipt',async(t)=>{
  const path=mkdtempSync(join(tmpdir(),'cloud-control-'));
  t.after(()=>rmSync(path,{recursive:true,force:true}));
  const file=join(path,'slot.db');
  const created=open(file);
  created.db.exec(readFileSync(new URL('./0001_control_handoff.sql',import.meta.url),'utf8'));
  created.db.close();
  const gate=new SharedArrayBuffer(4);
  const worker=key=>new Promise((resolve,reject)=>{
    const w=new Worker(new URL(import.meta.url),{workerData:{file,gate,key}});
    w.once('message',resolve);w.once('error',reject);
  });
  const [left,right]=await Promise.all([worker(a),worker(b)]);
  assert.equal(left.key,right.key);
  const accepted=left.key, other=accepted===a?b:a;
  const reopen=open(file);
  assert.equal((await reopen.store.pending()).key,accepted);
  assert.equal(reopen.db.prepare('select count(*) n from control_handoff').get().n,1);
  assert.equal(await reopen.store.finish(other,421),null);
  assert.equal((await reopen.store.finish(accepted,421)).state,'completed');
  reopen.db.close();
  const after=open(file);
  try{
    assert.equal((await after.store.current()).command_id,421);
    assert.equal((await after.store.request(accepted)).command_id,421);
    assert.equal(await after.store.finish(accepted,422),null);
    assert.equal((await after.store.finish(accepted,421)).command_id,421);
    assert.equal((await after.store.request(other)).state,'requested');
    assert.equal(await after.store.finish(other,421),null);
    assert.equal((await after.store.pending()).key,other);
  }finally{after.db.close();}
});
