// Server-only adapter; inject verified existing session authorization and the existing SQL snapshot reader. No new queue or database credentials in the client.
export function createRadarHandler({authorize,readSnapshot}) {
 if(typeof authorize!=="function"||typeof readSnapshot!=="function") throw new TypeError("Required server dependencies");
 return async function handler(req,res){
  res.setHeader("Cache-Control","private, no-store");
  res.setHeader("X-Content-Type-Options","nosniff");
  res.setHeader("X-Robots-Tag","noindex");
  if(req.method!=="GET"){res.setHeader("Allow","GET");return res.status(405).json({error:"Método no permitido"});}
  try {
   if(await authorize(req)!==true)return res.status(401).json({error:"Sesión no autorizada"});
   const s=await readSnapshot();
   if(!s||!Number.isFinite(Date.parse(s.snapshot_at))||!Array.isArray(s.directory)||!Array.isArray(s.additional)||!s.counts||!s.jobs||!s.factory)throw new Error("Invalid snapshot");
   const directory=s.directory.map(({id,scope,state})=>({id,scope,state}));
   const additional=s.additional.map(({slot,region,category,enabled,created_at,finished_at,state})=>({slot,region,category,enabled,created_at,finished_at,state}));
   const {registered,enabled,with_finished_job}=s.counts;
   const {total,finished,last_finished}=s.jobs;
   const {stations,worker_records,last_tick}=s.factory;
   const sup=s.supervision;
   const count=v=>Number.isSafeInteger(v)&&v>=0?v:null;
   const date=v=>typeof v==="string"&&Number.isFinite(Date.parse(v))?v:null;
   const supervision=sup&&typeof sup==="object"?{
    component_heartbeats:Array.isArray(sup.component_heartbeats)?sup.component_heartbeats.filter(x=>x&&typeof x.component==="string"&&["scheduler","supervisor"].includes(x.component)).map(x=>({component:x.component,last_seen:date(x.last_seen),age_seconds:count(x.age_seconds)})):[],
    individual_radar_heartbeat_verified:false,
    unfinished_jobs:count(sup.unfinished_jobs),directory_count:count(sup.directory_count),additional_count:count(sup.additional_count),factory_last_tick:date(sup.factory_last_tick)
   }:null;
   return res.status(200).json({snapshot:{snapshot_at:s.snapshot_at,directory,additional,supervision,counts:{registered,enabled,with_finished_job},jobs:{total,finished,last_finished},factory:{stations,worker_records,last_tick}}});
  } catch {return res.status(503).json({error:"Estado temporalmente no disponible"});}
 };
}
