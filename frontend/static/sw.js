/* TOPRAK — Service Worker (offline cache v1) */
const CACHE_NAME = 'toprak-cache-v1789807108908';
const OFFLINE_URL = '/login';

/* Yükleme: statik çekirdek dosyaları önden önbellekle */
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) =>
      cache.addAll([
        '/static/css/style.min.css',
        '/static/js/theme.js',
        '/static/session.js',
        '/static/icons/icon-192.png',
        '/static/icons/icon-512.png'
      ])
    ).then(() => self.skipWaiting())
  );
});

/* Yeni SW: eski önbellekleri temizle */
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))
      )
    ).then(() => self.clients.claim())
  );
});

/* İstek stratejisi:
   - Statik varlıklar: cache-first
   - API çağrıları: network-only (önbelleklenmez — taze veri)
   - Sayfa gezinmeleri: network-first, hata olursa önbellek/offline */
self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // API: hiç önbelleklenmez
  if (url.pathname.startsWith('/api/')) return;

  // Statik varlıklar: cache-first
  if (url.pathname.startsWith('/static/')) {
    event.respondWith(
      caches.match(req).then(
        (hit) =>
          hit ||
          fetch(req).then((res) => {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
            return res;
          })
      )
    );
    return;
  }

  // Sayfa gezinmeleri: network-first
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req)
        .then((res) => {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
          return res;
        })
        .catch(() =>
          caches.match(req).then((hit) => hit || caches.match(OFFLINE_URL))
        )
    );
  }
});

/* Push bildirim desteği (gelecekte) */
self.addEventListener('push', (event) => {
  let data = { title: 'TOPRAK', body: 'Yeni bildiriminiz var.' };
  try {
    data = event.data.json();
  } catch (e) {
    /* varsayılan metin korunur */
  }
  event.waitUntil(
    self.registration.showNotification(data.title || 'TOPRAK', {
      body: data.body || '',
      icon: '/static/icons/icon-192.png',
      badge: '/static/icons/icon-192.png',
      data: data.url ? { url: data.url } : {}
    })
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || '/dashboard';
  event.waitUntil(self.clients.openWindow(url));
});
