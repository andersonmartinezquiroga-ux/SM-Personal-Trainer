import {createLeaseHeartbeat} from "./lease-heartbeat.mjs";

/**
 * Keep a running task's lease fresh while its allowlisted handler is active.
 * A rejected renewal fails closed. Never automatically retries external work.
 * Timer injection makes this testable without sleeping.
 */
export async function withLeaseGuard({db,workerId,taskId,attemptCount,handler,
 intervalMs=60_000,timers={setInterval,clearInterval}}){
 if(typeof handler!=="function")throw Error("HANDLER_REQUIRED");
 if(!Number.isInteger(attemptCount)||attemptCount<1)throw Error("FENCING_ATTEMPT_REQUIRED");
 if(!Number.isSafeInteger(intervalMs)||intervalMs<10_000||intervalMs>120_000)
  throw Error("INVALID_HEARTBEAT_INTERVAL");
 const heartbeat=createLeaseHeartbeat(db);
 let lost=false,stopped=false,pending=Promise.resolve();
 async function renew(){
  if(stopped||lost)return;
  try{
   if(!await heartbeat({workerId,taskId,attemptCount}))lost=true;
  }catch{lost=true;}
 }
 // First renewal verifies ownership before starting external work.
 await renew();
 if(lost)throw Error("LEASE_LOST");
 const timer=timers.setInterval(()=>{
  pending=pending.then(renew,renew);
 },intervalMs);
 try{
  const result=await handler({heartbeat:async()=>{
   await renew();
   if(lost)throw Error("LEASE_LOST");
   return true;
  },isLeaseLost:()=>lost});
  await pending;
  if(lost)throw Error("LEASE_LOST");
  return result;
 }finally{
  stopped=true;
  timers.clearInterval(timer);
  await pending;
 }
}
