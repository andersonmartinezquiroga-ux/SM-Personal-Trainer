/**
 * SJM 360 - Evaluador estricto de evidencia de integración.
 * No conecta servicios, no envía órdenes y no cambia estados de producción.
 * READY de Vercel o un botón visible NO prueban una integración.
 */
import assert from 'node:assert/strict';
export function evaluateIntegrationProof(p) {
  if (!p || typeof p!=='object' || Array.isArray(p)) return {integrated:false,stage:'invalid',reason:'Evidencia inexistente'};
  const {requestId,target,submittedAt,acceptance,execution,result,readback}=p;
  if(typeof requestId!=='string'||!requestId||typeof target!=='string'||!target||!submittedAt) return {integrated:false,stage:'invalid',reason:'Identidad y envío obligatorios'};
  if(!acceptance||acceptance.requestId!==requestId||!acceptance.receiptId) return {integrated:false,stage:'submitted',reason:'Sin acuse del agente'};
  if(!execution||execution.requestId!==requestId||execution.status!=='completed'||!execution.executionId) return {integrated:false,stage:'accepted',reason:'Sin ejecución acreditada'};
  if(!result||result.requestId!==requestId||result.executionId!==execution.executionId||typeof result.sha256!=='string'||!/^[a-f0-9]{64}$/i.test(result.sha256)) return {integrated:false,stage:'executed',reason:'Sin resultado SHA256 enlazado'};
  if(!readback||readback.requestId!==requestId||readback.sha256!==result.sha256||readback.receiptId!==acceptance.receiptId||!readback.confirmedAt) return {integrated:false,stage:'returned',reason:'Sin relectura vinculada'};
  return {integrated:true,stage:'verified',reason:'Acuse, ejecución, resultado y relectura acreditados'};
}
if(process.argv[1] && import.meta.url===new URL('file://'+process.argv[1]).href){
 const id='diag-0001',sha='a'.repeat(64);
 const ok={requestId:id,target:'kairos-lab',submittedAt:'2026-12-14T00:00:00Z',acceptance:{requestId:id,receiptId:'rec-1'},execution:{requestId:id,executionId:'ex-1',status:'completed'},result:{requestId:id,executionId:'ex-1',sha256:sha},readback:{requestId:id,receiptId:'rec-1',sha256:sha,confirmedAt:'2026-12-14T00:01:00Z'}};
 const cases=[
 ['sin evidencia',null,'invalid'],['solo botón',{requestId:id,target:'kairos-lab',submittedAt:'2026-12-14'},'submitted'],
 ['sin ejecución',{...ok,execution:null},'accepted'],['sin resultado',{...ok,result:null},'executed'],
 ['sin relectura',{...ok,readback:null},'returned'],['huella diferente',{...ok,readback:{...ok.readback,sha256:'b'.repeat(64)}},'returned'],
 ['acuse ajeno',{...ok,acceptance:{...ok.acceptance,requestId:'otro'}},'submitted'],
 ['ejecución ajena',{...ok,result:{...ok.result,executionId:'otro'}},'executed'],['cadena íntegra',ok,'verified']
 ];
 for(const [label,p,expected] of cases){const r=evaluateIntegrationProof(p);assert.equal(r.stage,expected,label);assert.equal(r.integrated,expected==='verified',label);console.log('OK',label,r.stage)}
 console.log('9/9 comprobaciones sintéticas. No representan una integración real.');
}