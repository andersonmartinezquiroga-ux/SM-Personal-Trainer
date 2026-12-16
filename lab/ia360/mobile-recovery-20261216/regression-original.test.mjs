import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
const original=readFileSync(new URL('./service-worker.original.js',import.meta.url));
test('exact deployed baseline caches an index, but leaves versioned asset requests unhandled',async()=>{
 assert.equal(createHash('sha256').update(original).digest('hex'),'06fe861292af469e9d320fd7e19bdcd570973218518eff43eeef6f671c5ba18b');
 const handlers={};
 const cached=new Response('<script src="/ia360-app.js?v=45"></script>');
 const origin='https://example.test';
 vm.runInNewContext(original.toString(),{URL,Response,
  self:{location:{origin},addEventListener:(name,f)=>handlers[name]=f},
  fetch:async()=>{throw Error('offline');},
  caches:{match:async path=>{assert.equal(path,'/index.html');return cached;}}});
 let result;
 handlers.fetch({request:{method:'GET',url:origin+'/',mode:'navigate'},respondWith:r=>result=r});
 assert.equal(await result,cached);
 let handled=false;
 handlers.fetch({request:{method:'GET',url:origin+'/ia360-app.js?v=45',mode:'cors'},respondWith:()=>{handled=true;}});
 assert.equal(handled,false);
});
