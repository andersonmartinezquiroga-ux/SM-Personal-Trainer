// New HTTP boundary tests only; the six executor/manifest tests at cf12b7b are not repeated.
// Exactly one lab diagnostic is admitted. Loopback HTTP is real; session claims are fixtures.
import test from 'node:test';
import assert from 'node:assert/strict';
import {createServer,request as httpRequest} from 'node:http';
import {once} from 'node:events';
import {createHash,randomUUID} from 'node:crypto';
import {mkdtemp,copyFile,readdir,readFile,stat,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createPrivateKairosIngress,KAIROS_LAB_PATH} from './ia360-private-ingress.mjs';

const OWNER='Bearer synthetic-owner-fixture';
const VIEWER='Bearer synthetic-viewer-fixture';
const DOWN='Bearer synthetic-verifier-down-fixture';
const OTHER_SCOPE='Bearer synthetic-other-scope-fixture';
const SOURCE=new URL('./task-journal.mjs',import.meta.url);
const digest=x=>createHash('sha256').update(x).digest('hex');
const scope='kairos.lab.diagnostic';
const fixtureVerifier=async authorization=>{
 if(authorization===DOWN)throw Error('fixture auth provider unavailable');
 if(authorization===OWNER)return {authenticated:true,owner:true,scope};
 if(authorization===VIEWER)return {authenticated:true,owner:false,scope};
 if(authorization===OTHER_SCOPE)return {authenticated:true,owner:true,scope:'chat.read'};
 return {authenticated:false};
};
async function fixture(t,{dropFirstSuccess=false}={}){
 const dir=await mkdtemp(join(tmpdir(),'ia360-kairos-http-'));
 await copyFile(SOURCE,join(dir,'task-journal.mjs'));
 let handler,droppedReceipt=null,requests=0,lostResponses=0;
 const server=createServer((req,res)=>{
  requests++;
  if(dropFirstSuccess&&lostResponses===0){
   const originalEnd=res.end;
   res.end=function(body,...rest){
    // Simulate a genuine lost response *after* successful execution/verification.
    if(res.statusCode===200&&typeof body==='string'){
     const data=JSON.parse(body);
     if(data.ok&&data.receipt?.executed===true){
      droppedReceipt=data;lostResponses++;res.destroy();return res;
     }
    }
    return originalEnd.call(this,body,...rest);
   };
  }
  void handler(req,res);
 });
 server.listen(0,'127.0.0.1');await once(server,'listening');
 const origin='http://127.0.0.1:'+server.address().port;
 // Fixed, deliberately synthetic bytes; not account credentials, never sent over HTTP.
 handler=createPrivateKairosIngress({verifyOwnerSession:fixtureVerifier,allowedOrigin:origin,labDir:dir,kairosKey:Buffer.alloc(32,0x35)});
 t.after(async()=>{await new Promise(resolve=>server.close(resolve));await rm(dir,{recursive:true,force:true});});
 return {dir,origin,observed:()=>({droppedReceipt,requests,lostResponses})};
}
function call(f,{method='POST',path=KAIROS_LAB_PATH,origin=f.origin,auth=OWNER,contentType='application/json',body,chunked=false}={}){
 const headers={origin};
 if(auth!==null)headers.authorization=auth;
 if(contentType!==null)headers['content-type']=contentType;
 const encoded=typeof body==='string'?body:JSON.stringify(body??{operation:'recover',requestId:'unseen-fixture'});
 if(!chunked)headers['content-length']=Buffer.byteLength(encoded);
 return new Promise((resolve,reject)=>{
  const req=httpRequest(f.origin+path,{method,headers,agent:false},res=>{
   const chunks=[];res.on('data',b=>chunks.push(b));res.on('error',reject);
   res.on('end',()=>{try{resolve({status:res.statusCode,headers:res.headers,body:JSON.parse(Buffer.concat(chunks).toString())});}catch(e){reject(e);}});
  });
  req.on('error',reject);req.setTimeout(5000,()=>req.destroy(Error('loopback timeout')));
  if(chunked){req.write(encoded.slice(0,300));req.end(encoded.slice(300));}
  else req.end(encoded);
 });
}
async function inventory(dir){
 return Promise.all((await readdir(dir)).sort().map(async name=>{
  const path=join(dir,name),s=await stat(path);
  return {name,sha256:digest(await readFile(path)),inode:s.ino,mtimeMs:s.mtimeMs};
 }));
}

test('IA360 private HTTP candidate: one admitted order, lost response, recovery-only correlated receipt',async t=>{
 const f=await fixture(t,{dropFirstSuccess:true}),requestId='ia360_'+randomUUID();
 await assert.rejects(call(f,{body:{operation:'submit',requestId}}),/socket hang up|ECONNRESET/);
 const observed=f.observed();
 assert.equal(observed.lostResponses,1);
 assert.equal(observed.requests,1); // No hidden HTTP retry.
 const first=observed.droppedReceipt;
 assert.equal(first.code,'verified_lab');assert.equal(first.receipt.requestId,requestId);
 assert.equal(first.receipt.executed,true);assert.equal(first.cloudVerified,false);
 const before=await inventory(f.dir);
 const response=await call(f,{body:{operation:'recover',requestId}});
 assert.equal(response.status,200,JSON.stringify(response.body));
 assert.match(response.headers['cache-control'],/private, no-store/);
 assert.equal(response.headers['access-control-allow-origin'],undefined);
 assert.equal(response.body.code,'verified_lab');
 assert.equal(response.body.labOnly,true);
 assert.equal(response.body.cloudVerified,false);
 assert.equal(response.body.dispatchAuthorized,false);
 const receipt=response.body.receipt;
 for(const name of ['requestId','receiptId','executionId','sha256','submittedAt'])assert.equal(receipt[name],first.receipt[name],name);
 assert.equal(receipt.executed,false);assert.equal(receipt.reopened,true);
 const actual=JSON.parse(await readFile(join(f.dir,(await readdir(f.dir)).find(n=>n.startsWith('result-'))),'utf8'));
 assert.equal(actual.resultId,receipt.executionId);
 assert.equal(digest(JSON.stringify(actual)),receipt.sha256);
 const {fingerprint,...payload}=actual;
 assert.equal(digest(JSON.stringify(payload)),fingerprint);
 assert.equal(actual.taskId,'kauth-'+requestId);
 assert.deepEqual(await inventory(f.dir),before);
 assert.equal(f.observed().requests,2);
 // A different ID cannot be credited with this same stored receipt.
 const wrong=await call(f,{body:{operation:'recover',requestId:'wrong_fixture_order'}});
 assert.equal(wrong.status,409);assert.equal(wrong.body.recoveryOnly,true);
 assert.equal(wrong.body.receipt,undefined);
 assert.deepEqual(await inventory(f.dir),before);
 assert.equal(f.observed().requests,3);
 console.log('HTTP LAB EVIDENCE '+JSON.stringify({lostHttpResponse:true,submittedRequests:1,readOnlyRequests:2,httpRecoveryStatus:response.status,receipt,executorFingerprint:fingerprint,actualReceipt:actual,inventoryUnchanged:true,wrongIdRejected:true,cloudVerified:false}));
});

test('HTTP owner verification cannot be replaced by Origin or claimed approval',async t=>{
 const f=await fixture(t),before=await inventory(f.dir);
 for(const [options,status,code] of [
  [{auth:null},401,'owner_session_required'],
  [{auth:'Bearer synthetic-invalid'},401,'owner_session_unverified'],
  [{auth:VIEWER},403,'owner_scope_denied'],
  [{auth:OTHER_SCOPE},403,'owner_scope_denied'],
  [{auth:DOWN},503,'owner_verifier_unavailable'],
  [{origin:'https://foreign.invalid'},403,'origin_denied'],
  [{auth:null,body:{operation:'submit',requestId:'claimed_owner',ownerApproved:true}},401,'owner_session_required']
 ]){
  const r=await call(f,options);
  assert.equal(r.status,status);assert.equal(r.body.code,code);
  assert.equal(r.body.receipt,undefined);assert.equal(r.body.dispatchAuthorized,false);
  assert.match(r.headers['cache-control'],/no-store/);
 }
 assert.deepEqual(await inventory(f.dir),before);
});

test('HTTP route and body allow only the bounded diagnostic order; no generic execution ingress',async t=>{
 const f=await fixture(t),before=await inventory(f.dir);
 for(const [options,status,code] of [
  [{method:'GET'},405,'method_not_allowed'],
  [{path:KAIROS_LAB_PATH+'?action=submit'},404,'route_not_found'],
  [{contentType:'text/plain'},415,'json_required'],
  [{body:'{'},400,'invalid_json'],
  [{body:{operation:'submit',requestId:'custom_action',action:'run-anything'}},400,'invalid_lab_order'],
  [{body:{operation:'send',requestId:'other_operation'}},400,'invalid_lab_order'],
  [{body:{operation:'submit',requestId:123456}},400,'invalid_lab_order'],
  [{body:'x'.repeat(513)},413,'body_too_large'],
  [{body:'x'.repeat(700),chunked:true},413,'body_too_large']
 ]){
  const r=await call(f,options);
  assert.equal(r.status,status,JSON.stringify({options,response:r.body}));assert.equal(r.body.code,code);
  assert.equal(r.body.receipt,undefined);
 }
 assert.deepEqual(await inventory(f.dir),before);
 assert.throws(()=>createPrivateKairosIngress(),/trusted_lab_configuration_required/);
});
