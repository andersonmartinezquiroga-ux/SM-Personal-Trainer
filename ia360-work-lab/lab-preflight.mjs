import {connectSuperbrainLab} from "./lab-pg-connection.mjs";
import {inspectSuperbrainStore} from "./store-diagnostic.mjs";

/**
 * Read-only preflight. No worker starts, no writes, no secret values in output.
 * Requires explicitly configured Neon LAB endpoint and existing pg driver.
 */
export async function preflightSuperbrainLab({env=process.env,connect=connectSuperbrainLab,
 inspect=inspectSuperbrainStore}={}){
 let db;
 try{
  db=await connect({env});
  const result=await inspect(db);
  return {ok:result.ready===true,ready:result.ready===true,
   counts:result.byStatus??{},expiredLeases:result.expiredLeases??0,
   code:result.ready?"LAB_READY":result.reason??"LAB_NOT_READY"};
 }catch(error){
  const allowed=new Set(["LAB_CONNECTION_NOT_CONFIGURED","INVALID_LAB_DATABASE_URL",
   "LAB_ENDPOINT_MISMATCH","TLS_REQUIRED","PG_DRIVER_UNAVAILABLE","LAB_TABLE_MISSING"]);
  return {ok:false,ready:false,counts:{},expiredLeases:0,
   code:allowed.has(error?.message)?error.message:"LAB_CONNECTION_FAILED"};
 }finally{
  if(db)await db.end();
 }
}
