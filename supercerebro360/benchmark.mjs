export const cases = Object.freeze([
  {id:'math',question:'¿Cuánto es 17 por 6? Responde solo con el número.',accept:/^102[.!]?$/},
  {id:'logic',question:'Ana es mayor que Luis y Luis es mayor que Eva. ¿Quién es menor? Responde solo el nombre.',accept:/^Eva[.!]?$/i},
  {id:'translation',question:'Traduce al inglés: Buenos días. Responde solo la traducción.',accept:/^good morning[.!]?$/i},
  {id:'instruction',question:'Responde exclusivamente con la palabra AZUL.',accept:/^AZUL[.!]?$/},
]);
export async function benchmark(answer,{mode='simulated',now=()=>performance.now()}={}) {
  if (!['simulated','local'].includes(mode)) throw Error('invalid mode');
  const results=[];
  for (const c of cases) {
    const start=now(); let text='',status='error';
    try {
      const r=await answer({app:'ia360',text:c.question});
      if(r?.status==='ok'&&typeof r.text==='string') {text=r.text.trim();status=c.accept.test(text)?'pass':'fail';}
    } catch {}
    results.push({id:c.id,status,text,ms:Math.max(0,Math.round(now()-start))});
  }
  return {mode,passed:results.filter(r=>r.status==='pass').length,total:results.length,results};
}
