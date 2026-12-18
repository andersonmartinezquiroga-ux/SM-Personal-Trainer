import test from "node:test";
import assert from "node:assert/strict";
import {inspectSuperbrainStore} from "./store-diagnostic.mjs";
test("missing lab table is reported without modifying database",async()=>{
 const queries=[];
 const db={async query(q){queries.push(q);return {rows:[{table_name:null}]};}};
 assert.deepEqual(await inspectSuperbrainStore(db),{ready:false,reason:"LAB_TABLE_MISSING"});
 assert.equal(queries.length,1);
 assert.match(queries[0],/^SELECT/);
});
test("returns counts and expired leases without user data",async()=>{
 const responses=[{rows:[{table_name:"ia360_superbrain_tasks_lab"}]},
 {rows:[{status:"queued",total:3},{status:"running",total:1}]},
 {rows:[{total:1}]}];
 const db={async query(){return responses.shift();}};
 assert.deepEqual(await inspectSuperbrainStore(db),{
  ready:true,byStatus:{queued:3,running:1},expiredLeases:1});
});
