// New identity-continuity cases only. No old Chromium or executor suites repeated.
// Actual loopback ingress in the first case; other cases are synthetic session fixtures.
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
import {KAIROS_CLIENT_SLOT} from './ia360-kairos-client.mjs';
import {createSessionBoundKairosLabClient,KAIROS_BOUND_SCHEMA} from './ia360-kairos-session-bound.mjs';

const A='synthetic-owner-a',B='synthetic-owner-b';
const scope='kairos.lab.diagnostic';
const valid=(subject=A,epoch='epoch-a1')=>({status:200,authenticated:true,owner:true,scope,subject,epoch});
const sha=x=>createHash('sha256').update(x).digest('hex');
function sharedLocks(){
 let tail=Promise.resolve();
 return {request(name,options,fn){
  assert.equal(name,KAIROS_CLIENT_SLOT);assert.equal(options.mode,'exclusive');
  const result=tail.then(fn);tail=result.catch(()=>{});return result;
 }};
}
function fileStorage(path){
 return {getItem(name){assert.equal(name,KAIROS_CLIENT_SLOT);return existsSync(path)?readFileSync(path,'utf8'):null;},
  setItem(name,value){assert.equal(name,KAIROS_CLIENT_SLOT);writeFileSync(path,value,{mode:0o600});}};
}
function noLeak(r){
 assert.equal(r.ok,false);assert.equal(r.requestId,null);
 assert.equal(Object.hasOwn(r,'receipt'),false);assert.equal(Object.hasOwn(r,'cachedReceipt'),false);
 assert.equal(Object.hasOwn(r,'ownerBinding'),false);
 assert.equal(r.recoveryOnly,true);assert.equal(r.dispatchAuthorized,false);
}
function fakeReceipt(requestId,operation){
 return {requestId,receiptId:'rec_'+'1'.repeat(48),executionId:'kr-'+'2'.repeat(32),
  sha256:'3'.repeat(64),submittedAt:'2026-12-16T13:00:00.000Z',confirmedAt:'2026-12-16T13:00:01.000Z',
  executed:operation==='submit',reopened:operation==='recover'};
}
function fakeProof(receipt){return {ok:true,code:'verified_lab',receipt,labOnly:true,cloudVerified:false,dispatchAuthorized:false};}
async function localFixture(t){
 const root=await mkdtemp(join(tmpdir(),'kauth-session-client-'));
 t.after(()=>rm(root,{recursive:true,force:true}));
 return {root,path:join(root,'browser-slot.json'),storage:fileStorage(join(root,'browser-slot.json')),locks:sharedLocks()};
}
test('actual HTTP: pending accepted order, expired 401, service 503, owner switch denied, original owner recovers same receipt',async t=>{
 const root=await mkdtemp(join(tmpdir(),'kauth-session-http-')),labDir=join(root,'executor'),path=join(root,'slot.json');
 await mkdir(labDir);
 await copyFile(new URL('./task-journal.mjs',import.meta.url),join(labDir,'task-journal.mjs'));
 const storage=fileStorage(path),locks=sharedLocks(),calls=[],httpStatuses=[],parsedStatuses=[];
 let session=valid(),verifierState='ok',loseSessionAfterFirstResponse=true,acceptedReceipt=null,handler;
 const server=createServer((req,res)=>void handler(req,res));
 server.listen(0,'127.0.0.1');await once(server,'listening');
 t.after(async()=>{await new Promise(resolve=>server.close(resolve));await rm(root,{recursive:true,force:true});});
 const origin='http://127.0.0.1:'+server.address().port;
 handler=createPrivateKairosIngress({verifyOwnerSession:async auth=>{
  if(verifierState==='down')throw Error('synthetic verifier down');
  if(verifierState==='expired')return {authenticated:false};
  return auth==='Bearer synthetic-owner-a-fixture'||auth==='Bearer synthetic-owner-b-fixture'?{authenticated:true,owner:true,scope}:{authenticated:false};
 },allowedOrigin:origin,labDir,kairosKey:Buffer.alloc(32,0x35)});
 // This fixture binds the actual session snapshot used for the request, not
 // caller-supplied identity headers. Existing ingress is unchanged.
 const request=async(input,options,expected)=>{
  assert.equal(input,KAIROS_LAB_PATH);
  const used={...session};
  if(used.status!==200||used.subject!==expected.subject||used.epoch!==expected.epoch)throw Error('fixture session changed at dispatch');
  const body=JSON.parse(options.body);
  const held=JSON.parse(readFileSync(path,'utf8'));
  assert.equal(held.ownerBinding,used.subject);
  assert.equal(JSON.parse(held.slot).requestId,body.requestId);
  calls.push({subject:used.subject,epoch:used.epoch,...body});
  const response=await fetch(origin+input,{...options,headers:{...options.headers,Origin:origin,Authorization:'Bearer '+used.subject+'-fixture'}});
  httpStatuses.push(response.status);
  return {subject:used.subject,epoch:used.epoch,response:{status:response.status,redirected:response.redirected,json:async()=>{
   parsedStatuses.push(response.status);
   const data=await response.json();
   if(loseSessionAfterFirstResponse&&body.operation==='submit'&&data.ok){
    acceptedReceipt=data.receipt;
    loseSessionAfterFirstResponse=false;
    session={status:401}; // Real synthetic receipt exists; client must not disclose it after logout.
   }
   return data;
  }}};
 };
 const create=()=>createSessionBoundKairosLabClient({storage,locks,readSession:async()=>({...session}),request});
 const dropped=await create().submit();
 noLeak(dropped);assert.equal(dropped.status,401);assert.equal(dropped.code,'session_expired_or_unverified');
 assert.ok(acceptedReceipt,'actual ingress accepted one diagnostic');
 const before=readFileSync(path,'utf8'),held=JSON.parse(before),slot=JSON.parse(held.slot);
 assert.equal(held.schema,KAIROS_BOUND_SCHEMA);assert.equal(held.ownerBinding,A);
 assert.equal(slot.status,'held');assert.equal(slot.receipt,null);
 assert.equal(slot.requestId,acceptedReceipt.requestId);
 assert.equal((await create().inspect()).status,401);

 // B is an otherwise valid owner-scoped fixture session, not simply anonymous.
 session=valid(B,'epoch-b1');
 for(const operation of ['inspect','recover','submit']){
  const denied=await create()[operation]();
  noLeak(denied);assert.equal(denied.code,'order_belongs_to_another_owner');
  assert.equal(readFileSync(path,'utf8'),before);
 }
 assert.equal(calls.length,1,'other owner must not reach ingress');
 session=valid(A,'epoch-a2'); // same owner returns with a different session.
 verifierState='expired';
 const e401=await create().recover();
 noLeak(e401);assert.equal(e401.code,'http_session_expired_or_unverified');assert.equal(e401.status,401);assert.equal(e401.httpStatus,401);
 assert.equal(readFileSync(path,'utf8'),before);
 verifierState='down';
 const e503=await create().recover();
 noLeak(e503);assert.equal(e503.code,'http_service_unavailable_recover_only');assert.equal(e503.status,503);assert.equal(e503.httpStatus,503);
 assert.equal(readFileSync(path,'utf8'),before);
 assert.equal((await create().submit()).code,'already_reserved_recover_only');
 verifierState='ok';
 const recovered=await create().recover();
 assert.equal(recovered.ok,true,JSON.stringify(recovered));assert.equal(recovered.receipt.executed,false);
 for(const k of ['requestId','receiptId','executionId','sha256','submittedAt'])assert.equal(recovered.receipt[k],acceptedReceipt[k],k);
 const cachedFile=readFileSync(path,'utf8');
 session=valid(B,'epoch-b2');
 for(const operation of ['inspect','recover','submit']){
  const denied=await create()[operation]();noLeak(denied);
  assert.equal(denied.code,'order_belongs_to_another_owner');
 }
 assert.equal(readFileSync(path,'utf8'),cachedFile,'B cannot delete or alter A\'s stored receipt');
 session=valid(A,'epoch-a3');
 const cached=await create().inspect();
 assert.equal(cached.ok,true);assert.equal(cached.cachedReceipt.receiptId,acceptedReceipt.receiptId);
 assert.equal((await create().submit()).code,'already_reserved_recover_only');
 assert.deepEqual(calls.map(c=>c.operation),['submit','recover','recover','recover']);
 assert.ok(calls.every(c=>c.subject===A&&c.requestId===slot.requestId));
 assert.deepEqual(httpStatuses,[200,401,503,200]);
 assert.deepEqual(parsedStatuses,[200,200]); // No body parsing on 401/503.
 const actual=JSON.parse(await readFile(join(labDir,(await readdir(labDir)).find(n=>n.startsWith('result-'))),'utf8'));
 assert.equal(actual.resultId,recovered.receipt.executionId);
 assert.equal(sha(JSON.stringify(actual)),recovered.receipt.sha256);
 const {fingerprint,...payload}=actual;assert.equal(sha(JSON.stringify(payload)),fingerprint);
 assert.equal((await readdir(labDir)).filter(n=>n.startsWith('result-')).length,1);
 assert.equal(cachedFile.includes('Bearer'),false);
 assert.equal(cachedFile.includes('epoch-a'),false);
 console.log('SESSION LAB EVIDENCE '+JSON.stringify({httpStatuses,parsedStatuses,actualSubmits:1,actualRecovers:3,
  ownerSwitchBlockedBeforeNetwork:true,slotPreserved:true,lateResponseHidden:true,
  recovered:recovered.receipt,actualReceipt:actual,cloudVerified:false}));
});

test('new epoch during a pending response cannot expose or replace a receipt',async t=>{
 const f=await localFixture(t);
 let session=valid(),calls=[],first=true;
 const request=async(path,options,expected)=>{
  const body=JSON.parse(options.body);calls.push(body);
  const used={...session};assert.equal(used.epoch,expected.epoch);
  return {subject:used.subject,epoch:used.epoch,response:{status:200,json:async()=>{
   if(first){first=false;session=valid(A,'epoch-a2');}
   return fakeProof(fakeReceipt(body.requestId,body.operation));
  }}};
 };
 const c=createSessionBoundKairosLabClient({...f,readSession:async()=>session,request});
 const r=await c.submit();noLeak(r);assert.equal(r.code,'session_changed_no_receipt');
 const held=JSON.parse(JSON.parse(readFileSync(f.path,'utf8')).slot);
 assert.equal(held.status,'held');assert.equal(held.receipt,null);
 assert.equal((await c.submit()).code,'already_reserved_recover_only');
 const recovered=await c.recover();assert.equal(recovered.ok,true);assert.equal(recovered.receipt.requestId,held.requestId);
 assert.deepEqual(calls.map(x=>x.operation),['submit','recover']);
});

test('wrong actual transport identity: block before parsing 200 receipt, hold order without resend',async t=>{
 const f=await localFixture(t);let sends=0,parsed=0;
 const c=createSessionBoundKairosLabClient({...f,readSession:async()=>valid(),request:async(path,opts)=>{
  sends++;return {subject:B,epoch:'epoch-b1',response:{status:200,json:async()=>{parsed++;return fakeProof(fakeReceipt(JSON.parse(opts.body).requestId,'submit'));}}};
 }});
 const mismatch=await c.submit();noLeak(mismatch);assert.equal(mismatch.code,'transport_session_binding_unverified');
 assert.equal(parsed,0);assert.equal(sends,1);
 const raw=readFileSync(f.path,'utf8');assert.equal(JSON.parse(JSON.parse(raw).slot).receipt,null);
 assert.equal((await c.submit()).code,'already_reserved_recover_only');assert.equal(sends,1);assert.equal(readFileSync(f.path,'utf8'),raw);
});

test('unbound legacy pending or cached slot must not be claimed, deleted or re-sent',async t=>{
 const f=await localFixture(t);let sends=0;
 const c=createSessionBoundKairosLabClient({...f,readSession:async()=>valid(),request:async()=>{sends++;throw Error('must not send');}});
 for(const state of [{status:'held',receipt:null},{status:'cached',receipt:fakeReceipt('legacy-order','submit')}]){
  const raw=JSON.stringify({schema:'sjm.ia360.kairos-client.v1',requestId:'legacy-order',...state});
  writeFileSync(f.path,raw);
  for(const operation of ['inspect','submit','recover']){
   const denied=await c[operation]();noLeak(denied);assert.equal(denied.code,'legacy_slot_unbound_no_new_order');
   assert.equal(readFileSync(f.path,'utf8'),raw);
  }
 }
 assert.equal(sends,0);
});

test('session precheck 401 versus 503, scope and missing subject fail closed before slot access',async()=>{
 let reads=0,writes=0,sends=0,session={status:401};
 const c=createSessionBoundKairosLabClient({storage:{getItem(){reads++;return null;},setItem(){writes++;}},locks:sharedLocks(),
  readSession:async()=>session,request:async()=>{sends++;throw Error('must not send');}});
 for(const [value,status,code] of [
  [{status:401},401,'session_expired_or_unverified'],
  [{status:503},503,'session_verifier_unavailable'],
  [{...valid(),scope:'chat.read'},403,'owner_scope_denied'],
  [{...valid(),subject:undefined},503,'session_verifier_unavailable']
 ]){
  session=value;
  for(const op of ['inspect','recover','submit']){
   const r=await c[op]();noLeak(r);assert.equal(r.status,status);assert.equal(r.code,code);assert.equal(r.httpStatus,null);
  }
 }
 assert.deepEqual({reads,writes,sends},{reads:0,writes:0,sends:0});
});

test('verifier exception or deadline is service-unavailable, not 401 or a new order',async()=>{
 let reads=0,sends=0,mode='throws';
 const c=createSessionBoundKairosLabClient({storage:{getItem(){reads++;return null;},setItem(){throw Error('must not write');}},locks:sharedLocks(),
  readSession:async()=>{if(mode==='throws')throw Error('synthetic outage');return new Promise(()=>{});},
  request:async()=>{sends++;throw Error('must not send');},sessionTimeoutMs:100});
 for(const m of ['throws','timeout']){
  mode=m;const r=await c.submit();noLeak(r);assert.equal(r.status,503);assert.equal(r.code,'session_verifier_unavailable');
 }
 assert.equal(reads,0);assert.equal(sends,0);
});

test('session switch between reservation and initial dispatch holds the old owner slot and prevents HTTP',async t=>{
 const f=await localFixture(t);let checks=0,sends=0,session=valid();
 const c=createSessionBoundKairosLabClient({...f,readSession:async()=>{
  checks++;if(checks===2)session=valid(B,'epoch-b1');
  return session;
 },request:async()=>{sends++;throw Error('must not send');}});
 const switched=await c.submit();noLeak(switched);assert.equal(switched.code,'session_changed_no_receipt');
 assert.equal(sends,0);
 const raw=readFileSync(f.path,'utf8'),held=JSON.parse(raw);
 assert.equal(held.ownerBinding,A);assert.equal(JSON.parse(held.slot).status,'held');
 assert.equal((await c.recover()).code,'order_belongs_to_another_owner');assert.equal(sends,0);
 session=valid(A,'epoch-a2');
 assert.equal((await c.submit()).code,'already_reserved_recover_only');
 assert.equal(sends,0);assert.equal(readFileSync(f.path,'utf8'),raw);
});

test('actual transport 401 remains distinct when the post-request session check itself returns 503',async t=>{
 const f=await localFixture(t);let session=valid(),parsed=0;
 const c=createSessionBoundKairosLabClient({...f,readSession:async()=>session,request:async()=>{
  session={status:503};
  return {subject:A,epoch:'epoch-a1',response:{status:401,json:async()=>{parsed++;throw Error('must not parse denial');}}};
 }});
 const failed=await c.submit();noLeak(failed);
 assert.equal(failed.status,503);assert.equal(failed.httpStatus,401);
 assert.equal(failed.code,'session_verifier_unavailable');assert.equal(parsed,0);
 const held=JSON.parse(JSON.parse(readFileSync(f.path,'utf8')).slot);
 assert.equal(held.status,'held');assert.equal(held.receipt,null);
});

test('session lifecycle invalidates an already displayed receipt and late in-flight view, without deleting storage',async t=>{
 const f=await localFixture(t);let displayed=null,session=valid(),invalidateDuringRecovery=false,calls=[];
 const c=createSessionBoundKairosLabClient({...f,readSession:async()=>session,onSessionInvalidated:()=>{displayed=null;},
  request:async(path,opts,expected)=>{
   const body=JSON.parse(opts.body);calls.push(body.operation);
   return {subject:expected.subject,epoch:expected.epoch,response:{status:200,json:async()=>{
    if(invalidateDuringRecovery&&body.operation==='recover'){assert.equal(c.invalidateSession().code,'view_invalidated');}
    return fakeProof(fakeReceipt(body.requestId,body.operation));
   }}};
  }});
 const first=await c.submit();assert.equal(first.ok,true);assert.equal(c.isViewCurrent(first.viewGeneration),true);displayed=first.receipt;
 const before=readFileSync(f.path,'utf8');
 assert.equal(c.invalidateSession().code,'view_invalidated');assert.equal(displayed,null);
 assert.equal(c.isViewCurrent(first.viewGeneration),false);
 assert.equal(readFileSync(f.path,'utf8'),before);assert.deepEqual(calls,['submit']);
 session=valid(B,'epoch-b2');noLeak(await c.inspect());
 session=valid(A,'epoch-a2');invalidateDuringRecovery=true;
 const late=await c.recover();noLeak(late);assert.equal(late.code,'session_changed_no_receipt');
 assert.equal(displayed,null);assert.equal(readFileSync(f.path,'utf8'),before);
 assert.deepEqual(calls,['submit','recover']);
});
