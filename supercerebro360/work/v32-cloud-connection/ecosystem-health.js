'use strict';
// Existing IA 360 preview, read-only actual transport checks. No order or provider dispatch.
const targets = [
 {id:'kairos',label:'Kairós',url:'https://sjm-kairos-lab-alterno.onrender.com/health',
  valid:x=>x?.ok===true&&typeof x.state==='string', evidence:x=>x.state==='standby'?'Servidor disponible; Kairós espera una orden.':'Servidor disponible; estado de ejecución no verificado.'},
 {id:'pilot',label:'Ejecutor de pruebas Render',url:'https://ia360-render-receipt-lab-kyv3.onrender.com/healthz',
  valid:x=>x?.status==='ready',evidence:()=> 'Servicio listo; consulte el comprobante en su vista privada.'},
 {id:'executor',label:'Ejecutor Control',url:'https://sjm-playwright-executor.onrender.com/healthz',
  valid:x=>x?.ok===true||x?.status==='ok'||x?.status==='ready',evidence:()=> 'Servicio disponible; no certifica una tarea ejecutada.'}
];
const row=(id,label,state,evidence)=>({id,label,state,evidence});
async function probe(target,fetcher){
 try{
  const r=await fetcher(target.url,{method:'GET',redirect:'error',cache:'no-store',signal:AbortSignal.timeout(4800)});
  if(!r.ok||!String(r.headers.get('content-type')||'').includes('application/json'))throw Error('unavailable');
  const body=await r.json();
  if(!target.valid(body))throw Error('unexpected health response');
  return row(target.id,target.label,'responding',target.evidence(body));
 }catch{return row(target.id,target.label,'unavailable','Sin respuesta válida en esta consulta. El servicio gratuito puede estar arrancando.');}
}
async function build(fetcher=fetch,clock=Date.now){
 const live=await Promise.all(targets.map(t=>probe(t,fetcher)));
 const checks=[
 row('vercel','Aplicación Vercel','responding','La función de estado respondió.'),
 row('brain','Motor de IA','not_verified','El motor local del dispositivo y un motor de nube requieren comprobaciones distintas.'),
 row('supabase','Supabase','authorization_required','La lectura de datos exige acceso autorizado a la base.'),
 row('connector','Conector privado','authorization_required','La sesión del propietario debe validarse en servidor.'),
 ...live,
 row('superbrain','Súpercerebro','not_verified','Falta comprobar una ejecución real desde la aplicación.'),
 row('control','Control 360','not_verified','Falta comprobar una orden completa.'),
 row('radar','Radar Mundial','not_verified','La actividad actual exige una lectura autenticada.'),
 row('aux','Auxiliares','not_verified','La actividad actual exige una lectura autenticada.')];
 return {ok:true,kind:'diagnostic_only',checked_at:new Date(clock()).toISOString(),integrated:false,checks};
}
async function handler(req,res){
 res.setHeader('Content-Type','application/json; charset=utf-8');
 res.setHeader('Cache-Control','private, no-store');
 res.setHeader('X-Content-Type-Options','nosniff');
 if(req.method!=='GET'){res.statusCode=405;return res.end(JSON.stringify({ok:false,error:'method'}))}
 res.statusCode=200;res.end(JSON.stringify(await build()));
}
module.exports=handler;
module.exports.build=build;
