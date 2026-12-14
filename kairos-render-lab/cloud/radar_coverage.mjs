// Read-only evidence view. A registry entry or an accepted job is not execution.
const windowMs=24*60*60*1000;
const allowed=new Set(['idle','queued','working','sources_checked','partial','not_enabled']);
export async function radarCoverage({rows,slots,invoke,now=Date.now()}){
 const originals=new Map();
 for(const row of rows)if(Number.isInteger(row?.id)&&row.id>=1&&row.id<=18){
   if(!originals.has(row.id)) originals.set(row.id,row.estado); else originals.set(row.id,'ambiguous');
 }
 const original={registered:originals.size,regional:0,pendingIntegration:0};
 for(const state of originals.values()){
   if(state==='existing_regional')original.regional++;
   if(state==='registered_pending_integration')original.pendingIntegration++;
 }
 const routes=['RADAR-19',...new Set(slots)], out=new Array(routes.length);
 let cursor=0;
 async function lane(){
   while(cursor<routes.length){
     const i=cursor++;const slot=routes[i],pilot=slot==='RADAR-19';
     try{
       const r=await invoke(pilot?'sjm_radar19_panel_v1':'sjm_radar42_slot_v1',
         {...(pilot?{}:{p_slot:slot}),p_action:'status',p_request:null});
       if(pilot?r.radar!==19:r.slot!==slot)throw Error('posición incongruente');
       if(r.paused===true){out[i]={slot,state:'paused'};continue;}
       const state=r.state??r.status;
       if(!allowed.has(state))throw Error('estado desconocido');
       const stamp=typeof r.completedAt==='string'?Date.parse(r.completedAt):NaN;
       const id=r.id??r.orderId;
       const fresh=Number.isSafeInteger(id)&&id>0&&Number.isFinite(stamp)&&stamp<=now&&now-stamp<windowMs;
       out[i]={slot,state:['sources_checked','partial'].includes(state)&&!fresh?'not_currently_verified':state};
     }catch{out[i]={slot,state:'unverified'};}
   }
 }
 await Promise.all(Array.from({length:Math.min(4,routes.length)},()=>lane()));
 return {state:'radar_coverage_read_only',original,expansion:{routes:out.length,
   fullyChecked:out.filter(x=>x.state==='sources_checked').length,partiallyChecked:out.filter(x=>x.state==='partial').length},
   configured_total:original.registered+out.length,all_agents_verified:false,submissions_verified:false,details:out};
}
