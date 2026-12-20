/** Radar reader adapter for IA360. Uses an existing server-side query function.
 * The query function MUST enforce ownerId in SQL/RLS. No client credentials.
 */
export function createRadarReader({readForOwner}) {
 if(typeof readForOwner!=="function") throw Error("RADAR_BACKEND_REQUIRED");
 return async ({ownerId,query={}})=>{
  if(typeof ownerId!=="string"||!ownerId.trim()) throw Error("UNAUTHORIZED");
  const limit=Math.min(100,Math.max(1,Number.isFinite(Number(query.limit))?Math.trunc(Number(query.limit)):25));
  const offset=Math.max(0,Number.isFinite(Number(query.offset))?Math.trunc(Number(query.offset)):0);
  const status=typeof query.status==="string"?query.status.slice(0,60):undefined;
  const result=await readForOwner({ownerId,limit,offset,status});
  if(!result||!Array.isArray(result.records)) throw Error("RADAR_BACKEND_UNAVAILABLE");
  return {records:result.records,total:result.total??null,limit,offset,source:result.source??"private-radar"};
 };
}
