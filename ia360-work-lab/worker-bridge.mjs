/**
 * Safe worker bridge. The executor must supply explicit, reviewed handlers.
 * Never executes arbitrary commands, browser scripts or LLM-produced code.
 */
export async function runOneSuperbrainTask(queue, handlers, workerId, {heartbeat}={}){
 if(!queue || typeof queue.claim!=="function" || typeof queue.finish!=="function")
  throw Error("QUEUE_REQUIRED");
 if(!handlers || typeof handlers!=="object")throw Error("HANDLERS_REQUIRED");
 const task=await queue.claim(workerId);
 if(!task)return {processed:false};
 const handler=Object.hasOwn(handlers,task.specialist)?handlers[task.specialist]:null;
 if(typeof handler!=="function"){
  const saved=await queue.finish(workerId,task.id,{status:"failed",errorCode:"HANDLER_UNAVAILABLE"});
  if(!saved)throw Error("RECEIPT_NOT_PERSISTED");
  return {processed:true,id:task.id,status:"failed",errorCode:"HANDLER_UNAVAILABLE"};
 }
 try{
  const result=await handler(Object.freeze({id:task.id,ownerId:task.ownerId,
   intent:task.intent,specialist:task.specialist,
   heartbeat:typeof heartbeat==="function"?async()=>heartbeat({workerId,taskId:task.id}):undefined}));
  if(!result || typeof result.resultRef!=="string" || !result.resultRef.trim())
   throw Error("RECEIPT_REQUIRED");
  const saved=await queue.finish(workerId,task.id,{status:"succeeded",resultRef:result.resultRef});
  if(!saved)throw Error("RECEIPT_NOT_PERSISTED");
  return {processed:true,id:task.id,status:"succeeded",resultRef:result.resultRef};
 }catch(e){
  if(e?.message==="RECEIPT_NOT_PERSISTED")throw e;
  const saved=await queue.finish(workerId,task.id,{status:"failed",errorCode:"HANDLER_FAILED"});
  if(!saved)throw Error("RECEIPT_NOT_PERSISTED");
  return {processed:true,id:task.id,status:"failed",errorCode:"HANDLER_FAILED"};
 }
}
