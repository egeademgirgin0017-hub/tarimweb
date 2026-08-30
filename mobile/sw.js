/* TOPRAK — Service Worker
 * Basit offline destek: app kabuğu (shell) sayfaları cache'lenir.
 * API istekleri ve CDN kaynakları ağdan geçer (canlı veri için).
 */
const CACHE_NAME = "toprak-shell-v1";

// App shell — her zaman cache'lenip offline verilen kaynaklar
const SHELL_URLS = [
  "/mobile",
  "/login",
  "/register",
  "/dashboard",
  "/cihazlar",
  "/ekim-plani",
  "/sulama",
  "/ayarlar",
  "/sifremi-unuttum",
  "/manifest.json",
  "/static/session.js",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_URLS)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);

  // API, WebSocket ve CDN isteklerini asla cache'leme — canlı veri gerekir
  if (
    url.pathname.startsWith("/api/") ||
    url.pathname.startsWith("/socket.io/") ||
    url.protocol === "ws:" ||
    url.protocol === "wss:" ||
    url.hostname.includes("cdn.") ||
    url.hostname.includes("googleapis") ||
    url.hostname.includes("gstatic") ||
    event.request.method !== "GET"
  ) {
    return;
  }

  event.respondWith(
    caches.match(event.request).then((cached) => {
      // Cache'te varsa önce döndür, sonra ağdan tazele (stale-while-revalidate)
      const network = fetch(event.request)
        .then((response) => {
          if (response && response.ok) {
            const copy = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, copy));
          }
          return response;
        })
        .catch(() => cached || caches.match("/mobile"));
      return cached || network;
    })
  );
});