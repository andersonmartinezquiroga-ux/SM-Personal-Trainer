import {connectSuperbrainLab} from './lab-pg-connection.mjs';
// Use existing pinned endpoint connector with the separate planner role.
// Never read worker DATABASE_URL, general DATABASE_URL, or Radar reader URL.
const table='public.ia360_superbrain_tasks_lab';
const insert=['id','owner_id','idempotency_hash','intent','specialist','approval_required','status'];
export async function connectVerifiedIA360Planner({env=process.env,connect=connectSuperbrainLab,loadPg}={}){
 const dsn=env.IA360_LAB_DATABASE_URL;
 if(env.IA360_LAB_BRANCH!=='lab-kairos-admission-1612'||!dsn)throw Error('PLANNER_DATABASE_NOT_CONFIGURED');
 let url;
 try{url=new URL(dsn);if(decodeURIComponent(url.username)!=='ia360_lab_planner_writer'||url.pathname!=='/neondb')throw Error()}catch{throw Error('PLANNER_ROLE_OR_DATABASE_MISMATCH')}
 const db=await connect({env:{IA360_SUPERBRAIN_LAB_DATABASE_URL:dsn,IA360_SUPERBRAIN_LAB_BRANCH:env.IA360_LAB_BRANCH},...(loadPg?{loadPg}:{})});
 async function verifyPlannerTarget(candidate){
  if(candidate!==db)return false;
  const r=await db.query(`SELECT current_user AS role,session_user AS login_role,current_database() AS database_name,
   has_table_privilege(current_user,$1,'SELECT') AS readable,
   has_any_column_privilege(current_user,$1,'UPDATE') AS can_update,
   has_table_privilege(current_user,$1,'DELETE') AS can_delete,
   has_table_privilege(current_user,$1,'TRUNCATE') AS can_truncate,
   has_table_privilege(current_user,$1,'INSERT') AS unrestricted_insert,
   (SELECT bool_and(has_column_privilege(current_user,$1,col,'INSERT')) FROM unnest($2::text[]) col) AS allowed_insert,
   (SELECT coalesce(bool_or(has_column_privilege(current_user,$1,attname,'INSERT')),false)
    FROM pg_attribute WHERE attrelid=$1::regclass AND attnum>0 AND NOT attisdropped
    AND NOT attname=ANY($2::text[])) AS extra_insert
  `,[table,insert]);
  const a=r.rows?.[0];return a?.role==='ia360_lab_planner_writer'&&a.login_role==='ia360_lab_planner_writer'&&a.database_name==='neondb'&&a.readable===true&&a.allowed_insert===true&&a.can_update===false&&a.can_delete===false&&a.can_truncate===false&&a.unrestricted_insert===false&&a.extra_insert===false;
 }
 try{if(!await verifyPlannerTarget(db))throw Error('PLANNER_PRIVILEGES_MISMATCH');return {db,verifyPlannerTarget}}
 catch(e){await db.end();throw e}
}
