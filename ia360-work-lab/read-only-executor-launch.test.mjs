import test from "node:test";
import assert from "node:assert/strict";
import {checkExistingExecutorAndNeon} from "./read-only-executor-launch.mjs";
test("independent health and Neon checks do not launch worker",async()=>{
 let called=0;
 const report=await checkExistingExecutorAndNeon({
  preflight:async()=>({ok:true,ready:true}),
  fetchImpl:async(url,options)=>{
   called++;
   assert.equal(url,"https://sjm-playwright-executor.onrender.com/healthz");
   assert.equal(options.method,"GET");
   return {ok:true,json:async()=>({status:"ready"})};
  }
 });
 assert.equal(report.neon.ok,true);
 assert.equal(report.executor.reachable,true);
 assert.equal(report.workerStarted,false);
 assert.equal(report.externalActions,false);
 assert.equal(called,1);
});
test("health failure is sanitized and does not alter Neon status",async()=>{
 const report=await checkExistingExecutorAndNeon({
  preflight:async()=>({ok:false,code:"LAB_CONNECTION_NOT_CONFIGURED"}),
  fetchImpl:async()=>{throw Error("secret connection failure");}
 });
 assert.equal(report.neon.ok,false);
 assert.equal(report.executor.code,"EXECUTOR_UNAVAILABLE");
 assert.equal(JSON.stringify(report).includes("secret"),false);
});
