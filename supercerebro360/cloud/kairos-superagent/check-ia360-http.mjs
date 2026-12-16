import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
const {origin,cookie}=JSON.parse(readFileSync(0,'utf8'));
let session=false, Panel;
const request=(path,opt={})=>fetch(new URL(path,origin),{...opt,headers:{...opt.headers,origin,...(session?{cookie}:{})}});
const src=await (await request('/panel.js')).text();
vm.runInNewContext(src,{HTMLElement:class{},customElements:{get:()=>null,define:(_,p)=>Panel=p},
  fetch:request,AbortController,setTimeout,clearTimeout});
const panel=Object.create(Panel.prototype);
panel.render=()=>{};
const post=async(path,body)=>{
 const r=await request(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 return [r.status,await r.json()];
};
assert.equal(await panel.refreshRadar(),null);
session=true;
const r=await panel.refreshRadar();
assert.ok(r && r.receiptId!==r.resultId);
assert.equal(panel._snapshot.jobs.finished,2);
assert.notEqual((await post('/v1/chat',{text:'ensayo',external:true}))[0],200);
const [code,chat]=await post('/v1/chat',{text:'ensayo'});
assert.equal(code,200);
assert.equal(chat.text,'ensayo local');
const requestId='lab_'+chat.task_id;
const diagnostic=async operation=>{
 const [status,x]=await post('/api/kairos-lab',{operation,requestId});
 assert.equal(status,200,JSON.stringify(x));
 assert.equal(x.receipt.requestId,requestId);
 return x.receipt;
};
const a=await diagnostic('submit'),b=await diagnostic('recover');
assert.ok(a.executed && b.reopened && !b.executed);
for(const key of ['receiptId','executionId','sha256'])assert.equal(a[key],b[key]);
session=false;
assert.equal((await post('/v1/chat',{text:'ensayo'}))[0],401);
assert.equal(await panel.refreshRadar(),null);
assert.equal(panel._snapshot,null);
console.log('PASS IA360 HTTP, synthetic Radar and Qwen, diagnostic, recovery, expiry',b.executionId);
