// Server only. rpc must be a trusted, authenticated and correlated Codex
// transport. Never obtain the binding or this callback from browser input.
// Seconds throughout. No content retrieval, dispatch or completion certificate.
const unverified=Object.freeze({state:'readback_required',resultVerified:false,massStartEnabled:false});
const id=x=>typeof x==='string'&&x.length>0&&x.length<=512&&x.trim()===x;
const epoch=x=>Number.isSafeInteger(x)&&x>=0;
export async function readExactTurn(binding,rpc,observedAt){
 try{
  const {threadId,turnId,dispatchedAt}=binding;
  if(!id(threadId)||!id(turnId)||!epoch(dispatchedAt)||!epoch(observedAt)||
     observedAt<dispatchedAt||typeof rpc!=='function')return unverified;
  let cursor,match;
  const cursors=new Set();
  for(let page=0;page<4;page++){
   const params={threadId,itemsView:'notLoaded',limit:25,sortDirection:'desc'};
   if(cursor)params.cursor=cursor;
   const result=await rpc('thread/turns/list',params);
   if(!Array.isArray(result?.data)||result.data.length>25||!Object.hasOwn(result,'nextCursor'))return unverified;
   for(const turn of result.data){
    if(!id(turn.id)||turn.itemsView!=='notLoaded'||!Array.isArray(turn.items)||turn.items.length)return unverified;
    if(turn.id!==turnId)continue;
    if(match||!epoch(turn.startedAt)||turn.startedAt<dispatchedAt||turn.startedAt>observedAt||
       turn.error!=null||!['inProgress','completed'].includes(turn.status))return unverified;
    const complete=turn.status==='completed';
    if(complete?(!epoch(turn.completedAt)||turn.completedAt<turn.startedAt||
       turn.completedAt>observedAt):turn.completedAt!=null)return unverified;
    match=Object.freeze({state:complete?'turn_completed':'turn_running',startedAt:turn.startedAt,
      completedAt:turn.completedAt??null,resultVerified:false,massStartEnabled:false});
   }
   if(result.nextCursor===null)return match??unverified;
   cursor=result.nextCursor;
   if(!id(cursor)||cursors.has(cursor))return unverified;
   cursors.add(cursor);
  }
 }catch{/* Do not propagate provider errors or paths. */}
 return unverified;
}
