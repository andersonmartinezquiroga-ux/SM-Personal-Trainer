// Kairós lab: read-only planning from a complete, trusted inventory. The host must establish absence/locks, authenticate completion confirmations, and prevent rollback. Confirmation fields are not independently authenticated here. No dispatch, no production writes, no native admission.
import {planGraph} from './planning.mjs';
import {applyJournal} from './task-journal.mjs';
export function planFromMemory(tasks, inventory, verifiedCompletions){
 const blocked=reason=>({status:"blocked",reason,ready:[],dispatchAuthorized:false});
 if(!Array.isArray(tasks)||tasks.length>100||!Array.isArray(inventory)||inventory.length!==tasks.length||!Array.isArray(verifiedCompletions)||verifiedCompletions.length>tasks.length)return blocked("invalid_inventory");
 const ids=new Set(tasks.map(t=>t?.id));
 const states=[],seen=new Set(),confirmed=new Map();
 for(const v of verifiedCompletions){
  if(!v||!ids.has(v.taskId)||confirmed.has(v.taskId)||typeof v.attemptId!=="string"||typeof v.proof!=="string"||!/^[a-f0-9]{64}$/.test(v.proof))return blocked("invalid_confirmation");
  confirmed.set(v.taskId,v);
 }
 for(const entry of inventory){
  if(!entry||!ids.has(entry.taskId)||seen.has(entry.taskId)||entry.locked!==false)return blocked("incomplete_or_locked_inventory");
  seen.add(entry.taskId);
  if(entry.kind==="new"){
   if(entry.snapshot!==null||confirmed.has(entry.taskId))return blocked("inconsistent_new_task");
   continue;
  }
  if(entry.kind!=="persisted"||entry.snapshot?.taskId!==entry.taskId||!Array.isArray(entry.snapshot.events)||entry.snapshot.events.length<1||entry.snapshot.events.length>4)return blocked("invalid_snapshot");
  let reconstructed=null;
  for(const event of entry.snapshot.events){
   const r=applyJournal(reconstructed,event);
   if(!r.ok||r.replayed)return blocked("invalid_history");
   reconstructed=r.state;
  }
  if(reconstructed.taskId!==entry.taskId||JSON.stringify(reconstructed)!==JSON.stringify(entry.snapshot))return blocked("snapshot_mismatch");
  const verification=confirmed.get(entry.taskId);
  if(reconstructed.status==="completed"){
   if(!verification||verification.attemptId!==reconstructed.attemptId||verification.proof!==reconstructed.proof)return blocked("completion_not_confirmed");
  }else if(verification)return blocked("unexpected_confirmation");
  states.push(reconstructed);
 }
 return planGraph(tasks,states);
}
export function memoryPlanSelfTest(){
 const task=(id,priority=50,dependsOn=[])=>({id,priority,dependsOn,authorized:true,costCop:0,mode:"read_only"});
 const a=task("a"),b=task("b",90,["a"]),c=task("c",80);
 const n=taskId=>({taskId,kind:"new",snapshot:null,locked:false});
 const ev=(type,expectedVersion,eventId,extra={})=>({taskId:"a",type,expectedVersion,eventId,...extra});
 const prep=applyJournal(null,ev("prepare",0,"p")).state;
 const reserve=applyJournal(prep,ev("reserve",1,"r",{attemptId:"x"})).state;
 const uncertain=applyJournal(reserve,ev("uncertain",2,"u",{attemptId:"x"})).state;
 const proof="a".repeat(64);
 const done=applyJournal(reserve,ev("complete",2,"d",{attemptId:"x",proof})).state;
 const v={taskId:"a",attemptId:"x",proof};
 const stored=snapshot=>({taskId:"a",kind:"persisted",snapshot,locked:false});
 const plan=(i,vs=[])=>planFromMemory([a,b,c],[i,n("b"),n("c")],vs);
 const checks=[
 ["new order",plan(n("a")).ready.join()==="c,a"],
 ["dependency waits",plan(n("a")).waiting.join()==="b"],
 ["prepared resumes",plan(stored(prep)).ready.includes("a")],
 ["reserved quarantined",plan(stored(reserve)).reconcile.join()==="a"],
 ["uncertain quarantined",plan(stored(uncertain)).reconcile.join()==="a"],
 ["completed confirmed releases dependency",plan(stored(done),[v]).ready.join()==="b,c"],
 ["completed never ready",plan(stored(done),[v]).closed.join()==="a"],
 ["unverified completion denied",plan(stored(done)).reason==="completion_not_confirmed"],
 ["wrong attempt denied",plan(stored(done),[{...v,attemptId:"wrong"}]).reason==="completion_not_confirmed"],
 ["wrong digest denied",plan(stored(done),[{...v,proof:"b".repeat(64)}]).reason==="completion_not_confirmed"],
 ["unexpected confirmation denied",plan(stored(reserve),[v]).reason==="unexpected_confirmation"],
 ["locked state denied",plan({...stored(prep),locked:true}).status==="blocked"],
 ["missing state denied",planFromMemory([a,b,c],[n("a"),n("b")],[]).status==="blocked"],
 ["duplicate state denied",planFromMemory([a,b,c],[n("a"),n("a"),n("c")],[]).status==="blocked"],
 ["tampered status denied",plan(stored({...prep,status:"completed"})).reason==="snapshot_mismatch"],
 ["replayed history denied",plan(stored({...prep,events:[...prep.events,...prep.events]})).reason==="invalid_history"],
 ["false new denied",plan({...n("a"),snapshot:prep}).reason==="inconsistent_new_task"],
 ["no dispatch authority",plan(stored(done),[v]).dispatchAuthorized===false],
 ["paid task denied",planFromMemory([{...a,costCop:1}],[n("a")],[]).status==="blocked"]
 ];
 if(checks.some(x=>!x[1]))throw Error(JSON.stringify(checks));
 return checks.map(x=>x[0]);
}
