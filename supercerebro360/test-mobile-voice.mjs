import {test} from 'node:test';
import assert from 'node:assert/strict';
import {appendDictation,localSpanishVoice,bindVoice} from './mobile-voice.mjs';
function fixture({support=true,consent=true,disabled=false}={}){
 const elements={},calls=[];
 function el(id){return elements[id]??=( {disabled:false,value:'',textContent:'',handlers:{},addEventListener(name,fn){this.handlers[name]=fn}} )}
 el('input').disabled=disabled;el('stopdictate').disabled=true;
 let current;
 class R{constructor(){current=this}start(){calls.push('mic-start')}abort(){calls.push('mic-abort')}}
 const win={SpeechRecognition:support?R:undefined,confirm:()=>consent,addEventListener(){},SpeechSynthesisUtterance:class{constructor(text){this.text=text}},speechSynthesis:{getVoices:()=>[{lang:'es-CO',localService:true}],speak:u=>calls.push(u.text),cancel:()=>calls.push('cancel')}};
 const doc={getElementById:el,querySelector:()=>({textContent:'Respuesta real'})};
 bindVoice(win,doc);return {el,calls,get current(){return current}};
}
test('dictation preserves draft and enforces bound',()=>{assert.equal(appendDictation('hola',' mundo'),'hola mundo');assert.equal(appendDictation('a'.repeat(1200),'b').length,1200)});
test('only local Spanish voices are used',()=>{assert.equal(localSpanishVoice([{lang:'es-CO',localService:false}]),null);assert.equal(localSpanishVoice([{lang:'es-ES',localService:true},{lang:'es-CO',localService:true}]).lang,'es-CO')});
test('no microphone starts on initialization or declined consent',()=>{const f=fixture({consent:false});assert.deepEqual(f.calls,[]);f.el('dictate').handlers.click();assert.deepEqual(f.calls,[])});
test('dictation is not automatically sent',()=>{const f=fixture();f.el('dictate').handlers.click();assert.deepEqual(f.calls,['mic-start']);f.current.onresult({results:[Object.assign([{transcript:'hola'}],{isFinal:true})]});assert.equal(f.el('input').value,'hola');f.el('stopdictate').handlers.click();assert.deepEqual(f.calls,['mic-start','mic-abort'])});
test('unsupported and disabled input do not start microphone',()=>{const a=fixture({support:false});assert.equal(a.el('dictate').disabled,true);const b=fixture({disabled:true});b.el('dictate').handlers.click();assert.deepEqual(b.calls,[])});
test('read aloud only after click and stop',()=>{const f=fixture();assert.deepEqual(f.calls,[]);f.el('speak').handlers.click();assert.deepEqual(f.calls,['cancel','Respuesta real']);f.el('quiet').handlers.click();assert.equal(f.calls.at(-1),'cancel')});
