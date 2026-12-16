// Client integration fallback: actual HTTP and files, browser Web Locks semantics
// represented by an injected origin-wide serialization fixture. No native browser claim.
import test from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {once} from 'node:events';
import {mkdtemp,mkdir,copyFile,readdir,readFile,rm} from 'node:fs/promises';
import {existsSync,readFileSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {createPrivateKairosIngress,KAIROS_LAB_PATH} from './ia360-private-ingress.mjs';
import {createKairosLabClient,KAIROS_CLIENT_SLOT} from './ia360-kairos-client.mjs';

const owner='Bearer synthetic-node-owner-fixture';
const sha=x=>createHash('sha256').update(x).digest('hex');
function sharedLocks(){
 let tail=Promise.resolve();
 return {request(name,options,fn){
  assert.equal(name,KAIROS_CLIENT_SLOT);assert.equal(options.mode,'exclusive');
  const result=tail.then(fn);tail=result.catch(()=>{});return result;
 }};
}
function fileStorage(path){
 return {
  getItem(key){assert.equal(key,KAIROS_CLIENT_SLOT);return existsSync(path)?readFileSync(path,'utf8'):null;},
  setItem(key,value){assert.equal(key,KAIROS_CLIENT_SLOT);writeFileSync(path,value,{mode:0o600});}
 };
}
async function fixture(t){
 const root=await mkdtemp(join(tmpdir(),'ia360-kairos-client-'));
 const labDir=join(root,'executor');
 await mkdir(labDir);
 await copyFile(new URL('./task-journal.mjs',import.meta.url),join(labDir,'task-journal.mjs'));
 const path=join(root,'client-slot.json'),locks=sharedLocks();
 let handler;const calls=[];
 const server=createServer((req,res)=>void handler(req,res));
 server.listen(0,'127.0.0.1');await once(server,'listening');
 t.after(async()=>{await new Promise(resolve=>server.close(resolve));await rm(root,{recursive:true,force:true});});
 const origin='http://127.0.0.1:'+server.address().port;
 handler=createPrivateKairosIngress({verifyOwnerSession:async a=>a===owner?{authenticated:true,owner:true,scope:'kairos.lab.diagnostic'}:{authenticated:false},allowedOrigin:origin,labDir,kairosKey:Buffer.alloc(32,0x35)});
 const request=async (input,options)=>{
  assert.equal(input,KAIROS_LAB_PATH);
  assert.equal(options.redirect,'error');assert.equal(options.cache,'no-store');
  const body=JSON.parse(options.body),persisted=JSON.parse(readFileSync(path,'utf8'));
  assert.equal(persisted.requestId,body.requestId,'order identity must be persisted before transport');
  calls.push(body);
  return fetch(origin+input,{...options,headers:{...options.headers,Origin:origin,Authorization:owner}});
 };
 const create=()=>createKairosLabClient({storage:fileStorage(path),locks,request});
 return {create,path,labDir,calls};
}
test('one HTTP submit under concurrent clients, new client reads same persisted ID and receipt',async t=>{
 const f=await fixture(t),a=f.create(),b=f.create();
 const results=await Promise.all([a.submit(),b.submit()]);
 const ok=results.find(x=>x.ok),blocked=results.find(x=>!x.ok);
 assert.ok(ok,JSON.stringify(results));assert.equal(blocked.code,'already_reserved_recover_only');
 assert.equal(blocked.requestId,ok.receipt.requestId);
 assert.deepEqual(f.calls.map(x=>x.operation),['submit']);
 // New instance reads the same actual file; no dependency on in-memory client state.
 const fresh=f.create();
 const cached=await fresh.inspect();
 assert.equal(cached.status,'cached');assert.equal(cached.cloudVerified,false);assert.equal(cached.recoveryOnly,true);
 const recovered=await fresh.recover();
 assert.equal(recovered.ok,true,JSON.stringify(recovered));assert.equal(recovered.receipt.executed,false);
 for(const k of ['requestId','receiptId','executionId','sha256','submittedAt'])assert.equal(recovered.receipt[k],ok.receipt[k],k);
 assert.deepEqual(f.calls.map(x=>x.operation),['submit','recover']);
 assert.equal(new Set(f.calls.map(x=>x.requestId)).size,1);
 assert.equal((await fresh.submit()).code,'already_reserved_recover_only');
 assert.equal(f.calls.length,2);
 const actual=JSON.parse(await readFile(join(f.labDir,(await readdir(f.labDir)).find(n=>n.startsWith('result-'))),'utf8'));
 assert.equal(actual.taskId,'kauth-'+recovered.receipt.requestId);assert.equal(actual.resultId,recovered.receipt.executionId);
 assert.equal(sha(JSON.stringify(actual)),recovered.receipt.sha256);
 const {fingerprint,...payload}=actual;assert.equal(sha(JSON.stringify(payload)),fingerprint);
 assert.equal(readFileSync(f.path,'utf8').includes(owner),false);
 console.log('CLIENT LAB EVIDENCE '+JSON.stringify({transport:'real_loopback_http',storage:'file_fixture',locks:'serialized_fixture_not_browser',submittedRequests:1,recoveryRequests:1,secondSubmitBlocked:true,receipt:recovered.receipt,actualReceipt:actual,cloudVerified:false}));
});
test('storage write failure, absent lock, corrupt slot and wrong receipt deny or hold without second submit',async t=>{
 const root=await mkdtemp(join(tmpdir(),'ia360-client-denials-'));
 t.after(()=>rm(root,{recursive:true,force:true}));
 const path=join(root,'slot.json'),storage=fileStorage(path),locks=sharedLocks();
 let calls=0;
 const request=async()=>{calls++;return {status:200,redirected:false,json:async()=>({ok:true,code:'verified_lab',receipt:{requestId:'another-id'},labOnly:true,cloudVerified:false,dispatchAuthorized:false})};};
 const init={storage,locks,request};
 const missing=createKairosLabClient({...init,locks:null});
 assert.equal((await missing.submit()).code,'trusted_browser_storage_or_lock_unavailable');
 const failure=createKairosLabClient({...init,storage:{getItem:()=>null,setItem:()=>{throw Error('quota');}}});
 assert.equal((await failure.submit()).code,'reservation_not_confirmed_no_submit');
 assert.equal(calls,0);
 writeFileSync(path,'{bad');
 const corrupt=createKairosLabClient(init);
 assert.equal((await corrupt.submit()).code,'slot_corrupt_or_unavailable_no_new_order');
 assert.equal(readFileSync(path,'utf8'),'{bad');assert.equal(calls,0);
 await rm(path); // fixture only; no real admitted order
 const mismatch=createKairosLabClient(init);
 const result=await mismatch.submit();
 assert.equal(result.code,'receipt_mismatch_recover_only');assert.equal(calls,1);
 const held=await mismatch.inspect();assert.equal(held.status,'held');assert.equal(held.requestId,result.requestId);
 assert.equal((await mismatch.submit()).code,'already_reserved_recover_only');assert.equal(calls,1);
});
test('receipt substitution on later recovery cannot overwrite cached same-order evidence',async t=>{
 const root=await mkdtemp(join(tmpdir(),'ia360-client-correlation-'));
 t.after(()=>rm(root,{recursive:true,force:true}));
 const storage=fileStorage(join(root,'slot.json')),locks=sharedLocks();
 const request=async(input,opts)=>{
  const {operation,requestId}=JSON.parse(opts.body),first=operation==='submit';
  const receipt={requestId,receiptId:'rec_'+'1'.repeat(48),executionId:'kr-'+'2'.repeat(32),
   sha256:(first?'3':'4').repeat(64),submittedAt:'2026-12-16T13:00:00.000Z',confirmedAt:'2026-12-16T13:00:01.000Z',executed:first,reopened:!first};
  return {status:200,json:async()=>({ok:true,code:'verified_lab',receipt,labOnly:true,dispatchAuthorized:false,cloudVerified:false})};
 };
 const c=createKairosLabClient({storage,locks,request});
 assert.equal((await c.submit()).ok,true);
 const before=storage.getItem(KAIROS_CLIENT_SLOT);
 assert.equal((await c.recover()).code,'receipt_mismatch_recover_only');
 assert.equal(storage.getItem(KAIROS_CLIENT_SLOT),before);
});
test('client deadline releases waiting lock but holds ID, and never retries an uncertain submit',async t=>{
 const root=await mkdtemp(join(tmpdir(),'ia360-client-timeout-'));
 t.after(()=>rm(root,{recursive:true,force:true}));
 const storage=fileStorage(join(root,'slot.json')),locks=sharedLocks(),calls=[];
 const request=async(input,opts)=>{
  const body=JSON.parse(opts.body);calls.push(body);
  if(body.operation==='submit')return new Promise(()=>{}); // deliberately ignores AbortSignal
  const receipt={requestId:body.requestId,receiptId:'rec_'+'1'.repeat(48),executionId:'kr-'+'2'.repeat(32),
   sha256:'3'.repeat(64),submittedAt:'2026-12-16T13:00:00.000Z',confirmedAt:'2026-12-16T13:00:01.000Z',executed:false,reopened:true};
  return {status:200,json:async()=>({ok:true,code:'verified_lab',receipt,labOnly:true,dispatchAuthorized:false,cloudVerified:false})};
 };
 const c=createKairosLabClient({storage,locks,request,timeoutMs:100});
 const timed=await c.submit();assert.equal(timed.code,'transport_unconfirmed_recover_only');
 assert.equal((await c.submit()).code,'already_reserved_recover_only');
 const recovered=await c.recover();assert.equal(recovered.ok,true);assert.equal(recovered.receipt.requestId,timed.requestId);
 assert.deepEqual(calls.map(x=>x.operation),['submit','recover']);
});
test('non-cooperating storage mutation cannot overwrite another slot on response',async t=>{
 const root=await mkdtemp(join(tmpdir(),'ia360-client-storage-race-'));
 t.after(()=>rm(root,{recursive:true,force:true}));
 const storage=fileStorage(join(root,'slot.json')),locks=sharedLocks();
 const request=async(input,opts)=>{
  const {requestId}=JSON.parse(opts.body);
  storage.setItem(KAIROS_CLIENT_SLOT,'{"nonCooperatingChange":true}');
  const receipt={requestId,receiptId:'rec_'+'1'.repeat(48),executionId:'kr-'+'2'.repeat(32),sha256:'3'.repeat(64),
   submittedAt:'2026-12-16T13:00:00.000Z',confirmedAt:'2026-12-16T13:00:01.000Z',executed:true,reopened:false};
  return {status:200,json:async()=>({ok:true,code:'verified_lab',receipt,labOnly:true,dispatchAuthorized:false,cloudVerified:false})};
 };
 const c=createKairosLabClient({storage,locks,request});
 const result=await c.submit();assert.equal(result.code,'receipt_not_saved_recover_only');
 assert.equal(storage.getItem(KAIROS_CLIENT_SLOT),'{"nonCooperatingChange":true}');
 assert.equal((await c.submit()).code,'slot_corrupt_or_unavailable_no_new_order');
});
