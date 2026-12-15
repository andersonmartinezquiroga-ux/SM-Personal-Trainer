const radar42Catalog=[["LAT-01","Latinoamérica y Caribe","Empleo y contratos",9],["LAT-02","Latinoamérica y Caribe","Clientes de entrenamiento",1],["LAT-03","Latinoamérica y Caribe","Donación de tecnología",11],["LAT-04","Latinoamérica y Caribe","Subvenciones y premios",null],["LAT-05","Latinoamérica y Caribe","Patrocinios",null],["LAT-06","Latinoamérica y Caribe","Incubación y mentoría",null],["LAT-07","Latinoamérica y Caribe","Alianzas, universidades y gobierno",17],["NAM-01","EE. UU. y Canadá","Empleo y contratos",8],["NAM-02","EE. UU. y Canadá","Clientes de entrenamiento",7],["NAM-03","EE. UU. y Canadá","Donación de tecnología",null],["NAM-04","EE. UU. y Canadá","Subvenciones y premios",13],["NAM-05","EE. UU. y Canadá","Patrocinios",null],["NAM-06","EE. UU. y Canadá","Incubación y mentoría",null],["NAM-07","EE. UU. y Canadá","Alianzas, universidades y gobierno",2],["EUR-01","Europa y Eurasia europea","Empleo y contratos",3],["EUR-02","Europa y Eurasia europea","Clientes de entrenamiento",10],["EUR-03","Europa y Eurasia europea","Donación de tecnología",12],["EUR-04","Europa y Eurasia europea","Subvenciones y premios",null],["EUR-05","Europa y Eurasia europea","Patrocinios",14],["EUR-06","Europa y Eurasia europea","Incubación y mentoría",16],["EUR-07","Europa y Eurasia europea","Alianzas, universidades y gobierno",null],["MENA-01","Oriente Medio y Norte de África","Empleo y contratos",4],["MENA-02","Oriente Medio y Norte de África","Clientes de entrenamiento",null],["MENA-03","Oriente Medio y Norte de África","Donación de tecnología",null],["MENA-04","Oriente Medio y Norte de África","Subvenciones y premios",15],["MENA-05","Oriente Medio y Norte de África","Patrocinios",null],["MENA-06","Oriente Medio y Norte de África","Incubación y mentoría",null],["MENA-07","Oriente Medio y Norte de África","Alianzas, universidades y gobierno",18],["APAC-01","Asia y Oceanía","Empleo y contratos",5],["APAC-02","Asia y Oceanía","Clientes de entrenamiento",null],["APAC-03","Asia y Oceanía","Donación de tecnología",null],["APAC-04","Asia y Oceanía","Subvenciones y premios",null],["APAC-05","Asia y Oceanía","Patrocinios",null],["APAC-06","Asia y Oceanía","Incubación y mentoría",null],["APAC-07","Asia y Oceanía","Alianzas, universidades y gobierno",null],["AFR-01","África subsahariana","Empleo y contratos",6],["AFR-02","África subsahariana","Clientes de entrenamiento",null],["AFR-03","África subsahariana","Donación de tecnología",null],["AFR-04","África subsahariana","Subvenciones y premios",null],["AFR-05","África subsahariana","Patrocinios",null],["AFR-06","África subsahariana","Incubación y mentoría",null],["AFR-07","África subsahariana","Alianzas, universidades y gobierno",null]];
const renderRadar42=(panel,pane)=>{const listed=new Map(panel.radars.map(r=>[r.radar_id,r]));const groups=new Map();for(const [code,region,lane,legacy] of radar42Catalog){if(!groups.has(region))groups.set(region,[]);const row=document.createElement("li");const state=legacy&&listed.has(legacy)?"Radar "+String(legacy).padStart(2,"0")+" existente · asignación propuesta":"Consulte la ficha para ver su estado";row.textContent=code+" · "+lane+": "+state;groups.get(region).push(row);}const content=[];for(const [region,entries] of groups){const g=document.createElement("li"),h=document.createElement("strong"),l=document.createElement("ul");h.textContent=region;l.append(...entries);g.append(h,l);content.push(g);}pane.replaceChildren(...content);};
const base="https://dfqjwlsgqetyxdrsuviy.supabase.co";
const key="sb_publishable_P2OnnQQ1JBHfDRRKut-trg_V-2isCjX"; // Publishable key only. Privilege is enforced by PostgreSQL.
const byId=id=>document.getElementById(id);
let session=null,lastLogin=0, latestReport=null,pendingMode=null,modeInFlight=false;
const previewRadarMode=(input,authenticated)=>{if(authenticated!==true||typeof input!=="string")return null;const m=/^(?:(pausar|reanudar) (?:los )?18 radares|(buscar) en los 18 radares)$/.exec(norm(input));return m?{rpc:"sjm_mando18_v3",params:{t:m[1]??m[2],n:0,v:null},scope:"18 radares",previewOnly:true}:null;};
const searchQueueReceipt=result=>{if(result?.pausa!==false||!Number.isSafeInteger(result.nuevas)||result.nuevas<0||result.nuevas>18||!Array.isArray(result.pendientes))throw new Error("unverified_search_queue");const rows=result.pendientes.filter(x=>x?.tarea==="buscar");if(rows.some(x=>!Number.isSafeInteger(x.radar)||x.radar<1||x.radar>18))throw new Error("unverified_search_radar");const ids=[...new Set(rows.map(x=>x.radar))].sort((a,b)=>a-b);if(result.nuevas>ids.length)throw new Error("conflicting_search_receipt");return `${result.nuevas} nuevas órdenes en cola · ${ids.length}/18 radares con búsqueda pendiente${ids.length?": "+ids.map(x=>String(x).padStart(2,"0")).join(", "):""}. No acredita ejecución ni postulaciones.`;};
const command=/^(?:(?:deme|dame|muestre|muestra|ver) (?:un |el )?)?informe(?:s)? de tod(?:os|as)(?: los destinos)?$/;
const norm=text=>text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"").trim().replace(/[.!?¡¿]+$/g,"").replace(/\s+/g," ");
const request=(path,body,bearer,timeout=10000)=>fetch(base+path,{method:"POST",headers:{apikey:key,"Content-Type":"application/json",...(bearer?{Authorization:"Bearer "+bearer}:{})},body:JSON.stringify(body),redirect:"error",cache:"no-store",signal:AbortSignal.timeout(timeout)});
const names={cards:["Radar Mundial","6 regiones · 42 radares · historial y actividad por estado"],history:["Historial consolidado de candidaturas","Expedientes agrupados por identidad comprobable. Los registros sin vínculo confirmado se conservan para conciliación; no son nuevas candidaturas."],ecosystem:["Centro de sistemas IA 360","Agentes, radares, motores, expedientes y herramientas del ecosistema SJM 360. Los estados operativos se consultan en la memoria central."],sources:["Archivo de fuentes","Historial de los registros originales, incluidos Airtable y otras fuentes. Puede haber duplicados entre fuentes; no equivale a candidaturas únicas."],archive:["Actividad e historial","Consulte todas las gestiones registradas en la base central y el estado real de las colas de búsqueda."],news:["Buenas Noticias","Acuses oficiales y aprobaciones registradas. No equivalen a ingresos garantizados."],action:["Centro de Acción","Gestiones reales, ordenadas por prioridad y responsabilidad. El ciclo automático prepara los casos; una orden no equivale a una candidatura enviada."],important:["Centro de Acción","Gestiones por resolver." ],urgent:["Urgentes","Vencen en las próximas 24 horas según la fecha registrada. Confirme la vigencia antes de actuar."],catalog:["Mapa de los 42 radares","Abra «Mapa de los 42» en el menú lateral y elija una región para ver sus siete radares. El estado y las consultas están en cada ficha."],commands:["Comandos","Escriba o dicte una instrucción. Consulte su estado, resultado y evidencia. Las instrucciones sin ejecutor quedan registradas, no ejecutadas."]};
const stampDate=v=>new Date(v).toLocaleString("es-CO",{timeZone:"America/Bogota",dateStyle:"short",timeStyle:"short"});
const labels={identified:"identificado",eligibility_review:"por verificar requisitos",draft:"borrador",response:"respuesta registrada",approved:"aprobado en el registro"};
const show=id=>{if(id==="important"||id==="urgent")id="action";delete byId("section").dataset.mode;byId("section").removeAttribute("aria-label");radarTree.querySelectorAll("button[aria-current=true]").forEach(x=>x.setAttribute("aria-current","false"));const [title,description]=names[id];const p=byId("overview");p.replaceChildren();byId("section-title").textContent=title;byId("description").textContent=description;byId("command-status").hidden=id!=="commands";byId("report").hidden=id!=="commands";p.hidden=id==="commands";document.querySelectorAll("[data-view]").forEach(x=>x.setAttribute("aria-current",String(x.dataset.view===id)));
if(id==="commands"){renderCommandHistory(byId("report"));return;}if(id==="action"){renderActionCenter(p);return;}if(!latestReport)return;if(id==="news"){renderGoodNews(p);return;}if(id==="catalog")return;if(id==="archive"){renderFullArchive(p);return;}if(id==="sources"){renderSourceArchive(p);return;}if(id==="ecosystem"){renderEcosystem(p);return;}if(id==="history"){renderConsolidatedHistory(p);return;}if(id==="cards"){byId("section").dataset.mode="category";renderHistory(p,null);return;}
const rows=latestReport.panels[id]??[];
if(!rows.length){const empty=document.createElement("p");empty.textContent="No hay elementos registrados en esta sección.";p.append(empty);return;}
const list=reportNode("div",undefined,"sjm-news-list");rows.forEach(x=>{const card=reportNode("article",undefined,"sjm-news-card");card.append(reportNode("span",labels[x.status]||showState(x.status),"sjm-state received"),reportNode("h4",x.entity),makeOffer(x),reportNode("p",x.title,"sjm-opportunity"));if(x.due_at)card.append(reportNode("p","Fecha de cierre registrada: "+stampDate(x.due_at),"sjm-card-meta"));list.append(card);});p.append(list);
};
const loadCompleteHistory=async tok=>{
 const r=await fetch(base+"/rest/v1/rpc/sjm_radar_cards_v1",{method:"POST",headers:{apikey:key,"Content-Type":"application/json",Authorization:"Bearer "+tok},body:"{}",redirect:"error",cache:"no-store",signal:AbortSignal.timeout(45000)});
 if(!r.ok)throw Error("history_unavailable");const a=await r.json();
 if(a?.ok!==true||!Number.isSafeInteger(a.total)||!Array.isArray(a.items)||a.items.length!==a.total||new Set(a.items.map(x=>x.id)).size!==a.total||a.items.some(x=>typeof x.entity!=="string"||typeof x.title!=="string"||typeof x.status!=="string"||!(x.region===null||Number.isInteger(x.region)&&x.region>=1&&x.region<=6)||!(x.slot===null||Number.isInteger(x.slot)&&x.slot>=1&&x.slot<=7)))throw Error("incomplete_history");
 return a;
};
const data=async(tok,includeHistory=true)=>{const r=await request("/rest/v1/rpc/sjm_radar_command_report_v3",{},tok,45000);if(!r.ok)throw new Error("protected_report_unavailable");const p=await r.json();if(p?.ok!==true||p.readOnly!==true||p.sent!==0||!Array.isArray(p.radars)||p.radars.length!==18||!Array.isArray(p.projects)||p.projects.length!==5)throw new Error("invalid_report");
const stamp=v=>v===null||typeof v==="string"&&Number.isFinite(Date.parse(v));
if(!p.radars.every((x,i)=>x.radar_id===i+1&&typeof x.activity_source_present==="boolean"&&stamp(x.last_source_evidence_at)&&(i<6?Number.isSafeInteger(x.regional_records)&&x.regional_records>=0:x.regional_records===null)))throw new Error("invalid_rows");
if(!p.projects.every((x,i)=>x.name===["Supercerebro","Iglesia","IA 360","Marketing","Traductor"][i]&&(["verificado","reportado","bloqueado"].includes(x.status)? typeof x.summary==="string"&&x.summary.length>=10&&x.summary.length<=500&&stamp(x.sourceAt):x.status==="not_connected")))throw new Error("invalid_projects");if(!p.panels||!["urgent","important"].every(k=>Array.isArray(p.panels[k])&&p.panels[k].length<=12&&p.panels[k].every(x=>typeof x.entity==="string"&&typeof x.title==="string"&&Object.hasOwn(labels,x.status)&&stamp(x.due_at))))throw new Error("invalid_panels");
if(includeHistory){try{p.cardHistory=await loadCompleteHistory(tok);}catch{p.cardHistory=latestReport?.cardHistory??null;p.historyStale=!!p.cardHistory;}}else{p.cardHistory=null;p.historyStale=false;}
return p;};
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
byId("login-form").addEventListener("submit",async e=>{
 e.preventDefault();const now=Date.now();if(now-lastLogin<2000)return;lastLogin=now;
 const b=e.currentTarget.querySelector("button"),field=byId("password"),status=byId("login-status");b.disabled=true;status.textContent="Verificando acceso…";let phase="auth";
 try{
  const r=await request("/auth/v1/token?grant_type=password",{email:byId("email").value.trim(),password:field.value});field.value="";
  if(!r.ok)throw new Error(r.status===400||r.status===401?"login_failed":"auth_unavailable");
  const s=await r.json();if(typeof s?.access_token!=="string"||!s.access_token)throw new Error("login_failed");
  phase="report";status.textContent="Cuenta autenticada. Cargando informe privado…";
  const report=await data(s.access_token,false);
  phase="render";stopSearchWatch();session=s.access_token;latestReport=report;
  buildRadarTree(report);show(location.hash==="#ecosistema"?"ecosystem":"history");
  byId("login").hidden=true;byId("app").hidden=false;
 }catch(err){
  field.value="";session=null;latestReport=null;byId("app").hidden=true;byId("login").hidden=false;
  status.textContent=phase==="report"?"Cuenta autenticada. No respondió o no se pudo validar el informe privado. No cambie su contraseña. Reintente el acceso.":phase==="render"?"Cuenta autenticada, pero falló la presentación del panel. Reintente el acceso.":err.message==="login_failed"?"No se pudo iniciar sesión. Verifique su cuenta y contraseña.":"No respondió el servicio de autenticación. Reintente el acceso.";
 }finally{b.disabled=false;}
});
const radarTree=document.createElement("details");radarTree.className="radar-tree";radarTree.id="radar-tree";
const treeTitle=document.createElement("summary");treeTitle.textContent="Mapa de los 42";radarTree.append(treeTitle);
const legend=document.createElement("p");legend.className="tree-legend";legend.textContent="Número: todos los registros históricos de esta sección, activos y archivados. No indica aprobación.";radarTree.append(legend);
document.querySelector("#app nav").prepend(radarTree);
const regionKeys=["LAT","NAM","EUR","MENA","APAC","AFR"];
const showState=s=>({application_sent:"Postulación registrada",query_sent:"Consulta enviada",awaiting_response:"En espera de respuesta",eligibility_review:"Revisando requisitos",rejected:"Descartado",rejected_or_ineligible:"Descartado o no elegible",paused:"Pausado",response:"Respuesta registrada",closed:"Cerrado",draft:"Borrador",identified:"Identificado"})[s]??s??"Sin estado";
const regionLabel=["","Latinoamérica y Caribe","EE. UU. y Canadá","Europa y Eurasia europea","Oriente Medio y Norte de África","Asia y Oceanía","África subsahariana"];
const proofRank=r=>r.verification==="acuse_referenciado_en_base"?3:r.verification==="referencia_de_comprobante"?2:r.next_step?1:0;
const liveRows=(region,slot=null)=>{
 const all=latestReport?.cardHistory?.items;
 if(!Array.isArray(all))return [];
 return all.filter(r=>(region===null||region===0?r.region===null||region===null:r.region===region)&&(slot===null||slot===0?r.slot===null||slot===null:r.slot===slot));
};
const addActivity=(target,count,cls)=>{
 if(!count)return;
 const mark=document.createElement("span");mark.className=cls;mark.textContent=String(count);mark.title=count+" registros históricos";mark.setAttribute("aria-label",mark.title);target.append(mark);
};
const sentStatus=s=>/^(application_sent|postulacion enviada con acuse|postulacion enviada|enviada)$/.test(norm(s));
const hasSendEvidence=r=>["acuse_referenciado_en_base","referencia_de_comprobante"].includes(r.verification);
const stateOf=r=>{
 const s=norm(r.status), sent=sentStatus(r.status), replied=/^(response|respuesta recibida)$/.test(s);
 const now=Date.now(), due=r.due?Date.parse(r.due):NaN;
 if(r.archived===true||r.history_status==="historico_archivado")return ["gray","Histórico · archivado","Conservar expediente y evidencia; no reactivar sin comprobar vigencia."];
 if(r.receipt===true)return ["green","Enviada · con referencia","Consultar el comprobante y hacer seguimiento, sin duplicar."];
 if(r.history_status==="envio_declarado_por_verificar")return ["yellow","Envío reportado · verificar acuse","Verificar el comprobante antes de marcarla como enviada."];
 if(sent&&hasSendEvidence(r))return ["green","Enviada · con referencia","Esperar respuesta, sin volver a postular."];
 if(s==="needs_owner_approval"||s==="requiere autorizacion")return ["red","Requiere autorización","Revisar el paso que requiere autorización."];
 if(s==="approved")return ["yellow","Aprobación por revisar","Revisar la aprobación y el siguiente paso."];
 if(replied)return ["yellow","Respuesta por revisar","Revisar qué pide la respuesta."];
 if(sent)return ["yellow","Envío reportado · sin comprobar","Verificar el comprobante antes de marcarla como enviada."];
 if(/^(awaiting_response|pendiente respuesta|consulta enviada|query_sent)$/.test(s))return ["blue","Esperando respuesta","Revisar si llegó una respuesta."];
 if(Number.isFinite(due)&&due>=now&&due-now<=86400000)return ["red","Vence pronto","Revisar los requisitos antes del cierre."];
 return ["yellow","Por hacer","Confirmar requisitos y preparar la gestión."];
};
const renderHistory=(root,regionId,slot=null)=>{
 const box=document.createElement("section"), summary=document.createElement("p");
 summary.className="category-filter-message";summary.setAttribute("role","status");root.append(box);
 const archive=latestReport?.cardHistory;
 if(!archive||!Array.isArray(archive.items)){summary.textContent="Inventario completo no disponible. No se muestran cifras parciales como si fueran el total.";const retry=document.createElement("button");retry.type="button";retry.textContent="Recuperar historial completo";box.append(summary,retry);retry.addEventListener("click",async()=>{const tok=session;retry.disabled=true;try{const a=await loadCompleteHistory(tok);if(session!==tok||!box.isConnected)return;latestReport.cardHistory=a;latestReport.historyStale=false;buildRadarTree(latestReport);box.remove();renderHistory(root,regionId,slot);}catch{summary.textContent="La consulta completa no respondió. Los expedientes siguen en la base; vuelva a intentar.";}finally{retry.disabled=false;}});return;}
 const rows=liveRows(regionId,slot);
 
 const strip=document.createElement("ul"), bar=document.createElement("div"), pager=document.createElement("div");
 strip.className="opportunity-track";strip.tabIndex=0;strip.setAttribute("aria-label","Fichas de oportunidades, deslice de lado");
 bar.className="opportunity-filters";bar.setAttribute("aria-label","Filtrar por estado");pager.className="opportunity-nav";
 const back=document.createElement("button"), forward=document.createElement("button"), counter=document.createElement("p");
 back.type="button";forward.type="button";back.textContent="Anterior";forward.textContent="Siguiente";counter.setAttribute("aria-live","polite");pager.append(back,counter,forward);
 const ranked=rows.map(r=>[r,stateOf(r)]).sort((a,b)=>["green","blue","red","yellow","gray"].indexOf(a[1][0])-["green","blue","red","yellow","gray"].indexOf(b[1][0])||(Date.parse(b[0].updated)||0)-(Date.parse(a[0].updated)||0));
 let visible=[],active=0,filter="all",page=0,filtered=[];const size=40;
 const labels=[["all","Todas"],["green","Enviadas"],["blue","Esperando respuesta"],["yellow","Por hacer"],["red","Urgente"],["gray","Archivadas"]];
 const line=(label,value)=>{const p=document.createElement("p"), b=document.createElement("b");b.textContent=label+": ";p.append(b,document.createTextNode(value));return p;};
 const update=()=>{counter.textContent=visible.length?(page*size+active+1)+" de "+filtered.length:"0 fichas";back.disabled=page===0&&active===0;forward.disabled=page*size+active>=filtered.length-1;};
 const go=(n)=>{if(n<0&&page>0){page--;draw(false);go(visible.length-1);return;}if(n>=visible.length&&(page+1)*size<filtered.length){page++;draw(false);return;}const i=Math.max(0,Math.min(n,visible.length-1)),child=strip.children[i];if(!child)return;active=i;
  const reduced=matchMedia("(prefers-reduced-motion: reduce)").matches;strip.scrollTo({left:child.offsetLeft-strip.children[0].offsetLeft,behavior:reduced?"auto":"smooth"});update();
 };
 strip.addEventListener("scroll",()=>{if(!visible.length)return;const base=strip.children[0].offsetLeft;let best=Infinity;for(let i=0;i<visible.length;i++){const d=Math.abs(strip.children[i].offsetLeft-base-strip.scrollLeft);if(d<best){best=d;active=i;}}update();},{passive:true});
 back.addEventListener("click",()=>go(active-1));forward.addEventListener("click",()=>go(active+1));
 strip.addEventListener("keydown",e=>{if(e.key==="ArrowRight"||e.key==="ArrowLeft"){e.preventDefault();go(active+(e.key==="ArrowRight"?1:-1));}});
 const draw=(reset=true)=>{if(reset)page=0;filtered=ranked.filter(([,s])=>filter==="all"||s[0]===filter);visible=filtered.slice(page*size,(page+1)*size);active=0;strip.replaceChildren();strip.scrollLeft=0;
  bar.querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.filter===filter)));
  summary.textContent=(latestReport.historyStale?"Última lectura completa disponible · ":"")+rows.length+" registros históricos en esta sección · "+filtered.length+" con el filtro actual · "+rows.filter(r=>r.archived===true).length+" archivados. "+(visible.length?"":"No hay fichas de este estado.");summary.hidden=false;
  for(const [r,[tone,label,fallback]] of visible){
    const card=document.createElement("li"), stage=document.createElement("div"), company=document.createElement("h3"), opp=document.createElement("p");
    stage.className="opportunity-stage "+tone;stage.textContent=label;company.textContent=r.entity;opp.className="opportunity-name";opp.textContent=r.title;
    card.append(stage,company,makeOffer(r),opp,line("Dónde queda",r.place||(regionLabel[r.region]?regionLabel[r.region]+" · ubicación exacta por confirmar":"Ubicación no confirmada")),line("En qué va",norm(r.status)==="postulacion enviada con acuse"&&r.verification==="sin_validacion_de_resultado"?"Postulación reportada; acuse no verificado":showState(r.status)),line("Qué toca",r.next_step||fallback));
    if(r.due)card.append(line("Fecha registrada",stampDate(r.due)));if(r.updated)card.append(line("Actualizado",stampDate(r.updated)));if(r.references)card.append(line("Historial",String(r.references)+" referencias conservadas"+(r.linked?"":" · identidad por conciliar")));if(r.receipt===true)card.append(line("Acuse","Referencia oficial registrada"));
    strip.append(card);
  }update();pager.hidden=!visible.length;
 };
 for(const [key,label] of labels){const b=document.createElement("button");b.type="button";b.dataset.filter=key;b.dataset.hasRecords=String(key==="all"?ranked.length>0:ranked.some(([,stage])=>stage[0]===key));b.textContent=label;b.addEventListener("click",()=>{filter=key;draw();});bar.append(b);}
 const totals=document.createElement("section"), totalsTitle=document.createElement("h3");totals.className="category-totals";totalsTitle.textContent="Totales de esta categoría";totals.append(totalsTitle);
 const counted=key=>ranked.filter(([,s])=>s[0]===key).length;
 const applications=rows.filter(r=>sentStatus(r.status)).length;
 for(const [label,n] of [["Postulaciones registradas",applications],["Enviadas con referencia",counted("green")],["Esperando respuesta",counted("blue")],["Por hacer",counted("yellow")],["Urgente",counted("red")],["Archivadas",counted("gray")],["Total histórico",rows.length]]){const line=document.createElement("span"),b=document.createElement("b");b.textContent=String(n);line.append(b,document.createTextNode(" "+label));totals.append(line);}
 box.append(bar,summary,strip,pager,totals);draw();
};
// Only show pilot controls after the owner-only RPC verifies availability.
const mountRadar19=(root)=>{
 const token=session;if(!token)return;
 const box=document.createElement("section"),status=document.createElement("p"),details=document.createElement("ul");
 status.setAttribute("role","status");box.append(status);
 const search=document.createElement("button"),refresh=document.createElement("button");
 search.type=refresh.type="button";search.textContent="Buscar con Radar 19";refresh.textContent="Actualizar estado";
 box.append(search,refresh,details);
 let pendingKey=null,busy=false;
 const run=async action=>{
   if(busy||session!==token)return;
   busy=true;search.disabled=refresh.disabled=true;
   try{
     if(action==="buscar")pendingKey??=crypto.randomUUID();
     const r=await request("/rest/v1/rpc/sjm_radar19_panel_v1",{p_action:action,p_request:action==="buscar"?pendingKey:null},token);
     if(!r.ok)throw new Error("radar19_unavailable");
     const v=await r.json();
     const states={idle:"Sin búsquedas",queued:"Búsqueda en cola",working:"Búsqueda en curso",sources_checked:"3 catálogos oficiales consultados. No confirma oportunidades elegibles ni postulaciones.",partial:"Solo respondieron "+v.sourcesChecked+" de 3 fuentes. Búsqueda incompleta.",blocked:"No respondió ninguna de las 3 fuentes. Búsqueda bloqueada."};
     if(v?.radar!==19||typeof v.paused!=="boolean"||!Object.hasOwn(states,v.status)||(v.status==="sources_checked"&&v.sourcesChecked!==3)||(v.status==="blocked"&&v.sourcesChecked!==0)||(v.status==="partial"&&![1,2].includes(v.sourcesChecked)))throw new Error("radar19_unverified");
     if(session!==token||!radarTree.querySelector('[data-slot="LAT-04"][aria-current="true"]'))return;
     if(!box.isConnected)root.prepend(box);
     status.textContent=(v.paused?"Radar Mundial en pausa. ":"")+states[v.status];
     details.replaceChildren();
     if(v.detailReview?.state==="detail_sources_checked"&&Array.isArray(v.detailReview.references)){
       for(const ref of v.detailReview.references.slice(0,3)){
         if(typeof ref?.url!=="string"||!/^https:\/\/www\.minciencias\.gov\.co\/node\/[1-9][0-9]{0,8}$/.test(ref.url))continue;
         const li=document.createElement("li"),link=document.createElement("a");
         const answered=ref.http===200&&typeof ref.contentHash==="string"&&/^[0-9a-f]{64}$/.test(ref.contentHash);
         link.href=ref.url;link.target="_blank";link.rel="noopener noreferrer";
         link.textContent="Ficha de Minciencias #"+ref.url.split("/").pop();
         const cutoff=ref.cutoff;
         const elapsed=cutoff?.state==="published_cutoff_passed"&&typeof cutoff.date==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(cutoff.date);
         li.append(link,document.createTextNode(!answered?" · no se pudo leer":elapsed?" · cierre publicado: "+cutoff.date.split("-").reverse().join("/")+" (ya pasó)":" · requisitos sin verificar"));
         details.append(li);
       }
     }
     search.textContent="Buscar con Radar 19";
     if(action==="buscar")pendingKey=null;
     search.disabled=v.paused||v.status==="queued"||v.status==="working";
   }catch{
     if(session===token&&box.isConnected){
       status.textContent="No se pudo comprobar la orden. Consulte el estado antes de repetir.";
       search.disabled=false;
     }
   }finally{busy=false;refresh.disabled=false;}
 };
 search.addEventListener("click",()=>{
   // A second explicit tap confirms; no automatic sends.
   if(search.textContent!=="Confirmar búsqueda"){search.textContent="Confirmar búsqueda";return;}
   void run("buscar");
 });
 refresh.addEventListener("click",()=>void run("status"));
 void run("status");
};
// Opt-in expansion slots. Keep the established Radar 19 and legacy controls unchanged.
const mountRadar42Slot=(root,slot)=>{
 const token=session;
 if(!token||!radar42Catalog.some(x=>x[0]===slot&&x[3]===null)||slot==="LAT-04")return;
 const active=()=>session===token&&!!radarTree.querySelector('[data-slot="'+slot+'"][aria-current="true"]');
 const box=document.createElement("section"),note=document.createElement("p");
 const results=document.createElement("ul"),search=document.createElement("button"),refresh=document.createElement("button");
 search.type=refresh.type="button";search.textContent="Buscar en este radar";refresh.textContent="Actualizar estado";
 note.setAttribute("role","status");box.append(note,search,refresh,results);
 let key=null,busy=false;
 const states={idle:"Sin búsquedas",queued:"Búsqueda en cola",working:"Búsqueda en curso",sources_checked:"Fuentes consultadas",partial:"Respondió solo una parte de las fuentes",blocked:"Ninguna fuente respondió"};
 const run=async action=>{
  if(!active()||busy)return;
  busy=true;search.disabled=refresh.disabled=true;
  try{
   if(action==="buscar")key??=crypto.randomUUID();
   const r=await request("/rest/v1/rpc/sjm_radar42_slot_v1",{p_slot:slot,p_action:action,p_request:action==="buscar"?key:null},token);
   if(!r.ok)throw new Error("slot_unavailable");
   const v=await r.json();
   if(!active()||v?.slot!==slot)return;
   if(v.state==="not_enabled"){box.remove();return;}
   if(!Object.hasOwn(states,v.state)||typeof v.paused!=="boolean")throw new Error("invalid_slot");
   results.replaceChildren();
   const evidence=v.report?.sources;
   if(!["idle","queued","working"].includes(v.state)){
    if(!Array.isArray(evidence)||evidence.length<2||evidence.length>3||
       v.report.verifiedOpportunities!==0||v.report.submissions!==0)throw new Error("invalid_slot_report");
    for(const source of evidence){
     if(typeof source.name!=="string"||typeof source.caveat!=="string"||typeof source.responded!=="boolean"||
        typeof source.url!=="string"||!/^https:\/\/[a-z0-9.-]+\/[^\s]*$/.test(source.url))throw new Error("invalid_slot_source");
     const li=document.createElement("li"),link=document.createElement("a");
     link.href=source.url;link.target="_blank";link.rel="noopener noreferrer";link.textContent=source.name;
     li.append(link,document.createTextNode((source.responded?" · Respondió. ":" · No respondió. ")+source.caveat));
     results.append(li);
    }
   }
   if(!box.isConnected)root.prepend(box);
   note.textContent=(v.paused?"Radar Mundial en pausa. ":"")+states[v.state]+(evidence?". No confirma oportunidades aptas ni postulaciones.":"");
   search.textContent="Buscar en este radar";
   if(action==="buscar")key=null;
   search.disabled=v.paused||v.state==="queued"||v.state==="working";
  }catch{
   if(active()&&box.isConnected){note.textContent="No se pudo comprobar el estado. Consulte antes de repetir.";search.disabled=false;}
  }finally{busy=false;refresh.disabled=false;}
 };
 search.addEventListener("click",()=>{if(search.textContent!=="Confirmar búsqueda"){search.textContent="Confirmar búsqueda";return;}void run("buscar");});
 refresh.addEventListener("click",()=>void run("status"));
 void run("status");
};
const radarDisplayState=(row,legacy)=>!legacy||!row?["preparation","Estado en la ficha"]:row.last_source_evidence_at?["evidence","Evidencia registrada"]:["no-evidence","Conectado, sin evidencia registrada"];
const buildRadarTree=panel=>{
  const regions=new Map(), state=new Map(Array.from(radarTree.querySelectorAll(".radar-region"),x=>[x.dataset.region,x.open]));
  const radars=new Map(panel.radars.map(x=>[x.radar_id,x]));
  radarTree.replaceChildren(treeTitle,legend);
  for(const [code,region,lane,legacy] of radar42Catalog){
    if(!regions.has(region)){
      const d=document.createElement("details"), s=document.createElement("summary"), ul=document.createElement("ul");
      d.className="radar-region";d.dataset.region=region;d.open=state.get(region)??false;
      s.textContent=region;const index=regionKeys.indexOf(code.split("-")[0])+1;addActivity(s,liveRows(index).length,"activity-beacon");d.append(s,ul);const addRegional=(label,slot)=>{const li=document.createElement("li"),b=document.createElement("button");b.type="button";b.textContent=label;addActivity(b,liveRows(index,slot).length,"radar-row-beacon");b.addEventListener("click",()=>{setDrawer(false,drawer.classList.contains("drawer-open"));const p=byId("overview");p.hidden=false;p.replaceChildren();byId("report").hidden=true;byId("command-status").hidden=true;byId("section-title").textContent=region;byId("description").textContent=label;byId("section").dataset.mode="category";renderHistory(p,index,slot);});li.append(b);ul.append(li);};addRegional("Todas las fichas de esta región",null);addRegional("Categoría por confirmar",0);radarTree.append(d);regions.set(region,ul);
    }
    const row=radars.get(legacy), [kind,status]=radarDisplayState(row,legacy);
    const li=document.createElement("li"), b=document.createElement("button"), dot=document.createElement("span"), name=document.createElement("span");
    b.type="button";b.dataset.slot=code;b.setAttribute("aria-label",code+" · "+lane+" · "+status);dot.className="radar-dot "+kind;dot.title=status;dot.setAttribute("aria-hidden","true");name.textContent=lane;
    b.append(name);const count=liveRows(regionKeys.indexOf(code.split("-")[0])+1,Number(code.split("-")[1])).length;addActivity(b,count,"radar-row-beacon");if(count)b.setAttribute("aria-label",code+" · "+lane+" · "+count+" registros vigentes");li.append(b);regions.get(region).append(li);
    b.addEventListener("click",()=>{
      const open=drawer.classList.contains("drawer-open");setDrawer(false,open);
      document.querySelectorAll("[data-view]").forEach(x=>x.setAttribute("aria-current","false"));
      radarTree.querySelectorAll("button").forEach(x=>x.setAttribute("aria-current",String(x===b)));
      byId("section-title").textContent=lane;byId("description").textContent=region+" · "+code;
      byId("report").hidden=true;byId("command-status").hidden=true;
      const detail=byId("overview");detail.hidden=false;
      byId("section").dataset.mode="category";byId("section").setAttribute("aria-label",lane+" · "+region);detail.replaceChildren();renderHistory(detail,regionKeys.indexOf(code.split("-")[0])+1,Number(code.split("-")[1]));if(code==="LAT-04")mountRadar19(detail);else if(!legacy)mountRadar42Slot(detail,code);byId("section").scrollIntoView({block:"nearest"});
    });
  }
  const unc=document.createElement("button");unc.type="button";unc.textContent="Región por confirmar";addActivity(unc,liveRows(0).length,"activity-beacon");unc.addEventListener("click",()=>{setDrawer(false,drawer.classList.contains("drawer-open"));const p=byId("overview");p.hidden=false;p.replaceChildren();byId("report").hidden=true;byId("command-status").hidden=true;byId("section-title").textContent="Región por confirmar";byId("description").textContent="Fichas conservadas sin ubicación verificada";byId("section").dataset.mode="category";renderHistory(p,0);});radarTree.append(unc);
};
const commandStatusLabel=s=>({queued:"En cola",completed:"Terminada",awaiting_external:"Esperando comprobación externa",needs_authorization:"Requiere autorización",blocked:"Sin ejecutor o bloqueada",failed:"Falló",running:"En ejecución"})[s]||s;
function offerFor(item){
 if(typeof item?.offer==="string"&&item.offer.trim())return item.offer.trim();
 const matches=(latestReport?.cardHistory?.items??[]).filter(x=>x.entity===item?.entity&&x.title===item?.title);
 return matches.length===1&&typeof matches[0].offer==="string"&&matches[0].offer.trim()?matches[0].offer.trim():null;
}
function makeOffer(item){
 const offer=offerFor(item),p=document.createElement("div"),label=document.createElement("span"),value=document.createElement("strong");
 p.className="sjm-offer"+(offer?"":" sjm-offer-missing");label.textContent="QUÉ OFRECEN";value.textContent=offer||"Beneficio o remuneración por verificar";
 p.append(label,value);return p;
}
function reportNode(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;}
function renderActionCenter(root){
 const token=session, groups=[["prioridad_inmediata","Prioridad inmediata"],["por_resolver","Por resolver"],["requiere_samuel","Requiere a Samuel"],["seguimiento","Seguimiento"],["verificar_vigencia","Verificar vigencia"],["resuelto_o_cerrado","Resueltos o cerrados"]];
 const note=reportNode("p","","sjm-report-note"), cycle=reportNode("p","","sjm-report-note"),tabs=reportNode("div",undefined,"sjm-tabs"),list=reportNode("div",undefined,"sjm-news-list"),header=reportNode("div",undefined,"sjm-report-head"),refresh=reportNode("button","Actualizar","sjm-secondary"),prev=reportNode("button","Anterior","sjm-secondary"),next=reportNode("button","Siguiente","sjm-secondary"),pages=reportNode("div",undefined,"sjm-report-head");
 refresh.type=prev.type=next.type="button";note.setAttribute("role","status");header.append(note,refresh);pages.append(prev,next);root.append(header,cycle,tabs,list,pages);
 let group="por_resolver",off=0,busy=false;
 const load=async()=>{if(!token||session!==token||busy)return;busy=true;refresh.disabled=prev.disabled=next.disabled=true;note.textContent="Consultando expedientes…";
 try{const r=await request("/rest/v1/rpc/sjm_radar_action_center_v1",{p_group:group,p_offset:off},token);if(!r.ok)throw Error("unavailable");const d=await r.json();if(session!==token||!root.isConnected)return;if(d?.ok!==true||!Array.isArray(d.items)||d.offset!==off||!Number.isSafeInteger(d.matched))throw Error("invalid");
 note.textContent=d.total+" expedientes en la cola central · "+d.matched+" en esta sección";
 tabs.replaceChildren();for(const [key,label] of groups){const b=reportNode("button",label+" ("+(d.counts?.[key]??0)+")");b.type="button";b.setAttribute("aria-pressed",String(group===key));b.addEventListener("click",()=>{if(busy)return;group=key;off=0;load();});tabs.append(b);}
 const a=d.lastCycle?.result;if(a){cycle.textContent="Último ciclo: "+stampDate(d.lastCycle.at)+" · Requisitos nuevos: "+(a.requirements?.new_observations??0)+" · Revisiones nuevas: "+(a.triage?.new_triage??0)+" · Cambios de etapa: "+(a.preparation?.stage_changes??0)+". No acredita envíos.";}else cycle.textContent="Sin ciclo registrado.";
 list.replaceChildren();for(const x of d.items){const card=reportNode("article",undefined,"sjm-news-card");card.append(reportNode("span",groups.find(v=>v[0]===group)?.[1]??group,"sjm-state "+(x.receipt?"confirmed":group==="requiere_samuel"?"blocked":"received")),reportNode("h4",x.entity),makeOffer(x),reportNode("p",x.title,"sjm-opportunity"),reportNode("p","Próxima acción: "+(x.nextAction||"Revisar expediente"),"sjm-opportunity"),reportNode("p","Región: "+(regionLabel[x.region]||"Por clasificar")+" · Estado: "+showState(x.status)+(x.due?" · Fecha registrada: "+stampDate(x.due):""),"sjm-card-meta"));list.append(card);}
 if(!d.items.length)list.append(reportNode("p","No hay expedientes en esta sección.","sjm-report-note"));
 prev.disabled=off===0;next.disabled=off+d.items.length>=d.matched;
 }catch{if(session===token&&root.isConnected)note.textContent="No se pudo verificar la cola. Pulse Actualizar.";}finally{busy=false;refresh.disabled=false;}};
 refresh.addEventListener("click",load);prev.addEventListener("click",()=>{if(!busy){off=Math.max(0,off-20);load();}});next.addEventListener("click",()=>{if(!busy){off+=20;load();}});load();
}
function renderGoodNews(root){
 const token=session,note=reportNode("p","","sjm-report-note"),refresh=reportNode("button","Actualizar","sjm-secondary"),metrics=reportNode("div",undefined,"sjm-metrics"),tabs=reportNode("div",undefined,"sjm-tabs"),body=reportNode("div",undefined,"sjm-news-list");
 refresh.type="button";note.setAttribute("role","status");const head=reportNode("div",undefined,"sjm-report-head");head.append(note,refresh);root.append(head,metrics,tabs,body);
 let data=null,filter="all";
 const sections=[["approved","Aprobaciones registradas","Aprobación registrada","approved"],["receipts","Candidaturas con acuse","Acuse registrado","confirmed"],["received","Solicitudes recibidas","Recibida · alta pendiente","received"]];
 const draw=()=>{if(!data)return;metrics.replaceChildren();tabs.replaceChildren();body.replaceChildren();
 for(const [key,label] of sections){const metric=reportNode("div",undefined,"sjm-metric");metric.append(reportNode("strong",String(data[key].length)),reportNode("span",label));metrics.append(metric);}
 for(const [key,label] of [["all","Todas"],...sections.map(x=>[x[0],x[1]])]){const b=reportNode("button",label);b.type="button";b.setAttribute("aria-pressed",String(filter===key));b.addEventListener("click",()=>{filter=key;draw();});tabs.append(b);}
 for(const [key,label,status,tone] of sections){if(filter!=="all"&&filter!==key)continue;const items=data[key];if(!items.length)continue;
 const heading=reportNode("h3",label,"sjm-group-title");body.append(heading);
 for(const x of items){const card=reportNode("article",undefined,"sjm-news-card"),top=reportNode("div",undefined,"sjm-card-top"),state=reportNode("span",status,"sjm-state "+tone);
 top.append(state);card.append(top,reportNode("h4",x.entity),reportNode("p",x.title,"sjm-opportunity"),makeOffer(x));
 const detail=x.origin==="verified_employer_email"?"Comprobante por correo":x.origin==="site_confirmation"?"Comprobante del portal":x.origin==="verified_organizer_email"?"Recepción por correo; inscripción pendiente":"Alcance de aprobación por verificar";
 card.append(reportNode("p",detail+(x.date?" · Registro: "+stampDate(x.date):""),"sjm-card-meta"));body.append(card);}
 }
 if(!body.childElementCount)body.append(reportNode("p","No hay registros en esta categoría.","sjm-report-note"));
 };
 const load=async()=>{if(!token||session!==token)return;refresh.disabled=true;note.textContent="Consultando comprobantes…";
 try{const r=await request("/rest/v1/rpc/sjm_radar_good_news_v1",{},token);if(!r.ok)throw Error("unavailable");const d=await r.json();if(session!==token||!note.isConnected)return;if(d?.ok!==true||!Array.isArray(d.receipts)||!Array.isArray(d.approved))throw Error("invalid");
 data={receipts:d.receipts,approved:d.approved,received:Array.isArray(d.received)?d.received:[]};note.textContent="Resultados documentados. No equivalen a dinero recibido.";draw();
 }catch{if(session===token&&note.isConnected)note.textContent="No se pudieron comprobar las noticias. Pulse Actualizar.";}finally{refresh.disabled=false;}};
 refresh.addEventListener("click",load);load();
}
const reportLabels={active_jobs:"Trabajos activos",generated_at:"Fecha del informe",last_orchestration:"Última coordinación",open_incidents:"Incidentes abiertos",sources_configured:"Fuentes configuradas",cases:"Expedientes",projects:"Proyectos",groups:"Grupos de trabajo",scope:"Alcance",assignment_scope:"Asignación",browser_assignment:"Trabajo de navegador",browser_execution_verified:"Ejecución de navegador comprobada",external_submission:"Envío externo",external_check_completed:"Consulta externa terminada",verified_success:"Resultado verificado",status:"Estado",count:"Cantidad",total:"Total",name:"Nombre",title:"Título",entity:"Entidad",priority:"Prioridad",next_action:"Próxima acción"};
function readableResult(value,depth=0){
 if(value===null||value===undefined)return reportNode("span","No consta");
 if(typeof value==="boolean")return reportNode("span",value?"Sí":"No");
 if(typeof value!=="object")return reportNode("span",String(value));
 const wrap=reportNode("div",undefined,"sjm-result-tree");
 if(depth>=6){const pre=reportNode("pre",JSON.stringify(value,null,2));wrap.append(pre);return wrap;}
 if(Array.isArray(value)){if(!value.length)wrap.append(reportNode("span","Sin registros"));for(const item of value){const line=reportNode("div",undefined,"sjm-result-item");line.append(readableResult(item,depth+1));wrap.append(line);}return wrap;}
 for(const [key,item] of Object.entries(value)){const line=reportNode("div",undefined,"sjm-result-item"),label=reportNode("span",reportLabels[key]||key.replace(/_/g," "),"sjm-result-label");line.append(label,readableResult(item,depth+1));wrap.append(line);}return wrap;
}
function renderCommandHistory(root){
 const token=session;if(!token)return;root.replaceChildren();
 const box=reportNode("li",undefined,"sjm-command-board"),intro=reportNode("p","Elija una acción o escriba su instrucción en la barra inferior.","sjm-report-note"),shortcuts=reportNode("div",undefined,"sjm-action-grid"),refresh=reportNode("button","Actualizar resultados","sjm-secondary"),list=reportNode("ul",undefined,"sjm-command-list"),note=reportNode("p","","sjm-report-note");refresh.type="button";note.setAttribute("role","status");shortcuts.setAttribute("aria-label","Comandos disponibles");
 const actions=[["Buscar en los 42 radares","Iniciar un circuito completo","primary"],["Organizar pendientes","Ordenar las gestiones por hacer",""],["Estado del sistema","Comprobar actividad y alertas",""],["Verificar fuentes oficiales","Revisar información pública",""],["Buscar en los 18 radares","Solo los radares originales",""]];
 for(const [instruction,description,tone] of actions){const b=reportNode("button",undefined,"sjm-action "+tone);b.type="button";b.append(reportNode("strong",instruction),reportNode("span",description));b.addEventListener("click",()=>{if(session!==token)return;const input=byId("command"),form=byId("command-form");if(!input||!form)return;input.value=instruction;form.requestSubmit();});shortcuts.append(b);}
 const header=reportNode("div",undefined,"sjm-report-head");header.append(reportNode("h3","Historial de órdenes","sjm-group-title"),refresh);box.append(intro,shortcuts,header,note,list);root.append(box);
 const load=async()=>{if(session!==token)return;refresh.disabled=true;note.textContent="Consultando órdenes…";try{const r=await request("/rest/v1/rpc/sjm_radar_command_owner_v1",{p_action:"list"},token);if(!r.ok)throw Error("unavailable");const a=await r.json();if(session!==token||!box.isConnected)return;if(a?.ok!==true||!Array.isArray(a.items))throw Error("invalid");
 list.replaceChildren();note.textContent=a.items.length+" órdenes recientes. Una orden en cola no equivale a ejecución.";for(const x of a.items){const li=reportNode("li",undefined,"sjm-command-card"),state=reportNode("span",commandStatusLabel(x.status),"sjm-state "+(x.status==="completed"?"confirmed":x.status==="failed"||x.status==="blocked"?"blocked":"received"));li.append(state,reportNode("h4",x.instruction),reportNode("p","#"+x.id+(x.requested?" · "+stampDate(x.requested):"")+(x.hasEvidence?" · Evidencia registrada":""),"sjm-card-meta"));if(x.result){const details=document.createElement("details");details.className="sjm-result-details";details.append(reportNode("summary","Ver informe"),readableResult(x.result));li.append(details);}list.append(li);}
 }catch{if(session===token&&box.isConnected)note.textContent="No se pudieron consultar las órdenes.";}finally{refresh.disabled=false;}};
 refresh.addEventListener("click",load);load();
}
let freeCommandPending=null;
async function submitFreeCommand(entered,pane,st){
 const token=session,text=entered.trim();if(!token||text.length<3||text.length>1000){st.textContent="Escriba una instrucción de 3 a 1000 caracteres.";return;}
 if(modeInFlight){st.textContent="Ya se está comprobando una orden.";return;}modeInFlight=true;
 if(freeCommandPending?.text!==text)freeCommandPending={text,key:crypto.randomUUID()};
 st.textContent="Registrando instrucción…";
 try{const r=await request("/rest/v1/rpc/sjm_radar_command_owner_v1",{p_action:"submit",p_instruction:text,p_request_key:freeCommandPending.key},token);if(!r.ok)throw Error("unavailable");const a=await r.json();if(session!==token)return;if(!Number.isSafeInteger(a.id)||typeof a.status!=="string")throw Error("invalid");freeCommandPending=null;st.textContent="Orden #"+a.id+" · "+commandStatusLabel(a.status)+(a.status==="blocked"?" · No tiene un ejecutor autorizado. Se conserva para revisión.":a.status==="completed"?" · Resultado registrado.":" · No se acredita ejecución todavía.");renderCommandHistory(pane);
 }catch{if(session===token)st.textContent="No se pudo comprobar el registro. Reintente la misma instrucción para evitar duplicados.";}finally{modeInFlight=false;}
}
function renderEcosystem(root){
 const token=session;
 const make=(tag,value)=>{const el=document.createElement(tag);el.textContent=value;return el;};
 const line=(label,value)=>make("p",label+": "+String(value));
 const section=(name,description)=>{const el=document.createElement("section");el.append(make("h3",name),make("p",description));root.append(el);return el;};
 const action=(parent,label,view)=>{const b=make("button",label);b.type="button";b.addEventListener("click",()=>show(view));parent.append(b);};
 const link=(parent,label,url)=>{const p=document.createElement("p"),a=make("a",label);a.href=url;a.rel="noopener noreferrer";a.target="_blank";p.append(a);parent.append(p);};
 const top=section("IA 360 · Entrada principal","Conserve el chat, voz y herramientas existentes. Este centro complementa la aplicación y no reemplaza sus motores.");
 link(top,"Volver a IA 360","https://sjm-ia-360-privado.vercel.app/");
 const agents=section("Agentes e inteligencia","Súpercerebro: coordinación de inteligencia; Kairós: ejecución; Control: seguimiento y órdenes. La integración de cada ejecutor requiere pruebas individuales.");
 const live=make("div","Consultando estado real…");agents.append(live);
 const refresh=make("button","Actualizar estado");refresh.type="button";agents.append(refresh);
 const rad=section("Radar Mundial · 42 radares","Regiones, búsqueda, actividad y expedientes.");action(rad,"Mapa de los radares","catalog");action(rad,"Actividad e historial","archive");action(rad,"Historial consolidado","history");action(rad,"Archivo de fuentes","sources");action(rad,"Buenas noticias","news");action(rad,"Centro de Acción","action");action(rad,"Comandos","commands");
 const tools=section("Tecnologías y herramientas","Accesos a servicios existentes. Acceso disponible no significa ejecución autónoma.");
 link(tools,"Herramientas IA 360","https://sjm-ia-360-privado.vercel.app/herramientas.html");link(tools,"Motor y cerebro IA 360","https://sjm-ia-360-privado.vercel.app/cerebro.html");link(tools,"Centro de mando IA 360","https://sjm-ia-360-privado.vercel.app/mando.html");
 const infra=section("Infraestructura y memoria","Supabase: datos y memoria; GitHub: código; Render: ejecución; Vercel: interfaz; Gmail: comprobantes; Airtable: respaldo con límite gratuito. Los servicios sin enlace operativo validado no se muestran como activos.");
 const projects=section("Proyectos SJM","Human Performance 360 · Universal Translator · Performance Center · Control 360 · IA 360 · Marketing y Servicios Autónomos. Inventario de proyectos; la integración productiva de cada uno aún requiere validación.");
 const load=async()=>{
  if(!token||session!==token)return;refresh.disabled=true;live.replaceChildren(make("p","Consultando memoria central…"));
  try{const r=await request("/rest/v1/rpc/sjm_ecosystem_status_v1",{},token);if(!r.ok)throw Error("unavailable");const d=await r.json();if(session!==token||!live.isConnected)return;
  if(d?.schema!==1||d.readOnly!==true||!d.radar||!Array.isArray(d.control?.stages)||!Array.isArray(d.kairos?.queues))throw Error("invalid");
  const radar=d.radar;
  live.replaceChildren(make("h4","Control y Radar"),line("Expedientes centrales",radar.centralCases),line("Registros de origen",radar.sourceRecords),line("Acuses oficiales",radar.officialReceiptCases),line("Órdenes originales abiertas",radar.originalOrdersOpen),line("Expansiones habilitadas",radar.expansionEnabled),line("Consultas de expansión pendientes",radar.expansionOrdersOpen),line("Último rastreo",radar.lastProcessedFeed?stampDate(radar.lastProcessedFeed):"Sin confirmar"),line("Registros de coordinación",d.control.liveHandoffs),make("h4","Kairós · colas de ejecución"));
  for(const q of d.kairos.queues)live.append(line(q.queue_name+" · "+q.queue_state,q.item_count));
  live.append(make("h4","Módulos de Control"));for(const x of d.control.stages)live.append(line(x.name,x.approved?"Integración aprobada":showState(x.state)+" · pendiente validación"));
  live.append(make("p","Súpercerebro y demás motores: conexión de memoria disponible; ejecución autónoma conjunta aún no comprobada."));
  }catch{if(session===token&&live.isConnected)live.replaceChildren(make("p","No fue posible leer el estado privado. No se muestran cifras inventadas."));}
  finally{refresh.disabled=false;}
 };refresh.addEventListener("click",load);load();
}
function renderConsolidatedHistory(root){
 const token=session, el=(tag,v)=>{const n=document.createElement(tag);n.textContent=v;return n;}, button=v=>{const n=el("button",v);n.type="button";return n;};
 const search=document.createElement("input");search.type="search";search.placeholder="Buscar entidad, oportunidad o estado";search.setAttribute("aria-label","Buscar historial");
 const status=document.createElement("select"),region=document.createElement("select"), pageSelect=document.createElement("select");
 status.setAttribute("aria-label","Estado histórico");region.setAttribute("aria-label","Región");pageSelect.setAttribute("aria-label","Ir a página");
 const option=(s,v,t)=>{const n=el("option",t);n.value=v;s.append(n);};
 const names={acuse_oficial_referenciado:"Acuse oficial referenciado",envio_declarado_por_verificar:"Envío declarado · verificar acuse",aprobado_registrado:"Aprobado registrado",historico_archivado:"Archivado o descartado",consulta_enviada:"Consulta enviada",respuesta_o_seguimiento:"Respuesta o seguimiento",pendiente_o_investigacion:"Pendiente o investigación"};
 const refresh=button("Actualizar inventario"),prev=button("Anterior"),next=button("Siguiente"),info=el("p",""),totals=el("p",""),list=el("ul","");
 info.setAttribute("role","status");root.append(totals,search,status,region,refresh,info,pageSelect,prev,next,list);
 let snapshot=latestReport?.cardHistory??null,page=0,busy=false;const size=50;
 const prepare=()=>{const oldStatus=status.value,oldRegion=region.value;status.replaceChildren();region.replaceChildren();option(status,"","Todos los estados");option(region,"all","Todas las regiones");const rows=snapshot?.items??[];for(const [key,label] of Object.entries(names))option(status,key,label+" ("+rows.filter(x=>x.history_status===key).length+")");for(let i=1;i<=6;i++)option(region,String(i),regionLabel[i]+" ("+rows.filter(x=>x.region===i).length+")");option(region,"unknown","Región por determinar ("+rows.filter(x=>x.region===null).length+")");status.value=oldStatus;region.value=oldRegion||"all";if(!region.value)region.value="all";};
 const draw=()=>{if(!snapshot){totals.textContent="Inventario completo no disponible; pulse Actualizar inventario.";prev.disabled=next.disabled=true;return;}const rows=snapshot.items;const q=norm(search.value),st=status.value,rg=region.value;const filtered=rows.filter(x=>(!st||x.history_status===st)&&(rg==="all"||rg==="unknown"&&x.region===null||String(x.region)===rg)&&(!q||norm([x.entity,x.title,x.status,x.offer??"",x.history_status].join(" ")).includes(q)));
 const count=Math.ceil(filtered.length/size);page=Math.max(0,Math.min(page,count-1));const current=filtered.slice(page*size,(page+1)*size);totals.textContent=(latestReport.historyStale?"Última lectura completa disponible · ":"")+snapshot.total+" registros históricos · "+rows.reduce((a,x)=>a+(Number(x.references)||0),0)+" referencias conservadas · "+rows.filter(x=>x.archived===true).length+" archivados. No equivale a candidaturas únicas certificadas.";info.textContent=filtered.length+" coincidencias · "+(current.length?(page*size+1)+"–"+(page*size+current.length):"Sin resultados")+" · Página "+(count?page+1:0)+"/"+count;
 pageSelect.replaceChildren();for(let p=0;p<count;p++)option(pageSelect,String(p),"Página "+(p+1));pageSelect.value=String(page);pageSelect.disabled=count===0;prev.disabled=page===0;next.disabled=page+1>=count;list.replaceChildren();
 for(const x of current){const li=el("li","");li.append(el("strong",x.entity+" · "+x.title),makeOffer(x),el("p",names[x.history_status]||x.history_status),el("p","Estado registrado: "+showState(x.status)),el("p","Región: "+(regionLabel[x.region]||"Por determinar")),el("p","Referencias: "+x.references+" · "+(x.linked?"Identidad vinculada":"Identidad pendiente de conciliación")),el("p","Último cambio: "+(x.updated?stampDate(x.updated):"Sin fecha")));list.append(li);}
 };
 const load=async()=>{if(busy||!token||session!==token)return;busy=true;refresh.disabled=true;info.textContent="Consultando inventario completo…";try{const a=await loadCompleteHistory(token);if(session!==token||!info.isConnected)return;snapshot=a;latestReport.cardHistory=a;latestReport.historyStale=false;buildRadarTree(latestReport);prepare();draw();}catch{if(session===token&&info.isConnected){latestReport.historyStale=!!snapshot;info.textContent=snapshot?"Actualización fallida. Se conserva la última lectura completa de esta sesión.":"No se pudo cargar el inventario completo; reintente.";}}finally{busy=false;refresh.disabled=false;}};
 const reset=()=>{page=0;draw();};search.addEventListener("input",reset);status.addEventListener("change",reset);region.addEventListener("change",reset);pageSelect.addEventListener("change",()=>{page=Number(pageSelect.value);draw();});prev.addEventListener("click",()=>{page--;draw();});next.addEventListener("click",()=>{page++;draw();});refresh.addEventListener("click",load);prepare();draw();if(!snapshot)load();
}
function renderSourceArchive(root){
 const token=session;
 const button=(label)=>{const b=document.createElement("button");b.type="button";b.textContent=label;return b;};
 const line=(label,value)=>{const p=document.createElement("p"),b=document.createElement("b");b.textContent=label+": ";p.append(b,document.createTextNode(String(value)));return p;};
 const search=document.createElement("input");search.type="search";search.placeholder="Buscar entidad o expediente";search.setAttribute("aria-label","Buscar en archivos de origen");
 const source=document.createElement("select");source.setAttribute("aria-label","Filtrar fuente");
 const all=document.createElement("option");all.value="";all.textContent="Todas las fuentes";source.append(all);
 const go=button("Buscar"),prev=button("Anterior"),next=button("Siguiente"),status=document.createElement("p"),list=document.createElement("ul");status.setAttribute("role","status");
 root.append(search,source,go,status,list,prev,next);prev.disabled=true;next.disabled=true;
 let offset=0,busy=false,query="",filter="";
 const load=async()=>{
  if(busy||!token||session!==token)return;busy=true;go.disabled=true;prev.disabled=true;next.disabled=true;status.textContent="Consultando archivo privado…";list.replaceChildren();
  try{
   const r=await request("/rest/v1/rpc/sjm_radar_source_archive_v1",{p_search:query,p_source:filter,p_offset:offset},token);
   if(!r.ok)throw Error("archive_unavailable");const a=await r.json();
   if(session!==token||!status.isConnected)return;
   if(a?.ok!==true||!Number.isSafeInteger(a.total)||!Number.isSafeInteger(a.matched)||a.offset!==offset||a.pageSize!==30||!Array.isArray(a.items)||a.items.length>30||!Array.isArray(a.sources))throw Error("invalid_archive");
   source.replaceChildren(all);for(const x of a.sources){const o=document.createElement("option");o.value=x.source;o.textContent=x.source+" ("+x.count+")";source.append(o);}source.value=filter;
   status.textContent=a.total+" registros de origen · "+a.matched+" coincidencias · "+(a.items.length?(offset+1)+"–"+(offset+a.items.length):"Sin coincidencias");
   for(const x of a.items){const li=document.createElement("li"),b=document.createElement("strong");b.textContent=x.entity+" · "+x.title;li.append(b,makeOffer(x),line("Fuente",x.source),line("Estado",showState(x.status)),line("Región",regionLabel[x.region]||"Sin clasificar"),line("Verificación",x.verification),line("Última modificación",x.updated?stampDate(x.updated):"Sin fecha"));list.append(li);}
   prev.disabled=offset===0;next.disabled=offset+a.items.length>=a.matched;
  }catch{if(session===token&&status.isConnected)status.textContent="No se pudo comprobar el archivo. No significa que esté vacío. Pulse Buscar para reintentar.";}
  finally{busy=false;go.disabled=false;}
 };
 const reset=()=>{if(busy)return;query=search.value.trim();filter=source.value;offset=0;load();};
 go.addEventListener("click",reset);search.addEventListener("keydown",e=>{if(e.key==="Enter")reset();});source.addEventListener("change",reset);
 prev.addEventListener("click",()=>{if(!busy){offset=Math.max(0,offset-30);load();}});next.addEventListener("click",()=>{if(!busy){offset+=30;load();}});load();
}
function renderFullArchive(root){
 const a=latestReport?.archive_full, t=latestReport?.activity_live, token=session;
 const line=(label,value)=>{const p=document.createElement("p"),b=document.createElement("b");b.textContent=label+": ";p.append(b,document.createTextNode(String(value)));return p;};
 const btn=(label)=>{const b=document.createElement("button");b.type="button";b.textContent=label;return b;};
 const refresh=btn("Actualizar datos");root.append(refresh);
 refresh.addEventListener("click",async()=>{
  if(!token||session!==token)return;refresh.disabled=true;
  try{const next=await data(token);if(session!==token||!refresh.isConnected)return;latestReport=next;buildRadarTree(next);show("archive");}
  catch{if(session===token&&refresh.isConnected){root.replaceChildren(line("Estado","No se pudo actualizar. No se muestran datos como si fueran nuevos."));const retry=btn("Reintentar");root.append(retry);retry.addEventListener("click",()=>show("archive"));}}
 });
 if(!a||!Array.isArray(a.items)||!Number.isSafeInteger(a.total)||a.total!==a.items.length||!t){root.append(line("Estado","Historial central no disponible para esta sesión. No implica que no existan expedientes."));return;}
 const title=document.createElement("h3");title.textContent="Actividad real";root.append(title);
 for(const [label,value] of [["Órdenes originales pendientes",t.legacy_pending],["Órdenes de expansión pendientes",t.expansion_pending],["Orden piloto pendiente",t.pilot_pending],["Expansiones habilitadas",t.expansion_slots],["Comprobaciones de expansión finalizadas (no candidaturas)",t.expansion_finished]])root.append(line(label,Number.isSafeInteger(value)?value:"No confirmado"));
 root.append(line("Último rastreo registrado",t.last_feed?stampDate(t.last_feed):"No confirmado"),line("Lectura",t.at?stampDate(t.at):"No confirmada"));
 const h=document.createElement("h3");h.textContent="Historial central";root.append(h,line("Expedientes",a.total),line("Con acuse oficial registrado",a.receipts));
 const label=document.createElement("label");label.textContent="Buscar por entidad, oportunidad, estado o categoría";
 const field=document.createElement("input");field.type="search";field.placeholder="Buscar en todo el historial";label.append(field);root.append(label);
 const select=document.createElement("select");select.setAttribute("aria-label","Filtrar estado");const all=document.createElement("option");all.value="";all.textContent="Todos los estados";select.append(all);
 for(const v of [...new Set(a.items.map(x=>x.status).filter(x=>typeof x==="string"))].sort()){const o=document.createElement("option");o.value=v;o.textContent=showState(v);select.append(o);}root.append(select);
 const count=document.createElement("p"), list=document.createElement("ul"),prev=btn("Anterior"),next=btn("Siguiente");count.setAttribute("aria-live","polite");root.append(count,list,prev,next);
 let page=0;const size=20;
 const draw=()=>{const q=norm(field.value);const filtered=a.items.filter(x=>(!select.value||x.status===select.value)&&(!q||norm([x.entity,x.title,x.status,x.stage,x.lane,x.category].join(" ")).includes(q)));
 page=Math.max(0,Math.min(page,Math.ceil(filtered.length/size)-1));list.replaceChildren();
 for(const x of filtered.slice(page*size,(page+1)*size)){const li=document.createElement("li"),strong=document.createElement("strong");strong.textContent=x.entity+" · "+x.title;li.append(strong,makeOffer(x),line("Estado",showState(x.status)),line("Categoría",x.category+" · "+x.lane),line("Acuse oficial",x.receipt===true?"Registrado":"No consta"),line("Último cambio",x.updated?stampDate(x.updated):"Sin fecha"));list.append(li);}
 count.textContent=filtered.length?((page*size+1)+"–"+Math.min(filtered.length,(page+1)*size)+" de "+filtered.length):"Sin coincidencias";prev.disabled=page===0;next.disabled=(page+1)*size>=filtered.length;
 };
 field.addEventListener("input",()=>{page=0;draw();});select.addEventListener("change",()=>{page=0;draw();});prev.addEventListener("click",()=>{page--;draw();});next.addEventListener("click",()=>{page++;draw();});draw();
}
const drawer=byId("app"), drawerOpen=byId("drawer-open"), drawerClose=byId("drawer-close"), shade=byId("drawer-shade");
const setDrawer=(open,focus=false)=>{drawer.classList.toggle("drawer-open",open);drawerOpen.setAttribute("aria-expanded",String(open));shade.hidden=!open;if(focus)(open?drawerClose:drawerOpen).focus();};
drawerOpen.addEventListener("click",()=>setDrawer(!drawer.classList.contains("drawer-open"),true));
drawerClose.addEventListener("click",()=>setDrawer(false,true));
shade.addEventListener("click",()=>setDrawer(false,true));
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&drawer.classList.contains("drawer-open"))setDrawer(false,true);});
const archiveButton=document.createElement("button");
archiveButton.type="button";archiveButton.dataset.view="archive";archiveButton.textContent="Actividad e historial";
document.querySelector("#app nav").prepend(archiveButton);
const sourceArchiveButton=document.createElement("button");sourceArchiveButton.type="button";sourceArchiveButton.dataset.view="sources";sourceArchiveButton.textContent="Archivo de fuentes";document.querySelector("#app nav").prepend(sourceArchiveButton);
const ecosystemButton=document.createElement("button");ecosystemButton.type="button";ecosystemButton.dataset.view="ecosystem";ecosystemButton.textContent="Centro IA 360";document.querySelector("#app nav").prepend(ecosystemButton);
const historyButton=document.createElement("button");historyButton.type="button";historyButton.dataset.view="history";historyButton.textContent="Historial consolidado";document.querySelector("#app nav").prepend(historyButton);
const cardsButton=document.createElement("button");cardsButton.type="button";cardsButton.dataset.view="cards";cardsButton.textContent="Todas las fichas";document.querySelector("#app nav").prepend(cardsButton);
document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>{const wasOpen=drawer.classList.contains("drawer-open");setDrawer(false,wasOpen);show(b.dataset.view);byId("section").scrollIntoView({block:"nearest"});}));
let dictation=null;
const dictButton=byId("dictate"), note=byId("dictation-feedback");
const voiceNote=msg=>{note.textContent=msg;note.hidden=!msg;};
const stopDictation=()=>{const active=dictation;dictation=null;dictButton.setAttribute("aria-pressed","false");if(active)try{active.abort();}catch{}};
dictButton.addEventListener("click",()=>{
  if(!session)return;
  if(dictation){stopDictation();voiceNote("");return;}
  const field=byId("command");
  const Speech=globalThis.SpeechRecognition??globalThis.webkitSpeechRecognition;
  const fallback="Use el micrófono del teclado de su celular para dictar.";
  if(!Speech){field.focus();voiceNote("Este navegador no ofrece dictado directo. "+fallback);return;}
  try{
    const active=new Speech();let gotText=false;dictation=active;
    active.lang="es-CO";active.continuous=false;active.interimResults=false;
    active.onresult=e=>{if(dictation!==active||!session)return;const said=Array.from(e.results).slice(e.resultIndex??0).filter(r=>r.isFinal).map(r=>r[0]?.transcript??"").join(" ").trim();if(!said)return;gotText=true;const pos=field.selectionStart??field.value.length,end=field.selectionEnd??pos;const before=field.value.slice(0,pos),after=field.value.slice(end);field.value=(before+(before&&!/\s$/.test(before)?" ":"")+said+(after&&!/^\s/.test(after)?" ":"")+after).slice(0,field.maxLength);field.dispatchEvent(new Event("input",{bubbles:true}));voiceNote("Texto listo para revisar. No se envió.");};
    active.onerror=()=>{if(dictation!==active)return;stopDictation();voiceNote("No pude usar el micrófono del navegador. "+fallback);};
    active.onend=()=>{if(dictation!==active)return;dictation=null;dictButton.setAttribute("aria-pressed","false");if(!gotText)voiceNote("No se captó texto. Puede volver a intentar o usar el teclado.");};
    active.start();dictButton.setAttribute("aria-pressed","true");voiceNote("Escuchando… toque el micrófono de nuevo para parar.");
  }catch{stopDictation();field.focus();voiceNote("No pude iniciar el dictado. "+fallback);}
});
globalThis.addEventListener?.("pagehide",stopDictation);
const clearModePreview=()=>{pendingMode?.remove();pendingMode=null;};
byId("command").addEventListener("input",()=>{clearModePreview();byId("report").replaceChildren();byId("command-status").textContent="";});
byId("logout").addEventListener("click",()=>{stopDictation();voiceNote("");setDrawer(false);clearModePreview();stopSearchWatch();session=null;latestReport=null;radarTree.open=false;radarTree.replaceChildren(treeTitle,legend);byId("overview").replaceChildren();byId("app").hidden=true;byId("report").replaceChildren();byId("command-status").textContent="";byId("login-status").textContent="Sesión cerrada.";byId("login").hidden=false;});
byId("command-form").addEventListener("submit",async e=>{e.preventDefault();if(!session)return;stopDictation();voiceNote("");if(document.querySelector('[data-view="commands"]').getAttribute("aria-current")!=="true")show("commands");const pane=byId("report"),st=byId("command-status");clearModePreview();pane.replaceChildren();const entered=byId("command").value;
if(/^buscar en (?:los )?42 radares$/.test(norm(entered))){
 if(modeInFlight){st.textContent="Ya hay una orden en comprobación.";return;}
 const token=session,key=crypto.randomUUID(),confirm=document.createElement("button");
 confirm.type="button";confirm.textContent="Confirmar búsqueda en los 42 radares";pendingMode=confirm;
 st.textContent="18 originales, un piloto y 23 de expansión. Esta orden encola consultas, no envía candidaturas.";pane.replaceChildren(confirm);
 confirm.addEventListener("click",async()=>{if(pendingMode!==confirm||session!==token||modeInFlight)return;pendingMode=null;modeInFlight=true;confirm.disabled=true;st.textContent="Registrando el circuito de 42 radares…";
 try{const r=await request("/rest/v1/rpc/sjm_radar42_search_all_v1",{p_request:key},token);if(!r.ok)throw Error("batch_unavailable");const a=await r.json();if(session!==token||!confirm.isConnected)return;
 if(a?.ok!==true||a.totalCovered!==42||a.originalPending!==18||!Number.isSafeInteger(a.pilot?.id)||!Array.isArray(a.expansion)||a.expansion.length!==23||a.submissions!==0)throw Error("invalid_batch_receipt");
 st.textContent="42 radares cubiertos por la orden: 18 originales en cola, piloto #"+a.pilot.id+" y 23 consultas de expansión. No se confirma ejecución ni envíos todavía.";
 const li=document.createElement("li");li.textContent="Órdenes de expansión: "+a.expansion.map(x=>x.slot+" #"+x.id+" ("+x.state+")").join(" · ");pane.append(li);
 }catch{if(session===token&&confirm.isConnected)st.textContent="No pude comprobar la orden conjunta. Revise los estados antes de emitir una nueva.";}finally{modeInFlight=false;confirm.remove();}});
 return;
}
if(/^(?:ver )?estado de busqueda$/.test(norm(entered))){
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
}const draft=previewRadarMode(entered,Boolean(session));if(draft){if(modeInFlight){st.textContent="Ya hay una orden en comprobación. No se envió otra.";return;}const token=session, isSearch=draft.params.t==="buscar", label=isSearch?"Buscar en":draft.params.t==="pausar"?"Pausar":"Reanudar";const confirm=document.createElement("button");confirm.type="button";confirm.textContent="Confirmar: "+label.toLowerCase()+" los 18 radares";st.textContent=isSearch?"Buscar en los 18 radares. Solo deja la orden en cola para los ciclos existentes; no envía postulaciones ni mensajes a chats. Aún no se puso en cola.":label+" los 18 radares. Cambia el modo de trabajo de Radar Mundial; no toca horarios, proyectos ni chats separados. Aún no se ejecutó la orden.";pendingMode=confirm;pane.replaceChildren(confirm);confirm.addEventListener("click",async()=>{if(pendingMode!==confirm||session!==token)return;pendingMode=null;modeInFlight=true;confirm.disabled=true;st.textContent="Comprobando la orden…";try{const r=await request("/rest/v1/rpc/"+draft.rpc,draft.params,token);if(!r.ok)throw new Error("command_denied");const result=await r.json();if(session!==token||!confirm.isConnected)return;if(isSearch){st.textContent=searchQueueReceipt(result);startSearchWatch(result,token);return;}if(result?.pausa!==(draft.params.t==="pausar"))throw new Error("unverified_state");st.textContent=result.pausa?"Radar Mundial está en pausa.":"Radar Mundial está activo.";}catch{if(session===token&&confirm.isConnected)st.textContent="No pude comprobar el estado de la orden. Consulte el estado antes de intentarlo de nuevo.";}finally{modeInFlight=false;confirm.remove();}});return;}if(session&&/^(?:ver |mostrar )?(?:mapa de |catalogo de |reparto de )?(?:los )?42 radares$/.test(norm(byId("command").value))){const tok=session;st.textContent="Verificando acceso al catálogo de 42…";try{const p=await data(tok);if(session!==tok)return;renderRadar42(p,pane);st.textContent="42 puestos: 18 originales, 1 piloto y 23 de expansión. Consulte su actividad; no se ejecutó ninguna orden.";}catch{if(session===tok)st.textContent="No pude verificar su acceso. No se ejecutó ninguna orden.";}return;}if(!session||!command.test(norm(byId("command").value))){await submitFreeCommand(entered,pane,st);return;}const b=e.currentTarget.querySelector("button"),token=session;b.disabled=true;st.textContent="Consultando la nube…";try{const p=await data(token);if(session!==token)return;latestReport=p;buildRadarTree(p);const row=text=>{const li=document.createElement("li");li.textContent=text;return li;};const lines=p.radars.map(r=>row("Radar "+String(r.radar_id).padStart(2,"0")+": "+(r.last_source_evidence_at?"evidencia de fuente registrada":"sin evidencia de fuente")+(r.regional_records===null?" · sin fuente regional de expedientes":" · "+r.regional_records+" registros regionales")));lines.push(...p.projects.map(x=>{if(x.status==="not_connected")return row(x.name+": informe no conectado");const labels={verificado:"verificado",reportado:"reportado en el proyecto",bloqueado:"bloqueado"};const li=row(x.name+" ["+labels[x.status]+"]: "+x.summary);if(x.sourceAt)li.append(document.createTextNode(" · "+new Date(x.sourceAt).toLocaleDateString("es-CO",{timeZone:"America/Bogota"})));if(typeof x.sourceUrl==="string"&&/^https:\/\/(?:chatgpt\.com\/c\/[0-9a-f-]+|github\.com\/andersonmartinezquiroga-ux\/SM-Personal-Trainer\/actions\/runs\/\d+)$/.test(x.sourceUrl)){const link=document.createElement("a");link.href=x.sourceUrl;link.target="_blank";link.rel="noopener noreferrer";link.textContent="Ver fuente";li.append(document.createTextNode(" · "),link);}return li;}));pane.replaceChildren(...lines);const n=p.projects.filter(x=>x.status!=="not_connected").length;st.textContent="18 radares · "+n+" de 5 proyectos con último informe · 0 envíos."; }catch{if(session===token)st.textContent="No pude verificar un informe de la nube. No se enviaron órdenes.";}finally{b.disabled=false;}});
