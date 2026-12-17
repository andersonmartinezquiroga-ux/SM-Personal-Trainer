'use strict';
// Existing private IA 360 -> Render -> Neon path; no new provider or credentials.
const {createHash}=require('node:crypto');
const target='https://sjm-ia360-neon-reader-1612.onrender.com/api/radar-aggregate';
const statuses=new Set(['Archivada','Bloqueada','Consulta enviada','Identificada','No elegible','Pendiente respuesta','Postulación enviada con acuse','Requiere autorización','Respuesta recibida','Verificando requisitos']);
const nn=x=>Number.isSafeInteger(x)&&x>=0;
function valid(b){
 const s=b?.summary;if(b?.state!=='complete'||typeof b.captured_at!=='string'||!Number.isFinite(Date.parse(b.captured_at))||typeof b.snapshot_sha256!=='string'||!s||typeof s!=='object'||Object.keys(s).length!==8||s.schema!==1||s.source!=='Airtable'||s.scope!=='aggregate_only'||s.individual_receipts_verified!==false||s.dispatchAuthorized!==false||!nn(s.historical_records)||!nn(s.opportunities_total)||!Array.isArray(s.opportunity_statuses)||s.opportunity_statuses.length>statuses.size)return false;
 let sum=0;const seen=new Set();for(const x of s.opportunity_statuses){if(!x||Object.keys(x).length!==2||!statuses.has(x.status)||seen.has(x.status)||!nn(x.count))return false;seen.add(x.status);sum+=x.count;if(!nn(sum))return false;}
 return sum===s.opportunities_total&&createHash('sha256').update(JSON.stringify(s)).digest('hex')===b.snapshot_sha256;
}
module.exports=async function(req,res){
 res.setHeader('Cache-Control','no-store');
 if(req.method!=='GET')return res.status(405).json({state:'read_only',dispatchAuthorized:false});
 if(process.env.VERCEL_ENV!=='preview')return res.status(403).json({state:'denied'});
 const token=req.headers['x-vercel-oidc-token']??process.env.VERCEL_OIDC_TOKEN;
 if(typeof token!=='string'||token.length>8192||! /^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(token))return res.status(503).json({state:'unconfirmed'});
 try{
  const r=await fetch(target,{method:'GET',headers:{Authorization:'Bearer '+token},redirect:'error',cache:'no-store',signal:AbortSignal.timeout(12000)});
  if(r.status===403)return res.status(403).json({state:'denied'});
  if(!r.ok||!r.headers.get('content-type')?.includes('application/json'))throw Error('unconfirmed');
  const raw=await r.text();if(Buffer.byteLength(raw)>19000)throw Error('unconfirmed');const b=JSON.parse(raw);
  if(!valid(b))throw Error('unconfirmed');
  return res.status(200).json({state:'complete',snapshot_sha256:b.snapshot_sha256,captured_at:b.captured_at,summary:b.summary});
 }catch{return res.status(503).json({state:'unconfirmed'});}
};
