/* Workplace unterwegs: hält nur die App-Hülle für den Start ohne Netz vor. Daten (api.php) nie im Zwischenspeicher. */
const CACHE = "wu-__VERSION__";
const HUELLE = ["./", "index.html", "app.css?v=__VERSION__", "app.js?v=__VERSION__", "manifest.webmanifest", "icon-192.png", "apple-touch-icon.png",
  "morning.jpg", "night.jpg", "urbanist-latin-wght-normal.woff2", "urbanist-latin-ext-wght-normal.woff2"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(HUELLE)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});

self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || u.pathname.endsWith("api.php")) return;
  // Erst das Netz (neue Version sofort), ohne Netz die gespeicherte Hülle
  e.respondWith(fetch(e.request).then(r => {
    if (r.ok) { const k = r.clone(); caches.open(CACHE).then(c => c.put(e.request, k)); }
    return r;
  }).catch(() => caches.match(e.request).then(r => r || caches.match("index.html"))));
});
