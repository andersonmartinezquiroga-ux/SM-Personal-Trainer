import test from "node:test";
import assert from "node:assert/strict";
import {createExecutorHealthHandler} from "./executor-health-bridge.mjs";
test("rejects unknown or insecure executor origins",()=>{
 for(const baseUrl of ["http://sjm-playwright-executor.onrender.com",
 "https://example.com","https://sjm-playwright-executor.onrender.com.evil.com",
 "https://sjm-playwright-executor.onrender.com/path"]){
  assert.throws(()=>createExecutorHealthHandler({baseUrl,fetchImpl:async()=>({})}),/EXECUTOR_ORIGIN_NOT_ALLOWED/);
 }
});
test("uses read-only GET and never claims persisted receipt",async()=>{
 let request;
 const handler=createExecutorHealthHandler({
 baseUrl:"https://sjm-playwright-executor.onrender.com",
 fetchImpl:async(url,options)=>{request={url,options};return {ok:true,json:async()=>({status:"ok"})};}
 });
 const result=await handler({id:"synthetic",ownerId:"synthetic"});
 assert.equal(request.options.method,"GET");
 assert.equal(request.url,"https://sjm-playwright-executor.onrender.com/healthz");
 assert.equal(request.options.redirect,"error");
 assert.equal(result.receiptPersisted,false);
});
test("refuses HTTP failures",async()=>{
 const handler=createExecutorHealthHandler({
 baseUrl:"https://sjm-playwright-executor.onrender.com",
 fetchImpl:async()=>({ok:false,status:503})});
 await assert.rejects(()=>handler({id:"synthetic",ownerId:"synthetic"}),/EXECUTOR_HEALTH_HTTP_ERROR/);
});
