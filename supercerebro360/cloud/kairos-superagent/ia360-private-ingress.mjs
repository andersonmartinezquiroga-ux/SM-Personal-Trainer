// Isolated server-side candidate for IA360 -> Kairós. Not a deployed endpoint.
// Mount only behind an existing, trusted owner-session verifier and on an
// authorized persistent laboratory directory. No client-held Kairós key.
// It never calls a model, dispatches WORK, changes schedules or sends applications.
import {createHmac} from 'node:crypto';
import {canonicalLabOrder,submitAuthenticatedLabOrder,recoverAuthenticatedLabOrder} from './authenticated-order.mjs';
import {evaluateIntegrationProof} from '../../../lab/integration/integration-proof.mjs';

export const KAIROS_LAB_PATH='/api/kairos-lab';
const ORDER_SCHEMA='sjm.kairos.lab-order.v1';
const OWNER_SCOPE='kairos.lab.diagnostic';
const MAX_BODY_BYTES=512;
const sha=/^[a-f0-9]{64}$/;
const identifier=/^[A-Za-z0-9_-]{3,96}$/;
const validId=x=>typeof x==='string'&&identifier.test(x);
const exact=(x,keys)=>x!==null&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const iso=x=>typeof x==='string'&&Number.isFinite(Date.parse(x))&&new Date(x).toISOString()===x;
function originIsValid(x){
 try{const parsed=new URL(x);return parsed.origin===x&&(parsed.protocol==='https:'||(parsed.protocol==='http:'&&parsed.hostname==='127.0.0.1'));}
 catch{return false;}
}
function signedEnvelope(job,key){
 return {schema:ORDER_SCHEMA,job,mac:createHmac('sha256',key).update(ORDER_SCHEMA+'\0'+JSON.stringify(job)).digest('hex')};
}
function write(res,status,body){
 res.statusCode=status;
 res.setHeader('Content-Type','application/json; charset=utf-8');
 res.setHeader('Cache-Control','private, no-store, max-age=0');
 res.setHeader('X-Content-Type-Options','nosniff');
 res.setHeader('X-Robots-Tag','noindex');
 res.setHeader('Connection','close');
 res.end(JSON.stringify({...body,labOnly:true,cloudVerified:false,dispatchAuthorized:false}));
}
const reject=(res,status,code,extra={})=>write(res,status,{ok:false,code,...extra});
async function readInput(req){
 const rawLength=req.headers['content-length'];
 if(rawLength!==undefined&&(!/^\d+$/.test(rawLength)||Number(rawLength)>MAX_BODY_BYTES))return {status:413,code:'body_too_large'};
 const chunks=[];let bytes=0;
 try{
  // Bounded chunked requests too; don't destroy the socket before a 413 can be returned.
  for await(const chunk of req.iterator({destroyOnReturn:false})){
   bytes+=chunk.length;
   if(bytes>MAX_BODY_BYTES){req.pause();return {status:413,code:'body_too_large'};}
   chunks.push(chunk);
  }
  if(rawLength!==undefined&&Number(rawLength)!==bytes)return {status:400,code:'body_length_mismatch'};
  const parsed=JSON.parse(Buffer.concat(chunks).toString('utf8'));
  if(!exact(parsed,['operation','requestId'])||!['submit','recover'].includes(parsed.operation)||
    !validId(parsed.requestId))return {status:400,code:'invalid_lab_order'};
  return {input:parsed};
 }catch{return {status:400,code:'invalid_json'};}
}

// Validate the same ID and receipt at the HTTP boundary, not merely HTTP 200.
// Only return the minimal synthetic evidence; never echo authorization or raw errors.
function correlated(result,job,operation){
 const p=result?.proof;
 if(result?.ok!==true||result.code!=='verified'||result.labOnly!==true||
    result.dispatchAuthorized!==false||result.requestId!==job.requestId||
    typeof result.sha256!=='string'||!sha.test(result.sha256)||
    (operation==='submit'?result.executed!==true:result.executed!==false||result.reopened!==true)||
    !p||p.requestId!==job.requestId||p.target!==job.target||!iso(p.submittedAt)||
    !evaluateIntegrationProof(p).integrated||
    !validId(p.acceptance.receiptId)||!validId(p.execution.executionId)||
    p.result.sha256!==result.sha256||!iso(p.readback.confirmedAt)||
    Date.parse(p.readback.confirmedAt)<Date.parse(p.submittedAt))return null;
 // Select only contract fields, do not forward arbitrary backend properties.
 return {requestId:job.requestId,receiptId:p.acceptance.receiptId,executionId:p.execution.executionId,
  sha256:result.sha256,submittedAt:p.submittedAt,confirmedAt:p.readback.confirmedAt,
  executed:operation==='submit',reopened:operation==='recover'};
}

export function createPrivateKairosIngress({verifyOwnerSession,allowedOrigin,labDir,kairosKey}={}){
 // This explicit trusted dependency is the missing live wiring: no default
 // authentication, no browser-controlled approval flag and no env/secret creation.
 if(typeof verifyOwnerSession!=='function'||!originIsValid(allowedOrigin)||
   typeof labDir!=='string'||!labDir||!Buffer.isBuffer(kairosKey)||kairosKey.length<32)throw Error('trusted_lab_configuration_required');
 const key=Buffer.from(kairosKey);
 return async function handle(req,res){
  try{
   if(req.url!==KAIROS_LAB_PATH)return reject(res,404,'route_not_found');
   if(req.method!=='POST'){res.setHeader('Allow','POST');return reject(res,405,'method_not_allowed');}
   // Origin restricts browser requests. It is NOT authentication.
   if(req.headers.origin!==allowedOrigin)return reject(res,403,'origin_denied');
   const auth=req.headers.authorization;
   if(typeof auth!=='string'||auth.length>4096||!/^Bearer [^\s]+$/.test(auth))return reject(res,401,'owner_session_required');
   let principal;
   try{principal=await verifyOwnerSession(auth);}
   catch{return reject(res,503,'owner_verifier_unavailable');}
   if(principal?.authenticated!==true)return reject(res,401,'owner_session_unverified');
   if(principal.owner!==true||principal.scope!==OWNER_SCOPE)return reject(res,403,'owner_scope_denied');
   if(typeof req.headers['content-type']!=='string'||!/^application\/json(?:\s*;\s*charset=utf-8)?$/i.test(req.headers['content-type']))return reject(res,415,'json_required');
   const parsed=await readInput(req);
   if(!parsed.input)return reject(res,parsed.status,parsed.code);
   const {operation,requestId}=parsed.input;
   // The authenticated owner can request only this harmless diagnostic; no
   // supplied target, action, url, prompt, token, payload or execution permission.
   const job=canonicalLabOrder({requestId,target:'kairos_lab',action:'diagnostic.health',payload:{}});
   const envelope=signedEnvelope(job,key);
   // Recovery uses the existing read-only operation; no submit fallback.
   const result=await (operation==='submit'?submitAuthenticatedLabOrder:recoverAuthenticatedLabOrder)({dir:labDir,envelope,key});
   const receipt=correlated(result,job,operation);
   if(!receipt)return reject(res,409,'unverified_reconcile_no_retry',{requestId,recoveryOnly:true,executed:result?.executed===true?true:result?.executed===false?false:null});
   return write(res,200,{ok:true,code:'verified_lab',receipt});
  }catch{
   if(!res.headersSent)return reject(res,503,'unverified_reconcile_no_retry',{recoveryOnly:true,executed:null});
   if(!res.writableEnded)res.end();
  }
 };
}
