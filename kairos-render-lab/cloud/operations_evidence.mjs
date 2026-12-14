// Fixed public evidence only: never forward Supabase tokens to GitHub.
const repo='andersonmartinezquiroga-ux/SM-Personal-Trainer';
const checks=Object.freeze([
  ['Qwen 4B y su comprobante',49213808515,151399452976,'Inference and receipt once in the cloud'],
  ['Motor y memoria cifrada',49200495652,151356691529,'Run real inference, encrypted recall and document execution'],
  ['Interfaz y recuperación',49182847865,151299599309,'Run only the new reload acceptance'],
]);
async function boundedJson(response){
 const reader=response.body?.getReader();
 if(!reader)throw Error('sin respuesta');
 const decoder=new TextDecoder('utf-8',{fatal:true});
 let count=0,data='';
 try{
   for(;;){const {value,done}=await reader.read();if(done)break;
     count+=value.byteLength;if(count>131072){await reader.cancel();throw Error('respuesta demasiado larga');}
     data+=decoder.decode(value,{stream:true});
   }
   return JSON.parse(data+decoder.decode());
 }finally{reader.releaseLock();}
}
export async function inspectOperations({request=fetch}={}){
 const evidence=await Promise.all(checks.map(async ([label,run,id,step])=>{
    const endpoint='https://api.github.com/repos/'+repo+'/actions/jobs/'+id;
    const link='https://github.com/'+repo+'/actions/runs/'+run+'/job/'+id;
    try{
      const http=await request(endpoint,{method:'GET',credentials:'omit',redirect:'error',cache:'no-store',
        headers:{Accept:'application/vnd.github+json'},signal:AbortSignal.timeout(12000)});
      if(!http.ok)return {label,state:[403,429].includes(http.status)?'temporarily_unavailable':'unverified',link};
      const row=await boundedJson(http);
      const exact=row?.id===id&&row.run_id===run&&row.html_url===link;
      const passed=exact&&row.status==='completed'&&row.conclusion==='success'&&
        row.steps?.some(s=>s.name===step&&s.status==='completed'&&s.conclusion==='success');
      return {label,state:passed?'verified':'unverified',link};
    }catch{return {label,state:'unverified',link};}
 }));
 return {state:'audit_only',verified:evidence.filter(x=>x.state==='verified').length,total:checks.length,evidence,autonomy_verified:false};
}
