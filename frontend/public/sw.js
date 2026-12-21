// ClipForge: service worker simples para o app instalavel (PC e celular).
// Guarda a interface para abrir rapido e sem internet; API e videos sempre vao para a rede.
const CACHE = 'clipforge-ui-v2'
const SHELL = ['/', '/index.html', '/logo.svg', '/manifest.webmanifest', '/icons/icon-192.png']

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()))
})
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()))
})
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url)
  if (e.request.method !== 'GET' || url.origin !== location.origin) return
  if (/^\/(api|auth|accounts|files|fonts\/user)\//.test(url.pathname)) return
  // navegacao: rede primeiro (pega atualizacoes), cache se estiver offline
  if (e.request.mode === 'navigate') {
    e.respondWith(fetch(e.request).then((r) => { const cp = r.clone(); caches.open(CACHE).then((c) => c.put('/index.html', cp)); return r })
      .catch(() => caches.match('/index.html')))
    return
  }
  // arquivos com hash (/assets/...), fontes e icones: cache primeiro
  e.respondWith(caches.match(e.request).then((hit) => hit || fetch(e.request).then((r) => {
    if (r.ok) { const cp = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, cp)) }
    return r
  })))
})
