// Private server boundary. Only a server-side platform adapter may supply
// readOwnerSession/readHeld. Do not construct either result from browser input.
// Does not expose an endpoint, create/claim a row, send, or certify execution.
const key = /^sjm-ops40-panel-pilot-v1-(?:[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}-){1}[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/;
const MAX_AGE = 5 * 60_000;
const allowed = s => typeof s === 'string' && s.length > 0 && s.length <= 256 && s.trim() === s;
export async function verifyOwnerPanelOrder(request, policy, host) {
  const denied = Object.freeze({state:'not_authorized', grant:null});
  try {
    const started = performance.now();
    const {origin, owner, audience, panel, target, batch, nowMs} = policy;
    // Snapshot primitive policy fields before any asynchronous host lookup.
    const {threadId, slot} = target ?? {};
    const currentMs = () => nowMs + Math.ceil(performance.now() - started);
    const {readOwnerSession, readHeld} = host;
    if (![origin, owner, audience, panel, threadId, batch].every(allowed) ||
        new URL(origin).origin !== origin || new URL(origin).protocol !== 'https:' ||
        !Number.isSafeInteger(nowMs) || !Number.isInteger(slot) ||
        slot < 1 || slot > 40 ||
        typeof readOwnerSession !== 'function' || typeof readHeld !== 'function') return denied;
    if (request.method !== 'POST' || request.origin !== origin ||
        !request.body || Object.keys(request.body).length !== 1 ||
        !Object.hasOwn(request.body, 'requestKey') ||
        typeof request.body.requestKey !== 'string' || !key.test(request.body.requestKey)) return denied;
    const requestKey = request.body.requestKey;
    const s = await readOwnerSession();
    if (s?.authenticated !== true || s.subject !== owner || s.audience !== audience ||
        s.panel !== panel || s.kind !== 'owner_session' || !allowed(s.sessionId) ||
        !Number.isSafeInteger(s.expiresAtMs) || s.expiresAtMs <= currentMs()) return denied;
    const {sessionId, expiresAtMs} = s;
    const row = await readHeld(requestKey, sessionId);
    const checkedAtMs = currentMs();
    if (!Number.isSafeInteger(checkedAtMs) || expiresAtMs <= checkedAtMs) return denied;
    if (row?.requestKey !== requestKey || !Number.isSafeInteger(row.commandId) || row.commandId < 1 ||
        row.owner !== owner || row.panel !== panel || row.sessionId !== sessionId ||
        row.targetSlot !== slot || row.status !== 'needs_authorization' ||
        row.intent !== 'ops40_panel_pilot_v1' || row.explicitClick !== true ||
        row.costCOP !== 0 || row.externalAction !== false || row.paused !== false ||
        row.hasPriorAttempt !== false || !Number.isSafeInteger(row.requestedAtMs) ||
        row.requestedAtMs > nowMs || checkedAtMs - row.requestedAtMs > MAX_AGE) return denied;
    // The caller still has to perform the existing atomic reservation and
    // recheck authority immediately before send. This result alone sends nothing.
    const grant = Object.freeze({approved:true, ownerAuthenticated:true, existingWorker:true,
      paused:false, costCOP:0, externalAction:false, pilotCap:1, massStartEnabled:false,
      commandId:row.commandId, requestKey, threadId, batch, slot,
      validFromMs:row.requestedAtMs});
    return Object.freeze({state:'owner_order_verified', grant});
  } catch { return denied; }
}
