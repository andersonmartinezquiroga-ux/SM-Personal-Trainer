import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const make=()=>{
 const bytes=Buffer.from('synthetic final gate only');
 const digest=createHash('sha256').update(bytes).digest('hex');
 const orderId='a'.repeat(64), requestId='lab-request', batch='lab-batch', threadId='lab-worker',turnId='lab-turn';
 const binding={commandId:71,requestId,batch,slot:1,threadId,turnId,orderId,attemptId:'lab-attempt',dispatchedAt:101,artifactKind:'work_document_text'};
 const ref='deliverables/'+orderId+'/1/documento.txt',receipt='work01-result:'+orderId;
 return {evidenceClass:'synthetic',controls:{costCOP:0,paused:false,externalAction:false,massStartEnabled:false,additionalPermissions:false,pilotCap:1},
 order:{commandId:71,requestId,batch,slot:1,worker:threadId,id:orderId,origin:'owner_panel',ownerApproved:true,scope:'bounded_worker_pilot',receivedAt:100,state:'completed'},
 binding,admission:{...binding,state:'accepted',source:'authoritative_native_admission',receiptId:'lab-admission',acceptedAt:102},
 panel:{...binding,state:'completed',receipt,resultRef:ref,resultDigest:digest},
 native:{threadId,latestTurn:{id:turnId,orderId,batch,status:'completed',receivedAt:102,startedAt:103,completedAt:107}},
 runtime:{...binding,state:'completed',receipt,attempts:1,startedAt:104,finishedAt:106,resultRef:ref,resultDigest:digest},
 artifact:{reader:'independent_authorized_artifact_reader',bytes,resultRef:ref,orderId,turnId,worker:threadId,observedAt:108},
 observedAt:108,ownerView:{state:'completed',executionVerified:true,resultVerified:true,massStartEnabled:false}};
};
import {checkHeldReceipt} from './work-control-read.mjs';
const requestId='sjm-ops40-panel-pilot-v1-11111111-1111-4111-8111-111111111111-22222222-2222-4222-8222-222222222222';
const attemptId='55555555-5555-4555-8555-555555555555';
const fixture=()=>{
 const e=make();
 e.order.requestId=requestId;
 for(const item of [e.binding,e.admission,e.panel,e.runtime])Object.assign(item,{requestId,attemptId});
 return e;
};
const host={authorize:()=>true,nativeDigest:()=>'a'.repeat(64),
 rpc:()=>({data:[{id:'lab-turn',items:[],itemsView:'notLoaded',status:'completed',
   startedAt:103,completedAt:107}],nextCursor:null})};
const hit={decision:'held_receipt_match'};
test('held receipt checks exact parameters and cannot certify execution',async()=>{
 const e=fixture();
 let args;
 const r=await checkHeldReceipt(e,{...host,readOnly:(sql,a,mode)=>{
  assert.equal(mode,'lab');assert.match(sql,/SELECT CASE/);
  assert.doesNotMatch(sql,/\b(INSERT|UPDATE|DELETE|DROP|ALTER)\b/i);
  args=a;return {rows:[hit]};
 }});
 assert.deepEqual(args,[71,requestId,attemptId,'a'.repeat(64),e.runtime.resultDigest,102,107]);
 assert.deepEqual(r,{state:'lab_held_match',executionVerified:false,resultVerified:false,
  liveAccepted:false,dispatchAllowed:false,massStartEnabled:false});
});
test('no row, multiple rows, SQL faults and pending receipts remain unknown',async()=>{
 for(const rows of [[],[hit,hit],[{decision:'readback_required'}],null]){
  const r=await checkHeldReceipt(fixture(),{...host,readOnly:()=>{
   if(!rows)throw Error('private');return {rows};
  }});
  assert.equal(r.state,'readback_required');assert.equal(r.dispatchAllowed,false);
 }
});
test('uncertain attempts, unapproved owners, missing authority and changed bytes never touch SQL',async()=>{
 let queries=0;
 for(const change of [e=>e.admission.state='native_admission_unknown',e=>e.order.ownerApproved=false,
    e=>e.binding.attemptId='wrong',e=>e.artifact.bytes.fill(0),e=>e.evidenceClass='live_panel_candidate']){
  const e=fixture();change(e);
  const r=await checkHeldReceipt(e,{...host,readOnly:()=>{queries++;return {rows:[hit]}}});
  assert.equal(r.state,'readback_required');
 }
 assert.equal(queries,0);
});
