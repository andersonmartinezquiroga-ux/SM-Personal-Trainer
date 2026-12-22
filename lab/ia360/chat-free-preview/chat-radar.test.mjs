import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {radarCommand,consultRadar,freeModelContext} from './chat-radar.mjs';
const summary={schema:1,source:'Airtable',historical_records:2,opportunities_total:3,opportunity_statuses:[{status:'Respuesta recibida',count:1},{status:'Identificada',count:2}],scope:'aggregate_only',individual_receipts_verified:false,dispatchAuthorized:false};
const digest=createHash('sha256').update(JSON.stringify(summary)).digest('hex');
const payload={state:'complete',captured_at:'2026-12-21T12:00:00.000Z',snapshot_sha256:digest,summary};
const now=Date.parse('2026-12-21T13:00:00Z');
test('only explicit read-only commands are routed',()=>{assert.ok(radarCommand('¿Buenas noticias de Radar Mundial?'));assert.ok(!radarCommand('envíe 100 candidaturas en Radar Mundial'));});
test('one read-only request; verified snapshot; no external model',async()=>{let n=0;const r=await consultRadar({now,fetcher:async(url,opt)=>{n++;assert.equal(url,'/api/radar-aggregate');assert.equal(opt.method,'GET');return Response.json(payload)}});assert.equal(n,1);assert.equal(r.digest,digest);assert.match(r.text,/Oportunidades: 3/);assert.match(r.text,/no acuses individuales verificados/);});
test('older same snapshot is not presented as new news',async()=>{const r=await consultRadar({now:now+2*86400000,lastDigest:digest,fetcher:async()=>Response.json(payload)});assert.match(r.text,/más de 24 horas/);assert.match(r.text,/misma copia ya fue consultada/);});
test('foreign or expired preview and tampered data rejected',async()=>{await assert.rejects(consultRadar({now,fetcher:async()=>new Response('',{status:403})}),/no tiene autorización/);await assert.rejects(consultRadar({now,fetcher:async()=>Response.json({...payload,snapshot_sha256:'0'.repeat(64)})}),/INVALID_DIGEST/);});
test('private Radar messages never included in OpenRouter context',()=>{const x=freeModelContext({draft:'Hola',messages:[{role:'user',content:'Radar',local:true},{role:'assistant',content:'Datos privados',local:true},{role:'user',content:'Pregunta normal'},{role:'assistant',content:'Respuesta normal'}]});assert.deepEqual(x,[{role:'user',content:'Pregunta normal'},{role:'assistant',content:'Respuesta normal'},{role:'user',content:'Hola'}]);});
test('a cold 503 retries exactly once, on the same read-only endpoint',async()=>{
 let n=0,notice=0,waits=0;
 const r=await consultRadar({now,wait:async ms=>{assert.equal(ms,2500);waits++},onRetry:()=>notice++,fetcher:async(url,opt)=>{assert.equal(url,'/api/radar-aggregate');assert.equal(opt.method,'GET');return ++n===1?Response.json({state:'unconfirmed'},{status:503}):Response.json(payload)}});
 assert.equal(n,2);assert.equal(notice,1);assert.equal(waits,1);assert.equal(r.digest,digest);
});
test('persistent 503 stops after second read, no infinite loop',async()=>{
 let n=0;await assert.rejects(consultRadar({now,wait:async()=>{},fetcher:async()=>{n++;return new Response('',{status:503})}}),/intento adicional/);assert.equal(n,2);
});
test('no retry for authentication rejection, quota or bad content',async()=>{
 for(const code of [401,403,429,500]){let n=0;await assert.rejects(consultRadar({now,wait:async()=>{throw Error('unexpected retry')},fetcher:async()=>{n++;return new Response('',{status:code})}}));assert.equal(n,1);}
});
test('abort during delay prevents second request',async()=>{
 let n=0;const c=new AbortController();await assert.rejects(consultRadar({now,signal:c.signal,wait:async()=>{c.abort()},fetcher:async()=>{n++;return new Response('',{status:503})}}),/aborted/);assert.equal(n,1);
});
test('failed second response does not reveal a private snapshot',async()=>{
 let n=0;await assert.rejects(consultRadar({now,wait:async()=>{},fetcher:async()=>++n===1?new Response('',{status:503}):new Response('',{status:403})}),/no tiene autorización/);assert.equal(n,2);
});
