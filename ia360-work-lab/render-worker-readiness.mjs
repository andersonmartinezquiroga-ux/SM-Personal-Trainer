/**
 * Non-secret, offline readiness gate for the existing Render laboratory service.
 * This is advisory: it cannot verify a Neon branch's actual identity or credentials.
 * It never calls Render, opens a database, or deploys.
 */
export function assessRenderWorkerReadiness({service,environmentKeys=[]}={}){
 if(!service||typeof service!=="object")throw Error("RENDER_SERVICE_REQUIRED");
 const keys=new Set(environmentKeys);
 const blockers=[];
 const details=service.serviceDetails??service;
 const runtime=details.runtime??details.env;
 const autoDeploy=service.autoDeploy;
 if(details.plan!=="free")blockers.push("NON_FREE_PLAN");
 if(runtime!=="node")blockers.push("NODE_RUNTIME_REQUIRED");
 if(autoDeploy!==false&&autoDeploy!=="no")blockers.push("AUTO_DEPLOY_MUST_BE_OFF");
 for(const key of ["IA360_SUPERBRAIN_LAB_DATABASE_URL","IA360_SUPERBRAIN_LAB_BRANCH",
  "IA360_SUPERBRAIN_LAB_ENABLED","IA360_SUPERBRAIN_LAB_WORKER_APPROVED"]){
  if(!keys.has(key))blockers.push("MISSING_"+key);
 }
 return {readyForManualReview:blockers.length===0,blockers,
  requiresBranchVerification:true,requiresWritePrivilegeVerification:true,
  requiresReviewedHandlers:true,deployPerformed:false};
}
