'use strict';

// Laboratory reconciliation only. No device, network, SQL, or writable state.
// The caller must obtain verifiedProof from an independent read-only evidence
// store, not the cycle worker or request. This adapter is not an auth boundary.
const ROUTES = new Set(['america','europa_mena','asia_africa']);
const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const DIGEST = /^[0-9a-f]{64}$/;
const COUNT = (n,max) => Number.isSafeInteger(n) && n>=0 && n<=max;
const STAMP = v => typeof v==='string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,3})?Z$/.test(v) && Number.isFinite(Date.parse(v));

function evaluateClosure(order, cycle, verifiedProof) {
  const denied = reason => ({eligible:false, reason, writeAuthorized:false});
  if (!Number.isSafeInteger(order?.id) || order.id<=0 || !COUNT(order.radar,18) || order.radar===0 ||
      !ROUTES.has(order.route) || order.kind!=='buscar' || order.isOpen!==true || !STAMP(order.createdAt)) return denied('order_scope');
  if (cycle?.orderId!==order.id || cycle.radar!==order.radar || cycle.route!==order.route ||
      typeof cycle.cycleId !== 'string' || !ID.test(cycle.cycleId) || cycle.externalSubmission!==false ||
      !STAMP(cycle.recordedAt) || Date.parse(cycle.recordedAt)<Date.parse(order.createdAt) ||
      !COUNT(cycle.sourcesChecked,10000) || cycle.sourcesChecked===0 || !COUNT(cycle.findings,100000) ||
      cycle.outcome!==(cycle.findings===0?'no_findings':'findings')) return denied('cycle_scope_or_incomplete');
  if (!verifiedProof || verifiedProof.orderId!==order.id || verifiedProof.radar!==order.radar ||
      verifiedProof.route!==order.route || verifiedProof.cycleId!==cycle.cycleId ||
      verifiedProof.externalSubmission!==false || verifiedProof.confirmedFindings!==cycle.findings ||
      !Array.isArray(verifiedProof.sourceReceipts) ||
      verifiedProof.sourceReceipts.length!==cycle.sourcesChecked) return denied('independent_evidence_missing_or_mismatched');
  const seen=new Set();
  for (const r of verifiedProof.sourceReceipts) {
    if (typeof r?.sourceKey!=='string' || !/^[a-z0-9_-]{1,80}$/.test(r.sourceKey) || seen.has(r.sourceKey) ||
        typeof r.contentSha256!=='string' || !DIGEST.test(r.contentSha256) || r.receivedOfficialContent!==true ||
        !STAMP(r.observedAt) || Date.parse(r.observedAt)<Date.parse(order.createdAt) ||
        Date.parse(r.observedAt)>Date.parse(cycle.recordedAt)) return denied('invalid_source_receipt');
    seen.add(r.sourceKey);
  }
  return {eligible:true, reason:'ready_for_review_only', writeAuthorized:false};
}
module.exports={evaluateClosure};
