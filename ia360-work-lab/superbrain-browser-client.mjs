/** Shared browser contract for IA360's existing authenticated API.
 * Same-origin only, no secrets, no automatic approval or repeat submissions.
 */
const TASK_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const SPECIALISTS = new Set(["kairos","superbrain"]);
export class IA360ApiError extends Error {
  constructor(status, code) { super(code); this.name = "IA360ApiError"; this.status = status; this.code = code; }
}
async function request(fetchImpl,path, { method = "GET", body, signal } = {}) {
  const response = await fetchImpl(path, {
    method, credentials: "same-origin", cache: "no-store", signal, redirect:"error",
    headers: { "accept": "application/json", ...(body === undefined ? {} : { "content-type": "application/json" }) },
    ...(body === undefined ? {} : { body: JSON.stringify(body) })
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new IA360ApiError(response.status, payload.error || (response.status === 401 ? "UNAUTHORIZED" : "BACKEND_UNAVAILABLE"));
  if(payload?.ok!==true)throw new IA360ApiError(503,"BACKEND_UNAVAILABLE");
  return payload;
}
function checkedTask(payload){
  if(!payload.task || !TASK_ID.test(payload.task.id||""))throw new IA360ApiError(503,"BACKEND_UNAVAILABLE");
  return payload.task;
}
function requireId(id){if(!TASK_ID.test(id || ""))throw new IA360ApiError(400,"INVALID_TASK_ID");}
export function createIA360Client({fetchImpl=(...args)=>fetch(...args)}={}) {
  return Object.freeze({
    async session(signal) {
      const {session}=await request(fetchImpl,"/api/ia360/session",{signal});
      if(!session||!(/^[a-f0-9]{64}$/.test(session.scope||""))||session.approvalRequired!==true)throw new IA360ApiError(503,"BACKEND_UNAVAILABLE");
      return session;
    },
    async submit({ id, idempotencyHash, intent, specialist }, signal) {
      if (!TASK_ID.test(id || "") || typeof idempotencyHash !== "string" || !idempotencyHash.trim() || idempotencyHash.length>64 || typeof intent!=="string" || !intent.trim() || intent.length>8000 || !SPECIALISTS.has(specialist))
        throw new IA360ApiError(400, "INVALID_TASK");
      return checkedTask(await request(fetchImpl,"/api/ia360/tasks", { method: "POST", body: { id, idempotencyHash, intent, specialist }, signal }));
    },
    async receipt(id, signal) {
      requireId(id);
      const task=checkedTask(await request(fetchImpl,"/api/ia360/tasks/" + encodeURIComponent(id), { signal }));
      if(task.id!==id)throw new IA360ApiError(503,"BACKEND_UNAVAILABLE");
      return task;
    },
    async approve(id, signal) {
      requireId(id);
      const task=checkedTask(await request(fetchImpl,"/api/ia360/tasks/" + encodeURIComponent(id) + "/approve", { method: "POST", signal }));
      if(task.id!==id)throw new IA360ApiError(503,"BACKEND_UNAVAILABLE");
      return task;
    },
    async radar({limit=25,offset=0,status}={},signal){
      if(!Number.isSafeInteger(limit)||limit<1||limit>100||!Number.isSafeInteger(offset)||offset<0||offset>10000||(status!==undefined&&(typeof status!=="string"||status.length>60)))throw new IA360ApiError(400,"RADAR_INVALID_PAGE");
      const query=new URLSearchParams({limit:String(limit),offset:String(offset)});
      if(status!==undefined)query.set("status",status);
      const {result}=await request(fetchImpl,"/api/ia360/radar?"+query.toString(),{signal});
      if(!result||!Array.isArray(result.records))throw new IA360ApiError(503,"BACKEND_UNAVAILABLE");
      return result;
    }
  });
}
export function createSuperbrainClient(options) {
  const client=createIA360Client(options);
  return Object.freeze({
    submit:(task,signal)=>client.submit({...task,specialist:"superbrain"},signal),
    receipt:client.receipt,approve:client.approve
  });
}
