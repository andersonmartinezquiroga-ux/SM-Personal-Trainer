'use strict';

const {createPublicKey,verify}=require('node:crypto');
const {evaluateClosure}=require('./closure-gate.cjs');

// One existing route only; never connects or authorizes a write. The dispatch
// reservation and collector key MUST come from trusted, separate control-plane
// evidence, not from the worker or its report. No such production bind exists.
const BOARD='rws';
const FEED='https://api.lever.co/v0/postings/rws?mode=json';
const FIELDS=['v','orderId','radar','route','cycleId','requestId','board','feedUrl',
  'requestAt','observedAt','sha256','httpStatus','captureScope','verifiedCount','externalSubmission'];

function canonical(c){
  if (!c || typeof c!=='object' || Array.isArray(c) ||
      Object.keys(c).length!==FIELDS.length || !FIELDS.every(k=>Object.hasOwn(c,k)) ||
      !FIELDS.every(k=>typeof c[k]==='string'||typeof c[k]==='number'||typeof c[k]==='boolean')) return null;
  return Buffer.from(JSON.stringify(FIELDS.map(k=>c[k])),'utf8');
}
function stamp(v){
  return typeof v==='string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(v) &&
         Number.isFinite(Date.parse(v)) && new Date(v).toISOString()===v;
}
function reconcileAmericaCapture(order,cycle,dispatch,capture,signature,collectorPublicKey){
  const deny=reason=>({eligible:false,reason,writeAuthorized:false});
  // An unscoped real Buscar order CANNOT be closed by one board capture.
  if (order?.captureScope!=='one_public_board' || order.radar!==1 || order.route!=='america') return deny('order_scope_not_reserved');
  if (cycle?.orderId!==order.id || cycle.radar!==1 || cycle.route!=='america' ||
      dispatch?.orderId!==order.id || dispatch.radar!==1 || dispatch.route!=='america' ||
      dispatch.cycleId!==cycle.cycleId || dispatch.board!==BOARD || dispatch.feedUrl!==FEED ||
      !stamp(dispatch.requestAt) || !stamp(order.createdAt) || dispatch.requestAt<order.createdAt ||
      typeof dispatch.requestId!=='string' || !/^[1-9][0-9]{0,18}$/.test(dispatch.requestId))
    return deny('independent_reservation_missing');
  const bytes=canonical(capture);
  if (!bytes || bytes.length>4096 || capture.v!==1 || capture.orderId!==dispatch.orderId ||
      capture.radar!==dispatch.radar || capture.route!==dispatch.route || capture.cycleId!==dispatch.cycleId ||
      capture.requestId!==dispatch.requestId || capture.board!==dispatch.board || capture.feedUrl!==dispatch.feedUrl ||
      capture.requestAt!==dispatch.requestAt || !stamp(capture.observedAt) || !stamp(cycle.recordedAt) ||
      capture.observedAt<capture.requestAt || capture.observedAt>cycle.recordedAt ||
      typeof capture.sha256!=='string' || !/^[a-f0-9]{64}$/.test(capture.sha256) ||
      capture.httpStatus!==200 || capture.captureScope!=='complete_board_without_writes' ||
      capture.externalSubmission!==false || cycle.sourcesChecked!==1 ||
      !Number.isSafeInteger(capture.verifiedCount) || capture.verifiedCount<0 || capture.verifiedCount>100000)
    return deny('independent_capture_invalid');
  try{
    if(typeof signature!=='string'||!/^[A-Za-z0-9_-]{86}$/.test(signature))return deny('collector_signature_invalid');
    const raw=Buffer.from(signature,'base64url');
    const pub=collectorPublicKey?.type==='public'?collectorPublicKey:createPublicKey(collectorPublicKey);
    if(raw.length!==64||raw.toString('base64url')!==signature||pub.asymmetricKeyType!=='ed25519'||!verify(null,bytes,pub,raw))
      return deny('collector_signature_invalid');
  }catch{
    return deny('collector_signature_invalid');
  }
  return evaluateClosure(order,cycle,{
    orderId:capture.orderId,radar:capture.radar,route:capture.route,cycleId:capture.cycleId,
    confirmedFindings:capture.verifiedCount,externalSubmission:false,
    sourceReceipts:[{sourceKey:'lever-rws',contentSha256:capture.sha256,observedAt:capture.observedAt,receivedOfficialContent:true}]
  });
}
module.exports={canonical,reconcileAmericaCapture};
