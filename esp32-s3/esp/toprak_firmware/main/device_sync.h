/* device_sync.h — Cihaz-tarafı senkron orkestrasyonu (§10, §11, §13.1)
 *
 * Görev: SD kuyruğundaki bekleyen mesajları gruplandırır, /api/iot/sync
 * (batch) uçlarına gönderir, sunucunun mesaj bazlı results[] yanıtını işler:
 *   accepted/duplicate → dosya silinir (ACK, §9: duplicate da kayıp değildir)
 *   rejected           → dosya dead_letter/ altına taşınır (§11)
 * Ağ hatası/düşük HTTP kodu → dosyalar korunur, §11 üstel backoff+jitter uygulanır
 *   (taban TOPRAK_RETRY_BASE_MS, çarpan 2, üst sınır 10 dk = §11 sınırı).
 *
 * Sahte bir sürüm değildir; gerçek HTTP + gerçek kuyruk kullanır (§23.15).
 */
#pragma once

#include <stdbool.h>
#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    float temperature;  /* DHT11 (geçersizse NAN) */
    float humidity;
    float soil_moisture;  /* % */
    float light;          /* % */
    int64_t timestamp_ms; /* esp_timer monotonic + SNTP varsa epoch; yoksa 0 */
} sensor_sample_t;

/* Modülü kurar (device-token, sync URL Kconfig'ten). */
void device_sync_init(void);

/* Örneği §7 mesaj modeliyle JSON'a çevirir. `out_msg_id` 32-hex message_id
 * döndürür (§9 mükerrer önlemesinin cihaz anahtarı). `critical` true ise
 * P0 (dry-soil alarmı) işaretlenir ve mesaj "event" tipinde kuyruğa girer. */
void device_sync_build_measurement(const sensor_sample_t *sample, bool critical,
                                   char *out_json, unsigned out_len,
                                   char *out_msg_id /* OQ_MSG_ID_LEN */);

/* Kuyruğu flush dener (backoff'a tabi; backoff beklemesinde ESP_ERR_INVALID_STATE).
 * Dönen: ESP_OK (batch başarıyla işlendi — kısmi redler dead_letter'a gitti),
 * ESP_FAIL (ağ/sunucu hatası — backoff kuruldu), ESP_ERR_INVALID_STATE (beklemede
 * veya kuyruk hazır değil), ESP_ERR_NOT_FOUND (bekleyen mesaj yok). */
esp_err_t device_sync_flush(void);

/* Backoff bitene kadar flush'ı atla mı? (ana döngü uyku aralığını buna göre seçer) */
bool device_sync_in_backoff(void);

/* Son backoff süresi (ms) — log/monitoring için. */
unsigned device_sync_backoff_ms(void);

#ifdef __cplusplus
}
#endif
