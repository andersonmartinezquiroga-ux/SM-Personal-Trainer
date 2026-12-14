import test from 'node:test';
import assert from 'node:assert/strict';
import {createOwnerBindingReader,identityDigest} from './control-owner-binding.mjs';
import {prepareRetainedNotice} from './control-mcp-event-notice.mjs';
const owner='owner-lab',panel='panel-lab',audience='aud-lab';
const key='sjm-ops40-panel-pilot-v1-11111111-1111-4111-8111-111111111111-22222222-2222-4222-8222-222222222222';
function fixture(patch={},sessionPatch={},gate=()=>true){
 const now=Date.now(),session={kind:'owner_session',authenticated:true,subject:owner,panel,audience,sessionId:'session-a',expiresAtMs:now+10000,...sessionPatch};
 const row={command_id:7,request_key:key,intent:'ops40_panel_pilot_v1',status:'needs_authorization',requested_at_ms:now-1000,expires_at_ms:now+20000,...patch};
 let queries=0;
 const db={query:async(sql,args)=>{queries++;assert.match(sql,/b\.expires_at\) \* 1000 AS expires_at_ms/);assert.equal(args[2],identityDigest('session',panel,audience,'session-a'));assert.equal(args[5],29);assert.equal(args[6],null);return {rows:[row]};}};
 const reader=createOwnerBindingReader(db,{owner,panel,audience,target:{threadId:'worker-lab',slot:29}},{isPilotEnabled:()=>gate(session)});
 return {reader,session,row,queries:()=>queries};
}
test('exact stored expiry survives projection and reaches the signed event preparation',async()=>{
 const f=fixture({}, {expiresAtMs:Date.now()+50000});const record=await f.reader.readEventHeld(key,f.session);assert.equal(record.expiresAtMs,f.row.expires_at_ms);assert.ok(prepareRetainedNotice(record,owner));assert.ok(Object.isFrozen(record));assert.ok(!Object.hasOwn(record,'sessionId'));
});
test('shorter session expiry limits notice without extending the recorded authority',async()=>{
 const f=fixture();const record=await f.reader.readEventHeld(key,f.session);assert.equal(record.expiresAtMs,f.session.expiresAtMs);
});
test('missing, expired, malformed or excessive persisted expiry fails closed',async()=>{
 for(const expires_at_ms of [null,undefined,Date.now()-1,'bad',Date.now()+301000]){const f=fixture({expires_at_ms});assert.equal(await f.reader.readEventHeld(key,f.session),null);}
});
test('foreign identity and paused pilot are rejected before any database lookup',async()=>{
 const foreign=fixture({}, {subject:'other'});assert.equal(await foreign.reader.readEventHeld(key,foreign.session),null);assert.equal(foreign.queries(),0);
 const paused=fixture({}, {},()=>false);assert.equal(await paused.reader.readEventHeld(key,paused.session),null);assert.equal(paused.queries(),0);
});
test('session values are snapshotted before gate and a late pause suppresses the notice',async()=>{
 let count=0;const f=fixture({}, {},s=>{s.sessionId='session-mutated';return ++count===1;});assert.equal(await f.reader.readEventHeld(key,f.session),null);assert.equal(f.queries(),1);
});
