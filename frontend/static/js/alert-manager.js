// ========== ALERT MANAGEMENT ==========
async function loadAlerts() {
  try {
    const res = await api('/api/alerts?limit=50&unread_only=false');
    if (res.status === 200 && res.body) {
      renderAlerts(res.body.alerts);
      const unread = res.body.alerts.filter(a => !a.read).length;
      updateBadge(unread);
    }
  } catch (e) {
    console.error('Alert yükleme hatası:', e);
    const list = document.getElementById('bellList');
    if (list) list.innerHTML = '<div class="empty-note">Bildirimler yüklenemedi.</div>';
  }
}

function renderAlerts(alerts) {
  const list = document.getElementById('bellList');
  if (!list) return;

  if (!alerts || alerts.length === 0) {
    list.innerHTML = '<div class="empty-note">Yeni bildirim yok.</div>';
    return;
  }

  let html = '';
  alerts.forEach(a => {
    const sevClass = 'sev-' + (a.severity || 'low');
    const readCls = a.read ? 'read' : 'unread';
    const time = a.timestamp ? new Date(a.timestamp).toLocaleString('tr-TR') : '';
    const msg = escapeHtml(a.message || 'Bildirim içeriği yok');
    const dev = escapeHtml(a.device_id || '-');
    const type = escapeHtml(a.event_type || 'general');

    html += `
      <div class="alert-item ${readCls} ${sevClass}" data-id="${escapeHtml(a._id || '')}">
        <div class="alert-meta">
          <span class="alert-sev">${type}</span>
          <span class="alert-time">${time}</span>
        </div>
        <div class="alert-body">
          <div class="alert-msg">${msg}</div>
          <div class="alert-device">${dev}</div>
        </div>
        <div class="alert-actions">
          ${!a.read ? '<button class="btn-mark-read" onclick="markAlertRead(\'' + escapeHtml(a._id || '') + '\')">Okundu</button>' : ''}
          <button class="btn-delete" onclick="deleteAlert(\'' + escapeHtml(a._id || '') + '\')">Sil</button>
        </div>
      </div>
    `;
  });
  list.innerHTML = html;
}

async function markAlertRead(alertId) {
  try {
    const res = await api('/api/alerts/' + encodeURIComponent(alertId) + '/read', { method: 'PATCH' });
    if (res.status === 200) {
      loadAlerts();
      showToastNotification({ title: 'Bildirim', message: 'Alarm okundu olarak işaretlendi.' });
    }
  } catch (e) {
    console.error('Mark read hatası:', e);
  }
}

async function deleteAlert(alertId) {
  if (!confirm('Bu bildirimi silmek istediğinize emin misiniz?')) return;
  try {
    const res = await api('/api/alerts/' + encodeURIComponent(alertId), { method: 'DELETE' });
    if (res.status === 200) {
      loadAlerts();
    }
  } catch (e) {
    console.error('Delete alert hatası:', e);
  }
}

function updateBadge(count) {
  const badge = document.getElementById('bellBadge');
  if (!badge) return;
  if (count > 0) {
    badge.style.display = 'inline-block';
    badge.textContent = count;
  } else {
    badge.style.display = 'none';
  }
}

// Bell panel toggle
const bellBtn = document.getElementById('bellBtn');
const bellPanel = document.getElementById('bellPanel');
if (bellBtn && bellPanel) {
  bellBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    const isOpen = bellPanel.style.display === 'block';
    bellPanel.style.display = isOpen ? 'none' : 'block';
    if (!isOpen) loadAlerts();
  });
  document.addEventListener('click', (e) => {
    if (!bellPanel.contains(e.target) && e.target !== bellBtn) {
      bellPanel.style.display = 'none';
    }
  });
}

// Read all
const bellReadAll = document.getElementById('bellReadAll');
if (bellReadAll) {
  bellReadAll.addEventListener('click', async () => {
    try {
      const res = await api('/api/alerts?limit=50&unread_only=true');
      if (res.status === 200 && res.body) {
        for (const a of res.body.alerts) {
          await markAlertRead(a._id);
        }
      }
    } catch (e) {
      console.error('Read all hatası:', e);
    }
  });
}

// WebSocket alert entegrasyonu
const alertSocket = io('/alerts', { transports: ['websocket', 'polling'] });
alertSocket.on('connect', () => {
  alertSocket.emit('subscribe_alerts', {});
});
alertSocket.on('alert', (data) => {
  showToastNotification({
    title: 'Yeni Uyarı: ' + (data.device_id || 'Bilinmiyor'),
    message: data.message || 'Yeni bir bildirim geldi.',
  });
  loadAlerts();
});
