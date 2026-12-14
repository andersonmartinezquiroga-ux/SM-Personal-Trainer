import assert from 'node:assert/strict';
import {inspectBrain} from './brain_readiness.mjs';
const base='https://dfqjwlsgqetyxdrsuviy.supabase.co';
const accessToken='synthetic-owner-token',publicKey='synthetic-public-key';
const validStatus={ok:true,component:'SJM_BRAIN_HYBRID_V1',independent_model_configured:true};
const validTests={ok:true,component:'SJM_INDEPENDENT_ADAPTER_V1',tests:[{pass:true}],externalRequestsMade:0,executedActions:0,serverConfigured:true};
async function test(responses,expected,overrides={}){
 const calls=[];
 const request=async (url,opts)=>{
   assert.equal(url,base+'/functions/v1/sjm_brain_hybrid_v1');
   assert.equal(opts.redirect,'error');
   assert.equal(opts.cache,'no-store');
   assert.equal(opts.headers.Authorization,'Bearer '+accessToken);
   assert.equal(opts.headers.apikey,publicKey);
   const body=JSON.parse(opts.body);
   assert.deepEqual(Object.keys(body),['action']);
   calls.push(body.action);
   const r=responses.shift();
   if(r instanceof Error) throw r;
   assert.ok(r);
   return new Response(JSON.stringify(r.body),{status:r.status});
 };
 const result=await inspectBrain({base,accessToken,publicKey,request,...overrides});
 assert.equal(result.state,expected);
 assert.equal(result.inference_verified,false);
 assert.notEqual(result.cost_verified,true);
 assert.notEqual(result.autonomy_verified,true);
 assert.deepEqual(calls,calls.length===2?['status','independent_self_test']:calls.length===1?['status']:[]);
 assert.equal(responses.length,0);
}
const ok=body=>({status:200,body});
await test([],'owner_session_required',{accessToken:''});
await test([{status:401,body:{}}],'owner_authorization_required');
await test([{status:403,body:{}}],'owner_authorization_required');
await test([{status:503,body:{}}],'status_unverified');
await test([ok({ok:true,component:'wrong'})],'status_unverified');
await test([ok(validStatus),ok(validTests)],'configured_cost_unverified');
await test([ok({...validStatus,independent_model_configured:false}),ok({...validTests,serverConfigured:false})],'model_not_verified');
await test([ok(validStatus),ok({...validTests,externalRequestsMade:1})],'diagnostics_unverified');
await test([ok(validStatus),ok({...validTests,executedActions:1})],'diagnostics_unverified');
await test([ok(validStatus),ok({...validTests,tests:[{pass:false}]})],'diagnostics_unverified');
await test([ok(validStatus),ok({...validTests,tests:[]})],'diagnostics_unverified');
await test([new Error('network failure')],'connection_unverified');
for(const bad of ['http://dfqjwlsgqetyxdrsuviy.supabase.co','https://example.org','https://dfqjwlsgqetyxdrsuviy.supabase.co/private','https://dfqjwlsgqetyxdrsuviy.supabase.co/?q=1']){
 await assert.rejects(inspectBrain({base:bad,accessToken,publicKey,request:()=>{throw new Error('must never send')}}),/endpoint not allowed/);
}
console.log('CLOUD_BRAIN_ADAPTER_PASS cases=16 external_requests=0 synthetic_transport=1 inference_claims=0 cost_claims=0');
