/** Lab-only worker. No arbitrary scripts, network destinations or side effects. */
export async function runFencedTask(store,handlers,workerId){
 if(!store || !['claim','finish','retry'].every(k=>typeof store[k]==='function'))throw Error('FENCED_STORE_REQUIRED');
 const task=await store.claim(workerId);
 if(!task)return {processed:false};
 const token=task.fencingToken;
 if(!Number.isSafeInteger(token)||token<1)throw Error('FENCING_TOKEN_REQUIRED');
 const handler=Object.hasOwn(handlers??{},task.specialist)?handlers[task.specialist]:null;
 if(typeof handler!=='function'){
  const saved=await store.finish(workerId,task.id,token,{status:'failed',errorCode:'HANDLER_UNAVAILABLE'});
  if(!saved)throw Error('LEASE_LOST');
  return {processed:true,id:task.id,status:'failed'};
 }
 try{
  const result=await handler(Object.freeze({id:task.id,ownerId:task.ownerId,intent:task.intent}));
  if(typeof result?.resultRef!=='string'||!result.resultRef.trim())throw Error('RECEIPT_REQUIRED');
  const saved=await store.finish(workerId,task.id,token,{status:'succeeded',resultRef:result.resultRef});
  if(!saved)throw Error('LEASE_LOST');
  return {processed:true,id:task.id,status:'succeeded',resultRef:result.resultRef};
 }catch(error){
  if(error.message==='LEASE_LOST')throw error;
  // Only explicitly classified transient errors are retryable.
  if(error.retryable===true){
   const status=await store.retry(workerId,task.id,token,'TRANSIENT_HANDLER_ERROR');
   if(!status)throw Error('LEASE_LOST');
   return {processed:true,id:task.id,status};
  }
  const saved=await store.finish(workerId,task.id,token,{status:'failed',errorCode:'HANDLER_FAILED'});
  if(!saved)throw Error('LEASE_LOST');
  return {processed:true,id:task.id,status:'failed'};
 }
}
