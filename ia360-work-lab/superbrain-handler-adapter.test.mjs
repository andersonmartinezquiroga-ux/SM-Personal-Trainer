import test from "node:test";
import assert from "node:assert/strict";
import { createSuperbrainHandlers } from "./superbrain-handler-adapter.mjs";
import { runOneSuperbrainTask } from "./worker-bridge.mjs";
test("approved Súpercerebro engine returns a saved receipt through existing worker", async () => {
  const saved = new Map();
  let completed;
  const handlers = createSuperbrainHandlers({
    executeSuperbrain: async ({ taskId, ownerId, intent }) => ({ taskId, ownerId, answer: "synthetic:" + intent }),
    saveReceipt: async ({ taskId, ownerId, result }) => {
      saved.set(taskId, { ownerId, result });
      return "synthetic-receipt-" + taskId;
    }
  });
  const task = { id: "synthetic-task", ownerId: "synthetic-owner", intent: "diagnostic", specialist: "superbrain", attemptCount: 1 };
  const queue = {
    claim: async () => task,
    finish: async (worker, id, result, attempt) => { completed = { worker, id, result, attempt }; return true; }
  };
  const response = await runOneSuperbrainTask(queue, handlers, "synthetic-worker");
  assert.equal(response.status, "succeeded");
  assert.equal(response.resultRef, "synthetic-receipt-synthetic-task");
  assert.equal(saved.get(task.id).result.answer, "synthetic:diagnostic");
  assert.equal(completed.attempt, 1);
});
test("missing engine fails closed, without a fabricated receipt", async () => {
  assert.throws(() => createSuperbrainHandlers({ saveReceipt: async () => "x" }), /SUPERBRAIN_EXECUTOR_REQUIRED/);
  assert.throws(() => createSuperbrainHandlers({ executeSuperbrain: async () => "x" }), /RECEIPT_STORE_REQUIRED/);
});
