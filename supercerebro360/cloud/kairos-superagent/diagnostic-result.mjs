// SJM Kairós lab receipt: one bounded, read-only diagnostic; no network, dispatch or production writes.
// A reserved/uncertain attempt is never rerun. Persisted results are reopened and verified, not recomputed.
import {access,open,readFile} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {createHash} from 'node:crypto';
import {applyJournal} from './task-journal.mjs';
import {transactJournal} from './journal-store.mjs';
import {planFromMemory} from './planning-memory.mjs';

const TASK_ID='diagnostic-readonly-source-20261214-001';
const ATTEMPT_ID='attempt-0001';
const TARGET='task-journal.mjs';
const token=s=>typeof s==='string'&&/^[A-Za-z0-9._:-]{1,128}$/.test(s);
const sha256=value=>createHash('sha256').update(value).digest('hex');
const resultIdFor=(taskId,attemptId)=>'kr-'+sha256(taskId+'\0'+attemptId).slice(0,32);
const taskFor=id=>({id,priority:100,dependsOn:[],authorized:true,costCop:0,mode:'read_only'});
const blocked=reason=>({ok:false,reason,executed:false,dispatchAuthorized:false});
const journalKey=id=>sha256(id);
const journalPath=(dir,id)=>join(dir,journalKey(id)+'.json');
const lockPath=(dir,id)=>join(dir,journalKey(id)+'.lock');
const artifactPath=(dir,id)=>join(dir,'result-'+sha256(id).slice(0,24)+'.json');

async function readJournal(dir,taskId){
  try{await access(lockPath(dir,taskId));return {ok:false,reason:'locked_reconcile'};}catch(e){if(e.code!=='ENOENT')return {ok:false,reason:'journal_lock_unreadable'};}
  let raw;try{raw=await readFile(journalPath(dir,taskId),'utf8');}catch(e){if(e.code==='ENOENT')return {ok:true,state:null};return {ok:false,reason:'journal_unreadable'};}
  try{
    const saved=JSON.parse(raw);if(saved?.taskId!==taskId||!Array.isArray(saved.events)||saved.events.length<1||saved.events.length>4)return {ok:false,reason:'journal_invalid'};
    let state=null;for(const event of saved.events){const next=applyJournal(state,event);if(!next.ok||next.replayed)return {ok:false,reason:'journal_history_invalid'};state=next.state;}
    if(JSON.stringify(saved)!==JSON.stringify(state))return {ok:false,reason:'journal_snapshot_mismatch'};
    return {ok:true,state};
  }catch{return {ok:false,reason:'journal_corrupt'};}
}

function plannerGate(taskId,inventory,verifiedCompletions=[]){
  const plan=planFromMemory([taskFor(taskId)],inventory,verifiedCompletions);
  if(plan.status!=='planned')return blocked('planner_'+plan.reason);
  return {ok:true,plan};
}

async function persistArtifact(dir,payload){
  const fingerprint=sha256(JSON.stringify(payload));
  const artifact={...payload,fingerprint};
  const path=artifactPath(dir,payload.taskId);
  let handle;try{handle=await open(path,'wx',0o600);}catch(e){return {ok:false,reason:e.code==='EEXIST'?'result_exists_reconcile':'result_write_failed'};}
  try{await handle.writeFile(JSON.stringify(artifact)+'\n','utf8');await handle.sync();}catch{return {ok:false,reason:'result_write_uncertain'};}finally{await handle.close().catch(()=>{});}
  try{const dirHandle=await open(dir,'r');try{await dirHandle.sync();}finally{await dirHandle.close();}}catch{return {ok:false,reason:'result_write_uncertain'};}
  return {ok:true,artifact};
}

export async function runDiagnosticOnce({dir,taskId=TASK_ID,attemptId=ATTEMPT_ID}){
  if(!token(taskId)||!token(attemptId)||!dir)return blocked('invalid_request');
  const root=resolve(dir);const journal=await readJournal(root,taskId);if(!journal.ok)return blocked(journal.reason);
  let state=journal.state;
  if(state?.status==='completed'||state?.status==='cancelled')return blocked('already_completed_no_retry');
  if(state?.status==='reserved'||state?.status==='uncertain')return blocked('attempt_reserved_no_retry');
  if(state&&state.status!=='prepared')return blocked('unexpected_journal_state');
  if(!state){
    const gate=plannerGate(taskId,[{taskId,kind:'new',snapshot:null,locked:false}]);
    if(!gate.ok||!gate.plan.ready.includes(taskId))return blocked('task_not_plannable');
    const prepared=await transactJournal(root,{taskId,eventId:'prepare',expectedVersion:0,type:'prepare'});
    if(!prepared.ok)return blocked('prepare_'+prepared.reason);state=prepared.state;
  }
  const gate=plannerGate(taskId,[{taskId,kind:'persisted',snapshot:state,locked:false}]);
  if(!gate.ok||!gate.plan.ready.includes(taskId))return blocked('prepared_task_not_plannable');
  try{await access(artifactPath(root,taskId));return blocked('result_exists_reconcile');}catch(e){if(e.code!=='ENOENT')return blocked('result_path_unreadable');}
  const reserved=await transactJournal(root,{taskId,eventId:'reserve-'+attemptId,expectedVersion:state.version,type:'reserve',attemptId});
  if(!reserved.ok)return blocked('reserve_'+reserved.reason);
  if(reserved.replayed!==false||reserved.state?.status!=='reserved'||reserved.state.attemptId!==attemptId||reserved.state.version!==state.version+1)return blocked('reservation_replayed_no_retry');
  // The only diagnostic: read and fingerprint the already-present lab journal module.
  // Once reserved, any error is reconciled; this function never retries the read.
  let source;try{source=await readFile(join(root,TARGET));}catch{return blocked('diagnostic_source_unavailable_no_retry');}
  if(source.length===0)return blocked('diagnostic_source_empty_no_retry');
  const payload={
    schema:'sjm.kairos.diagnostic-result.v1',
    resultId:resultIdFor(taskId,attemptId),
    taskId,
    attemptId,
    diagnostic:'source-integrity-read-only',
    target:TARGET,
    targetSha256:sha256(source),
    runtimeNode:process.versions.node,
    outcome:'passed'
  };
  const stored=await persistArtifact(root,payload);if(!stored.ok)return blocked(stored.reason+'_no_retry');
  const completed=await transactJournal(root,{taskId,eventId:'complete-'+attemptId,expectedVersion:reserved.state.version,type:'complete',attemptId,proof:stored.artifact.fingerprint});
  if(!completed.ok)return blocked('completion_uncertain_reconcile');
  return {ok:true,executed:true,dispatchAuthorized:false,state:completed.state,result:stored.artifact};
}

export async function reopenDiagnosticResult({dir,taskId=TASK_ID}){
  if(!token(taskId)||!dir)return blocked('invalid_request');
  const root=resolve(dir);const journal=await readJournal(root,taskId);if(!journal.ok)return blocked(journal.reason);
  const state=journal.state;if(state?.status!=='completed'||!state.attemptId||!state.proof)return blocked('result_not_completed');
  let artifact;try{artifact=JSON.parse(await readFile(artifactPath(root,taskId),'utf8'));}catch{return blocked('result_unavailable_or_corrupt');}
  if(!artifact||typeof artifact!=='object'||Array.isArray(artifact))return blocked('result_unavailable_or_corrupt');
  const {fingerprint,...payload}=artifact;
  if(typeof fingerprint!=='string'||!/^[a-f0-9]{64}$/.test(fingerprint)||sha256(JSON.stringify(payload))!==fingerprint)return blocked('result_fingerprint_mismatch');
  if(payload.schema!=='sjm.kairos.diagnostic-result.v1'||payload.taskId!==taskId||payload.attemptId!==state.attemptId||payload.resultId!==resultIdFor(taskId,state.attemptId)||payload.diagnostic!=='source-integrity-read-only'||payload.target!==TARGET||payload.outcome!=='passed'||typeof payload.runtimeNode!=='string'||!/^\d+\.\d+\.\d+(?:[-+].*)?$/.test(payload.runtimeNode)||state.proof!==fingerprint)return blocked('result_journal_mismatch');
  let source;try{source=await readFile(join(root,TARGET));}catch{return blocked('diagnostic_source_missing');}
  if(sha256(source)!==payload.targetSha256)return blocked('diagnostic_source_fingerprint_mismatch');
  const gate=plannerGate(taskId,[{taskId,kind:'persisted',snapshot:state,locked:false}],[{taskId,attemptId:state.attemptId,proof:fingerprint}]);
  if(!gate.ok||!gate.plan.closed.includes(taskId)||gate.plan.ready.includes(taskId))return blocked('planner_recovery_mismatch');
  return {ok:true,reopened:true,executed:false,dispatchAuthorized:false,processId:process.pid,result:artifact,fingerprint,plan:gate.plan};
}

export const diagnosticIdentity={taskId:TASK_ID,attemptId:ATTEMPT_ID,target:TARGET};
