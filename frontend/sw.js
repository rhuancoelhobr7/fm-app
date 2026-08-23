/* SW mínimo: cache do shell p/ abrir instantâneo; dados sempre da rede. */
const CACHE = "fmapp-shell-v52"; /* bump a cada mudança no shell (html/css/js) */
const SHELL = ["/", "/styles.css", "/core.js", "/charts.js", "/live.js", "/reports.js", "/metas.js", "/diario.js", "/config.js", "/manifest.webmanifest"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)));
  self.skipWaiting();
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (url.pathname.startsWith("/api") || url.pathname.startsWith("/ws")) return;
  e.respondWith(caches.match(e.request).then((hit) => hit || fetch(e.request)));
});
