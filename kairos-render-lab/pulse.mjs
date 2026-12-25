import {createPublicKey,verify} from "node:crypto";
const REPO="andersonmartinezquiroga-ux/SM-Personal-Trainer";
const WORKFLOW=".github/workflows/kairos-pulso-general-15m.yml";
const AUD="sjm-kairos-pulse-v1";
const JWKS="https://token.actions.githubusercontent.com/.well-known/jwks";
const scope=["registro","memoria_operativa","respaldo_cron_15m"];
let keys=[],at=0;
export async function authorizePulse(raw){
 try{
  if(typeof raw!=="string"||raw.length>8500)return false;
  const p=raw.split(".");if(p.length!==3)return false;
  const h=JSON.parse(Buffer.from(p[0],"base64url")),v=JSON.parse(Buffer.from(p[1],"base64url"));
  const now=Math.floor(Date.now()/1000);
  if(h.alg!=="RS256"||!h.kid||v.iss!=="https://token.actions.githubusercontent.com"||v.aud!==AUD||v.repository!==REPO||v.ref!=="refs/heads/main"||v.repository_id!=="1340977588"||v.repository_owner_id!=="317761897"||v.workflow_ref!==REPO+"/"+WORKFLOW+"@refs/heads/main"||!["repo:"+REPO+":ref:refs/heads/main","repo:andersonmartinezquiroga-ux@317761897/SM-Personal-Trainer@1340977588:ref:refs/heads/main"].includes(v.sub)||!Number.isFinite(v.iat)||!Number.isFinite(v.exp)||v.exp<now||v.iat>now+30||now-v.iat>600||v.exp-v.iat>900)return false;
  if(Date.now()-at>300000||!keys.length){const r=await fetch(JWKS,{signal:AbortSignal.timeout(8000)});if(!r.ok)return false;keys=(await r.json()).keys;at=Date.now();}
  const k=keys.find(x=>x.kid===h.kid&&x.kty==="RSA");if(!k)return false;
  return verify("RSA-SHA256",Buffer.from(p[0]+"."+p[1]),createPublicKey({key:k,format:"jwk"}),Buffer.from(p[2],"base64url"));
 }catch{return false;}
}
export async function coordinatePulse(rawToken){
 // Only after authorizePulse verified exact GitHub OIDC. The Neon registry
 // repeats that verification and reads the existing private queue, no writes.
 if(typeof rawToken!=="string"||rawToken.length<100||rawToken.length>8500)
  return {status:403,body:{ok:false,reason:"Pulso sin identidad verificada"}};
 let url;try{
  url=new URL(process.env.KAIROS_NEON_COORDINATE_URL||"");
  if(url.protocol!=="https:"||!/^br-[a-z0-9-]+-radarreceiptbridge\.compute\.c-12\.us-east-1\.aws\.neon\.tech$/.test(url.hostname)||url.port||url.username||url.password||url.pathname!=="/coordinate"||url.search||url.hash)throw Error("invalid_endpoint");
 }catch{return {status:503,body:{ok:false,reason:"Registro Neon no configurado"}};}
 try{
  const response=await fetch(url.href,{method:"POST",redirect:"error",headers:{
   "Authorization":"Bearer "+rawToken,
   "Content-Type":"application/json"
  },body:JSON.stringify({operation:"coordinate",interval_minutes:15}),
   signal:AbortSignal.timeout(20000)});
  let data={};try{data=await response.json()}catch{}
  if(response.status!==202||data?.ok!==true||data.registryStatus!=="neon_private_registry_verified"||data.registryMemoryChecked!==true||data.mode!=="read_only_registry"||data.externalActions!==0||data.failoverTriggered!==false||data.cronRecent!==null)
   return {status:502,body:{ok:false,reason:"El registro Neon no confirmó la verificación",upstream_status:response.status,upstream_reason:["registry_not_verified","coordinate_closed","registry_read_failed","unauthorized"].includes(data.error)?data.error:"unverified_response"}};
  return {status:202,body:{ok:true,accepted:true,
   scope:["registro","memoria_operativa"],
   registryStatus:data.registryStatus,cronRecent:null,failoverTriggered:false,registryMemoryChecked:true,externalActions:0,
   meaning:"Pulso autenticado, registro privado Neon verificado en lectura. No afirma ejecución de otra estación ni postulación enviada."}};
 }catch{return {status:502,body:{ok:false,reason:"Registro Neon no disponible"}};}
}
