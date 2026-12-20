/**
 * IA 360 authenticated integration boundary (laboratory only).
 * Connects existing Kairós/Súpercerebro task queue and Radar reader.
 * No credentials, database connections, external calls, or production changes.
 */
import {createHash} from "node:crypto";
export function createIA360Bridge({queue, radarReader, authenticate}) {
  if (!queue || typeof queue.insertIfAbsent !== "function" || typeof queue.get !== "function")
    throw Error("QUEUE_ADAPTER_REQUIRED");
  if (typeof radarReader !== "function") throw Error("RADAR_READER_REQUIRED");
  if (typeof authenticate !== "function") throw Error("AUTHENTICATOR_REQUIRED");

  async function ownerFor(session) {
    const identity = await authenticate(session);
    if (!identity || typeof identity.ownerId !== "string" || !identity.ownerId.trim())
      throw Error("UNAUTHORIZED");
    return identity.ownerId;
  }

  return Object.freeze({
    async sessionInfo(session) {
      const ownerId=await ownerFor(session);
      // Storage namespace only, not a credential or authorization grant.
      return {scope:createHash("sha256").update("ia360-owner-scope-v1:"+ownerId).digest("hex"),approvalRequired:true};
    },
    async submit(session, task) {
      const ownerId = await ownerFor(session);
      if (!task || typeof task.id !== "string" || !/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(task.id) || typeof task.idempotencyHash !== "string" || !task.idempotencyHash.trim() || task.idempotencyHash.length > 64)
        throw Error("INVALID_TASK");
      if (typeof task.intent !== "string" || !task.intent.trim() || task.intent.length > 8000)
        throw Error("INVALID_TASK");
      if (!["kairos", "superbrain"].includes(task.specialist))
        throw Error("SPECIALIST_NOT_ALLOWED");
      // Never trust a client-supplied owner.
      const normalized = {
        id: task.id,
        ownerId,
        idempotencyHash: task.idempotencyHash,
        specialist: task.specialist,
        intent: task.intent,
        approvalRequired: true,
        status: "queued",
        attemptCount: 0,
        maxAttempts: 1,
        createdAt: new Date().toISOString()
      };
      // External actions must never run without an explicit approval workflow.
      return queue.insertIfAbsent(normalized);
    },
    async approve(session, taskId) {
      const ownerId = await ownerFor(session);
      if (typeof taskId !== "string" || !/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(taskId))
        throw Error("INVALID_TASK_ID");
      if (typeof queue.approve !== "function") throw Error("APPROVAL_UNAVAILABLE");
      return queue.approve(taskId, ownerId);
    },
    async receipt(session, taskId) {
      const ownerId = await ownerFor(session);
      if (typeof taskId !== "string" || !/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(taskId)) throw Error("INVALID_TASK_ID");
      return queue.get(taskId, ownerId);
    },
    async radar(session, query) {
      const ownerId = await ownerFor(session);
      // Radar reader must enforce this identity in its own DB query as well.
      return radarReader({ownerId, query});
    }
  });
}
