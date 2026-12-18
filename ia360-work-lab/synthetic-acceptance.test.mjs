import test from "node:test";
import assert from "node:assert/strict";
import {runSyntheticAcceptance} from "./synthetic-acceptance.mjs";
test("refuses non-synthetic owner before writing",async()=>{
 let queries=0;
 await assert.rejects(()=>runSyntheticAcceptance({
  db:{query:async()=>{queries++;return {rows:[]};}},
  ownerId:"real-user",handlers:{kairos:async()=>({resultRef:"receipt"})}
 }),/SYNTHETIC_OWNER_REQUIRED/);
 assert.equal(queries,0);
});
test("refuses missing reviewed synthetic handler",async()=>{
 await assert.rejects(()=>runSyntheticAcceptance({
  db:{query:async()=>({rows:[]})},handlers:{}
 }),/SYNTHETIC_HANDLER_REQUIRED/);
});
