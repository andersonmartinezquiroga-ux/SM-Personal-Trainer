// IA 360 mobile recovery candidate. No model, provider, account or database access.
// A cached index from an incomplete application shell is not a working offline app.
const fallback = status => new Response(`<!doctype html>
<html lang="es-CO"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>IA 360 · Conexión interrumpida</title>
<style>
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:#101d30;color:#f2f7ff;font:18px/1.55 system-ui,sans-serif;padding:20px}
main{width:100%;max-width:480px;padding:24px;border:1px solid #8298b5;border-radius:16px;background:#192c43}h1{font-size:1.55rem;line-height:1.2;margin:0 0 16px}p{margin:0 0 18px}a{display:block;text-align:center;background:#b5dafa;color:#10223a;padding:14px 12px;border-radius:9px;font-weight:700;text-decoration:none}a:focus-visible{outline:3px solid white;outline-offset:4px}small{display:block;margin-top:16px;color:#d7e4f4}
</style></head><body><main><h1>IA 360 · Conexión interrumpida</h1><p>No se pudo abrir la aplicación. Revise su conexión y vuelva a intentarlo.</p><a href="/">Volver a abrir IA 360</a><small>No se ha enviado ninguna orden desde esta pantalla.</small></main></body></html>`, {
 status, headers:{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store',
  'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'",
  'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'}
});
// Do not force activation while another IA 360 client is open. No old caches,
// chats, authentication/session data or unrelated storage are deleted or read.
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
self.addEventListener('fetch', event => {
 const request=event.request;
 if(request.method!=='GET'||request.mode!=='navigate')return;
 const url=new URL(request.url);
 if(url.origin!==self.location.origin||url.pathname==='/api'||url.pathname.startsWith('/api/'))return;
 // Network remains authoritative, including auth/permission responses and redirects.
 // Never serve a stale HTML/JS combination or persist protected response bytes.
 event.respondWith((async()=>{
  try{
   const response=await fetch(request);
   return response.status>=500&&response.status<=599&&!response.redirected?fallback(response.status):response;
  }catch{return fallback(503);}
 })());
});
