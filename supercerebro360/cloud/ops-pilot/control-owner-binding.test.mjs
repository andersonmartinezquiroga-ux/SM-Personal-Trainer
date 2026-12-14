import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {identityDigest,createOwnerBindingReader} from './control-owner-binding.mjs';
import {makePrivatePanelHandler} from './control-panel-http.mjs';
import {retainOwnerOrderLab} from './control-owner-binding-writer.lab.mjs';

const {PGlite}=await import(process.env.PGLITE_MODULE??'@electric-sql/pglite');
const key='sjm-ops40-panel-pilot-v1-11111111-1111-4111-8111-111111111111-22222222-2222-4222-8222-222222222222';
const key2=key.replace('22222222-2222-4222-8222-222222222222','33333333-3333-4333-8333-333333333333');
const policy={origin:'https://test-panel.example.test',owner:'owner-fixture',panel:'panel-fixture',
 audience:'control-fixture',batch:'one-only-fixture',target:{slot:29,threadId:'worker-fixture'}};
const session={kind:'owner_session',authenticated:true,subject:policy.owner,panel:policy.panel,
 audience:policy.audience,sessionId:'session-one'};
const bindingSQL=readFileSync(new URL('./control-owner-binding.lab.sql',import.meta.url),'utf8');

async function setup(t,{binding=true,seed=true}={}) {
 const folder=await mkdtemp(join(tmpdir(),'sjm-permission-lab-')); const path=join(folder,'pg');
 let db=new PGlite(path);
 const pool={query:(...args)=>db.query(...args)};
 t.after(async()=>{await db.close();await rm(folder,{recursive:true,force:true});});
 await db.exec(`create schema sjm_ops;
 create table sjm_ops.command_jobs(id bigint generated always as identity primary key, request_key text not null unique,
  instruction text not null,intent text not null,tool_code text not null,action_code text not null,
  target_scope text not null,authorization_level text not null,status text not null,external_request_id bigint,
  requested_at timestamptz not null,started_at timestamptz,finished_at timestamptz,
  result jsonb not null,evidence jsonb not null,last_error text);
 `+bindingSQL);
 const ownerDigest=identityDigest('owner',policy.panel,policy.audience,policy.owner);
 const sessionDigest=identityDigest('session',policy.panel,policy.audience,session.sessionId);
 const seedRow=(id,k)=>db.query(`insert into sjm_ops.command_jobs overriding system value values
  ($1,$2,'Operaciones: solicitud piloto retenida','ops40_panel_pilot_v1','control','ops40_native_pilot_hold',
   'internal_owner_pilot','supervised','needs_authorization',null,clock_timestamp(),null,null,'{}','{}',null)`,[id,k]);
 const seedBinding=(id,k,slot=29)=>db.query(`insert into sjm_ops.ops40_owner_binding_lab
  select $1,$2,$3,$4,$5,$6,$7,requested_at,requested_at+interval '4 minutes',null
  from sjm_ops.command_jobs where request_key=$2`,[id,k,ownerDigest,sessionDigest,policy.panel,policy.audience,slot]);
 if(seed)await seedRow(71,key);
 if(seed&&binding)await seedBinding(71,key);
 let enabled=true;
 const real=createOwnerBindingReader(pool,policy,{isPilotEnabled:()=>enabled});
 let sends=0,fault=''; const getRow=async()=> (await db.query('select result from sjm_ops.command_jobs where id=71')).rows[0].result;
 const host={
  db:pool,
  // Injected only by this test; no HTTP header supplies the owner.
  readTrustedOwnerSession:()=>({...session,expiresAtMs:Date.now()+30_000}),
  readHeld:real.readHeld,confirmReservation:async(ticket,s,signal)=>{
    if(fault==='pause')enabled=false;
    if(fault==='revoke')await db.query('update sjm_ops.ops40_owner_binding_lab set revoked_at=clock_timestamp()');
    if(fault==='other-attempt')return real.confirmReservation({...ticket,attemptId:'66666666-6666-4666-8666-666666666666'},s,signal);
    return real.confirmReservation(ticket,s,signal);
  },
  sendOnce:ticket=>{sends++;return {...ticket,acceptedAtMs:Date.now(),turnId:'test-turn',receiptId:'test-receipt'};},
  storeAdmission:()=> 'a'.repeat(64)
 };
 const handler=makePrivatePanelHandler(policy,host);
 const post=async (k=key)=> (await handler(new Request(policy.origin+'/ops/piloto',{method:'POST',
  headers:{origin:policy.origin,'content-type':'application/json'},body:JSON.stringify({requestKey:k})}))).json();
 const retain=async (requestKey=key,kind='owner_session')=>retainOwnerOrderLab({db:pool,policy,isPilotEnabled:()=>enabled,
   readTrustedClick:()=>({method:'POST',origin:policy.origin,explicitClick:true,requestKey,
    session:{...session,kind,expiresAtMs:Date.now()+60000}})});
 return {real,post,retain,sends:()=>sends,getRow,seedRow,seedBinding,fault:x=>{fault=x;},
  query:(...x)=>db.query(...x),enable:v=>{enabled=v;},reopen:async()=>{await db.close();db=new PGlite(path);await db.waitReady;}};
}

test('matching durable approval is readable after reopening and goes through exact existing claim once',async t=>{
 const a=await setup(t);
 await a.reopen();
 assert.equal((await a.real.readHeld(key,session.sessionId)).commandId,71);
 assert.equal(await a.real.readHeld(key,'other-session'),null);
 const result=await a.post();
 assert.equal(result.estado,'recibida');assert.equal(result.ejecucionVerificada,false);
 assert.equal(a.sends(),1);assert.equal((await a.getRow()).dispatch_state,'native_turn_bound');
 await a.reopen();assert.equal((await a.post()).estado,'no_autorizada');assert.equal(a.sends(),1);
});
test('a queue row by itself does not prove the owner approved the action',async t=>{
 const a=await setup(t,{binding:false});
 assert.equal((await a.post()).estado,'no_autorizada');assert.deepEqual(await a.getRow(),{});assert.equal(a.sends(),0);
});
test('paired identifiers and the pinned worker must all match',async t=>{
 const a=await setup(t,{binding:false});
 await a.seedRow(72,key2);await a.seedBinding(72,key);
 assert.equal(await a.real.readHeld(key,session.sessionId),null);
 await a.query('delete from sjm_ops.ops40_owner_binding_lab');
 await a.seedBinding(71,key,30);
 assert.equal((await a.post()).estado,'no_autorizada');assert.equal(a.sends(),0);
});
test('the binding can be revoked after reservation and remains revoked after reopening',async t=>{
 const a=await setup(t);a.fault('revoke');
 assert.equal((await a.post()).estado,'por_confirmar');assert.equal(a.sends(),0);
 assert.equal((await a.getRow()).dispatch_state,'claimed_once');
 await a.reopen();assert.equal((await a.post()).estado,'no_autorizada');assert.equal(a.sends(),0);
});
test('confirmation of a different reservation is not authority to send',async t=>{
 const a=await setup(t);a.fault('other-attempt');
 assert.equal((await a.post()).estado,'por_confirmar');assert.equal(a.sends(),0);
 assert.equal((await a.getRow()).dispatch_state,'claimed_once');
});
test('expired approvals do not proceed even if the retained queue row is fresh',async t=>{
 const a=await setup(t);
 await a.query("update sjm_ops.ops40_owner_binding_lab set clicked_at=clock_timestamp()-interval '2 minutes',expires_at=clock_timestamp()-interval '1 minute'");
 assert.equal((await a.post()).estado,'no_autorizada');assert.deepEqual(await a.getRow(),{});assert.equal(a.sends(),0);
});

test('host pause checked before lookup and again after reservation prevents send',async t=>{
 const a=await setup(t);a.enable(false);
 assert.equal((await a.post()).estado,'no_autorizada');assert.deepEqual(await a.getRow(),{});
 a.enable(true);a.fault('pause');
 assert.equal((await a.post()).estado,'por_confirmar');assert.equal(a.sends(),0);
 assert.equal((await a.getRow()).dispatch_state,'claimed_once');
 a.enable(true);assert.equal((await a.post()).estado,'no_autorizada');assert.equal(a.sends(),0);
});

test('parallel authentic lab clicks atomically create one held row and one durable binding',async t=>{
 const a=await setup(t,{seed:false});
 const r=await Promise.all([a.retain(),a.retain(),a.retain(key2)]);
 assert.equal(r.filter(x=>x.state==='retenida').length,1);
 assert.ok(r.every(x=>x.dispatchAllowed===false));
 const {rows:[order]}=await a.query('select request_key from sjm_ops.command_jobs');
 assert.equal((await a.query('select count(*) as n from sjm_ops.command_jobs')).rows[0].n,1);
 assert.equal((await a.query('select count(*) as n from sjm_ops.ops40_owner_binding_lab')).rows[0].n,1);
 await a.reopen();assert.equal((await a.post(order.request_key)).estado,'recibida');assert.equal(a.sends(),1);
});
test('writer refuses service callers; a failed approval insert rolls back its order',async t=>{
 const a=await setup(t,{seed:false});
 assert.equal((await a.retain(key,'service_token')).state,'no_autorizada');
 await a.query('alter table sjm_ops.ops40_owner_binding_lab add constraint force_fixture_failure check (target_slot!=29)');
 assert.equal((await a.retain()).state,'por_confirmar');
 assert.equal((await a.query('select count(*) as n from sjm_ops.command_jobs')).rows[0].n,0);
 assert.equal(a.sends(),0);
});
