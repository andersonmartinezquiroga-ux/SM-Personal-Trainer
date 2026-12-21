import {test} from "node:test";
import assert from "node:assert/strict";
import {createHash, webcrypto} from "node:crypto";
import {analyzeRadarSnapshot} from "./radar-engine-analysis.mjs";
import {radarAnalysisCard} from "./radar-analysis-card.mjs";
const digest = x => createHash("sha256").update(JSON.stringify(x)).digest("hex");
const summary={schema:1,source:"Airtable",historical_records:5,opportunities_total:12,opportunity_statuses:[{status:"Respuesta recibida",count:2},{status:"Pendiente respuesta",count:10}],scope:"aggregate_only",individual_receipts_verified:false,dispatchAuthorized:false};
const snapshot={state:"complete",summary,snapshot_sha256:digest(summary),captured_at:"2026-01-01T00:00:00.000Z"};
const result = await analyzeRadarSnapshot(snapshot);
const card=(payload=result,id=snapshot.snapshot_sha256)=>radarAnalysisCard(payload,id,webcrypto.subtle);
test("renders the result from both original engines for the same copy",async()=>{
  const value=await card();
  assert.equal(value.opportunities,12);
  assert.equal(value.historical,5);
  assert.equal(value.analysisId,result.analysis_sha256);
  assert.match(value.limitation,/No es una búsqueda nueva/);
});
test("rejects a result belonging to a different or missing copy",async()=>{
  await assert.rejects(card(result,"ab".repeat(32)),/UNVERIFIED/);
  await assert.rejects(card(result,""),/UNVERIFIED/);
});
test("rejects incomplete, modified, or misleading receipts",async()=>{
  await assert.rejects(card({state:"pending"}),/UNVERIFIED/);
  await assert.rejects(card({...result,receipt:{...result.receipt,opportunities_total:999}}),/UNVERIFIED/);
  for(const change of [{externalSubmission:true},{individual_receipts_verified:true},{kairos:{closed:["radar-analyze"],dispatchAuthorized:false}}]){
    const receipt={...result.receipt,...change};
    await assert.rejects(card({...result,receipt,analysis_sha256:digest(receipt)}),/UNVERIFIED/);
  }
});
