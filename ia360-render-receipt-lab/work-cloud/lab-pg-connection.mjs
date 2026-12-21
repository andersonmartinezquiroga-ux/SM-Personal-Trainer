/**
 * Cloud lab database connection factory. Never reads a production DATABASE_URL
 * or the restricted Radar SELECT-only reader credentials.
 * No package installation or connection occurs until explicitly invoked.
 */
export async function connectSuperbrainLab({env=process.env,loadPg=()=>import("pg")}={}){
 const url=env.IA360_SUPERBRAIN_LAB_DATABASE_URL;
 const expectedBranch=env.IA360_SUPERBRAIN_LAB_BRANCH;
 const pinnedHost="ep-raspy-shape-awjyv49z.c-12.us-east-1.aws.neon.tech";
 if(!url||expectedBranch!=="lab-kairos-admission-1612")throw Error("LAB_CONNECTION_NOT_CONFIGURED");
 let parsed;
 try{parsed=new URL(url);}catch{throw Error("INVALID_LAB_DATABASE_URL");}
 if(parsed.protocol!=="postgresql:"&&parsed.protocol!=="postgres:")throw Error("INVALID_LAB_DATABASE_URL");
 if(!parsed.hostname.endsWith(".neon.tech")||!parsed.username||!parsed.password||
    !parsed.pathname||parsed.pathname==="/")throw Error("INVALID_LAB_DATABASE_URL");
 if(parsed.hostname!==pinnedHost)throw Error("LAB_ENDPOINT_MISMATCH");
 if(parsed.searchParams.get("sslmode")==="disable")throw Error("TLS_REQUIRED");
 const mod=await loadPg();
 const Client=mod.Client??mod.default?.Client;
 if(typeof Client!=="function")throw Error("PG_DRIVER_UNAVAILABLE");
 const db=new Client({connectionString:url,ssl:{rejectUnauthorized:true},
  connectionTimeoutMillis:5000,statement_timeout:10000,
  application_name:"ia360_superbrain_lab_worker"});
 await db.connect();
 try{
  const r=await db.query("SELECT current_database() AS database_name, to_regclass('public.ia360_superbrain_tasks_lab') AS table_name");
  if(!r.rows?.[0]?.table_name)throw Error("LAB_TABLE_MISSING");
  return db;
 }catch(e){await db.end();throw e;}
}
