// Protected Vercel Preview only. Existing OpenRouter provider, exclusively free.
const MODEL = 'openrouter/free';
const LIMIT = 65536;
const respond = (res, status, body) => {
  res.setHeader('Cache-Control','private, no-store');
  res.setHeader('Content-Type','application/json; charset=utf-8');
  return res.status(status).json(body);
};
function validate(body) {
  if (!body || typeof body !== 'object' || Object.keys(body).join() !== 'messages') return null;
  const {messages} = body;
  if (!Array.isArray(messages) || !messages.length || messages.length > 11 || messages.length % 2 !== 1) return null;
  if (Buffer.byteLength(JSON.stringify(body)) > LIMIT) return false;
  if (!messages.every((m,i) => m && Object.keys(m).length === 2 && m.role === (i%2?'assistant':'user') && typeof m.content === 'string' && m.content.trim() && m.content.length <= 20000)) return null;
  return messages.map(({role,content})=>({role,content}));
}
function makeHandler({env=process.env,fetcher=globalThis.fetch}={}) {
  return async function handler(req,res) {
    // SSO protection is an external requirement; do not disable it on deployment.
    const hostname = env.VERCEL_URL;
    if (env.VERCEL_ENV !== 'preview' || !hostname || req.headers.host !== hostname) return respond(res,404,{status:'not_found'});
    if (req.method === 'GET') return respond(res,200,{status:'ok',configured:Boolean(env.OPENROUTER_API_KEY),model:MODEL});
    if (req.method !== 'POST') return respond(res,405,{status:'method_not_allowed'});
    if (req.headers.origin !== 'https://'+hostname || (req.headers['sec-fetch-site'] && req.headers['sec-fetch-site'] !== 'same-origin')) return respond(res,403,{status:'forbidden'});
    if (!/^application\/json(?:;|$)/i.test(req.headers['content-type']||'')) return respond(res,415,{status:'invalid_message'});
    if (Number(req.headers['content-length']) > LIMIT) return respond(res,413,{status:'too_long'});
    let body;
    try { body = typeof req.body === 'string' ? JSON.parse(req.body) : req.body; } catch {return respond(res,400,{status:'invalid_message'});}
    const messages = validate(body);
    if (messages === false) return respond(res,413,{status:'too_long'});
    if (!messages) return respond(res,400,{status:'invalid_message'});
    if (!env.OPENROUTER_API_KEY) return respond(res,503,{status:'not_configured'});
    const controller = new AbortController();
    const timer = setTimeout(()=>controller.abort(),24000);
    try {
      const upstream = await fetcher('https://openrouter.ai/api/v1/chat/completions',{
        method:'POST',redirect:'error',cache:'no-store',
        headers:{Authorization:'Bearer '+env.OPENROUTER_API_KEY,'Content-Type':'application/json'},
        body:JSON.stringify({model:MODEL,messages:[{role:'system',content:'Eres IA 360 SJM. Responde en español claro. No afirmes haber realizado búsquedas, envíos ni gestiones externas que no hayas realizado. Si no conoces un dato, dilo.'},...messages],max_tokens:1600,stream:false,provider:{max_price:{prompt:0,completion:0}}}),
        signal:controller.signal
      });
      if(upstream.status===429)return respond(res,429,{status:'free_limit'});
      if(upstream.status===401||upstream.status===403)return respond(res,503,{status:'provider_auth'});
      if(!upstream.ok)return respond(res,503,{status:'motor_unavailable'});
      const data=await upstream.json();
      const reply=data?.choices?.[0]?.message?.content;
      if(typeof reply!=='string'||!reply.trim()||reply.length>20000)return respond(res,503,{status:'motor_unavailable'});
      return respond(res,200,{status:'ok',text:reply,model:typeof data.model==='string'?data.model:MODEL});
    } catch {return respond(res,503,{status:'motor_unavailable'});}
    finally {clearTimeout(timer);}
  };
}
module.exports=makeHandler();
module.exports.makeHandler=makeHandler;
