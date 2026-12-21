import {execFile} from "node:child_process";
import {promisify} from "node:util";
import {mkdtemp,readFile,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {createHash} from "node:crypto";
import {planFromMemory} from "./engine-kairos/planning-memory.mjs";
import {applyJournal} from "./engine-kairos/task-journal.mjs";

const exec=promisify(execFile);
const hash=v=>createHash("sha256").update(v).digest("hex");
export const jointOwner="synthetic-workcloud-joint-20261221";
export const jointIntent="synthetic kairos sc360 data report joint v1";
const csv="region,referencias,acuses\nlatam,12,2\neuropa,8,1\nasia,5,0\nafrica,3,1\n";
const newEntry=taskId=>({taskId,kind:"new",snapshot:null,locked:false});
const tasks=["csv-analysis","receipt-check"].map((id,i)=>({id,priority:100-i,dependsOn:i?["csv-analysis"]:[],authorized:true,costCop:0,mode:"local_compute"}));
function completed(taskId,proof){
 let state=null;
 for(const event of [
  {type:"prepare",expectedVersion:0,eventId:"prepare-"+taskId},
  {type:"reserve",expectedVersion:1,eventId:"reserve-"+taskId,attemptId:"attempt-"+taskId},
  {type:"complete",expectedVersion:2,eventId:"complete-"+taskId,attemptId:"attempt-"+taskId,proof}
 ]){
  const r=applyJournal(state,{taskId,...event});
  if(!r.ok||r.replayed)throw Error("INVALID_JOURNAL");
  state=r.state;
 }
 return {entry:{taskId,kind:"persisted",snapshot:state,locked:false},verification:{taskId,attemptId:state.attemptId,proof}};
}
function plan(inventory,confirmations){
 const r=planFromMemory(tasks,inventory,confirmations);
 if(r.status!=="planned"||r.dispatchAuthorized!==false)throw Error("KAIRÓS_PLAN_DENIED");
 return r;
}
export function encodeJointReceipt(payload){
 const raw=Buffer.from(JSON.stringify(payload),"utf8");
 if(raw.length>12000)throw Error("RECEIPT_TOO_LARGE");
 return "sjm-inline-v1:"+hash(raw)+":"+raw.toString("base64url");
}
export function decodeJointReceipt(ref,id,ownerId){
 if(typeof ref!=="string"||ref.length>16500)throw Error("INVALID_RECEIPT");
 const m=/^sjm-inline-v1:([a-f0-9]{64}):([A-Za-z0-9_-]+)$/.exec(ref);
 if(!m)throw Error("INVALID_RECEIPT");
 const raw=Buffer.from(m[2],"base64url");
 if(raw.length>12000||raw.toString("base64url")!==m[2]||hash(raw)!==m[1])throw Error("RECEIPT_INTEGRITY");
 const data=JSON.parse(raw.toString("utf8"));
 if(data.taskId!==id||data.ownerId!==ownerId||data.synthetic!==true||data.externalSubmission!==false)throw Error("RECEIPT_SCOPE");
 return data;
}
export async function runJointEngines({id,ownerId,intent,valid=()=>true}){
 if(typeof id!=="string"||ownerId!==jointOwner||intent!==jointIntent||!valid())throw Error("JOINT_SCOPE_DENIED");
 const initial=plan(tasks.map(t=>newEntry(t.id)),[]);
 if(initial.ready.join()!=="csv-analysis"||initial.waiting.join()!=="receipt-check")throw Error("INVALID_INITIAL_PLAN");
 const folder=await mkdtemp(join(tmpdir(),"sjm-work-report-"));
 try{
  if(!valid())throw Error("EXPIRED");
  // No user-controlled executable, shell, input file, URL or inherited secrets.
  const runner=fileURLToPath(new URL("./engine-sc360/run_report.py",import.meta.url));
  const {stdout}=await exec("python3",["-B",runner,folder,csv],{
   cwd:folder,timeout:15000,maxBuffer:32768,env:{PATH:process.env.PATH??"/usr/bin:/bin",PYTHONNOUSERSITE:"1",PYTHONDONTWRITEBYTECODE:"1"}
  });
  if(!valid())throw Error("EXPIRED");
  const evidence=JSON.parse(stdout);
  const raw=await readFile(join(folder,"data_report.json"));
  if(raw.length>10000||evidence.engine!=="deterministic_csv"||evidence.worker!=="work01"||
    evidence.bytes!==raw.length||evidence.sha256!==hash(raw))throw Error("ENGINE_RECEIPT_INVALID");
  const report=JSON.parse(raw.toString("utf8"));
  if(report.source_sha256!==hash(csv)||report.rows!==4||report.method!=="local_csv_decimal"||
     report.external_verification!==false||report.columns?.find(x=>x.name==="referencias")?.sum!=="28"||
     report.columns?.find(x=>x.name==="acuses")?.sum!=="4")throw Error("ENGINE_RESULT_INVALID");
  const analysis=completed("csv-analysis",evidence.sha256);
  const after=plan([analysis.entry,newEntry("receipt-check")],[analysis.verification]);
  if(after.ready.join()!=="receipt-check"||after.closed.join()!=="csv-analysis")throw Error("KAIRÓS_RELEASE_DENIED");
  const checked=completed("receipt-check",hash(JSON.stringify({id,ownerId,reportSha256:evidence.sha256})));
  const final=plan([analysis.entry,checked.entry],[analysis.verification,checked.verification]);
  if(final.ready.length||final.waiting.length||final.closed.join()!=="csv-analysis,receipt-check")throw Error("KAIRÓS_NOT_COMPLETE");
  const data={schema:"sjm-joint-engine-v1",taskId:id,ownerId,synthetic:true,externalSubmission:false,
   kairos:{source:"5ee86553c7ec8e5807f9617a0af1b505fa0208da",initial:initial.ready,dependencyReleased:after.ready,closed:final.closed,dispatchAuthorized:final.dispatchAuthorized},
   superbrain:{engine:evidence.engine,sourceBlob:"4b44fb941ed36994bda36e7aed636f4d6ce9c491",reportSha256:evidence.sha256,report}};
  const ref=encodeJointReceipt(data);
  if(decodeJointReceipt(ref,id,ownerId).superbrain.reportSha256!==evidence.sha256||!valid())throw Error("RECEIPT_VALIDATION_FAILED");
  return {resultRef:ref};
 }finally{await rm(folder,{recursive:true,force:true});}
}
