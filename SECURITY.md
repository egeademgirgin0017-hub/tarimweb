# Güvenlik Politikası (SECURITY)

**TOPRAK Tarım Platformu** için güvenlik açığı bildirim ve müdahale süreci.

## Desteklenen sürümler

| Sürüm | Destek | Not |
|---|---|---|
| `main` / `develop` | ✅ | Aktif geliştirme |
| Son yayın (tag) | ✅ | Günlük dağıtım |
| 2+ sürüm geri | ❌ | Yalnız güvenlik yaması |

## 🔴 Açık bildirimi — sorumluluk sizde

Bu projeyi kullanıyorsanız, bir güvenlik açığı **bulduğunuzu** varsayın ve
**önce bize bildirin**. İnternete açık bir şekilde paylaşmadan önce
tarafımıza ulaşın.

### Nereye

GitHub **Security Advisories** (tercih edilen):
👉 https://github.com/egeademgirgin0017-hub/tarimweb/security/advisories/new
→ `Report a vulnerability`

Bu kanal yalnızca **projeyi gören yetkili kişilerle** paylaşılır ve
gizlilik sağlar.

E-posta alternatifi: depo sahibine özel iletişim adresi.

### Ne verin (acil değilse ayrıntı yeter)

- Açığın **kısa tanımı** ve etkilediği bileşen
- **Adım adım yeniden üretim** (tercihen `curl` / HTTP isteği örneği)
- Etki: veri okuma/yazma, yetki yükseltme, kimlik doğrulama atlama vb.
- Test edilen sürüm/commit

**Gerekmiyor:** hata ayıklama ayrıntıları, ilk bulgu olduğunuzu söyleyen
ifadeler, "bir araştırmacı olarak" tanıtımı. Yayın öncesi inceleme yapıyoruz.

### Beklenen süre

| Aşama | Süre |
|---|---|
| **İlk yanıt** (onay + değerlendirme başladı) | **72 saat** |
| Önem derecesi kararı ve dava (issue) açılışı | **7 gün** |
| Düzeltme PR'ı (kritik/seviye yüksekse) | kritik: **14 gün**, orta: **30 gün** |
| Yama ve sürüm duyurusu | kullanıcılar için **24 saat** sonra |

72 saati aşarsak **bir kez kısa notla** hatırlatma göndermekten çekinmeyin —
neredeyse hiçbir bildirim bunu aşmaz.

### Sorumluluklarımız

- Açığı **doğruladığımızı** teyit edeceğiz
- Düzeltmeyi **bir PR ile** teslim edeceğiz
- Düzeltmeden sonra **iyimser bağlantı** yayımlanacak (reporter'ın adı,
  isterse)
- Kritik açıklar için kullanıcılara **yayın notu** ekleyeceğiz

### Beyaz şart (koşullara uymuyorsanız bildirim yapmış sayılmaz)

- Bulmayı **en az 90 gün** fark etmemek
- **Veri silme/yok etme**, kalıcı zarar, kimlik avı
- Erişim kontrolünü **atlatmadan** ötesine geçmek (kapsam dışı)
- Üçüncü tarafları **hedeflemek** (kendiniz olmayan sistemler)
- Açığı **Kamuya açık** paylaşmadan önce bize bildirmemek

**Hedef sistem** (bu repo) üzerinde test için gerekli olmadığı hâlde erişim
gerekiyorsa önceden yazılı izin alın. Rastgele bulgu paylaşımı için
sorumluluk kabul edilemez.

## Güvenlik kontrolleri (bu depoda)

| Alan | Durum |
|---|---|
| Statik güvenlik taraması | `bandit` — CI'da her koşuda |
| Bağımlılık taraması | `pip-audit` — CI'da her koşuda |
| Konteyner taraması | `Trivy` — CI'da her koşuda |
| Mobil bağımlılık taraması | `Trivy` + ikinci tarayıcı kapısı |
| Gizli anahtar sızıntısı | `.env` git dışında; `SECRET_KEY` üretimde fail-fast |
| Kimlik doğrulama | JWT + cihaz token'ları (hash'li saklanır) |
| Yetki denetimi | Her API ucu korumalı; korumasız **0** |

Ayrıntılar için günlük denetim kayıtlarına bakın: [`GUNLUK_KONTROL.md`](GUNLUK_KONTROL.md).

## Bilinen sınırlar (dürüstlük notu)

Şu anda **açık olarak kapatılmamış** iki konu var; ikisi de günlükte kayıtlı: 

1. **Firmware imza doğrulaması yalnız sunucuda.** OTA dağıtımı SHA256
   özetini sunucu tarafında doğrular; **cihaz tarafındaki doğrulama kodu
   repoda yok**. Sunucu kontrolü tek başına yetmez — cihaz güvenliği hâlâ
   açık bir borçtur. (Bkz. `app/iot/ota.py::get_firmware_binary` docstring)
2. **Tarayıcı tabanlı istemci XSS temizliği.** Girdi doğrulama şema
   katmanında; çıktı tarafında HTML kaçışı her şablanda eşit değil.

Bunları "düzeltilmiş" gibi sunmuyoruz; kapatılmaları gerekiyor.

## İletişim

Sorular ve **gerçek acil olmayan** güvenlik danışmanlığı için depo sahibine
yazabilirsiniz. Gerçek açıklar için yukarıdaki **advisories** kanalını kullanın.
