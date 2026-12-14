// Private adapter for the already existing Supabase owner login.
// Never use a service key or trust unverified browser claims. No queue writes.
const uuid=/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/;
export function makeSupabaseOwnerReader(config, fetcher=fetch){
 const {base,publicKey,owner,audience,panel}=config;
 if(!/^https:\/\/[a-z0-9]+\.supabase\.co$/.test(base)||!/^sb_publishable_[A-Za-z0-9_-]+$/.test(publicKey)||!uuid.test(owner)||!audience||!panel)throw Error('invalid configuration');
 return async function readTrustedOwnerSession(request,signal){
  try{
   const raw=request.headers.get('authorization')??'';
   const match=/^Bearer ([A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)$/.exec(raw);
   if(!match||raw.length>8192||signal?.aborted)return null;
   const token=match[1];
   const headers={apikey:publicKey,Authorization:raw,'Content-Type':'application/json'};
   const opts={headers,redirect:'error',cache:'no-store',signal};
   // Authenticate the exact access token remotely before consuming its claims.
   const res=await fetcher(base+'/auth/v1/user',{...opts,method:'GET'});
   if(!res.ok||signal?.aborted)return null;
   const user=await res.json();
   const claims=JSON.parse(Buffer.from(token.split('.')[1],'base64url').toString('utf8'));
   const expiresAtMs=claims.exp*1000;
   if(user.id!==owner||user.is_anonymous===true||claims.sub!==owner||claims.iss!==base+'/auth/v1'||claims.aud!=='authenticated'||claims.role!=='authenticated'||claims.is_anonymous===true||!uuid.test(claims.session_id)||!Number.isSafeInteger(claims.exp)||!Number.isSafeInteger(expiresAtMs)||expiresAtMs<=Date.now())return null;
   // Existing read-only RPC independently checks active session and single owner allowlist.
   // The snapshot action cannot enqueue a diagnostic or an Operativo order.
   const check=await fetcher(base+'/rest/v1/rpc/sjm_control_diagnostic_pilot_v1',{...opts,method:'POST',body:JSON.stringify({p_action:'snapshot',p_key:null})});
   if(!check.ok||signal?.aborted)return null;
   const result=await check.json();
   if(result?.scope!=='read_only_status_snapshot'||result.activation_verified!==false||signal?.aborted||expiresAtMs<=Date.now())return null;
   return Object.freeze({authenticated:true,subject:owner,audience,panel,kind:'owner_session',sessionId:claims.session_id,expiresAtMs});
  }catch{return null;}
 };
}
