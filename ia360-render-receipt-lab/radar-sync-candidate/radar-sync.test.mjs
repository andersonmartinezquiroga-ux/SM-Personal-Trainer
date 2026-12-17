import {test} from 'node:test';import assert from 'node:assert/strict';import {DatabaseSync} from 'node:sqlite';import {createHash} from 'node:crypto';import {captureRadarAggregate,publicationParameters,publishObservation} from './radar-sync.mjs';
const t=Date.parse('2026-01-01T00:00:00Z');
function source(records,time=t){
 return {clock:()=>time,readHistoricalCount:async()=>2,readOpportunityPage:async cursor=>cursor===null?{total:records.length,records:records.slice(0,1),nextCursor:records.length>1?'p2':null}:{total:records.length,records:records.slice(1),nextCursor:null}};
}
const a=[{id:'a',status:'Identificada'},{id:'b',status:'Identificada'}],b=[{id:'a',status:'Bloqueada'},{id:'b',status:'Identificada'}];
test('source order independent; no IDs or private fields stored',async()=>{
 const first=await captureRadarAggregate(source(a)),reverse=await captureRadarAggregate(source([...a].reverse()));
 assert.equal(first.snapshot_sha256,reverse.snapshot_sha256);assert.equal(JSON.parse(first.payload).opportunities_total,2);assert.equal(JSON.parse(first.payload).historical_records,2);assert.equal(Object.hasOwn(JSON.parse(first.payload),'records'),false);
});
test('reject duplicate IDs, unknown status, partial page, count drift, repeated cursor',async()=>{
 for(const records of [[a[0],a[0]],[{id:'a',status:'unverified'}]])await assert.rejects(captureRadarAggregate(source(records)));
 for(const readOpportunityPage of [async()=>({total:3,records:a,nextCursor:null}),async c=>({total:c?2:3,records:[{id:c?'b':'a',status:'Identificada'}],nextCursor:c?null:'next'}),async c=>({total:3,records:[{id:c?'b':'a',status:'Identificada'}],nextCursor:'next'})])await assert.rejects(captureRadarAggregate({...source(a),readOpportunityPage}));
 let i=0;await assert.rejects(captureRadarAggregate({...source(a),readHistoricalCount:async()=>++i}));
 await assert.rejects(captureRadarAggregate({...source(a),pageBudget:1}));
});
test('publish rejects bad hash, extra fields, dispatch flags and stale/future timestamps',async()=>{
 const o=await captureRadarAggregate(source(a));const change=s=>{const payload=JSON.stringify({...JSON.parse(o.payload),...s});return {...o,payload,snapshot_sha256:createHash('sha256').update(payload).digest('hex')}};
 for(const row of [{...o,snapshot_sha256:'0'.repeat(64)},change({private:'x'}),change({dispatchAuthorized:true}),change({opportunities_total:4}),{...o,captured_at:new Date(t+3600000).toISOString()},{...o,captured_at:new Date(t-3600000).toISOString()}])assert.throws(()=>publicationParameters(row,t));
 await assert.rejects(publishObservation({observation:o,clock:()=>t}),/writer/);
});
test('actual local SQL UPSERT: retries deduplicate, A-B-A returns latest A, stale replay cannot regress',async()=>{
 const db=new DatabaseSync(':memory:');db.exec("ATTACH DATABASE ':memory:' AS public; CREATE TABLE public.radar_aggregate_snapshot_lab(snapshot_sha256 TEXT PRIMARY KEY,captured_at TEXT NOT NULL,payload TEXT NOT NULL)");
 const write=(sql,args)=>db.prepare(sql).all(Object.fromEntries(args.map((v,i)=>['$'+(i+1),v])));
 const A=await captureRadarAggregate(source(a,t)),B=await captureRadarAggregate(source(b,t+1000)),Aagain=await captureRadarAggregate(source(a,t+2000));
 try{
  const pub=(o,now)=>publishObservation({approvedWriter:write,observation:o,clock:()=>now});
  assert.equal((await pub(A,t)).length,1);assert.equal((await pub(A,t)).length,0);
  await pub(B,t+1000);await pub(Aagain,t+2000);assert.equal((await pub(A,t+2000)).length,0);
  assert.equal(db.prepare('SELECT count(*) AS n FROM public.radar_aggregate_snapshot_lab').get().n,2);
  const latest=db.prepare('SELECT snapshot_sha256,captured_at FROM public.radar_aggregate_snapshot_lab ORDER BY captured_at DESC LIMIT 1').get();
  assert.equal(latest.snapshot_sha256,A.snapshot_sha256);assert.equal(latest.captured_at,Aagain.captured_at);
 }finally{db.close()}
});
