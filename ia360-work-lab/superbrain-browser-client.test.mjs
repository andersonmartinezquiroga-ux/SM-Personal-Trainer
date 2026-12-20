import test from "node:test";
import assert from "node:assert/strict";
import { createSuperbrainClient, IA360ApiError } from "./superbrain-browser-client.mjs";

const ID = "123e4567-e89b-42d3-a456-426614174000";
const originalFetch = globalThis.fetch;
test("Súpercerebro client submits, approves and retrieves a receipt with same-origin session", async () => {
  const calls = [];
  globalThis.fetch = async (path, options) => {
    calls.push({ path, options });
    return new Response(JSON.stringify({ ok: true, task: { id: ID, status: "queued" } }), {
      status: path.endsWith("/tasks") ? 202 : 200,
      headers: { "content-type": "application/json" }
    });
  };
  try {
    const client = createSuperbrainClient();
    assert.equal((await client.submit({ id: ID, idempotencyHash: "synthetic", intent: "synthetic" })).id, ID);
    assert.equal((await client.receipt(ID)).id, ID);
    assert.equal((await client.approve(ID)).id, ID);
    assert.deepEqual(calls.map(c => c.options.method), ["POST", "GET", "POST"]);
    assert.ok(calls.every(c => c.options.credentials === "same-origin" && c.options.cache === "no-store"));
    assert.equal(JSON.parse(calls[0].options.body).specialist, "superbrain");
    assert.ok(calls.every(c => c.path.startsWith("/api/ia360/")));
  } finally { globalThis.fetch = originalFetch; }
});
test("Súpercerebro client distinguishes expired session from unavailable backend", async () => {
  try {
    const client = createSuperbrainClient();
    globalThis.fetch = async () => new Response(JSON.stringify({ error: "UNAUTHORIZED" }), { status: 401 });
    await assert.rejects(client.receipt(ID), e => e instanceof IA360ApiError && e.status === 401);
    globalThis.fetch = async () => new Response(JSON.stringify({ error: "BACKEND_UNAVAILABLE" }), { status: 503 });
    await assert.rejects(client.receipt(ID), e => e instanceof IA360ApiError && e.status === 503);
    await assert.rejects(client.submit({ id: "invalid", idempotencyHash: "x", intent: "test" }), e => e.status === 400);
  } finally { globalThis.fetch = originalFetch; }
});
