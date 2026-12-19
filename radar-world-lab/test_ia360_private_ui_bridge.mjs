import test from "node:test";
import assert from "node:assert/strict";
import { connectIa360LabOrders } from "./ia360_private_ui_bridge.mjs";

test("UI sends strict Radar contract once and blocks same-intent duplicate", async () => {
  const handlers = new Map();
  const form = {
    elements: { namedItem: () => ({ value: "Revisar Radar Mundial" }) },
    addEventListener: (event, handler) => handlers.set(event, handler),
    removeEventListener: (event) => handlers.delete(event)
  };
  const receiptView = { textContent: "", dataset: {} };
  const sent = [];
  const ui = connectIa360LabOrders({
    gatewayOrigin: "https://private.example.test/",
    getAccessToken: async () => "synthetic-bearer-token-123456",
    form, receiptView,
    fetchImpl: async (_url, options) => {
      sent.push(JSON.parse(options.body));
      return { ok: true, status: 201, json: async () => ({
        id: "00000000-0000-4000-8000-000000000001"
      }) };
    }
  });
  await handlers.get("submit")({ preventDefault() {} });
  assert.equal(sent.length, 1);
  assert.deepEqual(Object.keys(sent[0]).sort(), ["idempotency_key", "intent", "specialist"]);
  assert.equal(sent[0].specialist, "radar");
  assert.ok(sent[0].idempotency_key.length >= 8);
  await handlers.get("submit")({ preventDefault() {} });
  assert.equal(sent.length, 1);
  ui.dispose();
  assert.equal(handlers.size, 0);
});
