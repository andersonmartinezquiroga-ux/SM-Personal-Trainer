// Integration test: real separate processes, real HMAC verification and files;
// synthetic local diagnostic only. No credentials, external calls or native admission.
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash,createHmac,randomBytes,randomUUID} from 'node:crypto';
import {mkdtemp,copyFile,readdir,readFile,writeFile,unlink,stat,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawn} from 'node:child_process';

const moduleURL=new URL('./authenticated-order.mjs',import.meta.url).href;
const sourceURL=new URL('./task-journal.mjs',import.meta.url);
const schema='sjm.kairos.lab-order.v1';
const digest=x=>createHash('sha256').update(x).digest('hex');
const job=(id='diag_'+randomUUID())=>({requestId:id,target:'kairos_lab',action:'diagnostic.health',payload:{}});
const sign=(j,key)=>({schema,job:j,mac:createHmac('sha256',key).update(schema+'\0'+JSON.stringify(j)).digest('hex')});
async function fixture(t){
 const dir=await mkdtemp(join(tmpdir(),'kairos-auth-order-'));
 t.after(()=>rm(dir,{recursive:true,force:true}));
 await copyFile(sourceURL,join(dir,'task-journal.mjs'));
 const key=randomBytes(32),j=job();
 return {dir,key,j,envelope:sign(j,key)};
}
function child(mode,setup){
 // Ephemeral test key is passed privately through stdin, not argv, repo or logs.
 const script=`
 import {submitAuthenticatedLabOrder,recoverAuthenticatedLabOrder} from ${JSON.stringify(moduleURL)};
 let input='';for await(const b of process.stdin)input+=b;
 const {dir,envelope,key}=JSON.parse(input);
 const fn=${mode==='submit'?'submitAuthenticatedLabOrder':'recoverAuthenticatedLabOrder'};
 const out=await fn({dir,envelope,key:Buffer.from(key,'hex')});
 console.log(JSON.stringify({pid:process.pid,...out}));`;
 return new Promise((resolve,reject)=>{
  const p=spawn(process.execPath,['--input-type=module','-e',script],{stdio:['pipe','pipe','pipe']});
  let out='',err='';
  p.stdout.on('data',b=>out+=b);p.stderr.on('data',b=>err+=b);
  p.on('error',reject);p.on('close',code=>{
   if(code!==0)return reject(Error('lab child failed '+code+': '+err));
   try{resolve(JSON.parse(out));}catch(e){reject(e);}
  });
  p.stdin.end(JSON.stringify({dir:setup.dir,envelope:setup.envelope,key:setup.key.toString('hex')}));
 });
}
async function inventory(dir){
 const files=(await readdir(dir)).sort();
 return Promise.all(files.map(async name=>{
  const path=join(dir,name),s=await stat(path);
  return {name,sha256:digest(await readFile(path)),inode:s.ino,mtimeMs:s.mtimeMs};
 }));
}
const journalPath=f=>join(f.dir,digest('kauth-'+f.j.requestId)+'.json');

test('authenticated contract -> existing executor -> durable receipt -> fresh process readback; no second attempt',async t=>{
 const f=await fixture(t);
 const first=await child('submit',f);
 assert.equal(first.ok,true,JSON.stringify(first));assert.equal(first.executed,true);assert.equal(first.dispatchAuthorized,false);
 const p=first.proof;
 assert.equal(p.requestId,f.j.requestId);assert.equal(p.acceptance.requestId,p.requestId);
 assert.equal(p.execution.requestId,p.requestId);assert.equal(p.result.executionId,p.execution.executionId);
 assert.equal(p.result.sha256,p.readback.sha256);
 const j=JSON.parse(await readFile(journalPath(f),'utf8'));
 assert.deepEqual(j.events.map(e=>e.type),['prepare','reserve','complete']);
 assert.equal(j.status,'completed');assert.equal(j.attemptId,'attempt-0001');
 const receiptName=(await readdir(f.dir)).find(n=>n.startsWith('result-'));
 const receipt=JSON.parse(await readFile(join(f.dir,receiptName),'utf8'));
 assert.equal(receipt.taskId,'kauth-'+p.requestId);assert.equal(receipt.resultId,p.execution.executionId);
 assert.equal(receipt.fingerprint,j.proof);assert.equal(digest(JSON.stringify(receipt)),first.sha256);
 assert.equal(receipt.targetSha256,digest(await readFile(sourceURL)));
 const before=await inventory(f.dir);
 const recovery=await child('recover',f);
 assert.notEqual(recovery.pid,first.pid);assert.equal(recovery.ok,true,JSON.stringify(recovery));
 assert.equal(recovery.reopened,true);assert.equal(recovery.executed,false);
 assert.equal(recovery.proof.submittedAt,p.submittedAt);
 assert.deepEqual(recovery.proof.acceptance,p.acceptance);
 assert.deepEqual(recovery.proof.execution,p.execution);
 assert.deepEqual(recovery.proof.result,p.result);
 assert.equal(recovery.sha256,first.sha256);
 const duplicate=await child('submit',f);
 assert.equal(duplicate.ok,false);assert.equal(duplicate.executed,false);
 assert.deepEqual(await inventory(f.dir),before);
 console.log('LAB RECEIPT '+JSON.stringify(receipt));
 console.log('LAB EVIDENCE '+JSON.stringify({requestId:p.requestId,receiptId:p.acceptance.receiptId,executionId:p.execution.executionId,sha256:first.sha256,executorFingerprint:receipt.fingerprint,firstPid:first.pid,recoveryPid:recovery.pid,journalEvents:j.events.length,recoveryExecuted:recovery.executed,secondSubmitBlocked:true}));
});
test('wrong MAC, tampered ID, signed out-of-scope action and extra fields cannot create order',async t=>{
 const f=await fixture(t),before=await inventory(f.dir);
 const envelopes=[
  {...f.envelope,mac:'0'.repeat(64)},
  {...f.envelope,job:{...f.j,requestId:'tampered_order'}},
  sign({...f.j,action:'submit.application'},f.key),
  sign({...f.j,payload:{external:true}},f.key),
  {...f.envelope,approved:true}
 ];
 for(const envelope of envelopes){
  const r=await child('submit',{...f,envelope});
  assert.equal(r.code,'authentication_or_scope_denied');
 }
 assert.deepEqual(await inventory(f.dir),before);
});
test('concurrent authenticated different IDs compete for one lab slot, only one executes',async t=>{
 const f=await fixture(t),j2=job(),other={...f,j:j2,envelope:sign(j2,f.key)};
 const results=await Promise.all([child('submit',f),child('submit',other)]);
 assert.equal(results.filter(x=>x.ok&&x.executed).length,1,JSON.stringify(results));
 assert.equal(results.filter(x=>!x.ok&&x.executed===false).length,1);
 const winner=results[0].ok?f:other,loser=results[0].ok?other:f;
 const before=await inventory(f.dir);
 assert.equal((await child('recover',winner)).ok,true);
 assert.equal((await child('recover',loser)).ok,false);
 assert.equal((await child('submit',loser)).ok,false);
 assert.deepEqual(await inventory(f.dir),before);
 assert.equal(before.filter(x=>x.name.startsWith('result-')).length,1);
});
test('partial manifest is a held admission, not a new attempt',async t=>{
 const f=await fixture(t);
 await writeFile(join(f.dir,'authenticated-order.json'),'{');
 const before=await inventory(f.dir);
 assert.equal((await child('recover',f)).ok,false);
 const again=await child('submit',f);
 assert.equal(again.ok,false);assert.equal(again.executed,false);
 assert.deepEqual(await inventory(f.dir),before);
});
test('missing admission manifest after completion cannot reopen or resubmit existing journal',async t=>{
 const f=await fixture(t);
 assert.equal((await child('submit',f)).ok,true);
 await unlink(join(f.dir,'authenticated-order.json'));
 const before=await inventory(f.dir);
 assert.equal((await child('recover',f)).ok,false);
 const again=await child('submit',f);
 assert.equal(again.ok,false);assert.equal(again.executed,false);
 assert.deepEqual(await inventory(f.dir),before);
});
test('manifest or result tampering blocks recovery, and key never persisted',async t=>{
 const f=await fixture(t);
 assert.equal((await child('submit',f)).ok,true);
 const m=join(f.dir,'authenticated-order.json');
 const raw=await readFile(m,'utf8');
 for(const name of await readdir(f.dir)){
  const bytes=await readFile(join(f.dir,name),'utf8');
  assert.equal(bytes.includes(f.key.toString('hex')),false);
  assert.equal(bytes.includes(f.envelope.mac),false);
 }
 const wrongKey=Buffer.alloc(32,7);
 assert.equal((await child('recover',{...f,key:wrongKey})).code,'authentication_or_scope_denied');
 const record=JSON.parse(raw);record.submittedAt='2026-12-16T00:00:00.000Z';
 await writeFile(m,JSON.stringify(record));
 assert.equal((await child('recover',f)).ok,false);
 await writeFile(m,raw);
 const result=join(f.dir,(await readdir(f.dir)).find(n=>n.startsWith('result-')));
 const artifact=JSON.parse(await readFile(result,'utf8'));artifact.outcome='altered';
 await writeFile(result,JSON.stringify(artifact));
 const before=await inventory(f.dir);
 assert.equal((await child('recover',f)).ok,false);
 assert.equal((await child('submit',f)).ok,false);
 assert.deepEqual(await inventory(f.dir),before);
});
