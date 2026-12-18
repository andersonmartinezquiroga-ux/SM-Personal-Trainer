import test from "node:test";
import assert from "node:assert/strict";
import {normalizeCloudTask,toCloudStatus} from "./cloud-contract-adapter.mjs";
test("leased tasks are not executable",()=>{
 assert.deepEqual(normalizeCloudTask({id:"x",status:"leased",attempt:2}),
 {id:"x",status:"running",originalStatus:"leased",attemptCount:2,needsScheduling:false,executable:false});
});
test("retry wait is never confused with queued execution",()=>{
 const task=normalizeCloudTask({id:"x",status:"retry_wait"});
 assert.equal(task.status,"retry_wait");
 assert.equal(task.needsScheduling,true);
 assert.equal(task.executable,false);
 assert.equal(toCloudStatus(task.status),"retry_wait");
});
test("approval required is not executable",()=>{
 const task=normalizeCloudTask({id:"x",status:"approval_required"});
 assert.equal(task.status,"needs_approval");
 assert.equal(task.executable,false);
 assert.equal(toCloudStatus(task.status),"approval_required");
});
test("only queued state is eligible for worker",()=>{
 assert.equal(normalizeCloudTask({id:"x",status:"queued"}).executable,true);
 assert.equal(normalizeCloudTask({id:"x",status:"succeeded"}).executable,false);
});
test("rejects unsupported status and invalid attempts",()=>{
 assert.throws(()=>normalizeCloudTask({id:"x",status:"unknown"}),/UNSUPPORTED_CLOUD_STATUS/);
 assert.throws(()=>toCloudStatus("unknown"),/UNSUPPORTED_BRAIN_STATUS/);
 for(const attempt of [-1,1.2,"2",NaN])assert.throws(()=>normalizeCloudTask({id:"x",status:"queued",attempt}),/INVALID_ATTEMPT/);
});
