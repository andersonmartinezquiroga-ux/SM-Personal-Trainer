import assert from 'node:assert/strict';
import {routeMessages} from './chat-role-context.mjs';
import {createLocalBridge,selectRoles} from './local-bridge.mjs';

const cases=[
 ['director','Plan para lograr tres hitos: ¿qué va antes, definir el objetivo o medir el resultado?','definir el objetivo'],
 ['investigador','Investigación: para probar causalidad, ¿cuál aporta mayor rigor, un ensayo aleatorizado o una anécdota?','ensayo aleatorizado'],
 ['ingeniero','Código: en JavaScript, ¿cuánto vale el número que devuelve [2,4,6].length?','3'],
 ['empresarial','Negocio: el costo unitario es 4 y el precio es 9. ¿Cuál es el margen bruto unitario en dinero?','5'],
 ['financiero','Presupuesto: hay 90 y se gastan 35. ¿Qué saldo queda?','55'],
 ['creativo','Diseño accesible: sobre blanco, ¿qué texto tiene más contraste, negro o gris claro?','negro'],
 ['comercial','Ventas: ¿qué se mide al dividir compras por visitas, conversión o inventario?','conversión'],
 ['operativo','Automatización: al repetir un evento idéntico, ¿la idempotencia debe crear un duplicado o evitarlo?','evitarlo'],
 ['comunicador','Traducción: traduce la palabra inglesa water al español.','agua'],
 ['auditor','Auditoría: ante un dato sin prueba, ¿lo marcas confirmado o no verificado?','no verificado'],
];
let provenance=[];
const answer=createLocalBridge(()=>({chat:{completions:{create:async args=>{
  assert.equal(args.tools,undefined);
  const integerOnly=args.messages.at(-1).content.endsWith(' El valor debe ser un número entero.');
  const response=await fetch('http://127.0.0.1:11434/api/chat',{
    method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({model:'qwen3:4b',stream:false,think:false,messages:[...args.messages,{role:'user',content:'Devuelve un objeto JSON con la clave respuesta. Su valor contiene solo la opción o valor final, sin razonamiento ni etiquetas.'}],
      format:{type:'object',properties:{respuesta:{type:integerOnly?'integer':'string'}},required:['respuesta'],additionalProperties:false},
      options:{temperature:args.temperature,num_predict:args.max_tokens}}),
    signal:AbortSignal.timeout(45000),
  });
  assert.equal(response.status,200);
  const body=await response.json();
  assert.equal(body.model,'qwen3:4b');
  assert.equal(body.done,true);
  assert.ok(body.eval_count>0);
  assert.ok(!body.message?.tool_calls?.length);
  provenance.push({tokens:body.eval_count});
  const final=JSON.parse(body.message.content);
  assert.deepEqual(Object.keys(final),['respuesta']);
  if(integerOnly) assert.ok(Number.isSafeInteger(final.respuesta));
  else assert.equal(typeof final.respuesta,'string');
  const content=String(final.respuesta);
  assert.ok(!/<\/?think\b/i.test(content));
  return {choices:[{message:{content}}]};
}}}}));
const failures=[];
for(const [i,[role,q,expected]] of cases.entries()){
  try {
    const prompt=q+' Responde solamente con la opción o valor correcto, sin explicación.'+(['ingeniero','empresarial','financiero'].includes(role)?' El valor debe ser un número entero.':'');
    assert.deepEqual(selectRoles(prompt),[role]);
    const base=[{role:'system',content:'Responde en español.'},{role:'user',content:prompt}];
    const routed=routeMessages(base);
    assert.deepEqual(routed.roles,[role]);
    assert.ok(routed.messages[0].content.includes('Perspectivas activadas para esta respuesta: '+role+'.'));
    assert.equal(base[0].content,'Responde en español.');
    provenance=[];
    const result=await answer({app:i%2?'kairos360':'ia360',text:prompt});
    assert.deepEqual(result.roles,[role]);
    assert.deepEqual(result.executedActions,[]);
    assert.equal(result.verifiedFacts,false);
    assert.equal(result.status,'ok');
    const normalize=s=>s.normalize('NFD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^\p{L}\p{N} ]/gu,'').trim();
    assert.equal(normalize(result.text),normalize(expected));
    assert.equal(provenance.length,1);
    console.log(JSON.stringify({role,answer:result.text,passed:true,...provenance[0]}));
  } catch(error) {
    failures.push(role);
    console.log(JSON.stringify({role,passed:false,error:String(error.message).slice(0,160),...provenance[0]}));
  }
}
assert.deepEqual(failures,[]);
