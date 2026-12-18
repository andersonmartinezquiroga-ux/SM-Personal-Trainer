import {SuperbrainQueue} from "./superbrain-queue.mjs";
import {postgresSuperbrainStore} from "./postgres-store.mjs";
import {runLabWorkerTick} from "./lab-worker-tick.mjs";

/**
 * Synthetic-only end-to-end acceptance, using an injected lab DB and reviewed
 * handler. The caller is responsible for transaction isolation/cleanup.
 * Never dispatches a real user task or a third-party submission.
 */
export async function runSyntheticAcceptance({db,ownerId="synthetic-acceptance",
 idempotencyKey="synthetic-acceptance-once",intent="synthetic kairos health check",
 handlers,workerId="synthetic-acceptance-worker"}={}){
 if(!db||typeof db.query!=="function")throw Error("DB_CLIENT_REQUIRED");
 if(!handlers||typeof handlers!=="object"||typeof handlers.kairos!=="function")
  throw Error("SYNTHETIC_HANDLER_REQUIRED");
 if(typeof ownerId!=="string"||!ownerId.startsWith("synthetic-"))throw Error("SYNTHETIC_OWNER_REQUIRED");
 if(typeof intent!=="string"||!intent.startsWith("synthetic ")||!intent.toLowerCase().includes("kairos"))
  throw Error("SYNTHETIC_INTENT_REQUIRED");
 if(typeof idempotencyKey!=="string"||!idempotencyKey.startsWith("synthetic-"))
  throw Error("SYNTHETIC_IDEMPOTENCY_REQUIRED");
 const queue=new SuperbrainQueue(postgresSuperbrainStore(db));
 const submitted=await queue.submit({ownerId,intent,idempotencyKey});
 const repeated=await queue.submit({ownerId,intent,idempotencyKey});
 if(submitted.id!==repeated.id)throw Error("IDEMPOTENCY_FAILED");
 const before=await queue.status(ownerId,submitted.id);
 if(before?.status!=="queued")throw Error("SYNTHETIC_TASK_NOT_QUEUED");
 // The generic worker can claim unrelated queued tasks. Never invoke it from
 // synthetic acceptance until a database-enforced task-id claim scope exists.
 throw Error("SYNTHETIC_CLAIM_SCOPE_NOT_IMPLEMENTED");
 const tick=await runLabWorkerTick({db,handlers,workerId,maxTasks:1});
 const after=await queue.status(ownerId,submitted.id);
 if(after?.status!=="succeeded"||!after.resultRef)
  throw Error("SYNTHETIC_RECEIPT_MISSING");
 if(tick.processed!==1)throw Error("SYNTHETIC_TICK_FAILED");
 return {id:submitted.id,idempotent:true,before:before?.status,
  after:after.status,receiptPresent:true};
}
