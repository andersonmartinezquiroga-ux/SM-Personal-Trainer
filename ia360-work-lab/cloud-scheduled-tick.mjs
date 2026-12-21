import { connectSuperbrainLab } from "./lab-pg-connection.mjs";
import { inspectSuperbrainStore } from "./store-diagnostic.mjs";
import { runLabWorkerTick } from "./lab-worker-tick.mjs";

/** Provider-independent one-shot adapter for a private schedule invocation.
 * Reuses the existing queue; NEVER starts a process timer or creates a task.
 * No public route, credentials, deployment, or schedules are created here.
 */
export const CLOUD_SCHEDULE = Object.freeze({
  name:"ia360-work-lab", cron:"*/15 * * * *", timezone:"America/Bogota",
  minimumHobbyMinutes:15, hostMinimumLabSeconds:10, maxTasks:1
});
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
export async function runCloudScheduledTick({
  env=process.env, metadata, handlers, connect=connectSuperbrainLab,
  inspect=inspectSuperbrainStore, tick=runLabWorkerTick
}={}) {
  if(metadata?.name!==CLOUD_SCHEDULE.name || typeof metadata.executionId!=="string" || !metadata.executionId)
    throw Error("PRIVATE_SCHEDULE_METADATA_REQUIRED");
  if(env.VERCEL_ENV!=="preview")throw Error("PREVIEW_ONLY");
  if(env.IA360_SUPERBRAIN_LAB_ENABLED!=="true" ||
     env.IA360_SUPERBRAIN_LAB_WORKER_APPROVED!=="true")throw Error("LAB_WORKER_APPROVAL_REQUIRED");
  const taskId=env.IA360_SUPERBRAIN_LAB_TASK_ID, ownerId=env.IA360_SUPERBRAIN_LAB_OWNER_ID;
  if(!uuid.test(taskId??"") || typeof ownerId!=="string" || !ownerId.startsWith("synthetic-"))
    throw Error("SCOPED_LAB_TASK_REQUIRED");
  if(!handlers || !Object.values(handlers).some(h=>typeof h==="function"))throw Error("REVIEWED_HANDLERS_REQUIRED");
  const db=await connect({env});
  try {
    if(!(await inspect(db)).ready)throw Error("LAB_STORE_NOT_READY");
    // Database claim/lease/fencing is authoritative even under concurrent deliveries.
    // The unique execution ID is for traceability, not task deduplication.
    const outcome=await tick({db,handlers,workerId:"vercel-cloud-"+metadata.executionId,maxTasks:1,taskId,ownerId});
    return {processed:outcome.processed,exhausted:outcome.exhausted,scheduled:true};
  } finally { await db.end(); }
}
