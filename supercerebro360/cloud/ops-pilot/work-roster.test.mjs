import assert from 'node:assert/strict';
import test from 'node:test';
import {summarizeWorkerBatch} from './operations-worker-readback.mjs';

const roster=Array.from({length:40},(_,i)=>({slot:i+1,worker:'private-worker-'+i}));
const batch={id:'private-batch',startedAt:1,observedAt:100,roster};
const rows=()=>roster.map(({slot,worker})=>{
 const common={slot,worker,turnId:'private-turn-'+slot,batch:batch.id,state:'completed'};
 return {...common,dispatchedAt:20,observedAt:80,receipt:{...common,
   source:'authorized_worker_runtime',receipt:'private-receipt-'+slot,
   resultRef:'private-result-'+slot,resultDigest:'a'.repeat(64),startedAt:30,finishedAt:60}};
});
test('one impossible timeline can never certify the whole batch',()=>{
 for(const change of [r=>r.receipt.startedAt=19,r=>r.receipt.finishedAt=81,
   r=>delete r.receipt.resultDigest,r=>delete r.receipt.resultRef]){
   const data=rows();change(data[39]);
   const summary=summarizeWorkerBatch(batch,data);
   assert.equal(summary.allCompleted,false);
   assert.equal(summary.completed,39);assert.equal(summary.unverified,1);
 }
});
test('no reuse of a turn or result across positions',()=>{
 for(const key of ['turnId','resultRef']){
  const data=rows();
  data[39].receipt[key]=data[0].receipt[key];
  if(key==='turnId')data[39].turnId=data[0].turnId;
  assert.throws(()=>summarizeWorkerBatch(batch,data),/ambiguous/);
 }
});
test('running cannot already have a result or a completion time',()=>{
 for(const key of ['resultRef','resultDigest','finishedAt']){
   const [item]=rows();item.state=item.receipt.state='running';
   for(const k of ['resultRef','resultDigest','finishedAt'])if(k!==key)delete item.receipt[k];
   assert.equal(summarizeWorkerBatch(batch,[item]).running,0);
 }
});
test('40 distinct runtime completions remain separate from owner acceptance',()=>{
 const result=summarizeWorkerBatch(batch,rows());
 assert.equal(result.completed,40);assert.equal(result.massStartEnabled,false);
 assert.equal(JSON.stringify(result).includes('private-'),false);
});

import {auditRoster} from './work-roster.mjs';
import {createHash} from 'node:crypto';
function evidence({slot,worker}){
 const orderId=slot.toString(16).padStart(64,'0'),batch='private-batch';
 const stub={slot,batch,commandId:slot,requestId:'req-'+slot};
 const binding={...stub,threadId:worker,turnId:'turn-'+slot,attemptId:'attempt-'+slot,
  dispatchedAt:20,orderId,artifactKind:'work_document_text'};
 const bytes=Buffer.from('synthetic '+slot);
 const resultRef='deliverables/'+orderId+'/1/documento.txt';
 const result={...binding,state:'completed',receipt:'work01-result:'+orderId,resultRef,
  resultDigest:createHash('sha256').update(bytes).digest('hex')};
 return {evidenceClass:'synthetic',controls:{costCOP:0,paused:false,externalAction:false,
  massStartEnabled:false,additionalPermissions:false,pilotCap:1},binding,
  order:{...stub,worker,id:orderId,origin:'owner_panel',ownerApproved:true,
   scope:'bounded_worker_pilot',receivedAt:10,state:'completed'},
  admission:{...binding,source:'authoritative_native_admission',state:'accepted',
   receiptId:'admission-'+slot,acceptedAt:21},
  native:{threadId:worker,latestTurn:{id:binding.turnId,orderId,batch,status:'completed',
    receivedAt:21,startedAt:22,completedAt:61}},
  panel:{...result},runtime:{...result,attempts:1,startedAt:30,finishedAt:60},
  artifact:{reader:'independent_authorized_artifact_reader',bytes,resultRef,orderId,
    turnId:binding.turnId,worker,observedAt:70},observedAt:80,
  ownerView:{state:'completed',executionVerified:true,resultVerified:true,massStartEnabled:false}};
}
test('40 synthetic receipts and 40 valid documents still certify zero live positions',async()=>{
 const entries=roster.map(evidence);
 const r=await auditRoster(batch,entries);
 assert.equal(r.runtimeCompleted,40);assert.equal(r.labPassed,40);
 assert.equal(r.verified,0);assert.equal(r.allVerified,false);
 assert.equal(r.massStartEnabled,false);assert.equal(r.dispatchAllowed,false);
 assert.equal(JSON.stringify(r).includes('private'),false);
 entries[23].artifact.bytes.fill(0);
 const bad=await auditRoster(batch,entries);
 assert.equal(bad.runtimeCompleted,40);assert.equal(bad.labPassed,39);
});
test('one missing position, duplicated attempts and disallowed live conversion',async()=>{
 const entries=roster.slice(0,39).map(evidence);
 assert.equal((await auditRoster(batch,entries)).labPassed,39);
 let calls=0;
 const result=await auditRoster(batch,entries,{mode:'live',attestLive:()=>{calls++;return true;}});
 assert.equal(calls,0);assert.equal(result.verified,0);
 entries[1].binding.attemptId=entries[0].binding.attemptId;
 assert.equal((await auditRoster(batch,entries)).state,'unverified');
});
test('ambiguous native receipts invalidate the whole set before attestation',async()=>{
 const entries=roster.map(evidence);
 for(const e of entries)e.evidenceClass='live_panel_candidate';
 entries.at(-1).admission.receiptId=entries[0].admission.receiptId;
 let calls=0;
 const result=await auditRoster(batch,entries,{mode:'live',attestLive:()=>{calls++;return false;}});
 assert.equal(calls,0);assert.equal(result.state,'unverified');
});
