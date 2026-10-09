# Sağlık Taraması ve Sistem Kontrol Merkezi — 2026-10-09

Yerel sandbox'ta (root'suz Debian 12 / Python 3.11.2) yapılan tam CI
eşdeğeri koşu ve eklenen kill-switch özelliğinin özeti.

## 1) Son durum: TÜMÜ YEŞİL

| Kapı | Komut | Sonuç |
|---|---|---|
| Test suite | `pytest tests -q --timeout=120` | **2128 test — 0 failed, 0 error, 0 skipped** (~315 sn) |
| Lint (kritik) | `flake8 app tests scripts ai --select=E9,F63,F7,F82` | ✅ 0 bulgu |
| Format | `black --check app ai tests scripts wsgi.py` | ✅ 269 dosya değişmez |
| Import sırası | `isort --check-only …` | ✅ 0 bulgu |
| Tip kontrolü | `mypy app --ignore-missing-imports` | ✅ 137 dosya, 0 hata |
| Güvenlik | `bandit -r app -c pyproject.toml` | ✅ 0 bulgu |
| Test kalitesi | `scripts/assert_quality.py --baseline …` | ✅ 0 doğrulamasız / 4 yalnız-kod (baseline ile eşit) |
| CSS minify | `scripts/minify_css.py --check` | ✅ senkron |

Başlangıçta 9 ERROR + 1 FAILED vardı; hepsi kapatıldı (aşağıda).

## 2) Düzeltilen gerçek hatalar

### 2.1 `_close_oldest_session` belirsiz seçim yapıyordu (flaky test)
`app/services/session.py` yalnızca `created_at`'e göre sıralıyordu.
MongoDB datetime'ı **milisaniye** çözünürlüğünde sakladığı için art arda
oluşturulan oturumlar aynı değere düşüyor ve "en eski" seçimi tie-break'e
bağlı kalıyordu → `test_max_sessions_rotates_oldest` kararsızdı.
Sıralamaya ikinci anahtar olarak `_id` eklendi (izole koşuda 10/10).

### 2.2 Sessizce atlanan MongoDB ping testi
`tests/test_comprehensive.py` `db.command("ping")` çağırıyordu; `db` bir
`Collections` nesnesi (property tabanlı koleksiyon erişimi) ve `command`
metodu **yok**. `AttributeError`, `except Exception` tarafından yutuluyor
ve test her koşuda SKIP oluyordu — yani MongoDB erişilemez olsa da yeşil
kalıyordu. Doğru erişim `db_instance.command("ping")`.

### 2.3 Kalıcı skip'ler (9 test hiç çalışmıyordu)
`tests/test_e2e_playwright.py` içindeki 9 test `@pytest.mark.skip` ile
**kalıcı** kapatılmıştı. Kalıcı skip yeşil görünür ama sıfır kapsam
demektir. Koşula bağlı skip'e çevrildi: sunucu varsa gerçek test koşar,
yoksa gerekçeli atlanır. Ayrıca içlerindeki bayat iddialar düzeltildi:

* login formu artık `input[type=email]` değil, telefon **veya** e-posta
  kabul eden `#identifier` + `#pw` kullanıyor;
* `/dashboard` sunucu tarafında yönlendirmiyor (200 döner), istemci
  tarafında `location.href='/login'` ile gidiyor → test URL bekliyor.

### 2.4 Yedek drill'i Windows'a sabitlenmişti
`tests/test_api_backup.py` araç dizinini
`mongodb-database-tools-windows-x86_64-100.10.0` olarak sabitlemişti;
Linux'ta ve CI'da (ubuntu) bu yol hiç var olmadığı için gerçek
`mongodump`/`mongorestore` drill'i **her zaman** atlanıyordu. Yol artık
platforma göre aranıyor (önce `PATH`, sonra `~/mongodb-tools/*/bin`).

## 3) Yeni özellik: Sistem Kontrol Merkezi (kill-switch)

Amaç: bir alt sistem hata verdiğinde tüm platformu durdurmak yerine
yalnızca o bileşeni devre dışı bırakmak.

### 3.1 Altyapı — `app/services/feature_flags.py`
* Bayraklar MongoDB'de (`feature_flags`) kalıcı; 5 sn TTL'li önbellek,
  yönetici değişikliğinde **anında** geçersiz kılınır.
* **Fail-open**: bayraklar okunamazsa sistem KAPANMAZ, tüm özellikler
  açık varsayılır. Kesinti sırasında kill-switch yeni kesinti üretmez.
* **Kritik bileşenler kapatılamaz**: `auth`, `database`, `iot_devices`
  (DB'ye elle "kapalı" yazılsa bile çalışır kalır).
* **En uzun önek kazanır**: `/api/iot/ota` → `ota`, `/api/iot/devices`
  → `iot_devices`.

### 3.2 Yaptırım — `app/core/middleware.py`
`before_request` içinde; kapalı bir özelliğe gelen istek
`503 {"code": "feature_disabled", "feature": ...}` + `Retry-After: 60`
alır. `/health`, `/metrics`, `/static`, `/admin/login`, `/admin/control`
ve `/api/admin/control` **asla** kapatılmaz (yönetici kilitli kalmasın).

### 3.3 API — `app/admin/control.py`
| Uç | Yöntem | İş |
|---|---|---|
| `/api/admin/control/features` | GET | Liste + güvenli mod + istatistik |
| `/api/admin/control/features/<key>` | POST | Aç/kapat (gerekçe ile) |
| `/api/admin/control/safe-mode` | POST | Güvenli mod: kritik olmayanları kapat |
| `/api/admin/control/log` | GET | Son değişiklikler (denetim kaydından) |

Hepsi admin yetkisi ister; her değişiklik `audit_logs`'a yazılır.

### 3.4 Arayüz — `/admin/control`
Siyah tonlu (`#0a0a0c` zemin), **temadan bağımsız** koyu sayfa; açık tema
seçili olsa bile koyu kalır. 16 bileşen kartı (anahtar, durum etiketi,
Çekirdek rozeti, gerekçe alanı), Güvenli Mod master anahtarı, toplu
işlemler ve son değişiklikler tablosu. Değişiklikler anında uygulanır.

## 4) Sandbox notu (root yok)
Bu ortamda CI'ı koşturmak için gereken root'suz kurulum: pip için venv +
proxy CA (`--cert /etc/mitm/ca.crt`), MongoDB tarball'ı, Redis'in kaynaktan
derlenmesi, Chromium sistem kütüphanelerinin `.deb`'lerden `/tmp`'ye
çıkarılıp `LD_LIBRARY_PATH` ile verilmesi ve fontconfig'in sysroot'taki
DejaVu'ya yönlendirilmesi. İstenirse tek bir `scripts/sandbox_ci.sh`
olarak repoya eklenebilir.
