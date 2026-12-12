import {test} from 'node:test';
import assert from 'node:assert/strict';
import {bindDeviceCheck} from './device-check-ui.mjs';

function fixture({consent=false,voices=[{lang:'es-CO',localService:true}]}={}){
  const elements={},calls={mic:0,speak:[],cancel:0,confirm:0};
  function element(id){
    return elements[id]??={
      id,events:{},children:[],disabled:id==='yes'||id==='no',textContent:'',value:'',
      addEventListener(name,fn){this.events[name]=fn},
      append(...items){this.children.push(...items)},
      replaceChildren(...items){this.children=items},
      focus(){calls.focus=true},select(){calls.select=true}
    };
  }
  const track={readyState:'live',stop(){calls.trackStopped=(calls.trackStopped||0)+1}};
  const navigator={
    deviceMemory:4,
    mediaDevices:{getUserMedia:async()=>{calls.mic++;return {getAudioTracks:()=>[track],getTracks:()=>[track]}}},
    clipboard:{writeText:async()=>{}}
  };
  class Utterance{constructor(text){this.text=text}}
  const synth={
    getVoices:()=>voices,
    speak:u=>{calls.speak.push(u.text);u.onend?.()},
    cancel:()=>{calls.cancel++},
    addEventListener(){}
  };
  let allow=consent;
  const win={
    navigator,isSecureContext:true,WebAssembly:{},SpeechSynthesisUtterance:Utterance,
    speechSynthesis:synth,
    confirm:()=>{calls.confirm++;return allow},
    addEventListener(){},
    setConsent:value=>{allow=value}
  };
  const doc={getElementById:element,createElement:()=>({children:[],append(...items){this.children.push(...items)}})};
  element('status').textContent='Ninguna prueba de micrófono o altavoz iniciada.';
  bindDeviceCheck(win,doc);
  return {win,doc,e:elements,calls};
}
test('opening device diagnostics does not request microphone or play sound',()=>{
  const f=fixture();
  assert.equal(f.calls.mic,0);
  assert.deepEqual(f.calls.speak,[]);
  assert.match(f.e.status.textContent,/Ninguna prueba/);
});
test('declining microphone consent does not call getUserMedia',async()=>{
  const f=fixture({consent:false});
  await f.e.mic.events.click();
  assert.equal(f.calls.mic,0);
  assert.equal(f.calls.confirm,1);
});
test('declining speaker consent does not play audio',()=>{
  const f=fixture({consent:false});
  f.e.voice.events.click();
  assert.deepEqual(f.calls.speak,[]);
  assert.match(f.e.status.textContent,/cancelada/);
});
test('speaker test is gated, local-only, and requires user confirmation of hearing',()=>{
  const f=fixture({consent:true});
  f.e.voice.events.click();
  assert.equal(f.calls.speak.length,1);
  assert.equal(f.e.yes.disabled,false);
  assert.equal(f.e.no.disabled,false);
  f.e.yes.events.click();
  assert.equal(JSON.parse(f.e.report.value).speaker_user_confirmed,'yes');
});
test('no network voice fallback when no local Spanish voice exists',()=>{
  const f=fixture({consent:true,voices:[{lang:'es-CO',localService:false}]});
  f.e.voice.events.click();
  assert.deepEqual(f.calls.speak,[]);
  assert.match(f.e.status.textContent,/No hay una voz local/);
});
test('stopping speaker test clears pending confirmation',()=>{
  const f=fixture({consent:true});
  f.e.voice.events.click();
  f.e.stop.events.click();
  assert.equal(f.calls.cancel,2);
  assert.equal(f.e.yes.disabled,true);
  assert.equal(f.e.no.disabled,true);
  assert.match(f.e.status.textContent,/detenida/);
});
test('report labels microphone track as closed after probe',async()=>{
  const f=fixture({consent:true});
  await f.e.mic.events.click();
  const report=JSON.parse(f.e.report.value);
  assert.equal(report.microphone,'access_granted');
  assert.equal(f.calls.trackStopped,1);
  assert.match(f.e.results.children.map(x=>x.children?.[0]?.textContent+' '+x.children?.[1]?.textContent).join(' '),/Acceso concedido; pista cerrada/);
});
