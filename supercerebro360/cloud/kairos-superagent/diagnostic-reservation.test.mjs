// Node >=22, run: node --experimental-test-module-mocks --test diagnostic-reservation.test.mjs
import test, {mock} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,readFile,writeFile,readdir,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {transactJournal as realTransact} from './journal-store.mjs';

// Deterministically interleave a competing caller at the reservation boundary.
// All journal writes are real; only the timing is simulated.
const raceTask='reservation-replay-regression';
let injected=false;
mock.module('./journal-store.mjs',{namedExports:{transactJournal:async(dir,event)=>{
 if(event.taskId===raceTask&&event.type==='reserve'&&!injected){
  injected=true;
  const winner=await realTransact(dir,event);
  assert.equal(winner.ok,true);assert.equal(winner.replayed,false);
 }
 return realTransact(dir,event);
}}});
const {runDiagnosticOnce,reopenDiagnosticResult}=await import('./diagnostic-result.mjs');
const sha=s=>createHash('sha256').update(s).digest('hex');
async function lab(fn){
 const dir=await mkdtemp(join(tmpdir(),'kairos-reserve-'));
 try{await writeFile(join(dir,'task-journal.mjs'),'synthetic diagnostic source\n',{flag:'wx'});await fn(dir);}finally{await rm(dir,{recursive:true,force:true});}
}
test('a replayed reservation must not execute or produce an artifact',()=>lab(async dir=>{
 const result=await runDiagnosticOnce({dir,taskId:raceTask,attemptId:'attempt-1'});
 assert.equal(injected,true);assert.equal(result.ok,false);assert.equal(result.reason,'reservation_replayed_no_retry');assert.equal(result.executed,false);
 assert.equal((await readdir(dir)).filter(n=>n.startsWith('result-')).length,0);
 const state=JSON.parse(await readFile(join(dir,sha(raceTask)+'.json'),'utf8'));
 assert.equal(state.status,'reserved');assert.equal(state.version,2);assert.equal(state.events.length,2);
 assert.equal((await runDiagnosticOnce({dir,taskId:raceTask,attemptId:'attempt-1'})).reason,'attempt_reserved_no_retry');
}));
test('a fresh reservation can finish and malformed saved JSON blocks safely',()=>lab(async dir=>{
 const taskId='fresh-reservation-regression';
 const result=await runDiagnosticOnce({dir,taskId,attemptId:'attempt-1'});
 assert.equal(result.ok,true);assert.equal(result.executed,true);
 assert.equal((await reopenDiagnosticResult({dir,taskId})).ok,true);
 await writeFile(join(dir,'result-'+sha(taskId).slice(0,24)+'.json'),'null\n');
 const reopened=await reopenDiagnosticResult({dir,taskId});
 assert.equal(reopened.ok,false);assert.equal(reopened.reason,'result_unavailable_or_corrupt');assert.equal(reopened.executed,false);
}));
