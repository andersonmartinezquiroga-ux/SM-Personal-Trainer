import {test} from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import {LOCAL_HISTORY_KEY} from './chat-sealed-history.mjs';
import {bindChat} from './chat-runtime.mjs';
import {encodeHistory,decodeHistory} from './chat-backup.mjs';

function fixture({allow=true,failLoad=false,failGenerate=false,secure=true,stored=new Map(),deniedStorage=false}={}){
  class Element{
    constructor(){this.events={};this.children=[];this.disabled=false;this.value='';this.textContent='';this.files=[];this.clicks=0}
    addEventListener(name,fn){this.events[name]=fn}
    append(...children){this.children.push(...children)}
    replaceChildren(...children){this.children=children}
    click(){this.clicks++;return this.fire('click')}
    remove(){}
    async fire(name){await this.events[name]?.({preventDefault(){}})}
  }
  const ids=['export-chat','import-chat','chat-file','backup-status','load','send','clear','input','status','history','form','attach-file','remove-file','attachment-file','file-status','local-save','local-restore','local-delete','local-phrase','local-history-status'];
  const elements=Object.fromEntries(ids.map(id=>[id,new Element()]));
  const body=new Element();
  const doc={body,getElementById:id=>elements[id],createElement:()=>new Element()};
  const seen=[];const calls={load:0,generate:0,blobs:[],revoked:[]};
  const win={confirm:()=>allow,Blob,btoa,atob,crypto:webcrypto,isSecureContext:secure,
    get localStorage(){if(deniedStorage)throw Error('denied');return {
      getItem:k=>stored.get(k)??null,setItem:(k,v)=>stored.set(k,v),removeItem:k=>stored.delete(k)
    }},URL:{createObjectURL:b=>{calls.blobs.push(b);return 'blob:test'},revokeObjectURL:u=>calls.revoked.push(u)},setTimeout:fn=>{fn()}};
  const generator=async()=>{calls.generate++;if(failGenerate)throw Error('model unavailable');return [{generated_text:'Respuesta de prueba'}]};
  generator.tokenizer={apply_chat_template:(messages,options)=>{seen.push({messages,options});return 'mock prompt'}};
  const loader=async()=>{calls.load++;if(failLoad)throw Error('load failure');return {env:{backends:{onnx:{wasm:{}}}},pipeline:async()=>generator}};
  bindChat(win,doc,loader);
  const restore=async(raw,size=Buffer.byteLength(raw))=>{elements['chat-file'].files=[{size,text:async()=>raw}];await elements['chat-file'].fire('change')};
  const ask=async value=>{elements.input.value=value;await elements.form.fire('submit')};
  return {e:elements,calls,seen,restore,ask,body};
}
const history=[{role:'user',content:'Diseña un programa de ejercicios'},{role:'assistant',content:'Propuesta previa'}];
test('startup and denied consent never load model or create backup',async()=>{
  const f=fixture({allow:false});assert.equal(f.e.send.disabled,true);assert.equal(f.e['export-chat'].disabled,true);
  await f.e.load.fire('click');await f.e['import-chat'].fire('click');await f.ask('hola');
  assert.equal(f.calls.load,0);assert.equal(f.calls.generate,0);assert.equal(f.e['chat-file'].clicks,0);
});
test('restore, load, send, role context and export are connected',async()=>{
  const f=fixture();await f.restore(encodeHistory(history));
  assert.equal(f.calls.load,0);assert.equal(f.e.history.children.length,2);assert.equal(f.e.send.disabled,true);
  await f.e.load.fire('click');assert.equal(f.calls.load,1);assert.equal(f.e.send.disabled,false);
  await f.ask('Continúa');assert.equal(f.calls.generate,1);assert.equal(f.e.history.children.length,4);
  assert.equal(f.seen[0].messages[1].content,history[0].content);
  assert.match(f.seen[0].messages[0].content,/Perspectivas activadas/);
  assert.equal(f.seen[0].options.enable_thinking,false);assert.match(f.e.status.textContent,/Perspectivas activadas/);
  await f.e['export-chat'].fire('click');assert.equal(f.calls.blobs.length,1);
  assert.equal(decodeHistory(await f.calls.blobs[0].text()).length,4);assert.deepEqual(f.calls.revoked,['blob:test']);
});
test('invalid and oversized backups preserve conversation',async()=>{
  const f=fixture();await f.restore(encodeHistory(history));await f.restore('broken');
  assert.equal(f.e.history.children.length,2);assert.match(f.e['backup-status'].textContent,/No se restauró/);
  await f.restore('{}',160001);assert.equal(f.e.history.children.length,2);assert.match(f.e['backup-status'].textContent,/demasiado grande/);
});
test('load error leaves controls available for retry',async()=>{
  const f=fixture({failLoad:true});await f.e.load.fire('click');assert.equal(f.e.load.disabled,false);assert.equal(f.e.send.disabled,true);assert.match(f.e.status.textContent,/No se pudo cargar/);
});
test('generation failure keeps history and typed input',async()=>{
  const f=fixture({failGenerate:true});await f.restore(encodeHistory(history));await f.e.load.fire('click');await f.ask('Prueba');
  assert.equal(f.e.history.children.length,2);assert.equal(f.e.input.value,'Prueba');assert.equal(f.e.send.disabled,false);assert.match(f.e.status.textContent,/No se recibió/);
});
test('clear refreshes controls without deleting saved copies',async()=>{
  const f=fixture();await f.restore(encodeHistory(history));await f.e['export-chat'].fire('click');await f.e.clear.fire('click');
  assert.equal(f.e.history.children.length,0);assert.equal(f.e['export-chat'].disabled,true);assert.equal(f.calls.blobs.length,1);assert.match(f.e['backup-status'].textContent,/archivos guardados no se eliminan/);
});
test('local text attachment is read only after confirmation and included only on send',async()=>{
  const f=fixture();
  f.e['attachment-file'].files=[{name:'plan.md',size:24,text:async()=>'Rutina de movilidad de hombros.'}];
  await f.e['attachment-file'].fire('change');
  assert.match(f.e['file-status'].textContent,/Archivo preparado localmente/);
  assert.equal(f.calls.load,0);
  await f.e.load.fire('click');
  await f.ask('Resume el archivo');
  const user=f.seen[0].messages.filter(m=>m.role==='user').at(-1).content;
  assert.match(user,/Resume el archivo/);
  assert.match(user,/Archivo adjunto: plan.md/);
  assert.match(user,/Rutina de movilidad de hombros/);
  assert.equal(f.e['remove-file'].disabled,true);
  assert.match(f.e['file-status'].textContent,/Ningún archivo seleccionado/);
});
test('local attachment rejects oversized and unsupported files',async()=>{
  const f=fixture();
  f.e['attachment-file'].files=[{name:'grande.txt',size:12001,text:async()=>'x'}];
  await f.e['attachment-file'].fire('change');
  assert.match(f.e['file-status'].textContent,/12 KB/);
  f.e['attachment-file'].files=[{name:'datos.pdf',size:20,text:async()=>'x'}];
  await f.e['attachment-file'].fire('change');
  assert.match(f.e['file-status'].textContent,/TXT, MD, CSV, JSON o LOG/);
});
test('attachment decline does not read selected file',async()=>{
  const f=fixture({allow:false});let read=0;
  f.e['attachment-file'].files=[{name:'privado.txt',size:10,text:async()=>{read++;return 'secreto'}}];
  await f.e['attachment-file'].fire('change');
  assert.equal(read,0);
  assert.match(f.e['file-status'].textContent,/cancelada/);
});

test('explicit encrypted history round trips after reload without loading the model',async()=>{
  const secret='mi frase propia de prueba';
  const stored=new Map();
  const first=fixture({stored});await first.restore(encodeHistory(history));
  assert.equal(stored.size,0);
  first.e['local-phrase'].value=secret;
  await first.e['local-save'].fire('click');
  const sealed=stored.get(LOCAL_HISTORY_KEY);
  assert.ok(sealed);assert.ok(!sealed.includes(history[0].content));assert.ok(!sealed.includes(secret));
  assert.equal(first.e['local-phrase'].value,'');
  const reopened=fixture({stored});
  assert.equal(reopened.e.history.children.length,0);
  assert.equal(reopened.e['local-restore'].disabled,false);
  reopened.e['local-phrase'].value='una frase distinta';
  await reopened.e['local-restore'].fire('click');
  assert.equal(reopened.e.history.children.length,0);assert.match(reopened.e['local-history-status'].textContent,/no coincide/);
  reopened.e['local-phrase'].value=secret;
  await reopened.e['local-restore'].fire('click');
  assert.equal(reopened.calls.load,0);assert.equal(reopened.calls.generate,0);
  assert.equal(reopened.e.history.children.length,2);
  await reopened.e.load.fire('click');await reopened.ask('sigue');
  assert.equal(reopened.seen[0].messages[1].content,history[0].content);
  assert.equal(stored.get(LOCAL_HISTORY_KEY),sealed);
  await reopened.e['local-delete'].fire('click');
  assert.equal(stored.has(LOCAL_HISTORY_KEY),false);
  assert.equal(reopened.e.history.children.length,4);
});
test('denied consent, unavailable secure context and blocked storage write nothing',async()=>{
  for(const setup of [{allow:false},{secure:false},{deniedStorage:true}]){
    const stored=new Map(),f=fixture({...setup,stored});await f.restore(encodeHistory(history));
    f.e['local-phrase'].value='mi frase propia de prueba';
    await f.e['local-save'].fire('click');assert.equal(stored.size,0);
    assert.equal(f.e.history.children.length,2);
  }
});
test('ciphertext changes fail closed and do not replace a conversation',async()=>{
  const stored=new Map(),f=fixture({stored}),secret='mi frase propia de prueba';
  await f.restore(encodeHistory(history));f.e['local-phrase'].value=secret;await f.e['local-save'].fire('click');
  const sealed=JSON.parse(stored.get(LOCAL_HISTORY_KEY));
  sealed.c=(sealed.c[0]==='A'?'B':'A')+sealed.c.slice(1);
  stored.set(LOCAL_HISTORY_KEY,JSON.stringify(sealed));
  f.e['local-phrase'].value=secret;await f.e['local-restore'].fire('click');
  assert.equal(f.e.history.children.length,2);
  assert.match(f.e['local-history-status'].textContent,/dañada/);
});
