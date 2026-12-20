import test from "node:test";
import assert from "node:assert/strict";
import {mapRadarAirtableRecord,createAirtableRadarReadForOwner} from "./radar-airtable-source.mjs";
test("maps real Airtable field IDs and select labels",()=>{
 const record={id:"recExample",cellValuesByFieldId:{
  fldXF3DK8zlKXGK9q:"radar:example",
  fldP6KfipvSdpEKZA:{id:"selExample",name:"Consulta enviada"},
  fldozeTzV2IYEct05:"Organización de prueba"
 }};
 const mapped=mapRadarAirtableRecord(record);
 assert.equal(mapped.key,"radar:example");
 assert.equal(mapped.status,"Consulta enviada");
 assert.equal(mapped.organization,"Organización de prueba");
});
test("denies unauthorised owners before fetching upstream",async()=>{
 let calls=0;
 const reader=createAirtableRadarReadForOwner({
  authorizeOwner:async owner=>owner==="allowed",
  listRecords:async()=>{calls++;return []}
 });
 await assert.rejects(()=>reader({ownerId:"unknown"}),/UNAUTHORIZED/);
 assert.equal(calls,0);
});
test("filters Airtable single-select statuses",async()=>{
 const reader=createAirtableRadarReadForOwner({
  authorizeOwner:async()=>true,
  listRecords:async()=>[
   {id:"recA",cellValuesByFieldId:{fldP6KfipvSdpEKZA:{name:"Consulta enviada"}}},
   {id:"recB",cellValuesByFieldId:{fldP6KfipvSdpEKZA:{name:"Bloqueada"}}}
  ]
 });
 const result=await reader({ownerId:"allowed",limit:10,offset:0,status:"consulta enviada"});
 assert.equal(result.total,1);
 assert.equal(result.records[0].id,"recA");
});
