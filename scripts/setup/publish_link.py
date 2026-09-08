"""TOPRAK — ngrok Link Yayıncısı (otomatik link alma / gösterme / yollama)

Ne yapar?
  1. ngrok çalışmıyorsa başlatır (.env'de NGROK_DOMAIN varsa sabit alan adıyla)
  2. Public link'i ngrok API'sinden otomatik çeker
  3. Link'i LINK.txt'e yazar + link.html sayfası üretip QR kodla tarayıcıda açar
  4. .env'de TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID varsa linki Telegram'a yollar

Kullanım:  python scripts/publish_link.py
"""

import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

import requests
from dotenv import load_dotenv

# scripts/setup/publish_link.py -> proje kokune ulasmak icin 3 ust dizin
BASE_DIR = Path(__file__).resolve().parent.parent.parent
GENERATED_DIR = BASE_DIR / "generated"
GENERATED_DIR.mkdir(exist_ok=True)
LINK_TXT = GENERATED_DIR / "LINK.txt"
ADMIN_LINK_TXT = GENERATED_DIR / "ADMIN_LINK.txt"
LINK_HTML = GENERATED_DIR / "link.html"
QR_PNG = GENERATED_DIR / "link_qr.png"
QR_ADMIN_PNG = GENERATED_DIR / "link_admin_qr.png"
NGROK_API = "http://127.0.0.1:4040/api/tunnels"

load_dotenv(BASE_DIR / ".env")


def ngrok_running() -> bool:
    """ngrok yerel API'si ayakta mı?"""
    try:
        requests.get(NGROK_API, timeout=2)
        return True
    except requests.RequestException:
        return False


def start_ngrok() -> None:
    """ngrok'u .env ayarlarına göre başlatır."""
    if os.name == "nt":
        # Eski ngrok süreçlerini temizle (port çakışmasını önler)
        subprocess.run(["taskkill", "/f", "/im", "ngrok.exe"], capture_output=True)
    domain = os.getenv("NGROK_DOMAIN", "").strip()
    # Hedef adres .env'deki NGROK_LOCAL_PORT ya da varsayilan 127.0.0.1:8090.
    # 'localhost' kullanMA: IPv6'ya (::1) cozulur, Docker backend gibi
    # baska bir dinleyiciye dusebilir. IPv4 adresi ile dogru surece baglanir.
    local_addr = os.getenv("NGROK_LOCAL_PORT", "").strip() or "127.0.0.1:8090"
    cmd = [
        "ngrok",
        "http",
        local_addr,
        "--log=stdout",
        "--response-header-add=ngrok-skip-browser-warning:1",
    ]
    if domain:
        cmd.append(f"--domain={domain}")
    print(
        f"  ngrok baslatiliyor{' (sabit domain: ' + domain + ')' if domain else ''}..."
    )
    subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )


def get_public_url(timeout_s: int = 40) -> str:
    """ngrok API'sinden HTTPS public link'i bekleyip döndürür."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            tunnels = requests.get(NGROK_API, timeout=3).json().get("tunnels", [])
            for t in tunnels:
                url = t.get("public_url", "")
                if url.startswith("https://"):
                    return url
        except requests.RequestException:
            pass
        time.sleep(1.5)
    raise RuntimeError("ngrok linki zamaninda alinamadi (40 sn)")


def write_link_files(url: str) -> None:
    """LINK.txt + QR kodlu link.html üretir ve tarayıcıda açar.

    Ayrıca admin panel linki (aynı sunucu, /admin yolu) için
    ADMIN_LINK.txt + admin QR'ı üretir ve HTML sayfasına ayrı kart olarak ekler.
    """
    admin_url = url.rstrip("/") + "/admin/login"
    LINK_TXT.write_text(url + "\n", encoding="utf-8")
    ADMIN_LINK_TXT.write_text(admin_url + "\n", encoding="utf-8")

    qr_ok, qr_admin_ok = False, False
    try:
        import qrcode  # pip install "qrcode[pil]"

        img = qrcode.make(url)
        img.save(QR_PNG)
        qr_ok = True

        img_admin = qrcode.make(admin_url)
        img_admin.save(QR_ADMIN_PNG)
        qr_admin_ok = True
    except ImportError:
        pass

    html = f"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8">
<title>TOPRAK — Canli Link</title>
<style>
  body {{ font-family: 'Segoe UI', sans-serif; background: #101510; color: #cfe8cf;
         display: flex; flex-direction: column; align-items: center;
         justify-content: center; min-height: 100vh; margin: 0; }}
  .card {{ background: #1a231a; padding: 40px 56px; border-radius: 16px;
           text-align: center; box-shadow: 0 8px 40px rgba(0,0,0,.5); }}
  .card-admin {{ background: #1d1d2a; padding: 28px 44px; border-radius: 16px;
                 text-align: center; margin-top: 24px;
                 box-shadow: 0 8px 40px rgba(0,0,0,.5); }}
  h1 {{ color: #7fd47f; margin: 0 0 8px; }}
  h2 {{ color: #8ab4f8; margin: 0 0 8px; }}
  a.link {{ color: #a8e6a8; font-size: 1.2em; word-break: break-all; }}
  a.link-admin {{ color: #9ec5ff; font-size: 1.1em; word-break: break-all; }}
  img {{ margin: 24px 0; border-radius: 8px; background: #fff; padding: 12px; }}
  .hint {{ color: #6a8a6a; font-size: .9em; }}
  .hint-admin {{ color: #6a7f9a; font-size: .9em; }}
</style></head>
<body><div class="card">
  <h1>🌱 TOPRAK Canli Link</h1>
  <a class="link" href="{url}">{url}</a><br>
  {'<img src="link_qr.png" width="260" height="260" alt="QR"><br>' if qr_ok else ''}
  {'Telefon kamerasi ile QR kodu okut veya linki tikla.' if qr_ok else 'QR icin: pip install "qrcode[pil]"'}
  <p class="hint">Mobil icin sonuna /mobile ekle: {url}/mobile</p>
</div>
<div class="card-admin">
  <h2>🛡️ Admin Paneli</h2>
  <a class="link-admin" href="{admin_url}">{admin_url}</a><br>
  {'<img src="link_admin_qr.png" width="240" height="240" alt="Admin QR"><br>' if qr_admin_ok else ''}
  <p class="hint-admin">Admin yetkisi gerektiren panel ve API.</p>
</div></body></html>"""
    LINK_HTML.write_text(html, encoding="utf-8")
    webbrowser.open(LINK_HTML.as_uri())


def send_telegram(url: str) -> None:
    """Telegram botu yapılandırıldıysa linki chate yollar."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return
    try:
        text = (
            f"🌱 TOPRAK canli link hazır!\n\n{url}\n\n"
            f"📱 Mobil: {url}/mobile\n"
            f"🛡️ Admin: {url}/admin/login\n"
            f"(PC acik kaldikca gecerli)"
        )
        requests.get(
            f"https://api.telegram.org/bot{token}/sendMessage",
            params={"chat_id": chat_id, "text": text},
            timeout=10,
        )
        print("  Telegram'a gonderildi ✓")
    except requests.RequestException as exc:
        print(f"  Telegram gonderilemedi: {exc}")


def main() -> int:
    # Windows konsollarinda (cp1254 vb.) emoji ciktilari crash olmasin
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    print("=" * 52)
    print("  TOPRAK — Link Yayincisi")
    print("=" * 52)

    if not ngrok_running():
        start_ngrok()

    try:
        url = get_public_url()
    except RuntimeError as exc:
        print(f"  HATA: {exc}")
        print("  ngrok kurulu mu? Konsolda 'ngrok version' deneyin.")
        return 1

    print(f"  Link alindi: {url}")
    write_link_files(url)
    print(f"  LINK.txt + link.html yazildi, tarayicida acildi")
    print(f"  ADMIN_LINK.txt + admin QR'i da uretildi")
    send_telegram(url)

    print("-" * 52)
    print(f"  🌱 {url}")
    print(f"  📱 {url}/mobile")
    print(f"  🛡️ Admin: {url}/admin/login")
    print("-" * 52)
    if not os.getenv("NGROK_DOMAIN"):
        print("  Kalici link icin: dashboard.ngrok.com > Domains >")
        print("  ucretsiz sabit domain al > .env'e NGROK_DOMAIN ekle")
    return 0


if __name__ == "__main__":
    sys.exit(main())
