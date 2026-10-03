# Katkı Rehberi (CONTRIBUTING)

**TOPRAK Tarım Platformu** — açık tarla, sulama, IoT ve sensör yönetimi.

Katkıda bulunmak için teşekkürler. Bu rehber, bir PR'ın CI'da **yeşil olması**
için gerekenleri ve projedeki kod beklentilerini özetler.

---

## Hızlı başlangıç

```powershell
# 1) Bağımlılıklar (kilitli sürümler + hash doğrulaması)
python -m pip install -r requirements-dev.lock

# 2) Ortam değişkenleri
copy .env.example .env
#   .env içindeki SECRET_KEY, MONGO_URI ve SMTP_* değerlerini doldurun.

# 3) Servisler (Docker ile)
docker compose up -d          # MongoDB + Redis

# 4) Testler
python -m pytest tests -q
```

**Gereksinimler:** Python 3.12+ · Node 20+ · MongoDB 7/8 · Redis 7
(Docker Compose ikisini de ayağa kaldırır.)

---

## 🔴 PR göndermeden önce — kapıları yerelde çalıştırın

CI 6 ayrı iş yapar. Aynısını yerelde çalıştırmak en hızlı geri bildirim
yoludur:

```powershell
# Format (pyproject tek kaynak)
python -m black app ai tests scripts wsgi.py
python -m isort app ai tests scripts wsgi.py

# Lint + tip
python -m flake8 app tests scripts --count --select=E9,F63,F7,F82
python -m mypy app --ignore-missing-imports

# Güvenlik
python -m bandit -r app -c pyproject.toml
python -m pip_audit --local

# Testler (CI ile birebir aynı bayraklar)
$env:MONGO_DB_NAME = "tarim_web_test"
python -m pytest tests -q --cov=app --cov=ai --cov-branch --cov-fail-under=78

# Test kalitesi kapısı (sayılar ARTIRILAMAZ)
python scripts/assert_quality.py --baseline .test-quality-baseline.json `
    --fail-on-regression --max-no-assert 0 --max-status-only 27
```

Son ikisini atlamak en sık yapılan hatadır; ikisi de CI'da kırmızı verir.

### Frontend / mobil değişikliği varsa

```powershell
cd frontend && npm ci && npx esbuild --bundle && npx postcss
cd ../tarim-mobile && npm ci
```

---

## 📦 Bağımlılık ekliyorsanız — iki dosya birlikte

`requirements*.txt` **kilit dosyalarını üretir**. `.txt` değişti ama `.lock`
yenilenmediyse CI kırılır:

```powershell
python -m pip install uv==0.12.17
uv pip compile --python-version 3.12 --python-platform linux --generate-hashes `
    --output-file requirements.lock requirements.txt
uv pip compile --python-version 3.12 --python-platform linux --generate-hashes `
    --output-file requirements-dev.lock requirements.txt requirements-dev.txt
```

**Dört dosyayı da** (`requirements.txt`, `requirements-dev.txt` ve iki `.lock`)
tek PR'da commit edin.

> ⚠️ **Sürüm notu:** CI'da Python 3.12 kullanılır. Bazı paketler 3.14'te
> kurulamaz (`backports-zstd` gibi); `pip install -r requirements-dev.lock`
> yerel hatanızı çözebilir ama lock dosyası 3.12'ye göre üretilmelidir.

**CVE'li sürüm eklemeyin.** CI `pip-audit` ile bunu kırar.

---

## 🧪 Test yazma kuralları

Proje kendi test kalitesi kapısını işletir (`scripts/assert_quality.py`).
İki kural **ihlal edilemez**:

### 1. Her test gerçekten bir şey doğrulamalı

```python
# ❌ YANLIŞ — hiçbir şey doğrulamaz, limit çalışmasa da yeşil
assert response.status_code in [200, 201, 401]

# ❌ YANLIŞ — kalkanla hiçbir şey doğrulanmadan geçer
if response.status_code == 200:
    assert "results" in response.get_json()

# ✅ DOĞRU — durum + gövde
assert response.status_code == 200, response.get_data(as_text=True)
assert response.get_json()["count"] == len(response.get_json()["farms"])
```

Yalnız HTTP kodu doğrulayan testler `status_only` sayılır; sayı **azalamaz**
(ratchet). Şu an taban değer **27**.

### 2. Yetki gerektiren testler kimlikli olmalı

```python
# ❌ Kimlik gönderilmiyor → hep 401 alır, test sahte yeşil
client.post("/api/farms/x/irrigation-schedules", json={...})

# ✅
token = register_and_login(client)
client.post(url, json={...}, headers=auth_headers(token))
```

**"Kimliksiz erişim reddedilmeli"** testlerinde `anon_client` kullanın —
`client` login cookie'si taşıdığı için kimliksiz sayılmaz:

```python
def test_guard(anon_client):
    assert anon_client.get("/api/farms").status_code == 401
```

---

## 🗂️ Proje yapısı

```
app/
  authentication/   giriş, JWT, 2FA
  devices/          cihaz servisi (izinli kalınlık ≤300 satır hedefi)
  irrigation/       sulama planlama
  farms/            tarla CRUD + alt kaynaklar
  iot/              cihaz haberleşme, OTA
  admin/            yönetim paneli uçları
ai/                 ML katmanı (puanlamaya dahil değil)
frontend/           şablonlar + statik varlıklar
tests/              pytest (unit + entegrasyon)
scripts/assert_quality.py   test kalitesi kapısı
```

**Katman kuralı:** `routes.py` yalnız HTTP'yi bilir; iş mantığı `service.py`
veya `schemas/` içinde. Route dosyası 300 satırı aşarsa bölün.

---

## ✅ Commit mesajı

```
<tip>(<kapsam>): <kısa özet, emir kipinde>

<gerekçe: ne değişti, neden>

Tip: fix | feat | refactor | docs | test | chore | perf
Kapsam: devices | irrigation | auth | farms | iot | web | ci | docs
```

**Örnek:**
```
fix(devices): düz durum ucunda enum doğrulaması eksikti

PATCH /api/devices/<id>/status herhangi bir status yazıyordu;
"hacked" gibi geçersiz değerler kalıcı olarak kaydediliyordu.
Aynı sınıftan hata PATCH /api/devices/<id>/status yolunda da vardı.
```

---

## 🚫 Kesinlikle yapılmayacaklar

| ❌ | Neden |
|---|---|
| `except Exception: pass` | Hataları yutar; CI'da AST kilidi var |
| `print(...)` yerine `logger` | Üretim logları print'i görmez |
| Testte `time.sleep(120)` | CI'da 120 sn zaman aşımı var |
| `requirements*.txt`'i tek başına değiştirmek | Lock senkronizasyonu kırılır |
| `.env`'yi commit etmek | Sırr sızdırır (`.gitignore`'da) |
| `pragma: no cover` eklemek | Test kapsamını yapay olarak düşürür |
| Üretim hatasını testi zayıflatarak gizlemek | Sonuç: sahte yeşil test |
| Doğrulamasız test (`assert` yok) | Kalite kapısı reddeder |

---

## 📋 PR açmadan önce kontrol listesi

- [ ] `black` + `isort` çalıştırıldı
- [ ] `flake8` (E9,F63,F7,F82) temiz
- [ ] `bandit` uyarı üretmiyor
- [ ] `pytest` tam yeşil — **yeni** testler gerçekten bir şey doğruluyor
- [ ] `assert_quality.py` tavan aşmıyor (status_only **27**'de kaldı)
- [ ] Yeni test yazıldıysa kapsam oranı düşmedi
- [ ] Bağımlılık eklendiyse **4** requirements dosyası birlikte güncellendi
- [ ] `.env`, `*.log`, `*.pid` commit edilmedi

---

## 📚 Ayrıca bakın

- Günlük denetim kayıtları: [`GUNLUK_KONTROL.md`](GUNLUK_KONTROL.md)
- Mimari kararlar: [`docs/ADR.md`](docs/ADR.md)
- API sözleşmesi: [`docs/API.md`](docs/API.md)
- Dağıtım: [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)
- Güvenlik bildirimi: [`SECURITY.md`](SECURITY.md)
