// Backend-only normalization of the existing worker -> order -> result link.
// The caller MUST supply native readback and runtime evidence obtained through
// the already-authorized server-side adapter. This module does not dispatch,
// authenticate, create chats, start turns, or expose receipts over HTTP.
import {checkBatch} from './operations-activation-acceptance.mjs';

const textId = x => typeof x === 'string' && x.length > 0 && x.trim() === x && x.length <= 512;
const epoch = x => Number.isSafeInteger(x) && x >= 0;
const digest = x => typeof x === 'string' && /^[a-f0-9]{64}$/.test(x);

function outcome(state, binding, observedAt, extra = {}) {
  return {
    state,
    slot: binding?.slot ?? null,
    worker: binding?.threadId ?? null,
    turnId: binding?.turnId ?? null,
    batch: binding?.batch ?? null,
    dispatchedAt: binding?.dispatchedAt ?? null,
    observedAt,
    receipt: null,
    ...extra
  };
}

export function normalizeWorkerReadback(binding, native, runtime, observedAt) {
  if (!binding || !Number.isInteger(binding.slot) || binding.slot < 1 || binding.slot > 40 ||
      ![binding.threadId,binding.turnId,binding.batch].every(textId) ||
      !epoch(binding.dispatchedAt) || !epoch(observedAt) || binding.dispatchedAt > observedAt)
    return outcome('invalid_binding', binding, observedAt);

  const turn = native?.latestTurn;
  if (native?.threadId !== binding.threadId || turn?.id !== binding.turnId)
    return outcome('unbound_readback', binding, observedAt);

  const receivedAt = turn.receivedAt ?? turn.createdAt;
  const quotaBlocked = turn.status === 'failed' &&
    (turn.errorCode === 'usage_limit' ||
      (typeof turn.error === 'string' && /you[’']ve hit your usage limit/i.test(turn.error)));

  if (quotaBlocked) {
    if (runtime != null || turn.startedAt != null || !epoch(receivedAt) ||
        receivedAt < binding.dispatchedAt || receivedAt > observedAt)
      return outcome('unverified_execution', binding, observedAt);
    return outcome('blocked_quota', binding, observedAt, {
      observation: {
        source: 'authorized_native_readback',
        state: 'blocked_quota',
        reason: 'usage_limit',
        nativeStatus: 'failed',
        worker: binding.threadId,
        slot: binding.slot,
        turnId: binding.turnId,
        batch: binding.batch,
        receivedAt
      }
    });
  }

  if (['queued','pending','accepted','created'].includes(turn.status)) {
    if (runtime != null || turn.startedAt != null || !epoch(receivedAt) ||
        receivedAt < binding.dispatchedAt || receivedAt > observedAt)
      return outcome('unverified_execution', binding, observedAt);
    return outcome('received', binding, observedAt, {
      receipt: {
        source: 'authorized_native_readback',
        worker: binding.threadId,
        slot: binding.slot,
        turnId: binding.turnId,
        batch: binding.batch,
        receipt: 'native:' + binding.turnId,
        state: 'received',
        receivedAt
      }
    });
  }

  const state = ['in_progress','inProgress'].includes(turn.status) ? 'running' :
    turn.status === 'complete' ? 'completed' : turn.status;
  if (!['running','completed','failed'].includes(state))
    return outcome('unverified_execution', binding, observedAt);

  if (!runtime || runtime.threadId !== binding.threadId || runtime.turnId !== binding.turnId ||
      runtime.batch !== binding.batch || !textId(runtime.receipt) ||
      !epoch(turn.startedAt) || !epoch(runtime.startedAt) ||
      turn.startedAt < binding.dispatchedAt || turn.startedAt > observedAt ||
      runtime.startedAt < turn.startedAt || runtime.startedAt > observedAt)
    return outcome('unverified_execution', binding, observedAt);

  if (runtime.state !== state)
    return outcome('unverified_execution', binding, observedAt);

  if (state === 'running') {
    if (runtime.finishedAt != null || turn.completedAt != null ||
        runtime.resultRef != null || runtime.resultDigest != null)
      return outcome('unverified_execution', binding, observedAt);
    return outcome('running', binding, observedAt, {
      receipt: {
        source: 'authorized_worker_runtime',
        worker: binding.threadId,
        slot: binding.slot,
        turnId: binding.turnId,
        batch: binding.batch,
        receipt: runtime.receipt,
        state,
        startedAt: runtime.startedAt
      }
    });
  }

  if (!textId(runtime.resultRef) || !digest(runtime.resultDigest) ||
      !epoch(turn.completedAt) || !epoch(runtime.finishedAt) ||
      runtime.finishedAt < runtime.startedAt || runtime.finishedAt > turn.completedAt ||
      turn.completedAt > observedAt)
    return outcome('unverified_execution', binding, observedAt);

  return outcome(state, binding, observedAt, {
    receipt: {
      source: 'authorized_worker_runtime',
      worker: binding.threadId,
      slot: binding.slot,
      turnId: binding.turnId,
      batch: binding.batch,
      receipt: runtime.receipt,
      state,
      startedAt: runtime.startedAt,
      finishedAt: runtime.finishedAt,
      resultRef: runtime.resultRef,
      resultDigest: runtime.resultDigest
    }
  });
}

export function summarizeWorkerBatch(batch, outcomes) {
  if (typeof batch?.id !== 'string' || !batch.id ||
      !epoch(batch.startedAt) || !epoch(batch.observedAt) || batch.observedAt < batch.startedAt ||
      !Array.isArray(batch.roster) || batch.roster.length !== 40)
    throw new TypeError('invalid_batch');

  const roster = new Map(batch.roster.map(row => [row?.slot,row?.worker]));
  if (roster.size !== 40 || new Set(roster.values()).size !== 40 ||
      [...roster].some(([slot,worker]) => !Number.isInteger(slot) || slot < 1 || slot > 40 || !textId(worker)))
    throw new TypeError('invalid_roster');
  if (!Array.isArray(outcomes) || outcomes.length > 40)
    throw new TypeError('invalid_evidence');

  const seen = new Set();
  const startedReceipts = [];
  const turns = new Set(), results = new Set(), ids = new Set();
  function unique(set,value,kind){
    if(set.has(value))throw new TypeError('ambiguous_'+kind);
    set.add(value);
  }
  let received = 0;
  let blockedQuota = 0;

  for (const item of outcomes) {
    if (!item || !Number.isInteger(item.slot) || seen.has(item.slot))
      throw new TypeError('ambiguous_slot');
    seen.add(item.slot);

    if (roster.get(item.slot) !== item.worker || item.batch !== batch.id ||
        !textId(item.turnId) || !epoch(item.dispatchedAt) ||
        item.dispatchedAt < batch.startedAt || item.dispatchedAt > batch.observedAt ||
        !epoch(item.observedAt) || item.observedAt < item.dispatchedAt ||
        item.observedAt > batch.observedAt)
      continue;

    unique(turns,item.turnId,'turn');
    if (item.state === 'received') {
      const r = item.receipt;
      if (r?.source === 'authorized_native_readback' && r.state === 'received' &&
          r.worker === item.worker && r.slot === item.slot && r.turnId === item.turnId &&
          r.batch === batch.id && textId(r.receipt) && epoch(r.receivedAt) &&
          r.receivedAt >= item.dispatchedAt && r.receivedAt <= item.observedAt) {
        unique(ids,r.receipt,'receipt');
        received++;
      }
      continue;
    }

    if (item.state === 'blocked_quota') {
      const o = item.observation;
      if (item.receipt === null && o?.source === 'authorized_native_readback' &&
          o.state === 'blocked_quota' && o.reason === 'usage_limit' &&
          o.nativeStatus === 'failed' && o.worker === item.worker && o.slot === item.slot &&
          o.turnId === item.turnId && o.batch === batch.id && epoch(o.receivedAt) &&
          o.receivedAt >= item.dispatchedAt && o.receivedAt <= item.observedAt)
        blockedQuota++;
      continue;
    }

    if (['running','completed','failed'].includes(item.state)) {
      const r = item.receipt;
      if (r?.source === 'authorized_worker_runtime' && r.state === item.state &&
          r.worker === item.worker && r.slot === item.slot && r.turnId === item.turnId &&
          r.batch === batch.id && textId(r.receipt)) {
        // The global observation window cannot validate an individual turn.
        if (!epoch(r.startedAt) || r.startedAt < item.dispatchedAt ||
            r.startedAt > item.observedAt) continue;
        if (item.state === 'running') {
          if (r.finishedAt != null || r.resultRef != null || r.resultDigest != null) continue;
        } else {
          if (!epoch(r.finishedAt) || r.finishedAt < r.startedAt ||
              r.finishedAt > item.observedAt || !textId(r.resultRef) ||
              !digest(r.resultDigest)) continue;
          unique(results,r.resultRef,'result');
        }
        unique(ids,r.receipt,'receipt');
        startedReceipts.push(r);
      }
    }
  }

  const started = checkBatch(batch, startedReceipts);
  const startedCount = started.started;
  return {
    expected: 40,
    received,
    started: startedCount,
    running: started.running,
    completed: started.completed,
    failed: started.failed,
    blockedQuota,
    unverified: 40 - received - startedCount - blockedQuota,
    allStarted: startedCount === 40,
    allRunning: started.allRunning,
    allCompleted: started.completed === 40,
    massStartEnabled: false
  };
}

