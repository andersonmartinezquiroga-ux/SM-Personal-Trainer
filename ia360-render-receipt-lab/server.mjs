import { createServer } from 'node:http';
import { createHash } from 'node:crypto';
import { pathToFileURL } from 'node:url';
import { createKairosRoute } from './kairos-route.mjs';
import { authenticatedPreview } from './auth.mjs';
const hash=(s)=>createHash('sha256').update(s).digest('hex');
const schema=`CREATE TABLE IF NOT EXISTS render_pilot_order (
 slot smallint PRIMARY KEY CHECK(slot=1), owner_hash text NOT NULL, order_id text UNIQUE NOT NULL,
 expires_at bigint NOT NULL, completed_at bigint, receipt text,
 CHECK((completed_at IS NULL) = (receipt IS NULL))
)`;
const where='WHERE slot=1 AND owner_hash=$1 AND order_id=$2';
export async function start({db, env, clock=Date.now, verify=authenticatedPreview, port=0, host='127.0.0.1', auto=true, probeFetch}) {
 await db.exec(schema);
 const kairos=await createKairosRoute({db,env,clock,verify,probeFetch});
 const owner=hash('render-pilot:'+env.VERCEL_TEAM_ID+':'+env.VERCEL_PROJECT_ID);
 const id='render-'+owner.slice(0,48);
 const read=async()=> (await db.query('SELECT * FROM render_pilot_order '+where,[owner,id])).rows[0];
 let busy=false;
 async function drain(){
   if(busy)return;busy=true;
   try{
     const now=clock(), deadline=Number(env.PILOT_EXPIRES_MS);
     if(!Number.isSafeInteger(deadline)||deadline<=now)return;
     const out=hash(JSON.stringify(['render-pilot-v1',owner,id,2+2]));
     await db.query('UPDATE render_pilot_order SET completed_at=$3,receipt=$4 '+where+' AND completed_at IS NULL AND expires_at>$3',[owner,id,now,out]);
   }finally{busy=false}
 }
 const kick=()=>{void drain().catch(()=>{});};
 const reply=(res,status,data)=>{res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});res.end(JSON.stringify(data));};
 const server=createServer(async(req,res)=>{
   try{
     if(req.url==='/healthz' && req.method==='GET')return reply(res,200,{status:'ready'});
     if(kairos && await kairos.handle(req,res,auto))return;
     if(req.url!=='/api/pilot')return reply(res,404,{state:'not_found'});
     if(!await verify({headers:{get:(key)=>req.headers[key]}},env))return reply(res,403,{state:'denied'});
     if(req.method==='POST'){
       const now=clock(), deadline=Number(env.PILOT_EXPIRES_MS);
       if(!Number.isSafeInteger(deadline)||deadline<=now)return reply(res,409,{state:'closed'});
       await db.query('INSERT INTO render_pilot_order(slot,owner_hash,order_id,expires_at) VALUES(1,$1,$2,$3) ON CONFLICT(slot) DO NOTHING',[owner,id,Math.min(deadline,now+900000)]);
       const row=await read();
       if(!row||Number(row.expires_at)<=clock())return reply(res,409,{state:'closed'});
       if(auto&&row.receipt===null)res.once('finish',kick);
       return reply(res,row.receipt===null?202:200,{id,state:row.receipt===null?'accepted':'complete',...(row.receipt!==null?{result:4,receipt:row.receipt}:{})});
     }
     if(req.method!=='GET')return reply(res,405,{state:'method_not_allowed'});
     const row=await read();
     if(!row)return reply(res,200,{state:'empty'});
     return reply(res,200, row.receipt!==null ? {id,state:'complete',result:4,receipt:row.receipt}
       : {id,state:Number(row.expires_at)<=clock()?'expired':'accepted'});
   }catch{return reply(res,503,{state:'unconfirmed'});}
 });
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(port,host,resolve);});
 const wake=()=>{kick();kairos?.kick();};
 const timer=auto?setInterval(wake,1000):null;
 if(auto)wake();
 return { url:'http://'+host+':'+server.address().port, drain, async close(){if(timer)clearInterval(timer);await new Promise(r=>server.close(r));await kairos?.wait();while(busy)await new Promise(r=>setTimeout(r,10));}};
}
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
 const env=process.env;
 if(env.PILOT_STORAGE==='neon-readonly'){
   const { neonReadConfig, readNeonReceipt, startNeonReadOnly }=await import('./neon-readonly.mjs');
   const config=neonReadConfig(env);
   const diagnostic=category=>console.info(JSON.stringify({event:'neon_radar_readiness',category}));
   const { Pool }=await import('pg');
   const pool=new Pool(config.poolOptions);
   // Prevent idle socket errors from terminating the reader. No secret/error details.
   pool.on('error',()=>diagnostic('idle_connection_error'));
   await startNeonReadOnly({pool,config,diagnostic,port:Number(env.PORT??3000),host:env.RENDER?'0.0.0.0':'127.0.0.1'});
   // Bounded one-time probe after listen. Never writes, loops, or exposes data.
   if(config.radarEnabled){
     const {readRadarSnapshot}=await import('./radar-aggregate.mjs');
     void readRadarSnapshot(pool,category=>diagnostic('startup_'+category));
   }
   // One read, on startup only, against the pinned public synthetic fixture.
   // No order, no private data, no retry, no periodic polling.
   if(env.NEON_SYNTHETIC_FIXTURE==='1' && env.NEON_STARTUP_PROOF==='1'){
     const check=await readNeonReceipt(pool,config);
     console.log(JSON.stringify({event:'neon_synthetic_readback',verified:!!check,...(check?{identity:check.id,receipt:check.receipt}:{})}));
   }
 }else{
 if(env.PILOT_STORAGE && env.PILOT_STORAGE!=='render')throw Error('Unknown pilot storage mode');
 // Never default to a disposable DB on a remote service.
 if(env.RENDER && (!env.DATABASE_URL || env.PILOT_ISOLATED !== '1')) throw Error('No authorized isolated durable PostgreSQL configured');
 if(env.DATABASE_URL) {
   const target=new URL(env.DATABASE_URL);
   if(env.PILOT_ISOLATED !== '1' || !['postgres:','postgresql:'].includes(target.protocol) ||
      target.pathname!=='/ia360_render_pilot' || (env.RENDER && (target.hostname.includes('.') || !target.hostname.startsWith('dpg-'))))
     throw Error('Refusing non-pilot database');
 }
 let db;
 if(env.DATABASE_URL){
   const { Pool }=await import('pg');
   db=new Pool({connectionString:env.DATABASE_URL});
   db.exec=(sql)=>db.query(sql);
 }else{
   const { PGlite }=await import('@electric-sql/pglite');
   if(!env.PILOT_LOCAL_DB_PATH)throw Error('Explicit isolated DB path required');
   db=new PGlite(env.PILOT_LOCAL_DB_PATH);
 }
 await start({db,env,port:Number(env.PORT??3000),host:env.RENDER?'0.0.0.0':'127.0.0.1'});
 }
}
