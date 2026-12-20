import {createRadarReader} from "./radar-reader-adapter.mjs";
import {createAirtableRadarReadForOwner,RADAR_AIRTABLE_SOURCE} from "./radar-airtable-source.mjs";

/** Server-only composition. Supply the EXISTING server-side token at runtime.
 * Never import this module into the browser or embed a token in source.
 * Owner authorization must be checked against verified session identity.
 */
export function createServerAirtableRadarReader({token,authorizeOwner,fetchImpl=fetch}){
 if(typeof token!=="string"||!token) throw Error("RADAR_AIRTABLE_TOKEN_UNAVAILABLE");
 if(typeof authorizeOwner!=="function") throw Error("RADAR_OWNER_AUTH_REQUIRED");
 if(typeof fetchImpl!=="function") throw Error("RADAR_FETCH_REQUIRED");
 const listRecords=async ({baseId,tableId})=>{
  const all=[];let offset;const visited=new Set();
  do {
   const url=new URL("https://api.airtable.com/v0/"+encodeURIComponent(baseId)+"/"+encodeURIComponent(tableId));
   url.searchParams.set("pageSize","100");
   if(offset)url.searchParams.set("offset",offset);
   const response=await fetchImpl(url,{headers:{authorization:"Bearer "+token,accept:"application/json"}});
   if(!response.ok)throw Error("RADAR_AIRTABLE_HTTP_"+response.status);
   const body=await response.json();
   if(!Array.isArray(body?.records))throw Error("RADAR_BACKEND_UNAVAILABLE");
   all.push(...body.records);
   offset=body.offset;
   if(offset){if(visited.has(offset))throw Error("RADAR_AIRTABLE_PAGINATION_LOOP");visited.add(offset)}
   if(all.length>10000)throw Error("RADAR_AIRTABLE_RESULT_LIMIT");
  }while(offset);
  return all;
 };
 const readForOwner=createAirtableRadarReadForOwner({listRecords,authorizeOwner});
 return createRadarReader({readForOwner});
}
export {RADAR_AIRTABLE_SOURCE};
