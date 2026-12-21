/** The existing laboratory worker may read the queue and update only lease,
 * state and outcome fields. It must not admit or approve tasks or change IDs.
 * Read-only effective privilege check on the very connection used by the worker.
 * No credentials are returned, no grants are issued and no new role is created.
 */
const table="public.ia360_superbrain_tasks_lab";
const expectedRole="ia360_superbrain_worker_lab_2112";
const expectedBranch="br-long-poetry-aw1aojd0";
const reads=["id","owner_id","intent","specialist","status","approval_required","attempt_count","max_attempts","created_at","lease_owner","lease_until"];
const updates=["status","lease_owner","lease_until","attempt_count","updated_at","result_ref","error_code"];
export const workerPrivilegeQuery=`SELECT current_user::text AS role,
 session_user::text AS login_role,current_database() AS database_name,
 current_setting('neon.branch_id',true) AS branch_id,
 to_regclass('ia360_superbrain_tasks_lab')=$1::regclass AS target_matches,
 has_table_privilege(current_user,$1,'SELECT') AS unrestricted_select,
 (SELECT bool_and(has_column_privilege(current_user,$1,col,'SELECT'))
  FROM unnest($3::text[]) col) AS allowed_select,
 (SELECT coalesce(bool_or(has_column_privilege(current_user,$1,attname,'SELECT')),false)
  FROM pg_attribute WHERE attrelid=$1::regclass AND attnum>0 AND NOT attisdropped
  AND NOT attname=ANY($3::text[])) AS extra_select,
 has_table_privilege(current_user,$1,'UPDATE') AS unrestricted_update,
 has_any_column_privilege(current_user,$1,'INSERT') AS can_insert,
 has_table_privilege(current_user,$1,'DELETE') AS can_delete,
 has_table_privilege(current_user,$1,'TRUNCATE') AS can_truncate,
 has_table_privilege(current_user,$1,'TRIGGER') AS can_trigger,
 (SELECT bool_and(has_column_privilege(current_user,$1,col,'UPDATE'))
  FROM unnest($2::text[]) col) AS allowed_update,
 (SELECT coalesce(bool_or(has_column_privilege(current_user,$1,attname,'UPDATE')),false)
  FROM pg_attribute WHERE attrelid=$1::regclass AND attnum>0 AND NOT attisdropped
  AND NOT attname=ANY($2::text[])) AS extra_update,
 (SELECT rolsuper OR rolcreaterole OR rolcreatedb OR rolbypassrls OR rolreplication
  FROM pg_roles WHERE rolname=current_user) AS elevated,
 (SELECT pg_has_role(current_user,relowner,'MEMBER') FROM pg_class
  WHERE oid=$1::regclass) AS owner_member`;

export async function verifyLabWorkerPrivileges(db,{env=process.env}={}){
 let role;
 try{
  const url=new URL(env.IA360_SUPERBRAIN_LAB_DATABASE_URL);
  role=decodeURIComponent(url.username);
  if(role!==expectedRole||url.pathname!=="/neondb")return false;
 }catch{return false;}
 if(!db||typeof db.query!=="function")return false;
 const r=await db.query(workerPrivilegeQuery,[table,updates,reads]);
 const a=r.rows?.[0];
 return a?.role===role&&a.login_role===role&&a.database_name==="neondb"&&a.branch_id===expectedBranch&&
  a.target_matches===true&&a.allowed_select===true&&a.unrestricted_select===false&&
  a.extra_select===false&&a.allowed_update===true&&
  a.unrestricted_update===false&&a.extra_update===false&&a.can_insert===false&&
  a.can_delete===false&&a.can_truncate===false&&a.can_trigger===false&&
  a.elevated===false&&a.owner_member===false;
}
