import test from 'node:test';
import assert from 'node:assert/strict';
import {setTimeout as delay} from 'node:timers/promises';
import {verifyOwnerPanelOrder as verify} from './control-owner-ingress.mjs';
const key='sjm-ops40-panel-pilot-v1-11111111-1111-4111-8111-111111111111-22222222-2222-4222-8222-222222222222';
function fixture(){
 const nowMs=Date.now();
 const policy={origin:'https://panel.example.test',owner:'owner-lab',audience:'control-lab',panel:'panel-lab',target:{threadId:'worker-original',slot:29},batch:'batch-lab',nowMs};
 const request={method:'POST',origin:policy.origin,body:{requestKey:key}};
 const session={authenticated:true,subject:policy.owner,audience:policy.audience,panel:policy.panel,kind:'owner_session',sessionId:'session-original',expiresAtMs:nowMs+10000};
 const row={requestKey:key,commandId:71,owner:policy.owner,panel:policy.panel,sessionId:session.sessionId,targetSlot:29,status:'needs_authorization',intent:'ops40_panel_pilot_v1',explicitClick:true,costCOP:0,externalAction:false,paused:false,hasPriorAttempt:false,requestedAtMs:nowMs-1000};
 return {policy,request,session,row};
}
const denied={state:'not_authorized',grant:null};
test('cannot switch the pinned worker while a retained row is being read',async()=>{
 const q=fixture();
 const r=await verify(q.request,q.policy,{readOwnerSession:()=>q.session,readHeld:async()=>{await Promise.resolve();q.policy.target.threadId='worker-unapproved';return q.row;}});
 assert.equal(r.grant?.threadId,'worker-original');
});
test('session that expires during the retained-row read yields no grant',async()=>{
 const q=fixture();q.session.expiresAtMs=q.policy.nowMs+20;
 const r=await verify(q.request,q.policy,{readOwnerSession:()=>q.session,readHeld:async()=>{await delay(65);return q.row;}});
 assert.deepEqual(r,denied);
});
test('retained click that becomes stale during its lookup yields no grant',async()=>{
 const q=fixture();q.row.requestedAtMs=q.policy.nowMs-300000+20;
 const r=await verify(q.request,q.policy,{readOwnerSession:()=>q.session,readHeld:async()=>{await delay(65);return q.row;}});
 assert.deepEqual(r,denied);
});
test('session identifier mutated during lookup cannot rebind a foreign retained row',async()=>{
 const q=fixture();
 const r=await verify(q.request,q.policy,{readOwnerSession:()=>q.session,readHeld:async(_,sid)=>{assert.equal(sid,'session-original');await Promise.resolve();q.session.sessionId='session-foreign';return {...q.row,sessionId:'session-foreign'};}});
 assert.deepEqual(r,denied);
});
test('short valid lookup preserves the one-worker grant',async()=>{
 const q=fixture();
 const r=await verify(q.request,q.policy,{readOwnerSession:()=>q.session,readHeld:()=>q.row});
 assert.equal(r.state,'owner_order_verified');assert.equal(r.grant.threadId,'worker-original');assert.equal(r.grant.pilotCap,1);assert.equal(r.grant.massStartEnabled,false);
});
