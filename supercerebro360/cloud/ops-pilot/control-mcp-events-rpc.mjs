// Private MCP Events endpoint, composed with the existing signed-event core.
// Deployment must supply real owner authentication, encrypted durable storage
// and verified public HTTPS egress. No default network/store/identity.
import {eventCatalog,subscriptionIdentity,verifySubscription} from './control-mcp-event-notice.mjs';

const NAME='sjm.order.retained', PROJECT='ops40', LIMIT=8192;
const TTL_MS=15*60*1000;
const allowedVersions=['2026-07-28'];
const reply=(payload,status=200)=>Response.json(payload,{status,
 headers:{'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'}});
const ok=(id,result)=>reply({jsonrpc:'2.0',id,result});
const error=(id,code,message,status=200,data)=>reply({jsonrpc:'2.0',id,error:{code,message,...(data?{data}:{})}},status);
function scope(p){
 return p?.name===NAME&&p.arguments?.project===PROJECT&&Object.keys(p.arguments).length===1&&
  p.delivery?.mode==='webhook'&&typeof p.delivery.url==='string'&&p.delivery.url.length<=2048;
}
async function boundedBody(req) {
 if(!/^application\/json(?:\s*;.*)?$/i.test(req.headers.get('content-type')??'')||!req.body)return null;
 const c=new AbortController(),r=req.body.getReader();
 let chunks=[],total=0;
 const timeout=setTimeout(()=>c.abort(),3000);
 const cancel=()=>{void r.cancel().catch(()=>{});};
 c.signal.addEventListener('abort',cancel,{once:true});
 try{
  for(;;){const {done,value}=await r.read(); if(c.signal.aborted)return null;
   if(done)break;total+=value.byteLength;if(total>LIMIT){cancel();return null;}chunks.push(Buffer.from(value));}
  return JSON.parse(Buffer.concat(chunks).toString('utf8'));
 }catch{return null;}
 finally{clearTimeout(timeout);c.signal.removeEventListener('abort',cancel);r.releaseLock();}
}
export function makePrivateEventsHandler({authenticateOwner,saveVerifiedSubscription,revokeSubscription,verifiedTransport}){
 if(![authenticateOwner,saveVerifiedSubscription,revokeSubscription,verifiedTransport].every(f=>typeof f==='function'))
  throw Error('private owner auth, persistent storage and validated egress required');
 return async request=>{
  let id=null;
  try{
   const u=new URL(request.url);
   if(u.protocol!=='https:'||u.pathname!=='/mcp'||u.search)return error(null,-32601,'Not found',404);
   if(request.method!=='POST')return error(null,-32601,'POST required',405);
   // The trusted host checks the exact visitor, enabled pilot and resource scope.
   // Service access alone is not owner authentication.
   const actor=await authenticateOwner(request);
   if(actor?.authenticated!==true||actor.ownerAuthorized!==true||actor.project!==PROJECT||
      typeof actor.principal!=='string'||actor.principal.length<1||actor.principal.length>256)
    return error(null,-32001,'Unauthorized',401);
   const rpc=await boundedBody(request);
   if(!rpc||rpc.jsonrpc!=='2.0'||typeof rpc.method!=='string')return error(null,-32600,'Invalid request',400);
   if(!Object.hasOwn(rpc,'id')&&rpc.method==='notifications/initialized')return new Response(null,{status:202});
   if(!Number.isSafeInteger(rpc.id)&&!(typeof rpc.id==='string'&&rpc.id.length<=128))
    return error(null,-32600,'Invalid request',400);
   id=rpc.id;
   const method=rpc.method,p=rpc.params;
   if(method==='server/discover')return ok(id,{resultType:'complete',supportedVersions:allowedVersions,
    capabilities:{tools:{},events:{}}});
   if(method==='initialize'){
    const versions=['2025-03-26','2025-06-18','2025-11-25','2026-07-28'];
    const version=versions.includes(p?.protocolVersion)?p.protocolVersion:'2025-03-26';
    return ok(id,{protocolVersion:version,capabilities:{tools:{},events:{}},serverInfo:{name:'sjm-operativo-events',version:'0.1.0'}});
   }
   if(method==='ping')return ok(id,{});
   if(method==='tools/list')return ok(id,{tools:[]});
   if(method==='events/list')return ok(id,eventCatalog());
   if(method!=='events/subscribe'&&method!=='events/unsubscribe')return error(id,-32601,'Method not found');
   if(!scope(p))return error(id,-32602,'Unsupported scope');
   if(method==='events/unsubscribe'){
    let subId;
    try{subId=subscriptionIdentity(actor.principal,p.delivery.url);}catch{return error(id,-32602,'Invalid callback');}
    await revokeSubscription({principal:actor.principal,id:subId}); // Host enforces owner; idempotent.
    return ok(id,{});
   }
   if(actor.pilotEnabled!==true)return error(id,-32001,'Pilot unavailable',403);
   let sub;
   try{
    sub=await verifySubscription({principal:actor.principal,url:p.delivery.url,secret:p.delivery.secret,
     transport:verifiedTransport});
   }catch{return error(id,-32015,'Callback verification failed',200,{reason:'challenge_failed'});}
   const expiresAtMs=Date.now()+TTL_MS;
   // Persist encrypted; upsert using the deterministic id. Never echo secret or URL.
   await saveVerifiedSubscription({...sub,expiresAtMs,revoked:false});
   return ok(id,{id:sub.id,refreshBefore:new Date(expiresAtMs).toISOString(),cursor:null,truncated:false});
  }catch{return error(id,-32603,'Server unavailable',503);}
 };
}
