// Lab only. A real child exits at a deterministic, injected fault boundary.
// Run: node --test diagnostic-crash.test.mjs (Node 22.16+).
import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,readFile,writeFile,readdir,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
const hash=v=>createHash('sha256').update(v).digest('hex');
const runner=new URL('./diagnostic-result.mjs',import.meta.url).href;
const store=new URL('./journal-store.mjs',import.meta.url).href;
const recovery=new URL('./diagnostic-recovery.mjs',import.meta.url).href;
function child(script,mock=false){
 return spawnSync(process.execPath,[...(mock?['--experimental-test-module-mocks']:[]),'--input-type=module','-e',script],{encoding:'utf8',timeout:15000});
}
test('actual diagnostic receipt survives process death before completion and is reconciled once',async t=>{
 const dir=await mkdtemp(join(tmpdir(),'kairos-crash-'));
 try{
  const taskId='crash-after-durable-receipt',attemptId='attempt-1',key=hash(taskId);
  const request={dir,taskId,attemptId};
  const source=await readFile(new URL('./task-journal.mjs',import.meta.url));
  await writeFile(join(dir,'task-journal.mjs'),source,{flag:'wx'});
  const crash=child(`import {mock} from 'node:test';
   const {transactJournal:real}=await import(${JSON.stringify(store)});
   mock.module(${JSON.stringify(store)},{namedExports:{transactJournal:async(dir,event)=>{
    if(event.type==='complete')process.exit(77);
    return real(dir,event);
   }}});
   const {runDiagnosticOnce}=await import(${JSON.stringify(runner)});
   await runDiagnosticOnce(${JSON.stringify(request)});
   process.exit(78);`,true);
  assert.equal(crash.status,77,crash.stderr||crash.stdout);
  const journal=join(dir,key+'.json'),file=join(dir,'result-'+key.slice(0,24)+'.json');
  const initial=JSON.parse(await readFile(journal,'utf8'));
  assert.equal(initial.status,'reserved');assert.equal(initial.version,2);
  const bytes=await readFile(file,'utf8'),receipt=JSON.parse(bytes);
  const {fingerprint,...payload}=receipt;
  assert.equal(fingerprint,hash(JSON.stringify(payload)));assert.equal(receipt.targetSha256,hash(source));
  assert.equal(receipt.attemptId,attemptId);assert.equal(receipt.taskId,taskId);
  const resume=child(`import {reconcileDiagnosticResult} from ${JSON.stringify(recovery)};
   import {runDiagnosticOnce,reopenDiagnosticResult} from ${JSON.stringify(runner)};
   const req=${JSON.stringify(request)};
   const retry=await runDiagnosticOnce(req);
   const recovered=await reconcileDiagnosticResult({...req,offlineConfirmed:true});
   const reopened=await reopenDiagnosticResult(req);
   const repeated=await reconcileDiagnosticResult({...req,offlineConfirmed:true});
   console.log(JSON.stringify({pid:process.pid,retry,recovered,reopened,repeated}));`);
  assert.equal(resume.status,0,resume.stderr||resume.stdout);
  const {pid,retry,recovered,reopened,repeated}=JSON.parse(resume.stdout);
  assert.notEqual(pid,crash.pid);assert.notEqual(pid,process.pid);
  assert.equal(retry.reason,'attempt_reserved_no_retry');assert.equal(retry.executed,false);
  for(const r of [recovered,reopened,repeated]){
   assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.executed,false);assert.equal(r.dispatchAuthorized,false);
   assert.equal(r.result.resultId,receipt.resultId);assert.equal(r.result.fingerprint,fingerprint);
  }
  assert.equal(recovered.reconciled,true);assert.equal(repeated.reconciled,false);
  const final=JSON.parse(await readFile(journal,'utf8'));
  assert.equal(final.status,'completed');assert.equal(final.version,3);assert.equal(final.proof,fingerprint);
  assert.equal(final.events.filter(e=>e.type==='reserve').length,1);
  assert.equal(await readFile(file,'utf8'),bytes);
  assert.equal((await readdir(dir)).filter(n=>n.startsWith('result-')).length,1);
  t.diagnostic(JSON.stringify({crashExit:crash.status,firstPid:crash.pid,recoveryPid:pid,resultId:receipt.resultId,fingerprint,reservations:1,version:final.version}));
 }finally{await rm(dir,{recursive:true,force:true});}
});
