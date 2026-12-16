import test from 'node:test';
import assert from 'node:assert/strict';
import {pendingQuestion,safePdfCleanup} from './recovery-pdf.mjs';
test('recover unanswered message',()=>assert.equal(pendingQuestion([{role:'user',content:'hola'}]),'hola'));
test('do not recover answered message',()=>assert.equal(pendingQuestion([{role:'user',content:'hola'},{role:'assistant',content:'respuesta'}]),null));
test('avoid doc.destroy error',()=>assert.equal(safePdfCleanup({}),false));
test('cleanup when supported',()=>{let done=false;assert.equal(safePdfCleanup({destroy(){done=true}}),true);assert.equal(done,true)});
