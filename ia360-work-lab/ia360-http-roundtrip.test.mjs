import test from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import {once} from "node:events";
import {createIA360ApiHandler} from "./ia360-api-handler.mjs";
import {createIA360Bridge} from "./ia360-integration-bridge.mjs";

const ID="123e4567-e89b-42d3-a456-426614174000";
test("HTTP submit, explicit owner approval, receipt recovery and isolation",async()=>{
 const tasks=new Map();
 const queue={
  async insertIfAbsent(task){if(!tasks.has(task.id))tasks.set(task.id,task);return {id:task.id,status:tasks.get(task.id).status};},
  async approve(id,owner){const t=tasks.get(id);if(!t||t.ownerId!==owner||!t.approvalRequired)return null;t.approvalRequired=false;return {id,approvalRequired:false};},
  async get(id,owner){const t=tasks.get(id);return t?.ownerId===owner?{id,status:t.status,resultRef:t.resultRef??null}:null;}
 };
 const bridge=createIA360Bridge({queue,radarReader:async()=>({records:[]}),
  authenticate:async session=>({ownerId:session.ownerId})});
 const handler=createIA360ApiHandler({bridge,verifySession:async req=>{
  const token=req.headers.authorization;
  return token==="Bearer owner-a"?{ownerId:"synthetic-owner-a"}:
   token==="Bearer owner-b"?{ownerId:"synthetic-owner-b"}:null;
 }});
 const server=http.createServer((req,res)=>{void handler(req,res);});
 server.listen(0,"127.0.0.1");await once(server,"listening");
 const url="http://127.0.0.1:"+server.address().port;
 async function call(path,method="GET",token="owner-a",body){
  const res=await fetch(url+path,{method,headers:{"authorization":"Bearer "+token,...(body?{"content-type":"application/json"}:{})},body:body?JSON.stringify(body):undefined});
  return {status:res.status,body:await res.json()};
 }
 try{
  const task={id:ID,idempotencyHash:"synthetic-hash",specialist:"kairos",intent:"synthetic"};
  assert.equal((await call("/api/ia360/tasks","POST","owner-a",task)).status,202);
  assert.equal((await call("/api/ia360/tasks/"+ID+"/approve","POST","owner-b")).status,404);
  assert.equal((await call("/api/ia360/tasks/"+ID+"/approve","POST","invalid")).status,401);
  assert.equal((await call("/api/ia360/tasks/"+ID+"/approve","POST","owner-a")).status,200);
  assert.equal((await call("/api/ia360/tasks/"+ID+"/approve","POST","owner-a")).status,404);
  // Simulate a persisted worker result; this is NOT an external Render execution.
  tasks.get(ID).status="succeeded";tasks.get(ID).resultRef="synthetic-receipt";
  assert.equal((await call("/api/ia360/tasks/"+ID,"GET","owner-a")).body.task.resultRef,"synthetic-receipt");
  assert.equal((await call("/api/ia360/tasks/"+ID,"GET","owner-b")).status,404);
 }finally{server.close();await once(server,"close");}
});
