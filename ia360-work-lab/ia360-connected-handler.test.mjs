import test from "node:test";
import assert from "node:assert/strict";
import { createConnectedIA360Handler } from "./ia360-connected-handler.mjs";
const endpoint="https://example.supabase.co/functions/v1/sjm_radar_floot_read_v1";
test("authenticates owner and reads existing Supabase Radar without leaking secret",async()=>{
 let sent;
 const handler=createConnectedIA360Handler({
  queue:{insertIfAbsent:async()=>null,get:async()=>null},
  verifySession:async()=>({user:"owner-1"}),
  authenticate:async()=>({ownerId:"owner-1"}),
  resolveOwnerEmail:async id=>{assert.equal(id,"owner-1");return "owner@example.com";},
  radarEndpoint:endpoint,radarBridgeSecret:"server-secret",
  fetchImpl:async(url,opts)=>{sent={url,opts};return {ok:true,status:200,json:async()=>({ok:true,records:[{id:1}]})};}
 });
 const req={url:"/api/ia360/radar?page=2",method:"GET"};
 let status,payload;
 await handler(req,{writeHead:(s)=>{status=s},end:(body)=>{payload=JSON.parse(body)}});
 assert.equal(status,200);
 assert.equal(payload.result.records[0].id,1);
 assert.equal(JSON.parse(sent.opts.body).email,"owner@example.com");
 assert.equal(JSON.parse(sent.opts.body).page,2);
 assert.equal(sent.opts.headers["x-sjm-bridge-secret"],"server-secret");
 assert.equal(JSON.stringify(payload).includes("server-secret"),false);
});
test("rejects missing session before database call",async()=>{
 let called=false,status;
 const handler=createConnectedIA360Handler({
  queue:{insertIfAbsent:async()=>null,get:async()=>null},
  verifySession:async()=>null,authenticate:async()=>({ownerId:"x"}),
  resolveOwnerEmail:async()=>{called=true;return "x@example.com"},
  radarEndpoint:endpoint,radarBridgeSecret:"secret",
  fetchImpl:async()=>{called=true;throw Error("should not call")}
 });
 await handler({url:"/api/ia360/radar",method:"GET"},{writeHead:s=>{status=s},end:()=>{}});
 assert.equal(status,401);assert.equal(called,false);
});
