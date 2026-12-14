import test from 'node:test';
import assert from 'node:assert/strict';
import {dispatchHeldOnce} from './work-control-dispatch.mjs';

export function fixture(){
 const counts={calls:0,stored:0};
 const grant={approved:true,ownerAuthenticated:true,existingWorker:true,paused:false,costCOP:0,
 externalAction:false,pilotCap:1,massStartEnabled:false,commandId:1,requestKey:'sjm-ops40-panel-pilot-v1-11111111-1111-4111-8111-111111111111-22222222-2222-4222-8222-222222222222',
 threadId:'synthetic-worker',batch:'synthetic-batch',slot:1,validFromMs:Date.now()-10000};
 let locked=false;
 const host={authorizeOne:async()=>grant,confirmReservation:async()=>true,
 db:{async query(sql,[id,request_key,attempt]){
  if(sql.includes('AS attempt')){
   if(locked)return {rows:[]};
   locked=true;
   return {rows:[{id,request_key,attempt}]};
  }
  return {rows:[{id}]};
 }},
 sendOnce:async t=>{counts.calls++;return {...t,turnId:'synthetic-turn',receiptId:'synthetic-receipt',acceptedAtMs:Date.now()};},
 storeAdmission:async()=>{counts.stored++;return 'a'.repeat(64);}};
 return {host,grant,counts};
}
test('missing authority or safety flags deny before any call',async()=>{
 for(const change of [{approved:false},{paused:true},{costCOP:1},{pilotCap:2},{existingWorker:false},
 {massStartEnabled:true},{ownerAuthenticated:false},{externalAction:true},{slot:41},{requestKey:'other'}]){
  const {host,grant,counts}=fixture();Object.assign(grant,change);
  assert.equal((await dispatchHeldOnce(host)).state,'disabled');assert.equal(counts.calls,0);
 }
});
test('one admission, no execution claim, no private data',async()=>{
 const {host,counts}=fixture();
 const results=await Promise.all([dispatchHeldOnce(host),dispatchHeldOnce(host)]);
 assert.equal(counts.calls,1);assert.equal(counts.stored,1);
 assert.deepEqual(results.map(x=>x.state).sort(),['admission_bound','readback_required']);
 for(const r of results)assert.deepEqual(r,{state:r.state,executionVerified:false,resultVerified:false,massStartEnabled:false,retryAllowed:false});
});
test('lost reply and invalid bindings never cause a second send',async()=>{
 for(const change of [{turnId:null},{receiptId:null},{threadId:'other'},{commandId:2},
 {attemptId:'other'},{acceptedAtMs:0},null]){
  const {host,counts}=fixture(),send=host.sendOnce;
  host.sendOnce=async t=>{const r=await send(t);if(!change)throw Error('private');return {...r,...change};};
  for(let i=0;i<2;i++)assert.equal((await dispatchHeldOnce(host)).state,'readback_required');
  assert.equal(counts.calls,1);assert.equal(counts.stored,0);
 }
});
test('revoked reservation, storage fault and timeout preserve the lock',async()=>{
 for(const fault of ['revoke','storage','timeout']){
  const {host,counts}=fixture();
  if(fault==='revoke')host.confirmReservation=async()=>false;
  if(fault==='storage')host.storeAdmission=async()=>{throw Error('private');};
  if(fault==='timeout'){host.timeoutMs=15;host.sendOnce=()=>{counts.calls++;return new Promise(()=>{});};}
  for(let i=0;i<2;i++)assert.equal((await dispatchHeldOnce(host)).state,'readback_required');
  assert.equal(counts.calls,fault==='revoke'?0:1);
 }
});
