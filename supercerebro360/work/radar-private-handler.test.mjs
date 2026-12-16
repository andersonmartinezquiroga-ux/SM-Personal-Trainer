import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
import {createRadarRead} from './radar-private-handler.mjs';
const snapshot_at='2026-12-16T10:00:00Z';
const sample={snapshot_at,jobs:{total:3,finished:2,last_finished:snapshot_at},directory:['private']};
async function call({owner=true,method='GET',cookie='fixture',data=sample,fail=false}={}){
 const trace=[];
 const client={async query(s){trace.push(s);if(s.includes('WITH latest')){
  if(fail)throw Error('private');
  return {rows:[{snapshot:data}]}
 }},release(){trace.push('released')}};
 const read=createRadarRead({verifyOwnerCookie:async()=>({authenticated:true,owner,scope:'radar.read'}),
  pool:{connect:async()=>client}});
 const res={setHeader(){},end(s){this.body=JSON.parse(s)}};
 await read({headers:{cookie},url:'/v1/radar/snapshot',method},res);
 return {trace,code:res.statusCode,body:res.body};
}
test('no session, wrong principal and POST do not query',async()=>{
 for(const [opt,status] of [[{cookie:''},401],[{owner:false},403],[{method:'POST'},404]]){
 const x=await call(opt);assert.equal(x.code,status);assert.deepEqual(x.trace,[])}
});
test('rollback with no private errors or fake result',async()=>{
 const x=await call({fail:true});assert.equal(x.code,503);assert.ok(!x.body.result);
 assert.deepEqual(x.trace.slice(-2),['ROLLBACK','released']);assert.ok(!JSON.stringify(x).includes('Error: private'));
});
test('reject inconsistent totals',async()=>{
 assert.equal((await call({data:{...sample,jobs:{...sample.jobs,finished:5}}})).code,503)
});
test('existing panel consumes minimal dated summary and clears on outage',async()=>{
 let Panel,fail=false;
 const fetch=async()=>{const x=await call({fail});
  assert.equal(x.trace[0],'BEGIN READ ONLY');assert.ok(!JSON.stringify(x.body).includes('private'));
  return {status:x.code,json:async()=>x.body}};
 vm.runInNewContext(readFileSync(new URL('./ia360-radar-panel.js',import.meta.url),'utf8'),
 {HTMLElement:class{},customElements:{get:()=>null,define:(_,p)=>Panel=p},fetch,AbortController,setTimeout,clearTimeout});
 const panel=Object.create(Panel.prototype);panel.render=()=>{};
 const a=await panel.refreshRadar();assert.notEqual(a.receiptId,a.resultId);
 assert.equal(panel._snapshot.jobs.finished,2);fail=true;assert.equal(await panel.refreshRadar(),null);
 assert.equal(panel._snapshot,null);fail=false;assert.notEqual((await panel.refreshRadar()).receiptId,a.receiptId);
});
