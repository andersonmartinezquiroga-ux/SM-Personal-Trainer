import {readFileSync} from 'node:fs';
import {identityDigest} from './control-owner-binding.mjs';
const sql=readFileSync(new URL('./control-owner-binding-write.lab.sql',import.meta.url),'utf8');
const uuid='[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}';
const pattern=new RegExp('^sjm-ops40-panel-pilot-v1-'+uuid+'-'+uuid+'$');
const denied=Object.freeze({state:'no_autorizada',dispatchAllowed:false});
const unconfirmed=Object.freeze({state:'por_confirmar',dispatchAllowed:false});
const retained=Object.freeze({state:'retenida',dispatchAllowed:false});
// claim must come from a trusted server's validated explicit click with a
// server-issued request key. Never wire this candidate to unauthenticated JSON.
export async function retainOwnerOrderLab({db,policy,readTrustedClick,isPilotEnabled}) {
 try {
  if(await isPilotEnabled()!==true)return denied;
  const v=await readTrustedClick(), s=v?.session;
  if(v?.method!=='POST'||v.origin!==policy.origin||v.explicitClick!==true||
     typeof v.requestKey!=='string'||v.requestKey.trim()!==v.requestKey||!pattern.test(v.requestKey)||
     s?.kind!=='owner_session'||s.authenticated!==true||s.subject!==policy.owner||
     s.panel!==policy.panel||s.audience!==policy.audience||
     typeof s.sessionId!=='string'||s.sessionId.length<1||s.sessionId.length>256||s.sessionId.trim()!==s.sessionId||
     !Number.isSafeInteger(s.expiresAtMs)||s.expiresAtMs<=Date.now()||
     !Number.isSafeInteger(policy.target?.slot)||policy.target.slot<1||policy.target.slot>40||
     await isPilotEnabled()!==true)return denied;
  const {panel,audience,owner,target}=policy;
  const {rows}=await db.query(sql,[v.requestKey,identityDigest('owner',panel,audience,owner),
   identityDigest('session',panel,audience,s.sessionId),panel,audience,target.slot,new Date(s.expiresAtMs).toISOString()]);
  return rows?.length===1?retained:unconfirmed;
 }catch{return unconfirmed;}
}
