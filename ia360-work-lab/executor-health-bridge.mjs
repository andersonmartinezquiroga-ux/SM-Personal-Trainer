/**
 * Read-only bridge to the already-existing Render Playwright executor.
 * Does not submit forms or send user data to third parties.
 * Caller must supply the existing authorized base URL and fetch implementation.
 */
export function createExecutorHealthHandler({baseUrl,fetchImpl=fetch}){
 const u=new URL(baseUrl);
 if(u.protocol!=="https:" || u.username || u.password ||
    u.hostname!=="sjm-playwright-executor.onrender.com" ||
    (u.pathname!=="/" && u.pathname!=="") || u.search || u.hash)
  throw Error("EXECUTOR_ORIGIN_NOT_ALLOWED");
 if(typeof fetchImpl!=="function")throw Error("FETCH_REQUIRED");
 return async function executorHealth(task){
  if(!task || !task.id || !task.ownerId)throw Error("TASK_IDENTITY_REQUIRED");
  const response=await fetchImpl("https://sjm-playwright-executor.onrender.com/healthz",{
   method:"GET",redirect:"error",headers:{"accept":"application/json"},
   signal:AbortSignal.timeout(15000)
  });
  if(!response.ok)throw Error("EXECUTOR_HEALTH_HTTP_ERROR");
  const body=await response.json();
  if(!body || typeof body!=="object")throw Error("EXECUTOR_HEALTH_INVALID");
  // A health response alone is not a durable receipt. The caller must persist it
  // through its own authorized store; never claim a task succeeded based on ping.
  return {reachable:true,health:body,receiptPersisted:false};
 };
}
