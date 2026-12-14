// Backend only: all arguments are trusted server readings, never HTTP body or chat text.
// runtime is independently authenticated structured evidence. Native times are epoch seconds.
export function normalizeWorkerReadback(binding, native, runtime, observedAt) {
  const id = x => typeof x === 'string' && x.length > 0 && x.trim() === x;
  const time = x => Number.isSafeInteger(x) && x >= 0;
  const result = (state, receipt = null) => ({state, receipt});
  if (!binding || !Number.isInteger(binding.slot) || binding.slot < 1 ||
      binding.slot > 40 || ![binding.threadId,binding.turnId,binding.batch].every(id) ||
      !time(binding.dispatchedAt) || !time(observedAt) || binding.dispatchedAt > observedAt)
    return result('invalid_binding');
  const t = native?.latestTurn;
  if (native?.threadId !== binding.threadId || t?.id !== binding.turnId)
    return result('unbound_readback');
  if (t.status === 'failed' && (t.errorCode === 'usage_limit' ||
      typeof t.error === 'string' && /you[’']ve hit your usage limit/i.test(t.error)))
    return result('blocked_quota');
  if (!runtime || runtime.threadId !== binding.threadId || runtime.turnId !== binding.turnId ||
      runtime.batch !== binding.batch || !id(runtime.receipt) ||
      !time(t.startedAt) || !time(runtime.startedAt) ||
      t.startedAt < binding.dispatchedAt || runtime.startedAt < t.startedAt ||
      runtime.startedAt > observedAt)
    return result('unverified_execution');
  const state = ['in_progress','inProgress'].includes(t.status) ? 'running' : t.status;
  if (!['running','completed','failed'].includes(state) || runtime.state !== state)
    return result('unverified_execution');
  if (state === 'running' && (runtime.finishedAt != null || t.completedAt != null))
    return result('unverified_execution');
  const receipt = {source:'authorized_worker_runtime',worker:binding.threadId,
    slot:binding.slot,batch:binding.batch,receipt:runtime.receipt,state,startedAt:runtime.startedAt};
  if (state !== 'running') {
    if (!id(runtime.resultRef) || !time(t.completedAt) || !time(runtime.finishedAt) ||
        runtime.finishedAt < runtime.startedAt || runtime.finishedAt > t.completedAt ||
        t.completedAt > observedAt) return result('unverified_execution');
    receipt.finishedAt = runtime.finishedAt;
  }
  return result(state,receipt);
}
