// Existing SJM Supabase Auth + owner gate. No login, new identity provider,
// credential creation, session storage, external dispatch, or fallback owner.
const UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const TOKEN=/^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/;
const unavailable=()=>Error('AUTH_BACKEND_UNAVAILABLE');
export function createSupabaseOwnerSession({
 projectUrl,publishableKey,allowedSupabaseUserId,labOwnerId,
 readAccessToken=req=>typeof req.headers?.authorization==='string'&&req.headers.authorization.startsWith('Bearer ')?req.headers.authorization.slice(7):null,
 fetchImpl=fetch,timeoutMs=8000
}={}){
 if(projectUrl!=='https://dfqjwlsgqetyxdrsuviy.supabase.co'||
    typeof publishableKey!=='string'||!/^sb_publishable_[A-Za-z0-9_-]+$/.test(publishableKey)||
    !UUID.test(allowedSupabaseUserId||'')||typeof labOwnerId!=='string'||!labOwnerId.trim()||
    typeof readAccessToken!=='function'||typeof fetchImpl!=='function'||
    !Number.isSafeInteger(timeoutMs)||timeoutMs<100||timeoutMs>10000)throw Error('OWNER_AUTH_NOT_CONFIGURED');
 const verified=new WeakSet();
 async function request(path,token,method){
  let res;
  try{res=await fetchImpl(projectUrl+path,{method,redirect:'error',cache:'no-store',
   headers:{authorization:'Bearer '+token,apikey:publishableKey,accept:'application/json',
    ...(method==='POST'?{'content-type':'application/json'}:{})},
   ...(method==='POST'?{body:'{}'}:{}),signal:AbortSignal.timeout(timeoutMs)});}
  catch{throw unavailable()}
  if([401,403].includes(res.status))return null;
  if(!res.ok)throw unavailable();
  try{return await res.json()}catch{throw unavailable()}
 }
 return Object.freeze({
  async verifySession(req){
   const token=await readAccessToken(req);
   if(typeof token!=='string'||token.length>8192||!TOKEN.test(token))return null;
   const user=await request('/auth/v1/user',token,'GET');
   if(!user||user.id!==allowedSupabaseUserId)return null;
   // Reuse the exact owner authorization check used by the existing Kairós panel.
   // Never infer authorization from email, editable user_metadata, or client fields.
   const gate=await request('/rest/v1/rpc/sjm_c360_mobile_read_v1',token,'POST');
   if(!gate||!gate.fecha||!Array.isArray(gate.radares))return null;
   const session=Object.freeze({ownerId:labOwnerId});
   verified.add(session);return session;
  },
  async authenticate(session){return session&&typeof session==='object'&&verified.has(session)?session:null}
 });
}
