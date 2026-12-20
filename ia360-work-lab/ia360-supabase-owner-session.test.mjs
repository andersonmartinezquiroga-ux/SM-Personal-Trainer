import {test} from 'node:test';
import assert from 'node:assert/strict';
import {Readable} from 'node:stream';
import {createSupabaseOwnerSession} from './ia360-supabase-owner-session.mjs';
import {createIA360SupabaseConvergedMount} from './ia360-supabase-converged-mount.mjs';
const uid='123e4567-e89b-42d3-a456-426614174000',other='123e4567-e89b-42d3-a456-426614174001',owner='synthetic-owner-gateway',origin='https://private.example';
const config={projectUrl:'https://dfqjwlsgqetyxdrsuviy.supabase.co',publishableKey:'sb_publishable_synthetic',allowedSupabaseUserId:uid,labOwnerId:owner};
const authReq={headers:{authorization:'Bearer synthetic.token.fixture'}};
const ok=x=>new Response(JSON.stringify(x),{status:200});
test('existing getUser + owner gate must both pass; identity cannot be forged',async()=>{
 const calls=[];
 const auth=createSupabaseOwnerSession({...config,fetchImpl:async(url,opt)=>{calls.push([new URL(url).pathname,opt.method]);return new URL(url).pathname==='/auth/v1/user'?ok({id:uid}):ok({fecha:'synthetic',radares:[]})}});
 const s=await auth.verifySession(authReq);assert.equal((await auth.authenticate(s)).ownerId,owner);
 assert.equal(await auth.authenticate({ownerId:owner}),null);
 assert.deepEqual(calls,[['/auth/v1/user','GET'],['/rest/v1/rpc/sjm_c360_mobile_read_v1','POST']]);
});
test('foreign account, unauthorized gate and expired credentials never get a session; 522 is unavailable',async()=>{
 let count=0;
 const foreign=createSupabaseOwnerSession({...config,fetchImpl:async()=>{count++;return ok({id:other})}});
 assert.equal(await foreign.verifySession(authReq),null);assert.equal(count,1);
 const gate=createSupabaseOwnerSession({...config,fetchImpl:async url=>url.endsWith('/auth/v1/user')?ok({id:uid}):new Response('{}',{status:403})});
 assert.equal(await gate.verifySession(authReq),null);
 const expired=createSupabaseOwnerSession({...config,fetchImpl:async()=>new Response('{}',{status:401})});
 assert.equal(await expired.verifySession(authReq),null);
 const down=createSupabaseOwnerSession({...config,fetchImpl:async()=>new Response('{}',{status:522})});
 await assert.rejects(down.verifySession(authReq),/AUTH_BACKEND_UNAVAILABLE/);
 assert.throws(()=>createSupabaseOwnerSession({...config,projectUrl:'https://other.example'}),/OWNER_AUTH_NOT_CONFIGURED/);
});
async function invoke(mount,method,url,headers,body){
 const req=Readable.from(body?[JSON.stringify(body)]:[]);req.method=method;req.url=url;req.headers=headers;
 const r={writeHead(s){this.status=s},end(b){this.body=JSON.parse(b)}};
 assert.equal(await mount(req,r),true);return r;
}
test('real mount routes: 522 has no DB or insert; authorized session returns scope; foreign origin rejected before auth',async()=>{
 let authCalls=0,preflightCalls=0,dbCalls=0;let down=true;
 const db={query:async()=>{dbCalls++;throw Error('no db query expected in readiness request')}};
 const mount=createIA360SupabaseConvergedMount({db,ownerSession:{...config,fetchImpl:async url=>{authCalls++;return down?new Response('{}',{status:522}):url.endsWith('/auth/v1/user')?ok({id:uid}):ok({fecha:'fixture',radares:[]})}},verifyPlannerTarget:async()=>{preflightCalls++;return true},readForOwner:async()=>({records:[]}),privateUiOrigin:origin});
 assert.equal((await invoke(mount,'GET','/api/ia360/session',authReq.headers)).status,503);
 assert.equal(preflightCalls,0);assert.equal(dbCalls,0);
 down=false;
 const ready=await invoke(mount,'GET','/api/ia360/session',authReq.headers);
 assert.equal(ready.status,200);assert.match(ready.body.session.scope,/^[0-9a-f]{64}$/);assert.equal(ready.body.session.approvalRequired,true);
 const before=authCalls;
 assert.equal((await invoke(mount,'POST','/api/ia360/tasks',{...authReq.headers,origin:'https://evil.example'},{})).status,401);
 assert.equal(authCalls,before);assert.equal(dbCalls,0);
});
