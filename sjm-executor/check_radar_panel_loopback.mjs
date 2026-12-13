import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const origin=process.argv[2];
assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+$/);
class Element {
  constructor(){this.children=[];this.listeners={};this.dataset={};this.value='';this.textContent='';this.hidden=false;this.button={disabled:false};}
  addEventListener(n,f){this.listeners[n]=f;}
  replaceChildren(...xs){this.children=xs;}
  append(...xs){this.children.push(...xs);}
  setAttribute(){}
  querySelector(){return this.button;}
  remove(){}
}
const ids=new Map();
const get=id=>{if(!ids.has(id))ids.set(id,new Element());return ids.get(id);};
const views=['news','important','urgent','commands'].map(v=>Object.assign(new Element(),{dataset:{view:v}}));
const document={getElementById:get,querySelectorAll:()=>views,createElement:()=>new Element(),hidden:false};
const calls=[];
const sandbox={document,Date,AbortSignal,Map,Set,URL,console,setTimeout,clearTimeout,fetch:async(u,opts)=>{
  const parsed=new URL(u);
  assert.equal(parsed.hostname,'dfqjwlsgqetyxdrsuviy.supabase.co');
  assert.ok(['/auth/v1/token','/rest/v1/rpc/sjm_radar_command_report_v3'].includes(parsed.pathname));
  calls.push(parsed.pathname);
  return fetch(origin+parsed.pathname+parsed.search,opts);
}};
const panel=fs.readFileSync(new URL('./radar_panel.mjs',import.meta.url),'utf8');
vm.runInNewContext(panel,sandbox);
get('email').value='fixture@example.invalid';get('password').value='fixture-only';
await get('login-form').listeners.submit({preventDefault(){},currentTarget:get('login-form')});
assert.equal(get('app').hidden,false);
views[1].listeners.click();
assert.equal(get('section-title').textContent,'Gestiones importantes');
const list=get('overview').children[0];
assert.equal(list.children.length,1);
assert.match(list.children[0].textContent,/LAB · LAB-RADAR-001 · por verificar requisitos/);
views[2].listeners.click();
assert.match(get('overview').children[0].textContent,/No hay elementos/);
assert.deepEqual(calls,['/auth/v1/token','/rest/v1/rpc/sjm_radar_command_report_v3']);
console.log('PASS: existing panel JS renders exactly one persisted synthetic case; no command or application call');
