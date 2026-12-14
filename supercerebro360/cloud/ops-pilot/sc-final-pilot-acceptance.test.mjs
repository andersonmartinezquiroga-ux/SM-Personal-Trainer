import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {acceptOnePilot} from './sc-final-pilot-acceptance.mjs';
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
test('final lab gate accepts structure but cannot accept live even with a mock attester',async()=>{
 let calls=0;
 const r=await acceptOnePilot(make(),{mode:'lab',attestLive:()=>{calls++;return true;}});
 assert.equal(r.status,'lab_contract_pass');assert.equal(r.liveAccepted,false);assert.equal(calls,0);
 assert.equal(r.massStartEnabled,false);assert.equal(r.dispatchAllowed,false);
});
test('live acceptance cannot occur without an authorized attester',async()=>{
 const synthetic=await acceptOnePilot(make(),{mode:'live',attestLive:()=>true});
 assert.equal(synthetic.reason,'live_evidence_required');assert.equal(synthetic.liveAccepted,false);
 const x=make();x.evidenceClass='live_panel_candidate';
 const r=await acceptOnePilot(x,{mode:'live'});
 assert.equal(r.reason,'authorized_live_attester_missing');assert.equal(r.liveAccepted,false);
 assert.equal((await acceptOnePilot(x,{mode:'live',attestLive:()=>false})).liveAccepted,false);
});
test('combined gate refuses unsafe or incomplete evidence without dispatch',async()=>{
 for(const [change,reason] of [
 [x=>x.controls.pilotCap=2,'safety_precondition'],
 [x=>x.order.origin='local_ci','owner_panel_order_required'],
 [x=>x.order.state='queued','queue_is_not_execution'],
 [x=>x.admission.state='native_admission_unknown','uncertain_send_no_retry'],
 [x=>x.admission.source='latest_turn_guess','authoritative_native_binding_required'],
 [x=>x.admission.attemptId='other','authoritative_native_binding_required'],
 [x=>x.panel.commandId=72,'panel_snapshot_mismatch'],
 [x=>x.artifact=null,'actual_artifact_required'],
 [x=>x.artifact.bytes=Buffer.from('wrong'),'same_order_result_not_verified'],
 [x=>x.ownerView.turnId='private','owner_view_not_verified']
 ]){const x=make();change(x);const r=await acceptOnePilot(x);assert.equal(r.reason,reason);assert.equal(r.liveAccepted,false);assert.equal(r.dispatchAllowed,false);}
});
test('final gate exposes only decision, never evidence and never authorizes mass activation',async()=>{
 const x=make();const r=await acceptOnePilot(x);
 assert.deepEqual(Object.keys(r).sort(),['dispatchAllowed','liveAccepted','massStartEnabled','reason','rollback','status']);
 assert.equal(r.rollback,'preserve_attempt_read_only');
 assert.equal(JSON.stringify(r).includes(x.binding.turnId),false);
});


test('contradictory terminal snapshots cannot reach live attestation',async()=>{
 for(const change of [
   x=>x.order.state='failed',x=>x.order.state='running',x=>x.order.state=undefined,
   x=>x.panel.attemptId='other',x=>x.runtime.attemptId='other',x=>x.admission.orderId='other',
   x=>x.artifact.observedAt=x.observedAt+1,x=>x.artifact.mediaType='text/html',
   x=>x.runtime.mediaType='text/html',x=>x.native.latestTurn.receivedAt=101,
   x=>x.panel.artifactKind='work01_html',x=>x.runtime.commandId=72
 ]){
   const e=make();change(e);e.evidenceClass='live_panel_candidate';
   let calls=0;
   const result=await acceptOnePilot(e,{mode:'live',attestLive:()=>{calls++;return true;}});
   assert.equal(calls,0);assert.equal(result.liveAccepted,false);
   assert.equal(result.dispatchAllowed,false);assert.equal(result.massStartEnabled,false);
 }
});
