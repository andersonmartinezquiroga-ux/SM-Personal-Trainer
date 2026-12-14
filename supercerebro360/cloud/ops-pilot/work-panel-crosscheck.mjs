// Server only. No browser input, history fallback, dispatch or new permission.
// Host supplies a pre-authorized transport for ONE binding and its original
// evidence. A matching turn supplements, never replaces, the independent proof.
import {acceptOnePilot} from './sc-final-pilot-acceptance.mjs';
import {readExactTurn} from './work-turn-reader.mjs';

const stop=reason=>Object.freeze({status:'stop',reason,liveAccepted:false,
  massStartEnabled:false,dispatchAllowed:false,rollback:'preserve_attempt_read_only'});

export async function crosscheckPanel(source,{mode='lab',authorize,rpc,attestLive,timeoutMs=4000}={}){
 let clock;
 const controller=new AbortController();
 try{
  if(!['lab','live'].includes(mode)||!Number.isSafeInteger(timeoutMs)||timeoutMs<1||timeoutMs>10000||
     typeof authorize!=='function'||typeof rpc!=='function')return stop('host_required');
  if(!Buffer.isBuffer(source?.artifact?.bytes)||source.artifact.bytes.length>1000000)
    return stop('artifact_required');
  // Snapshot before the first await. Keep the original Buffer semantics.
  const e=structuredClone(source);
  e.artifact.bytes=Buffer.from(e.artifact.bytes);
  if(e.evidenceClass!==(mode==='lab'?'synthetic':'live_panel_candidate'))return stop('wrong_origin');
  const preliminary=await acceptOnePilot(e,{mode:'lab'});
  if(preliminary.status!=='lab_contract_pass')return preliminary;
  if(mode==='live'&&typeof attestLive!=='function')return stop('live_attester_required');
  const binding=Object.freeze({...e.binding});
  const signal=controller.signal;
  const deadline=new Promise(resolve=>{
   clock=setTimeout(()=>{controller.abort();resolve(stop('reader_timeout'));},timeoutMs);
  });
  async function verify(){
   if(await authorize(binding,mode,signal)!==true||signal.aborted)return stop('scope_denied');
   const result=await readExactTurn(binding,async(method,params)=>{
    if(signal.aborted||method!=='thread/turns/list'||params.threadId!==binding.threadId||
       params.itemsView!=='notLoaded')throw Error('scope');
    return rpc(method,params,signal);
   },e.observedAt);
   const expected=e.native.latestTurn;
   if(signal.aborted||result.state!=='turn_completed'||result.startedAt!==expected.startedAt||
      result.completedAt!==expected.completedAt)return stop('turn_not_confirmed');
   if(mode==='lab')return preliminary;
   return acceptOnePilot(e,{mode,attestLive:async snapshot=>{
    if(signal.aborted)return false;
    const copy=structuredClone(snapshot);
    copy.artifact.bytes=Buffer.from(copy.artifact.bytes);
    return await attestLive(copy,result,signal)===true&&!signal.aborted;
   }});
  }
  return await Promise.race([verify(),deadline]);
 }catch{return stop('reader_unavailable');}
 finally{clearTimeout(clock);controller.abort();}
}
