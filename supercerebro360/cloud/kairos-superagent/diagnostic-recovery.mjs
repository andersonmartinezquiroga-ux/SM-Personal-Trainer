// Offline lab reconciliation only. Trusted host must stop the original writer and
// exclude other writers before calling. Never clear a stranded lock or rerun work.
import {access,open,readFile} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {createHash} from 'node:crypto';
import {applyJournal} from './task-journal.mjs';
import {transactJournal} from './journal-store.mjs';
import {planFromMemory} from './planning-memory.mjs';
const hash=v=>createHash('sha256').update(v).digest('hex');
const token=s=>typeof s==='string'&&/^[A-Za-z0-9._:-]{1,128}$/.test(s);
const hex=s=>typeof s==='string'&&/^[a-f0-9]{64}$/.test(s);
const blocked=reason=>({ok:false,reason,executed:false,dispatchAuthorized:false});
const target='task-journal.mjs';
async function exists(path){try{await access(path);return true;}catch(e){if(e.code==='ENOENT')return false;throw e;}}
async function syncRead(path){const f=await open(path,'r');try{const bytes=await f.readFile();await f.sync();return bytes;}finally{await f.close();}}
export async function reconcileDiagnosticResult({dir,taskId,offlineConfirmed}={}){
 if(offlineConfirmed!==true||!token(taskId)||typeof dir!=='string'||!dir)return blocked('offline_host_confirmation_required');
 const root=resolve(dir),key=hash(taskId),lock=join(root,key+'.lock');
 const receiptPath=join(root,'result-'+key.slice(0,24)+'.json');
 let state,receipt;
 try{
  if(await exists(lock))return blocked('locked_reconcile');
  const snapshot=JSON.parse(await readFile(join(root,key+'.json'),'utf8'));
  if(snapshot?.taskId!==taskId||!Array.isArray(snapshot.events)||snapshot.events.length<2||snapshot.events.length>4)return blocked('invalid_journal');
  state=null;
  for(const event of snapshot.events){const r=applyJournal(state,event);if(!r.ok||r.replayed)return blocked('invalid_history');state=r.state;}
  if(JSON.stringify(snapshot)!==JSON.stringify(state))return blocked('invalid_journal');
  if(!['reserved','uncertain','completed'].includes(state.status)||!token(state.attemptId))return blocked('not_reconcilable');
  receipt=JSON.parse(await syncRead(receiptPath));
  if(!receipt||typeof receipt!=='object'||Array.isArray(receipt))return blocked('invalid_receipt');
  const {fingerprint,...payload}=receipt;
  const expectedKeys=['schema','resultId','taskId','attemptId','diagnostic','target','targetSha256','runtimeNode','outcome'];
  if(Object.keys(payload).length!==expectedKeys.length||!expectedKeys.every(k=>Object.hasOwn(payload,k))||!hex(fingerprint)||hash(JSON.stringify(payload))!==fingerprint)return blocked('invalid_receipt');
  if(payload.schema!=='sjm.kairos.diagnostic-result.v1'||payload.taskId!==taskId||payload.attemptId!==state.attemptId||payload.resultId!=='kr-'+hash(taskId+'\0'+state.attemptId).slice(0,32)||payload.diagnostic!=='source-integrity-read-only'||payload.target!==target||!hex(payload.targetSha256)||typeof payload.runtimeNode!=='string'||!/^\d+\.\d+\.\d+(?:[-+].*)?$/.test(payload.runtimeNode)||payload.outcome!=='passed')return blocked('receipt_identity_mismatch');
  // This checks existing evidence, not a new diagnostic attempt. The directory is trusted.
  const source=await readFile(join(root,target));
  if(!source.length||hash(source)!==payload.targetSha256)return blocked('source_mismatch');
  if(state.status==='completed'&&state.proof!==fingerprint)return blocked('proof_mismatch');
  const dh=await open(root,'r');try{await dh.sync();}finally{await dh.close();}
  if(await exists(lock))return blocked('locked_reconcile');
 }catch{return blocked('evidence_unavailable_or_corrupt');}
 const before=state.status;
 if(before!=='completed'){
  const type=before==='reserved'?'complete':'confirm_completed';
  const result=await transactJournal(root,{taskId,eventId:'reconcile-'+state.version,expectedVersion:state.version,type,attemptId:state.attemptId,proof:receipt.fingerprint});
  if(!result.ok||result.state?.status!=='completed'||result.state.proof!==receipt.fingerprint)return blocked('completion_uncertain_reconcile');
  state=result.state;
 }
 const task={id:taskId,priority:100,dependsOn:[],authorized:true,costCop:0,mode:'read_only'};
 const plan=planFromMemory([task],[{taskId,kind:'persisted',snapshot:state,locked:false}],[{taskId,attemptId:state.attemptId,proof:receipt.fingerprint}]);
 if(plan.status!=='planned'||!plan.closed.includes(taskId)||plan.ready.includes(taskId))return blocked('planner_recovery_mismatch');
 return {ok:true,reconciled:before!=='completed',executed:false,dispatchAuthorized:false,state,result:receipt,plan};
}
