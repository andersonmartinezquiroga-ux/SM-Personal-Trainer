import {test} from "node:test";
import assert from "node:assert/strict";
import {handle} from "./handler.ts";
const DEVICE="7b0f4090-063d-4a33-a1bb-88cb9d392bb2";
const OWNER="1d342d73-1234-4321-aaaa-0123456789ab";
const BASE="https://unit.invalid";
const TOKEN="Bearer synthetic.unit.token.12345678";
const env=k=>({SUPABASE_URL:BASE,SUPABASE_ANON_KEY:"unit-public",SUPABASE_SERVICE_ROLE_KEY:"unit-service"})[k];
const good={ok:true,device_id:DEVICE,last_seen_at:"2026-12-05T19:14:00Z",scope:"heartbeat_only",hardware_verified:false,remote_execution:false};
const req=(body,token=TOKEN,method="POST")=>new Request(BASE,{method,headers:{Authorization:token},...(method==="POST"?{body:JSON.stringify(body)}:{})});
function fixture(auth=200,rpc=200,ack=good){
  const calls=[];
  const mock=async(url,options)=>{
    calls.push({url,options});
    return calls.length===1?Response.json({id:OWNER},{status:auth}):Response.json(ack,{status:rpc});
  };
  return {calls,mock};
}
test("identity bound to authenticated owner; only scoped response",async()=>{
  const {calls,mock}=fixture(200,200,{...good,internal:"must-not-leak"});
  const r=await handle(req({device_id:DEVICE,enroll:true}),env,mock);
  assert.equal(r.status,200);assert.deepEqual(await r.json(),good);
  assert.equal(calls[0].url,BASE+"/auth/v1/user");
  assert.equal(calls[0].options.headers.apikey,"unit-public");
  assert.equal(calls[0].options.headers.Authorization,TOKEN);
  assert.deepEqual(JSON.parse(calls[1].options.body),{p_owner_id:OWNER,p_device_id:DEVICE,p_enroll:true});
  assert.equal(calls[1].options.headers.Authorization,"Bearer unit-service");
  assert.ok(calls.every(c=>c.options.redirect==="error"));
});
test("reject malformed, oversized, owner injection, missing auth before any network",async()=>{
  for(const [body,token,method,status] of [
    [{device_id:DEVICE,enroll:true},"","POST",401],
    [{device_id:DEVICE,enroll:true},TOKEN,"GET",405],
    [{device_id:DEVICE,enroll:true,owner_id:OWNER},TOKEN,"POST",400],
    [{device_id:[DEVICE],enroll:true},TOKEN,"POST",400],
    [{device_id:DEVICE,enroll:"true"},TOKEN,"POST",400],
    [{device_id:"x".repeat(600),enroll:true},TOKEN,"POST",413]]){
    const {calls,mock}=fixture();
    assert.equal((await handle(req(body,token,method),env,mock)).status,status);
    assert.equal(calls.length,0);
  }
});
test("invalid auth never calls RPC; unauthorized owner is refused",async()=>{
  let f=fixture(401);
  assert.equal((await handle(req({device_id:DEVICE,enroll:false}),env,f.mock)).status,401);
  assert.equal(f.calls.length,1);
  f=fixture(200,403);
  assert.equal((await handle(req({device_id:DEVICE,enroll:false}),env,f.mock)).status,403);
});
test("deny unsafe and malformed receipts",async()=>{
  for(const changes of [{remote_execution:true},{hardware_verified:true},{device_id:OWNER},{last_seen_at:"bad"},{scope:"shell"}]){
    const f=fixture(200,200,{...good,...changes});
    assert.equal((await handle(req({device_id:DEVICE,enroll:false}),env,f.mock)).status,502);
  }
});
