import test from "node:test";
import assert from "node:assert/strict";
import {assessRenderWorkerReadiness} from "./render-worker-readiness.mjs";
const required=["IA360_SUPERBRAIN_LAB_DATABASE_URL","IA360_SUPERBRAIN_LAB_BRANCH",
 "IA360_SUPERBRAIN_LAB_ENABLED","IA360_SUPERBRAIN_LAB_WORKER_APPROVED"];
test("existing Render service is blocked without lab-specific credentials and gates",()=>{
 const report=assessRenderWorkerReadiness({
  service:{plan:"free",runtime:"node",autoDeploy:false},
  environmentKeys:["DATABASE_URL","KAIROS_EXPIRES_MS"]
 });
 assert.equal(report.readyForManualReview,false);
 assert.ok(report.blockers.includes("MISSING_IA360_SUPERBRAIN_LAB_DATABASE_URL"));
 assert.equal(report.deployPerformed,false);
});
test("readiness does not claim branch verification or deployment",()=>{
 const report=assessRenderWorkerReadiness({
  service:{plan:"free",runtime:"node",autoDeploy:false},environmentKeys:required
 });
 assert.equal(report.readyForManualReview,true);
 assert.equal(report.requiresBranchVerification,true);
 assert.equal(report.requiresWritePrivilegeVerification,true);
 assert.equal(report.requiresReviewedHandlers,true);
 assert.equal(report.deployPerformed,false);
});
test("nonfree, wrong runtime or autodeploy are blocked",()=>{
 const report=assessRenderWorkerReadiness({
  service:{plan:"starter",runtime:"docker",autoDeploy:true},environmentKeys:required
 });
 assert.deepEqual(report.blockers.slice(0,3),["NON_FREE_PLAN","NODE_RUNTIME_REQUIRED","AUTO_DEPLOY_MUST_BE_OFF"]);
});
