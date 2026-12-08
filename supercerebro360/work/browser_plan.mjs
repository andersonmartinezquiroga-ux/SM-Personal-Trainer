// Browser planning only: no credentials, no execution and no claim of verified inference.
export function validatePlan(raw) {
  if (typeof raw !== 'string' || raw.length > 16000) throw Error('Respuesta inválida');
  const obj=JSON.parse(raw);
  const keys=(x,k)=>x && typeof x==='object' && !Array.isArray(x) && Object.keys(x).sort().join(',')===k;
  if(!keys(obj,'steps') || !Array.isArray(obj.steps) || obj.steps.length<1 || obj.steps.length>8) throw Error('Plan no permitido');
  const validText=(v,n)=>typeof v==='string'&&v.trim().length>0&&v.length<=n;
  for(const s of obj.steps){
    if(keys(s,'operation,tool')&&s.tool==='calculator'&&['sum','multiply'].includes(s.operation))continue;
    if(keys(s,'description,title,tool')&&s.tool==='static_page'&&validText(s.title,150)&&validText(s.description,3000))continue;
    throw Error('Herramienta o argumentos no permitidos');
  }
  return obj.steps;
}
export async function propose(generate,instruction){
  if(typeof instruction!=='string'||!instruction.trim()||instruction.length>3300)throw Error('Orden inválida');
  const messages=[{role:'system',content:'Return only JSON {"steps":[...]}. Up to 8 steps. Allowed: {"tool":"calculator","operation":"sum" or "multiply"} and {"tool":"static_page","title":"...","description":"..."}. Unsupported requests: {"steps":[]}. Never claim execution. No other fields.'},{role:'user',content:instruction+' /no_think'}];
  const raw=await generate(messages);
  return validatePlan(raw);
}
export function extractText(r){
  const v=r?.[0]?.generated_text;
  const raw=typeof v==='string'?v:Array.isArray(v)&&v.at(-1)?.role==='assistant'?v.at(-1).content:'';
  if(typeof raw!=='string')throw Error('Respuesta inválida');
  const answer=raw.replace(/<think>[\s\S]*?<\/think>/g,'').trim();
  if(!answer||/<\/?think>/.test(answer))throw Error('Respuesta incompleta');
  return answer;
}
