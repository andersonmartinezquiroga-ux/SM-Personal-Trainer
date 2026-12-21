import test from 'node:test';
import assert from 'node:assert/strict';
import {catalog,scopeCodes,makeCommand,makeReport,addRecord,validRecord,readSnapshot} from './radar-fusion.mjs';
test('42 unique catalogue codes; 18 inherited references; 6 regions of 7',()=>{
 assert.equal(catalog.length,42);assert.equal(new Set(catalog.map(x=>x.code)).size,42);
 assert.equal(scopeCodes('existing').length,18);assert.deepEqual(catalog.filter(x=>x.legacy).map(x=>x.legacy).sort((a,b)=>a-b),Array.from({length:18},(_,i)=>i+1));
 for(const p of new Set(catalog.map(x=>x.prefix)))assert.equal(scopeCodes('region:'+p).length,7);
});
test('command scope restricted to canonical codes, duplicates dropped',()=>{
 const r=makeCommand('Prueba sintética','selected',['LAT-01','LAT-01','fake','EUR-02']);assert.deepEqual(r.codes,['LAT-01','EUR-02']);assert.equal(r.state,'draft_not_sent');assert.ok(validRecord(r));assert.throws(()=>makeCommand('Prueba','selected',[]));assert.ok(!validRecord({...r,state:'sent'}));
});
test('repeated identical report returns same local identity; Bogota date',()=>{
 const raw={title:'Sintético',body:'Informe de prueba',category:'news',source:'laboratorio'};
 const a=makeReport(raw,'2026-12-21T01:00:00.000Z'),b=makeReport(raw,'2026-12-21T01:00:01.000Z');
 assert.equal(a.date,'2026-12-20');assert.ok(validRecord(a));const first=addRecord([],a),second=addRecord(first.records,b);assert.equal(second.record.id,a.id);assert.equal(second.records.length,1);assert.ok(second.duplicate);
});
test('same command does not duplicate',()=>{const a=makeCommand('Prueba','all',[]),b=makeCommand('Prueba','all',[]);assert.equal(addRecord([a],b).record.id,a.id);assert.ok(!validRecord({...a,codes:['LAT-01']}));});
test('aggregate digest verification and refusal of dispatch flags',async()=>{
 const s={schema:1,source:'Airtable',scope:'aggregate_only',individual_receipts_verified:false,dispatchAuthorized:false,historical_records:2,opportunities_total:2,opportunity_statuses:[{status:'Identificada',count:2}]};
 const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(s)))),x=>x.toString(16).padStart(2,'0')).join('');
 const p={state:'complete',captured_at:'2026-12-20T18:00:00Z',summary:s,snapshot_sha256:sha};const now=Date.parse('2026-12-20T19:00:00Z');assert.equal((await readSnapshot(p,now)).summary.opportunities_total,2);
 await assert.rejects(()=>readSnapshot({...p,snapshot_sha256:'0'.repeat(64)},now));await assert.rejects(()=>readSnapshot({...p,summary:{...s,dispatchAuthorized:true}},now));
});
