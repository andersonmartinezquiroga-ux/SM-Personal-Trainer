import {withLeaseGuard} from "./lease-guard.mjs";
/**
 * Safe worker bridge. The executor must supply explicit, reviewed handlers.
 * Never executes arbitrary commands, browser scripts or LLM-produced code.
 */
export async function runOneSuperbrainTask(queue, handlers, workerId, {heartbeat,db,taskId=null,ownerId=null}={}){
 if(!queue || typeof queue.claim!=="function" || typeof queue.finish!=="function")
  throw Error("QUEUE_REQUIRED");
 if(!handlers || typeof handlers!=="object")throw Error("HANDLERS_REQUIRED");
 if(taskId!==null && (typeof ownerId!=="string" || !ownerId.startsWith("synthetic-")))
  throw Error("SCOPED_SYNTHETIC_OWNER_REQUIRED");
 const task=await queue.claim(workerId,taskId,ownerId);
 if(!task)return {processed:false};
 if(!Number.isInteger(task.attemptCount)||task.attemptCount<1)throw Error('FENCING_ATTEMPT_REQUIRED');
 const handler=Object.hasOwn(handlers,task.specialist)?handlers[task.specialist]:null;
 if(typeof handler!=="function"){
  const saved=await queue.finish(workerId,task.id,{status:"failed",errorCode:"HANDLER_UNAVAILABLE"},task.attemptCount);
  if(!saved)throw Error("RECEIPT_NOT_PERSISTED");
  return {processed:true,id:task.id,status:"failed",errorCode:"HANDLER_UNAVAILABLE"};
 }
 try{
  const run=async lease=>handler(Object.freeze({id:task.id,ownerId:task.ownerId,
   intent:task.intent,specialist:task.specialist,
   heartbeat:lease?.heartbeat??(typeof heartbeat==="function"?async()=>heartbeat({workerId,taskId:task.id}):undefined),
   isLeaseLost:lease?.isLeaseLost}));
  const result=db?await withLeaseGuard({db,workerId,taskId:task.id,attemptCount:task.attemptCount,handler:run}):await run();
  if(!result || typeof result.resultRef!=="string" || !result.resultRef.trim())
   throw Error("RECEIPT_REQUIRED");
  const saved=await queue.finish(workerId,task.id,{status:"succeeded",resultRef:result.resultRef},task.attemptCount);
  if(!saved)throw Error("RECEIPT_NOT_PERSISTED");
  return {processed:true,id:task.id,status:"succeeded",resultRef:result.resultRef};
 }catch(e){
  if(e?.message==="RECEIPT_NOT_PERSISTED"||e?.message==="LEASE_LOST")throw e;
  const saved=await queue.finish(workerId,task.id,{status:"failed",errorCode:"HANDLER_FAILED"},task.attemptCount);
  if(!saved)throw Error("RECEIPT_NOT_PERSISTED");
  return {processed:true,id:task.id,status:"failed",errorCode:"HANDLER_FAILED"};
 }
}
