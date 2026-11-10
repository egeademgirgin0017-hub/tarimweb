const CACHE_NAME = "toprak-v1";
const STATIC_ASSETS = [
  "/",
  "/dashboard",
  "/manifest.json",
  "/static/css/style.min.css",
  "/static/js/app.js",
  "/static/js/theme.js",
  "/static/js/websocket-client.js",
  "/static/js/alert-manager.js",
  "/static/js/ai-widget.js",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png",
  "https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js",
  "https://cdn.socket.io/4.7.2/socket.io.min.js",
  "https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,400;9..144,500;9..144,600;9..144,700&family=Manrope:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap",
];

// Install - statik varlıkları önbelleğe al
self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      return cache.addAll(STATIC_ASSETS).catch((err) => {
        console.warn("[SW] Önbellekleme kısmi hata:", err);
      });
    })
);
  self.skipWaiting();
});

// Activate - eski önbellekleri temizle
self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
      );
    })
  );
  self.clients.claim();
});

// Fetch - ağdan önce önbellek, ağ yoksa önbellekten sun
self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);

  // API isteklerini ağ üzerinden geçir (online olduğunda)
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/socket.io/")) {
    event.respondWith(
      fetch(request)
        .then((response) => {
          // Başarılı yanıtı kopyala ve önbelleğe al (GET için)
          if (request.method === "GET" && response.ok) {
            const clone = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(request, clone));
          }
          return response;
        })
        .catch(() => {
          // Ağ yoksa önbellekten dene
          return caches.match(request).then((cached) => {
            if (cached) return cached;
            // API için basit offline yanıt
            if (request.method === "GET" && url.pathname.startsWith("/api/")) {
              return new Response(
                JSON.stringify({ error: "Çevrimdışı", offline: true }),
                { headers: { "Content-Type": "application/json" } }
              );
            }
            return new Response("Çevrimdışı", { status: 503 });
          });
        })
    );
    return;
  }

  // Statik varlıklar için cache-first
  event.respondWith(
    caches.match(request).then((cached) => {
      if (cached) return cached;
      return fetch(request).then((response) => {
        if (response.ok) {
          const clone = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(request, clone));
        }
        return response;
      }).catch(() => {
        // Son çare: dizin sayfası (SPA fallback)
        if (request.mode === "navigate") {
          return caches.match("/dashboard");
        }
        return new Response("Çevrimdışı kaynak", { status: 503 });
      });
    })
  );
});

// Push bildirimleri (basit)
self.addEventListener("push", (event) => {
  if (!event.data) return;
  const data = event.data.json();
  const options = {
    body: data.body || "Yeni bildirim",
    icon: "/static/icons/icon-192.png",
    badge: "/static/icons/icon-192.png",
    tag: data.tag || "toprak",
    data: data.url || "/dashboard",
  };
  event.waitUntil(
    self.registration.showNotification(data.title || "TOPRAK", options)
  );
});

// Bildirim tıklaması
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = event.notification.data || "/dashboard";
  event.waitUntil(
    clients.matchAll({ type: "window", includeUncontrolled: true }).then((clientList) => {
      for (const client of clientList) {
        if (client.url === url && "focus" in client) {
          return client.focus();
        }
      }
      if (clients.openWindow) return clients.openWindow(url);
    })
  );
});
