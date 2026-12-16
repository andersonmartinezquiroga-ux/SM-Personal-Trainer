import {createHash} from 'node:crypto';
import {mkdtemp,copyFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {runDiagnosticOnce,reopenDiagnosticResult} from './kairos-original/diagnostic-result.mjs';
const hash=s=>createHash('sha256').update(s).digest('hex');
const PATH='/api/kairos-diagnostic';
const targets=Object.freeze({
  ia360:'https://sjm-ia-360-privado.vercel.app/',
  kairos:'https://sjm-kairos-lab-alterno.onrender.com/health',
  pilot:'https://ia360-render-receipt-lab-kyv3.onrender.com/healthz'
});
async function source(){
 const dir=await mkdtemp(join(tmpdir(),'kairos-diagnostic-'));
 try{
   await copyFile(new URL('./kairos-original/task-journal.mjs',import.meta.url),join(dir,'task-journal.mjs'));
   const run=await runDiagnosticOnce({dir});
   if(!run.ok || run.dispatchAuthorized!==false) throw Error('source check failed');
   const reopened=await reopenDiagnosticResult({dir});
   if(!reopened.ok || reopened.fingerprint!==run.result.fingerprint) throw Error('source receipt not verified');
   return {fingerprint:reopened.fingerprint,targetSha256:run.result.targetSha256};
 }finally{await rm(dir,{recursive:true,force:true});}
}
export async function createKairosRoute({db,env,clock,verify,probeFetch=fetch}){
 if(!env.KAIROS_VERCEL_DEPLOYMENT_ID) return null;
 await db.exec(`CREATE TABLE IF NOT EXISTS render_kairos_diagnostic (
 slot SMALLINT PRIMARY KEY CHECK(slot=1), identity TEXT NOT NULL UNIQUE, expires_at BIGINT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('accepted','running','complete','uncertain')),
 result TEXT, receipt TEXT, CHECK((state='complete')=(result IS NOT NULL AND receipt IS NOT NULL))
 )`);
 const config={...env,VERCEL_DEPLOYMENT_ID:env.KAIROS_VERCEL_DEPLOYMENT_ID};
 const id='kairos-'+hash(['v1',config.VERCEL_TEAM_ID,config.VERCEL_PROJECT_ID,config.VERCEL_DEPLOYMENT_ID].join(':')).slice(0,48);
 const windowOpen=()=>Number.isSafeInteger(Number(env.KAIROS_EXPIRES_MS))&&Number(env.KAIROS_EXPIRES_MS)>clock();
 const read=async()=>(await db.query('SELECT * FROM render_kairos_diagnostic WHERE identity=$1',[id])).rows[0];
 let working=null;
 async function drain(){
   if(!windowOpen())return;
   const claim=await db.query("UPDATE render_kairos_diagnostic SET state='running' WHERE identity=$1 AND state='accepted' AND expires_at>$2 RETURNING expires_at",[id,clock()]);
   if(!claim.rows.length)return;
   try{
     const original=await source();
     const checks=await Promise.all(Object.entries(targets).map(async([name,url])=>{
       try{
         const r=await probeFetch(url,{method:'GET',redirect:'manual',signal:AbortSignal.timeout(5000)});
         void r.body?.cancel().catch(()=>{});
         return {name,reachable:true,status:r.status};
       }catch{return {name,reachable:false,status:null};}
     }));
     const result=JSON.stringify({sourceIntegrity:'passed',original,checks,dispatchAuthorized:false});
     const receipt=hash(JSON.stringify(['render-kairos-v1',id,result]));
     if(!windowOpen())throw Error('window closed');
     const stored=await db.query("UPDATE render_kairos_diagnostic SET state='complete',result=$2,receipt=$3 WHERE identity=$1 AND state='running' AND expires_at>$4 RETURNING identity",[id,result,receipt,clock()]);
     if(!stored.rows.length)throw Error('result expired');
   }catch{
     await db.query("UPDATE render_kairos_diagnostic SET state='uncertain' WHERE identity=$1 AND state='running'",[id]);
   }
 }
 const kick=()=>{ if(!working)working=drain().catch(()=>{}).finally(()=>{working=null;}); };
 const reply=(res,status,data)=>{res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});res.end(JSON.stringify(data));};
 const handle=async(req,res,auto)=>{
   if(req.url!==PATH)return false;
   if(!await verify({headers:{get:k=>req.headers[k]}},config)){reply(res,403,{state:'denied'});return true;}
   if(req.method==='POST'){
     if(!windowOpen()){reply(res,409,{state:'expired'});return true;}
     await db.query("INSERT INTO render_kairos_diagnostic(slot,identity,expires_at,state) VALUES(1,$1,$2,'accepted') ON CONFLICT(slot) DO NOTHING",[id,Number(env.KAIROS_EXPIRES_MS)]);
   }else if(req.method!=='GET'){reply(res,405,{state:'method_not_allowed'});return true;}
   const row=await read();
   if(!row){reply(res,req.method==='POST'?409:200,{state:req.method==='POST'?'denied':'empty'});return true;}
   if(row.state==='complete'){
     const expected=hash(JSON.stringify(['render-kairos-v1',id,row.result]));
     if(expected!==row.receipt){reply(res,503,{state:'uncertain',id});return true;}
     reply(res,200,{state:'complete',id,result:JSON.parse(row.result),receipt:row.receipt});
   }else{
     const state=Number(row.expires_at)<=clock()?(row.state==='running'?'uncertain':row.state==='accepted'?'expired':row.state):row.state;
     if(auto&&req.method==='POST'&&state==='accepted')res.once('finish',kick);
     reply(res,req.method==='POST'&&state==='accepted'?202:200,{state,id});
   }
   return true;
 };
 return {handle,kick,wait:()=>working};
}
