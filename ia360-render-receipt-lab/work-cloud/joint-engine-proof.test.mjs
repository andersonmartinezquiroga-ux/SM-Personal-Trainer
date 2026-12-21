import test from "node:test";
import assert from "node:assert/strict";
import {runJointEngines,decodeJointReceipt,jointOwner,jointIntent} from "./joint-engine-proof.mjs";
const id="123e4567-e89b-42d3-a456-426614174000";
test("original Kairós planner and Python Súpercerebro motor run jointly and preserve content",async()=>{
 const {resultRef}=await runJointEngines({id,ownerId:jointOwner,intent:jointIntent});
 const data=decodeJointReceipt(resultRef,id,jointOwner);
 assert.deepEqual(data.kairos.initial,["csv-analysis"]);
 assert.deepEqual(data.kairos.dependencyReleased,["receipt-check"]);
 assert.deepEqual(data.kairos.closed,["csv-analysis","receipt-check"]);
 assert.equal(data.kairos.dispatchAuthorized,false);
 assert.equal(data.superbrain.report.rows,4);
 assert.equal(data.superbrain.report.columns[1].sum,"28");
 assert.equal(data.superbrain.report.columns[2].sum,"4");
 assert.equal(data.synthetic,true);
 assert.throws(()=>decodeJointReceipt(resultRef,id,"intruder"));
 assert.throws(()=>decodeJointReceipt(resultRef.replace(/.$/,"!"),id,jointOwner));
});
test("foreign scope and expired authorization cannot run either motor",async()=>{
 await assert.rejects(()=>runJointEngines({id,ownerId:"other",intent:jointIntent}),/JOINT_SCOPE_DENIED/);
 await assert.rejects(()=>runJointEngines({id,ownerId:jointOwner,intent:"real order"}),/JOINT_SCOPE_DENIED/);
 await assert.rejects(()=>runJointEngines({id,ownerId:jointOwner,intent:jointIntent,valid:()=>false}),/JOINT_SCOPE_DENIED/);
});
