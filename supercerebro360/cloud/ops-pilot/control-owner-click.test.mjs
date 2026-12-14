import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {setTimeout as delay} from 'node:timers/promises';
import {makeOwnerClickHandler} from './control-owner-click.mjs';
import {identityDigest} from './control-owner-binding.mjs';
const owner='11111111-1111-4111-8111-111111111111',sid='22222222-2222-4222-8222-222222222222';
const config={origin:'https://panel.example.test',owner,audience:'control-lab',panel:'alternate-lab',batch:'one-lab',target:{slot:29,threadId:'worker-lab'},base:'https://example.supabase.co',publicKey:'sb_publishable_test',requestKey:'sjm-ops40-panel-pilot-v1-'+owner+'-33333333-3333-4333-8333-333333333333'};
const files=Object.fromEntries(['owner-binding-write.lab','owner-binding-read','private-claim','pilot-cap','bind-native-turn','mark-native-unknown'].map(n=>[readFileSync(new URL('./control-'+n+'.sql',import.meta.url),'utf8'),n]));
function fixture(options={}){
 const cfg={...config,target:{...config.target}};
 const state={row:null,queries:[],auth:0,sends:0,stored:0};
 const key=cfg.requestKey;
 const token='e30.'+Buffer.from(JSON.stringify({sub:owner,iss:cfg.base+'/auth/v1',aud:'authenticated',role:'authenticated',session_id:sid,exp:Math.floor(Date.now()/1000)+60})).toString('base64url')+'.fake';
 const fetcher=async(url,opts)=>{
  assert.equal(opts.headers.Authorization,'Bearer '+token);
  if(url.endsWith('/auth/v1/user')){
   state.auth++;return Response.json({id:owner},{status:options.denyAt===state.auth?401:200});
  }
  assert.deepEqual(JSON.parse(opts.body),{p_action:'snapshot',p_key:null});
  return Response.json({scope:'read_only_status_snapshot',activation_verified:false});
 };
 const host={isPilotEnabled:async()=>!options.paused,preflightTimeoutMs:options.preflight??1000,timeoutMs:options.sendTimeout??1000,
  db:{async query(sql,args){
   const op=files[sql];assert.ok(op,'unknown SQL');state.queries.push(op);
   if(op==='owner-binding-write.lab'){
    assert.equal(args[0],key);assert.equal(args[1],identityDigest('owner',cfg.panel,cfg.audience,owner));assert.equal(args[2],identityDigest('session',cfg.panel,cfg.audience,sid));assert.equal(args[5],29);
    if(options.writeDelay)await delay(options.writeDelay);
    if(state.row)return {rows:[]};
    state.row={id:71,requested:Date.now(),state:'held',attempt:null};
    if(options.lostWrite)throw Error('commit response lost');
    return {rows:[{command_id:71}]};
   }
   const r=state.row;assert.ok(r);
   if(op==='owner-binding-read'){
    assert.equal(args[0],key);assert.equal(args[2],identityDigest('session',cfg.panel,cfg.audience,sid));
    if(args[6]===null?r.state!=='held':r.state!=='cap'||r.attempt!==args[6])return {rows:[]};
    return {rows:[{command_id:r.id,request_key:key,intent:'ops40_panel_pilot_v1',status:'needs_authorization',requested_at_ms:r.requested}]};
   }
   assert.equal(args[0],71);assert.equal(args[1],key);
   if(op==='private-claim'){
    if(r.state!=='held')return {rows:[]};r.state='claimed';r.attempt=args[2];
   }else{
    assert.equal(args[2],r.attempt);
    if(op==='pilot-cap'){assert.equal(r.state,'claimed');r.state='cap';}
    if(op==='bind-native-turn'){assert.equal(r.state,'cap');assert.match(args[3],/^[0-9a-f]{64}$/);r.state='bound';}
    if(op==='mark-native-unknown'){assert.equal(r.state,'cap');r.state='uncertain';}
   }
   return {rows:[{id:r.id,request_key:key,attempt:r.attempt}]};
  }},sendOnce:async ticket=>{state.sends++;assert.equal(ticket.threadId,'worker-lab');assert.equal(ticket.slot,29);assert.equal(ticket.attemptId,state.row.attempt);if(options.lostAck)throw Error('uncertain');return {...ticket,turnId:'native-fixture',receiptId:'receipt-fixture',acceptedAtMs:Date.now()};},
  storeAdmission:async proof=>{state.stored++;assert.equal(proof.turnId,'native-fixture');return 'a'.repeat(64);}};
 const build=()=>makeOwnerClickHandler(cfg,host,fetcher);
 const request=(body={confirmar:'una_orden'},origin=cfg.origin,path='/ops/piloto/confirmar')=>new Request(cfg.origin+path,{method:'POST',headers:{origin,authorization:'Bearer '+token,'content-type':'application/json'},body:JSON.stringify(body)});
 return {state,build,request,host,cfg};
}
test('one explicit click composes identity, durable binding, claim, cap, recheck and admission; competing click cannot resend',async()=>{
 const f=fixture(),h=f.build();const answers=await Promise.all([h(f.request()),h(f.request())]);const views=await Promise.all(answers.map(x=>x.json()));assert.deepEqual(views.map(x=>x.estado).sort(),['por_confirmar','recibida']);assert.equal(f.state.sends,1);assert.equal(f.state.stored,1);assert.equal(f.state.row.state,'bound');assert.equal(f.state.queries.filter(x=>x==='private-claim').length,1);assert.equal(f.state.auth,4);for(const v of views){assert.deepEqual(Object.keys(v).sort(),['activacionMasiva','ejecucionVerificada','estado','resultadoVerificado']);assert.equal(v.ejecucionVerificada,false);assert.equal(v.resultadoVerificado,false);}const retry=await f.build()(f.request());assert.equal((await retry.json()).estado,'por_confirmar');assert.equal(f.state.sends,1);
});
test('foreign origin, unconfirmed body, extra fields and direct dispatch path never read identity or DB',async()=>{
 const f=fixture(),h=f.build();for(const request of [f.request({confirmar:'una_orden'},'https://foreign.test'),f.request({confirmar:'no'}),f.request({confirmar:'una_orden',slot:30}),f.request({confirmar:'una_orden'},config.origin,'/ops/piloto')])assert.ok((await h(request)).status>=400);assert.equal(f.state.auth,0);assert.deepEqual(f.state.queries,[]);
});
test('revoked owner before dispatch and paused pilot fail without sending',async()=>{
 const f=fixture({denyAt:3}),h=f.build();assert.equal((await (await h(f.request())).json()).estado,'por_confirmar');assert.equal(f.state.row.state,'cap');assert.equal(f.state.sends,0);const p=fixture({paused:true});assert.equal((await p.build()(p.request())).status,403);assert.equal(p.state.row,null);
});
test('commit response lost retains original row; retry never dispatches it',async()=>{
 const f=fixture({lostWrite:true});const r=await f.build()(f.request());assert.equal((await r.json()).estado,'por_confirmar');assert.equal(f.state.row.state,'held');const retry=await f.build()(f.request());assert.equal((await retry.json()).estado,'por_confirmar');assert.equal(f.state.sends,0);
});
test('late insert response after deadline cannot dispatch; fresh handler cannot resend',async()=>{
 const f=fixture({writeDelay:70,preflight:25});const r=await f.build()(f.request());assert.equal((await r.json()).estado,'por_confirmar');await delay(90);assert.equal(f.state.row.state,'held');assert.equal(f.state.sends,0);const again=await f.build()(f.request());assert.equal((await again.json()).estado,'por_confirmar');await delay(90);assert.equal(f.state.sends,0);
});
test('uncertain native admission leaves same attempt and no new send after rebuilding handler',async()=>{
 const f=fixture({lostAck:true});assert.equal((await (await f.build()(f.request())).json()).estado,'por_confirmar');assert.equal(f.state.row.state,'uncertain');const attempt=f.state.row.attempt;assert.equal((await (await f.build()(f.request())).json()).estado,'por_confirmar');assert.equal(f.state.row.attempt,attempt);assert.equal(f.state.sends,1);assert.equal(f.state.stored,0);
});
test('no native host means cannot even construct click handler',()=>{const f=fixture();assert.throws(()=>makeOwnerClickHandler(f.cfg,{...f.host,sendOnce:undefined}));assert.equal(f.state.row,null);});
