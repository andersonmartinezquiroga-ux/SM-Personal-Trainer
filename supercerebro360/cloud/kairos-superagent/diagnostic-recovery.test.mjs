import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,writeFile,readFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {transactJournal} from './journal-store.mjs';
import {reconcileDiagnosticResult} from './diagnostic-recovery.mjs';
const hash=v=>createHash('sha256').update(v).digest('hex');
const taskId='diagnostic-recovery-fixture',attemptId='attempt-1';
const key=hash(taskId),source='synthetic lab source\n';
async function fixture(fn,{uncertain=false}={}){
 const dir=await mkdtemp(join(tmpdir(),'kairos-reconcile-'));
 try{
  await writeFile(join(dir,'task-journal.mjs'),source);
  assert.equal((await transactJournal(dir,{taskId,eventId:'prepare',expectedVersion:0,type:'prepare'})).ok,true);
  assert.equal((await transactJournal(dir,{taskId,eventId:'reserve',expectedVersion:1,type:'reserve',attemptId})).ok,true);
  if(uncertain)assert.equal((await transactJournal(dir,{taskId,eventId:'uncertain',expectedVersion:2,type:'uncertain',attemptId})).ok,true);
  // Construct synthetic evidence for the interrupted state, never roll back a real journal.
  const payload={schema:'sjm.kairos.diagnostic-result.v1',resultId:'kr-'+hash(taskId+'\0'+attemptId).slice(0,32),taskId,attemptId,diagnostic:'source-integrity-read-only',target:'task-journal.mjs',targetSha256:hash(source),runtimeNode:process.versions.node,outcome:'passed'};
  const receipt={...payload,fingerprint:hash(JSON.stringify(payload))};
  const path=join(dir,'result-'+key.slice(0,24)+'.json');
  await writeFile(path,JSON.stringify(receipt)+'\n',{flag:'wx'});
  await fn({dir,path,receipt,journal:join(dir,key+'.json')});
 }finally{await rm(dir,{recursive:true,force:true});}
}
const run=dir=>reconcileDiagnosticResult({dir,taskId,offlineConfirmed:true});
test('reserved receipt reconciles in a separate process; no new attempt or receipt rewrite',()=>fixture(async({dir,path,receipt,journal})=>{
 const original=await readFile(path,'utf8');
 const url=new URL('./diagnostic-recovery.mjs',import.meta.url).href;
 const script='import {reconcileDiagnosticResult} from '+JSON.stringify(url)+';const result=await reconcileDiagnosticResult('+JSON.stringify({dir,taskId,offlineConfirmed:true})+');console.log(JSON.stringify({pid:process.pid,result}));';
 const child=spawnSync(process.execPath,['--input-type=module','-e',script],{encoding:'utf8',timeout:10000});
 assert.equal(child.status,0,child.stderr);const {pid,result}=JSON.parse(child.stdout);
 assert.notEqual(pid,process.pid);assert.equal(result.ok,true);assert.equal(result.executed,false);assert.equal(result.reconciled,true);
 assert.equal(result.result.resultId,receipt.resultId);assert.equal(result.result.fingerprint,receipt.fingerprint);assert.deepEqual(result.plan.closed,[taskId]);assert.deepEqual(result.plan.ready,[]);
 const saved=JSON.parse(await readFile(journal,'utf8'));assert.equal(saved.version,3);assert.equal(saved.events.filter(e=>e.type==='reserve').length,1);
 assert.equal(await readFile(path,'utf8'),original);const again=await run(dir);assert.equal(again.ok,true);assert.equal(again.reconciled,false);assert.equal(again.state.version,3);
}));
test('uncertain attempt is closed with the same proof',()=>fixture(async({dir,receipt})=>{const r=await run(dir);assert.equal(r.ok,true);assert.equal(r.state.version,4);assert.equal(r.state.proof,receipt.fingerprint);assert.equal(r.state.events.at(-1).type,'confirm_completed');},{uncertain:true}));
test('no offline host confirmation means no mutation',()=>fixture(async({dir,journal})=>{const original=await readFile(journal,'utf8');assert.equal((await reconcileDiagnosticResult({dir,taskId})).ok,false);assert.equal(await readFile(journal,'utf8'),original);}));
test('tampered receipt is blocked',()=>fixture(async({dir,path,journal,receipt})=>{const original=await readFile(journal,'utf8');await writeFile(path,JSON.stringify({...receipt,outcome:'failed'}));assert.equal((await run(dir)).reason,'invalid_receipt');assert.equal(await readFile(journal,'utf8'),original);}));
test('different attempt with recalculated hash is blocked',()=>fixture(async({dir,path,receipt})=>{const {fingerprint,...payload}=receipt;payload.attemptId='other';await writeFile(path,JSON.stringify({...payload,fingerprint:hash(JSON.stringify(payload))}));assert.equal((await run(dir)).reason,'receipt_identity_mismatch');}));
test('missing receipt does not authorize a retry',()=>fixture(async({dir,path,journal})=>{await rm(path);assert.equal((await run(dir)).ok,false);assert.equal(JSON.parse(await readFile(journal,'utf8')).status,'reserved');}));
test('stranded lock is left untouched',()=>fixture(async({dir})=>{const lock=join(dir,key+'.lock');await writeFile(lock,'stranded');assert.equal((await run(dir)).reason,'locked_reconcile');assert.equal(await readFile(lock,'utf8'),'stranded');}));
test('changed source blocks recovery',()=>fixture(async({dir})=>{await writeFile(join(dir,'task-journal.mjs'),'changed');assert.equal((await run(dir)).reason,'source_mismatch');}));
