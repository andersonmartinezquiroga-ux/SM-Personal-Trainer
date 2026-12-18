import test from 'node:test';
import assert from 'node:assert/strict';
import {createReceiptViewer} from './receipt-viewer.mjs';
const res=(status,data)=>new Response(JSON.stringify(data),{status});
test('GET-only receipt: accepted then complete',async()=>{
 const calls=[];let n=0;
 const v=createReceiptViewer({fetcher:async(url,opts)=>{calls.push(opts);return ++n===1?res(200,{id:'abc123',state:'accepted'}):res(200,{id:'abc123',state:'complete',receipt:'proof123',result:4})}});
 assert.equal((await v.refresh()).state,'accepted');
 assert.equal((await v.refresh()).receipt,'proof123');
 assert.equal(calls.length,2);assert.ok(calls.every(c=>c.method==='GET'&&c.credentials==='include'));
});
test('401 clears prior receipt to avoid exposing another session',async()=>{
 let n=0;const v=createReceiptViewer({fetcher:async()=>++n===1?res(200,{id:'abc',state:'complete',receipt:'private'}):res(401,{})});
 await v.refresh();assert.equal((await v.refresh()).kind,'auth');assert.equal(v.active,null);
});
test('503 does not delete receipt or resubmit',async()=>{
 let n=0;const v=createReceiptViewer({fetcher:async()=>++n===1?res(200,{id:'abc',state:'complete',receipt:'proof'}):res(503,{})});
 await v.refresh();assert.equal((await v.refresh()).kind,'unavailable');assert.equal(v.active.receipt,'proof');
});
test('rejects invalid receipts',async()=>{
 const v=createReceiptViewer({fetcher:async()=>res(200,{id:'abc',state:'complete'})});
 assert.equal((await v.refresh()).kind,'invalid');assert.equal(v.active,null);
});

test('late response cannot restore receipt after session reset',async()=>{
 let finish;const v=createReceiptViewer({fetcher:()=>new Promise(resolve=>{finish=resolve})});
 const pending=v.refresh();v.reset();finish(res(200,{id:'old',state:'complete',receipt:'private'}));
 assert.equal((await pending).kind,'stale');assert.equal(v.active,null);
});
