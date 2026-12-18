// Radar Mundial: isolated, dependency-free contract validation.
// No network calls, credentials, submissions, or database writes.
export const RADAR_CONTRACT_VERSION = 1;
const kinds = new Set(["radar.query", "radar.refresh", "radar.candidacy.prepare", "radar.receipt.verify"]);
export function validateRadarTask(task) {
  if (!task || typeof task !== "object" || Array.isArray(task)) throw new TypeError("task must be an object");
  for (const field of ["id", "ownerId", "kind", "idempotencyKey"]) {
    if (typeof task[field] !== "string" || !task[field].trim()) throw new TypeError(field + " required");
  }
  if (!kinds.has(task.kind)) throw new RangeError("unsupported task kind");
  if (task.version !== RADAR_CONTRACT_VERSION) throw new RangeError("unsupported contract version");
  if (task.kind === "radar.candidacy.prepare" && task.send === true) throw new Error("sending requires a separate authorized workflow");
  return Object.freeze({version: 1, id: task.id, ownerId: task.ownerId, kind: task.kind, idempotencyKey: task.idempotencyKey, status: "pending", createdAt: task.createdAt ?? null});
}
export function validateRadarReceipt(receipt, task) {
  if (!receipt || typeof receipt !== "object") return false;
  return receipt.taskId === task.id && receipt.ownerId === task.ownerId &&
    receipt.idempotencyKey === task.idempotencyKey &&
    typeof receipt.externalReference === "string" && receipt.externalReference.trim().length > 0 &&
    typeof receipt.recordedAt === "string" && !Number.isNaN(Date.parse(receipt.recordedAt));
}
