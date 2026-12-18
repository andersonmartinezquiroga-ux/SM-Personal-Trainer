import {startSuperbrainLabHost} from "./lab-host.mjs";
import {preflightSuperbrainLab} from "./lab-preflight.mjs";

/**
 * Single explicit lab entrypoint for an authorized Node host.
 * Default: read-only preflight. Live worker requires two independent gates.
 * No side effects on module import; caller supplies reviewed handlers.
 */
export async function launchSuperbrainLab({
 env=process.env,handlers,preflight=preflightSuperbrainLab,start=startSuperbrainLabHost
}={}){
 const mode=env.IA360_SUPERBRAIN_LAB_MODE??"preflight";
 if(mode==="preflight")return {mode,report:await preflight({env})};
 if(mode!=="worker")throw Error("INVALID_LAB_MODE");
 if(env.IA360_SUPERBRAIN_LAB_ENABLED!=="true"||
    env.IA360_SUPERBRAIN_LAB_WORKER_APPROVED!=="true")
  throw Error("LAB_WORKER_APPROVAL_REQUIRED");
 if(typeof env.IA360_SUPERBRAIN_LAB_TASK_ID!=="string" ||
    !/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(env.IA360_SUPERBRAIN_LAB_TASK_ID) ||
    typeof env.IA360_SUPERBRAIN_LAB_OWNER_ID!=="string" ||
    !env.IA360_SUPERBRAIN_LAB_OWNER_ID.startsWith("synthetic-"))
  throw Error("SCOPED_LAB_TASK_REQUIRED");
 if(!handlers||typeof handlers!=="object"||Object.keys(handlers).length===0)
  throw Error("REVIEWED_HANDLERS_REQUIRED");
 const report=await preflight({env});
 if(!report.ok)throw Error("LAB_PREFLIGHT_FAILED");
 const host=await start({env,handlers});
 return {mode,report,host};
}
