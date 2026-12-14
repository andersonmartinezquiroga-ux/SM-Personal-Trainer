import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Readable} from 'node:stream';
import {createServer} from 'node:http';
import {createHash} from 'node:crypto';
import {makeOwnerClickHandler} from './control-owner-click.mjs';

const {PGlite}=await import(process.env.PGLITE_MODULE??'@electric-sql/pglite');
const owner='11111111-1111-4111-8111-111111111111', sid='22222222-2222-4222-8222-222222222222';
const config={origin:'https://panel.example.test',owner,audience:'control-lab',panel:'alternate-lab',batch:'one-lab',
 target:{slot:29,threadId:'worker-lab'},base:'https://example.supabase.co',publicKey:'sb_publishable_test',
 requestKey:'sjm-ops40-panel-pilot-v1-'+owner+'-33333333-3333-4333-8333-333333333333'};
const writer=readFileSync(new URL('./control-owner-binding-write.lab.sql',import.meta.url),'utf8');
const bindReceipt=readFileSync(new URL('./control-bind-native-turn.sql',import.meta.url),'utf8');
const binding=readFileSync(new URL('./control-owner-binding.lab.sql',import.meta.url),'utf8');

async function setup(t,{loseInsert=false,revokeAtRecheck=false,failBindOnce=false}={}) {
 const folder=await mkdtemp(join(tmpdir(),'sjm-joint-click-'));const path=join(folder,'pg');
 let db=new PGlite(path), sends=0, auth=0, lost=false, bindFailed=false;
 await db.exec(`create schema sjm_ops;
 create table sjm_ops.command_jobs(id bigint generated always as identity primary key, request_key text not null unique,
  instruction text not null,intent text not null,tool_code text not null,action_code text not null,target_scope text not null,
  authorization_level text not null,status text not null,external_request_id bigint,requested_at timestamptz not null,
  started_at timestamptz,finished_at timestamptz,result jsonb not null,evidence jsonb not null,last_error text);
 create table sjm_ops.fixture_receipts(command_id bigint primary key,digest text not null);
 `+binding);
 const token='e30.'+Buffer.from(JSON.stringify({sub:owner,iss:config.base+'/auth/v1',aud:'authenticated',
  role:'authenticated',session_id:sid,exp:Math.floor(Date.now()/1000)+60})).toString('base64url')+'.fake';
 const proxy={query:async(sql,args)=>{
  if(failBindOnce&&!bindFailed&&sql===bindReceipt){bindFailed=true;throw Error('fixture bind failed after private storage');}
  const r=await db.query(sql,args);
  if(loseInsert&&!lost&&sql===writer&&r.rows.length===1){lost=true;throw Error('fixture lost committed acknowledgement');}
  return r;
 }};
 const handler=()=>makeOwnerClickHandler(config,{
  db:proxy,isPilotEnabled:()=>true,
  sendOnce:ticket=>{sends++;return {...ticket,turnId:'fixture-turn',receiptId:'fixture-receipt',acceptedAtMs:Date.now()};},
  storeAdmission:async proof=>{
   const digest=createHash('sha256').update(JSON.stringify(proof)).digest('hex');
   await db.query('insert into sjm_ops.fixture_receipts values ($1,$2)',[proof.commandId,digest]);
   return digest;
  }
 },async(url,o)=>{
  assert.equal(o.headers.Authorization,'Bearer '+token);
  if(url.endsWith('/auth/v1/user')){
   auth++;
   if(revokeAtRecheck&&auth===3)await db.query('update sjm_ops.ops40_owner_binding_lab set revoked_at=clock_timestamp()');
   return Response.json({id:owner});
  }
  assert.deepEqual(JSON.parse(o.body),{p_action:'snapshot',p_key:null});
  return Response.json({scope:'read_only_status_snapshot',activation_verified:false});
 });
 let active=handler();
 const server=createServer(async(req,res)=>{
  try{
    const r=await active(new Request(config.origin+req.url,{method:req.method,headers:req.headers,body:Readable.toWeb(req),duplex:'half'}));
    res.writeHead(r.status,Object.fromEntries(r.headers));res.end(await r.text());
  }catch{res.writeHead(500);res.end('{}');}
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 t.after(async()=>{await new Promise(r=>server.close(r));await db.close();await rm(folder,{recursive:true,force:true});});
 return {sends:()=>sends,all:async ()=>(await db.query('select q.result,b.revoked_at,f.digest from sjm_ops.command_jobs q join sjm_ops.ops40_owner_binding_lab b on b.command_id=q.id left join sjm_ops.fixture_receipts f on f.command_id=q.id')).rows,
  reopen:async()=>{await db.close();db=new PGlite(path);await db.waitReady;active=handler();},
  post:async()=>{
   const r=await fetch('http://127.0.0.1:'+server.address().port+'/ops/piloto/confirmar',{method:'POST',
   headers:{origin:config.origin,authorization:'Bearer '+token,'content-type':'application/json'},body:'{"confirmar":"una_orden"}'});
   return r.json();
 }};
}
test('joint handler over local HTTP stores one real PostgreSQL reservation and one matching fixture receipt',async t=>{
 const a=await setup(t);
 const views=await Promise.all([a.post(),a.post(),a.post()]);
 assert.equal(views.filter(x=>x.estado==='recibida').length,1);
 assert.equal(views.every(x=>x.ejecucionVerificada===false),true);
 assert.doesNotMatch(JSON.stringify(views),/fixture-turn|fixture-receipt|worker-lab/);
 const rows=await a.all();assert.equal(rows.length,1);assert.equal(a.sends(),1);
 assert.equal(rows[0].result.dispatch_state,'native_turn_bound');assert.equal(rows[0].result.native_turn_digest,rows[0].digest);
 await a.reopen();assert.equal((await a.post()).estado,'por_confirmar');assert.equal(a.sends(),1);
});
test('lost committed acknowledgement retains one real row and never sends, even after database reopen',async t=>{
 const a=await setup(t,{loseInsert:true});
 assert.equal((await a.post()).estado,'por_confirmar');assert.equal((await a.all()).length,1);
 await a.reopen();assert.equal((await a.post()).estado,'por_confirmar');assert.equal(a.sends(),0);
 assert.deepEqual((await a.all())[0].result,{});
});
test('durable revocation after the claim stops the combined handler before transport',async t=>{
 const a=await setup(t,{revokeAtRecheck:true});
 assert.equal((await a.post()).estado,'por_confirmar');assert.equal(a.sends(),0);
 const [row]=await a.all();assert.ok(row.revoked_at);assert.equal(row.digest,null);
 assert.equal(row.result.dispatch_state,'claimed_once');
});

test('receipt stored but not bound is never accepted or resent after reopen',async t=>{
 const a=await setup(t,{failBindOnce:true});
 const response=await a.post();assert.equal(response.estado,'por_confirmar');
 assert.equal(response.ejecucionVerificada,false);
 const [before]=await a.all();assert.match(before.digest,/^[a-f0-9]{64}$/);
 assert.equal(before.result.dispatch_state,'native_admission_unknown');
 assert.equal(before.result.native_turn_digest,undefined);
 await a.reopen();assert.equal((await a.post()).estado,'por_confirmar');assert.equal(a.sends(),1);
 const [after]=await a.all();assert.equal(after.result.dispatch_attempt,before.result.dispatch_attempt);
 assert.equal(after.digest,before.digest);
});
