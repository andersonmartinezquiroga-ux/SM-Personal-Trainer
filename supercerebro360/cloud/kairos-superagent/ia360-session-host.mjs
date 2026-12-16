// Private lab host, mounted behind an existing owner session. No public listener.
import {createPrivateKairosIngress,KAIROS_LAB_PATH} from './ia360-private-ingress.mjs';

export function createIA360Host({origin,resolveSession,verifyOwnerSession,port,iaToken,labDir,kairosKey}) {
 if (!Number.isInteger(port)||port<1||port>65535||typeof iaToken!=='string'||!/^[!-~]{32,}$/.test(iaToken)
     ||typeof resolveSession!=='function') throw Error('invalid private host configuration');
 const kairos=createPrivateKairosIngress({verifyOwnerSession,allowedOrigin:origin,labDir,kairosKey});
 return async function handle(req,res) {
  res.setHeader('Cache-Control','private, no-store');
  res.setHeader('Content-Type','application/json; charset=utf-8');
  res.setHeader('X-Content-Type-Options','nosniff');
  const stop=status=>{res.statusCode=status;res.end('{"error":"unavailable"}')};
  try {
   const radar=req.url==='/v1/radar/snapshot'&&req.method==='GET';
   const chat=req.url==='/v1/chat'&&req.method==='POST';
   const diagnostic=req.url===KAIROS_LAB_PATH&&req.method==='POST';
   if(!radar&&!chat&&!diagnostic)return stop(404);
   if(req.headers.authorization||req.headers['transfer-encoding']||
      (req.headers['sec-fetch-site']&&req.headers['sec-fetch-site']!=='same-origin')||
      ((!radar||req.headers.origin)&&req.headers.origin!==origin))return stop(403);
   const size=Number(req.headers['content-length']||0);
   if(!Number.isSafeInteger(size)||size<0||size>(radar?0:diagnostic?512:8192))return stop(413);
   if(!radar&&!/^application\/json(?:;\s*charset=utf-8)?$/i.test(req.headers['content-type']||''))return stop(415);
   const scope=radar?'radar.read':chat?'ia360.chat':'kairos.lab.diagnostic';
   const auth=await resolveSession(req.headers.cookie||'',scope);
   if(typeof auth!=='string'||!/^Bearer \S{1,4089}$/.test(auth))return stop(401);
   if(diagnostic){
    req.headers.authorization=auth;
    try{return await kairos(req,res)}finally{delete req.headers.authorization}
   }
   const principal=await verifyOwnerSession(auth);
   if(principal?.owner!==true||principal.authenticated!==true||principal.scope!==scope)return stop(403);
   const chunks=[];let n=0;
   if(chat)for await(const chunk of req){n+=chunk.length;if(n>size)return stop(413);chunks.push(chunk)}
   if(n!==size)return stop(400);
   const upstream=await fetch('http://127.0.0.1:'+port+req.url,{
    method:req.method,redirect:'error',signal:AbortSignal.timeout(radar?12000:155000),
    headers:{authorization:'Bearer '+iaToken,'content-type':'application/json'},
    body:chat?Buffer.concat(chunks):undefined});
   if(upstream.status!==200)return stop(503);
   const data=await upstream.json();
   if(radar){
    const r=data.result, s=r?.snapshot;
    if(!/^[a-f0-9]{32}$/.test(data.receipt_id)||!(/^[a-f0-9]{32}$/.test(r?.id))||
       r.id===data.receipt_id||r.receipt_id!==data.receipt_id||!s?.jobs)return stop(503);
    return res.end(JSON.stringify({receipt_id:data.receipt_id,result:{id:r.id,receipt_id:r.receipt_id,snapshot:s}}));
   }
   if(data.status!=='ok'||data.external_allowed!==false||typeof data.text!=='string'||!data.text.trim()||
      !/^[a-f0-9]{32}$/.test(data.task_id))return stop(503);
   res.end(JSON.stringify({status:'ok',text:data.text,task_id:data.task_id,verified_facts:data.verified_facts===true}));
  } catch {if(!res.headersSent)stop(503);else res.destroy()}
 };
}
