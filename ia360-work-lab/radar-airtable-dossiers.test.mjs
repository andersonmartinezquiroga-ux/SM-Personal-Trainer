import test from "node:test";
import assert from "node:assert/strict";
import {mapRadarDossier,RADAR_DOSSIERS_AIRTABLE_SOURCE} from "./radar-airtable-dossiers.mjs";
test("historical dossier maps verified Airtable field IDs without claiming submission",()=>{
 const item=mapRadarDossier({id:"recSynthetic",cellValuesByFieldId:{
  fldFcQhCjvFtJZyXm:"HP-085",
  fldTkFZG2lyS1rQvY:"HISTÓRICO · NO REVALIDADO",
  fldrLo8hJODCGCL5b:"no enviado"
 }});
 assert.equal(item.historicalId,"HP-085");
 assert.equal(item.documentedStatus,"HISTÓRICO · NO REVALIDADO");
 assert.equal(item.isApplicationConfirmed,false);
 assert.equal(item.history,"no enviado");
 assert.equal(RADAR_DOSSIERS_AIRTABLE_SOURCE.tableId,"tblsn4KIMks31nxZr");
});
