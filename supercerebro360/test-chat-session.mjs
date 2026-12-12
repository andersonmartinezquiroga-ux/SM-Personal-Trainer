import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createSession,cleanAnswer} from './chat-session.mjs';
test('no invented response before loading',async()=>{const s=createSession();await assert.rejects(s.ask('hola'),/carga/);assert.equal(s.history.length,0)});
test('successful generation and context',async()=>{const s=createSession();const seen=[];s.attach(async m=>{seen.push(m);return '<think>internal</think>Hola'});assert.equal(await s.ask('uno'),'Hola');await s.ask('dos');assert.equal(seen[1][1].content,'uno');assert.equal(s.history.length,4)});
test('reject empty and incomplete outputs',async()=>{const s=createSession();for(const raw of ['','<think>unfinished']){s.attach(async()=>raw);await assert.rejects(s.ask('hola'));assert.equal(s.history.length,0);assert.equal(s.busy,false)}});
test('concurrent requests and clearing blocked',async()=>{const s=createSession();let done;s.attach(()=>new Promise(r=>done=r));const p=s.ask('uno');await assert.rejects(s.ask('dos'),/curso/);assert.throws(()=>s.clear());done('bien');await p;assert.equal(s.history.length,2)});
test('bounded history and defensive copies',async()=>{const s=createSession();s.attach(async()=> 'ok');for(let i=0;i<5;i++)await s.ask('q'+i);assert.equal(s.history.length,6);assert.equal(s.history[0].content,'q2');const h=s.history;h[0].content='changed';assert.equal(s.history[0].content,'q2');s.clear();assert.equal(s.history.length,0)});
test('input bounds and runtime failure',async()=>{const s=createSession();s.attach(async()=>{throw Error('runtime')});await assert.rejects(s.ask(' '));await assert.rejects(s.ask('a'.repeat(10001)));await assert.rejects(s.ask('hello'),/runtime/);assert.equal(s.history.length,0);assert.equal(s.busy,false)});

test('bounded text attachment payload is accepted',async()=>{const s=createSession();s.attach(async()=> 'ok');assert.equal(await s.ask('x'.repeat(10000)),'ok');assert.equal(s.history[0].content.length,10000)});
