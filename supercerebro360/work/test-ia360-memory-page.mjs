import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';

function fixture({confirmed=true}={}){
  const raw=readFileSync(new URL('./ia360_memory_page.py',import.meta.url),'utf8');
  const html=JSON.parse(raw.split('IA360_MEMORY_PAGE = ')[1]);
  const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
  const keys=['ia-form','ia-key','ia-question','ia-status','ia-answer','ia-send','ia-memory','ia-conversation','ia-use-memory','ia-retain','ia-new-thread','ia-forget'];
  const el=Object.fromEntries(keys.map(k=>[k,{
    value:'',checked:false,hidden:false,disabled:false,textContent:'',listeners:{},
    replaceChildren(){this.textContent=''},
    addEventListener(event,fn){this.listeners[event]=fn}
  }]));
  const calls=[],token='x'.repeat(32);
  let confirms=0;
  const win={addEventListener(){},confirm(){confirms++;return confirmed;},
    crypto:{randomUUID:()=> '675ba01c-54e5-4ba8-93bc-fe522e81f03e'},
    async fetch(url,o){
      assert.equal(el['ia-key'].value,'');
      assert.equal(o.credentials,'omit');assert.equal(o.mode,'same-origin');
      calls.push([url,JSON.parse(o.body)]);return {ok:true,json:async()=>({answer:'sintética',model:'qwen3:4b',scope:'local_chat_no_tools'})};
    }};
  runInNewContext(script,{window:win,document:{getElementById:k=>el[k]}});
  const ask=async()=>{el['ia-key'].value=token;el['ia-question'].value='prueba';await el['ia-form'].listeners.submit({preventDefault(){}});};
  const forget=async()=>{el['ia-key'].value=token;await el['ia-forget'].listeners.click();};
  return {el,ask,forget,calls,confirmCount:()=>confirms};
}

test('retention and recall only send explicit one-turn scope, and defaults resume after submit',async()=>{
  const f=fixture();assert.equal(f.calls.length,0);
  await f.ask();assert.deepEqual(f.calls.pop(),['/api/chat',{question:'prueba'}]);
  f.el['ia-retain'].checked=true;
  await f.ask();assert.equal(f.calls.length,0);assert.equal(f.el['ia-retain'].checked,false);
  f.el['ia-new-thread'].listeners.click();
  const conversation=f.el['ia-conversation'].value;
  assert.equal(conversation,'675ba01c54e54ba893bcfe522e81f03e');
  f.el['ia-retain'].checked=true;await f.ask();
  assert.deepEqual(f.calls.pop(),['/api/chat-memory',{question:'prueba',conversation,use_memory:false,retain:true}]);
  assert.equal(f.el['ia-retain'].checked,false);
  f.el['ia-use-memory'].checked=true;await f.ask();
  assert.deepEqual(f.calls.pop(),['/api/chat-memory',{question:'prueba',conversation,use_memory:true,retain:false}]);
  assert.equal(f.el['ia-use-memory'].checked,false);
  await f.ask();assert.deepEqual(f.calls.pop(),['/api/chat',{question:'prueba'}]);
});
test('deletion requires separate confirmation and sends no question',async()=>{
  const no=fixture({confirmed:false});no.el['ia-conversation'].value='a'.repeat(32);
  await no.forget();assert.equal(no.calls.length,0);assert.equal(no.confirmCount(),1);
  const yes=fixture();yes.el['ia-conversation'].value='b'.repeat(32);
  await yes.forget();assert.deepEqual(yes.calls,[['/api/chat-forget',{conversation:'b'.repeat(32),confirm:true}]]);
  assert.equal(yes.confirmCount(),1);assert.equal(yes.el['ia-key'].value,'');
});
