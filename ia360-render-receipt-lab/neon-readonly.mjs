// Isolated alternative storage path. No DDL, no writes, no task admission,
// no background polling. Reuses the original Kairós receipt and preview auth.
import {createServer} from 'node:http';
import {authenticatedPreview} from './auth.mjs';
import {copyReceipt,kairosIdentity} from './receipt-archive.mjs';
const deny=()=>{throw Error('Neon pilot configuration invalid');};
const digest=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const validHost=v=>typeof v==='string'&&/^ep-[a-z0-9-]+\.(?:[a-z0-9-]+\.)+neon\.tech$/.test(v);
export function neonReadConfig(env){
 if(env.PILOT_STORAGE!=='neon-readonly'||env.PILOT_ISOLATED!=='1'||env.PILOT_NEON_READONLY!=='1')deny();
 let url,user,password;
 try{url=new URL(env.DATABASE_URL);user=decodeURIComponent(url.username);password=decodeURIComponent(url.password);}catch{deny();}
 if(!['postgres:','postgresql:'].includes(url.protocol)||!validHost(url.hostname)||url.hostname!==env.NEON_PILOT_HOST||
 (url.port&&url.port!=='5432')||url.pathname!=='/ia360_render_pilot'||url.hash||
 !user||!password||user!==env.NEON_PILOT_ROLE||
 !/^[A-Za-z_][A-Za-z0-9_]{0,62}$/.test(user)||
 [...url.searchParams.keys()].some(k=>!['sslmode','channel_binding'].includes(k))||
 url.searchParams.getAll('sslmode').length!==1||!['require','verify-full'].includes(url.searchParams.get('sslmode'))||
 url.searchParams.getAll('channel_binding').length>1||
 (url.searchParams.has('channel_binding')&&!['require','prefer'].includes(url.searchParams.get('channel_binding'))))deny();
 const scope={team:env.VERCEL_TEAM_ID,project:env.VERCEL_PROJECT_ID,deployment:env.NEON_ORIGINAL_DEPLOYMENT_ID};
 try{kairosIdentity(scope);}catch{deny();}
 if(!/^dpl_[A-Za-z0-9_]{1,120}$/.test(env.KAIROS_VERCEL_DEPLOYMENT_ID??'')||
 !digest(env.NEON_RECEIPT_SHA256)||!digest(env.NEON_ARCHIVE_SHA256))deny();
 // Pass discrete fields rather than the URL, so URL SSL parameters cannot
 // override certificate/hostname checking. Pool is intentionally bounded.
 return {poolOptions:{host:url.hostname,port:5432,database:'ia360_render_pilot',user,password,
  ssl:{rejectUnauthorized:true,servername:url.hostname},enableChannelBinding:true,max:1,connectionTimeoutMillis:10000,
  idleTimeoutMillis:10000,statement_timeout:5000,query_timeout:6000},
  scope,expectedReceipt:env.NEON_RECEIPT_SHA256,expectedArchiveSha256:env.NEON_ARCHIVE_SHA256,
  authEnv:{...env,VERCEL_DEPLOYMENT_ID:env.KAIROS_VERCEL_DEPLOYMENT_ID}};
}
export async function readNeonReceipt(pool,config){
 let client;
 try {
   client=await pool.connect();
   await client.query('BEGIN READ ONLY');
   const archive=await copyReceipt({db:client,scope:config.scope,expectedReceipt:config.expectedReceipt});
   if(archive.archiveSha256!==config.expectedArchiveSha256)throw Error('archive anchor mismatch');
   await client.query('ROLLBACK');
   return {state:'complete',id:archive.row.identity,result:JSON.parse(archive.row.result),receipt:archive.row.receipt};
 }catch{
   // Fail closed, no retry; discard connection on uncertain transaction state.
   if(client){client.release(true);client=null;}
   return null;
 }finally{client?.release();}
}
export async function startNeonReadOnly({pool,config,verify=authenticatedPreview,port=0,host='127.0.0.1'}){
 const reply=(res,code,data)=>{res.writeHead(code,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});res.end(JSON.stringify(data));};
 const server=createServer(async(req,res)=>{
   try {
     if(req.url==='/healthz'&&req.method==='GET')return reply(res,200,{status:'process_ready',storage:'unverified',mode:'read_only'});
     if(req.url!=='/api/kairos-diagnostic')return reply(res,404,{state:'not_found'});
     if(req.method!=='GET')return reply(res,405,{state:'read_only',dispatchAuthorized:false});
     if(!await verify({headers:{get:k=>req.headers[k]}},config.authEnv))return reply(res,403,{state:'denied'});
     const receipt=await readNeonReceipt(pool,config);
     if(!receipt)return reply(res,503,{state:'unconfirmed'});
     return reply(res,200,receipt);
   }catch{return reply(res,503,{state:'unconfirmed'});}
 });
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(port,host,resolve);});
 return {url:'http://'+host+':'+server.address().port,async close(){await new Promise(r=>server.close(r));}};
}
