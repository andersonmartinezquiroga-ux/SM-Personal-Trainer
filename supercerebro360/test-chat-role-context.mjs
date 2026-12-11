import {test} from 'node:test';
import assert from 'node:assert/strict';
import {routeMessages} from './chat-role-context.mjs';

const cases=[
  ['director','Planifica y coordina una estrategia.'],
  ['investigador','Investiga ciencia y fuentes documentales.'],
  ['ingeniero','Programa código y software.'],
  ['empresarial','Empresa y negocio.'],
  ['financiero','Presupuesto, finanzas y contabilidad.'],
  ['creativo','Imagen, video y diseño.'],
  ['comercial','Ventas, marketing y clientes.'],
  ['operativo','Automatización, seguimiento y ejecutar tareas.'],
  ['comunicador','Traducción, idioma y voz.'],
  ['auditor','Seguridad, auditoría y verificar.']
];
test('routes all ten specialist perspectives',()=>{
  for(const [role,question] of cases){
    const r=routeMessages([{role:'system',content:'Eres una IA local.'},{role:'user',content:question}]);
    assert.ok(r.roles.includes(role),role);
    assert.match(r.messages[0].content,new RegExp(role));
  }
});
test('follow-up inherits the previous specialist only when current prompt is general',()=>{
  const r=routeMessages([
    {role:'system',content:'Sistema.'},
    {role:'user',content:'Programa código Python.'},
    {role:'assistant',content:'Listo.'},
    {role:'user',content:'¿Y luego qué hago?'}
  ]);
  assert.deepEqual(r.roles,['ingeniero']);
});
test('new specialist topic replaces previous route',()=>{
  const r=routeMessages([
    {role:'system',content:'Sistema.'},
    {role:'user',content:'Programa código Python.'},
    {role:'assistant',content:'Listo.'},
    {role:'user',content:'Revisa seguridad y auditoría.'}
  ]);
  assert.deepEqual(r.roles,['auditor']);
});
test('general question gets one director perspective and never grants tools',()=>{
  const r=routeMessages([{role:'system',content:'Sistema.'},{role:'user',content:'Hola, ¿cómo estás?'}]);
  assert.deepEqual(r.roles,['director']);
  assert.match(r.messages[0].content,/no tienes herramientas externas/i);
  assert.equal(r.messages.some(m=>m.role==='tool'),false);
});
test('rejects malformed history',()=>{
  assert.throws(()=>routeMessages([]));
  assert.throws(()=>routeMessages([{role:'user',content:'Hola'}]));
  assert.throws(()=>routeMessages([{role:'system',content:'x'},{role:'tool',content:'y'}]));
});
