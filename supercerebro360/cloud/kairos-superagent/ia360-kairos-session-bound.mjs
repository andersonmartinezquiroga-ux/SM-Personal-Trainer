// Owner continuity layer for the existing IA360 private laboratory client.
// The caller must inject its existing trusted read-only session verifier and
// a transport that binds the ACTUAL session used for the request. No login,
// token creation, permission change, model, deployment or automatic re-send.
import {createKairosLabClient,KAIROS_CLIENT_SLOT} from './ia360-kairos-client.mjs';

export const KAIROS_BOUND_SCHEMA='sjm.ia360.kairos-session-bound.v1';
const OWNER_SCOPE='kairos.lab.diagnostic';
const opaque=/^[A-Za-z0-9_-]{3,128}$/;
const valid=x=>typeof x==='string'&&opaque.test(x);
const exact=(x,keys)=>x!==null&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const same=(a,b)=>a.subject===b.subject&&a.epoch===b.epoch;
const denied=(code,status,httpStatus)=>({ok:false,code,status,httpStatus:httpStatus??null,requestId:null,
 recoveryOnly:true,labOnly:true,cloudVerified:false,dispatchAuthorized:false});
function unavailable(){return denied('session_verifier_unavailable',503);}
function expired(){return denied('session_expired_or_unverified',401);}
function changed(){return denied('session_changed_no_receipt',403);}
function parseBound(raw){
 if(raw===null)return null;
 if(typeof raw!=='string'||raw.length>16000)throw Error('invalid_bound_slot');
 const record=JSON.parse(raw);
 if(record?.schema==='sjm.ia360.kairos-client.v1')throw Error('legacy_slot_unbound');
 if(!exact(record,['schema','ownerBinding','slot'])||record.schema!==KAIROS_BOUND_SCHEMA||
    !valid(record.ownerBinding)||typeof record.slot!=='string'||record.slot.length>12000)throw Error('invalid_bound_slot');
 return record;
}
function statusDenial(r){
 if(r===401)return denied('http_session_expired_or_unverified',401,401);
 if(r===403)return denied('http_owner_scope_denied',403,403);
 if(r===503)return denied('http_service_unavailable_recover_only',503,503);
 return null;
}

export function createSessionBoundKairosLabClient({storage,locks,readSession,request,randomUUID,timeoutMs=15000,sessionTimeoutMs=3000,onSessionInvalidated}={}){
 let viewGeneration=0;
 const configured=typeof readSession==='function'&&typeof request==='function'&&
  storage&&typeof storage.getItem==='function'&&typeof storage.setItem==='function'&&
  locks&&typeof locks.request==='function'&&Number.isSafeInteger(timeoutMs)&&timeoutMs>=100&&timeoutMs<=30000&&
  Number.isSafeInteger(sessionTimeoutMs)&&sessionTimeoutMs>=100&&sessionTimeoutMs<=10000;

 // A verifier is a read of the existing session, not a refresh/login attempt.
 // Subject is a stable opaque owner identifier; epoch changes on session change.
 // Neither a token nor epoch is stored. Ignore any other session fields.
 async function current(){
  let timer;const abort=new AbortController();
  try{
   const deadline=new Promise((_,reject)=>{timer=setTimeout(()=>{abort.abort();reject(Error('session_deadline'));},sessionTimeoutMs);});
   const value=await Promise.race([Promise.resolve().then(()=>readSession({signal:abort.signal})),deadline]);
   if(value?.status===401)return expired();
   if(value?.status===503)return unavailable();
   if(value?.status===403)return denied('owner_scope_denied',403);
   if(value?.status!==200)return unavailable();
   if(value.authenticated!==true)return expired();
   if(value.owner!==true||value.scope!==OWNER_SCOPE)return denied('owner_scope_denied',403);
   if(!valid(value.subject)||!valid(value.epoch))return unavailable();
   return {ok:true,subject:value.subject,epoch:value.epoch};
  }catch{return unavailable();}
  finally{clearTimeout(timer);}
 }

 async function perform(operation){
  if(!configured)return denied('trusted_session_continuity_configuration_required',503);
  const generation=viewGeneration;
  try{return await locks.request(KAIROS_CLIENT_SLOT,{mode:'exclusive'},async()=>{
   if(generation!==viewGeneration)return changed();
   const initial=await current();
   if(generation!==viewGeneration)return changed();
   if(!initial.ok)return initial; // No reading or leaking another session's slot.
   let record,raw;
   try{raw=storage.getItem(KAIROS_CLIENT_SLOT);record=parseBound(raw);}
   catch(e){return denied(e.message==='legacy_slot_unbound'?'legacy_slot_unbound_no_new_order':'bound_slot_corrupt_no_new_order',409);}
   if(record&&record.ownerBinding!==initial.subject)return denied('order_belongs_to_another_owner',403);

   let active=true, gateFailure=null;
   const check=async()=>{
    if(generation!==viewGeneration)return changed();
    const present=await current();
    if(generation!==viewGeneration)return changed();
    if(!present.ok)return present;
    return same(initial,present)?null:changed();
   };
   const remember=error=>{if(error&&!gateFailure)gateFailure=error;return error;};

   // Reuse ONE existing storage key and the existing lock. Under this outer
   // origin-wide lock the inner client only sees its own v1 serialized slot.
   // Older unbound reservations are deliberately not adopted or overwritten.
   const guardedStorage={
    getItem(name){
     if(!active||name!==KAIROS_CLIENT_SLOT||storage.getItem(name)!==raw)throw Error('bound_slot_changed');
     return record?.slot??null;
    },
    setItem(name,slot){
     if(!active||name!==KAIROS_CLIENT_SLOT||typeof slot!=='string'||slot.length>12000||
        storage.getItem(name)!==raw)throw Error('bound_slot_changed');
     const next={schema:KAIROS_BOUND_SCHEMA,ownerBinding:initial.subject,slot};
     const encoded=JSON.stringify(next);
     storage.setItem(name,encoded);
     if(storage.getItem(name)!==encoded)throw Error('bound_slot_not_persisted');
     raw=encoded;record=next;
    }
   };
   const alreadyLocked={request(name,options,fn){
    if(!active||name!==KAIROS_CLIENT_SLOT||options?.mode!=='exclusive')throw Error('outer_lock_required');
    return fn();
   }};
   const guardedRequest=async(path,options)=>{
    const pre=remember(await check());
    if(pre||!active||options.signal?.aborted)throw Error('session_not_current');
    // Third argument is LOCAL metadata, not a spoofable HTTP auth header.
    // The existing trusted transport must atomically use this exact session
    // or reject, and attest the subject/epoch it ACTUALLY used in its result.
    // The original path/body/HTTP contract is unchanged.
    const used=await request(path,options,Object.freeze({subject:initial.subject,epoch:initial.epoch}));
    const response=used?.response;
    const http=remember(statusDenial(response?.status));
    if(http)return {status:response.status}; // Never read error body.
    if(!active||options.signal?.aborted)throw Error('session_not_current');
    if(!used||used.subject!==initial.subject||used.epoch!==initial.epoch){
     remember(denied('transport_session_binding_unverified',403));throw Error('transport_binding');
    }
    const after=remember(await check());
    if(after||!active||options.signal?.aborted)throw Error('session_not_current');
    return {status:response?.status,redirected:response?.redirected,json:async()=>{
     if(!active||options.signal?.aborted||typeof response?.json!=='function')throw Error('response_unverified');
     const data=await response.json();
     const during=remember(await check());
     if(during||!active||options.signal?.aborted)throw Error('session_not_current');
     return data;
    }};
   };
   try{
    const inner=createKairosLabClient({storage:guardedStorage,locks:alreadyLocked,
     request:guardedRequest,randomUUID,timeoutMs});
    const result=await inner[operation]();
    // A late response after logout, account switch or epoch rotation is never
    // returned to the new session. Persistent history remains bound to owner A.
    const after=await check();
    if(after){
     if(gateFailure?.httpStatus)return {...after,httpStatus:gateFailure.httpStatus};
     return after;
    }
    if(gateFailure)return gateFailure;
    return result.ok===true?{...result,viewGeneration:generation}:result;
   }finally{active=false;}
  });}catch{return denied('owner_slot_unavailable_no_new_order',503);}
 }
 // The trusted UI session lifecycle calls this on logout/account/session change.
 // Invalidate in-flight view results and synchronously clear the displayed receipt
 // through the host's callback. No deletion of the durable slot or network call.
 function invalidateSession(){
  viewGeneration++;
  try{if(typeof onSessionInvalidated!=='function')return denied('view_cleanup_unconfirmed',503);
   const cleared=onSessionInvalidated();
   if(cleared&&typeof cleared.then==='function')return denied('view_cleanup_unconfirmed',503);
  }catch{return denied('view_cleanup_unconfirmed',503);}
  return {ok:true,code:'view_invalidated',recoveryOnly:true,labOnly:true,cloudVerified:false,dispatchAuthorized:false};
 }
 // The UI must check this on the same instance immediately before rendering
 // an asynchronous successful result; never render a stale view ticket.
 const isViewCurrent=ticket=>Number.isSafeInteger(ticket)&&ticket===viewGeneration;
 return Object.freeze({submit:()=>perform('submit'),recover:()=>perform('recover'),inspect:()=>perform('inspect'),invalidateSession,isViewCurrent});
}
