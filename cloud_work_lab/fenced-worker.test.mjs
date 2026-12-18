import test from 'node:test';
import assert from 'node:assert/strict';
import {runFencedTask} from './fenced-worker.mjs';
const task={id:'t',ownerId:'owner',intent:'synthetic',specialist:'safe',fencingToken:3};
function store(overrides={}){return {claim:async()=>task,finish:async()=>true,retry:async()=> 'queued',...overrides};}
test('empty queue makes no changes',async()=>{
 assert.deepEqual(await runFencedTask(store({claim:async()=>null}),{},'worker'),{processed:false});
});
test('allowlisted handler persists receipt with fencing token',async()=>{
 const calls=[];
 const s=store({finish:async(...args)=>{calls.push(args);return true}});
 const r=await runFencedTask(s,{safe:async()=>({resultRef:'receipt-synthetic'})},'worker');
 assert.equal(r.status,'succeeded');
 assert.deepEqual(calls[0],['worker','t',3,{status:'succeeded',resultRef:'receipt-synthetic'}]);
});
test('transient handler failure uses retry',async()=>{
 const calls=[];
 const s=store({retry:async(...args)=>{calls.push(args);return 'queued'}});
 const r=await runFencedTask(s,{safe:async()=>{throw Object.assign(new Error('temporary'),{retryable:true})}},'worker');
 assert.equal(r.status,'queued');assert.deepEqual(calls[0],['worker','t',3,'TRANSIENT_HANDLER_ERROR']);
});
test('unavailable handler fails closed',async()=>{
 const calls=[];
 const s=store({finish:async(...args)=>{calls.push(args);return true}});
 assert.equal((await runFencedTask(s,{},'worker')).status,'failed');
 assert.equal(calls[0][3].errorCode,'HANDLER_UNAVAILABLE');
});
test('stale lease cannot report successful receipt',async()=>{
 await assert.rejects(()=>runFencedTask(store({finish:async()=>false}),{safe:async()=>({resultRef:'r'})},'worker'),/LEASE_LOST/);
});
test('invalid fencing token blocks handler',async()=>{
 let invoked=false;
 await assert.rejects(()=>runFencedTask(store({claim:async()=>({...task,fencingToken:undefined})}),{safe:async()=>{invoked=true}},'worker'),/FENCING_TOKEN_REQUIRED/);
 assert.equal(invoked,false);
});
