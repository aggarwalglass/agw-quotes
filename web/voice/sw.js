/* AGW Voice Tasks service worker — network-first for the shell so updates reach phones. */
const CACHE = 'agw-voice-v1';
const SHELL = ['./','index.html','manifest.json','logo.png','icon-192.png','icon-512.png'];
self.addEventListener('install', e => { self.skipWaiting(); e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL).catch(()=>{}))); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k=>k.startsWith('agw-voice-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())); });
self.addEventListener('fetch', e => { const u=new URL(e.request.url); if(u.pathname.includes('/website/action/'))return;
  e.respondWith(fetch(e.request).then(r=>{const cp=r.clone();caches.open(CACHE).then(c=>c.put(e.request,cp).catch(()=>{}));return r;}).catch(()=>caches.match(e.request).then(m=>m||caches.match('index.html')))); });
