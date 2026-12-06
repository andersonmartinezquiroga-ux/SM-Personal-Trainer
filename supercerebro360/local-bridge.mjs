// Isolated bridge for the existing Qwen browser engine. No downloads or network calls here.
const allowed = new Set(['ia360','kairos360']);
const roles = {director:/plan|coordina|estrateg/i, investigador:/investig|ciencia|fuentes/i, ingeniero:/código|codigo|program|software/i, empresarial:/empresa|negocio/i, financiero:/presupuesto|finanza|contabilidad/i, creativo:/imagen|video|diseño/i, comercial:/ventas|marketing|clientes/i, operativo:/automatiz|seguimiento|ejecut/i, comunicador:/tradu|idioma|voz/i, auditor:/seguridad|auditor|verific/i};
export function selectRoles(text) {
  return Object.keys(roles).filter(r=>roles[r].test(text)).slice(0,3);
}
export function createLocalBridge(getEngine) {
  let busy = false;
  return async function answer({app, text}) {
    if (!allowed.has(app) || typeof text !== 'string' || !text.trim() || text.length > 1500) throw new Error('invalid request');
    const selected = selectRoles(text);
    if (!selected.length) selected.push('comunicador');
    const result = (status, output=null) => ({status, text:output, roles:selected, provider:'qwen-browser', verifiedFacts:false, executedActions:[]});
    if (busy) return result('busy');
    const engine = getEngine();
    if (typeof engine?.chat?.completions?.create !== 'function') return result('unavailable');
    busy=true;
    try {
      const response=await engine.chat.completions.create({messages:[{role:'system',content:'Responde en español. Perspectivas: '+selected.join(', ')+'. No afirmes acceso a internet ni ejecución de acciones. Si desconoces algo, dilo.'},{role:'user',content:text}],temperature:0,max_tokens:224});
      const output=response?.choices?.[0]?.message?.content;
      return typeof output==='string'&&output.trim()?result('ok',output.trim()):result('incomplete');
    } catch { return result('incomplete'); }
    finally { busy=false; }
  };
}
