import {selectRoles} from './local-bridge.mjs';

export function routeMessages(messages) {
  if (!Array.isArray(messages) || messages.length < 2 ||
      messages.some(m => !m || typeof m !== 'object' ||
        !['system','user','assistant'].includes(m.role) ||
        typeof m.content !== 'string')) {
    throw new Error('Historial de conversación inválido');
  }
  const users=messages.filter(m=>m.role==='user');
  if (!users.length) throw new Error('Falta la pregunta del usuario');
  let roles=selectRoles(users.at(-1).content);
  if (!roles.length && users.length>1) roles=selectRoles(users.at(-2).content);
  if (!roles.length) roles=['director'];
  const routed=messages.map(m=>({...m}));
  const systemIndex=routed.findIndex(m=>m.role==='system');
  if (systemIndex<0) throw new Error('Falta el mensaje de sistema');
  routed[systemIndex].content +=
    '\nPerspectivas activadas para esta respuesta: '+roles.join(', ')+
    '. Son perspectivas dentro de una única instancia de Qwen3 0.6B experimental; no son agentes ni modelos independientes. '+
    'No afirmes que consultaste internet, verificaste fuentes o ejecutaste acciones. No tienes herramientas externas.';
  return {messages:routed,roles};
}
