const base="https://dfqjwlsgqetyxdrsuviy.supabase.co";
const key="sb_publishable_P2OnnQQ1JBHfDRRKut-trg_V-2isCjX"; // Publishable key only. Privilege is enforced by PostgreSQL.
const byId=id=>document.getElementById(id);
let session=null,lastLogin=0, latestReport=null,pendingMode=null,modeInFlight=false;
const previewRadarMode=(input,authenticated)=>{if(authenticated!==true||typeof input!=="string")return null;const m=/^(?:(pausar|reanudar) (?:los )?18 radares|(buscar) en los 18 radares)$/.exec(norm(input));return m?{rpc:"sjm_mando18_v3",params:{t:m[1]??m[2],n:0,v:null},scope:"18 radares",previewOnly:true}:null;};
const searchQueueReceipt=result=>{if(result?.pausa!==false||!Number.isSafeInteger(result.nuevas)||result.nuevas<0||result.nuevas>18||!Array.isArray(result.pendientes))throw new Error("unverified_search_queue");const rows=result.pendientes.filter(x=>x?.tarea==="buscar");if(rows.some(x=>!Number.isSafeInteger(x.radar)||x.radar<1||x.radar>18))throw new Error("unverified_search_radar");const ids=[...new Set(rows.map(x=>x.radar))].sort((a,b)=>a-b);if(result.nuevas>ids.length)throw new Error("conflicting_search_receipt");return `${result.nuevas} nuevas órdenes en cola · ${ids.length}/18 radares con búsqueda pendiente${ids.length?": "+ids.map(x=>String(x).padStart(2,"0")).join(", "):""}. No acredita ejecución ni postulaciones.`;};
const command=/^(?:(?:deme|dame|muestre|muestra|ver) (?:un |el )?)?informe(?:s)? de tod(?:os|as)(?: los destinos)?$/;
const norm=text=>text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"").trim().replace(/[.!?¡¿]+$/g,"").replace(/\s+/g," ");
const request=(path,body,bearer)=>fetch(base+path,{method:"POST",headers:{apikey:key,"Content-Type":"application/json",...(bearer?{Authorization:"Bearer "+bearer}:{})},body:JSON.stringify(body),redirect:"error",cache:"no-store",signal:AbortSignal.timeout(10000)});
const names={news:["Buenas Noticias","Avances técnicos verificados. No equivalen a ofertas ni postulaciones aprobadas."],important:["Gestiones importantes","Borradores, respuestas y casos por gestionar sin un plazo en las próximas 24 horas."],urgent:["Urgentes","Vencen en las próximas 24 horas según la fecha registrada. Confirme la vigencia antes de actuar."],commands:["Comandos","Consulte los 18 radares y los últimos informes de los cinco proyectos."]};
const stampDate=v=>new Date(v).toLocaleString("es-CO",{timeZone:"America/Bogota",dateStyle:"short",timeStyle:"short"});
const labels={identified:"identificado",eligibility_review:"por verificar requisitos",draft:"borrador",response:"respuesta registrada",approved:"aprobado en el registro"};
const show=id=>{const [title,description]=names[id];const p=byId("overview");p.replaceChildren();byId("section-title").textContent=title;byId("description").textContent=description;byId("command-form").hidden=id!=="commands";byId("command-status").hidden=id!=="commands";byId("report").hidden=id!=="commands";p.hidden=id==="commands";document.querySelectorAll("[data-view]").forEach(x=>x.setAttribute("aria-current",String(x.dataset.view===id)));
if(id==="commands"||!latestReport)return;
const rows=id==="news"?latestReport.projects.filter(x=>x.status==="verificado").map(x=>x.name+": "+x.summary):latestReport.panels[id].map(x=>x.entity+" · "+x.title+" · "+labels[x.status]+(x.due_at?" · "+stampDate(x.due_at):""));
if(!rows.length){const empty=document.createElement("p");empty.textContent="No hay elementos registrados en esta sección.";p.append(empty);return;}
const list=document.createElement("ul");rows.forEach(t=>{const li=document.createElement("li");li.textContent=t;list.append(li);});p.append(list);
};
const data=async(tok)=>{const r=await request("/rest/v1/rpc/sjm_radar_command_report_v3",{},tok);if(!r.ok)throw new Error("protected_report_unavailable");const p=await r.json();if(p?.ok!==true||p.readOnly!==true||p.sent!==0||!Array.isArray(p.radars)||p.radars.length!==18||!Array.isArray(p.projects)||p.projects.length!==5)throw new Error("invalid_report");
const stamp=v=>v===null||typeof v==="string"&&Number.isFinite(Date.parse(v));
if(!p.radars.every((x,i)=>x.radar_id===i+1&&typeof x.activity_source_present==="boolean"&&stamp(x.last_source_evidence_at)&&(i<6?Number.isSafeInteger(x.regional_records)&&x.regional_records>=0:x.regional_records===null)))throw new Error("invalid_rows");
if(!p.projects.every((x,i)=>x.name===["Supercerebro","Iglesia","IA 360","Marketing","Traductor"][i]&&(["verificado","reportado","bloqueado"].includes(x.status)? typeof x.summary==="string"&&x.summary.length>=10&&x.summary.length<=500&&stamp(x.sourceAt):x.status==="not_connected")))throw new Error("invalid_projects");if(!p.panels||!["urgent","important"].every(k=>Array.isArray(p.panels[k])&&p.panels[k].length<=12&&p.panels[k].every(x=>typeof x.entity==="string"&&typeof x.title==="string"&&Object.hasOwn(labels,x.status)&&stamp(x.due_at))))throw new Error("invalid_panels");return p;};
let searchWatch=null;
const stopSearchWatch=()=>{
  if(!searchWatch)return;
  clearTimeout(searchWatch.timer);
  searchWatch.line.remove();
  searchWatch=null;
};
const searchWatchRows=result=>{
  if(!Array.isArray(result?.pendientes))return null;
  const rows=result.pendientes.filter(r=>r?.tarea==="buscar");
  if(rows.length!==18||rows.some(r=>!Number.isSafeInteger(r.radar)||r.radar<1||r.radar>18||!Number.isSafeInteger(r.id)||r.id<1))return null;
  if(new Set(rows.map(r=>r.radar)).size!==18||new Set(rows.map(r=>r.id)).size!==18)return null;
  return rows.map(({radar,id})=>({radar,id}));
};
const watchStamp=(result,id)=>{
  const v=result?.avances?.[id]?.fecha;
  return typeof v==="string"&&Number.isFinite(Date.parse(v))?Date.parse(v):null;
};
const startSearchWatch=(result,token,restored=false)=>{
  stopSearchWatch();
  const rows=searchWatchRows(result);
  const line=document.createElement("p");
  const st=byId("command-status");
  st.insertAdjacentElement("afterend",line);
  const watch={line,rows,token,timer:null,baseline:rows?.map(r=>watchStamp(result,r.id))};
  searchWatch=watch;
  const stop=()=>{if(searchWatch===watch)stopSearchWatch();};
  if(!rows){line.textContent="No se verificaron 18 identificadores de orden distintos; no se inició seguimiento automático.";return;}
  const prior=restored?watch.baseline.filter(x=>x!==null).length:null;
  const prefix=prior===null?"":`${prior}/18 órdenes ya tenían avance registrado al abrir este estado. `;
  line.textContent=prefix+"Seguimiento de 18 órdenes exactas: consulta de estado cada minuto con esta pestaña abierta.";
  const next=()=>{if(searchWatch===watch&&session===token)watch.timer=setTimeout(tick,60000);};
  const tick=async()=>{
    if(searchWatch!==watch||session!==token){stop();return;}
    if(document.hidden===true){next();return;}
    try{
      const response=await request("/rest/v1/rpc/sjm_mando18_v3",{t:"leer",n:0,v:null},token);
      if(response.status===401||response.status===403){stop();return;}
      if(!response.ok)throw new Error("status_unavailable");
      const p=await response.json();
      if(searchWatch!==watch||session!==token){stop();return;}
      if(!Array.isArray(p?.pendientes)||!p?.avances||typeof p.avances!=="object"||Array.isArray(p.avances))throw new Error("invalid_status");
      const pending=new Set(p.pendientes.filter(r=>r?.tarea==="buscar")
        .map(r=>r.radar+":"+r.id));
      let updates=0,noUpdates=0,unknown=0;
      rows.forEach((r,i)=>{
        if(!pending.has(r.radar+":"+r.id)){unknown++;return;}
        const at=watchStamp(p,r.id);
        const initial=watch.baseline[i];
        if(at!==null&&(initial===null||at>initial))updates++;else noUpdates++;
      });
      line.textContent=prefix+updates+" con avance nuevo desde la primera lectura · "+noUpdates+" sin novedad verificada · "+unknown+" no visibles en pendientes (cierre no confirmado). No acredita resultados ni postulaciones.";
    }catch{
      if(searchWatch===watch&&session===token)line.textContent="No se pudo verificar esta lectura. No se volvió a enviar la orden.";
    }
    next();
  };
  next();
};
globalThis.addEventListener?.("pagehide",stopSearchWatch);
byId("login-form").addEventListener("submit",async e=>{e.preventDefault();const now=Date.now();if(now-lastLogin<2000)return;lastLogin=now;const b=e.currentTarget.querySelector("button");b.disabled=true;const field=byId("password");byId("login-status").textContent="Verificando acceso…";try{const r=await request("/auth/v1/token?grant_type=password",{email:byId("email").value.trim(),password:field.value});field.value="";if(!r.ok)throw new Error("login_failed");const s=await r.json();if(typeof s?.access_token!=="string"||!s.access_token)throw new Error("login_failed");latestReport=await data(s.access_token);stopSearchWatch();session=s.access_token;byId("login").hidden=true;byId("app").hidden=false;show("commands");}catch{field.value="";byId("login-status").textContent="No pude abrir el informe privado con esta sesión. Verifique su cuenta o vuelva a intentar más tarde."}finally{b.disabled=false;}});
document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>show(b.dataset.view)));
const clearModePreview=()=>{pendingMode?.remove();pendingMode=null;};
byId("command").addEventListener("input",()=>{clearModePreview();byId("report").replaceChildren();byId("command-status").textContent="";});
byId("logout").addEventListener("click",()=>{clearModePreview();stopSearchWatch();session=null;latestReport=null;byId("overview").replaceChildren();byId("app").hidden=true;byId("report").replaceChildren();byId("command-status").textContent="";byId("login-status").textContent="Sesión cerrada.";byId("login").hidden=false;});
byId("command-form").addEventListener("submit",async e=>{e.preventDefault();const pane=byId("report"),st=byId("command-status");clearModePreview();pane.replaceChildren();const entered=byId("command").value;if(/^(?:ver )?estado de busqueda$/.test(norm(entered))){
if(!session){st.textContent="Inicie sesión para consultar el estado privado.";return;}
const token=session, button=e.currentTarget.querySelector("button");if(button.disabled)return;
button.disabled=true;st.textContent="Consultando búsquedas pendientes, sin crear órdenes…";
try{
 const r=await request("/rest/v1/rpc/sjm_mando18_v3",{t:"leer",n:0,v:null},token);
 if(!r.ok)throw new Error("search_status_unavailable");
 const p=await r.json();
 if(session!==token)return;
 if(!Array.isArray(p?.pendientes)||!p?.avances||typeof p.avances!=="object"||Array.isArray(p.avances))throw new Error("invalid_status");
 const n=p.pendientes.filter(x=>x?.tarea==="buscar").length;
 st.textContent=searchWatchRows(p)?"18 búsquedas pendientes identificadas. No se creó ninguna orden.":n+" filas de búsqueda pendientes; no se verificaron 18 órdenes exactas. Ningún cierre inferido.";
 startSearchWatch(p,token,true);
}catch{if(session===token)st.textContent="No pude verificar el estado. No se creó ninguna orden.";}
finally{button.disabled=false;}
return;
}const draft=previewRadarMode(entered,Boolean(session));if(draft){if(modeInFlight){st.textContent="Ya hay una orden en comprobación. No se envió otra.";return;}const token=session, isSearch=draft.params.t==="buscar", label=isSearch?"Buscar en":draft.params.t==="pausar"?"Pausar":"Reanudar";const confirm=document.createElement("button");confirm.type="button";confirm.textContent="Confirmar: "+label.toLowerCase()+" los 18 radares";st.textContent=isSearch?"Buscar en los 18 radares. Solo deja la orden en cola para los ciclos existentes; no envía postulaciones ni mensajes a chats. Aún no se puso en cola.":label+" los 18 radares. Cambia el modo de trabajo de Radar Mundial; no toca horarios, proyectos ni chats separados. Aún no se ejecutó la orden.";pendingMode=confirm;pane.replaceChildren(confirm);confirm.addEventListener("click",async()=>{if(pendingMode!==confirm||session!==token)return;pendingMode=null;modeInFlight=true;confirm.disabled=true;st.textContent="Comprobando la orden…";try{const r=await request("/rest/v1/rpc/"+draft.rpc,draft.params,token);if(!r.ok)throw new Error("command_denied");const result=await r.json();if(session!==token||!confirm.isConnected)return;if(isSearch){st.textContent=searchQueueReceipt(result);startSearchWatch(result,token);return;}if(result?.pausa!==(draft.params.t==="pausar"))throw new Error("unverified_state");st.textContent=result.pausa?"Radar Mundial está en pausa.":"Radar Mundial está activo.";}catch{if(session===token&&confirm.isConnected)st.textContent="No pude comprobar el estado de la orden. Consulte el estado antes de intentarlo de nuevo.";}finally{modeInFlight=false;confirm.remove();}});return;}if(!session||!command.test(norm(byId("command").value))){st.textContent="Por ahora use «Deme un informe de todos». No se ejecutó ninguna orden.";return;}const b=e.currentTarget.querySelector("button"),token=session;b.disabled=true;st.textContent="Consultando la nube…";try{const p=await data(token);if(session!==token)return;latestReport=p;const row=text=>{const li=document.createElement("li");li.textContent=text;return li;};const lines=p.radars.map(r=>row("Radar "+String(r.radar_id).padStart(2,"0")+": "+(r.last_source_evidence_at?"evidencia de fuente registrada":"sin evidencia de fuente")+(r.regional_records===null?" · sin fuente regional de expedientes":" · "+r.regional_records+" registros regionales")));lines.push(...p.projects.map(x=>{if(x.status==="not_connected")return row(x.name+": informe no conectado");const labels={verificado:"verificado",reportado:"reportado en el proyecto",bloqueado:"bloqueado"};const li=row(x.name+" ["+labels[x.status]+"]: "+x.summary);if(x.sourceAt)li.append(document.createTextNode(" · "+new Date(x.sourceAt).toLocaleDateString("es-CO",{timeZone:"America/Bogota"})));if(typeof x.sourceUrl==="string"&&/^https:\/\/(?:chatgpt\.com\/c\/[0-9a-f-]+|github\.com\/andersonmartinezquiroga-ux\/SM-Personal-Trainer\/actions\/runs\/\d+)$/.test(x.sourceUrl)){const link=document.createElement("a");link.href=x.sourceUrl;link.target="_blank";link.rel="noopener noreferrer";link.textContent="Ver fuente";li.append(document.createTextNode(" · "),link);}return li;}));pane.replaceChildren(...lines);const n=p.projects.filter(x=>x.status!=="not_connected").length;st.textContent="18 radares · "+n+" de 5 proyectos con último informe · 0 envíos."; }catch{if(session===token)st.textContent="No pude verificar un informe de la nube. No se enviaron órdenes.";}finally{b.disabled=false;}});
