// IA 360 laboratory-only model response contract. Does not invoke paid providers.
export function normalizeEngineReply(status, payload) {
  if (status === 401 || status === 403) return {ok:false,kind:'auth',message:'Sesión no autorizada. Inicie sesión de nuevo sin reenviar la orden.'};
  if (status === 429) return {ok:false,kind:'quota',message:'Límite temporal del motor. No se ha reenviado la orden.'};
  if (status >= 500 || status === 0) return {ok:false,kind:'unavailable',message:'Motor no disponible. No se ha confirmado una respuesta.'};
  if (status < 200 || status >= 300) return {ok:false,kind:'request',message:'La solicitud no fue aceptada.'};
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) return {ok:false,kind:'invalid',message:'El motor no devolvió una respuesta válida.'};
  const candidate = payload.answer ?? payload.response ?? payload.text ?? payload.choices?.[0]?.message?.content;
  if (typeof candidate !== 'string' || !candidate.trim()) return {ok:false,kind:'empty',message:'El motor no devolvió texto. No se mostrará una respuesta inventada.'};
  return {ok:true,text:candidate.trim()};
}
