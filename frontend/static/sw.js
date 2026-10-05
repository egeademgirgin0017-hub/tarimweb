/* TOPRAK — Service Worker (offline cache v1) */
const CACHE_NAME = 'toprak-cache-v1791216472913';
const OFFLINE_URL = '/login';

// Ngrok free-tier, tarayici benzeri isteklere JS/CSS/JSON yerine kendi uyari
// sayfasini (HTML, HTTP 200) dondurebiliyor. Bu baslik ngrok tarafinda uyarinin
// atlanmasini saglar; diger sunucular yok sayar. Ayni origin oldugu icin
// CORS preflight tetiklenmez.
function withSkipHeader(request) {
  if (request.mode === 'navigate') return request;
  try {
    const headers = new Headers(request.headers);
    headers.set('ngrok-skip-browser-warning', '1');
    return new Request(request, { headers });
  } catch (e) {
    // no-cors gibi kisitli modlarda header eklenemez; ayni origin oldugu icin
    // cors moduna yukseltmek guvenlidir (preflight olusmaz).
    try {
      const accept = request.headers.get('accept') || '*/*';
      return new Request(request.url, {
        mode: 'cors',
        credentials: 'same-origin',
        headers: { 'ngrok-skip-browser-warning': '1', Accept: accept }
      });
    } catch (e2) {
      return request;
    }
  }
}

// Flask uygulamasi her yanita X-Correlation-ID ekler; ngrok interstitial'inda
// bu baslik yoktur. Bu sayede uyari sayfasi onbellege asla yazilmaz.
function isRealAppResponse(res) {
  return res.ok && res.status === 200 && res.headers.has('x-correlation-id');
}

// Statik varlik (JS/CSS/gorsel): HTML kesinlikle onbellege yazilmaz.
function cacheStaticResponse(request, res) {
  if (!isRealAppResponse(res)) return;
  const type = res.headers.get('content-type') || '';
  if (type.includes('text/html')) return;
  const copy = res.clone();
  caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
}

// Sayfa gezinmesi: yalnizca gercek uygulama yaniti onbellege yazilir.
function cacheNavigationResponse(request, res) {
  if (!isRealAppResponse(res)) return;
  const copy = res.clone();
  caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
}

/* Yükleme: statik çekirdek dosyaları önden önbellekle.
   addAll yerine tek tek fetch: ngrok interstitial HTML'i önbelleğe sızmasın,
   tek bir dosyanın hatası install'ı çökertmesin. */
self.addEventListener('install', (event) => {
  const precache = [
    '/static/css/style.min.css',
    '/static/js/theme.js',
    '/static/session.js',
    '/static/icons/icon-192.png',
    '/static/icons/icon-512.png'
  ];
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) =>
        Promise.all(
          precache.map((path) =>
            fetch(withSkipHeader(new Request(path)))
              .then((res) => {
                if (!isRealAppResponse(res) ||
                    (res.headers.get('content-type') || '').includes('text/html')) {
                  return undefined;
                }
                return cache.put(path, res);
              })
              .catch(() => undefined)
          )
        )
      )
      .then(() => self.skipWaiting())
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
   - CSS/JS: network-first (online her zaman taze; 9.93)
   - Diger statik varliklar (ikon/font/gorsel): cache-first
   - API çağrıları: network-only (önbelleklenmez — taze veri)
   - Sayfa gezinmeleri: network-first, hata olursa önbellek/offline */
self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // API: hiç önbelleklenmez
  if (url.pathname.startsWith('/api/')) return;

  /* CSS/JS: NETWORK-FIRST. 9.93 bu strateji cache-first idi ve canli
     bir hatayi kullanicidan gizledi: duzeltme sunucuya hemen ulastigi
     halde tarayici `/static/` altinda eski `style.min.css`i onbellekten
     sunmaya devam etti. Statik dosyalar `cache-control: no-cache`
     tasidigi icin tarayici onbellegi kendisi dusururdu - ama service
     worker onu hic sorgulamadigi icik bu baslik hic okunmuyordu.
     Sonuc: duzeltme ancak IKINCI yuklemede gorunuyordu ve kullanici
     "hala yesil" diye geri bildiriyordu.
     Network-first ile online'yken dosya her zaman taze gelir; cevrimdisi
     davranis onbellek sayesinde aynen korunur. */
  const CSS_JS = /\.(css|js|mjs)$/i;
  if (url.pathname.startsWith('/static/') && CSS_JS.test(url.pathname)) {
    event.respondWith(
      fetch(withSkipHeader(req))
        .then((res) => {
          cacheStaticResponse(req, res);
          return res;
        })
        .catch(() => caches.match(req))
    );
    return;
  }

  // Diger statik varliklar (ikon/font/gorsel): cache-first
  if (url.pathname.startsWith('/static/')) {
    event.respondWith(
      caches.match(req).then(
        (hit) =>
          hit ||
          fetch(withSkipHeader(req)).then((res) => {
            cacheStaticResponse(req, res);
            return res;
          })
      )
    );
    return;
  }

  // Sayfa gezinmeleri: network-first, hata olursa onbellek/offline
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req)
        .then((res) => {
          cacheNavigationResponse(req, res);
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
