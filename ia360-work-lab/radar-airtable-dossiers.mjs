/** Read-only mapping of the verified SJM historical Radar dossiers table.
 * Historical dossiers are NOT confirmed applications or current opportunities.
 */
export const RADAR_DOSSIERS_AIRTABLE_SOURCE=Object.freeze({
 baseId:"appsulOQQirjOha6e",tableId:"tblsn4KIMks31nxZr",
 name:"SJM 360 - Respaldo y vigilancia / Expedientes 4 proyectos"
});
const FIELDS=Object.freeze({
 historicalId:"fldFcQhCjvFtJZyXm",project:"fldyrGOE7WhmkYGxU",
 organization:"fldfsgWGFO7b6rHez",countryScope:"fldaOpDjUSmNM16E3",
 support:"fldLDxhcdCSn6nkLA",documentedStatus:"fldTkFZG2lyS1rQvY",
 verifiedUpdate:"fldwx4Y742TdA4clg",evidence:"fld7Z9JXWUU4vnsHj",
 nextAction:"fldVmEq6P66dZHgDV",owner:"flddiebvyw4lYBgMy",
 deadline:"fldLKckICLx6almnY",sourceUrl:"fld8piglLY4ojU1Vv",
 history:"fldrLo8hJODCGCL5b",type:"fldPUs22487BnMV9u"
});
export function mapRadarDossier(record){
 const values=record?.cellValuesByFieldId??record?.fields??{};
 const mapped={id:String(record?.id??""),source:"historical-dossier",isApplicationConfirmed:false};
 for(const [key,fieldId] of Object.entries(FIELDS))mapped[key]=values[fieldId]??null;
 return mapped;
}
