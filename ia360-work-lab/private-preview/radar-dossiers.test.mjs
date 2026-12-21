import test from 'node:test';
import assert from 'node:assert/strict';
import {validateSnapshot,toCard,filterCards,classify,amountText} from './radar-dossiers.mjs';
const F=['Clave','Frente','Proyecto','Entidad','Convocatoria o trabajo','Enlace oficial','Estado','Acción siguiente','Prueba o referencia','Requisitos y alertas','Última revisión','Fecha límite'];
const H=['ID histórico','Proyecto','Entidad o programa','País y alcance','Apoyo o monto','Estado documentado','Novedad verificada','Prueba o gestión','Siguiente acción','Responsable','Fecha límite','Fuente URL','Historial anterior','Tipo'];
function record(id,state,kind='opportunity',key='radar1:example:'+id){
 let fields=Object.fromEntries((kind==='opportunity'?F:H).map(f=>[f,'']));
 if(kind==='opportunity')Object.assign(fields,{Clave:key,Estado:state,Entidad:'Entidad '+id,'Convocatoria o trabajo':'Prueba',Frente:'Ingresos'});else Object.assign(fields,{'ID histórico':key,'Estado documentado':state,'Entidad o programa':'Expediente'});
 return {id,source:kind,created:'2026-12-20T10:00:00Z',fields};
}
const r1=record('rec12345678901234','Postulación enviada con acuse'),r2=record('rec22345678901234','Consulta enviada'),r3=record('rec32345678901234','POSTULACIÓN CONFIRMADA','historical','HP-01');
async function snapshot(records){return {format:'sjm-radar-dossiers-v1',source:'Airtable',capturedAt:'2026-12-20T10:00:00Z',opportunities:records.filter(x=>x.source==='opportunity').length,historical:records.filter(x=>x.source==='historical').length,records,sha256:Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(records)))),x=>x.toString(16).padStart(2,'0')).join('')};}
test('verified snapshot counts two sources separately',async()=>{const s=await snapshot([r1,r2,r3]);assert.equal((await validateSnapshot(s)).records.length,3);assert.equal(s.opportunities,2);assert.equal(s.historical,1);});
test('duplicate source ID and original key rejected',async()=>{await assert.rejects(()=>snapshot([r1,r1]).then(validateSnapshot),/ID duplicado/);const dup={...r2,fields:{...r2.fields,Clave:r1.fields.Clave}};await assert.rejects(()=>snapshot([r1,dup]).then(validateSnapshot),/clave original/);});
test('modified contents and mismatched counts denied',async()=>{const s=await snapshot([r1,r2]);await assert.rejects(()=>validateSnapshot({...s,opportunities:99}),/conteos/);await assert.rejects(()=>validateSnapshot({...s,sha256:'0'.repeat(64)}),/huella/);});
test('green only recorded acknowledgement, historical not promoted',()=>{assert.equal(classify(r1),'green');assert.equal(classify(r2),'yellow');assert.equal(classify(r3),'yellow');assert.equal(classify(record('rec42345678901234','Bloqueada')),'red');});
test('explicit geographical labels only; no fictitious region',()=>{assert.equal(toCard(r1).region,'LAT');assert.equal(toCard(r3).region,'unknown');assert.equal(toCard(record('rec42345678901234','Identificada','opportunity','radar18:key')).region,'unknown');assert.equal(toCard(record('rec42345678901234','Identificada','opportunity','radar5:key')).region,'APAC');});
test('separate source, search, region and front filters',()=>{const cards=[r1,r2,r3].map(toCard);assert.equal(filterCards(cards,{source:'historical'}).length,1);assert.equal(filterCards(cards,{source:'opportunity',region:'LAT',query:'consulta enviada',front:'Ingresos'}).length,1);assert.equal(filterCards(cards,{source:'opportunity',region:'EUR'}).length,0);});

test('amount fields report only recorded amounts, never infer approval',()=>{
 const blank=record('rec12345678901234','Identificada');
 assert.equal(amountText(blank),'No consta monto');
 const cited={...blank,fields:{...blank.fields,'Requisitos y alertas':'Tarifa publicada USD 500; confirmar modalidad.'}};
 assert.equal(amountText(cited),'USD 500 · valor citado; ver condiciones');
 const historic={...r3,fields:{...r3.fields,'Apoyo o monto':'Apoyo no monetario'}};
 assert.equal(amountText(historic),'Apoyo no monetario');
});
