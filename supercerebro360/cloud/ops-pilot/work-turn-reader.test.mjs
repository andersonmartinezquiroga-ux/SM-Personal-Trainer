import test from 'node:test';
import assert from 'node:assert/strict';
import {readExactTurn} from './work-turn-reader.mjs';
const b={threadId:'synthetic-thread',turnId:'exact',dispatchedAt:100};
const item={id:'exact',status:'completed',itemsView:'notLoaded',items:[],startedAt:103,completedAt:109};
const page=(...data)=>({data,nextCursor:null});
test('older exact turn only, metadata requested, no proof inferred',async()=>{
 const calls=[];
 const result=await readExactTurn(b,async(method,params)=>{
  calls.push([method,params]);
  return params.cursor?page(item):{data:[{...item,id:'newer'}],nextCursor:'next'};
 },110);
 assert.equal(calls.length,2);
 for(const [method,p] of calls){
  assert.equal(method,'thread/turns/list');assert.equal(p.itemsView,'notLoaded');
  assert.equal(p.threadId,b.threadId);
 }
 assert.deepEqual(result,{state:'turn_completed',startedAt:103,completedAt:109,resultVerified:false,massStartEnabled:false});
 const running=await readExactTurn(b,async()=>page({...item,status:'inProgress',completedAt:null}),110);
 assert.equal(running.state,'turn_running');
});
test('ambiguous, private, failed, stale or partial responses stay unverified',async()=>{
 for(const response of [page(),page(item,item),page({...item,id:'other'}),page({...item,startedAt:99}),
   page({...item,completedAt:111}),page({...item,items:['private']}),page({...item,itemsView:'summary'}),
   page({...item,status:'failed'}),page({...item,error:{message:'private'}}),
   {data:[item]}, {data:[],nextCursor:'same'},null]){
  const r=await readExactTurn(b,async()=>response,110);
  assert.deepEqual(r,{state:'readback_required',resultVerified:false,massStartEnabled:false});
 }
 assert.equal((await readExactTurn(b,()=>{throw Error('private')},110)).state,'readback_required');
});
