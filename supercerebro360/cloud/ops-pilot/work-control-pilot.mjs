// Private entry point for a single pilot across distinct requests.
// Pool queries must commit independently and see all pilot rows.
// Do not call the lower-level dispatch function from the panel directly.
import {readFileSync} from 'node:fs';
import {dispatchHeldOnce} from './work-control-dispatch.mjs';
const cap=readFileSync(new URL('./control-pilot-cap.sql',import.meta.url),'utf8');

// Bound each host call separately. A late resolution cannot resume dispatch.
// The host also sets server-side statement timeouts and honors cancellation.
async function bounded(action,ms){
 const controller=new AbortController();
 let timer;
 try{
  const deadline=new Promise((_,reject)=>{
   timer=setTimeout(()=>{controller.abort();reject(Error('host_timeout'));},ms);
  });
  return await Promise.race([action(controller.signal),deadline]);
 }finally{clearTimeout(timer);}
}

export async function runPrivatePilot(host){
 if(typeof host?.confirmReservation!=='function')return dispatchHeldOnce({});
 const {db:pool,confirmReservation,authorizeOne,storeAdmission,hostTimeoutMs:ms=5000}=host;
 if(!Number.isInteger(ms)||ms<1||ms>30000||
    ![pool?.query,authorizeOne,storeAdmission].every(f=>typeof f==='function'))
   return dispatchHeldOnce({});
 const db={query:(sql,args)=>bounded(()=>pool.query(sql,args),ms)};
 return dispatchHeldOnce({...host,db,
  authorizeOne:()=>bounded(signal=>authorizeOne(signal),ms),
  storeAdmission:proof=>bounded(signal=>storeAdmission(proof,signal),ms),
  confirmReservation:async ticket=>{
  const {commandId,requestKey,attemptId}=ticket;
  const {rows}=await db.query(cap,[commandId,requestKey,attemptId]);
  if(rows?.length!==1||String(rows[0].id)!==String(commandId)||
     rows[0].request_key!==requestKey||rows[0].attempt!==attemptId)return false;
  return await bounded(signal=>confirmReservation(ticket,signal),ms)===true;
 }});
}
