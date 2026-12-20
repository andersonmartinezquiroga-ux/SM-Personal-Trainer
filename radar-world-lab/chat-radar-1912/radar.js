function openPrivateRadar(){
 const dialog=document.getElementById('privateRadar');
 if(dialog.open)return;
 const output=dialog.querySelector('output');
 const refresh=dialog.querySelector('#reloadRadar');
 let request;
 function clear(){
   request?.abort();
   request=null;
   output.textContent='';
   refresh.disabled=false;
 }
 async function read(){
   if(request)return;
   const current=request=new AbortController();
   const timer=setTimeout(()=>current.abort(),15000);
   refresh.disabled=true;
   output.textContent='Consultando la copia privada…';
   try{
     const response=await fetch('/api/radar-aggregate',{
       credentials:'same-origin',cache:'no-store',redirect:'error',signal:current.signal
     });
     if(current!==request||!dialog.open)return;
     if([401,403].includes(response.status)){
       output.textContent='Esta vista no tiene acceso. Revisa tu sesión y la autorización de la vista privada.';
       return;
     }
     if(!response.ok)throw Error();
     const data=await response.json();
     if(current!==request||!dialog.open)return;
     const s=data.summary, date=new Date(data.captured_at);
     const count=n=>Number.isSafeInteger(n)&&n>=0;
     const rows=s?.opportunity_statuses;
     if(data.state!=='complete'||s?.scope!=='aggregate_only'||s.schema!==1||
        s.source!=='Airtable'||s.individual_receipts_verified!==false||s.dispatchAuthorized!==false||
        typeof data.captured_at!=='string'||!Number.isFinite(date.getTime())||
        !count(s.opportunities_total)||!count(s.historical_records)||!Array.isArray(rows)||
        rows.length>10||rows.some(r=>!count(r.count)||typeof r.status!=='string'||!r.status.trim())||
        new Set(rows.map(r=>r.status)).size!==rows.length||
        rows.reduce((n,r)=>n+r.count,0)!==s.opportunities_total)throw Error();
     output.textContent=[
       'Copia del '+date.toLocaleString('es-CO',{timeZone:'America/Bogota'})+' (Colombia)',
       'Oportunidades: '+s.opportunities_total,
       'Expedientes históricos: '+s.historical_records,'',
       ...rows.map(r=>r.status+': '+r.count)
     ].join('\n');
   }catch{
     if(current===request)output.textContent='No se pudo verificar el resumen. Vuelve a consultar.';
   }finally{
     clearTimeout(timer);
     if(current===request){request=null;refresh.disabled=false;}
   }
 }
 function dismiss(){clear();dialog.close();}
 dialog.querySelector('#closeRadar').onclick=dismiss;
 dialog.oncancel=clear;
 refresh.onclick=read;
 function hide(){if(document.hidden)dismiss();}
 document.addEventListener('visibilitychange',hide);
 window.addEventListener('pagehide',dismiss);
 dialog.addEventListener('close',()=>{
   clear();
   document.removeEventListener('visibilitychange',hide);
   window.removeEventListener('pagehide',dismiss);
 },{once:true});
 dialog.showModal();
 void read();
}
document.getElementById('openRadar').onclick=openPrivateRadar;
