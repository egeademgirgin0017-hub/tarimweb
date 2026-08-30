#!/usr/bin/env bash
# ============================================================
#  TOPRAK — Üretim Sunucusu Kurulum Betiği
#  Hedef: Ubuntu 22.04+ (Oracle Cloud Always Free dahil)
#  Kullanım:  bash scripts/server_setup.sh
# ============================================================
set -euo pipefail

echo "[1/5] Sistem güncelleniyor..."
sudo apt-get update -y && sudo apt-get upgrade -y

echo "[2/5] Docker + Docker Compose kuruluyor..."
if ! command -v docker >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | sh
  sudo usermod -aG docker "$USER"
  echo "      Docker kuruldu."
else
  echo "      Docker zaten kurulu."
fi

echo "[3/5] Firewall (ufw) ayarlanıyor..."
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw --force enable

echo "[4/5] Swap ekleniyor (RAM 24GB ARM'de gerekmez, küçük sunucular için)..."
if [ ! -f /swapfile ] && [ "$(awk '/MemTotal/ {print $2}' /proc/meminfo)" -lt 8000000 ]; then
  sudo fallocate -l 2G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
  echo "      2G swap eklendi."
else
  echo "      Swap atlandı."
fi

echo "[5/5] Proje klonlama / güncelleme..."
if [ ! -d ~/toprak ]; then
  echo "      git clone <REPO_URL> ~/toprak  komutunu çalıştırın."
else
  cd ~/toprak && git pull
fi

cat <<'EOF'

============================================================
  Hazır! Son adımlar:
  1) cd ~/toprak
  2) cp .env.example .env && nano .env
       - SECRET_KEY:  python3 -c "import secrets; print(secrets.token_hex(32))"
       - MONGO_PASSWORD: güçlü bir şifre girin
  3) docker compose -f docker-compose.prod.yml up -d --build
  4) Test:  curl http://localhost/health
  5) Tarayıcı:  http://<SUNUCU_IP>/

  Not: Oracle Cloud "Security List" üzerinden 80 ve 443
       portlarını INBOUND olarak açmayı unutmayın!
============================================================
EOF