import test from "node:test";
import assert from "node:assert/strict";
import {planTask,SPECIALISTS} from "./superbrain-router.mjs";
test("ten specialists defined",()=>assert.equal(Object.keys(SPECIALISTS).length,10));
test("radar routed without pretending execution",()=>{
 const r=planTask({intent:"Consultar radar mundial"});
 assert.equal(r.specialist,"radar");assert.equal(r.executed,false);assert.equal(r.queued,false);
});
test("production changes require approval",()=>assert.equal(planTask({intent:"publicar en producción"}).approval_required,true));
test("empty intents rejected",()=>assert.equal(planTask({intent:" "}).ok,false));
