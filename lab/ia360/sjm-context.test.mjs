import test from "node:test";
import assert from "node:assert/strict";
import {buildSjmSystemContext, SJM_PROJECTS} from "./sjm-context.mjs";
test("incluye ecosistema sin atribuir capacidades", () => {
 const s=buildSjmSystemContext();
 assert.match(s,/Súpercerebro/);
 assert.match(s,/Radar Mundial/);
 assert.match(s,/ninguna/);
 assert.match(s,/No afirmes/);
 assert.equal(SJM_PROJECTS.length,9);
});
test("declara solo capacidades verificadas", () => {
 assert.match(buildSjmSystemContext({verifiedCapabilities:["chat probado"]}),/chat probado/);
 assert.throws(()=>buildSjmSystemContext({verifiedCapabilities:[42]}),TypeError);
});
