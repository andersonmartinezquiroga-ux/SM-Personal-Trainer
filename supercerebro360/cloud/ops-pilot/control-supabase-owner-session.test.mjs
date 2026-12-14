import test from 'node:test';
import assert from 'node:assert/strict';
import {makeSupabaseOwnerReader} from './control-supabase-owner-session.mjs';
const config={base:'https://example.supabase.co',publicKey:'sb_publishable_test',owner:'11111111-1111-4111-8111-111111111111',audience:'control-lab',panel:'alternate-lab'};
const sid='22222222-2222-4222-8222-222222222222';
function fixture(overrides={},behavior={}){
 const claims={sub:config.owner,iss:config.base+'/auth/v1',aud:'authenticated',role:'authenticated',session_id:sid,exp:Math.floor(Date.now()/1000)+60,...overrides};
 const token='e30.'+Buffer.from(JSON.stringify(claims)).toString('base64url')+'.fake';
 const request=new Request('https://panel.example.test/ops/piloto',{headers:{authorization:'Bearer '+token}});
 const calls=[];
 const fetcher=async(url,opts)=>{
  calls.push({url,opts});
  if(url.endsWith('/user'))return Response.json(behavior.user??{id:config.owner},{status:behavior.userStatus??200});
  if(behavior.abort)behavior.abort.abort();
  return Response.json(behavior.snapshot??{scope:'read_only_status_snapshot',activation_verified:false},{status:behavior.snapshotStatus??200});
 };
 return {read:makeSupabaseOwnerReader(config,fetcher),request,calls,token};
}
test('valid remote owner and active session produce only the required identity',async()=>{
 const q=fixture(); const r=await q.read(q.request);
 assert.equal(r.sessionId,sid);assert.equal(r.subject,config.owner);assert.equal(r.kind,'owner_session');assert.equal(q.calls.length,2);assert.deepEqual(JSON.parse(q.calls[1].opts.body),{p_action:'snapshot',p_key:null});assert.equal(q.calls[0].opts.headers.Authorization,'Bearer '+q.token);assert.equal(q.calls[1].opts.redirect,'error');assert.ok(Object.isFrozen(r));
});
test('forged token rejected by Auth never reaches RPC',async()=>{
 const q=fixture({}, {userStatus:401});assert.equal(await q.read(q.request),null);assert.equal(q.calls.length,1);
});
test('different owner, service token, foreign issuer, missing session or expiry denied',async()=>{
 for(const overrides of [{sub:sid},{role:'service_role'},{iss:'https://other.supabase.co/auth/v1'},{session_id:null},{exp:1},{is_anonymous:true},{aud:'other'}]){const q=fixture(overrides);assert.equal(await q.read(q.request),null);assert.equal(q.calls.length,1);}
});
test('revoked session and wrong RPC scope yield no grant',async()=>{
 for(const behavior of [{snapshotStatus:403},{snapshot:{scope:'internal_diagnostic_only',activation_verified:false}},{snapshot:{scope:'read_only_status_snapshot',activation_verified:true}}]){const q=fixture({},behavior);assert.equal(await q.read(q.request),null);assert.equal(q.calls.length,2);}
});
test('anonymous Auth response, absent bearer and abort fail closed',async()=>{
 const q=fixture({}, {user:{id:config.owner,is_anonymous:true}});assert.equal(await q.read(q.request),null);
 assert.equal(await q.read(new Request('https://panel.example.test')),null);assert.equal(q.calls.length,1);
 const abort=new AbortController();const x=fixture({}, {abort});assert.equal(await x.read(x.request,abort.signal),null);
});
test('reject non-publishable keys and foreign service hosts',()=>{
 assert.throws(()=>makeSupabaseOwnerReader({...config,publicKey:'sb_secret_test'}));assert.throws(()=>makeSupabaseOwnerReader({...config,base:'https://other.example.test'}));
});
