// Browser integration in a private local fixture. Does not open Vercel, use real
// credentials, alter UI files, or rerun the earlier executor / HTTP test suites.
import test from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {once} from 'node:events';
import {mkdtemp,copyFile,readdir,readFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {existsSync} from 'node:fs';
let chromium;try{({chromium}=createRequire(import.meta.url)('playwright'));}catch{}
const executable=process.env.CHROMIUM_PATH||'/usr/lib/chromium/chromium';
const browserUnavailable=!chromium||!existsSync(executable);
const browserTest={skip:browserUnavailable?'Chromium or Playwright executable unavailable; browser not verified':false};
import {createPrivateKairosIngress,KAIROS_LAB_PATH} from './ia360-private-ingress.mjs';
import {KAIROS_CLIENT_SLOT} from './ia360-kairos-client.mjs';

const fakeOwner='Bearer synthetic-browser-owner-fixture';
const moduleSource=await readFile(new URL('./ia360-kairos-client.mjs',import.meta.url));
const sha=x=>createHash('sha256').update(x).digest('hex');
async function fixture(t){
 const dir=await mkdtemp(join(tmpdir(),'ia360-kairos-browser-'));
 await copyFile(new URL('./task-journal.mjs',import.meta.url),join(dir,'task-journal.mjs'));
 let handler,requests=0,submissions=0;
 const seen=[];
 const server=createServer((req,res)=>{
  if(req.url===KAIROS_LAB_PATH){
   requests++;
   // Observe the bytes yielded to the existing raw stream reader, without
   // consuming them separately or changing the order handled by the server.
   const original=req.iterator.bind(req);
   req.iterator=async function*(options){
    const chunks=[];
    for await(const chunk of original(options)){chunks.push(chunk);yield chunk;}
    try{const body=JSON.parse(Buffer.concat(chunks).toString());seen.push(body);if(body.operation==='submit')submissions++;}catch{}
   };
   return void handler(req,res);
  }
  res.setHeader('Cache-Control','no-store');
  if(req.url==='/client.mjs'){res.setHeader('Content-Type','application/javascript');return res.end(moduleSource);}
  if(req.url==='/'){
   res.setHeader('Content-Type','text/html; charset=utf-8');
   return res.end('<!doctype html><html lang="es"><title>Fixture IA360 Kairós</title><body><script type="module">import {createKairosLabClient,KAIROS_CLIENT_SLOT} from "/client.mjs";window.createKairosLabClient=createKairosLabClient;window.slot=KAIROS_CLIENT_SLOT;window.kairos=createKairosLabClient({storage:localStorage,locks:navigator.locks,request:(path,options)=>fetch(path,{...options,headers:{...options.headers,Authorization:"'+fakeOwner+'"}})});</script></body></html>');
  }
  res.statusCode=404;res.end();
 });
 server.listen(0,'127.0.0.1');await once(server,'listening');
 const origin='http://127.0.0.1:'+server.address().port;
 handler=createPrivateKairosIngress({verifyOwnerSession:async x=>x===fakeOwner?{authenticated:true,owner:true,scope:'kairos.lab.diagnostic'}:{authenticated:false},allowedOrigin:origin,labDir:dir,kairosKey:Buffer.alloc(32,0x35)});
 let browser;
 t.after(async()=>{if(browser)await browser.close();await new Promise(resolve=>server.close(resolve));await rm(dir,{recursive:true,force:true});});
 browser=await chromium.launch({executablePath:executable,headless:true,args:['--no-sandbox']});
 const context=await browser.newContext();
 async function openPage(){
  const p=await context.newPage();await p.goto(origin);await p.waitForFunction(()=>Boolean(window.kairos));return p;
 }
 return {dir,browser,context,origin,openPage,counts:()=>({requests,submissions,seen:[...seen]})};
}
async function receiptArtifact(dir){
 const name=(await readdir(dir)).find(n=>n.startsWith('result-'));
 return JSON.parse(await readFile(join(dir,name),'utf8'));
}
test('real Chromium: two IA360 tabs reserve one order, reload and correlate read-only receipt',browserTest,async t=>{
 const f=await fixture(t),a=await f.openPage(),b=await f.openPage();
 const results=await Promise.all([a.evaluate(()=>window.kairos.submit()),b.evaluate(()=>window.kairos.submit())]);
 const verified=results.find(r=>r.ok),denied=results.find(r=>!r.ok);
 assert.ok(verified,JSON.stringify(results));assert.equal(verified.code,'verified_lab');
 assert.equal(denied.code,'already_reserved_recover_only');
 assert.equal(denied.requestId,verified.receipt.requestId);
 assert.equal(f.counts().requests,1);
 const cached=await b.evaluate(()=>window.kairos.inspect());
 assert.equal(cached.status,'cached');assert.equal(cached.cloudVerified,false);
 assert.equal(cached.recoveryOnly,true);
 const persisted=await a.evaluate(()=>localStorage.getItem(window.slot));
 assert.equal(persisted.includes(fakeOwner),false);
 const parsed=JSON.parse(persisted);
 assert.equal(parsed.requestId,verified.receipt.requestId);
 await a.reload();await a.waitForFunction(()=>Boolean(window.kairos));
 const reopened=await a.evaluate(()=>window.kairos.recover());
 assert.equal(reopened.ok,true,JSON.stringify(reopened));assert.equal(reopened.receipt.executed,false);assert.equal(reopened.receipt.reopened,true);
 for(const k of ['requestId','receiptId','executionId','sha256','submittedAt'])assert.equal(reopened.receipt[k],verified.receipt[k],k);
 const actual=await receiptArtifact(f.dir);
 assert.equal(actual.taskId,'kauth-'+reopened.receipt.requestId);
 assert.equal(actual.resultId,reopened.receipt.executionId);
 assert.equal(sha(JSON.stringify(actual)),reopened.receipt.sha256);
 const {fingerprint,...payload}=actual;assert.equal(sha(JSON.stringify(payload)),fingerprint);
 assert.equal(f.counts().requests,2);
 assert.equal(f.counts().submissions,1);
 assert.deepEqual(f.counts().seen.map(x=>x.operation),['submit','recover']);
 console.log('BROWSER LAB EVIDENCE '+JSON.stringify({browser:f.browser.version(),tabs:2,actualHttpRequests:f.counts().requests,actualSubmits:f.counts().submissions,secondClickRejected:denied.code,reloadVerified:true,receipt:reopened.receipt,actualReceipt:actual,cloudVerified:false}));
});
test('browser client failure gates: storage denial, lock denial, corrupt slot, and wrong receipt keep zero external calls or no retry',browserTest,async t=>{
 const f=await fixture(t),page=await f.openPage();
 const result=await page.evaluate(async()=>{
  const results=[];let calls=0;
  const request=async()=>{calls++;return {status:200,json:async()=>({ok:true,code:'verified_lab',receipt:{requestId:'wrong-id'},labOnly:true,cloudVerified:false,dispatchAuthorized:false})};};
  const badStorage={getItem:()=>null,setItem:()=>{throw Error('quota');}};
  const init={storage:localStorage,locks:navigator.locks,request};
  const noStorage=window.createKairosLabClient({...init,storage:badStorage});
  results.push(await noStorage.submit());const afterStorage=calls;
  const noLock=window.createKairosLabClient({...init,locks:null});
  results.push(await noLock.submit());const afterLock=calls;
  localStorage.setItem(window.slot,'{bad');
  const corrupt=window.createKairosLabClient(init);
  results.push(await corrupt.submit());const afterCorrupt=calls;
  const corruptUnchanged=localStorage.getItem(window.slot)==='{bad';
  localStorage.removeItem(window.slot); // fixture only, no real order in this test
  const mismatch=window.createKairosLabClient(init);
  results.push(await mismatch.submit());
  const held=await mismatch.inspect();const afterMismatch=calls;
  results.push(await mismatch.submit());const afterSecond=calls;
  return {codes:results.map(x=>x.code),afterStorage,afterLock,afterCorrupt,corruptUnchanged,afterMismatch,afterSecond,held};
 });
 assert.deepEqual(result.codes,['reservation_not_confirmed_no_submit','trusted_browser_storage_or_lock_unavailable','slot_corrupt_or_unavailable_no_new_order','receipt_mismatch_recover_only','already_reserved_recover_only']);
 assert.equal(result.afterStorage,0);assert.equal(result.afterLock,0);assert.equal(result.afterCorrupt,0);assert.equal(result.corruptUnchanged,true);
 assert.equal(result.afterMismatch,1);assert.equal(result.afterSecond,1);assert.equal(result.held.status,'held');
 assert.equal(f.counts().requests,0);
});
