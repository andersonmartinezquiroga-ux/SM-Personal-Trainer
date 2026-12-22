/** Fail-closed adapter: SC360 command identity -> existing IA360 task admission contract.
 * No network, worker, secrets, approval or receipt generation here.
 * The authenticated bridge supplies ownerId; never trust owner from payload.
 */
import { createHash } from "node:crypto";

const nonempty = x => typeof x === "string" && x.trim().length > 0;
const canonical = value => {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === "object") return Object.fromEntries(Object.keys(value).sort().map(k => [k, canonical(value[k])]));
  return value;
};
const digest = x => createHash("sha256").update(JSON.stringify(canonical(x))).digest("hex");

export function commandToIA360Task(command) {
  if (!command || !nonempty(command.command_id) || !nonempty(command.correlation_id) ||
      !nonempty(command.actor) || !command.payload || typeof command.payload !== "object" ||
      Array.isArray(command.payload)) throw Error("INVALID_COMMAND");
  if (command.command_id.length > 256 || command.correlation_id.length > 256 || command.actor.length > 256)
    throw Error("INVALID_COMMAND");
  const specialist = command.payload.specialist;
  if (!["kairos", "superbrain"].includes(specialist)) throw Error("SPECIALIST_NOT_ALLOWED");
  const intent = command.payload.intent;
  if (!nonempty(intent) || intent.length > 8000) throw Error("INVALID_INTENT");
  const identity = digest({command_id:command.command_id, actor:command.actor});
  const bytes = identity.slice(0, 32).split("");
  bytes[12] = "4";
  bytes[16] = "8";
  const hex = bytes.join("");
  const id = [hex.slice(0,8),hex.slice(8,12),hex.slice(12,16),hex.slice(16,20),hex.slice(20,32)].join("-");
  const idempotencyHash = digest({command_id:command.command_id, correlation_id:command.correlation_id,
    actor:command.actor, payload:command.payload});
  return Object.freeze({id, idempotencyHash, specialist, intent});
}

/** Only authenticated bridge.submit can persist; never claim a receipt here. */
export async function admitSC360Command(bridge, session, command) {
  if (!bridge || typeof bridge.submit !== "function") throw Error("AUTHENTICATED_BRIDGE_REQUIRED");
  return bridge.submit(session, commandToIA360Task(command));
}
