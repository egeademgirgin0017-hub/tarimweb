function authHeaders() {
  const token = localStorage.getItem('token');
  return token ? { Authorization: 'Bearer ' + token } : {};
}

// Ngrok free tier, tarayici-disi/programatik isteklere kendi uyari sayfasini doner.
// Bu header sadece ngrok tarafinda anlamlidir; diger sunucular yok sayar.
// Ayni origin oldugu icin CORS preflight tetiklemez.
function baseHeaders() {
  return { 'Content-Type': 'application/json', 'ngrok-skip-browser-warning': '1' };
}

// Cevabi guvenli sekilde coz: JSON beklenirken HTML gelirse (or. ngrok interstitial,
// proxy hata sayfasi) sayfayi kirmadan bildirilebilir bir sonuc dondur.
function parseBody(res) {
  const ct = res.headers.get('content-type') || '';
  if (!ct.includes('application/json')) {
    return res
      .text()
      .then((text) => ({ status: res.status, body: null, nonJson: true, text: text.slice(0, 200) }))
      .catch(() => ({ status: res.status, body: null, nonJson: true }));
  }
  return res
    .json()
    .then((body) => ({ status: res.status, body }))
    .catch(() => ({ status: res.status, body: null, nonJson: true }));
}

function requireAuth() {
  if (!localStorage.getItem('token')) {
    window.location.href = '/login';
    return false;
  }
  return true;
}

function logout() {
  try {
    navigator.sendBeacon('/api/authentication/logout', new Blob(['{}'], { type: 'application/json' }));
  } catch (e) { /* sessiz geç */ }
  localStorage.removeItem('token');
  localStorage.removeItem('deviceId');
  localStorage.removeItem('userName');
  localStorage.removeItem('userEmail');
  window.location.href = '/login';
}

function handleAuthError(status) {
  if (status === 401) {
    // Önce sessizce oturumu tazelemeyi dene; başarısızsa çıkışa zorla
    refreshSession().then(ok => { if (!ok) logout(); });
    return true;
  }
  return false;
}

// Access token süresi dolduğunda refresh_token cookie'si ile sessiz yenileme
let refreshingPromise = null;

function refreshSession() {
  if (!refreshingPromise) {
    refreshingPromise = fetch('/api/authentication/refresh', {
      method: 'POST',
      headers: baseHeaders(),
      body: '{}',
      credentials: 'same-origin'
    })
      .then(parseBody)
      .then(({ status, body }) => {
        if (status === 200 && body && body.token) {
          localStorage.setItem('token', body.token);
          if (body.name) localStorage.setItem('userName', body.name);
          if (body.email) localStorage.setItem('userEmail', body.email);
          return true;
        }
        return false;
      })
      .catch(() => false)
      .finally(() => { refreshingPromise = null; });
  }
  return refreshingPromise;
}


function applyUserChip() {
  const storedName = localStorage.getItem('userName');
  const storedEmail = localStorage.getItem('userEmail');
  const nameEl = document.getElementById('userName');
  const avatarEl = document.getElementById('avatarInit');
  const cityEl = document.getElementById('userCity');
  if (storedName && nameEl) {
    nameEl.textContent = storedName;
    if (avatarEl) avatarEl.textContent = storedName.charAt(0).toUpperCase();
  }
  if (storedEmail && cityEl) cityEl.textContent = storedEmail;
}

function bindLogout() {
  const btn = document.getElementById('logoutBtn');
  if (btn) btn.addEventListener('click', logout);
}

// PWA service worker kaydı (offline kabuk desteği) — sadece güvenli bağlamlarda
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => { /* sessiz geç */ });
  });
}

function api(path, options) {
  const opts = options || {};
  const headers = Object.assign(baseHeaders(), authHeaders(), opts.headers || {});
  return fetch(path, Object.assign({}, opts, { headers }))
    .then(parseBody)
    .then((result) => {
      // 401 → oturumu sessizce tazele ve isteği BİR kez tekrar dene
      if (result.status !== 401) return result;
      return refreshSession().then((ok) => {
        if (!ok) return result;
        const retryHeaders = Object.assign(baseHeaders(), authHeaders(), opts.headers || {});
        return fetch(path, Object.assign({}, opts, { headers: retryHeaders })).then(parseBody);
      });
    });
}


function escapeHtml(value) {
  return String(value == null ? '' : value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function fillFarmSelect(selectEl, farms, placeholder) {
  const opts = ['<option value="">' + (placeholder || 'Tarla seç') + '</option>']
    .concat(farms.map(f => '<option value="' + f._id + '">' + escapeHtml(f.name || 'Tarla') + '</option>'));
  selectEl.innerHTML = opts.join('');
}

// Admin linkini göster/gizle (tüm sayfalarda çalışır)
function initAdminLink() {
  const adminLink = document.getElementById('adminLink');
  if (!adminLink) return;
  const token = localStorage.getItem('token');
  if (!token) return;
  // Ortak api() kullanilir: ngrok-skip-browser-warning header'i ve 401
  // durumunda sessiz oturum yenileme burada da devreye girer.
  api('/api/users/me')
    .then(({ status, body }) => {
      if (status === 200 && body && body.role === 'admin') {
        adminLink.style.display = 'block';
      }
    })
    .catch(() => {});
}

// Sayfa yüklendiğinde admin linkini başlat
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initAdminLink);
} else {
  initAdminLink();
}
