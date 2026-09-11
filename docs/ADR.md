# Architecture Decision Records

## 2024-01-01 - MongoDB Seçimi

**Durum:** Kabul edildi

**Bağlam:** Esnek şema gereksinimi, sensör verilerinin yapısı değişken.

**Karar:** PostgreSQL yerine MongoDB kullanılacak.

**Sonuç:**
- Artı: Esnek şema, yatay ölçeklenebilirlik
- Eksi: İlişkisel sorgular sınırlı

---

## 2024-01-02 - Flask Framework

**Durum:** Kabul edildi

**Bağlam:** Hafif ve genişletilebilir framework gerekiyor.

**Karar:** Django yerine Flask kullanılacak.

**Sonuç:**
- Artı: Minimal, özelleştirilebilir
- Eksi: Manuel yapılandırma gerekli

---

## 2024-01-03 - WebSocket Gerçek Zamanlı

**Durum:** Kabul edildi

**Bağlam:** Sensör verilerinin anlık gösterilmesi gerekiyor.

**Karar:** REST + SocketIO kullanılacak.

**Sonuç:**
- Artı: Düşük gecikme
- Eksi: Bağlantı yönetimi karmaşıklığı
