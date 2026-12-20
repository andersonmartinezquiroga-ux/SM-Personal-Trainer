import test from "node:test";
import assert from "node:assert/strict";
import {createIA360HttpMount} from "./ia360-server-mount.mjs";

test("requires existing database, authenticated session and Radar reader",()=>{
 const db={query:async()=>({rows:[]})};
 assert.throws(()=>createIA360HttpMount({db:null,verifySession:()=>{},authenticate:()=>{},radarReader:()=>{}}),/DB_CLIENT_REQUIRED/);
 assert.throws(()=>createIA360HttpMount({db,verifySession:null,authenticate:()=>{},radarReader:()=>{}}),/AUTH_REQUIRED/);
 assert.throws(()=>createIA360HttpMount({db,verifySession:()=>{},authenticate:()=>{},radarReader:null}),/RADAR_READER_REQUIRED/);
});
test("passes unrelated existing Render routes through untouched",async()=>{
 const mount=createIA360HttpMount({db:{query:async()=>{throw Error("MUST_NOT_QUERY");}},verifySession:async()=>{throw Error("MUST_NOT_AUTH");},authenticate:async()=>{throw Error("MUST_NOT_AUTH");},radarReader:async()=>{throw Error("MUST_NOT_READ");}});
 for(const url of ["/health","/cloud","/capabilities","/api/ia360evil/tasks"]){
  assert.equal(await mount({url,method:"GET"},{}),false);
 }
});
test("authenticated Radar mount and rejection of missing session",async()=>{
 let reads=0;
 const mount=createIA360HttpMount({
  db:{query:async()=>{throw Error("NO_DB_ACCESS_FOR_RADAR");}},
  verifySession:async req=>req.headers.authorization==="Bearer synthetic-owner"?{ownerId:"synthetic-owner"}:null,
  authenticate:async session=>({ownerId:session.ownerId}),
  radarReader:async({ownerId})=>{reads++;assert.equal(ownerId,"synthetic-owner");return {records:[]};}
 });
 function response(){
  return {status:null,body:null,writeHead(code){this.status=code;},end(data){this.body=JSON.parse(data);}};
 }
 const unauthorized=response();
 assert.equal(await mount({url:"/api/ia360/radar",method:"GET",headers:{}},unauthorized),true);
 assert.equal(unauthorized.status,401);
 assert.equal(reads,0);
 const authorized=response();
 assert.equal(await mount({url:"/api/ia360/radar",method:"GET",headers:{authorization:"Bearer synthetic-owner"}},authorized),true);
 assert.equal(authorized.status,200);
 assert.equal(reads,1);
});
