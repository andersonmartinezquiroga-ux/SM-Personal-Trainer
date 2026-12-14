import assert from 'node:assert/strict';
import test from 'node:test';
import {checkBatch} from './operations-activation-acceptance.mjs';
import {normalizeWorkerReadback as read} from './operations-worker-readback.mjs';
function fixtures(slot=1) {
  const binding={slot,threadId:`lab-worker-${slot}`,turnId:`turn-${slot}`,batch:'synthetic',dispatchedAt:100};
  const native={threadId:binding.threadId,latestTurn:{id:binding.turnId,status:'completed',startedAt:103,completedAt:110}};
  const runtime={threadId:binding.threadId,turnId:binding.turnId,batch:binding.batch,state:'completed',receipt:`receipt-${slot}`,resultRef:'synthetic-ref',startedAt:104,finishedAt:109};
  return {binding,native,runtime};
}
function sample(change=()=>{}) {
  const f=fixtures();change(f);return read(f.binding,f.native,f.runtime,120);
}
test('binds the worker and terminal result to the same exact turn',()=>assert.deepEqual(sample().receipt,
  {source:'authorized_worker_runtime',worker:'lab-worker-1',slot:1,batch:'synthetic',receipt:'receipt-1',state:'completed',startedAt:104,finishedAt:109}));
test('false completion cannot be inferred from native messages alone',()=>assert.equal(sample(f=>{f.runtime=null;}).receipt,null));
test('quota refusal cannot become a started receipt',()=>assert.deepEqual(sample(({native})=>{Object.assign(native.latestTurn,{status:'failed',error:'You’ve hit your usage limit.'});}),{state:'blocked_quota',receipt:null}));
test('different native thread fails closed',()=>assert.equal(sample(({native})=>{native.threadId='other';}).state,'unbound_readback'));
test('same thread but different turn fails closed',()=>assert.equal(sample(({native})=>{native.latestTurn.id='other';}).state,'unbound_readback'));
test('different worker batch is not counted',()=>assert.equal(sample(({runtime})=>{runtime.batch='other';}).receipt,null));
test('out of range slot is rejected',()=>assert.equal(sample(({binding})=>{binding.slot=41;}).state,'invalid_binding'));
test('invalid temporal order is rejected',()=>{for(const value of [90,121,NaN])assert.equal(sample(({runtime})=>{runtime.startedAt=value;}).receipt,null);});
test('a terminal result requires a result reference',()=>assert.equal(sample(({runtime})=>{runtime.resultRef='';}).receipt,null));
test('a terminal result cannot appear after native completion',()=>assert.equal(sample(({runtime})=>{runtime.finishedAt=111;}).receipt,null));
test('running is only counted before a finish exists',()=>{
  const valid=({native,runtime})=>{Object.assign(native.latestTurn,{status:'in_progress',completedAt:null});Object.assign(runtime,{state:'running',finishedAt:null});};
  assert.equal(sample(valid).receipt.state,'running');
  assert.equal(sample(f=>{valid(f);f.runtime.finishedAt=108;}).receipt,null);
});
test('one blocked worker in a 40-slot batch never reports all started',()=>{
  const f=Array.from({length:40},(_,i)=>fixtures(i+1));
  const batch={id:'synthetic',startedAt:100,observedAt:120,roster:f.map(x=>({slot:x.binding.slot,worker:x.binding.threadId}))};
  const readAll=()=>f.map(x=>read(x.binding,x.native,x.runtime,batch.observedAt).receipt).filter(Boolean);
  assert.equal(checkBatch(batch,readAll()).completed,40);
  Object.assign(f[26].native.latestTurn,{status:'failed',errorCode:'usage_limit'});
  assert.equal(checkBatch(batch,readAll()).started,39);
  assert.equal(checkBatch(batch,readAll()).allStarted,false);
});

test('native inProgress metadata still requires a verifiable start timestamp',()=>{
  const active=({native,runtime})=>{Object.assign(native.latestTurn,{status:'inProgress',completedAt:null});Object.assign(runtime,{state:'running',finishedAt:null});};
  assert.equal(sample(active).receipt.state,'running');
  assert.equal(sample(f=>{active(f);delete f.native.latestTurn.startedAt;}).receipt,null);
});
