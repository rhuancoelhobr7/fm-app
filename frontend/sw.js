/* SW v77: Network-First para shell (garante HTML/JS/CSS sempre alinhados); cache apenas offline. */
const CACHE = "fmapp-shell-v92";
const SHELL = ["/", "/styles.css", "/core.js", "/charts.js", "/live.js", "/reports.js", "/metas.js", "/diario.js", "/config.js", "/manifest.webmanifest", "/icon-192.png", "/favicon.png", "/favicon.ico"];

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
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  // /exports são PNGs gerados: não passam pelo cache (ocupariam o aparelho à toa)
  if (url.pathname === "/sw.js" || url.pathname.startsWith("/api") ||
      url.pathname.startsWith("/ws") || url.pathname.startsWith("/exports")) return;
  e.respondWith(
    fetch(e.request).then((res) => {
      if (res && res.ok) {
        const copy = res.clone();
        caches.open(CACHE).then((c) => c.put(e.request, copy)).catch(() => {});
      }
      return res;
    }).catch(() =>
      caches.match(e.request, { ignoreSearch: true }).then((hit) =>
        hit || caches.match(url.pathname, { ignoreSearch: true })
      )
    )
  );
});
