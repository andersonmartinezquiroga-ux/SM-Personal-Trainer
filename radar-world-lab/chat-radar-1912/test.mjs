import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import assert from 'node:assert/strict';
import {setImmediate as tick} from 'node:timers/promises';
const src=readFileSync('radar-preview/ia360-app.js','utf8');
const start=src.indexOf('function openPrivateRadar()');
const end=src.indexOf('const candidate=retryTurn',start);
assert(start>=0&&end>start);
const d=new EventTarget(),w=new EventTarget(),dialog=new EventTarget();
const out={},button={},refresh={},close={},prompt={value:' /RADAR '};
dialog.querySelector=k=>({output:out,'#reloadRadar':refresh,'#closeRadar':close}[k]);
dialog.showModal=()=>dialog.open=true;
dialog.close=()=>{dialog.open=false;dialog.dispatchEvent(new Event('close'));};
d.getElementById=k=>({privateRadar:dialog,openRadar:button}[k]);
const summary={scope:'aggregate_only',schema:1,source:'Airtable',individual_receipts_verified:false,
 dispatchAuthorized:false,historical_records:3,opportunities_total:8,
 opportunity_statuses:[{status:'Consulta enviada',count:8}]};
const data={state:'complete',captured_at:'2026-12-19T19:00:00Z',summary};
let calls=0,status=200,release;
const ctx={document:d,window:w,AbortController,setTimeout,clearTimeout,busy:false,
 active:1,activeChat:()=>({id:1}),attachmentReads:new Map(),$:()=>prompt,
 fetch:async(url,opts)=>{
   calls++;
   assert.equal(url,'/api/radar-aggregate');
   assert.equal(opts.credentials,'same-origin');
   assert.equal(opts.cache,'no-store');
   assert.equal(opts.redirect,'error');
   assert(!opts.body&&!opts.method);
   if(status===0)return new Promise(resolve=>release=resolve);
   return {status,ok:status===200,json:async()=>data};
 }};
runInNewContext(src.slice(start,end)+'return "chat";}',ctx);
await ctx.send();
await tick();
assert.match(out.textContent,/Oportunidades: 8/);
assert.match(out.textContent,/Expedientes históricos: 3/);
assert.equal(calls,1);
for(status of [401,403,503,200]){
 summary.opportunities_total=9;
 await refresh.onclick();
 assert.match(out.textContent,status===401||status===403?/acceso/:/verificar/);
 assert(!out.textContent.includes('Oportunidades'));
}
status=0;
const pending=refresh.onclick();
await refresh.onclick();
assert.equal(calls,6);
close.onclick();
assert.equal(out.textContent,'');
status=200;
summary.opportunities_total=8;
button.onclick();
await tick();
release({ok:true,status:200,json:async()=>({...data,summary:{...summary,historical_records:999}})});
await pending;
assert.match(out.textContent,/Expedientes históricos: 3/);
w.dispatchEvent(new Event('pagehide'));
assert(!dialog.open&&!out.textContent);
prompt.value='hola';
assert.equal(await ctx.send(),'chat');
assert.equal(calls,7);
console.log('OK /radar, private GET, totals, 401/403/503, invalid payload, single flight, late response, pagehide, normal chat routing');
