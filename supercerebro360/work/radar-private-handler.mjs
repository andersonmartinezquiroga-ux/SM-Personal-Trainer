// Mount GET /v1/radar/snapshot on the private host. Inject Control's trusted
// cookie verifier and owner-scoped read-only PostgreSQL pool server-side.
import {randomUUID} from 'node:crypto';
import {readFileSync} from 'node:fs';
const sql=readFileSync(new URL('./radar_mundial_snapshot.sql',import.meta.url),'utf8');
const id=()=>randomUUID().replaceAll('-','');
export function createRadarRead({verifyOwnerCookie,pool}={}){
 return async function radar(req,res){
  res.setHeader('Cache-Control','private, no-store');
  res.setHeader('Content-Type','application/json; charset=utf-8');
  res.setHeader('X-Content-Type-Options','nosniff');
  const reply=(code,body)=>{res.statusCode=code; res.end(JSON.stringify(body))};
  if(req.method!=='GET'||req.url!=='/v1/radar/snapshot')return reply(404,{error:'route'});
  const h=req.headers;
  if(h.authorization||h['transfer-encoding']||Number(h['content-length']||0)!==0||
    (h['sec-fetch-site']&&h['sec-fetch-site']!=='same-origin'))return reply(403,{error:'denied'});
  if(!h.cookie)return reply(401,{error:'session_required'});
  let client,receipt_id,discard=false;
  try{
   const who=await verifyOwnerCookie(h.cookie,'radar.read');
   if(who?.authenticated!==true||who.owner!==true||who.scope!=='radar.read')
    return reply(403,{error:'denied'});
   receipt_id=id();
   client=await pool.connect();
   await client.query('BEGIN READ ONLY');
   await client.query("SET LOCAL statement_timeout = '6s'");
   const {rows}=await client.query(sql);
   await client.query('COMMIT');
   if(rows.length!==1)throw Error();
   const {snapshot_at,jobs}=rows[0].snapshot;
   const {total,finished,last_finished}=jobs;
   const date=s=>typeof s==='string'&&Number.isFinite(Date.parse(s));
   if(!date(snapshot_at)||!Number.isSafeInteger(total)||!Number.isSafeInteger(finished)||
      finished<0||finished>total||(finished===0?last_finished!==null:!date(last_finished)))throw Error();
   const snapshot={snapshot_at,jobs:{total,finished,last_finished}};
   return reply(200,{receipt_id,result:{id:id(),receipt_id,snapshot}});
  }catch{
   if(client){try{await client.query('ROLLBACK')}catch{discard=true}}
   return reply(503,{receipt_id,error:'read_unavailable'});
  }finally{client?.release(discard)}
 };
}
