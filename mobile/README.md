# 📱 TOPRAK — Mobil (PWA)

Bu klasör, platformun **mobil uygulama** sürümünü içerir. Tarayıcı tabanlı
**PWA (Progressive Web App)** yaklaşımı kullanılır: telefon tarayıcısından
açılır, **"Ana ekrana ekle"** ile gerçek bir uygulama gibi kurulur ve offline
kabuk (shell) desteği alır.

## 📦 Klasör İçeriği

| Dosya | Açıklama |
|-------|----------|
| `index.html` | Mobil ana sayfa (tüm bölümlere menü, oturum özeti) |
| `manifest.json` | PWA manifest (ad, ikon, tema rengi, start_url) |
| `sw.js` | Service worker (offline cache + stale-while-revalidate) |
| `icons/` | Üretilen PWA ikonları (192x192 ve 512x512) |

> İkonları yeniden üretmek için: `python scripts/generate_pwa_icons.py`

## 🚀 Çalıştırma (Telefon + Bilgisayar Aynı WiFi)

1. Backend'i başlat:
   ```bash
   python wsgi.py
   ```
   Uygulama `0.0.0.0:8090` üzerinde yayında olur (LAN erişimi açık; port `FLASK_PORT` ile değişir).

2. Bilgisayarının yerel IP'sini bul:
   ```bash
   ipconfig   # Windows — "IPv4 Adresi"
   ```
   Örn: `192.168.1.25`

3. Telefonda tarayıcıyı aç ve şu adrese git:
   ```
   http://192.168.1.25:5000/mobile
   ```

   > ⚠️ Windows Güvenlik Duvarı 5000 portuna izin vermiyorsa ilk açılışta
   > "İzin ver" onayı gerekir. Ayrıca telefonun kapalı Wi-Fi korumasında
   > (ör. bazı Android cihazlarda) olmamasına dikkat et.

## 📲 Uygulama Olarak Kurma (Ana Ekrana Ekle)

- **Android (Chrome):** Menü → "Uygulamayı yükle" veya "Ana ekrana ekle"
- **iPhone/iPad (Safari):** Paylaş → "Ana Ekrana Ekle"

Kurulduktan sonra TOPRAK, tam ekran (standalone) ve ikonlu bir uygulama
gibi açılır.

## 🌐 Aynı Ağda Değilsen (Uzak Erişim)

PWA, `http://192.168.x.x` gibi **LAN adresinden** kurulursa güvenli bağlam
(Secure Context) sayılmayabilir — bazı tarayıcılar service worker'ı ve
"ana ekrana ekleme"yi yalnızca **HTTPS** altında açar.

Seçenekler:

1. **ngrok** (ücretsiz, hızlı):
   ```bat
   scripts\start_remote.bat
   ```
   Link otomatik alınır, QR kodlu sayfa tarayıcıda açılır ve `LINK.txt`'e
   yazılır. Verilen `https://xxxx.ngrok-free.dev/mobile` adresini telefonda aç.
   (`.env`'e `NGROK_DOMAIN` eklersen link hiç değişmez.)

2. **Tailscale / Cloudflare Tunnel** — daha kalıcı bir çözüm.

3. Her durumda `WEATHER_API_KEY` ve SMTP ayarları opsiyoneldir; uygulama
   bu ayarlar olmadan da tüm temel özelliklerle çalışır.

## 🧪 Doğrulama

Tüm testler hâlâ tek komutla çalışır:
```bash
pytest -q
```
`/mobile`, `/manifest.json` ve `/sw.js` uçları da smoke testini geçmelidir.