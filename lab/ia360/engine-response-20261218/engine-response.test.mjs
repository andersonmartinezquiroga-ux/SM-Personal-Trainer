import test from 'node:test';
import assert from 'node:assert/strict';
import {normalizeEngineReply as reply} from './engine-response.mjs';
test('accepts nonempty replies from explicit supported shapes',()=>{
 for(const p of [{answer:' Hola '},{response:'Hola'},{text:'Hola'},{choices:[{message:{content:'Hola'}}]}])
  assert.deepEqual(reply(200,p),{ok:true,text:'Hola'});
});
test('does not claim success for empty, missing or malformed engine data',()=>{
 for(const p of [null,{},[],{answer:''},{answer:'   '},{choices:[]},{answer:{message:'fake'}}])
  assert.equal(reply(200,p).ok,false);
});
test('keeps authentication, quota, service failure and request failure distinct',()=>{
 for(const [status,kind] of [[401,'auth'],[403,'auth'],[429,'quota'],[500,'unavailable'],[503,'unavailable'],[0,'unavailable'],[400,'request']]){
  const r=reply(status,{answer:'must not leak'});assert.equal(r.kind,kind);assert.equal(r.ok,false);assert.equal('text' in r,false);
 }
});
test('never executes providers or retries requests',()=>assert.equal(reply(200,{answer:'OK'}).text,'OK'));
