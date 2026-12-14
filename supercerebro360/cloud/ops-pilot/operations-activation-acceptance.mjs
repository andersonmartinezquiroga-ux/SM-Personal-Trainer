// Laboratory acceptance only. Use evidence from a trusted, authenticated worker adapter.
// This module does not dispatch workers or authenticate input by itself.
export function checkBatch(batch, rows) {
  if (typeof batch?.id !== 'string' || !batch.id || !Number.isSafeInteger(batch.startedAt) ||
      !Number.isSafeInteger(batch.observedAt) || batch.observedAt < batch.startedAt ||
      !Array.isArray(batch.roster) || batch.roster.length !== 40) throw new TypeError('invalid_batch');
  const roster = new Map(batch.roster.map(r => [r.slot, r.worker]));
  if (roster.size !== 40 || new Set(roster.values()).size !== 40 ||
      [...roster].some(([slot, worker]) => !Number.isInteger(slot) || slot < 1 || slot > 40 ||
          typeof worker !== 'string' || worker.length < 1)) throw new TypeError('invalid_roster');
  if (!Array.isArray(rows) || rows.length > 40) throw new TypeError('invalid_evidence');
  const valid = new Map(), seenSlots = new Set(), receiptIds = new Set();
  for (const e of rows) {
    if (!e || !roster.has(e.slot) || seenSlots.has(e.slot)) throw new TypeError('ambiguous_slot');
    seenSlots.add(e.slot);
    if (e.source !== 'authorized_worker_runtime' || e.worker !== roster.get(e.slot) ||
        e.batch !== batch.id || !Number.isSafeInteger(e.startedAt) ||
        e.startedAt < batch.startedAt || e.startedAt > batch.observedAt ||
        typeof e.receipt !== 'string' || !e.receipt || !['running','completed','failed'].includes(e.state)) continue;
    if (receiptIds.has(e.receipt)) throw new TypeError('ambiguous_receipt');
    receiptIds.add(e.receipt);
    if (e.state !== 'running' && (!Number.isSafeInteger(e.finishedAt) ||
        e.finishedAt < e.startedAt || e.finishedAt > batch.observedAt)) continue;
    valid.set(e.slot,e.state);
  }
  const values=[...valid.values()];
  return { expected:40, started:valid.size, running:values.filter(s=>s==='running').length,
    completed:values.filter(s=>s==='completed').length, failed:values.filter(s=>s==='failed').length,
    unverified:40-valid.size, allStarted:valid.size===40, allRunning:values.every(s=>s==='running')&&valid.size===40 };
}
