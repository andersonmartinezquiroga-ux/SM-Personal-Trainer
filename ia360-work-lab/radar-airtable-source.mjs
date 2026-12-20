/** Maps existing SJM Airtable opportunity records into the IA360 Radar contract.
 * Pass records fetched by an authenticated SERVER-SIDE Airtable client.
 * Never place Airtable tokens or base credentials in a browser bundle.
 */
export const RADAR_AIRTABLE_SOURCE=Object.freeze({
 baseId:"appICJbEpxE2Cvpbr",tableId:"tblw3SvLnnGpvsPdy",
 name:"SJM RESULTADOS — Oportunidades y envíos"
});
const FIELD_IDS=Object.freeze({
 "Clave":"fldXF3DK8zlKXGK9q","Frente":"fldcZgfCNMJLcvAiI",
 "Proyecto":"fld1ouVymAnVo4byP","Entidad":"fldozeTzV2IYEct05",
 "Convocatoria o trabajo":"fldH3JwctqqOek0Tz","Enlace oficial":"fldD6w9QcDxrVVz5k",
 "Estado":"fldP6KfipvSdpEKZA","Acción siguiente":"fldbPm6d8cZOvrQwU",
 "Prueba o referencia":"fldGagF6zAbJC0hck","Requisitos y alertas":"fldaV1hmUA4UDr2Xy",
 "Última revisión":"fldSsiRnu1Sm7zBYG","Fecha límite":"fldfkRBJJAL6m9g9r"
});
export function mapRadarAirtableRecord(record){
 const raw=record?.cellValuesByFieldId??record?.fields??{};
 const f=Object.fromEntries(Object.entries(FIELD_IDS).map(([name,id])=>{
  const value=raw[name]??raw[id]??null;
  return [name,value&&typeof value==="object"&&!Array.isArray(value)&&"name" in value?value.name:value];
 }));
 return {
  id:String(record?.id??f["Clave"]??""),
  key:f["Clave"]??null,
  front:f["Frente"]??null,
  project:f["Proyecto"]??null,
  organization:f["Entidad"]??null,
  opportunity:f["Convocatoria o trabajo"]??null,
  url:f["Enlace oficial"]??null,
  status:f["Estado"]??null,
  nextAction:f["Acción siguiente"]??null,
  evidence:f["Prueba o referencia"]??null,
  requirements:f["Requisitos y alertas"]??null,
  lastReviewed:f["Última revisión"]??null,
  deadline:f["Fecha límite"]??null
 };
}
export function createAirtableRadarReadForOwner({listRecords,authorizeOwner}){
 if(typeof listRecords!=="function"||typeof authorizeOwner!=="function") throw Error("RADAR_SOURCE_CONFIG_REQUIRED");
 return async ({ownerId,limit=25,offset=0,status})=>{
  // Explicit owner authorization must precede any upstream fetch.
  if(!await authorizeOwner(ownerId)) throw Error("UNAUTHORIZED");
  const records=await listRecords({baseId:RADAR_AIRTABLE_SOURCE.baseId,tableId:RADAR_AIRTABLE_SOURCE.tableId});
  if(!Array.isArray(records)) throw Error("RADAR_BACKEND_UNAVAILABLE");
  const mapped=records.map(mapRadarAirtableRecord);
  const filtered=status?mapped.filter(r=>String(r.status??"").toLowerCase()===String(status).toLowerCase()):mapped;
  return {records:filtered.slice(offset,offset+limit),total:filtered.length,source:"airtable-sjm-resultados"};
 };
}
