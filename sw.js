/* Service Worker for the static build (#115): offline-friendly navigation.
 *
 * Strategy:
 *   - index.html / navigation -> network first, cache fallback (fresh data wins)
 *   - static assets (js/css/icons) -> cache first, background refresh
 * Register only in production-safe hosts over HTTPS (localhost also allowed).
 */
const CACHE = 'aitool-remix-v2';
// #97: woff2 included so the self-hosted font works offline too.
const ASSET_RE = /\.(js|css|png|ico|svg|jpg|jpeg|gif|webp|woff2)$/i;

self.addEventListener('install', (event) => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  if (req.mode === 'navigate' || url.pathname.endsWith('index.html')) {
    // Network first: a data/app update reaches users on the next visit.
    event.respondWith(
      fetch(req)
        .then((res) => {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(req, copy));
          return res;
        })
        .catch(() => caches.match(req).then((hit) => hit || caches.match('./index.html')))
    );
    return;
  }

  if (ASSET_RE.test(url.pathname)) {
    // Cache first with silent background refresh for static assets.
    event.respondWith(
      caches.match(req).then((hit) => {
        const network = fetch(req).then((res) => {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(req, copy));
          return res;
        }).catch(() => hit);
        return hit || network;
      })
    );
  }
});
