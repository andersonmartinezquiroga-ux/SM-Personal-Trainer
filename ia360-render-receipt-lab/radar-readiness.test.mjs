import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readRadarSnapshot} from './radar-aggregate.mjs';
import {startNeonReadOnly} from './neon-readonly.mjs';
const summary={schema:1,source:'Airtable',historical_records:1,opportunities_total:2,opportunity_statuses:[{status:'Identificada',count:2}],scope:'aggregate_only',individual_receipts_verified:false,dispatchAuthorized:false};
const payload=JSON.stringify(summary),sha=createHash('sha256').update(payload).digest('hex');
const fixture={payload,snapshot_sha256:sha,captured_at:'2026-12-20T12:00:00Z'};
test('sanitized diagnosis: authentication, access, schema, TLS, network, missing and corrupt snapshot',async()=>{
 for(const [code,expected] of [['28P01','database_authentication'],['42501','database_permission'],['42P01','database_schema'],['ERR_TLS_CERT_ALTNAME_INVALID','database_tls'],['ETIMEDOUT','database_transport']]){
  const events=[];
  const error=Object.assign(Error('synthetic password test only'),{code});
  assert.equal(await readRadarSnapshot({connect:async()=>{throw error}},x=>events.push(x)),null);
  assert.deepEqual(events,[expected]);
 }
 for(const [rows,expected] of [[[],'snapshot_missing'],[[{...fixture,snapshot_sha256:'wrong'}],'snapshot_integrity']]){
  const events=[],queries=[];
  const pool={connect:async()=>({query:async sql=>{queries.push(sql);return{rows}},release:destroy=>assert.equal(destroy,true)})};
  assert.equal(await readRadarSnapshot(pool,x=>events.push(x)),null);
  assert.deepEqual(events,[expected]);
  assert.equal(queries[0],'BEGIN READ ONLY');
 }
});
test('HTTP denial never reads, transient failure stays closed, next authorized request succeeds once and exposes no diagnostic details',async()=>{
 let connections=0;const queries=[],events=[];
 const pool={connect:async()=>{connections++;if(connections===1)throw Object.assign(Error('synthetic-only'),{code:'ECONNRESET'});return{query:async sql=>{queries.push(sql);return {rows:[fixture]}},release:()=>{}};}};
 const app=await startNeonReadOnly({pool,config:{radarEnabled:true,authEnv:{}},verify:async(req)=>req.headers.get('authorization')==='Bearer fixture',diagnostic:x=>events.push(x)});
 try{
  const url=app.url+'/api/radar-aggregate';
  assert.equal((await fetch(url)).status,403);assert.equal(connections,0);
  const call=()=>fetch(url,{headers:{Authorization:'Bearer fixture'}});
  const fail=await call();assert.equal(fail.status,503);assert.deepEqual(await fail.json(),{state:'unconfirmed'});
  const success=await call();assert.equal(success.status,200);assert.deepEqual(await success.json(),{state:'complete',snapshot_sha256:sha,captured_at:new Date(fixture.captured_at).toISOString(),summary});
  assert.deepEqual(queries,['BEGIN READ ONLY','SELECT snapshot_sha256,captured_at,payload FROM public.radar_aggregate_snapshot_lab ORDER BY captured_at DESC,snapshot_sha256 ASC LIMIT 1','ROLLBACK']);
  assert.deepEqual(events,['radar_preview_denied','radar_preview_authorized','radar_read_database_transport','radar_read_verified']);
 }finally{await app.close()}
});
