import test from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import {once} from "node:events";
import {createIA360RadarServer} from "./ia360-radar-server.mjs";
test("IA360 HTTP to authenticated Airtable reader end-to-end synthetic",async()=>{
 let calls=0;
 const handler=createIA360RadarServer({
  queue:{insertIfAbsent:async()=>null,get:async()=>null},
  airtableToken:"synthetic-token",
  verifySession:async req=>req.headers.authorization==="Bearer owner"?{ownerId:"owner-1"}:null,
  authenticate:async session=>session,
  authorizeRadarOwner:async owner=>owner==="owner-1",
  fetchImpl:async()=>{
   calls++;
   return {ok:true,json:async()=>({records:[{id:"recExample",cellValuesByFieldId:{
    fldP6KfipvSdpEKZA:{name:"Consulta enviada"},fldozeTzV2IYEct05:"SJM Test"
   }}]})};
  }
 });
 const server=http.createServer((req,res)=>{void handler(req,res)});
 server.listen(0,"127.0.0.1");await once(server,"listening");
 const url="http://127.0.0.1:"+server.address().port+"/api/ia360/radar";
 try{
  const unauthorized=await fetch(url);
  assert.equal(unauthorized.status,401);
  assert.equal(calls,0);
  const ok=await fetch(url+"?status=Consulta%20enviada",{headers:{authorization:"Bearer owner"}});
  assert.equal(ok.status,200);
  const data=await ok.json();
  assert.equal(data.result.total,1);
  assert.equal(data.result.records[0].organization,"SJM Test");
  assert.equal(calls,1);
 }finally{server.close();await once(server,"close")}
});
