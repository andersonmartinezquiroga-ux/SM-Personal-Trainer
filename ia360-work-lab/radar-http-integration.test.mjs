import test from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import {once} from "node:events";
import {createIA360ApiHandler} from "./ia360-api-handler.mjs";
import {createIA360Bridge} from "./ia360-integration-bridge.mjs";
import {createRadarReader} from "./radar-reader-adapter.mjs";

test("Radar HTTP route requires session and forwards owner-scoped filters",async()=>{
 const seen=[];
 const radarReader=createRadarReader({readForOwner:async args=>{
  seen.push(args);
  return {records:[{id:"synthetic-1",status:"pending"}],total:1,source:"synthetic"};
 }});
 const queue={insertIfAbsent:async()=>null,get:async()=>null};
 const bridge=createIA360Bridge({queue,radarReader,authenticate:async s=>s});
 const handler=createIA360ApiHandler({bridge,verifySession:async req=>
  req.headers.authorization==="Bearer valid"?{ownerId:"synthetic-owner"}:null});
 const server=http.createServer((req,res)=>{void handler(req,res)});
 server.listen(0,"127.0.0.1");await once(server,"listening");
 const base="http://127.0.0.1:"+server.address().port;
 try{
  const denied=await fetch(base+"/api/ia360/radar");
  assert.equal(denied.status,401);
  const ok=await fetch(base+"/api/ia360/radar?status=pending&limit=10",{headers:{authorization:"Bearer valid"}});
  assert.equal(ok.status,200);
  const data=await ok.json();
  assert.equal(data.result.records[0].id,"synthetic-1");
  assert.deepEqual(seen,[{ownerId:"synthetic-owner",limit:10,offset:0,status:"pending"}]);
 }finally{server.close();await once(server,"close")}
});
