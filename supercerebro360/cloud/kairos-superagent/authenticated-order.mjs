// One synthetic order per trusted lab directory. Authenticates a fixed health
// diagnostic with an injected laboratory HMAC key (never a production credential).
// No HTTP, external dispatch, model calls, permissions or native WORK admission.
import {createHash,createHmac,timingSafeEqual} from 'node:crypto';
import {open,readFile,lstat} from 'node:fs/promises';
import {dirname,join,resolve} from 'node:path';
import {runDiagnosticBridge} from '../../../lab/integration/bridge.mjs';
import {evaluateIntegrationProof} from '../../../lab/integration/integration-proof.mjs';
import {runDiagnosticOnce,reopenDiagnosticResult} from './diagnostic-result.mjs';
import {readVerifiedJournal} from './journal-integrity.mjs';

const ID=/^[A-Za-z0-9_-]{3,96}$/;
const HEX=/^[a-f0-9]{64}$/;
const schema='sjm.kairos.lab-order.v1';
const manifestName='authenticated-order.json';
const attemptId='attempt-0001';
const denied=code=>({ok:false,code,labOnly:true,dispatchAuthorized:false});
const digest=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
const hmac=(key,domain,x)=>createHmac('sha256',key).update(domain+'\0'+JSON.stringify(x)).digest('hex');
const equalMac=(a,b)=>typeof a==='string'&&HEX.test(a)&&timingSafeEqual(Buffer.from(a,'hex'),Buffer.from(b,'hex'));
const exact=(x,keys)=>x!=null&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const iso=t=>typeof t==='string'&&Number.isFinite(Date.parse(t))&&new Date(t).toISOString()===t;

export function canonicalLabOrder(job){
 if(!exact(job,['requestId','target','action','payload'])||
    typeof job.requestId!=='string'||!ID.test(job.requestId)||
    job.target!=='kairos_lab'||job.action!=='diagnostic.health'||!exact(job.payload,[]))return null;
 return {requestId:job.requestId,target:'kairos_lab',action:'diagnostic.health',payload:{}};
}
function authenticated(envelope,key){
 if(!Buffer.isBuffer(key)||key.length<32||!exact(envelope,['schema','job','mac'])||envelope.schema!==schema)return null;
 const job=canonicalLabOrder(envelope.job);
 if(!job||!equalMac(envelope.mac,hmac(key,schema,job)))return null;
 return job;
}
async function syncDirectory(dir){
 const f=await open(dir,'r');try{await f.sync();}finally{await f.close();}
}
async function saveManifest(path,record){
 let file;
 try{
  file=await open(path,'wx',0o600);
  await file.writeFile(JSON.stringify(record)+'\n','utf8');
  await file.sync();
 }finally{if(file)await file.close();}
 await syncDirectory(dirname(path));
}
function manifest(job,submittedAt,key){
 const body={schema,job,submittedAt};
 return {...body,seal:hmac(key,'sjm.kairos.lab-manifest.v1',body)};
}

async function execute({dir,envelope,key,mode}={}){
 const job=authenticated(envelope,key);
 if(!job)return denied('authentication_or_scope_denied');
 if(typeof dir!=='string'||!dir)return denied('lab_directory_required');
 key=Buffer.from(key);
 const root=resolve(dir), path=join(root,manifestName), taskId='kauth-'+job.requestId;
 try{if(!(await lstat(root)).isDirectory())return denied('lab_directory_unavailable');}
 catch{return denied('lab_directory_unavailable');}

 // All contract reads derive from the durable journal, manifest and original
 // executor's verified artifact. The read path never invokes the executor.
 async function evidence(){
  const record=JSON.parse(await readFile(path,'utf8'));
  if(!exact(record,['schema','job','submittedAt','seal'])||!iso(record.submittedAt))throw Error('manifest_invalid');
  const expected=manifest(job,record.submittedAt,key);
  if(record.schema!==schema||JSON.stringify(record.job)!==JSON.stringify(job)||!equalMac(record.seal,expected.seal))throw Error('manifest_mismatch');
  const journal=await readVerifiedJournal(root,taskId);
  if(!journal.ok||journal.state?.status!=='completed'||journal.state.attemptId!==attemptId)throw Error('order_incomplete_reconcile_no_retry');
  const reserved=journal.state.events.find(e=>e.type==='reserve'&&e.attemptId===attemptId);
  if(!reserved)throw Error('reservation_missing');
  const reopened=await reopenDiagnosticResult({dir:root,taskId});
  if(!reopened.ok||reopened.executed!==false||reopened.result.fingerprint!==journal.state.proof)throw Error('result_unverified');
  const fresh=await readVerifiedJournal(root,taskId);
  if(!fresh.ok||JSON.stringify(fresh.state)!==JSON.stringify(journal.state))throw Error('journal_changed');
  const payload=reopened.result, requestId=job.requestId;
  // Contract receipt identity is tied to the persisted order and reserve event;
  // execution identity is the original executor's persisted resultId.
  const receiptId='rec_'+digest({record,reserved}).slice(0,48);
  const executionId=payload.resultId;
  const sha256=digest(payload);
  return {submittedAt:record.submittedAt,
   acceptance:{requestId,receiptId},
   execution:{requestId,executionId,status:'completed'},
   result:{requestId,executionId,payload},
   readback:{requestId,receiptId,sha256,confirmedAt:new Date().toISOString()}};
 }

 if(mode==='recover'){
  try{
   const e=await evidence();
   const proof={requestId:job.requestId,target:job.target,submittedAt:e.submittedAt,acceptance:e.acceptance,
    execution:e.execution,result:{requestId:job.requestId,executionId:e.execution.executionId,sha256:digest(e.result.payload)},readback:e.readback};
   if(!evaluateIntegrationProof(proof).integrated)return denied('evidence_incomplete');
   return {ok:true,code:'verified',reopened:true,executed:false,requestId:job.requestId,sha256:proof.result.sha256,proof,labOnly:true,dispatchAuthorized:false};
  }catch{return denied('order_unverified_reconcile_no_retry');}
 }

 if(mode!=='submit')return denied('invalid_operation');
 // A separate, exclusive order manifest protects the single laboratory slot.
 // Existing manifests (including partial writes) are never replaced or retried.
 let execution='not_started';
 const adapter={
  async submit(sent){
   const {submittedAt,...sentJob}=sent??{};
   if(!iso(submittedAt)||JSON.stringify(canonicalLabOrder(sentJob))!==JSON.stringify(job))throw Error('contract_order_mismatch');
   const existing=await readVerifiedJournal(root,taskId);
   if(!existing.ok||existing.state!==null)throw Error('journal_exists_reconcile_no_retry');
   try{await saveManifest(path,manifest(job,submittedAt,key));}
   catch{throw Error('manifest_exists_or_uncertain_no_retry');}
   execution='uncertain';
   const result=await runDiagnosticOnce({dir:root,taskId,attemptId});
   if(!result.ok||result.executed!==true)throw Error('executor_unconfirmed_reconcile_no_retry');
   execution='confirmed';
   return {requestId:job.requestId};
  },
  async readReceipt(id){return id===job.requestId?(await evidence()).acceptance:null;},
  async readExecution(id){return id===job.requestId?(await evidence()).execution:null;},
  async readResult(id){return id===job.requestId?(await evidence()).result:null;},
  async readback(id){return id===job.requestId?(await evidence()).readback:null;}
 };
 const result=await runDiagnosticBridge({job,adapter,approved:true});
 // The bridge's approval flag is passed only after genuine local HMAC checking.
 return {...result,executed:execution==='uncertain'?null:execution==='confirmed',labOnly:true,dispatchAuthorized:false};
}
export const submitAuthenticatedLabOrder=options=>execute({...options,mode:'submit'});
export const recoverAuthenticatedLabOrder=options=>execute({...options,mode:'recover'});
