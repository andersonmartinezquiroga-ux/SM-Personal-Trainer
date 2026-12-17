import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {test} from 'node:test';import {startNeonReadOnly} from './neon-readonly.mjs';
const summary={schema:1,source:'Airtable',historical_records:2,opportunities_total:3,opportunity_statuses:[{status:'Identificada',count:3}],scope:'aggregate_only',individual_receipts_verified:false,dispatchAuthorized:false};
const payload=JSON.stringify(summary),sha=createHash('sha256').update(payload).digest('hex');
test('Radar aggregate route is opt-in, authenticated, read-only, validates actual hash and scope',async()=>{
 let connections=0;let row={payload,snapshot_sha256:sha,captured_at:'2026-01-01T00:00:00Z'};
 const pool={connect:async()=>{connections++;let inRead=false;return{query:async sql=>{if(sql==='BEGIN READ ONLY'){inRead=true;return{rows:[]}}if(sql==='ROLLBACK'){inRead=false;return{rows:[]}}assert.equal(inRead,true);assert.match(sql,/^SELECT snapshot_sha256,captured_at,payload FROM public\.radar_aggregate_snapshot_lab/);return{rows:[row]}},release:discard=>{if(!discard)assert.equal(inRead,false)}}}};
 let config={radarEnabled:true,authEnv:{}};const app=await startNeonReadOnly({pool,config,verify:async r=>r.headers.get('authorization')==='Bearer permitted'});
 try{
   const url=app.url+'/api/radar-aggregate',headers={authorization:'Bearer permitted'};
   assert.equal((await fetch(url)).status,403);
   assert.equal((await fetch(url,{method:'POST',headers})).status,405);
   config.radarEnabled=false;assert.equal((await fetch(url,{headers})).status,404);config.radarEnabled=true;
   assert.equal(connections,0);
   const valid=await fetch(url,{headers});assert.equal(valid.status,200);assert.deepEqual((await valid.json()).summary,summary);
   row={...row,snapshot_sha256:'0'.repeat(64)};assert.equal((await fetch(url,{headers})).status,503);
   const privatePayload=JSON.stringify({...summary,email:'test@example.invalid'});row={...row,payload:privatePayload,snapshot_sha256:createHash('sha256').update(privatePayload).digest('hex')};
   assert.equal((await fetch(url,{headers})).status,503);assert.equal(connections,3);
 }finally{await app.close()}
});
