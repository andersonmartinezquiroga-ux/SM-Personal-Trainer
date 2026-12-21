import {test} from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {analyzeRadarSnapshot,verifySnapshot} from "./radar-engine-analysis.mjs";
const sha=s=>createHash("sha256").update(JSON.stringify(s)).digest("hex");
const summary={schema:1,source:"Airtable",historical_records:5,opportunities_total:12,opportunity_statuses:[{status:"Respuesta recibida",count:2},{status:"Pendiente respuesta",count:10}],scope:"aggregate_only",individual_receipts_verified:false,dispatchAuthorized:false};
const snapshot={state:"complete",summary,snapshot_sha256:sha(summary),captured_at:"2026-01-01T00:00:00.000Z"};
test("existing motors verify aggregate, close dependencies, return stable derived receipt",async()=>{
 const result=await analyzeRadarSnapshot(snapshot);
 assert.equal(result.receipt.report.columns[1].sum,"12");
 assert.deepEqual(result.receipt.kairos.closed,["radar-analyze","radar-check"]);
 assert.equal(result.analysis_sha256,sha(result.receipt));
 assert.equal(result.receipt.historical_records,5);
 assert.equal(result.receipt.individual_receipts_verified,false);
 assert.equal(result.receipt.externalSubmission,false);
});
test("reject changed hash, duplicate status, forged verified acuses, invalid totals, future capture",async()=>{
 const bads=[{...snapshot,snapshot_sha256:"0".repeat(64)},{...snapshot,captured_at:"2099-01-01T00:00:00Z"}];
 for(const s of [{...summary,individual_receipts_verified:true},{...summary,opportunities_total:13},{...summary,opportunity_statuses:[{status:"Pendiente respuesta",count:6},{status:"Pendiente respuesta",count:6}]}])bads.push({...snapshot,summary:s,snapshot_sha256:sha(s)});
 for(const b of bads)await assert.rejects(()=>analyzeRadarSnapshot(b),/SNAPSHOT_UNVERIFIED/);
});
