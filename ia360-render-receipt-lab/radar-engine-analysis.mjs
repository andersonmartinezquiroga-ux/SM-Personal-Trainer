import {createHash} from "node:crypto";
import {execFile} from "node:child_process";
import {promisify} from "node:util";
import {mkdtemp,readFile,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {validRadarSummary} from "./radar-aggregate.mjs";
import {planFromMemory} from "./work-cloud/engine-kairos/planning-memory.mjs";
import {applyJournal} from "./work-cloud/engine-kairos/task-journal.mjs";
const run=promisify(execFile);
const hash=x=>createHash("sha256").update(x).digest("hex");
const tasks=["radar-analyze","radar-check"].map((id,i)=>({id,priority:100-i,dependsOn:i?["radar-analyze"]:[],authorized:true,costCop:0,mode:"local_compute"}));
const fresh=taskId=>({taskId,kind:"new",snapshot:null,locked:false});
function closed(taskId,proof){
 let state=null;
 for(const event of [{type:"prepare",expectedVersion:0},{type:"reserve",expectedVersion:1,attemptId:"attempt-"+taskId},{type:"complete",expectedVersion:2,attemptId:"attempt-"+taskId,proof}]){
  const r=applyJournal(state,{taskId,...event,eventId:event.type+"-"+taskId});
  if(!r.ok||r.replayed)throw Error("JOURNAL_INVALID");state=r.state;
 }
 return {entry:{taskId,kind:"persisted",snapshot:state,locked:false},verification:{taskId,attemptId:state.attemptId,proof}};
}
function plan(inventory,confirmations){
 const p=planFromMemory(tasks,inventory,confirmations);
 if(p.status!=="planned"||p.dispatchAuthorized!==false)throw Error("PLAN_DENIED");
 return p;
}
export function verifySnapshot(snapshot,now=Date.now()){
 const s=snapshot?.summary,stamp=snapshot?.captured_at;
 if(snapshot?.state!=="complete"||!validRadarSummary(s)||typeof stamp!=="string"||
  !Number.isFinite(Date.parse(stamp))||Date.parse(stamp)>now+60000||
  hash(JSON.stringify(s))!==snapshot.snapshot_sha256)throw Error("SNAPSHOT_UNVERIFIED");
 return s;
}
// No external dispatch, credentials, raw records, SQL writes or persisted cache.
export async function analyzeRadarSnapshot(snapshot,{clock=Date.now}={}){
 const s=verifySnapshot(snapshot,clock());
 const initial=plan(tasks.map(t=>fresh(t.id)),[]);
 if(initial.ready.join()!=="radar-analyze"||initial.waiting.join()!=="radar-check")throw Error("PLAN_INVALID");
 // Names are bounded by validRadarSummary's fixed vocabulary; no arbitrary CSV.
 const csv="estado,cantidad\n"+s.opportunity_statuses.map(x=>x.status+","+x.count).join("\n")+"\n";
 const folder=await mkdtemp(join(tmpdir(),"sjm-radar-analysis-"));
 try{
  const runner=fileURLToPath(new URL("./work-cloud/engine-sc360/run_report.py",import.meta.url));
  const {stdout}=await run("python3",["-B",runner,folder,csv],{cwd:folder,timeout:15000,maxBuffer:32768,
    env:{PATH:process.env.PATH??"/usr/bin:/bin",PYTHONNOUSERSITE:"1",PYTHONDONTWRITEBYTECODE:"1"}});
  const e=JSON.parse(stdout),raw=await readFile(join(folder,"data_report.json"));
  if(raw.length>10000||e.worker!=="work01"||e.engine!=="deterministic_csv"||e.sha256!==hash(raw)||e.bytes!==raw.length)throw Error("REPORT_UNVERIFIED");
  const report=JSON.parse(raw.toString("utf8")),count=report.columns?.find(x=>x.name==="cantidad");
  if(report.source_sha256!==hash(csv)||report.rows!==s.opportunity_statuses.length||report.external_verification!==false||
    report.method!=="local_csv_decimal"||(s.opportunity_statuses.length?count?.sum!==String(s.opportunities_total):s.opportunities_total!==0))throw Error("COUNT_MISMATCH");
  const analyzed=closed("radar-analyze",e.sha256),next=plan([analyzed.entry,fresh("radar-check")],[analyzed.verification]);
  if(next.ready.join()!=="radar-check"||next.closed.join()!=="radar-analyze")throw Error("PLAN_RELEASE_DENIED");
  const checked=closed("radar-check",hash(JSON.stringify([snapshot.snapshot_sha256,e.sha256,s.opportunities_total])));
  const final=plan([analyzed.entry,checked.entry],[analyzed.verification,checked.verification]);
  if(final.ready.length||final.waiting.length||final.closed.join()!=="radar-analyze,radar-check")throw Error("PLAN_NOT_CLOSED");
  const receipt={schema:"sjm-radar-analysis-v1",snapshot_sha256:snapshot.snapshot_sha256,captured_at:snapshot.captured_at,
   historical_records:s.historical_records,opportunities_total:s.opportunities_total,opportunity_statuses:s.opportunity_statuses,
   report_sha256:e.sha256,report,kairos:{closed:final.closed,dispatchAuthorized:false},
   scope:"aggregate_only",individual_receipts_verified:false,externalSubmission:false};
  return {state:"complete",receipt,analysis_sha256:hash(JSON.stringify(receipt))};
 }finally{await rm(folder,{recursive:true,force:true});}
}
