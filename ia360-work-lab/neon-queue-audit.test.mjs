import test from "node:test";
import assert from "node:assert/strict";
import {auditSuperbrainQueue} from "./neon-queue-audit.mjs";

test("queue audit uses SELECT only and returns safe aggregate diagnostics",async()=>{
 const sql=[];
 const db={query:async statement=>{
  sql.push(statement);
  if(statement.includes("to_regclass"))return {rows:[{database_name:"neondb",queue_table:"ia360_superbrain_tasks_lab"}]};
  if(statement.includes("GROUP BY status"))return {rows:[{status:"queued",count:2}]};
  return {rows:[{count:0}]};
 }};
 const result=await auditSuperbrainQueue(db);
 assert.deepEqual(result.counts,[{status:"queued",count:2}]);
 assert.equal(result.invalidRunningLeases,0);
 assert.equal(result.expiredRunningLeases,0);
 assert.equal(result.readOnly,true);
 assert.equal(sql.length,4);
 for(const statement of sql)assert.match(statement.trim(),/^SELECT\b/i);
});

test("queue audit fails closed when laboratory table is absent",async()=>{
 let calls=0;
 const db={query:async()=>{calls++;return {rows:[{database_name:"neondb",queue_table:null}]};}};
 await assert.rejects(()=>auditSuperbrainQueue(db),/LAB_TABLE_MISSING/);
 assert.equal(calls,1);
});
