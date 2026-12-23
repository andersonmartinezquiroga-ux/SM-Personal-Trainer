// Isolated alternative storage path. No DDL, no writes, no task admission,
// no background polling. Reuses the original Kairós receipt and preview auth.
import {createServer} from 'node:http';
import {authenticatedPreview} from './auth.mjs';
import {copyReceipt,kairosIdentity} from './receipt-archive.mjs';
import {readRadarSnapshot} from './radar-aggregate.mjs';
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
 // The one public synthetic fixture has a different source identity than the
 // real preview caller. Never decouple real receipts from their owner.
 const synthetic=env.NEON_SYNTHETIC_FIXTURE==='1';
 if(synthetic && (env.NEON_ORIGINAL_DEPLOYMENT_ID!=='dpl_old_fixture' ||
 env.NEON_RECEIPT_SHA256!=='8bb846e3483008eae82b9ab0e7c5ed55388890e5965c5b034645c6c5a45a198e' ||
 env.NEON_ARCHIVE_SHA256!=='a957f0c8db7805e0295d39367e05248d680948b3a3647e9027d72bc3b0dd3a65'))deny();
 if(env.NEON_SYNTHETIC_FIXTURE!==undefined&&!synthetic)deny();
 const scope={team:synthetic?'team_synthetic':env.VERCEL_TEAM_ID,project:synthetic?'prj_synthetic':env.VERCEL_PROJECT_ID,deployment:env.NEON_ORIGINAL_DEPLOYMENT_ID};
 try{kairosIdentity(scope);}catch{deny();}
 if(!/^dpl_[A-Za-z0-9_]{1,120}$/.test(env.KAIROS_VERCEL_DEPLOYMENT_ID??'')||
 !digest(env.NEON_RECEIPT_SHA256)||!digest(env.NEON_ARCHIVE_SHA256))deny();
 // Keep the already-authorized receipt-only preview working during the
 // migration. This exact legacy pin can never authorize the Radar route.
 const legacyId=env.NEON_LEGACY_RECEIPT_DEPLOYMENT_ID;
 if(legacyId!==undefined&&(!/^dpl_[A-Za-z0-9_]{1,120}$/.test(legacyId)||legacyId===env.KAIROS_VERCEL_DEPLOYMENT_ID))deny();
 // Optional exact Radar-summary deployment, distinct from both prior receipt pins.
 const radarPanelId=env.NEON_RADAR_PANEL_DEPLOYMENT_ID;
 if(radarPanelId!==undefined&&(!/^dpl_[A-Za-z0-9_]{1,120}$/.test(radarPanelId)||[legacyId,env.KAIROS_VERCEL_DEPLOYMENT_ID].includes(radarPanelId)||env.NEON_RADAR_AGGREGATE!=='1'))deny();
 // A separate exact, aggregate-only preview pin; never replaces the historical pin.
 const latestId=env.NEON_RADAR_LATEST_DEPLOYMENT_ID;
 if(latestId!==undefined&&(!/^dpl_[A-Za-z0-9_]{1,120}$/.test(latestId)||[legacyId,env.KAIROS_VERCEL_DEPLOYMENT_ID].includes(latestId)||env.NEON_RADAR_AGGREGATE!=='1'))deny();
 // Optional exact chat preview pin for aggregate GET only; all old pins remain.
 const chatId=env.NEON_RADAR_CHAT_PREVIEW_DEPLOYMENT_ID;
 if(chatId!==undefined&&(!/^dpl_[A-Za-z0-9_]{1,120}$/.test(chatId)||[legacyId,env.KAIROS_VERCEL_DEPLOYMENT_ID,radarPanelId,latestId].includes(chatId)||env.NEON_RADAR_AGGREGATE!=='1'))deny();
 // Optional second exact Chat design preview. Both chat pins remain GET-only.
 const designId=env.NEON_RADAR_CHAT_DESIGN_DEPLOYMENT_ID;
 if(designId!==undefined&&(!/^dpl_[A-Za-z0-9_]{1,120}$/.test(designId)||[legacyId,env.KAIROS_VERCEL_DEPLOYMENT_ID,radarPanelId,latestId,chatId].includes(designId)||env.NEON_RADAR_AGGREGATE!=='1'))deny();
 // Exact voice/tools preview, aggregate GET only; no broader identity.
 const toolsId=env.NEON_RADAR_CHAT_TOOLS_DEPLOYMENT_ID;
 if(toolsId!==undefined&&(!/^dpl_[A-Za-z0-9_]{1,120}$/.test(toolsId)||[legacyId,env.KAIROS_VERCEL_DEPLOYMENT_ID,radarPanelId,latestId,chatId,designId].includes(toolsId)||env.NEON_RADAR_AGGREGATE!=='1'))deny();
 // Future exact private preview IDs; bounded list, aggregate GET only.
 const releaseRaw=env.NEON_RADAR_CHAT_RELEASE_DEPLOYMENT_IDS;
 const releaseIds=releaseRaw===undefined?[]:releaseRaw.split(',');
 if(releaseRaw!==undefined&&(!releaseRaw||releaseIds.length>5||new Set(releaseIds).size!==releaseIds.length||env.NEON_RADAR_AGGREGATE!=='1'||releaseIds.some(id=>!/^dpl_[A-Za-z0-9_]{1,120}$/.test(id)||[legacyId,env.KAIROS_VERCEL_DEPLOYMENT_ID,radarPanelId,latestId,chatId,designId,toolsId].includes(id))))deny();
 // Pass discrete fields rather than the URL, so URL SSL parameters cannot
 // override certificate/hostname checking. Pool is intentionally bounded.
 return {poolOptions:{host:url.hostname,port:5432,database:'ia360_render_pilot',user,password,
  ssl:{rejectUnauthorized:true,servername:url.hostname},enableChannelBinding:true,max:1,connectionTimeoutMillis:10000,
  idleTimeoutMillis:10000,statement_timeout:5000,query_timeout:6000},
  scope,radarEnabled:env.NEON_RADAR_AGGREGATE==='1',expectedReceipt:env.NEON_RECEIPT_SHA256,expectedArchiveSha256:env.NEON_ARCHIVE_SHA256,
  authEnv:{...env,VERCEL_DEPLOYMENT_ID:env.KAIROS_VERCEL_DEPLOYMENT_ID},legacyReceiptAuthEnv:legacyId?{...env,VERCEL_DEPLOYMENT_ID:legacyId}:null,radarPanelAuthEnv:radarPanelId?{...env,VERCEL_DEPLOYMENT_ID:radarPanelId}:null,latestRadarAuthEnv:latestId?{...env,VERCEL_DEPLOYMENT_ID:latestId}:null,chatRadarAuthEnv:chatId?{...env,VERCEL_DEPLOYMENT_ID:chatId}:null,chatDesignAuthEnv:designId?{...env,VERCEL_DEPLOYMENT_ID:designId}:null,chatToolsAuthEnv:toolsId?{...env,VERCEL_DEPLOYMENT_ID:toolsId}:null,chatReleaseAuthEnvs:releaseIds.map(id=>({...env,VERCEL_DEPLOYMENT_ID:id}))};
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
export async function startNeonReadOnly({pool,config,verify=authenticatedPreview,port=0,host='127.0.0.1',diagnostic=()=>{}}){
 const reply=(res,code,data)=>{res.writeHead(code,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});res.end(JSON.stringify(data));};
 // Only fixed categories and one log per category per process; no private values.
 const seen=new Set();
 const report=category=>{if(!seen.has(category)){seen.add(category);try{diagnostic(category);}catch{}}};
 let analysisBusy=false;
 const server=createServer(async(req,res)=>{
   try {
     if(req.url==='/healthz'&&req.method==='GET')return reply(res,200,{status:'process_ready',storage:'unverified',mode:'read_only'});
     const analysis=req.url==='/api/radar-analysis';
     const radar=req.url==='/api/radar-aggregate'||analysis;
     if(req.url!=='/api/kairos-diagnostic'&&!(radar&&config.radarEnabled&&(!analysis||config.latestRadarAuthEnv)))return reply(res,404,{state:'not_found'});
     if(req.method!=='GET')return reply(res,405,{state:'read_only',dispatchAuthorized:false});
     const authRequest={headers:{get:k=>req.headers[k]}};
     const latest=radar&&config.latestRadarAuthEnv&&await verify(authRequest,config.latestRadarAuthEnv);
     const chat=req.url==='/api/radar-aggregate'&&config.chatRadarAuthEnv&&await verify(authRequest,config.chatRadarAuthEnv);
     const design=req.url==='/api/radar-aggregate'&&config.chatDesignAuthEnv&&await verify(authRequest,config.chatDesignAuthEnv);
     const tools=req.url==='/api/radar-aggregate'&&config.chatToolsAuthEnv&&await verify(authRequest,config.chatToolsAuthEnv);
     let release=false;
     if(req.url==='/api/radar-aggregate')for(const auth of config.chatReleaseAuthEnvs||[]){if(await verify(authRequest,auth)){release=true;break;}}
     const authorized=analysis?latest:latest||chat||design||tools||release||await verify(authRequest,config.authEnv)||(radar?config.radarPanelAuthEnv&&await verify(authRequest,config.radarPanelAuthEnv):config.legacyReceiptAuthEnv&&await verify(authRequest,config.legacyReceiptAuthEnv));
     if(!authorized){if(radar)report('radar_preview_denied');return reply(res,403,{state:'denied'});}
     if(radar)report('radar_preview_authorized');
     if(analysis){
       if(analysisBusy)return reply(res,429,{state:'busy'});
       analysisBusy=true;
       try{
         const snapshot=await readRadarSnapshot(pool,category=>report('radar_read_'+category));
         if(!snapshot)return reply(res,503,{state:'unconfirmed'});
         const {analyzeRadarSnapshot}=await import('./radar-engine-analysis.mjs');
         return reply(res,200,await analyzeRadarSnapshot(snapshot));
       }finally{analysisBusy=false;}
     }
     const receipt=radar ? await readRadarSnapshot(pool,category=>report('radar_read_'+category)) : await readNeonReceipt(pool,config);
     if(!receipt)return reply(res,503,{state:'unconfirmed'});
     return reply(res,200,receipt);
   }catch{return reply(res,503,{state:'unconfirmed'});}
 });
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(port,host,resolve);});
 return {url:'http://'+host+':'+server.address().port,async close(){await new Promise(r=>server.close(r));}};
}
