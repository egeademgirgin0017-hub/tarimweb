function authHeaders() {
  const token = localStorage.getItem('token');
  return token ? { Authorization: 'Bearer ' + token } : {};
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
    logout();
    return true;
  }
  return false;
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
  const headers = Object.assign(
    { 'Content-Type': 'application/json' },
    authHeaders(),
    opts.headers || {}
  );
  return fetch(path, Object.assign({}, opts, { headers })).then(res =>
    res.json().then(body => ({ status: res.status, body }))
  );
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
