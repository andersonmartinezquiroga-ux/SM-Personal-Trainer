/** Laboratory-only adapter: bind an existing, reviewed Súpercerebro engine to the
 * existing worker queue. This does NOT provision an engine or deploy an API.
 * No arbitrary eval, shell commands, remote URLs, or client-selected handlers.
 */
export function createSuperbrainHandlers({ executeSuperbrain, saveReceipt }) {
  if (typeof executeSuperbrain !== "function") throw Error("SUPERBRAIN_EXECUTOR_REQUIRED");
  if (typeof saveReceipt !== "function") throw Error("RECEIPT_STORE_REQUIRED");
  return Object.freeze({
    async superbrain({ id, ownerId, intent, heartbeat, isLeaseLost }) {
      if (typeof id !== "string" || typeof ownerId !== "string" || !ownerId.trim())
        throw Error("INVALID_IDENTITY");
      if (typeof isLeaseLost === "function" && isLeaseLost()) throw Error("LEASE_LOST");
      if (typeof heartbeat === "function") await heartbeat();
      const result = await executeSuperbrain({ taskId: id, ownerId, intent });
      if (typeof isLeaseLost === "function" && isLeaseLost()) throw Error("LEASE_LOST");
      // Save the actual result through the existing persistent receipt store.
      const resultRef = await saveReceipt({ taskId: id, ownerId, result });
      if (typeof resultRef !== "string" || !resultRef.trim()) throw Error("RECEIPT_REQUIRED");
      return { resultRef };
    }
  });
}
