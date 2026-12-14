// Use only inside the private server. Host callbacks must come from a trusted
// deployment adapter, never from request headers supplied by the client.
import {verifyOwnerPanelOrder} from './control-owner-ingress.mjs';
import {runPrivatePilot} from './work-control-pilot.mjs';

const states = Object.freeze({
  admission_bound:[202,'recibida'],
  readback_required:[202,'por_confirmar'],
  disabled:[403,'no_autorizada']
});
const reply=(code,state)=>Response.json({estado:state,ejecucionVerificada:false,
 resultadoVerificado:false,activacionMasiva:false},{status:code,
 headers:{'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'}});
async function bodyOf(request) {
  if (!/^application\/json(?:\s*;.*)?$/i.test(request.headers.get('content-type')??'') ||
      !request.body) return null;
  const reader=request.body.getReader();
  const chunks=[];
  let length=0;
  try {
    for (;;) {
      const {done,value}=await reader.read();
      if(done)break;
      length+=value.byteLength;
      if(length>512){await reader.cancel();return null;}
      chunks.push(Buffer.from(value));
    }
    return JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } finally {reader.releaseLock();}
}
// Timeout only the read-only origin checks here. The existing pilot owns
// timeouts and durable ambiguity handling for reservation and dispatch.
async function preflight(action,ms) {
  const controller=new AbortController();
  let timer;
  try {
    return await Promise.race([new Promise((_,reject)=>{
      timer=setTimeout(()=>{controller.abort();reject(Error('preflight_timeout'));},ms);
    }),Promise.resolve().then(()=>action(controller.signal))]);
  } finally {clearTimeout(timer);}
}
export function makePrivatePanelHandler(policy,host) {
  return async request=>{
    try {
      if(new URL(request.url).pathname!=='/ops/piloto')return reply(404,'no_disponible');
      if(request.method!=='POST')return reply(405,'no_disponible');
      const origin=request.headers.get('origin');
      if(origin!==policy.origin)return reply(403,'no_autorizada');
      const body=await bodyOf(request);
      if(!body||typeof body!=='object'||Array.isArray(body))return reply(400,'solicitud_invalida');
      const ms=host.preflightTimeoutMs??3000;
      if(!Number.isInteger(ms)||ms<1||ms>10000)return reply(503,'por_confirmar');
      let originalSessionId;
      const grant=await verifyOwnerPanelOrder({method:request.method,origin,body},
        {...policy,nowMs:Date.now()},{
          readOwnerSession:async()=>{
            const session=await preflight(signal=>host.readTrustedOwnerSession(request,signal),ms);
            originalSessionId=session?.sessionId;
            return session;
          },
          readHeld:(key,session)=>preflight(signal=>host.readHeld(key,session,signal),ms)
        });
      if(!grant.grant)return reply(403,'no_autorizada');
      const status=await runPrivatePilot({
        ...host,
        authorizeOne:()=>grant.grant,
        // Recheck the trusted session and scope after reservation and before send.
        confirmReservation:async(ticket,signal)=>{
          const s=await preflight(inner=>host.readTrustedOwnerSession(request,inner),ms);
          if(signal.aborted||!s||s.kind!=='owner_session'||s.authenticated!==true||
             s.subject!==policy.owner||s.panel!==policy.panel||s.audience!==policy.audience||
             s.sessionId!==originalSessionId||
             !Number.isSafeInteger(s.expiresAtMs)||s.expiresAtMs<=Date.now())return false;
          return host.confirmReservation(ticket,s,signal);
        }
      });
      const out=states[status.state];
      return out ? reply(...out) : reply(503,'por_confirmar');
    } catch {
      return reply(503,'por_confirmar');
    }
  };
}
