// Private server adapter. Never expose this module to browser input.
// db.query MUST commit before resolving, without an outer transaction.
// Control must resolve the one authorized existing worker from its own roster.
// The provider transport must perform a single call without automatic retries.
import {readFileSync} from 'node:fs';
import {randomUUID} from 'node:crypto';
const sql=name=>readFileSync(new URL('./control-'+name+'.sql',import.meta.url),'utf8');
const claim=sql('private-claim'),unknown=sql('mark-native-unknown'),bind=sql('bind-native-turn');
const uuid='[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}';
const request=new RegExp('^sjm-ops40-panel-pilot-v1-'+uuid+'-'+uuid+'$');
const text=x=>typeof x==='string'&&x.length>0&&x.length<=512&&x.trim()===x;
const view=state=>Object.freeze({state,executionVerified:false,resultVerified:false,
 massStartEnabled:false,retryAllowed:false});
const pending=view('readback_required');
const same=(rows,id)=>Array.isArray(rows)&&rows.length===1&&String(rows[0].id)===String(id);

// No client-supplied worker, text, route, command ID or credentials.
export async function dispatchHeldOnce(host){
 let args,clock;
 const abort=new AbortController();
 try{
  const {db,authorizeOne,confirmReservation,sendOnce,storeAdmission,timeoutMs=8000}=host;
  if(![db?.query,authorizeOne,confirmReservation,sendOnce,storeAdmission].every(f=>typeof f==='function')||
     !Number.isInteger(timeoutMs)||timeoutMs<1||timeoutMs>30000)return view('disabled');
  const grant=await authorizeOne();
  if(!grant||grant.approved!==true||grant.ownerAuthenticated!==true||
     grant.existingWorker!==true||grant.paused!==false||grant.costCOP!==0||
     grant.externalAction!==false||grant.pilotCap!==1||grant.massStartEnabled!==false||
     !Number.isSafeInteger(grant.commandId)||grant.commandId<1||!text(grant.requestKey)||
     !request.test(grant.requestKey)||!text(grant.threadId)||!text(grant.batch)||
     !Number.isInteger(grant.slot)||grant.slot<1||grant.slot>40||
     !Number.isSafeInteger(grant.validFromMs)||grant.validFromMs<0||
     grant.validFromMs>Date.now())return view('disabled');
  const {commandId,requestKey,threadId,batch,slot,validFromMs}=grant;
  const attemptId=randomUUID();
  const ticket=Object.freeze({commandId,requestKey,threadId,batch,slot,attemptId});
  const params=[commandId,requestKey,attemptId];
  const {rows}=await db.query(claim,[...params,new Date(validFromMs).toISOString()]);
  if(!same(rows,commandId)||rows[0].request_key!==requestKey||rows[0].attempt!==attemptId)return pending;
  args=params;
  // Host confirms committed reservation, one-pilot scope, binding and current
  // owner authority. If confirmation is lost the reservation stays locked.
  if(await confirmReservation(ticket)!==true)return pending;
  const deadline=new Promise((_,reject)=>{
   clock=setTimeout(()=>{abort.abort();reject(Error('timeout'));},timeoutMs);
  });
  const ack=await Promise.race([sendOnce(ticket,abort.signal),deadline]);
  clearTimeout(clock);
  if(!ack||ack.threadId!==threadId||ack.attemptId!==attemptId||ack.commandId!==commandId||
     !text(ack.turnId)||!text(ack.receiptId)||!Number.isSafeInteger(ack.acceptedAtMs)||
     ack.acceptedAtMs<validFromMs||ack.acceptedAtMs>Date.now())throw Error('unknown');
  const proof=Object.freeze({...ticket,turnId:ack.turnId,receiptId:ack.receiptId,acceptedAtMs:ack.acceptedAtMs});
  // Host checks the original provider response and durably stores exact private
  // identifiers. The shared queue receives only the host's matching digest.
  const digest=await storeAdmission(proof);
  if(typeof digest!=='string'||!/^[0-9a-f]{64}$/.test(digest))throw Error('unknown');
  const bound=await db.query(bind,[...params,digest,new Date(proof.acceptedAtMs).toISOString()]);
  if(!same(bound.rows,commandId))throw Error('unknown');
  return view('admission_bound');
 }catch{
  if(args)try{await host.db.query(unknown,args);}catch{/* Original claim remains locked. */}
  return pending;
 }finally{clearTimeout(clock);}
}
