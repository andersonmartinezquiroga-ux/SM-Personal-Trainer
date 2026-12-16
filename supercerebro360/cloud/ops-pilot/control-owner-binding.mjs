// Lab only. Context is pinned server-side, not derived from browser input.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';

const read=readFileSync(new URL('./control-owner-binding-read.sql',import.meta.url),'utf8');
const uuid='[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}';
const pattern=new RegExp('^sjm-ops40-panel-pilot-v1-'+uuid+'-'+uuid+'$');
const attemptPattern=new RegExp('^'+uuid+'$');
const valid=s=>typeof s==='string'&&s.length>0&&s.length<=256&&s.trim()===s;
const timestamp=value=>typeof value==='number'||(typeof value==='string'&&/^\d+(?:\.\d+)?$/.test(value))?Math.floor(Number(value)):NaN;
const fresh=(row,now=Date.now())=>!!row&&Number.isSafeInteger(now)&&
 Number.isSafeInteger(row.expiresAtMs)&&row.expiresAtMs>now&&
 row.requestedAtMs<=now&&now-row.requestedAtMs<300000&&
 row.expiresAtMs<=row.requestedAtMs+300000;

export function identityDigest(kind,panel,audience,value) {
 return createHash('sha256').update(JSON.stringify(['sjm-ops40-binding-v1',kind,panel,audience,value])).digest('hex');
}

export function createOwnerBindingReader(db,policy,{isPilotEnabled}={}) {
 const {owner,panel,audience,target}=policy;
 const {threadId,slot}=target??{};
 if(![owner,panel,audience,threadId].every(valid)||!Number.isInteger(slot)||
    slot<1||slot>40||typeof db?.query!=='function'||typeof isPilotEnabled!=='function') throw Error('invalid private configuration');

 async function rowFor(requestKey,sessionId,attemptId) {
  if(!valid(requestKey)||!pattern.test(requestKey)||!valid(sessionId)||
     (attemptId!==null&&(!valid(attemptId)||!attemptPattern.test(attemptId))))return null;
  const ids=[identityDigest('owner',panel,audience,owner),identityDigest('session',panel,audience,sessionId)];
  const r=await db.query(read,[requestKey,...ids,panel,audience,slot,attemptId]);
  if(r?.rows?.length!==1)return null;
  const row=r.rows[0], commandId=Number(row.command_id), requestedAtMs=timestamp(row.requested_at_ms), expiresAtMs=timestamp(row.expires_at_ms);
  if(row.request_key!==requestKey||row.intent!=='ops40_panel_pilot_v1'||row.status!=='needs_authorization'||
     !Number.isSafeInteger(commandId)||commandId<1||!Number.isSafeInteger(requestedAtMs)||requestedAtMs<1)return null;
  return Object.freeze({...row,commandId,requestedAtMs,expiresAtMs});
 }
 return Object.freeze({
  async readHeld(requestKey,sessionId,signal) {
    if(signal?.aborted||await isPilotEnabled()!==true||signal?.aborted)return null;
    const row=await rowFor(requestKey,sessionId,null);
    if(!fresh(row)||signal?.aborted||await isPilotEnabled()!==true||signal?.aborted||!fresh(row))return null;
    return {requestKey,sessionId,owner,panel,targetSlot:slot,status:row.status,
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
    if(!fresh(row)||signal?.aborted||sessionExpires<=Date.now()||
       await isPilotEnabled()!==true||signal?.aborted||!fresh(row)||sessionExpires<=Date.now())return null;
    const expiresAtMs=Math.min(row.expiresAtMs,sessionExpires);
    return Object.freeze({requestKey,owner,panel,targetSlot:slot,status:row.status,
      intent:row.intent,commandId:row.commandId,requestedAtMs:row.requestedAtMs,expiresAtMs,
      explicitClick:true,costCOP:0,externalAction:false,paused:false,hasPriorAttempt:false});
  },
  async confirmReservation(ticket,session,signal) {
    // Keep the original target, ticket and session bound while I/O is in flight.
    const {threadId:ticketThread,slot:ticketSlot,requestKey,attemptId,commandId}=ticket??{};
    const {subject,panel:sessionPanel,audience:sessionAudience,authenticated,kind,
      sessionId,expiresAtMs}=session??{};
    if(signal?.aborted||ticketThread!==threadId||ticketSlot!==slot||
       !Number.isSafeInteger(commandId)||commandId<1||!valid(attemptId)||!attemptPattern.test(attemptId)||subject!==owner||
       sessionPanel!==panel||sessionAudience!==audience||authenticated!==true||
       kind!=='owner_session'||!valid(sessionId)||!Number.isSafeInteger(expiresAtMs)||
       expiresAtMs<=Date.now()||await isPilotEnabled()!==true||signal?.aborted||
       expiresAtMs<=Date.now())return false;
    const row=await rowFor(requestKey,sessionId,attemptId);
    if(!fresh(row)||signal?.aborted||row.commandId!==commandId||expiresAtMs<=Date.now()||
       await isPilotEnabled()!==true||signal?.aborted||!fresh(row)||expiresAtMs<=Date.now())return false;
    // A mutable host object must not change what the caller is permitted to send.
    return ticket.threadId===ticketThread&&ticket.slot===ticketSlot&&
      ticket.requestKey===requestKey&&ticket.attemptId===attemptId&&ticket.commandId===commandId&&
      session.subject===subject&&session.panel===sessionPanel&&session.audience===sessionAudience&&
      session.authenticated===authenticated&&session.kind===kind&&session.sessionId===sessionId&&
      session.expiresAtMs===expiresAtMs;
  }
 });
}
