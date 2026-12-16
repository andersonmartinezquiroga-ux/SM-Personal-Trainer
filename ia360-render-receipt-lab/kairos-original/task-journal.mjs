// Laboratory journal reducer, not a persistent database or execution permission.
// Trusted host must validate loaded state, authenticate proof externally, atomically compare-and-swap version, and commit reservation before any dispatch. Never retry uncertain operations. A digest alone is not proof of external completion.
export function applyJournal(current,event){
  const fail=reason=>({ok:false,reason,state:current??null});
  const token=s=>typeof s==='string'&&/^[A-Za-z0-9._:-]{1,128}$/.test(s);
  const digest=s=>typeof s==='string'&&/^[a-f0-9]{64}$/.test(s);
  if(!event||!token(event.taskId)||!token(event.eventId)||!Number.isSafeInteger(event.expectedVersion)||event.expectedVersion<0)return fail('invalid_event');
  if(current!==null&&(!current||current.taskId!==event.taskId||!Number.isSafeInteger(current.version)||!Array.isArray(current.events)))return fail('invalid_state');
  // Canonicalize only known fields; no user content or arbitrary model output is persisted.
  const e={taskId:event.taskId,eventId:event.eventId,expectedVersion:event.expectedVersion,type:event.type,attemptId:event.attemptId??null,proof:event.proof??null};
  if(!['prepare','reserve','complete','uncertain','cancel_prepared','confirm_completed'].includes(e.type)||(e.attemptId!==null&&!token(e.attemptId))||(e.proof!==null&&!digest(e.proof)))return fail('invalid_event');
  const old=current?.events.find(x=>x.eventId===e.eventId);
  if(old)return JSON.stringify(old)===JSON.stringify(e)?{ok:true,replayed:true,state:current}:fail('event_id_conflict');
  if((current?.version??0)!==e.expectedVersion)return fail('version_conflict');
  let status,attemptId=current?.attemptId??null,proof=null;
  switch(e.type){
    case 'prepare':
      if(current||e.attemptId!==null||e.proof!==null)return fail('transition_denied');
      status='prepared';break;
    case 'reserve':
      if(current?.status!=='prepared'||!e.attemptId||e.proof!==null)return fail('transition_denied');
      status='reserved';attemptId=e.attemptId;break;
    case 'complete':
    case 'confirm_completed':
      if(current?.status!==(e.type==='complete'?'reserved':'uncertain')||!attemptId||e.attemptId!==attemptId||!e.proof)return fail('transition_denied');
      status='completed';proof=e.proof;break;
    case 'uncertain':
      if(current?.status!=='reserved'||!attemptId||e.attemptId!==attemptId||e.proof!==null)return fail('transition_denied');
      status='uncertain';break;
    case 'cancel_prepared':
      if(current?.status!=='prepared'||e.attemptId!==null||e.proof!==null)return fail('transition_denied');
      status='cancelled';break;
  }
  return {ok:true,replayed:false,state:{taskId:e.taskId,version:e.expectedVersion+1,status,attemptId,proof,events:[...(current?.events??[]),e]}};
}
export function recoveryDecision(state){
  if(state?.status==='prepared')return 'resume_planning_only';
  if(state?.status==='reserved'||state?.status==='uncertain')return 'reconcile_no_retry';
  if(state?.status==='completed'||state?.status==='cancelled')return 'closed_no_retry';
  return 'blocked_unknown';
}
export function journalSelfTest(){
  const taskId='job-1',proof='a'.repeat(64);
  const e=(type,expectedVersion,eventId,extra={})=>({taskId,type,expectedVersion,eventId,...extra});
  const p=e('prepare',0,'p'),r=e('reserve',1,'r',{attemptId:'a1'}),u=e('uncertain',2,'u',{attemptId:'a1'}),c=e('complete',2,'c',{attemptId:'a1',proof}),q=e('confirm_completed',3,'q',{attemptId:'a1',proof});
  const prep=applyJournal(null,p).state,res=applyJournal(prep,r).state,unc=applyJournal(res,u).state,done=applyJournal(res,c).state,reconciled=applyJournal(unc,q).state;
  const checks=[
   ['prepare',prep.status==='prepared'&&prep.version===1],
   ['resume planning only',recoveryDecision(prep)==='resume_planning_only'],
   ['reserve binds attempt',res.status==='reserved'&&res.attemptId==='a1'],
   ['reserved after crash blocked',recoveryDecision(res)==='reconcile_no_retry'],
   ['uncertain blocked',recoveryDecision(unc)==='reconcile_no_retry'],
   ['verified completion',done.status==='completed'&&done.proof===proof],
   ['reconciliation',reconciled.status==='completed'&&reconciled.version===4],
   ['completed closed',recoveryDecision(done)==='closed_no_retry'],
   ['exact replay no mutation',applyJournal(done,r).replayed===true&&applyJournal(done,r).state===done],
   ['changed event conflicts',applyJournal(res,{...r,attemptId:'a2'}).reason==='event_id_conflict'],
   ['version conflict',applyJournal(res,e('reserve',1,'r2',{attemptId:'a2'})).reason==='version_conflict'],
   ['second reserve denied',!applyJournal(res,e('reserve',2,'r2',{attemptId:'a2'})).ok],
   ['uncertain retry denied',!applyJournal(unc,e('reserve',3,'r2',{attemptId:'a2'})).ok],
   ['completion retry denied',!applyJournal(done,e('reserve',3,'r2',{attemptId:'a2'})).ok],
   ['wrong attempt denied',!applyJournal(res,{...c,attemptId:'a2'}).ok],
   ['missing proof denied',!applyJournal(res,{...c,proof:null}).ok],
   ['invalid proof denied',!applyJournal(res,{...c,proof:'unverified'}).ok],
   ['cross task denied',!applyJournal(res,{...c,taskId:'job-2'}).ok],
   ['cancel pre-reservation',applyJournal(prep,e('cancel_prepared',1,'cancel')).state.status==='cancelled'],
   ['cancel after reservation denied',!applyJournal(res,e('cancel_prepared',2,'cancel')).ok],
   ['unknown state blocked',recoveryDecision(null)==='blocked_unknown'],
   ['user text omitted',!JSON.stringify(applyJournal(null,{...p,userText:'SECRET'}).state).includes('SECRET')],
   ['input unchanged',prep.events.length===1&&prep.status==='prepared']
  ];
  if(checks.some(x=>!x[1]))throw Error(JSON.stringify(checks));
  return checks.map(x=>x[0]);
}
