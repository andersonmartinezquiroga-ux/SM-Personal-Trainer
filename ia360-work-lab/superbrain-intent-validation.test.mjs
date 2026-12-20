import test from "node:test";
import assert from "node:assert/strict";
import {createIA360Bridge} from "./ia360-integration-bridge.mjs";

test("Súpercerebro rejects blank and oversized intent before any persistent write", async () => {
  let writes = 0;
  const queue = {
    insertIfAbsent: async task => { writes++; return task; },
    get: async () => null
  };
  const bridge = createIA360Bridge({
    queue,
    authenticate: async () => ({ownerId:"synthetic-owner"}),
    radarReader: async () => null
  });
  const task = {id:"d3c763b2-85ae-4b17-9b21-11884e8f9a01",idempotencyHash:"synthetic-hash",specialist:"superbrain"};
  for (const intent of ["", "  ", "x".repeat(8001), null, {}]) {
    await assert.rejects(bridge.submit({session:"synthetic"}, {...task,intent}), /INVALID_TASK/);
  }
  assert.equal(writes, 0);
  const saved = await bridge.submit({session:"synthetic"}, {...task,intent:"diagnostic"});
  assert.equal(saved.ownerId, "synthetic-owner");
  assert.equal(writes, 1);
});
