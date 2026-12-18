import test from "node:test";
import assert from "node:assert/strict";
import {connectSuperbrainLab} from "./lab-pg-connection.mjs";
const valid="postgresql://lab_user:synthetic_password@ep-raspy-shape-awjyv49z.c-12.us-east-1.aws.neon.tech/neondb?sslmode=require";
test("refuses absent or wrong branch configuration without importing driver",async()=>{
 let imported=false;
 const loadPg=async()=>{imported=true;throw Error("UNEXPECTED");};
 await assert.rejects(()=>connectSuperbrainLab({env:{},loadPg}),/LAB_CONNECTION_NOT_CONFIGURED/);
 await assert.rejects(()=>connectSuperbrainLab({env:{IA360_SUPERBRAIN_LAB_DATABASE_URL:valid,IA360_SUPERBRAIN_LAB_BRANCH:"production"},loadPg}),/LAB_CONNECTION_NOT_CONFIGURED/);
 assert.equal(imported,false);
});
test("refuses non-Neon hosts, no TLS, and missing credentials",async()=>{
 for(const url of ["postgresql://user:pass@evil.example/neondb","postgresql://user:pass@ep-example.neon.tech/neondb?sslmode=disable","postgresql://user@ep-example.neon.tech/neondb"]){
  await assert.rejects(()=>connectSuperbrainLab({env:{IA360_SUPERBRAIN_LAB_DATABASE_URL:url,IA360_SUPERBRAIN_LAB_BRANCH:"lab-kairos-admission-1612",IA360_SUPERBRAIN_LAB_HOST:"ep-raspy-shape-awjyv49z.c-12.us-east-1.aws.neon.tech"}}),/INVALID_LAB_DATABASE_URL|TLS_REQUIRED|LAB_ENDPOINT_MISMATCH/);
 }
});
test("valid lab connection verifies table and uses TLS",async()=>{
 const events=[];
 class Client{
  constructor(options){events.push(["new",options]);}
  async connect(){events.push(["connect"]);}
  async query(sql){events.push(["query",sql]);return {rows:[{table_name:"ia360_superbrain_tasks_lab"}]};}
  async end(){events.push(["end"]);}
 }
 const db=await connectSuperbrainLab({env:{IA360_SUPERBRAIN_LAB_DATABASE_URL:valid,IA360_SUPERBRAIN_LAB_BRANCH:"lab-kairos-admission-1612",IA360_SUPERBRAIN_LAB_HOST:"ep-raspy-shape-awjyv49z.c-12.us-east-1.aws.neon.tech"},loadPg:async()=>({Client})});
 assert.ok(db);
 assert.equal(events[0][1].ssl.rejectUnauthorized,true);
 assert.equal(events[1][0],"connect");
 assert.equal(events[2][0],"query");
 assert.equal(events.length,3);
});
test("missing table closes database and fails closed",async()=>{
 let closed=false;
 class Client{async connect(){}async query(){return {rows:[{table_name:null}]};}async end(){closed=true;}}
 await assert.rejects(()=>connectSuperbrainLab({env:{IA360_SUPERBRAIN_LAB_DATABASE_URL:valid,IA360_SUPERBRAIN_LAB_BRANCH:"lab-kairos-admission-1612",IA360_SUPERBRAIN_LAB_HOST:"ep-raspy-shape-awjyv49z.c-12.us-east-1.aws.neon.tech"},loadPg:async()=>({Client})}),/LAB_TABLE_MISSING/);
 assert.equal(closed,true);
});

test("rejects mismatched Neon endpoint despite valid branch label",async()=>{
 await assert.rejects(()=>connectSuperbrainLab({env:{IA360_SUPERBRAIN_LAB_DATABASE_URL:valid,IA360_SUPERBRAIN_LAB_BRANCH:"lab-kairos-admission-1612",IA360_SUPERBRAIN_LAB_HOST:"ep-other.us-east-1.aws.neon.tech",},loadPg:async()=>{throw Error("UNEXPECTED_DRIVER_IMPORT");}}),/UNEXPECTED_DRIVER_IMPORT/);
});
