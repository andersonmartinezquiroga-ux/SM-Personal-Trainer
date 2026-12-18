import {runLabWorkerTick} from "./lab-worker-tick.mjs";

/**
 * Controlled lab scheduler for an existing host process.
 * Host provides database and allowlisted handlers; no deployment or credentials.
 * Serial ticks prevent concurrent claims from this process.
 * Stop cancels future ticks; it does not interrupt an in-flight external action.
 */
export function createLabWorkerScheduler({db,handlers,workerId,maxTasks=5,
 intervalMs=60_000,taskId=null,ownerId=null,timers={setInterval,clearInterval},onResult=()=>{},onError=()=>{}}){
 if(taskId!==null && (maxTasks!==1 || typeof ownerId!=="string" || !ownerId.startsWith("synthetic-")))
  throw Error("SCOPED_SCHEDULER_REQUIRES_SYNTHETIC_OWNER_AND_SINGLE_TASK");
 if(!Number.isSafeInteger(intervalMs)||intervalMs<10_000||intervalMs>3_600_000)
  throw Error("INVALID_INTERVAL");
 if(!db||typeof db.query!=="function")throw Error("DB_CLIENT_REQUIRED");
 if(!handlers||typeof handlers!=="object")throw Error("HANDLERS_REQUIRED");
 if(typeof workerId!=="string"||!workerId.trim())throw Error("WORKER_REQUIRED");
 if(!Number.isSafeInteger(maxTasks)||maxTasks<1||maxTasks>25)throw Error("INVALID_TICK_LIMIT");
 let active=false,running=false,handle=null;
 async function tick(){
  if(running)return {skipped:true,reason:"TICK_IN_PROGRESS"};
  running=true;
  try{
   const result=await runLabWorkerTick({db,handlers,workerId,maxTasks,taskId,ownerId});
   await onResult(result);
   return result;
  }catch(error){
   await onError(error);
   return {error:true,code:"LAB_TICK_FAILED"};
  }finally{running=false;}
 }
 function start(){
  if(active)return false;
  active=true;
  handle=timers.setInterval(()=>{void tick();},intervalMs);
  return true;
 }
 function stop(){
  if(!active)return false;
  active=false;
  timers.clearInterval(handle);
  handle=null;
  return true;
 }
 return {start,stop,tick,get active(){return active;},get running(){return running;}};
}
