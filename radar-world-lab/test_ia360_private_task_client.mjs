import test from "node:test";
import assert from "node:assert/strict";
import { makeLabTaskClient } from "./ia360_private_task_client.mjs";

const id = "00000000-0000-4000-8000-000000000001";
const token = "synthetic-bearer-token-123456";

test("missing session never calls gateway", async () => {
  let calls = 0;
  const client = makeLabTaskClient({
    gatewayOrigin: "https://private.example.test/",
    getAccessToken: async () => null,
    fetchImpl: async () => { calls++; throw Error("must not run"); }
  });
  assert.equal((await client.submit({ intent: "test" })).status, 401);
  assert.equal(calls, 0);
});

test("POST once; receipt is read-only GET", async () => {
  const calls = [];
  const client = makeLabTaskClient({
    gatewayOrigin: "https://private.example.test/",
    getAccessToken: async () => token,
    fetchImpl: async (url, options) => {
      calls.push({ url, options });
      return { ok: true, status: options.method === "POST" ? 201 : 200,
        json: async () => ({ id, resubmit: false }) };
    }
  });
  assert.equal((await client.submit({ intent: "test" })).status, 201);
  assert.equal((await client.receipt(id)).status, 200);
  assert.deepEqual(calls.map(x => x.options.method), ["POST", "GET"]);
  assert.equal(calls[0].options.headers.Authorization, "Bearer " + token);
  assert.equal(calls[0].options.credentials, "omit");
  assert.equal(calls[0].options.headers["Content-Type"], "application/json");
  assert.equal(calls[1].options.body, undefined);
});

test("ambiguous network failure never retries POST", async () => {
  let attempts = 0;
  const client = makeLabTaskClient({
    gatewayOrigin: "https://private.example.test/",
    getAccessToken: async () => token,
    fetchImpl: async () => { attempts++; throw Error("network"); }
  });
  const result = await client.submit({ intent: "test" });
  assert.equal(result.status, 503);
  assert.equal(result.resubmit, false);
  assert.equal(attempts, 1);
});

test("invalid receipt ID and insecure host rejected", async () => {
  assert.throws(() => makeLabTaskClient({
    gatewayOrigin: "http://private.example.test/",
    getAccessToken: async () => token
  }));
  const client = makeLabTaskClient({
    gatewayOrigin: "https://private.example.test/",
    getAccessToken: async () => token,
    fetchImpl: async () => { throw Error("must not run"); }
  });
  assert.equal((await client.receipt("../other")).status, 400);
});
