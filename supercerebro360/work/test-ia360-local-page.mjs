import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';

function fixture(response){
 const calls=[],listeners={};
 const elements=Object.fromEntries(['ia-form','ia-key','ia-question','ia-answer','ia-status','ia-send'].map(id=>[id,{
   value:'',textContent:'',disabled:true,replaceChildren(){this.textContent=''},
   addEventListener(name,listener){listeners[name]=listener}
 }]));
 const window={addEventListener(){},fetch:async(url,args)=>{
  assert.equal(elements['ia-key'].value,'');calls.push([url,args]);
  if(response instanceof Error)throw response;
  return response;
 }};
 const document={getElementById:id=>elements[id]};
 const encoded=readFileSync(new URL('./ia360_local_page.py',import.meta.url),'utf8').split('IA360_LOCAL_PAGE = ')[1];
 const page=JSON.parse(encoded);
 const script=page.match(/<script>([\s\S]*?)<\/script>/)[1];
 runInNewContext(script,{window,document});
 const ask=async(token='x'.repeat(32),question='  pregunta  ')=>{
  elements['ia-key'].value=token;elements['ia-question'].value=question;
  await listeners.submit({preventDefault(){}});
 };
 return {elements,calls,ask};
}
test('only explicit valid submit uses same-origin protected chat; token cleared before fetch',async()=>{
 const f=fixture({ok:true,json:async()=>({answer:'<b>literal</b>',model:'qwen3:4b',scope:'local_chat_no_tools'})});
 assert.equal(f.calls.length,0);
 await f.ask('bad');assert.equal(f.calls.length,0);
 await f.ask();assert.equal(f.calls.length,1);
 const [url,request]=f.calls[0];
 assert.equal(url,'/api/chat');assert.equal(request.mode,'same-origin');assert.equal(request.redirect,'error');
 assert.equal(request.credentials,'omit');assert.equal(request.cache,'no-store');
 assert.equal(request.headers.Authorization,'Bearer '+'x'.repeat(32));
 assert.deepEqual(JSON.parse(request.body),{question:'pregunta'});
 assert.equal(f.elements['ia-answer'].textContent,'<b>literal</b>');
 assert.equal(f.elements['ia-send'].disabled,false);
});
test('unavailable motor, invalid auth, foreign provenance and network errors do not show a reply',async()=>{
 for(const [response,notice] of [
  [{ok:false,status:401},/Clave/],[{ok:false,status:503},/no está disponible/],
  [{ok:true,json:async()=>({answer:'no',model:'qwen3:cloud',scope:'local_chat_no_tools'})},/procedencia/],
  [Error('must not expose raw failure'),/No se pudo conectar/]
 ]){
  const f=fixture(response);await f.ask();
  assert.match(f.elements['ia-status'].textContent,notice);
  assert.equal(f.elements['ia-answer'].textContent,'');assert.equal(f.elements['ia-key'].value,'');
 }
});
