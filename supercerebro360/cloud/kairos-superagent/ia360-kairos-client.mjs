// Browser-side companion for the isolated private IA360 -> Kairós diagnostic.
// No UI changes, secrets, model calls, external URLs, retries or production activation.
// The existing IA360 owner-session transport must be injected by its trusted host.
export const KAIROS_CLIENT_SLOT='sjm.ia360.kairos.lab.v1';
export const KAIROS_CLIENT_PATH='/api/kairos-lab';
const schema='sjm.ia360.kairos-client.v1';
const id=/^[A-Za-z0-9_-]{3,96}$/;
const hash=/^[a-f0-9]{64}$/;
const receiptId=/^rec_[a-f0-9]{48}$/;
const executionId=/^kr-[a-f0-9]{32}$/;
const exact=(x,keys)=>x!==null&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const match=(x,re)=>typeof x==='string'&&re.test(x);
const iso=x=>typeof x==='string'&&Number.isFinite(Date.parse(x))&&new Date(x).toISOString()===x;
const blocked=(code,requestId,recoveryOnly=false)=>({ok:false,code,requestId:requestId??null,recoveryOnly,labOnly:true,cloudVerified:false,dispatchAuthorized:false});
function receiptShape(r,requestId){
 return exact(r,['requestId','receiptId','executionId','sha256','submittedAt','confirmedAt','executed','reopened'])&&
  r.requestId===requestId&&match(r.receiptId,receiptId)&&match(r.executionId,executionId)&&match(r.sha256,hash)&&
  iso(r.submittedAt)&&iso(r.confirmedAt)&&Date.parse(r.confirmedAt)>=Date.parse(r.submittedAt)&&
  typeof r.executed==='boolean'&&r.reopened===!r.executed;
}
function sameReceipt(a,b){
 return ['requestId','receiptId','executionId','sha256','submittedAt'].every(k=>a[k]===b[k]);
}
function decode(raw){
 if(raw===null)return null;
 const s=JSON.parse(raw);
 if(!exact(s,['schema','requestId','status','receipt'])||s.schema!==schema||!match(s.requestId,id)||
  !['held','cached'].includes(s.status)||(s.status==='held'?s.receipt!==null:!receiptShape(s.receipt,s.requestId)))throw Error('invalid_slot');
 return s;
}
function checkedResponse(data,requestId,operation,previous){
 if(!exact(data,['ok','code','receipt','labOnly','cloudVerified','dispatchAuthorized'])||
  data.ok!==true||data.code!=='verified_lab'||data.labOnly!==true||data.cloudVerified!==false||data.dispatchAuthorized!==false||
  !receiptShape(data.receipt,requestId)||data.receipt.executed!==(operation==='submit')||
  (previous&&!sameReceipt(previous,data.receipt)))return null;
 return data.receipt;
}
export function createKairosLabClient({storage,locks,request,randomUUID=()=>globalThis.crypto.randomUUID(),timeoutMs=15000}={}){
 // Real use needs origin-wide Web Locks; no unsafe per-tab fallback.
 const configured=storage&&typeof storage.getItem==='function'&&typeof storage.setItem==='function'&&
  locks&&typeof locks.request==='function'&&typeof request==='function'&&typeof randomUUID==='function'&&
  Number.isSafeInteger(timeoutMs)&&timeoutMs>=100&&timeoutMs<=30000;
 async function withLock(action){
  if(!configured)return blocked('trusted_browser_storage_or_lock_unavailable');
  try{return await locks.request(KAIROS_CLIENT_SLOT,{mode:'exclusive'},action);}
  catch{return blocked('slot_unavailable_no_new_order',null,true);}
 }
 function read(){return decode(storage.getItem(KAIROS_CLIENT_SLOT));}
 function save(s){
  const raw=JSON.stringify(s);
  storage.setItem(KAIROS_CLIENT_SLOT,raw);
  if(storage.getItem(KAIROS_CLIENT_SLOT)!==raw)throw Error('local_slot_not_persisted');
  return raw;
 }
 async function perform(operation){
  return withLock(async()=>{
   let s,raw;
   try{raw=storage.getItem(KAIROS_CLIENT_SLOT);s=decode(raw);}
   catch{return blocked('slot_corrupt_or_unavailable_no_new_order',null,true);}
   if(operation==='submit'){
    if(s)return blocked('already_reserved_recover_only',s.requestId,true);
    // Persist identity BEFORE touching the transport, even if a later request fails.
    let requestId;
    try{
     requestId='ia360_'+randomUUID();
     if(!match(requestId,id))throw Error('invalid_request_id');
     s={schema,requestId,status:'held',receipt:null};
     raw=save(s);
    }catch{return blocked('reservation_not_confirmed_no_submit',requestId,true);}
   }else{
    if(!s)return blocked('no_existing_order_to_recover');
   }
   try{if(storage.getItem(KAIROS_CLIENT_SLOT)!==raw)throw Error('slot_changed');}
   catch{return blocked('slot_changed_no_submit',s.requestId,true);}
   let response,data,timer;
   const abort=new AbortController();
   try{
    // Bound the client wait, not the executor. A timeout leaves the slot held,
    // even if a transport ignores the signal and the server later completes.
    const deadline=new Promise((_,reject)=>{
     timer=setTimeout(()=>{abort.abort();reject(Error('client_deadline'));},timeoutMs);
    });
    const readResponse=async()=>{
     // The injected transport reuses the existing session. It MUST NOT retry
     // POSTs or follow redirects; no credential creation or storage here.
     response=await request(KAIROS_CLIENT_PATH,{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',
      signal:abort.signal,headers:{'Content-Type':'application/json'},body:JSON.stringify({operation,requestId:s.requestId})});
     if(response?.status!==200||response.redirected===true||typeof response.json!=='function')return null;
     return response.json();
    };
    data=await Promise.race([readResponse(),deadline]);
    if(data===null)return blocked('unverified_recover_only',s.requestId,true);
   }catch{return blocked('transport_unconfirmed_recover_only',s.requestId,true);}
   finally{clearTimeout(timer);}
   const receipt=checkedResponse(data,s.requestId,operation,s.receipt);
   if(!receipt)return blocked('receipt_mismatch_recover_only',s.requestId,true);
   try{
    if(storage.getItem(KAIROS_CLIENT_SLOT)!==raw)throw Error('slot_changed');
    save({...s,status:'cached',receipt});
   }catch{return blocked('receipt_not_saved_recover_only',s.requestId,true);}
   // This is a checked response from the lab ingress, not evidence of live cloud.
   return {ok:true,code:'verified_lab',receipt,labOnly:true,cloudVerified:false,dispatchAuthorized:false};
  });
 }
 return Object.freeze({
  submit:()=>perform('submit'),
  recover:()=>perform('recover'),
  // Cache is for locating the held order, never automatic "verified" UI state.
  inspect:()=>withLock(async()=>{
   try{const s=read();return {ok:true,status:s?.status??'empty',requestId:s?.requestId??null,
    recoveryOnly:s!==null,cachedReceipt:s?.receipt??null,cloudVerified:false,labOnly:true,dispatchAuthorized:false};}
   catch{return blocked('slot_corrupt_or_unavailable_no_new_order',null,true);}
  })
 });
}
