/**
 * Compatibility boundary between Cloud Python and Superbrain JS contracts.
 * Does not claim execution and does not mutate a task.
 */
const cloudToBrain=Object.freeze({
 queued:"queued",leased:"running",succeeded:"succeeded",
 retry_wait:"queued",failed:"failed",approval_required:"needs_approval"
});
const brainToCloud=Object.freeze({
 queued:"queued",running:"leased",succeeded:"succeeded",
 failed:"failed",needs_approval:"approval_required"
});
export function normalizeCloudTask(task){
 if(!task || typeof task!=="object" || !Object.hasOwn(cloudToBrain,task.status))
  throw Error("UNSUPPORTED_CLOUD_STATUS");
 if(typeof task.id!=="string"||!task.id.trim())throw Error("TASK_ID_REQUIRED");
 return {id:task.id,status:cloudToBrain[task.status],
  originalStatus:task.status,attemptCount:task.attempt??0,
  needsScheduling:task.status==="retry_wait"};
}
export function toCloudStatus(brainStatus){
 if(!Object.hasOwn(brainToCloud,brainStatus))throw Error("UNSUPPORTED_BRAIN_STATUS");
 return brainToCloud[brainStatus];
}
