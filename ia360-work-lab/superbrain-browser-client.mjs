/** IA 360 browser client for the existing authenticated Súpercerebro bridge.
 * Uses same-origin session cookies; no client-side credentials or external endpoints.
 */
const TASK_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
export class IA360ApiError extends Error {
  constructor(status, code) { super(code); this.name = "IA360ApiError"; this.status = status; this.code = code; }
}
async function request(path, { method = "GET", body, signal } = {}) {
  const response = await fetch(path, {
    method, credentials: "same-origin", cache: "no-store", signal,
    headers: { "accept": "application/json", ...(body === undefined ? {} : { "content-type": "application/json" }) },
    ...(body === undefined ? {} : { body: JSON.stringify(body) })
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new IA360ApiError(response.status, payload.error || (response.status === 401 ? "UNAUTHORIZED" : "BACKEND_UNAVAILABLE"));
  return payload;
}
export function createSuperbrainClient() {
  return Object.freeze({
    async submit({ id, idempotencyHash, intent }, signal) {
      if (!TASK_ID.test(id || "") || typeof idempotencyHash !== "string" || !idempotencyHash.trim())
        throw new IA360ApiError(400, "INVALID_TASK");
      return (await request("/api/ia360/tasks", { method: "POST", body: { id, idempotencyHash, intent, specialist: "superbrain" }, signal })).task;
    },
    async receipt(id, signal) {
      if (!TASK_ID.test(id || "")) throw new IA360ApiError(400, "INVALID_TASK_ID");
      return (await request("/api/ia360/tasks/" + encodeURIComponent(id), { signal })).task;
    },
    async approve(id, signal) {
      if (!TASK_ID.test(id || "")) throw new IA360ApiError(400, "INVALID_TASK_ID");
      return (await request("/api/ia360/tasks/" + encodeURIComponent(id) + "/approve", { method: "POST", signal })).task;
    }
  });
}
