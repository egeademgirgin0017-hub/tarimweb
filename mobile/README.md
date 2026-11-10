# ğŸ“± TOPRAK â€” Mobil (PWA)

Bu klasÃ¶r, platformun **mobil uygulama** sÃ¼rÃ¼mÃ¼nÃ¼ iÃ§erir. TarayÄ±cÄ± tabanlÄ±
**PWA (Progressive Web App)** yaklaÅŸÄ±mÄ± kullanÄ±lÄ±r: telefon tarayÄ±cÄ±sÄ±ndan
aÃ§Ä±lÄ±r, **"Ana ekrana ekle"** ile gerÃ§ek bir uygulama gibi kurulur ve offline
kabuk (shell) desteÄŸi alÄ±r.

## ğŸ“¦ KlasÃ¶r Ä°Ã§eriÄŸi

| Dosya | AÃ§Ä±klama |
|-------|----------|
| `index.html` | Mobil ana sayfa (tÃ¼m bÃ¶lÃ¼mlere menÃ¼, oturum Ã¶zeti) |
| `manifest.json` | PWA manifest (ad, ikon, tema rengi, start_url) |
| `sw.js` | Service worker (offline cache + stale-while-revalidate) |
| `icons/` | Ãœretilen PWA ikonlarÄ± (192x192 ve 512x512) |

> Ä°konlarÄ± yeniden Ã¼retmek iÃ§in: `python scripts/generate_pwa_icons.py`

## ğŸš€ Ã‡alÄ±ÅŸtÄ±rma (Telefon + Bilgisayar AynÄ± WiFi)

1. Backend'i baÅŸlat:
   ```bash
   python wsgi.py
   ```
   Uygulama `0.0.0.0:8000` Ã¼zerinde yayÄ±nda olur (LAN eriÅŸimi aÃ§Ä±k; port `FLASK_PORT` ile deÄŸiÅŸir).

2. BilgisayarÄ±nÄ±n yerel IP'sini bul:
   ```bash
   ipconfig   # Windows â€” "IPv4 Adresi"
   ```
   Ã–rn: `192.168.1.25`

3. Telefonda tarayÄ±cÄ±yÄ± aÃ§ ve ÅŸu adrese git:
   ```
   http://192.168.1.25:5000/mobile
   ```

   > âš ï¸ Windows GÃ¼venlik DuvarÄ± 5000 portuna izin vermiyorsa ilk aÃ§Ä±lÄ±ÅŸta
   > "Ä°zin ver" onayÄ± gerekir. AyrÄ±ca telefonun kapalÄ± Wi-Fi korumasÄ±nda
   > (Ã¶r. bazÄ± Android cihazlarda) olmamasÄ±na dikkat et.

## ğŸ“² Uygulama Olarak Kurma (Ana Ekrana Ekle)

- **Android (Chrome):** MenÃ¼ â†’ "UygulamayÄ± yÃ¼kle" veya "Ana ekrana ekle"
- **iPhone/iPad (Safari):** PaylaÅŸ â†’ "Ana Ekrana Ekle"

Kurulduktan sonra TOPRAK, tam ekran (standalone) ve ikonlu bir uygulama
gibi aÃ§Ä±lÄ±r.

## ğŸŒ AynÄ± AÄŸda DeÄŸilsen (Uzak EriÅŸim)

PWA, `http://192.168.x.x` gibi **LAN adresinden** kurulursa gÃ¼venli baÄŸlam
(Secure Context) sayÄ±lmayabilir â€” bazÄ± tarayÄ±cÄ±lar service worker'Ä± ve
"ana ekrana ekleme"yi yalnÄ±zca **HTTPS** altÄ±nda aÃ§ar.

SeÃ§enekler:

1. **ngrok** (Ã¼cretsiz, hÄ±zlÄ±):
   ```bat
   scripts\start_remote.bat
   ```
   Link otomatik alÄ±nÄ±r, QR kodlu sayfa tarayÄ±cÄ±da aÃ§Ä±lÄ±r ve `LINK.txt`'e
   yazÄ±lÄ±r. Verilen `https://xxxx.ngrok-free.dev/mobile` adresini telefonda aÃ§.
   (`.env`'e `NGROK_DOMAIN` eklersen link hiÃ§ deÄŸiÅŸmez.)

2. **Tailscale / Cloudflare Tunnel** â€” daha kalÄ±cÄ± bir Ã§Ã¶zÃ¼m.

3. Her durumda `WEATHER_API_KEY` ve SMTP ayarlarÄ± opsiyoneldir; uygulama
   bu ayarlar olmadan da tÃ¼m temel Ã¶zelliklerle Ã§alÄ±ÅŸÄ±r.

## ğŸ§ª DoÄŸrulama

TÃ¼m testler hÃ¢lÃ¢ tek komutla Ã§alÄ±ÅŸÄ±r:
```bash
pytest -q
```
`/mobile`, `/manifest.json` ve `/sw.js` uÃ§larÄ± da smoke testini geÃ§melidir.
