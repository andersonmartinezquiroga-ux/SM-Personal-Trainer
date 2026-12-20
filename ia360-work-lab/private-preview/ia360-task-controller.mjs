// Existing same-origin client and owner-scoped durable reference.
// No secrets, intent text, automatic polling, approval or automatic retry.
const UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const HEX=/^[a-f0-9]{64}$/;
const SPECIALISTS=new Set(['kairos','superbrain']);
const prefix='ia360-task-ref-v1:';
const stateFor=error=>error?.status===401||error?.status===403?'auth':error?.status===404?'not_found':error?.status===409?'conflict':'unavailable';
export function createTaskController({client,storage,makeUUID=()=>crypto.randomUUID()}){
 let scope=null,pending=null,revision=0;
 const visible=(state,extra={})=>({state,reference:pending?.id??null,specialist:pending?.specialist??null,...extra});
 function clear(){revision++;scope=null;pending=null}
 function load(owner){
  const raw=storage.getItem(prefix+owner);
  if(!raw)return null;
  let p;try{p=JSON.parse(raw)}catch{throw Error('INVALID_REFERENCE')}
  if(!UUID.test(p?.id)||!HEX.test(p?.hash)||!SPECIALISTS.has(p?.specialist))throw Error('INVALID_REFERENCE');
  return p;
 }
 async function reverify(ticket){
  const s=await client.session();
  if(ticket!==revision)return false;
  if(s.scope!==scope){clear();return false;}
  return true;
 }
 function verifiedTask(task){
  if(task?.id!==pending?.id)return visible('unavailable');
  if(task.status==='succeeded'&&typeof task.resultRef==='string'&&task.resultRef.trim())return visible('complete',{receipt:task.resultRef});
  if(task.status==='failed')return visible('failed');
  if(['queued','needs_approval','running'].includes(task.status))return visible(task.status==='running'?'running':'approval');
  return visible('unavailable');
 }
 return Object.freeze({
  disconnect:clear,
  async connect(){
   clear();const ticket=revision;
   try{
    const session=await client.session();
    if(ticket!==revision)return {state:'stale'};
    if(!HEX.test(session.scope))return visible('unavailable');
    scope=session.scope;pending=load(scope);
    return visible('ready');
   }catch(error){if(ticket!==revision)return {state:'stale'};clear();return visible(stateFor(error))}
  },
  async submit(intent,specialist,{retry=false}={}){
   const ticket=revision;
   if(!scope||!SPECIALISTS.has(specialist)||typeof intent!=='string'||!intent.trim()||intent.length>8000||
      (!!pending!==retry)||(pending&&pending.specialist!==specialist))return visible('invalid');
   try{
    if(!await reverify(ticket))return {state:'auth'};
    if(!pending){
     const ref={id:makeUUID(),hash:makeUUID().replaceAll('-','')+makeUUID().replaceAll('-',''),specialist};
     if(!UUID.test(ref.id)||!HEX.test(ref.hash))throw Error('INVALID_REFERENCE');
     // Persist first so a transport failure can never silently create a second ID.
     storage.setItem(prefix+scope,JSON.stringify(ref));
     pending=ref;
    }
    const task=await client.submit({id:pending.id,idempotencyHash:pending.hash,intent,specialist});
    if(ticket!==revision)return {state:'stale'};
    return verifiedTask(task);
   }catch(error){if(ticket!==revision)return {state:'stale'};const state=stateFor(error);if(state==='auth')clear();return visible(state)}
  },
  async receipt(){
   if(!scope||!pending)return visible('not_found');
   const ticket=revision;
   try{
    if(!await reverify(ticket))return {state:'auth'};
    const task=await client.receipt(pending.id);
    if(ticket!==revision)return {state:'stale'};
    return verifiedTask(task);
   }catch(error){if(ticket!==revision)return {state:'stale'};const state=stateFor(error);if(state==='auth')clear();return visible(state)}
  },
  async newReference(){
   // Allow replacement of the last reference only after a fresh terminal read.
   const v=await this.receipt();
   if(!['complete','failed'].includes(v.state)||!scope)return v;
   try{storage.removeItem(prefix+scope);pending=null;return visible('ready')}
   catch{return visible('unavailable')}
  }
 });
}
