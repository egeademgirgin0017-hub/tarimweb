#!/bin/bash
# SSL Sertifika Kurulumu (Let's Encrypt)
# Kullanım: ./scripts/setup/setup_ssl.sh your-domain.com

set -e

DOMAIN=${1:-localhost}
EMAIL=${2:-admin@$DOMAIN}
SSL_DIR="./docker/ssl"

echo "================================================"
echo "SSL Sertifika Kurulumu - $DOMAIN"
echo "================================================"

# SSL dizinini oluştur
mkdir -p $SSL_DIR

if [ "$DOMAIN" = "localhost" ]; then
    echo "Localhost için self-signed sertifika oluşturuluyor..."
    
    openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
        -keyout $SSL_DIR/privkey.pem \
        -out $SSL_DIR/fullchain.pem \
        -subj "/C=TR/ST=Ankara/L=Ankara/O=TOPRAK/CN=localhost"
    
    echo "Self-signed sertifika oluşturuldu ✓"
else
    echo "Let's Encrypt sertifikası alınıyor..."
    
    # Certbot kurulu mu kontrol et
    if ! command -v certbot &> /dev/null; then
        echo "certbot kuruluyor..."
        apt-get update && apt-get install -y certbot
    fi
    
    # Sertifika al (standalone mode)
    certbot certonly \
        --standalone \
        --non-interactive \
        --agree-tos \
        --email $EMAIL \
        -d $DOMAIN \
        --cert-name toprak
    
    # Sertifikaları kopyala
    cp /etc/letsencrypt/live/toprak/fullchain.pem $SSL_DIR/
    cp /etc/letsencrypt/live/toprak/privkey.pem $SSL_DIR/
    
    echo "Let's Encrypt sertifikası alındı ✓"
    
    # Auto-renewal cron job ekle
    echo "0 3 * * * certbot renew --quiet && docker-compose restart nginx" | crontab -
    echo "Auto-renewal cron job eklendi ✓"
fi

echo ""
echo "SSL dosyaları: $SSL_DIR"
ls -la $SSL_DIR
echo ""
echo "Tamamlandı! docker-compose prod ile çalıştırabilirsiniz."
