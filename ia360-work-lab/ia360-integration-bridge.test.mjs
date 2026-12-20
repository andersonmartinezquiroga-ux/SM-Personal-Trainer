import assert from "node:assert/strict";
import {test} from "node:test";
import {createIA360Bridge} from "./ia360-integration-bridge.mjs";

test("IA360 sends Kairós task with authenticated owner and retrieves receipt", async () => {
 const saved=new Map();
 const queue={
  async insertIfAbsent(t){saved.set(t.id,t);return {id:t.id,status:"queued"};},
  async get(id,owner){const t=saved.get(id);return t?.ownerId===owner?{id,status:"queued"}:null;}
 };
 const bridge=createIA360Bridge({
  queue,radarReader:async ({ownerId})=>({ownerId,records:[]}),
  authenticate:async session=>session==="owner-token"?{ownerId:"synthetic-owner-a"}:session==="other-token"?{ownerId:"synthetic-owner-b"}:null
 });
 const task={id:"test-task",idempotencyHash:"test-hash",specialist:"kairos",intent:"synthetic",ownerId:"synthetic-owner-b"};
 assert.deepEqual(await bridge.submit("owner-token",task),{id:"test-task",status:"queued"});
 assert.equal(saved.get("test-task").ownerId,"synthetic-owner-a");
 assert.deepEqual(await bridge.receipt("owner-token","test-task"),{id:"test-task",status:"queued"});
 assert.equal(await bridge.receipt("other-token","test-task"),null);
 await assert.rejects(()=>bridge.submit("invalid-token",task),/UNAUTHORIZED/);
 await assert.rejects(()=>bridge.submit("owner-token",{...task,specialist:"unapproved"}),/SPECIALIST_NOT_ALLOWED/);
 assert.deepEqual(await bridge.radar("owner-token",{}),{ownerId:"synthetic-owner-a",records:[]});
});
