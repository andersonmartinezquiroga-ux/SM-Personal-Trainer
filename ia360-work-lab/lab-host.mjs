import {connectSuperbrainLab} from "./lab-pg-connection.mjs";
import {createLabWorkerScheduler} from "./lab-worker-scheduler.mjs";
import {inspectSuperbrainStore} from "./store-diagnostic.mjs";
import {verifyLabWorkerPrivileges} from "./lab-worker-role-guard.mjs";

/**
 * Explicit opt-in bootstrap for a laboratory Node host.
 * No process starts on import. Caller supplies reviewed handlers.
 * Never installs packages, writes secrets or deploys itself.
 */
export async function startSuperbrainLabHost({
 env=process.env,handlers,workerId="ia360-lab-host",
 connect=connectSuperbrainLab,schedulerFactory=createLabWorkerScheduler,
 diagnostic=inspectSuperbrainStore,verifyWorker=verifyLabWorkerPrivileges
}={}){
 if(env.IA360_SUPERBRAIN_LAB_ENABLED!=="true")throw Error("LAB_HOST_NOT_ENABLED");
 if(env.IA360_SUPERBRAIN_LAB_WORKER_APPROVED!=="true")
  throw Error("LAB_WORKER_APPROVAL_REQUIRED");
 if(typeof env.IA360_SUPERBRAIN_LAB_TASK_ID!=="string" ||
    !/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(env.IA360_SUPERBRAIN_LAB_TASK_ID) ||
    typeof env.IA360_SUPERBRAIN_LAB_OWNER_ID!=="string" ||
    !env.IA360_SUPERBRAIN_LAB_OWNER_ID.startsWith("synthetic-"))
  throw Error("SCOPED_LAB_TASK_REQUIRED");
 if(!handlers||typeof handlers!=="object"||Object.keys(handlers).length===0)
  throw Error("REVIEWED_HANDLERS_REQUIRED");
 const db=await connect({env});
 try{
  const check=await diagnostic(db);
  if(!check.ready)throw Error("LAB_STORE_NOT_READY");
  let permitted=false;
  try{permitted=await verifyWorker(db,{env});}catch{}
  if(permitted!==true)throw Error("LAB_WORKER_PRIVILEGES_UNVERIFIED");
  const scheduler=schedulerFactory({db,handlers,workerId,maxTasks:1,intervalMs:60_000,
   taskId:env.IA360_SUPERBRAIN_LAB_TASK_ID,ownerId:env.IA360_SUPERBRAIN_LAB_OWNER_ID});
  if(!scheduler.start())throw Error("LAB_SCHEDULER_NOT_STARTED");
  let stopped=false;
  return {ready:true,diagnostic:check,
   tick:()=>scheduler.tick(),
   async stop(){
    if(stopped)return false;
    stopped=true;
    scheduler.stop();
    // In-flight handler may still be running: do not close its DB connection.
    while(scheduler.running)await new Promise(resolve=>setTimeout(resolve,100));
    await db.end();
    return true;
   }};
 }catch(error){
  await db.end();
  throw error;
 }
}
