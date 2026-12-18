import test from 'node:test';
import assert from 'node:assert/strict';
import {createMobileChat} from './mobile-chat.mjs';
const memory=()=>{const m=new Map();return {getItem:k=>m.get(k),setItem:(k,v)=>m.set(k,v)}};
test('long chat response and history persist after reopening',async()=>{
 const store=memory(),chat=createMobileChat({storage:store,fetcher:async()=>new Response(JSON.stringify({answer:'A'.repeat(12000)}),{status:200})});
 assert.equal((await chat.send('Hola')).ok,true);
 assert.equal(createMobileChat({storage:store}).history[1].text.length,12000);
});
test('empty engine reply is not invented; auth is not retried',async()=>{
 let n=0;const chat=createMobileChat({storage:memory(),fetcher:async()=>{n++;return new Response('{}',{status:401})}});
 assert.equal((await chat.send('hola')).kind,'auth');assert.equal(n,1);assert.equal(chat.history.length,1);
});
test('one pending request prevents double sends',async()=>{
 let finish;let n=0;const chat=createMobileChat({fetcher:()=>{n++;return new Promise(r=>finish=r)}});
 const first=chat.send('hola');assert.equal((await chat.send('otra')).kind,'busy');
 finish(new Response('{"text":"ok"}',{status:200}));await first;assert.equal(n,1);
});
test('tasks use stable idempotency key, and GET never resubmits',async()=>{
 const calls=[];const chat=createMobileChat({fetcher:async(url,opts)=>{calls.push([url,opts]);return new Response('{"id":"task_12345678","state":"accepted"}',{status:202})}});
 assert.equal((await chat.submitTask({taskId:'task_12345678',agent:'supercerebro',instruction:'Revisar'})).ok,true);
 assert.equal((await chat.getTask('task_12345678')).ok,false); // GET requires status 200
 assert.equal(calls[0][1].headers['Idempotency-Key'],'task_12345678');
 assert.equal(calls[1][1].method,'GET');assert.equal(calls.length,2);
});
test('voice adapter is opt-in and does not install or download engines',()=>{
 const calls=[];const chat=createMobileChat({speech:{speak:(...args)=>calls.push(args)}});
 assert.equal(chat.speak('Hola'),true);assert.equal(calls[0][1].lang,'es-CO');
});
