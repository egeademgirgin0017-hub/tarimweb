/**
 * TOPRAK — Web Push istemcisi
 * ===========================
 * Service worker + push aboneliği yönetimi.
 *
 * Kullanım (HTML içinde):
 *   <script src="/static/js/push-client.js" defer></script>
 *   <button id="push-enable-btn" onclick="TOPRAKPush.enable()">Bildirimleri Aç</button>
 *
 * API:
 *   TOPRAKPush.enable()      → izim iste + abone ol + backend'e kaydet
 *   TOPRAKPush.disable()     → aboneliği iptal et (browser + backend)
 *   TOPRAKPush.status()      → { supported, subscribed }
 */
(function () {
  "use strict";

  // 9.34: buradaki deger `.../push/service` idi ve hicbir yerde tanimli
  // degildi. `API + "/vapid-public-key"` vb. ile kurulan uc'lar 404
  // donuyordu, yani push aboneligi tamamen calismiyordu.
  // KAYITLI yol `/api/push` (bkz. app/push/routes.py).
  var API = "/api/push";

  function token() {
    try {
      return (
        localStorage.getItem("token") ||
        localStorage.getItem("access_token") ||
        (window.TOPRAKAuth && window.TOPRAKAuth.getToken && window.TOPRAKAuth.getToken()) ||
        ""
      );
    } catch (e) {
      return "";
    }
  }

  function authHeaders(extra) {
    var h = extra || {};
    var t = token();
    if (t) h["Authorization"] = "Bearer " + t;
    h["Content-Type"] = "application/json";
    return h;
  }

  function urlBase64ToUint8Array(base64String) {
    var padding = "=".repeat((4 - (base64String.length % 4)) % 4);
    var base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
    var raw = window.atob(base64);
    var output = new Uint8Array(raw.length);
    for (var i = 0; i < raw.length; ++i) output[i] = raw.charCodeAt(i);
    return output;
  }

  function getSW() {
    if (!("serviceWorker" in navigator)) return Promise.reject(new Error("no-sw"));
    return navigator.serviceWorker.ready;
  }

  /** Tarayıcı izni iste + abonelik oluştur + backend'e kaydet. */
  function enable() {
    if (!("PushManager" in window)) {
      return Promise.reject(new Error("Push desteklenmiyor"));
    }
    var keyUrl = API + "/vapid-public-key";

    return fetch(keyUrl, { headers: authHeaders() })
      .then(function (r) {
        if (!r.ok) throw new Error("VAPID key alınamadı (" + r.status + ")");
        return r.json();
      })
      .then(function (d) {
        if (!d.publicKey) throw new Error("VAPID key boş (sunucu yapılandırması)");
        return getSW().then(function (reg) {
          return Notification.requestPermission().then(function (perm) {
            if (perm !== "granted") throw new Error("Bildirim izni verilmedi");
            return reg.pushManager
              .getSubscription()
              .then(function (existing) {
                if (existing) return existing;
                return reg.pushManager.subscribe({
                  userVisibleOnly: true,
                  applicationServerKey: urlBase64ToUint8Array(d.publicKey),
                });
              })
              .then(function (sub) {
                var raw = sub.toJSON();
                return fetch(API + "/subscribe", {
                  method: "POST",
                  headers: authHeaders(),
                  body: JSON.stringify({ subscription: raw }),
                }).then(function (r2) {
                  if (!r2.ok) throw new Error("Abonelik kaydedilemedi");
                  return raw;
                });
              });
          });
        });
      });
  }

  /** Aboneliği hem tarayıcıdan hem backend'den kaldır. */
  function disable() {
    return getSW()
      .then(function (reg) {
        return reg.pushManager.getSubscription();
      })
      .then(function (sub) {
        if (!sub) return { removed: false };
        var endpoint = sub.endpoint;
        var p = fetch(API + "/unsubscribe", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ endpoint: endpoint }),
        });
        return Promise.all([p, sub.unsubscribe()]).then(function () {
          return { removed: true };
        });
      });
  }

  /** Mevcut durum: { supported, subscribed } */
  function status() {
    var supported =
      "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
    if (!supported) return Promise.resolve({ supported: false, subscribed: false });
    return getSW()
      .then(function (reg) {
        return reg.pushManager.getSubscription();
      })
      .then(function (sub) {
        return { supported: true, subscribed: !!sub };
      })
      .catch(function () {
        return { supported: true, subscribed: false };
      });
  }

  window.TOPRAKPush = { enable: enable, disable: disable, status: status };

  // data-push-enable butonları otomatik bağlanır
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-push-enable]").forEach(function (btn) {
      btn.addEventListener("click", function (e) {
        e.preventDefault();
        var original = btn.textContent;
        btn.disabled = true;
        btn.textContent = "İsteniyor…";
        enable()
          .then(function () {
            btn.textContent = "✓ Bildirimler açık";
            setTimeout(function () {
              btn.textContent = original;
              btn.disabled = false;
            }, 2500);
          })
          .catch(function (err) {
            btn.textContent = err && err.message === "Bildirim izni verilmedi"
              ? "İzin reddedildi"
              : "Hata: " + (err.message || err);
            setTimeout(function () {
              btn.textContent = original;
              btn.disabled = false;
            }, 3500);
          });
      });
    });
  });
})();
