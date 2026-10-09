# Sağlık Taraması — 2026-10-09

Yerel sandbox'ta yapılan hızlı sağlık kontrolü (CI kapılarına paralel).
Hedef ortam: Debian 12 / Python 3.11.2 (proje `requires-python >=3.12` diyor).

## Özet

| Kapı | Komut | Sonuç |
|---|---|---|
| Test suite | `pytest tests -q --timeout=120` | **2103 test — 0 failed, 9 error, 18 skipped** (~316 sn) |
| Lint (kritik) | `flake8 app tests scripts ai --select=E9,F63,F7,F82` | ✅ 0 bulgu |
| Format | `black --check app ai tests scripts wsgi.py` | ✅ 266 dosya değişmez |
| Import sırası | `isort --check-only app ai tests scripts wsgi.py` | ✅ 0 bulgu |
| Tip kontrolü | `mypy app --ignore-missing-imports` | ✅ 135 dosya, 0 hata |
| Güvenlik | `bandit -r app -c pyproject.toml` | ✅ 0 bulgu (19350 satır) |

## 9 ERROR — ortam kaynaklı (kod hatası DEĞİL)

Tamamı `tests/test_css_regressions.py` içinde ve **setup aşamasında** düşüyor:

```
playwright._impl._errors.Error: BrowserType.launch: Executable doesn't exist at
  ~/.cache/ms-playwright/chromium_headless_shell-1148/chrome-linux/headless_shell
```

Tarayıcı indirildikten sonra hata `TargetClosedError`'a dönüşüyor; kök neden
headless Chromium'un istediği sistem kütüphanelerinin (libglib-2.0, libnss3,
libatk, libx11, libgbm, ...) imajda bulunmaması ve root olmadığı için
kurulamaması:

```
headless_shell: error while loading shared libraries: libglib-2.0.so.0:
  cannot open shared object file: No such file or directory
```

CI'da `python -m playwright install --with-deps chromium` adımı bu kütüphaneleri
kurar; sandbox'ta bu mümkün değil.

## 18 SKIP — ortam kaynaklı

- `tests/test_e2e.py` (9): çalışan sunucu (`E2E_BASE_URL`) gerekiyor
- `tests/test_e2e_playwright.py` (9): çalışan sunucu + Playwright gerekiyor

## Notlar / gözlem

- Uygulama kodunda **hiç başarısız test yok**; tüm kırmızılar tarayıcı/sunucu
  bağımlılığından.
- Çalıştırma ortamı Python 3.11 iken proje 3.12 hedefliyor; black bu yüzden
  "cannot parse code formatted for Python 3.12" uyarısı verdi (yine de geçti).
- Testler gerçek MongoDB (27017) + Redis (6379) ister; sandbox'ta ikisi de
  elle ayağa kaldırıldı (indirilen mongod + kaynaktan derlenen redis).
- Coverage kapısı (`--cov-fail-under=78`) bu koşuda ölçülmedi (süre nedeniyle).
