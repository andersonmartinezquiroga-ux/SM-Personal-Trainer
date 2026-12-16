import test from 'node:test';
import assert from 'node:assert/strict';
import {createOwnerBindingReader,identityDigest} from './control-owner-binding.mjs';
const owner='owner-lab',panel='panel-lab',audience='aud-lab';
const key='sjm-ops40-panel-pilot-v1-11111111-1111-4111-8111-111111111111-22222222-2222-4222-8222-222222222222';
function fixture(t){
 let now=1800000000000, enabled=true, gateHook=()=>{}, queryHook=()=>{};
 t.mock.method(Date,'now',()=>now);
 const policy={owner,panel,audience,target:{threadId:'worker-lab',slot:29}};
 const session={kind:'owner_session',authenticated:true,subject:owner,panel,audience,sessionId:'session-a',expiresAtMs:now+10000};
 const ticket={commandId:7,requestKey:key,threadId:'worker-lab',slot:29,attemptId:'33333333-3333-4333-8333-333333333333'};
 const row={command_id:7,request_key:key,intent:'ops40_panel_pilot_v1',status:'needs_authorization',requested_at_ms:now-1000,expires_at_ms:now+20000};
 const args=[];
 const reader=createOwnerBindingReader({async query(sql,params){args.push(params);queryHook();return {rows:[{...row}]};}},policy,{isPilotEnabled:async()=>{gateHook();return enabled;}});
 return {reader,policy,session,ticket,row,args,advance:ms=>now+=ms,pause:()=>enabled=false,onQuery:f=>queryHook=f,onGate:f=>gateHook=f};
}
test('valid authorized reservation still confirms and exact IDs are used',async t=>{
 const f=fixture(t);
 assert.equal(await f.reader.confirmReservation(f.ticket,f.session),true);
 assert.deepEqual(f.args[0],[key,identityDigest('owner',panel,audience,owner),identityDigest('session',panel,audience,'session-a'),panel,audience,29,f.ticket.attemptId]);
});
test('pause during database lookup denies confirmation',async t=>{
 const f=fixture(t);f.onQuery(f.pause);
 assert.equal(await f.reader.confirmReservation(f.ticket,f.session),false);
});
test('session expiry during database lookup denies confirmation',async t=>{
 const f=fixture(t);f.onQuery(()=>f.advance(10000));
 assert.equal(await f.reader.confirmReservation(f.ticket,f.session),false);
});
test('stored expiry during lookup denies confirmation',async t=>{
 const f=fixture(t);f.row.expires_at_ms=Date.now()+500;f.onQuery(()=>f.advance(501));
 assert.equal(await f.reader.confirmReservation(f.ticket,f.session),false);
});
test('missing or invalid persisted expiry denies both held read and confirmation',async t=>{
 const f=fixture(t);
 for(const expires_at_ms of [null,undefined,'bad',true,Date.now()+301000]){
  f.row.expires_at_ms=expires_at_ms;
  assert.equal(await f.reader.readHeld(key,f.session.sessionId),null);
  assert.equal(await f.reader.confirmReservation(f.ticket,f.session),false);
 }
});
test('session expiry during final pause check denies confirmation',async t=>{
 const f=fixture(t);let count=0;f.onGate(()=>{if(++count===2)f.advance(10000);});
 assert.equal(await f.reader.confirmReservation(f.ticket,f.session),false);
});
test('pause during initial held read suppresses grant data',async t=>{
 const f=fixture(t);f.onQuery(f.pause);
 assert.equal(await f.reader.readHeld(key,f.session.sessionId),null);
});
test('mutated ticket/session are denied; lookup stays pinned to original identity',async t=>{
 const f=fixture(t);const original={...f.ticket};const originalSession=f.session.sessionId;
 f.onGate(()=>{f.policy.target.slot=30;f.policy.target.threadId='other-worker';f.ticket.commandId=99;f.ticket.attemptId='44444444-4444-4444-8444-444444444444';f.session.sessionId='other-session';});
 assert.equal(await f.reader.confirmReservation(f.ticket,f.session),false);
 assert.deepEqual(f.args[0],[key,identityDigest('owner',panel,audience,owner),identityDigest('session',panel,audience,originalSession),panel,audience,29,original.attemptId]);
});
test('abort during query prevents confirmation',async t=>{
 const f=fixture(t);const abort=new AbortController();f.onQuery(()=>abort.abort());
 assert.equal(await f.reader.confirmReservation(f.ticket,f.session,abort.signal),false);
});
test('an absent reservation ID cannot confirm an unreserved row',async t=>{
 const f=fixture(t);f.ticket.attemptId=null;
 assert.equal(await f.reader.confirmReservation(f.ticket,f.session),false);
 assert.equal(f.args.length,0);
});
import {runPrivatePilot} from './work-control-pilot.mjs';
test('pilot with authorization expiring during confirmation never invokes sender',async t=>{
 const f=fixture(t);f.onQuery(()=>f.advance(10000));
 let sends=0,stored=0,queries=0;
 const r=await runPrivatePilot({
  db:{async query(sql,args){queries++;return {rows:[{id:args[0],request_key:args[1],attempt:args[2]}]};}},
  authorizeOne:()=>({approved:true,ownerAuthenticated:true,existingWorker:true,paused:false,costCOP:0,
   externalAction:false,pilotCap:1,massStartEnabled:false,commandId:7,requestKey:key,
   threadId:'worker-lab',batch:'batch-lab',slot:29,validFromMs:f.row.requested_at_ms}),
  confirmReservation:(ticket,signal)=>f.reader.confirmReservation(ticket,f.session,signal),
  sendOnce:()=>{sends++;},storeAdmission:()=>{stored++;}
 });
 assert.equal(r.state,'readback_required');
 assert.equal(r.retryAllowed,false);
 assert.equal(sends,0);assert.equal(stored,0);assert.equal(queries,2);
});
