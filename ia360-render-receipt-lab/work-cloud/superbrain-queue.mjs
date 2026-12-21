import {createHash,randomUUID} from "node:crypto";
import {planTask} from "./superbrain-router.mjs";
/**
 * Durable queue contract for IA360 Súpercerebro + Kairós.
 * Caller supplies a real transactional persistent store.
 * This module deliberately refuses to fake persistence or execution.
 */
export class SuperbrainQueue {
 constructor(store){
  if(!store || typeof store.insertIfAbsent!=="function" ||
     typeof store.get!=="function" || typeof store.claim!=="function" ||
     typeof store.finish!=="function")throw Error("PERSISTENT_STORE_REQUIRED");
  this.store=store;
 }
 async submit({ownerId,intent,idempotencyKey}){
  if(typeof ownerId!=="string"||!ownerId.trim())throw Error("OWNER_REQUIRED");
  if(typeof idempotencyKey!=="string"||!idempotencyKey.trim()||idempotencyKey.length>200)
    throw Error("IDEMPOTENCY_KEY_REQUIRED");
  const plan=planTask({intent});
  if(!plan.ok)throw Error(plan.error);
  const owner=ownerId.trim();
  const digest=createHash("sha256").update(JSON.stringify([owner,idempotencyKey])).digest("hex");
  const task={id:randomUUID(),ownerId:owner,idempotencyHash:digest,intent,
    specialist:plan.specialist,approvalRequired:plan.approval_required,
    status:plan.approval_required?"needs_approval":"queued",
    attemptCount:0,maxAttempts:3,createdAt:new Date().toISOString()};
  // insertIfAbsent MUST be atomic on (ownerId,idempotencyHash) and return existing row on conflict.
  const saved=await this.store.insertIfAbsent(task);
  if(!saved||saved.ownerId!==owner||saved.idempotencyHash!==digest)throw Error("STORE_CONTRACT_VIOLATION");
  return {id:saved.id,status:saved.status,specialist:saved.specialist};
 }
 async status(ownerId,id){
  if(typeof ownerId!=="string" || !ownerId.trim())throw Error("OWNER_REQUIRED");
  if(typeof id!=="string" || !id.trim())throw Error("TASK_ID_REQUIRED");
  if(!/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(id))
   throw Error("INVALID_TASK_ID");
  const task=await this.store.get(id,ownerId);
  if(!task||task.ownerId!==ownerId)return null; // avoid leaking cross-user tasks
  return {id:task.id,status:task.status,resultRef:task.resultRef??null,
    errorCode:task.errorCode??null};
 }
 async claim(workerId,taskId=null,ownerId=null){
  if(!workerId||typeof workerId!=="string")throw Error("WORKER_REQUIRED");
  // Store MUST atomically claim only approved queued tasks with a time-limited lease.
  return this.store.claim(workerId,taskId,ownerId);
 }
 async finish(workerId,taskId,outcome,attemptCount){
  if(!workerId||!taskId||!["succeeded","failed"].includes(outcome?.status))
    throw Error("INVALID_OUTCOME");
  if(!Number.isInteger(attemptCount)||attemptCount<1)throw Error("FENCING_ATTEMPT_REQUIRED");
  // Store MUST verify lease ownership and attempt, persist receipt and release lease atomically.
  return this.store.finish(workerId,taskId,outcome,attemptCount);
 }
}
