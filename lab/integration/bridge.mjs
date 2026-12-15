/** SJM 360: Puente de diagnóstico, sin red ni ejecución externa por defecto.
 * Un adaptador explícito se encarga del transporte y debe estar protegido.
 * La cadena de evidencias es obligatoria antes de declarar resultado.
 */
import {createHash} from 'node:crypto';
import {evaluateIntegrationProof} from './integration-proof.mjs';
const allowed=new Set(['diagnostic.echo','diagnostic.health']);
const ident=/^[a-zA-Z0-9_-]{3,96}$/;
const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
const err=(code,reason)=>({ok:false,code,reason});
export async function runDiagnosticBridge({job,adapter,approved=false}){
 if(!approved)return err('approval_required','Falta aprobación específica');
 if(!job||!ident.test(job.requestId??'')||!ident.test(job.target??''))return err('invalid_job','Identidad inválida');
 if(!allowed.has(job.action))return err('not_allowed','Acción bloqueada');
 if(!adapter||['submit','readReceipt','readExecution','readResult','readback'].some(k=>typeof adapter[k]!=='function'))return err('invalid_adapter','Transporte incompleto');
 const submittedAt=new Date().toISOString();
 try {
  const sent=await adapter.submit({requestId:job.requestId,target:job.target,action:job.action,payload:job.payload??{},submittedAt});
  if(!sent||sent.requestId!==job.requestId)return err('submit_unconfirmed','Sin envío acreditado');
  const acceptance=await adapter.readReceipt(job.requestId);
  if(!acceptance||acceptance.requestId!==job.requestId||!ident.test(acceptance.receiptId??''))return err('unconfirmed_receipt','Sin acuse del agente');
  const execution=await adapter.readExecution(job.requestId);
  if(!execution||execution.requestId!==job.requestId||execution.status!=='completed'||!ident.test(execution.executionId??''))return err('not_executed','Sin ejecución completa');
  const received=await adapter.readResult(job.requestId);
  if(!received||received.requestId!==job.requestId||received.executionId!==execution.executionId||!('payload'in received))return err('result_mismatch','Resultado ajeno');
  const digest=hash(received.payload);
  const readback=await adapter.readback(job.requestId);
  if(!readback||readback.requestId!==job.requestId||readback.receiptId!==acceptance.receiptId||readback.sha256!==digest||!readback.confirmedAt)return err('readback_mismatch','Sin relectura verificada');
  const proof={requestId:job.requestId,target:job.target,submittedAt,acceptance,execution,result:{requestId:job.requestId,executionId:execution.executionId,sha256:digest},readback};
  if(!evaluateIntegrationProof(proof).integrated)return err('evidence_incomplete','La evidencia no satisface la política');
  return {ok:true,code:'verified',requestId:job.requestId,sha256:digest,proof};
 }catch(e){return err('transport_error',e instanceof Error?e.message:'Error del transporte')}
}
export function makeSyntheticAdapter(){
 const records=new Map();
 return {
  async submit(job){if(records.has(job.requestId))return {requestId:job.requestId,deduplicated:true};const payload={action:job.action,payload:job.payload,diagnostic:'synthetic-only'};records.set(job.requestId,{payload,receiptId:'rec_'+job.requestId,executionId:'exe_'+job.requestId});return {requestId:job.requestId}},
  async readReceipt(id){const x=records.get(id);return x&&{requestId:id,receiptId:x.receiptId}},
  async readExecution(id){const x=records.get(id);return x&&{requestId:id,executionId:x.executionId,status:'completed'}},
  async readResult(id){const x=records.get(id);return x&&{requestId:id,executionId:x.executionId,payload:x.payload}},
  async readback(id){const x=records.get(id);return x&&{requestId:id,receiptId:x.receiptId,sha256:hash(x.payload),confirmedAt:new Date().toISOString()}},
  getRecordCount(){return records.size}
 };
}
