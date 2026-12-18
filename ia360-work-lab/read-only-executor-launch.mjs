import {preflightSuperbrainLab} from "./lab-preflight.mjs";
import {createExecutorHealthHandler} from "./executor-health-bridge.mjs";

/**
 * Two independent read-only checks. Health checks are NOT task handlers:
 * they do not produce durable task receipts and cannot mark work succeeded.
 * No worker starts, no writes or external submissions.
 */
export async function checkExistingExecutorAndNeon({
 env=process.env,fetchImpl=globalThis.fetch,
 preflight=preflightSuperbrainLab
}={}){
 const neon=await preflight({env});
 let executor={reachable:false,code:"EXECUTOR_UNAVAILABLE"};
 try{
  const health=createExecutorHealthHandler({
   baseUrl:"https://sjm-playwright-executor.onrender.com",fetchImpl
  });
  const result=await health({id:"synthetic-readonly-check",ownerId:"lab"});
  executor={reachable:result.reachable===true,code:result.reachable?"EXECUTOR_REACHABLE":"EXECUTOR_UNAVAILABLE"};
 }catch{executor={reachable:false,code:"EXECUTOR_UNAVAILABLE"};}
 return {neon,executor,workerStarted:false,externalActions:false};
}
