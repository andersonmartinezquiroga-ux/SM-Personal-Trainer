// Static app shell only. Never caches chat content, model weights, or cross-origin requests.
const CACHE='sjm360-shell-20261211-09-v2';
const SHELL=[
  './chat.html',
  './chat-runtime.mjs',
  './chat-session.mjs',
  './chat-backup.mjs',
  './chat-sealed-history.mjs',
  './chat-role-context.mjs',
  './local-bridge.mjs',
  './mobile-voice.mjs',
  './mobile-install.mjs',
  './device-check.html',
  './device-check-ui.mjs',
  './device-check.mjs',
  './manifest.webmanifest',
  './sjm-icon.svg'
];
self.addEventListener('install',event=>{
  event.waitUntil(caches.open(CACHE).then(cache=>cache.addAll(SHELL)).then(()=>self.skipWaiting()));
});
self.addEventListener('activate',event=>{
  event.waitUntil(caches.keys().then(keys=>Promise.all(
    keys.filter(key=>key.startsWith('sjm360-shell-')&&key!==CACHE).map(key=>caches.delete(key))
  )).then(()=>self.clients.claim()));
});
self.addEventListener('fetch',event=>{
  const request=event.request;
  if(request.method!=='GET')return;
  const url=new URL(request.url);
  if(url.origin!==self.location.origin)return;
  const base=new URL('./',self.registration.scope);
  const relative='./'+url.pathname.slice(base.pathname.length);
  if(!SHELL.includes(relative))return;
  event.respondWith(caches.open(CACHE).then(async cache=>{
    const cached=await cache.match(request);
    if(cached)return cached;
    const response=await fetch(request);
    if(response.ok&&response.type==='basic')await cache.put(request,response.clone());
    return response;
  }));
});
