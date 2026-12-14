// Lab wrapper. Only explicit terminal slot responses may lead to a new search.
// Never trust generic transport success as a receipt for an agent.
import {createCloudControls,SLOTS} from './cloud_controls.mjs';
export function guardedControls(options){
 const journal=options.journal;
 if(!journal||typeof journal.getItem!=='function'||typeof journal.setItem!=='function')
   throw Error('persistent journal required');
 const key=slot=>'sjm058:pending:'+slot;
 const pending=slot=>journal.getItem(key(slot))!==null;
 const rpc=async(name,args)=>{
   const slot=name==='sjm_radar19_panel_v1'?'RADAR-19':args.p_slot;
   if(args.p_action==='buscar'){
     if(![...SLOTS,'RADAR-19'].includes(slot)||pending(slot))throw Error('readback required');
     if(typeof args.p_request!=='string'||!args.p_request)throw Error('missing request');
     journal.setItem(key(slot),args.p_request);
     if(journal.getItem(key(slot))!==args.p_request)throw Error('journal write failed');
   }
   const r=await options.rpc(name,args);
   const d=r?.data;
   if(r?.error||!d)throw Error('no receipt');
   if(name==='sjm_c360_mobile_read_v1'){
     const ids=d.radares?.map(x=>x.id);
     if(ids?.length!==18||new Set(ids).size!==18||!ids.every(i=>Number.isInteger(i)&&i>=1&&i<=18))
       throw Error('incomplete owner directory');
   }
   if(name==='sjm_kairos_owner_siga_v1'&&d.dispatch_result?.status!=='dispatched')
     throw Error('unverified dispatch');
   if(args.p_action==='buscar' && ['queued','working'].includes(d.state||d.status)
      &&Number.isSafeInteger(d.id??d.orderId)&&(d.id??d.orderId)>0){
     journal.removeItem(key(slot));
   }
   if(args.p_action==='status'){
     const state=d.state||d.status;
     if(d.paused||state==='not_enabled')return r;
     if(['queued','working','waiting'].includes(state))return r;
     if(state==='idle'&&!pending(slot)&&(d.id??d.orderId)==null)return r;
     if(state!=='sources_checked'||!Number.isFinite(Date.parse(d.completedAt))||
        Date.parse(d.completedAt)>(options.now?.()??Date.now()))throw Error('unknown slot');
     if(pending(slot))throw Error('reconcile request before resubmission');
   }
   return r;
 };
 return createCloudControls({...options,rpc});
}
