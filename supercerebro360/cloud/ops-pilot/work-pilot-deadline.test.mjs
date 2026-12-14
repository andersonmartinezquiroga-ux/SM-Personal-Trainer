import test from 'node:test';
import assert from 'node:assert/strict';
import {runPrivatePilot} from './work-control-pilot.mjs';
import {fixture} from './work-control-dispatch.test.mjs';
test('late grants, claims, global confirmations and storage do not resume dispatch',{timeout:4000},async()=>{
 for(const fault of ['authorizeOne','claim','cap','confirmReservation','storeAdmission','bind']){
  const {host,counts}=fixture();
  let finish;
  const delay=value=>new Promise(resolve=>{finish=()=>resolve(value);});
  host.hostTimeoutMs=20;
  const query=host.db.query;
  host.db.query=async(sql,params)=>{
   const [id,request_key,attempt]=params;
   const step=sql.includes('pilot_cap_confirmed')?'cap':params.length===4?'claim':params.length===5?'bind':'unknown';
   const r=step==='cap'?{rows:[{id,request_key,attempt}]}:await query(sql,params);
   return step===fault?delay(r):r;
  };
  if(typeof host[fault]==='function'){
   const original=host[fault];
   host[fault]=async(...args)=>delay(await original(...args));
  }
  const r=await runPrivatePilot(host);
  assert.equal(r.state,'readback_required',fault);
  assert.equal(r.retryAllowed,false);
  const n=['storeAdmission','bind'].includes(fault)?1:0;
  assert.equal(counts.calls,n,fault);
  finish();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(counts.calls,n,fault);
 }
});
