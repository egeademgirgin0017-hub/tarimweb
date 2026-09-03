# 🌱 Tarım Platformu — Mobil Uygulama (React Native)

Akıllı tarım platformunun **Play Store'a yüklenecek** React Native (Expo) mobil uygulaması.

## Özellikler

- 🔐 E-posta/şifre ile giriş ve kayıt (JWT)
- 🌾 Tarla listesi, ekleme ve istatistikler (cihaz/ölçüm/vana özeti)
- 📡 Cihaz yönetimi: kayıt, durum rozetleri, detay + sensör simülasyonu
- 💧 Sulama yönetimi: vana aç/kapat, otomatik sulama kuralları (nem eşiği)
- 👤 Profil: kullanıcı bilgileri, bildirim tercihleri, uyarı eşikleri
- 🔔 Alt gezinme (bottom tabs) + Türkçe arayüz

## Ekranlar

| Ekran | Sayfa |
|-------|-------|
| Login / Register | Giriş + kayıt (yeşil tema) |
| Ana Sayfa | Özet kartlar + son cihaz verileri + tarlalar |
| Tarlar | Tarla listesi/ekleme + tarla istatistikleri |
| Cihazlar | Cihaz kayıt + son ölçümler + simülasyon |
| Sulama | Vanlar + otomatik kurallar |
| Profil | Bilgiler, tercihler, eşikler, çıkış |

## Kurulum

```bash
cd tarim-mobile
npm install   # .npmrc 'legacy-peer-deps=true' içerir
```

## Çalıştırma

```bash
npx expo start          # geliştirme sunucusu
npx expo start --android
npm run web
```

Telefonla test için Expo Go uygulamasını kurun ve aynı WiFi üzerinden
`exp://<bilgisayar-ip>:8081` adresini kullanın.

## API Bağlantısı

Backend REST API: `http://<bilgisayar-ip>:5000`

Adresi değiştirmek için: `src/config/api.js` içindeki `API_URL` sabitini
bilgisayarınızın yerel IP'si ile güncelleyin (örn. `http://192.168.1.124:5000`).

```js
export const API_URL = 'http://192.168.1.124:5000';
```

Kullanılan uçlar (grafik: <code>/api/authentication/login</code>,
<code>/api/users/register</code>, <code>/api/farms</code>,
<code>/api/devices</code>, <code>/api/sensors/data/:id</code>,
<code>/api/sensors/simulate</code>, <code>/api/irrigation</code>,
<code>/api/irrigation/rules</code>, <code>/api/users/me</code>,
<code>/api/users/preferences</code>, <code>/api/users/thresholds</code>).

## Teknolojiler

- React Native 0.73 + Expo SDK 50 (JavaScript)
- React Navigation (native-stack + bottom-tabs)
- AsyncStorage (token kalıcılığı)
- REST (fetch) — Apollo/GraphQL yok

## Play Store Derlemesi (EAS)

```bash
npm install -g eas-cli
eas login
eas build --platform android --profile preview   # test APK
eas build --platform android                     # Play Store AAB
```

Proje içinde `eas.json` hazırdır; may key etc. `eas credentials` ile tanımlanır.

## Not

Windows + Node 21+ ile yerel `expo export` yaparken Metro'nun `node:``
harici modül shimleri sorun çıkarabilir; bunun için
`node_modules/@expo/cli/build/src/start/server/metro/externals.js` dosyasına
`builtinModules` listesinden `node:` önekini sıyıran küçük bir yama uygulanmıştır:
`.map((x) => x.replace(/^node:/, ""))`.
EAS bulut derlemesi (Linux) bu sorundan etkilenmez.