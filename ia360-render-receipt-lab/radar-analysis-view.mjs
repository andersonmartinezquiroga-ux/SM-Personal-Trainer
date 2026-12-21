import {radarAnalysisCard} from "./radar-analysis-card.mjs";

const statuses = Object.freeze({
  ready:"Ver análisis de Kairós y Súpercerebro", loading:"Analizando la copia…",
  unauthenticated:"Esta vista no tiene acceso al análisis privado.",
  unavailable:"No se pudo verificar el análisis de esta copia. El resumen sigue disponible."
});

export function mountRadarAnalysis(container, {fetcher = globalThis.fetch, subtle = globalThis.crypto?.subtle} = {}) {
  const doc=container.ownerDocument, button=doc.createElement("button"), message=doc.createElement("p");
  button.type="button";button.textContent=statuses.ready;button.className="radar-primary";
  message.setAttribute("role","status");container.append(button,message);
  let state=null, request=null, epoch=0;
  function select(snapshot) {
    epoch++;request?.abort();request=null;
    state=typeof snapshot==="string"&&/^[a-f0-9]{64}$/.test(snapshot)?snapshot:null;
    button.disabled=!state; message.textContent="";
  }
  async function run() {
    if(!state||request)return;
    const generation=epoch, snapshot=state, controller=new AbortController();
    request=controller;button.disabled=true;message.textContent=statuses.loading;
    const timer=setTimeout(()=>controller.abort(),16000);
    try {
      const res=await fetcher("/api/radar-analysis",{method:"GET",cache:"no-store",
        credentials:"same-origin",redirect:"error",headers:{Accept:"application/json"},signal:controller.signal});
      if(generation!==epoch)return;
      if(res.status===401||res.status===403){message.textContent=statuses.unauthenticated;return;}
      if(!res.ok||!res.headers.get("content-type")?.includes("application/json"))throw Error("BAD_RESPONSE");
      const raw=await res.text();if(raw.length>20000)throw Error("RESPONSE_TOO_LARGE");
      const card=await radarAnalysisCard(JSON.parse(raw),snapshot,subtle);
      if(generation!==epoch||controller.signal.aborted)return;
      const fmt=new Intl.NumberFormat("es-CO");
      message.textContent=card.label+": "+fmt.format(card.opportunities)+" oportunidades y "+
        fmt.format(card.historical)+" expedientes históricos. "+card.limitation+" Referencia: "+card.analysisId.slice(0,12)+".";
    } catch {
      if(generation===epoch)message.textContent=statuses.unavailable;
    } finally {
      clearTimeout(timer);
      if(generation===epoch){request=null;button.disabled=!state;}
    }
  }
  button.addEventListener("click",run);select(null);
  return Object.freeze({setSnapshot:select,dispose(){select(null);button.remove();message.remove();}});
}