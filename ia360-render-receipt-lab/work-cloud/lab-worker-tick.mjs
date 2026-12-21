import {randomUUID} from "node:crypto";
import {postgresSuperbrainStore} from "./postgres-store.mjs";
import {SuperbrainQueue} from "./superbrain-queue.mjs";
import {runOneSuperbrainTask} from "./worker-bridge.mjs";
import {createLeaseHeartbeat} from "./lease-heartbeat.mjs";

/**
 * One bounded execution tick, suitable for an external scheduler.
 * No timers, credentials, network endpoints or production deployment here.
 * The host must supply an authorized laboratory pg client and reviewed handlers.
 */
export async function runLabWorkerTick({db,handlers,workerId,maxTasks=5,taskId=null,ownerId=null}){
 if(taskId!==null && maxTasks!==1)throw Error('SCOPED_TICK_LIMIT_REQUIRED');
 if(taskId!==null && (typeof ownerId!=="string" || !ownerId.startsWith("synthetic-")))
  throw Error('SCOPED_SYNTHETIC_OWNER_REQUIRED');
 if(!Number.isSafeInteger(maxTasks)||maxTasks<1||maxTasks>25)
  throw Error("INVALID_TICK_LIMIT");
 if(typeof workerId!=="string"||!workerId.trim())throw Error("WORKER_REQUIRED");
 const store=postgresSuperbrainStore(db);
 const queue=new SuperbrainQueue(store);
 // Recover only the exact synthetic task in a scoped run; no ambiguous replay.
 const exhausted=taskId===null?await store.reapExhausted():
  await store.reapExpiredScoped(taskId,ownerId);
 const outcomes=[];
 const heartbeat=createLeaseHeartbeat(db);
 for(let i=0;i<maxTasks;i++){
  const result=await runOneSuperbrainTask(queue,handlers,`${workerId}:${randomUUID()}`,{heartbeat,db,taskId,ownerId});
  if(!result.processed)break;
  outcomes.push(result);
 }
 return {exhausted,processed:outcomes.length,outcomes,liveSchedulerEnabled:false};
}
