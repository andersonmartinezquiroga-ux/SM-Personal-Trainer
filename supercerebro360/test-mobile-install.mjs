import {test} from 'node:test';
import assert from 'node:assert/strict';
import {bindInstall} from './mobile-install.mjs';
function fixture({secure=true,supported=true}={}){
 const handlers={},calls=[];
 const button={hidden:false,disabled:false,handlers:{},addEventListener(name,fn){this.handlers[name]=fn}};
 const status={textContent:''};
 const serviceWorker={register:async(path,options)=>{calls.push(['register',path,options]);return {scope:'https://example.test/supercerebro360/'}}};
 const win={
  isSecureContext:secure,navigator:supported?{serviceWorker}: {},
  handlers,addEventListener(name,fn){handlers[name]=fn}
 };
 const doc={getElementById:id=>id==='install-app'?button:status};
 bindInstall(win,doc);
 return {win,button,status,calls};
}
test('service worker registration is same-scope and does not request permissions',async()=>{
 const f=fixture();
 await new Promise(resolve=>setImmediate(resolve));
 assert.deepEqual(f.calls,[['register','./service-worker.js',{scope:'./'}]]);
 assert.equal(f.button.hidden,true);
});
test('install prompt appears only after browser event and runs only after click',async()=>{
 const f=fixture();let prompts=0,prevented=false;
 const event={preventDefault(){prevented=true},prompt:async()=>{prompts++},userChoice:Promise.resolve({outcome:'accepted'})};
 f.win.handlers.beforeinstallprompt(event);
 assert.equal(prevented,true);assert.equal(f.button.hidden,false);assert.equal(prompts,0);
 await f.button.handlers.click();
 assert.equal(prompts,1);assert.equal(f.button.hidden,true);
 assert.match(f.status.textContent,/aceptada/);
});
test('appinstalled event updates status without a prompt',()=>{
 const f=fixture();f.win.handlers.appinstalled();
 assert.match(f.status.textContent,/instalada/);assert.equal(f.button.hidden,true);
});
test('unsupported or insecure contexts do not attempt service-worker registration',()=>{
 const f=fixture({secure:false,supported:false});
 assert.deepEqual(f.calls,[]);
 assert.match(f.status.textContent,/HTTPS/);
});
