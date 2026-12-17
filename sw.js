// Offline support: app files cache-first (refreshed in the background), card database network-first.
const V='fu-v12';const SHELL=['./','index.html','manifest.webmanifest','icon-192.png','icon-512.png','apple-touch-icon.png'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(V).then(c=>c.addAll(SHELL)).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==V).map(k=>caches.delete(k)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);if(e.request.method!=='GET')return;
  if(u.origin===location.origin){e.respondWith(caches.open(V).then(async c=>{try{const r=await fetch(e.request,{cache:'no-cache'});if(r.ok)c.put(e.request,r.clone());return r}catch(err){const hit=await c.match(e.request,{ignoreSearch:true});if(hit)return hit;throw err}}));return}
  if(/tcgdex\.net$/.test(u.hostname)||/unpkg\.com$/.test(u.hostname)||/fonts\.(googleapis|gstatic)\.com$/.test(u.hostname)){
    const api=u.hostname==='api.tcgdex.net';
    e.respondWith(caches.open(V+'-x').then(async c=>{if(!api){const hit=await c.match(e.request);if(hit)return hit}try{const r=await fetch(e.request);if(r.ok||r.type==='opaque')c.put(e.request,r.clone());return r}catch(err){const hit=await c.match(e.request);if(hit)return hit;throw err}}))}
});
