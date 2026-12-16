const active = new Set(['queued','working','waiting','checking','running']);
export function radar19Pilot({rpc,storage,requestId}) {
  if (!/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(requestId)) throw Error('Falta identificador válido');
  const key = 'sjm-radar19-pilot:' + requestId;
  let busy = false;
  async function call(name,args={}) {
    const r=await rpc(name,args);
    if(r?.error || !r?.data) throw Error('Respuesta no verificada');
    return r.data;
  }
  async function run() {
    if(busy) return {state:'busy'};
    busy=true;
    try {
      const owner=await call('sjm_c360_mobile_read_v1');
      if(!owner.fecha || !Array.isArray(owner.radares)) throw Error('Titular no verificado');
      const old=await call('sjm_radar19_panel_v1',{p_action:'status',p_request:null});
      if(old.radar!==19 || typeof old.paused!=='boolean') throw Error('Radar no verificado');
      if(old.paused) return {state:'paused'};
      if(active.has(old.status)) return {state:'existing',id:old.orderId};
      const terminalBlock=old.status==='blocked'&&Number.isSafeInteger(old.orderId)&&old.orderId>0&&
        typeof old.completedAt==='string'&&Number.isFinite(Date.parse(old.completedAt));
      if(!['idle','sources_checked','partial'].includes(old.status)&&!terminalBlock)
        return {state:'not_sent',reason:'unknown_status'};
      if(storage.getItem(key)) return {state:'read_only_after_attempt',id:old.orderId};
      storage.setItem(key,'attempted');
      if(storage.getItem(key)!=='attempted') throw Error('No se pudo reservar el intento');
      try {
        const r=await call('sjm_radar19_panel_v1',{p_action:'buscar',p_request:requestId});
        if(r.radar!==19 || r.paused!==false || !active.has(r.status) || !Number.isSafeInteger(r.orderId) || r.orderId<=0) throw Error();
        return {state:'admission_reported',id:r.orderId,requestId,executionVerified:false};
      } catch { return {state:'admission_unverified_no_retry',requestId}; }
    } finally {busy=false;}
  }
  return Object.freeze({run});
}
