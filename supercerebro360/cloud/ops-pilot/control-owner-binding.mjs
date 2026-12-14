// Lab only. Context is pinned server-side, not derived from browser input.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';

const read=readFileSync(new URL('./control-owner-binding-read.sql',import.meta.url),'utf8');
const uuid='[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}';
const pattern=new RegExp('^sjm-ops40-panel-pilot-v1-'+uuid+'-'+uuid+'$');
const attemptPattern=new RegExp('^'+uuid+'$');
const valid=s=>typeof s==='string'&&s.length>0&&s.length<=256&&s.trim()===s;

export function identityDigest(kind,panel,audience,value) {
 return createHash('sha256').update(JSON.stringify(['sjm-ops40-binding-v1',kind,panel,audience,value])).digest('hex');
}

export function createOwnerBindingReader(db,policy,{isPilotEnabled}={}) {
 const {owner,panel,audience,target}=policy;
 if(![owner,panel,audience,target?.threadId].every(valid)||!Number.isInteger(target.slot)||
    target.slot<1||target.slot>40||typeof db?.query!=='function'||typeof isPilotEnabled!=='function') throw Error('invalid private configuration');

 async function rowFor(requestKey,sessionId,attemptId) {
  if(!valid(requestKey)||!pattern.test(requestKey)||!valid(sessionId)||
     (attemptId!==null&&(!valid(attemptId)||!attemptPattern.test(attemptId))))return null;
  const ids=[identityDigest('owner',panel,audience,owner),identityDigest('session',panel,audience,sessionId)];
  const r=await db.query(read,[requestKey,...ids,panel,audience,target.slot,attemptId]);
  if(r?.rows?.length!==1)return null;
  const row=r.rows[0], commandId=Number(row.command_id), requestedAtMs=Math.floor(Number(row.requested_at_ms));
  if(row.request_key!==requestKey||row.intent!=='ops40_panel_pilot_v1'||row.status!=='needs_authorization'||
     !Number.isSafeInteger(commandId)||commandId<1||!Number.isSafeInteger(requestedAtMs)||requestedAtMs<1)return null;
  return {...row,commandId,requestedAtMs};
 }
 return Object.freeze({
  async readHeld(requestKey,sessionId,signal) {
    if(signal?.aborted||await isPilotEnabled()!==true||signal?.aborted)return null;
    const row=await rowFor(requestKey,sessionId,null);
    if(!row||signal?.aborted)return null;
    return {requestKey,sessionId,owner,panel,targetSlot:target.slot,status:row.status,
     intent:row.intent,commandId:row.commandId,requestedAtMs:row.requestedAtMs,
     explicitClick:true,costCOP:0,externalAction:false,paused:false,hasPriorAttempt:false};
  },
  // Only for notices. The exact stored expiry is required; missing or malformed
  // database data must never be replaced by a newly calculated five-minute TTL.
  async readEventHeld(requestKey,session,signal) {
    const {kind,authenticated,subject,panel:sessionPanel,audience:sessionAudience,
      sessionId,expiresAtMs:sessionExpires}=session??{};
    if(signal?.aborted||kind!=='owner_session'||authenticated!==true||subject!==owner||
       sessionPanel!==panel||sessionAudience!==audience||!valid(sessionId)||
       !Number.isSafeInteger(sessionExpires)||sessionExpires<=Date.now()||
       await isPilotEnabled()!==true||signal?.aborted)return null;
    const row=await rowFor(requestKey,sessionId,null);
    if(!row||signal?.aborted||row.expires_at_ms===null||row.expires_at_ms===undefined)return null;
    const storedExpiry=Math.floor(Number(row.expires_at_ms));
    const now=Date.now();
    if(!Number.isSafeInteger(storedExpiry)||storedExpiry<=now||
       storedExpiry>row.requestedAtMs+300000||row.requestedAtMs>now||
       now-row.requestedAtMs>=300000||sessionExpires<=now||
       await isPilotEnabled()!==true||signal?.aborted)return null;
    const expiresAtMs=Math.min(storedExpiry,sessionExpires);
    if(expiresAtMs<=Date.now())return null;
    return Object.freeze({requestKey,owner,panel,targetSlot:target.slot,status:row.status,
      intent:row.intent,commandId:row.commandId,requestedAtMs:row.requestedAtMs,expiresAtMs,
      explicitClick:true,costCOP:0,externalAction:false,paused:false,hasPriorAttempt:false});
  },
  async confirmReservation(ticket,session,signal) {
    if(signal?.aborted||ticket?.threadId!==target.threadId||ticket?.slot!==target.slot||
       session?.subject!==owner||session?.panel!==panel||session?.audience!==audience||
       session?.authenticated!==true||session?.kind!=='owner_session'||
       !Number.isSafeInteger(session.expiresAtMs)||session.expiresAtMs<=Date.now()||
       await isPilotEnabled()!==true||signal?.aborted)return false;
    const row=await rowFor(ticket.requestKey,session.sessionId,ticket.attemptId);
    return !!row&&!signal?.aborted&&row.commandId===ticket.commandId;
  }
 });
}
