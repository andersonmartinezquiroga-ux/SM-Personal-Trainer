import assert from "node:assert/strict";
import {test} from "node:test";
import {createIA360Bridge} from "./ia360-integration-bridge.mjs";

test("IA360 sends Kairós task with authenticated owner and retrieves receipt", async () => {
 const saved=new Map();
 const queue={
  async insertIfAbsent(t){saved.set(t.id,t);return {id:t.id,status:"queued"};},
  async approve(id,owner){const t=saved.get(id);if(!t||t.ownerId!==owner||!t.approvalRequired)return null;t.approvalRequired=false;return {id,ownerId:owner,approvalRequired:false};},
  async get(id,owner){const t=saved.get(id);return t?.ownerId===owner?{id,status:"queued"}:null;}
 };
 const bridge=createIA360Bridge({
  queue,radarReader:async ({ownerId})=>({ownerId,records:[]}),
  authenticate:async session=>session==="owner-token"?{ownerId:"synthetic-owner-a"}:session==="other-token"?{ownerId:"synthetic-owner-b"}:null
 });
 const task={id:"123e4567-e89b-42d3-a456-426614174000",idempotencyHash:"test-hash",specialist:"kairos",intent:"synthetic",ownerId:"synthetic-owner-b"};
 assert.deepEqual(await bridge.submit("owner-token",task),{id:"123e4567-e89b-42d3-a456-426614174000",status:"queued"});
 assert.equal(saved.get("123e4567-e89b-42d3-a456-426614174000").ownerId,"synthetic-owner-a");
 assert.deepEqual(await bridge.receipt("owner-token","123e4567-e89b-42d3-a456-426614174000"),{id:"123e4567-e89b-42d3-a456-426614174000",status:"queued"});
 assert.equal(await bridge.approve("other-token",task.id),null);
 assert.deepEqual(await bridge.approve("owner-token",task.id),{id:task.id,ownerId:"synthetic-owner-a",approvalRequired:false});
 assert.equal(await bridge.approve("owner-token",task.id),null);
 assert.equal(await bridge.receipt("other-token","123e4567-e89b-42d3-a456-426614174000"),null);
 await assert.rejects(()=>bridge.submit("invalid-token",task),/UNAUTHORIZED/);
 await assert.rejects(()=>bridge.submit("owner-token",{...task,specialist:"unapproved"}),/SPECIALIST_NOT_ALLOWED/);
 assert.deepEqual(await bridge.radar("owner-token",{}),{ownerId:"synthetic-owner-a",records:[]});
});
