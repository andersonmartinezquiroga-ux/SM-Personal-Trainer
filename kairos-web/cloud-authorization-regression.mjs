import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
// Executes the exact UI functions with isolated DOM and API doubles. No network or credentials.
const source=readFileSync(new URL('./index.html',import.meta.url),'utf8');
const start=source.indexOf('function updateStandaloneControls(){');
const end=source.indexOf('\n/* COMTROL · Respaldo privado',start);
assert.ok(start>=0&&end>start);
const test=Function('authorized','preview','standaloneModelReady','standaloneName','standaloneSelected','localModelSelected','$','refreshChatToolsSummary',source.slice(start,end)+'\nupdateStandaloneControls();');
for(const [auth,preview,ready,disabled,checked] of [[true,false,true,false,true],[false,false,true,true,false],[true,true,true,true,false],[true,false,false,true,false]]){
 const nodes={};
 const get=id=>nodes[id]??(nodes[id]={checked:true,disabled:false,classList:{toggle(){}},setAttribute(){},textContent:''});
 test(auth,preview,ready,'test-model',true,false,get,()=>{});
 for(const id of ['brainExternalConsent','brainIncludeContext']){
  assert.equal(get(id).disabled,disabled);
  assert.equal(get(id).checked,checked);
 }
}
const line=source.split('\n').find(l=>l.startsWith('async function checkStatus(){'));
assert.ok(line);
const runner=Function('api','preview','session','$','connection','info','updateStandaloneControls','moduleRender','let authorized=true,standaloneModelReady=true,standaloneName="prior",checking=false,view="chat";'+line+'\nreturn async()=>{const result=await checkStatus();return {result,authorized,standaloneModelReady,standaloneName,checking}}');
const run=api=>runner(api,false,{},()=>({textContent:''}),()=>{},()=>{},()=>{},()=>{})();
assert.deepEqual(await run(async()=>{throw Error('401')}),{result:false,authorized:false,standaloneModelReady:false,standaloneName:'',checking:false});
assert.deepEqual(await run(async()=>({independent_model_configured:true,independent_model_name:'test-model',cloud_model_configured:true})),{result:true,authorized:true,standaloneModelReady:true,standaloneName:'test-model',checking:false});
assert.deepEqual(await run(async()=>({independent_model_configured:false,cloud_model_configured:false})),{result:true,authorized:true,standaloneModelReady:false,standaloneName:'',checking:false});
console.log('Cloud authorization regression: 7/7 PASS (isolated DOM and API doubles)');
