import {test} from 'node:test';
import assert from 'node:assert/strict';
import {appendDictation,localSpanishVoice,bindVoice} from './mobile-voice.mjs';
function fixture({support=true,consent=true,disabled=false,localVoice=true}={}){
 const elements={},calls=[];
 function el(id){return elements[id]??=({
   disabled:false,value:'',textContent:'',handlers:{},attributes:{},
   addEventListener(name,fn){this.handlers[name]=fn},
   setAttribute(name,value){this.attributes[name]=value}
 })}
 el('input').disabled=disabled;el('stopdictate').disabled=true;
 let current,allow=consent;
 class R{
   constructor(){current=this}
   start(){calls.push('mic-start')}
   abort(){calls.push('mic-abort')}
 }
 const voices=localVoice?[{lang:'es-CO',localService:true}]:[{lang:'es-CO',localService:false}];
 const synth={getVoices:()=>voices,speak:u=>{calls.push('speak:'+u.text);u.onend?.()},cancel:()=>calls.push('cancel')};
 const win={
   SpeechRecognition:support?R:undefined,
   confirm:()=>allow,
   addEventListener(){},
   SpeechSynthesisUtterance:class{constructor(text){this.text=text}},
   speechSynthesis:synth
 };
 const doc={getElementById:el,querySelector:()=>({textContent:'Respuesta local de prueba'})};
 bindVoice(win,doc);
 return {el,calls,get current(){return current},setConsent(v){allow=v}};
}
test('dictation preserves draft and enforces bound',()=>{
 assert.equal(appendDictation('hola',' mundo'),'hola mundo');
 assert.equal(appendDictation('a'.repeat(1200),'b').length,1200);
});
test('only local Spanish voices are used',()=>{
 assert.equal(localSpanishVoice([{lang:'es-CO',localService:false}]),null);
 assert.equal(localSpanishVoice([{lang:'es-ES',localService:true},{lang:'es-CO',localService:true}]).lang,'es-CO');
});
test('no microphone starts on initialization or declined consent',()=>{
 const f=fixture({consent:false});
 assert.deepEqual(f.calls,[]);
 f.el('dictate').handlers.click();
 assert.deepEqual(f.calls,[]);
 assert.equal(f.el('dictate').attributes['aria-pressed'],'false');
});
test('dictation starts only after consent, fills draft, and stops on command',()=>{
 const f=fixture({consent:true});
 f.el('dictate').handlers.click();
 assert.deepEqual(f.calls,['mic-start']);
 assert.equal(f.el('dictate').attributes['aria-pressed'],'true');
 f.current.onresult({resultIndex:0,results:[Object.assign([{transcript:'hola desde el teléfono'}],{isFinal:true})]});
 assert.equal(f.el('input').value,'hola desde el teléfono');
 f.el('stopdictate').handlers.click();
 assert.deepEqual(f.calls,['mic-start','mic-abort']);
 assert.equal(f.el('dictate').attributes['aria-pressed'],'false');
});
test('unsupported and disabled input do not start microphone',()=>{
 const a=fixture({support:false});
 assert.equal(a.el('dictate').disabled,true);
 const b=fixture({disabled:true});
 b.el('dictate').handlers.click();
 assert.deepEqual(b.calls,[]);
});
test('read aloud is never automatic and requires separate consent',()=>{
 const f=fixture({consent:false});
 assert.deepEqual(f.calls,[]);
 f.el('speak').handlers.click();
 assert.deepEqual(f.calls,[]);
 f.setConsent(true);
 f.el('speak').handlers.click();
 assert.deepEqual(f.calls,['cancel','speak:Respuesta local de prueba']);
 f.el('quiet').handlers.click();
 assert.equal(f.calls.at(-1),'cancel');
});
test('no network voice fallback when local Spanish voice is unavailable',()=>{
 const f=fixture({consent:true,localVoice:false});
 f.el('speak').handlers.click();
 assert.deepEqual(f.calls,[]);
});
