const CACHE_NAME = "toprak-v3";

// Ngrok free-tier uyari sayfasi (HTML, 200) JS/CSS yerine donmesin:
// bu baslik ngrok tarafinda interstitial'i atlar; ayni origin oldugu icin
// CORS preflight olusmaz.
function withSkipHeader(request) {
    if (request.mode === "navigate") return request;
    try {
        const headers = new Headers(request.headers);
        headers.set("ngrok-skip-browser-warning", "1");
        return new Request(request, {headers});
    } catch (e) {
        try {
            const accept = request.headers.get("accept") || "*/*";
            return new Request(request.url, {
                mode: "cors",
                credentials: "same-origin",
                headers: {"ngrok-skip-browser-warning": "1", Accept: accept}
            });
        } catch (e2) {
            return request;
        }
    }
}

// Flask her yanita X-Correlation-ID ekler; ngrok interstitial'inda yoktur.
// Bu sayede uyari sayfasi onbellege asla yazilmaz.
function isRealAppResponse(response) {
    return response.ok && response.status === 200 && response.headers.has("x-correlation-id");
}

const STATIC_ASSETS = [
    "/mobile",
    "/static/css/style.min.css",
    "/static/js/app.js",
    "/static/icons/icon-192.png",
    "/static/icons/icon-512.png",
    "/mobile/manifest.json"
];

// Install event - cache static assets
self.addEventListener("install", (event) => {
    event.waitUntil(
        caches.open(CACHE_NAME).then((cache) => {
            // addAll yerine tek tek fetch: interstitial HTML onbellege yazilmaz,
            // tek dosya hatasi install'i cokertmez.
            return Promise.all(
                STATIC_ASSETS.map((path) =>
                    fetch(withSkipHeader(new Request(path)))
                        .then((response) => {
                            const type = response.headers.get("content-type") || "";
                            const isStatic = path.startsWith("/static/");
                            if (!isRealAppResponse(response) ||
                                (isStatic && type.includes("text/html"))) {
                                return undefined;
                            }
                            return cache.put(path, response);
                        })
                        .catch(() => undefined)
                )
            );
        })
    );
    self.skipWaiting();
});

// Activate event - clean old caches
self.addEventListener("activate", (event) => {
    event.waitUntil(
        caches.keys().then((cacheNames) => {
            return Promise.all(
                cacheNames
                    .filter((name) => name !== CACHE_NAME)
                    .map((name) => caches.delete(name))
            );
        })
    );
    self.clients.claim();
});

// Fetch event - network first, fallback to cache
self.addEventListener("fetch", (event) => {
    // Skip non-GET requests
    if (event.request.method !== "GET") return;

    // Skip API requests
    if (event.request.url.includes("/api/")) return;

// Skip cross-origin requests (CDNs etc.) - don't intercept them
    const url = new URL(event.request.url);
    if (url.origin !== self.location.origin) return;
    event.respondWith(
        fetch(withSkipHeader(event.request))
            .then((response) => {
                // Yalnizca gercek uygulama yanitlari onbellege yazilir;
                // ngrok interstitial HTML'i (X-Correlation-ID yok) asla yazilmaz.
                const type = response.headers.get("content-type") || "";
                if (isRealAppResponse(response) &&
                    (!url.pathname.startsWith("/static/") || !type.includes("text/html"))) {
                    const clone = response.clone();
                    caches.open(CACHE_NAME).then((cache) => {
                        cache.put(event.request, clone);
                    });
                }
                return response;
            })
            .catch(() => {
                // Fallback to cache
                return caches.match(event.request).then((cached) => {
                    return cached || caches.match("/mobile");
                });
            })
    );
});

// Push notification support
self.addEventListener("push", (event) => {
    const data = event.data ? event.data.json() : {};
    const title = data.title || "TOPRAK Bildirimi";
    const options = {
        body: data.message || "Yeni bildirim var",
        icon: "/static/icons/icon-192.png",
        badge: "/static/icons/icon-192.png",
        data: data.url || "/mobile"
    };
    event.waitUntil(self.registration.showNotification(title, options));
});

// Notification click
self.addEventListener("notificationclick", (event) => {
    event.notification.close();
    event.waitUntil(
        clients.openWindow(event.notification.data)
    );
});
