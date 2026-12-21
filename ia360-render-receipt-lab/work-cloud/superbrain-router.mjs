/**
 * SJM 360 — Súpercerebro Work: enrutador de tareas, laboratorio.
 * No ejecuta acciones, no usa credenciales ni afirma conexiones existentes.
 * Compatible con Node >=18. Sin dependencias externas.
 */
export const SPECIALISTS = Object.freeze({
  director:"Coordinar prioridades y evidencias",
  developer:"Preparar cambios de código en rama aislada",
  models:"Comprobar motores IA gratuitos y disponibilidad",
  infrastructure:"Inspeccionar despliegues y logs",
  database:"Consultar datos permitidos y preservar recibos",
  radar:"Gestionar oportunidades y expedientes verificados",
  kairos:"Coordinar órdenes con permisos y recibos",
  mobile:"Validar interfaz Android y accesibilidad",
  security:"Verificar identidad, permisos y aislamiento",
  quality:"Ejecutar pruebas y certificar resultados"
});
const ROUTES=Object.freeze({
  radar:"radar",github:"developer",code:"developer",motor:"models",
  model:"models",deploy:"infrastructure",render:"infrastructure",
  neon:"database",supabase:"database",kairos:"kairos",
  android:"mobile",security:"security",test:"quality"
});
export function planTask(input){
  if(!input || typeof input!=="object" || typeof input.intent!=="string")
    return {ok:false,error:"INVALID_INTENT"};
  const intent=input.intent.trim();
  if(!intent || intent.length>4000)return {ok:false,error:"INVALID_INTENT"};
  const key=Object.keys(ROUTES).find(k=>intent.toLowerCase().includes(k));
  const specialist=key?ROUTES[key]:"director";
  const sensitive=/\b(production|producci[oó]n|publish|publicar|merge|fusionar|delete|borrar|send|enviar|pagar|payment|gasto)\b/i.test(intent);
  return {
    ok:true,specialist,description:SPECIALISTS[specialist],
    status:"needs_executor",executed:false,queued:false,
    approval_required:sensitive,
    branch_policy:"isolated_lab_only",
    next:"A verified authenticated cloud executor must accept and persist this task before reporting queued."
  };
}
