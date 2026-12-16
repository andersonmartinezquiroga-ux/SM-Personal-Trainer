import test from 'node:test';
import assert from 'node:assert/strict';
import {makeDraftStore} from './draft-store.mjs';
function memoryStorage() {
 const m=new Map();
 return {getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,v),removeItem:k=>m.delete(k)};
}
test('saves and restores long Unicode drafts',()=>{
 const store=makeDraftStore(memoryStorage());
 const text='🧠 SJM\n'.repeat(2000);
 assert.equal(store.save('chat 1',text),true);
 assert.equal(store.load('chat 1'),text);
});
test('separates chats',()=>{
 const s=makeDraftStore(memoryStorage());
 s.save('a','uno'); s.save('b','dos');
 assert.equal(s.load('a'),'uno'); assert.equal(s.load('b'),'dos');
});
test('clears after successful submission',()=>{
 const s=makeDraftStore(memoryStorage());
 s.save('a','texto'); assert.equal(s.clear('a'),true); assert.equal(s.load('a'),'');
});
test('handles denied storage gracefully',()=>{
 const s=makeDraftStore({getItem(){throw Error('blocked')},setItem(){throw Error('blocked')},removeItem(){throw Error('blocked')}});
 assert.equal(s.save('a','texto'),false); assert.equal(s.load('a'),''); assert.equal(s.clear('a'),false);
});
test('rejects invalid draft',()=>assert.throws(()=>makeDraftStore(memoryStorage()).save('a',null),TypeError));
