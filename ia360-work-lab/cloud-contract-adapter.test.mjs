import test from "node:test";
import assert from "node:assert/strict";
import {normalizeCloudTask,toCloudStatus} from "./cloud-contract-adapter.mjs";
test("maps cloud leased to brain running",()=>{
 assert.deepEqual(normalizeCloudTask({id:"x",status:"leased",attempt:2}),
 {id:"x",status:"running",originalStatus:"leased",attemptCount:2,needsScheduling:false});
});
test("preserves retry wait as scheduling-required",()=>{
 const t=normalizeCloudTask({id:"x",status:"retry_wait"});
 assert.equal(t.status,"queued");
 assert.equal(t.needsScheduling,true);
 assert.equal(t.originalStatus,"retry_wait");
});
test("maps approval without silently authorizing",()=>{
 assert.equal(normalizeCloudTask({id:"x",status:"approval_required"}).status,"needs_approval");
 assert.equal(toCloudStatus("needs_approval"),"approval_required");
});
test("rejects unknown state",()=>{
 assert.throws(()=>normalizeCloudTask({id:"x",status:"unknown"}),/UNSUPPORTED_CLOUD_STATUS/);
 assert.throws(()=>toCloudStatus("unknown"),/UNSUPPORTED_BRAIN_STATUS/);
});
