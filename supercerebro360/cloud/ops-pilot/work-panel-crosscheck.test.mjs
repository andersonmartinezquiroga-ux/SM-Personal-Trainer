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
import {crosscheckPanel} from './work-panel-crosscheck.mjs';
const exact={id:'lab-turn',itemsView:'notLoaded',items:[],startedAt:103,completedAt:107,status:'completed'};
const host={authorize:()=>true,rpc:()=>({data:[exact],nextCursor:null})};
test('exact metadata and independent evidence agree without a live claim',async()=>{
 const x=make();
 const result=await crosscheckPanel(x,{...host,rpc:(method,p)=>{
   assert.equal(method,'thread/turns/list');assert.equal(p.itemsView,'notLoaded');
   assert.equal(p.threadId,x.binding.threadId);
   return {data:[{...exact,id:'newest'},exact],nextCursor:null};
 }});
 assert.equal(result.status,'lab_contract_pass');
 assert.equal(result.liveAccepted,false);assert.equal(result.dispatchAllowed,false);
 assert.equal(JSON.stringify(result).includes('lab-turn'),false);
});
test('invalid provenance, owner, attempt and uncertain admission never query history',async()=>{
 let calls=0;
 for(const change of [x=>x.order.ownerApproved=false,x=>x.runtime.attemptId='other',
    x=>x.admission.state='native_admission_unknown',x=>x.order.state='queued',
    x=>x.artifact.bytes.fill(0),x=>x.evidenceClass='live_panel_candidate']){
   const x=make();change(x);
   const r=await crosscheckPanel(x,{...host,rpc:()=>{calls++;}});
   assert.equal(r.liveAccepted,false);
 }
 await crosscheckPanel(make(),{...host,authorize:()=>false,rpc:()=>{calls++;}});
 await crosscheckPanel(make(),{...host,mode:'live',rpc:()=>{calls++;}});
 assert.equal(calls,0);
});
test('different turn, mismatched timestamps, duplicate IDs and unavailable reader stop',async()=>{
 for(const data of [[{...exact,id:'other'}],[{...exact,completedAt:106}],[{...exact,startedAt:104}],
                    [exact,exact],[],[{...exact,items:['private']}]]){
  const r=await crosscheckPanel(make(),{...host,rpc:()=>({data,nextCursor:null})});
  assert.equal(r.reason,'turn_not_confirmed');assert.equal(r.massStartEnabled,false);
 }
 const result=await crosscheckPanel(make(),{...host,rpc:()=>{throw Error('private')}});
 assert.equal(result.reason,'turn_not_confirmed');
});
test('timed out reader cannot continue to the next page',async()=>{
 let calls=0,finish;
 const r=await crosscheckPanel(make(),{...host,timeoutMs:15,rpc:()=>{
   calls++;return new Promise(resolve=>finish=resolve);
 }});
 assert.equal(r.reason,'reader_timeout');
 finish({data:[],nextCursor:'other'});
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(calls,1);
});
test('missing or negative host attestation cannot accept the live path',async()=>{
 const x=make();x.evidenceClass='live_panel_candidate';
 assert.equal((await crosscheckPanel(x,{...host,mode:'live'})).reason,'live_attester_required');
 const r=await crosscheckPanel(x,{...host,mode:'live',attestLive:()=>false});
 assert.equal(r.reason,'live_provenance_unverified');assert.equal(r.liveAccepted,false);
});
