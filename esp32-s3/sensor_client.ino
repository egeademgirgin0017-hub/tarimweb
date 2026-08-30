/*
 * ESP32 Tarim Platform - Sensor Client
 * WiFi baglanir, sensorleri okur, Flask API'ye veri gonderir
 * Gereksinim: ArduinoJson library
 */
#ifdef ESP32
  #include <WiFi.h>
  #include <HTTPClient.h>
#else
  #include <ESP8266WiFi.h>
  #include <ESP8266HTTPClient.h>
#endif
#include <ArduinoJson.h>

// YAPILANDIRMA
const char* WIFI_SSID = "WiFi_Adiniz";
const char* WIFI_PASSWORD = "WiFi_Sifreniz";
const char* API_BASE = "http://192.168.1.100:5000";  // Bilgisayar IP
const char* DEVICE_TOKEN = "BURAYA_TOKEN_YAPISTIRIN";
const unsigned long SEND_INTERVAL = 30000;  // 30 saniye

unsigned long lastSend = 0;
int sendCount = 0;

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println("\n=== ESP32 Tarim Sensor ===");
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("WiFi baglaniyor");
  int att = 0;
  while (WiFi.status() != WL_CONNECTED && att < 30) {
    delay(500); Serial.print("."); att++;
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\nOK! IP: " + WiFi.localIP().toString());
    Serial.print("Sinyal: "); Serial.print(WiFi.RSSI()); Serial.println(" dBm");
  } else {
    Serial.println("\nFAIL!");
  }
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    WiFi.reconnect();
    delay(5000);
    return;
  }
  if (millis() - lastSend >= SEND_INTERVAL) {
    veriGonder();
    lastSend = millis();
  }
  delay(1000);
}

void veriGonder() {
  Serial.println("\n--- Veri Gonderme ---");
  float t = random(180, 350) / 10.0;
  float h = random(400, 800) / 10.0;
  float s = random(200, 600) / 10.0;
  float l = random(200, 900);
  Serial.printf("T:%.1fC H:%.1f%% S:%.1f%% L:%.0flux\n", t, h, s, l);
  
  StaticJsonDocument<200> doc;
  doc["temperature"] = t;
  doc["humidity"] = h;
  doc["soil_moisture"] = s;
  doc["light"] = l;
  String json;
  serializeJson(doc, json);
  
  HTTPClient http;
  http.begin(String(API_BASE) + "/api/sensors/data");
  http.addHeader("Content-Type", "application/json");
  http.addHeader("device-token", DEVICE_TOKEN);
  
  int code = http.POST(json);
  if (code > 0) {
    Serial.printf("HTTP %d: %s\n", code, http.getString().c_str());
    if (code == 201) { sendCount++; Serial.printf("OK (toplam:%d)\n", sendCount); }
    else if (code == 401) Serial.println("TOKEN HATASI!");
  } else {
    Serial.printf("Baglanti hatasi: %s\n", http.errorToString(code).c_str());
  }
  http.end();
}
