import {createHash} from "node:crypto";
import {connectSuperbrainLab} from "./lab-pg-connection.mjs";
import {verifyLabWorkerPrivileges} from "./lab-worker-role-guard.mjs";
import {runLabWorkerTick} from "./lab-worker-tick.mjs";

// Single commissioned laboratory proof. No HTTP route, polling, external
// requests, model inference, new queue or writes to the existing pilot DB.
export const proofOwner="synthetic-workcloud-20261221";
export const proofIntent="synthetic superbrain receipt continuity v1";
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
export function proofReceipt(id){
 return "sha256:"+createHash("sha256").update(JSON.stringify(["ia360-workcloud-proof-v1",id,proofOwner,proofIntent,"synthetic-only"])).digest("hex");
}
export async function runPilotCloudProof({env=process.env,clock=Date.now,
 connect=connectSuperbrainLab,verifyWorker=verifyLabWorkerPrivileges,tick=runLabWorkerTick}={}){
 if(env.IA360_SUPERBRAIN_LAB_PROOF_ENABLED!=="1")return {state:"disabled"};
 const taskId=env.IA360_SUPERBRAIN_LAB_TASK_ID, deadline=Number(env.IA360_SUPERBRAIN_LAB_PROOF_EXPIRES_MS);
 if(!uuid.test(taskId??"")||env.IA360_SUPERBRAIN_LAB_OWNER_ID!==proofOwner||
  env.IA360_SUPERBRAIN_LAB_ENABLED!=="true"||env.IA360_SUPERBRAIN_LAB_WORKER_APPROVED!=="true")
  return {state:"scope_denied"};
 const valid=()=>Number.isSafeInteger(deadline)&&deadline>clock()&&deadline-clock()<=3600000;
 if(!valid())return {state:"authorization_expired"};
 let db;
 try{
  db=await connect({env});
  if(await verifyWorker(db,{env})!==true)return {state:"privileges_denied"};
  if(!valid())return {state:"authorization_expired"};
  const r=await db.query(`SELECT id,owner_id,intent,specialist,status,approval_required
   FROM public.ia360_superbrain_tasks_lab WHERE id=$1 AND owner_id=$2`,[taskId,proofOwner]);
  const task=r.rows?.[0];
  if(!task||task.id!==taskId||task.owner_id!==proofOwner||task.intent!==proofIntent||
     task.specialist!=="superbrain")return {state:"scope_denied"};
  if(task.status==="succeeded")return {state:"already_complete"};
  if(task.status==="failed")return {state:"review_required"};
  if(task.approval_required!==false)return {state:"approval_required"};
  if(!valid())return {state:"authorization_expired"};
  const result=await tick({db,taskId,ownerId:proofOwner,maxTasks:1,workerId:"render-pilot-proof",handlers:{
   superbrain:async task=>{
    if(!valid()||task.id!==taskId||task.ownerId!==proofOwner||
       task.specialist!=="superbrain"||task.intent!==proofIntent)throw Error("SYNTHETIC_SCOPE_DENIED");
    return {resultRef:proofReceipt(taskId)};
   }
  }});
  if(result.exhausted>0)return {state:"review_required"};
  const outcome=result.outcomes?.[0];
  return {state:result.processed===1&&outcome?.status==="succeeded"&&outcome.resultRef===proofReceipt(taskId)?
    "receipt_persisted":outcome?.status==="failed"?"review_required":"no_claim"};
 }catch{return {state:"blocked"};}
 finally{if(db)await db.end().catch(()=>{});}
}
