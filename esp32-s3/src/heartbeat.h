/**
 * Device Heartbeat - Cihaz canlılık sinyali
 * Sunucuya düzenli olarak "ben hayattayım" sinyali gönderir
 */
#ifndef HEARTBEAT_H
#define HEARTBEAT_H

#include <Arduino.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>

// Heartbeat Konfigürasyonu
#define HEARTBEAT_INTERVAL 60000UL    // 1 dakika (ms)
#define HEARTBEAT_TIMEOUT 10000UL     // 10 saniye timeout
#define HEARTBEAT_MAX_RETRIES 3
#define HEARTBEAT_RETRY_DELAY 5000UL  // 5 saniye retry delay

// Cihaz durumu
enum DeviceStatus {
    DEVICE_OK = 0,
    DEVICE_WARNING = 1,
    DEVICE_ERROR = 2,
    DEVICE_OFFLINE = 3
};

struct HeartbeatData {
    String deviceId;
    DeviceStatus status;
    float batteryVoltage;
    int wifiSignal;
    unsigned long uptime;
    float freeHeap;
    String lastError;
};

// Global heartbeat data
extern HeartbeatData hbData;
extern String serverBaseUrl;

/**
 * Heartbeat verisini hazırla
 */
void prepareHeartbeatData() {
    hbData.uptime = millis() / 1000;  // Saniye cinsinden
    hbData.freeHeap = ESP.getFreeHeap() / 1024.0;  // KB
    hbData.wifiSignal = WiFi.RSSI();
}

/**
 * Heartbeat'i JSON formatında serialize et
 */
String heartbeatToJson() {
    StaticJsonDocument<512> doc;
    
    doc["device_id"] = hbData.deviceId;
    doc["status"] = (int)hbData.status;
    doc["battery_voltage"] = hbData.batteryVoltage;
    doc["wifi_signal"] = hbData.wifiSignal;
    doc["uptime"] = hbData.uptime;
    doc["free_heap"] = hbData.freeHeap;
    doc["last_error"] = hbData.lastError;
    doc["firmware_version"] = "1.0.0";
    doc["timestamp"] = millis();
    
    String output;
    serializeJson(doc, output);
    return output;
}

/**
 * Heartbeat gönder
 * @return Başarılıysa true
 */
bool sendHeartbeat() {
    if (WiFi.status() != WL_CONNECTED) {
        return false;
    }
    
    prepareHeartbeatData();
    
    HTTPClient http;
    String url = serverBaseUrl + "/api/devices/heartbeat";
    
    http.begin(url);
    http.addHeader("Content-Type", "application/json");
    http.setTimeout(HEARTBEAT_TIMEOUT / 1000);
    
    String payload = heartbeatToJson();
    int httpCode = http.POST(payload);
    
    bool success = (httpCode == 200 || httpCode == 201);
    
    if (success) {
        Serial.println("[HEARTBEAT] Gönderildi ✓");
    } else {
        Serial.printf("[HEARTBEAT] Hata: HTTP %d\n", httpCode);
    }
    
    http.end();
    return success;
}

/**
 * Periyodik heartbeat gönderimi (loop'ta çağrılmalı)
 */
void handleHeartbeat() {
    static unsigned long lastHeartbeat = 0;
    static int retryCount = 0;
    
    if (millis() - lastHeartbeat < HEARTBEAT_INTERVAL) {
        return;
    }
    
    lastHeartbeat = millis();
    
    if (sendHeartbeat()) {
        retryCount = 0;
    } else {
        retryCount++;
        
        if (retryCount >= HEARTBEAT_MAX_RETRIES) {
            Serial.println("[HEARTBEAT] Max retry aşıldı, durum ERROR");
            hbData.status = DEVICE_ERROR;
            hbData.lastError = "Heartbeat gönderilemedi";
            retryCount = 0;
        } else {
            // Kısa süre sonra tekrar dene
            delay(HEARTBEAT_RETRY_DELAY);
            sendHeartbeat();
        }
    }
}

/**
 * Cihaz durumunu güncelle
 */
void updateDeviceStatus(DeviceStatus status, const String& error = "") {
    hbData.status = status;
    hbData.lastError = error;
}

#endif // HEARTBEAT_H
