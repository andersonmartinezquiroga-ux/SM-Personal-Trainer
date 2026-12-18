/** Cloud status adapter. This does not authorize or execute tasks. */
const cloudToBrain=Object.freeze({
 queued:"queued",leased:"running",succeeded:"succeeded",
 retry_wait:"retry_wait",failed:"failed",approval_required:"needs_approval"
});
const brainToCloud=Object.freeze({
 queued:"queued",running:"leased",succeeded:"succeeded",
 failed:"failed",needs_approval:"approval_required",retry_wait:"retry_wait"
});
export function normalizeCloudTask(task){
 if(!task||typeof task!=="object"||!Object.hasOwn(cloudToBrain,task.status))
  throw Error("UNSUPPORTED_CLOUD_STATUS");
 if(typeof task.id!=="string"||!task.id.trim())throw Error("TASK_ID_REQUIRED");
 const attempt=task.attempt??0;
 if(!Number.isSafeInteger(attempt)||attempt<0)throw Error("INVALID_ATTEMPT");
 return {id:task.id,status:cloudToBrain[task.status],
  originalStatus:task.status,attemptCount:attempt,
  needsScheduling:task.status==="retry_wait",
  executable:task.status==="queued"};
}
export function toCloudStatus(brainStatus){
 if(!Object.hasOwn(brainToCloud,brainStatus))throw Error("UNSUPPORTED_BRAIN_STATUS");
 return brainToCloud[brainStatus];
}
