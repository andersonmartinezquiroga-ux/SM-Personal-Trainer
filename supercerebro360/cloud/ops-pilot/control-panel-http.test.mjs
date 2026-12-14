import test from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {Readable} from 'node:stream';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {makePrivatePanelHandler} from './control-panel-http.mjs';

const {PGlite}=await import(process.env.PGLITE_MODULE ?? '@electric-sql/pglite');
const k='sjm-ops40-panel-pilot-v1-11111111-1111-4111-8111-111111111111-22222222-2222-4222-8222-222222222222';
const policy={origin:'https://lab-panel.example.test',owner:'lab-owner',
  panel:'ops-lab',audience:'control-lab',target:{threadId:'worker-fixture',slot:29},batch:'lab-one'};
const schema=`create schema sjm_ops;
create table sjm_ops.command_jobs(id bigint primary key, request_key text not null,
 instruction text not null,intent text not null, tool_code text not null,
 action_code text not null,target_scope text not null,authorization_level text not null,
 status text not null,external_request_id bigint,requested_at timestamptz not null,
 started_at timestamptz,finished_at timestamptz,result jsonb not null,evidence jsonb not null,last_error text);
insert into sjm_ops.command_jobs values (71,'${k}','Operaciones: solicitud piloto retenida','ops40_panel_pilot_v1','control','ops40_native_pilot_hold','internal_owner_pilot','supervised','needs_authorization',null,clock_timestamp(),null,null,'{}','{}',null);`;

async function setup(t, {fast=false}={}) {
 const folder=await mkdtemp(join(tmpdir(),'sjm-http-lab-'));
 let db=new PGlite(join(folder,'pg'));
 await db.exec(schema);
 const session={kind:'owner_session',authenticated:true,subject:policy.owner,panel:policy.panel,
   audience:policy.audience,sessionId:'trusted-lab-session',expiresAtMs:Date.now()+60_000};
 const state={sends:0,mode:'ok',reads:0,sessionReads:0}; let sidecar;
 const host={
   db:{query:(...x)=>db.query(...x)},
   ...(fast?{timeoutMs:65,preflightTimeoutMs:65}:{}),
   // Test harness only: this marker is never accepted by the endpoint itself,
   // and never represents a production credential or a signed-in visitor.
   readTrustedOwnerSession:r=>{
    state.sessionReads++; if(state.mode==='slow-session')return new Promise(()=>{});
    if(r.headers.get('x-lab-fixture')==='owner')return state.mode==='rotated'&&state.sessionReads>1?{...session,sessionId:'other-session'}:session;
    return r.headers.get('x-lab-fixture')==='service'?{...session,kind:'service_token'}:null;
   },
   readHeld:async(key,sid)=>{
    state.reads++; if(sid!==session.sessionId)return null;
    const {rows:[row]}=await db.query('select id, status, result, requested_at from sjm_ops.command_jobs where request_key=$1',[key]);
    if(!row)return null;
    return {requestKey:key,commandId:Number(row.id),status:row.status,owner:policy.owner,panel:policy.panel,
      sessionId:sid,targetSlot:29,intent:'ops40_panel_pilot_v1',costCOP:0,explicitClick:true,
      paused:false,externalAction:false,hasPriorAttempt:Object.keys(row.result).length>0,
      requestedAtMs:new Date(row.requested_at).getTime()};
   },
   confirmReservation:()=>state.mode!=='revoked',
   sendOnce:ticket=>{
    state.sends++; if(state.mode==='uncertain')throw Error('synthetic transport failure');
    if(state.mode==='late-send')return new Promise(resolve=>{state.release=()=>resolve({...ticket,acceptedAtMs:Date.now(),turnId:'late-turn',receiptId:'late-receipt'});});
    return {...ticket,acceptedAtMs:Date.now(),turnId:'lab-turn',receiptId:'lab-receipt'};
   },
   storeAdmission:proof=>{sidecar=proof;return 'a'.repeat(64);}
 };
 const handler=makePrivatePanelHandler(policy,host);
 const server=createServer(async (req,res)=>{
  const request=new Request('http://localhost'+req.url,{method:req.method,headers:req.headers,
   ...(req.method==='POST'?{body:Readable.toWeb(req),duplex:'half'}:{})});
  const response=await handler(request);
  res.writeHead(response.status,Object.fromEntries(response.headers));
  res.end(await response.text());
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 t.after(async()=>{await new Promise(r=>server.close(r));await db.close();await rm(folder,{recursive:true,force:true});});
 const url='http://127.0.0.1:'+server.address().port+'/ops/piloto';
 return {state,sidecar:()=>sidecar,row:async()=>(await db.query('select result from sjm_ops.command_jobs')).rows[0].result,
  reopen:async()=>{await db.close();db=new PGlite(join(folder,'pg'));await db.waitReady;},
  post:async({actor='owner',origin=policy.origin,body={requestKey:k},method='POST'}={})=>{
   const r=await fetch(url,{method,headers:{origin,'content-type':'application/json','x-lab-fixture':actor},
    ...(method==='POST'?{body:JSON.stringify(body)}:{})});
   return {code:r.status,cache:r.headers.get('cache-control'),body:await r.json()};
  }};
}
test('real local HTTP rejects foreign origin, service-only access, extra input and oversized input',async t=>{
 const a=await setup(t);
 for(const input of [{origin:'https://other.test'},{actor:'service'},{actor:'anonymous'},{body:{requestKey:k,threadId:'override'}},{body:{requestKey:'x'.repeat(900)}},{method:'GET'}]){
  const r=await a.post(input);assert.ok([400,403,405].includes(r.code));
  assert.equal(r.body.ejecucionVerificada,false);
 }
 assert.equal(a.state.sends,0);assert.equal(a.state.reads,0);assert.deepEqual(await a.row(),{});
});
test('parallel clicks claim one order; HTTP returns admission only, and restart does not resend',async t=>{
 const a=await setup(t);
 const r=await Promise.all([a.post(),a.post()]);
 assert.equal(r.filter(x=>x.body.estado==='recibida').length,1);
 for(const v of r){
  assert.equal(v.cache,'private, no-store');assert.equal(v.body.ejecucionVerificada,false);
  assert.equal(v.body.activacionMasiva,false);assert.doesNotMatch(JSON.stringify(v.body),/lab-turn|lab-receipt|worker-fixture/);
 }
 assert.equal(a.state.sends,1);assert.equal(a.sidecar().turnId,'lab-turn');
 assert.equal((await a.row()).dispatch_state,'native_turn_bound');
 await a.reopen();assert.notEqual((await a.post()).body.estado,'recibida');assert.equal(a.state.sends,1);
});
test('uncertain transport stays retained across restart without repeat',async t=>{
 const a=await setup(t);a.state.mode='uncertain';
 const r=await a.post();assert.equal(r.body.estado,'por_confirmar');
 assert.equal((await a.row()).dispatch_state,'native_admission_unknown');
 await a.reopen();a.state.mode='ok';assert.notEqual((await a.post()).body.estado,'recibida');assert.equal(a.state.sends,1);
});
test('revocation after claim returns readback only and no dispatch',async t=>{
 const a=await setup(t);a.state.mode='revoked';
 assert.equal((await a.post()).body.estado,'por_confirmar');assert.equal(a.state.sends,0);
 assert.equal((await a.row()).dispatch_state,'claimed_once');
});

test('same owner with a different session after reservation stops without a send',async t=>{
 const a=await setup(t);a.state.mode='rotated';
 assert.equal((await a.post()).body.estado,'por_confirmar');
 assert.equal(a.state.sessionReads,2);assert.equal(a.state.sends,0);
 assert.equal((await a.row()).dispatch_state,'claimed_once');
});

test('stalled owner identity fails within its read window without queue lookup or send',async t=>{
 const a=await setup(t,{fast:true});a.state.mode='slow-session';
 assert.equal((await a.post()).body.estado,'no_autorizada');
 assert.equal(a.state.reads,0);assert.equal(a.state.sends,0);assert.deepEqual(await a.row(),{});
});
test('late native acknowledgement is not bound and restart preserves the original attempt',async t=>{
 const a=await setup(t,{fast:true});a.state.mode='late-send';
 assert.equal((await a.post()).body.estado,'por_confirmar');
 const retained=await a.row();assert.equal(retained.dispatch_state,'native_admission_unknown');
 a.state.release();await new Promise(r=>setImmediate(r));assert.equal(a.sidecar(),undefined);
 await a.reopen();a.state.mode='ok';await a.post();
 const after=await a.row();assert.equal(after.dispatch_attempt,retained.dispatch_attempt);
 assert.equal(a.state.sends,1);assert.equal(after.dispatch_state,'native_admission_unknown');
});
