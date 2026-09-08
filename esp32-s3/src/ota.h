/**
 * OTA (Over-The-Air) Firmware Update
 * ESP32-S3 için uzaktan güncelleme desteği
 */
#ifndef OTA_H
#define OTA_H
#include <Arduino.h>
#include <HTTPUpdate.h>
#include <WiFiClientSecure.h>
// OTA Konfigürasyonu
#define OTA_CHECK_INTERVAL 3600000UL  // 1 saat (ms)
#define OTA_TIMEOUT 30000UL           // 30 saniye timeout
#define OTA_MAX_RETRIES 3
#define CURRENT_FIRMWARE_VERSION "1.0.0"
// OTA Sunucu Ayarları
// Bu değerler WiFiManager ile yapılandırılabilir
extern String otaServerUrl;
extern String otaFingerprint;
/**
 * OTA sistemini başlat
 */
void setupOTA() {
    Serial.println("[OTA] Başlatılıyor...");
}
/**
 * Yeni firmware var mı kontrol et
 * @return Yeni firmware varsa true
 */
bool checkForUpdate() {
    if (WiFi.status() != WL_CONNECTED) {
        return false;
    }

    Serial.println("[OTA] Güncelleme kontrol ediliyor...");
    
    WiFiClientSecure client;
    client.setInsecure();  // Production'da sertifika doğrulama yapılmalı
    
    // Version check endpoint
    HTTPClient http;
    String url = otaServerUrl + "/api/firmware/version?current=" + CURRENT_FIRMWARE_VERSION;
    
    http.begin(client, url);
    http.setTimeout(OTA_TIMEOUT / 1000);
    
    int httpCode = http.GET();
    
    if (httpCode == 200) {
        String response = http.getString();
        // JSON parse: {"update_available": true, "version": "1.0.1", "url": "..."}
        // Basit kontrol: "true" içeriyorsa güncelleme var
        bool updateAvailable = response.indexOf("true") >= 0;
        http.end();
        return updateAvailable;
    }
    
    http.end();
    return false;
}

/**
 * Firmware güncellemesini indir ve uygula
 * @return Başarılıysa true
 */
bool performUpdate() {
    Serial.println("[OTA] Firmware indiriliyor...");
    
    WiFiClientSecure client;
    client.setInsecure();
    
    String firmwareUrl = otaServerUrl + "/api/firmware/download?version=" + CURRENT_FIRMWARE_VERSION;
    
    // Progress callback
    auto progressCallback = [](int cur, int total) {
        Serial.printf("[OTA] İlerleme: %d%%\n", (cur * 100) / total);
    };
    
    // Update
    t_httpUpdate_return ret = httpUpdate.update(client, firmwareUrl);
    
    switch (ret) {
        case HTTP_UPDATE_FAILED:
            Serial.printf("[OTA] HATA: %s\n", httpUpdate.getLastErrorString().c_str());
            return false;
            
        case HTTP_UPDATE_NO_UPDATES:
            Serial.println("[OTA] Güncelleme yok");
            return true;
            
        case HTTP_UPDATE_OK:
            Serial.println("[OTA] Güncelleme başarılı! Yeniden başlatılıyor...");
            ESP.restart();
            return true;
    }
    
    return false;
}

/**
 * Periyodik OTA kontrolü (loop'ta çağrılmalı)
 */
void handleOTAUpdate() {
    static unsigned long lastCheck = 0;
    
    if (millis() - lastCheck < OTA_CHECK_INTERVAL) {
        return;
    }
    
    lastCheck = millis();
    
    static int retryCount = 0;
    
    if (checkForUpdate()) {
        if (performUpdate()) {
            retryCount = 0;
        } else {
            retryCount++;
            if (retryCount >= OTA_MAX_RETRIES) {
                Serial.println("[OTA] Max retry aşıldı, ertelendi");
                retryCount = 0;
            }
        }
    }
}

#endif // OTA_H
