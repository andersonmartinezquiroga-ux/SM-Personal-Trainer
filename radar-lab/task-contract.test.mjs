import assert from "node:assert/strict";
import test from "node:test";
import { validateRadarTask, validateRadarReceipt } from "./task-contract.mjs";
const base = {version:1,id:"synthetic-1",ownerId:"user-a",kind:"radar.query",idempotencyKey:"key-1"};
test("valid task is pending and owner-scoped",()=>{const t=validateRadarTask(base);assert.equal(t.status,"pending");assert.equal(t.ownerId,"user-a");});
test("unknown task kind is rejected",()=>assert.throws(()=>validateRadarTask({...base,kind:"radar.send"})));
test("candidacy cannot silently send",()=>assert.throws(()=>validateRadarTask({...base,kind:"radar.candidacy.prepare",send:true})));
test("cross-owner receipt rejected",()=>{const t=validateRadarTask(base);assert.equal(validateRadarReceipt({taskId:t.id,ownerId:"user-b",idempotencyKey:t.idempotencyKey,externalReference:"ref",recordedAt:"2026-12-18T00:00:00Z"},t),false);});
test("synthetic matching receipt accepted",()=>{const t=validateRadarTask(base);assert.equal(validateRadarReceipt({taskId:t.id,ownerId:t.ownerId,idempotencyKey:t.idempotencyKey,externalReference:"synthetic-ref",recordedAt:"2026-12-18T00:00:00Z"},t),true);});
