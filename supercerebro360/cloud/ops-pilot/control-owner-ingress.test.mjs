import test from 'node:test';
import assert from 'node:assert/strict';
import {verifyOwnerPanelOrder as verify} from './control-owner-ingress.mjs';
const k='sjm-ops40-panel-pilot-v1-11111111-1111-4111-8111-111111111111-22222222-2222-4222-8222-222222222222';
const f=()=>{
 const request={method:'POST',origin:'https://panel.example.test',body:{requestKey:k}};
 const policy={owner:'owner-lab',audience:'control-lab',panel:'panel-lab',origin:request.origin,
   target:{threadId:'registered-worker-lab',slot:29},batch:'batch-lab',nowMs:1_000_000};
 const session={authenticated:true,subject:policy.owner,audience:policy.audience,panel:policy.panel,
   kind:'owner_session',sessionId:'session-lab',expiresAtMs:1_001_000};
 const row={requestKey:k,commandId:71,owner:policy.owner,panel:policy.panel,sessionId:session.sessionId,
   targetSlot:29,status:'needs_authorization',intent:'ops40_panel_pilot_v1',explicitClick:true,costCOP:0,
   externalAction:false,paused:false,hasPriorAttempt:false,requestedAtMs:999_000};
 return {request,policy,session,row};
};
const attempt=async change=>{
 const q=f();change(q);let read=0;
 const r=await verify(q.request,q.policy,{readOwnerSession:()=>q.session,readHeld:(a,b)=>{
   read++;assert.equal(a,k);assert.equal(b,'session-lab');return q.row;
 }});
 return {r,read};
};
test('only the retained explicit action builds a grant for the pinned worker',async()=>{
 const {r,read}=await attempt(()=>{});
 assert.equal(read,1);assert.equal(r.state,'owner_order_verified');
 assert.equal(r.grant.commandId,71);assert.equal(r.grant.slot,29);assert.equal(r.grant.pilotCap,1);
 assert.equal(r.grant.threadId,'registered-worker-lab');assert.equal(r.grant.massStartEnabled,false);
 assert.equal(r.grant.validFromMs,999000);
});
test('foreign origin, GET and browser-supplied authority or target never read the queue',async()=>{
 for(const change of [q=>q.request.origin='https://other.test',q=>q.request.method='GET',
   q=>q.request.body.ownerAuthenticated=true,q=>q.request.body.threadId='other',
   q=>q.request.body.requestKey='wrong']) {
  const {r,read}=await attempt(change);assert.equal(r.grant,null);assert.equal(read,0);
 }
});
test('service access, wrong owner, panel or audience, expired or missing session fail closed',async()=>{
 for(const change of [q=>q.session.kind='service_token',q=>q.session.subject='other',
   q=>q.session.audience='other',q=>q.session.panel='other',q=>q.session.expiresAtMs=q.policy.nowMs,
   q=>q.session=null]) {
  const {r,read}=await attempt(change);assert.equal(r.grant,null);assert.equal(read,0);
 }
});
test('wrong or stale retained row, different slot and uncertain attempt cannot yield a grant',async()=>{
 for(const change of [q=>q.row.sessionId='other',q=>q.row.requestKey='other',q=>q.row.targetSlot=30,
   q=>q.row.hasPriorAttempt=true,q=>q.row.explicitClick=false,q=>q.row.costCOP=1,
   q=>q.row.requestedAtMs=0,q=>q.row.requestedAtMs=q.policy.nowMs+1,q=>q.row=null]) {
  const {r,read}=await attempt(change);assert.equal(read,1);assert.equal(r.grant,null);
 }
});
test('lookup failure returns no grant and leaks no exception',async()=>{
 const {request,policy,session}=f();
 assert.deepEqual(await verify(request,policy,{readOwnerSession:()=>session,readHeld(){throw Error('private');}}),
  {state:'not_authorized',grant:null});
});

import {runPrivatePilot} from './work-control-pilot.mjs';
test('existing pilot entry touches no reservation or send without valid owner ingress',async()=>{
 const q=f();
 let queries=0,sends=0;
 const result=await runPrivatePilot({
  db:{query(){queries++;}},authorizeOne:async()=>{
   const r=await verify(q.request,q.policy,{readOwnerSession:()=>null,readHeld:()=>q.row});
   return r.grant;
  },
  sendOnce(){sends++;},confirmReservation:()=>true,storeAdmission:()=>null
 });
 assert.equal(result.state,'disabled');assert.equal(queries,0);assert.equal(sends,0);
});
test('valid ingress cannot resend when the existing private claim returns no row',async()=>{
 const q=f();
 let queries=0,sends=0;
 const result=await runPrivatePilot({
  db:{query(sql,args){
   queries++;assert.match(sql,/dispatch_state/);assert.equal(args[0],71);
   assert.equal(args[1],k);return {rows:[]};
  }},
  authorizeOne:async()=>(await verify(q.request,q.policy,{
   readOwnerSession:()=>q.session,readHeld:()=>q.row
  })).grant,
  sendOnce(){sends++;},confirmReservation:()=>true,storeAdmission:()=>null
 });
 assert.equal(result.state,'readback_required');assert.equal(queries,1);assert.equal(sends,0);
});
