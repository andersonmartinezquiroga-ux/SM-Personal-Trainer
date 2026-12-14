// Private event component for the existing owner-bound queue. No dispatch authority.
import {createHash,createHmac,randomUUID,timingSafeEqual} from 'node:crypto';
const EVENT='sjm.order.retained', PROJECT='ops40';
const digest=x=>createHash('sha256').update(x).digest('hex');
const uuid='[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}';
const requestPattern=new RegExp('^sjm-ops40-panel-pilot-v1-'+uuid+'-'+uuid+'$');
const identifier=/^[A-Za-z0-9_-]{1,128}$/;
function secretBytes(value){
 if(typeof value!=='string'||!/^whsec_[A-Za-z0-9+/]+={0,2}$/.test(value))throw Error('invalid secret');
 const encoded=value.slice(6), key=Buffer.from(encoded,'base64');
 if(key.length<24||key.length>64||key.toString('base64')!==encoded)throw Error('invalid secret');
 return key;
}
function callbackUrl(raw){
 const u=new URL(raw);
 if(u.protocol!=='https:'||u.username||u.password||u.hash||u.port||!u.hostname.includes('.')||u.hostname.endsWith('.local')||u.hostname.endsWith('.localhost'))throw Error('invalid callback');
 return u.href;
}
export function eventCatalog(){return {events:[{name:EVENT,description:'A retained internal order is available for independent owner and authority checks.',delivery:['webhook'],inputSchema:{type:'object',properties:{project:{type:'string',enum:[PROJECT]}},required:['project'],additionalProperties:false},payloadSchema:{type:'object',properties:{project:{type:'string',enum:[PROJECT]},orderRef:{type:'string',pattern:'^[a-f0-9]{64}$'}},required:['project','orderRef'],additionalProperties:false}}]};}
export function subscriptionIdentity(principal,url){
 if(typeof principal!=='string'||!principal||principal.length>256)throw Error('invalid principal');
 return 'sub_'+digest(JSON.stringify([principal,callbackUrl(url),EVENT,PROJECT]));
}
// Caller must supply the authenticated private host's DNS-pinned HTTPS transport,
// which rejects non-public addresses and redirects at each connection. No default.
function signed(sub,id,body,now){
 if(!identifier.test(id)||!identifier.test(sub.id))throw Error('invalid id');
 const stamp=String(Math.floor(now/1000));
 const mac=createHmac('sha256',secretBytes(sub.secret)).update(id+'.'+stamp+'.').update(body).digest('base64');
 return {method:'POST',redirect:'error',signal:AbortSignal.timeout(5000),headers:{'Content-Type':'application/json','webhook-id':id,'webhook-timestamp':stamp,'webhook-signature':'v1,'+mac,'X-MCP-Subscription-Id':sub.id},body};
}
export async function verifySubscription({principal,url,secret,transport}){
 const target=callbackUrl(url), id=subscriptionIdentity(principal,target);
 if(typeof transport!=='function')throw Error('validated transport required');
 const challenge=randomUUID(), msg='verify_'+randomUUID();
 const opts=signed({id,secret},msg,JSON.stringify({type:'verification',challenge}),Date.now());
 const response=await transport(target,opts);
 if(!response.ok||opts.signal.aborted)throw Error('callback verification failed');
 const received=(await response.json())?.challenge;
 if(typeof received!=='string'||Buffer.byteLength(received)!==Buffer.byteLength(challenge)||!timingSafeEqual(Buffer.from(received),Buffer.from(challenge))||opts.signal.aborted)throw Error('callback verification failed');
 return {id,url:target,secret,principal,project:PROJECT,verified:true};
}
// record must come from the private durable binding reader, not event JSON.
export function prepareRetainedNotice(record,principal,now=Date.now()){
 if(!record||typeof principal!=='string'||!principal||record.owner!==principal||record.intent!=='ops40_panel_pilot_v1'||record.status!=='needs_authorization'||record.explicitClick!==true||record.hasPriorAttempt!==false||record.costCOP!==0||record.externalAction!==false||record.paused!==false||typeof record.requestKey!=='string'||!requestPattern.test(record.requestKey)||!Number.isSafeInteger(now)||!Number.isSafeInteger(record.requestedAtMs)||record.requestedAtMs<1||record.requestedAtMs>now||now-record.requestedAtMs>=300000||!Number.isSafeInteger(record.expiresAtMs)||record.expiresAtMs<=now)return null;
 const orderRef=digest(record.requestKey);
 return Object.freeze({eventId:'evt_'+digest(JSON.stringify([EVENT,orderRef])),name:EVENT,timestamp:new Date(record.requestedAtMs).toISOString(),data:Object.freeze({project:PROJECT,orderRef}),cursor:null});
}
// The private host re-reads subscription and order immediately before calling.
// Receipt of this event does not prove dispatch, work, or an actual result.
export async function deliverRetainedNotice({subscription,record,principal,transport,now=Date.now()}){
 const none=state=>Object.freeze({state,executionVerified:false,dispatchAuthorized:false});
 try{
  if(typeof transport!=='function'||!subscription||subscription.principal!==principal||subscription.project!==PROJECT||subscription.verified!==true||subscription.revoked!==false||!Number.isSafeInteger(subscription.expiresAtMs)||subscription.expiresAtMs<=now||subscription.id!==subscriptionIdentity(principal,subscription.url))return none('not_delivered');
  const event=prepareRetainedNotice(record,principal,now);if(!event)return none('not_delivered');
  const opts=signed(subscription,event.eventId,JSON.stringify(event),now);
  const response=await transport(callbackUrl(subscription.url),opts);
  if(opts.signal.aborted)return none('receipt_unknown');
  if(response.status>=200&&response.status<300)return none('webhook_received');
  if(response.status===410||response.status===413)return none('terminal_rejection');
  if(response.status===429||response.status>=500)return none('receipt_unknown');
  return none('not_delivered');
 }catch{return none('receipt_unknown');}
}
