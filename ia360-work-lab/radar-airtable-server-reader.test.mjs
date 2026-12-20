import test from "node:test";
import assert from "node:assert/strict";
import {createServerAirtableRadarReader} from "./radar-airtable-server-reader.mjs";

test("private Airtable reader fetches multiple pages and filters status",async()=>{
 const offsets=[];let authSeen=true;
 const reader=createServerAirtableRadarReader({
  token:"synthetic-test-token",
  authorizeOwner:async id=>id==="synthetic-owner",
  fetchImpl:async (url,options)=>{
   authSeen&&=options.headers.authorization==="Bearer synthetic-test-token";
   const offset=url.searchParams.get("offset");offsets.push(offset);
   return {ok:true,json:async()=>offset?
    {records:[{id:"rec2",fields:{"Estado":{name:"Bloqueada"}}}]}:
    {records:[{id:"rec1",fields:{"Estado":{name:"Consulta enviada"}}}],offset:"next-page"}};
  }
 });
 const result=await reader({ownerId:"synthetic-owner",query:{status:"Consulta enviada"}});
 assert.deepEqual(offsets,[null,"next-page"]);
 assert.equal(authSeen,true);
 assert.equal(result.total,1);
 assert.equal(result.records[0].id,"rec1");
});
test("unauthorized owner cannot make network requests",async()=>{
 let requests=0;
 const reader=createServerAirtableRadarReader({
  token:"synthetic-test-token",authorizeOwner:async()=>false,
  fetchImpl:async()=>{requests++;throw Error("SHOULD_NOT_FETCH")}
 });
 await assert.rejects(()=>reader({ownerId:"unknown",query:{}}),/UNAUTHORIZED/);
 assert.equal(requests,0);
});
test("reader fails closed without server credential",()=>{
 assert.throws(()=>createServerAirtableRadarReader({token:"",authorizeOwner:async()=>true}),/RADAR_AIRTABLE_TOKEN_UNAVAILABLE/);
});
