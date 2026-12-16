import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
const source=readFileSync(new URL('./service-worker.js',import.meta.url),'utf8');
const domain='https://ia360.example.test';
function fixture(fetcher){
 const handlers={};let calls=0,claims=0;
 vm.runInNewContext(source,{URL,Response,fetch:async r=>{calls++;return fetcher(r);},
  self:{location:{origin:domain},clients:{claim:async()=>{claims++;}},addEventListener:(name,f)=>handlers[name]=f}});
 const navigate=(path='/',extra={})=>{
  let result,request={method:'GET',mode:'navigate',url:new URL(path,domain).href,...extra};
  handlers.fetch({request,respondWith:r=>result=r});return result;
 };
 return {navigate,handlers,calls:()=>calls,claims:()=>claims};
}
test('online application response is returned untouched',async()=>{
 const expected=new Response('<h1>IA 360</h1>',{status:200});
 const f=fixture(()=>expected);
 assert.strictEqual(await f.navigate(),expected);assert.equal(f.calls(),1);
});
test('network rejection gives complete self-contained accessible HTML',async()=>{
 const f=fixture(()=>{throw Error('private host details');});
 for(const path of ['/','/index.html','/?test=private-synthetic','/ecosistema']){
  const r=await f.navigate(path);const html=await r.text();
  assert.equal(r.status,503);assert.equal(r.headers.get('cache-control'),'no-store');
  assert.match(r.headers.get('content-type'),/text\/html/);
  assert.match(html,/lang="es-CO"/);assert.match(html,/name="viewport"/);
  assert.match(html,/href="\/"[>]/);assert.match(html,/Conexión interrumpida/);
  assert.doesNotMatch(html,/private.host.details|private.synthetic|<script|https?:\/\//);
 }
});
test('5xx response is replaced without leaking server diagnostic body',async()=>{
 for(const status of [500,502,503,504,599]){
  const f=fixture(()=>new Response('private trace',{status}));
  const r=await f.navigate('/');assert.equal(r.status,status);
  assert.doesNotMatch(await r.text(),/private trace/);
 }
});
test('401, 403, 404 and redirects remain the original network response',async()=>{
 for(const r of [new Response('auth',{status:401}),new Response('forbidden',{status:403}),new Response('missing',{status:404}),Response.redirect(domain+'/entrar.html')]){
  const f=fixture(()=>r);assert.equal(await f.navigate(),r);
 }
});
test('API, assets, non-GET and external navigation are not intercepted',()=>{
 const f=fixture(()=>new Response('network'));
 for(const [path,extra] of [['/api',{}],['/api/chat',{}],['/api/status?private=1',{}],
  ['/ia360-app.js',{mode:'cors'}],['/ia360.css',{mode:'no-cors'}],['/',{method:'POST'}],['https://external.example.test/',{}]]){
  assert.equal(f.navigate(path,extra),undefined);
 }
 assert.equal(f.calls(),0);
});
test('no install-time network or cache storage and activation claims clients only',async()=>{
 const f=fixture(()=>{throw Error('must not fetch');});
 assert.equal(f.handlers.install,undefined);
 let done;f.handlers.activate({waitUntil:p=>done=p});await done;
 assert.equal(f.claims(),1);assert.equal(f.calls(),0);
});
test('failed first request is not replayed; next online request uses fresh response',async()=>{
 let n=0;const f=fixture(()=>{if(++n===1)throw Error('offline');return new Response('fresh');});
 assert.equal((await f.navigate()).status,503);assert.equal(f.calls(),1);
 assert.equal(await (await f.navigate()).text(),'fresh');assert.equal(f.calls(),2);
});
