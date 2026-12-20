import test from "node:test";
import assert from "node:assert/strict";
import { createConnectedIA360Handler } from "./ia360-connected-handler.mjs";
const endpoint="https://example.supabase.co/functions/v1/sjm_radar_floot_read_v1";
function setup({session={user:"owner-1"},upstreamStatus=200,upstreamData={ok:true,records:[{id:1}]}}={}){
 let calls=0, sent;
 const handler=createConnectedIA360Handler({
  queue:{insertIfAbsent:async()=>null,get:async()=>null},
  verifySession:async()=>session,
  authenticate:async s=>({ownerId:s.user}),
  resolveOwnerEmail:async id=>{assert.equal(id,"owner-1");return "owner@example.com";},
  radarEndpoint:endpoint,radarBridgeSecret:"server-secret",
  fetchImpl:async(url,opts)=>{calls++;sent={url,opts};return {ok:upstreamStatus===200,status:upstreamStatus,json:async()=>upstreamData};}
 });
 return {handler,get calls(){return calls},get sent(){return sent}};
}
async function request(handler,path="/api/ia360/radar?page=2"){
 let status,payload;
 await handler({url:path,method:"GET"},{writeHead:s=>{status=s},end:body=>{payload=JSON.parse(body)}});
 return {status,payload};
}
test("reads owner-scoped Supabase Radar and keeps bridge secret server-only",async()=>{
 const app=setup();
 const {status,payload}=await request(app.handler);
 assert.equal(status,200);assert.equal(payload.result.records[0].id,1);
 assert.equal(JSON.parse(app.sent.opts.body).email,"owner@example.com");
 assert.equal(JSON.parse(app.sent.opts.body).page,2);
 assert.equal(app.sent.opts.headers["x-sjm-bridge-secret"],"server-secret");
 assert.equal(JSON.stringify(payload).includes("server-secret"),false);
});
test("rejects missing session without calling Supabase",async()=>{
 const app=setup({session:null});
 const {status}=await request(app.handler);
 assert.equal(status,401);assert.equal(app.calls,0);
});
test("upstream denied identity yields 401, not a fabricated Radar success",async()=>{
 const app=setup({upstreamStatus:403});
 const {status,payload}=await request(app.handler);
 assert.equal(status,401);assert.equal(payload.ok,false);
});
test("upstream failure yields 503, not empty records",async()=>{
 const app=setup({upstreamStatus:503});
 const {status,payload}=await request(app.handler);
 assert.equal(status,503);assert.equal(payload.error,"BACKEND_UNAVAILABLE");
});
test("upstream invalid response fails closed",async()=>{
 const app=setup({upstreamData:{ok:false,records:[]}});
 const {status}=await request(app.handler);
 assert.equal(status,503);
});
