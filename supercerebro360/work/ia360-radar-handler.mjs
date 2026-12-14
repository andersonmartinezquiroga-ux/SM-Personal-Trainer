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
   return res.status(200).json({snapshot:{snapshot_at:s.snapshot_at,directory,additional,counts:{registered,enabled,with_finished_job},jobs:{total,finished,last_finished},factory:{stations,worker_records,last_tick}}});
  } catch {return res.status(503).json({error:"Estado temporalmente no disponible"});}
 };
}
