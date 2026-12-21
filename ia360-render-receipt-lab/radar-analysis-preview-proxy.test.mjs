import {test} from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {analyzeRadarSnapshot} from "./radar-engine-analysis.mjs";
import {previewRadarProxy} from "./radar-analysis-preview-proxy.mjs";
const h=x=>createHash("sha256").update(JSON.stringify(x)).digest("hex");
const summary={schema:1,source:"Airtable",historical_records:2,opportunities_total:3,opportunity_statuses:[{status:"Pendiente respuesta",count:3}],scope:"aggregate_only",individual_receipts_verified:false,dispatchAuthorized:false};
const body=await analyzeRadarSnapshot({state:"complete",summary,snapshot_sha256:h(summary),captured_at:"2026-01-01T00:00:00.000Z"});
const req=(method="GET")=>new Request("https://preview.example/api/radar-analysis",{method,headers:{Authorization:"Bearer ignore-me"}});
const wrap=(p={})=>previewRadarProxy({environment:"preview",getToken:async()=>"test-fixture",...p});
test("delivers an actual two-engine analysis and forwards only platform identity to the pinned reader",async()=>{
 const run=wrap({upstreamFetch:async(url,opts)=>{
  assert.equal(url,"https://sjm-ia360-neon-reader-1612.onrender.com/api/radar-analysis");
  assert.equal(opts.headers.Authorization,"Bearer test-fixture");
  assert.equal(opts.method,"GET");assert.equal(opts.redirect,"error");
  return Response.json(body);
 }});
 const r=await run(req());assert.equal(r.status,200);assert.equal(r.headers.get("cache-control"),"private, no-store");
 assert.deepEqual(await r.json(),body);
});
test("non-preview and write requests do not ask for identity or forward anything",async()=>{
 let calls=0;const fn=async()=>{calls++;};
 assert.equal((await wrap({environment:"production",getToken:fn,upstreamFetch:fn})(req())).status,404);
 assert.equal((await wrap({getToken:fn,upstreamFetch:fn})(req("POST"))).status,405);
 assert.equal(calls,0);
});
test("missing identity, auth rejection, oversized body and invalid proof remain unavailable",async()=>{
 assert.equal((await wrap({getToken:async()=>null,upstreamFetch:()=>assert.fail()})(req())).status,503);
 for(const [input,status] of [[new Response(null,{status:403}),403],[Response.json("A".repeat(20001)),503],[Response.json({...body,analysis_sha256:"0".repeat(64)}),503]]){
  assert.equal((await wrap({upstreamFetch:async()=>input})(req())).status,status);
 }
});