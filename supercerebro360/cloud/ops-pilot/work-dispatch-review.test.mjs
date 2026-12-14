// Offline fault injection. The queue double persists across fresh host objects.
// No provider, credentials, network or real database.
import test from 'node:test';
import assert from 'node:assert/strict';
import {dispatchHeldOnce} from './work-control-dispatch.mjs';

const key='sjm-ops40-panel-pilot-v1-11111111-1111-4111-8111-111111111111-22222222-2222-4222-8222-222222222222';
const grant={approved:true,ownerAuthenticated:true,existingWorker:true,paused:false,
 costCOP:0,externalAction:false,pilotCap:1,massStartEnabled:false,commandId:47,
 requestKey:key,threadId:'synthetic-thread',batch:'synthetic-batch',slot:11,validFromMs:Date.now()-1000};

function fixture(fault){
 const events=[],record={state:'free'},digest='c'.repeat(64);
 function host(){
  return {
   authorizeOne:async()=>({...grant}),
   db:{async query(sql,args){
    const [id,request,attempt]=args;
    if(id!==47||request!==key)return {rows:[]};
    if(sql.includes("'dispatch_state','claimed_once'")){
     events.push('claim');
     if(record.state!=='free')return {rows:[]};
     Object.assign(record,{state:'claimed',attempt});
     if(fault==='claim-lost')throw Error('lost claim reply');
     return {rows:[{id,request_key:request,attempt}]};
    }
    if(attempt!==record.attempt)return {rows:[]};
    if(sql.includes("'dispatch_state','native_turn_bound'")){
     events.push('bind');
     if(fault==='bind-empty'||args[3]!==digest||args[4]!==new Date(record.proof.acceptedAtMs).toISOString())return {rows:[]};
     record.state='bound';
     if(fault==='bind-lost')throw Error('lost reply after durable bind');
     return {rows:[{id}]};
    }
    if(sql.includes("'dispatch_state','native_admission_unknown'")){
     events.push('hold');
     if(fault==='hold-failed')throw Error('unavailable');
     if(record.state==='claimed')record.state='unknown';
     return {rows:[]};
    }
    events.push('unexpected');
    throw Error('unexpected operation');
   }},
   async confirmReservation(ticket){
    events.push('confirm');
    if(fault==='confirmation-lost')throw Error('no reply');
    return fault!=='confirmation-refused'&&ticket.attemptId===record.attempt;
   },
   async sendOnce(ticket){
    events.push('send-double');
    if(fault==='hold-failed')throw Error('no receipt');
    return {...ticket,turnId:'synthetic-turn',receiptId:'synthetic-receipt',acceptedAtMs:Date.now()};
   },
   async storeAdmission(proof){
    events.push('store');
    record.proof=proof;
    if(fault==='store-lost')throw Error('lost storage response');
    return fault==='invalid-digest'?'bad':digest;
   }
  };
 }
 return {host,events,record};
}

for(const [fault,state,steps] of [
 ['claim-lost','claimed','claim'],
 ['confirmation-refused','claimed','claim confirm'],
 ['confirmation-lost','unknown','claim confirm hold'],
 ['store-lost','unknown','claim confirm send-double store hold'],
 ['invalid-digest','unknown','claim confirm send-double store hold'],
 ['bind-empty','unknown','claim confirm send-double store bind hold'],
 ['bind-lost','bound','claim confirm send-double store bind hold'],
 ['hold-failed','claimed','claim confirm send-double hold'],
 ['success','bound','claim confirm send-double store bind']
]){
 test('offline reservation survives '+fault+' without redispatch',async()=>{
  const {host,events,record}=fixture(fault);
  const first=await dispatchHeldOnce(host());
  const attempt=record.attempt;
  assert.ok(attempt);
  assert.deepEqual(events,steps.split(' '));
  assert.equal(record.state,state);
  if(record.proof){
   assert.equal(record.proof.attemptId,attempt);
   assert.equal(record.proof.turnId,'synthetic-turn');
   assert.equal(record.proof.receiptId,'synthetic-receipt');
  }
  const next=await dispatchHeldOnce(host());
  assert.deepEqual(events,[...steps.split(' '),'claim']);
  assert.equal(record.attempt,attempt);
  assert.equal(record.state,state);
  for(const [result,expected] of [[first,fault==='success'?'admission_bound':'readback_required'],[next,'readback_required']]){
   assert.deepEqual(result,{state:expected,executionVerified:false,resultVerified:false,massStartEnabled:false,retryAllowed:false});
  }
 });
}
