/* TOPRAK — ESP32-S3 saha sensörü firmware'i
 *
 * Görev döngüsü:
 *   1. WiFi'ye bağlan
 *   2. Sıcaklık/nem (DHT11), toprak nemi (ADC), ışık (LDR/ADC) oku
 *   3. JSON gövde oluştur ve /api/sensors/data adresine device-token ile POST et
 *   4. Cihaz yanıtına göre LED durumu güncelle ve bekler
 *
 * Yapılandırma (menüconfig / sdkconfig):
 *   CONFIG_TOPRAK_WIFI_SSID, CONFIG_TOPRAK_WIFI_PASSWORD,
 *   CONFIG_TOPRAK_DEVICE_TOKEN, CONFIG_TOPRAK_API_URL,
 *   CONFIG_TOPRAK_READ_INTERVAL_MS
 *
 * ESP-IDF 5.x ile derlenir:
 *   idf.py build && idf.py -p COMx flash monitor
 */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "esp_wifi.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "nvs_flash.h"
#include "esp_http_client.h"
#include "driver/gpio.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_rom_sys.h"
#include "esp_sleep.h"
#include "esp_system.h"
#include "esp_timer.h"
#include <math.h>

#include "sdkconfig.h"

#if CONFIG_TOPRAK_SD_ENABLED
#include "offline_queue.h"
#include "device_sync.h"
#endif

static const char *TAG = "toprak";

/* ------- Yapılandırma varsayılanları (sdkconfig) ------- */
#ifndef CONFIG_TOPRAK_WIFI_SSID
#define CONFIG_TOPRAK_WIFI_SSID "SSID"
#endif

#ifndef CONFIG_TOPRAK_WIFI_PASSWORD
#define CONFIG_TOPRAK_WIFI_PASSWORD ""
#endif

#ifndef CONFIG_TOPRAK_DEVICE_TOKEN
#define CONFIG_TOPRAK_DEVICE_TOKEN "device_token"
#endif

#ifndef CONFIG_TOPRAK_API_URL
#define CONFIG_TOPRAK_API_URL "http://192.168.1.100:5000/api/sensors/data"
#endif

#ifndef CONFIG_TOPRAK_READ_INTERVAL_MS
#define CONFIG_TOPRAK_READ_INTERVAL_MS 60000
#endif

/* ---- Pin atamaları (ESP32-S3) ----
 * ESP32-S3 ADC1 kanalları: GPIO1..GPIO10 üzerindedir (GPIO36/GPIO39 DEĞİL).
 *   DHT11       -> GPIO4
 *   Toprak nemi -> ADC1_CHANNEL_0 (GPIO1)
 *   Işık (LDR)  -> ADC1_CHANNEL_4 (GPIO5)
 *   LED         -> GPIO2
 */
#define DHT11_PIN          GPIO_NUM_4
#define SOIL_ADC_CHANNEL   ADC_CHANNEL_0   /* GPIO1 */
#define LIGHT_ADC_CHANNEL  ADC_CHANNEL_4   /* GPIO5 */
#define LED_PIN            GPIO_NUM_2
#define ADC_SAMPLE_COUNT   16

/* oneshot ADC birim kulp (app_main'de oluşturulur) */
static adc_oneshot_unit_handle_t adc1_handle;

static void wifi_event_handler(void *arg, esp_event_base_t event_base,
                               int32_t event_id, void *event_data)
{
    if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_DISCONNECTED) {
        ESP_LOGW(TAG, "WiFi bağlantısı koptu, yeniden deneniyor...");
        esp_wifi_connect();
    } else if (event_base == IP_EVENT && event_id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *event = (ip_event_got_ip_t *)event_data;
        ESP_LOGI(TAG, "IP alındı: " IPSTR, IP2STR(&event->ip_info.ip));
    }
}

static void wifi_init(void)
{
    ESP_ERROR_CHECK(nvs_flash_init());

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();

    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));

    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, &wifi_event_handler, NULL));

    wifi_config_t wifi_config = {
        .sta = {
            .ssid = CONFIG_TOPRAK_WIFI_SSID,
            .password = CONFIG_TOPRAK_WIFI_PASSWORD,
        },
    };
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi_config));
    ESP_ERROR_CHECK(esp_wifi_start());

    ESP_LOGI(TAG, "WiFi başlatıldı: %s", CONFIG_TOPRAK_WIFI_SSID);
}
/* ---- Basit DHT11 (tek-tel protokol) okuması ---- */
typedef struct {
    float temperature;
    float humidity;
    int valid;
} dht11_reading_t;

static int dht_wait_level(int level, int timeout_us)
{
    // Basit bit-bang bekleme: pin istenen seviyede timeout'a kadar bekler
    int us = 0;
    while (gpio_get_level(DHT11_PIN) != level && us < timeout_us) {
        esp_rom_delay_us(1);
        us++;
    }
    return us < timeout_us;
}

static dht11_reading_t dht11_read_once(void)
{
    dht11_reading_t out = {0, 0, 0};
    uint8_t data[5] = {0};
    int timeout_us = 100;

    gpio_set_direction(DHT11_PIN, GPIO_MODE_OUTPUT_OD);
    gpio_set_level(DHT11_PIN, 0);
    esp_rom_delay_us(20000); // 20 ms başlatma darbesi
    gpio_set_level(DHT11_PIN, 1);
    esp_rom_delay_us(40);

    gpio_set_direction(DHT11_PIN, GPIO_MODE_INPUT);

    // Yanıt başlangıcı: 80us LOW, sonra 80us HIGH
    if (!dht_wait_level(0, timeout_us) || !dht_wait_level(1, timeout_us) ||
        !dht_wait_level(0, timeout_us)) {
        ESP_LOGW(TAG, "DHT11 yanıt vermedi");
        return out;
    }

    for (int bit = 0; bit < 40; bit++) {
        if (!dht_wait_level(0, timeout_us) || !dht_wait_level(1, timeout_us)) {
            ESP_LOGW(TAG, "DHT11 bit okuma hatası");
            return out;
        }
        // 26-28us'luk veri biti: yüksek sürenin uzunluğuna göre 0/1 ayrımı
        int high_us = 0;
        while (gpio_get_level(DHT11_PIN) && high_us < 100) {
            esp_rom_delay_us(1);
            high_us++;
        }
        data[bit / 8] <<= 1;
        if (high_us > 40) data[bit / 8] |= 1;
    }

    // Sağlama toplamı
    if ((data[0] + data[1] + data[2] + data[3]) != data[4]) {
        ESP_LOGW(TAG, "DHT11 sağlama hatası");
        return out;
    }

    out.humidity = (float)data[0];
    out.temperature = (float)data[2];
    out.valid = 1;
    ESP_LOGI(TAG, "DHT11: %.1f C / %%%.1f", out.temperature, out.humidity);
    return out;
}

static dht11_reading_t dht11_read(void)
{
    // DHT11 kırılgan bir protokoldür: 3 deneme, başarısız okumaları toleransla
    for (int attempt = 0; attempt < 3; attempt++) {
        dht11_reading_t r = dht11_read_once();
        if (r.valid) return r;
        ESP_LOGW(TAG, "DHT11 deneme %d/3 başarısız, tekrar deneniyor...", attempt + 1);
        vTaskDelay(pdMS_TO_TICKS(80));
    }
    return (dht11_reading_t){0, 0, 0};
}

/* ---- ADC (toprak nemi + ışık) okuması ---- */
static int read_adc_smoothed(adc_channel_t channel)
{
    int sum = 0;
    for (int i = 0; i < ADC_SAMPLE_COUNT; i++) {
        int raw = 0;
        adc_oneshot_read(adc1_handle, channel, &raw);
        sum += raw;
        vTaskDelay(pdMS_TO_TICKS(2));
    }
    return sum / ADC_SAMPLE_COUNT;
}

/* ---- HTTP POST ---- */
static esp_err_t http_event_handler(esp_http_client_event_t *evt)
{
    return ESP_OK;
}

#ifndef CONFIG_TOPRAK_SD_ENABLED
static int post_sensor_data(const char *json_body)
{
    esp_http_client_config_t config = {
        .url = CONFIG_TOPRAK_API_URL,
        .method = HTTP_METHOD_POST,
        .event_handler = http_event_handler,
        .timeout_ms = 10000,
    };
    esp_http_client_handle_t client = esp_http_client_init(&config);

    esp_http_client_set_header(client, "Content-Type", "application/json");
    esp_http_client_set_header(client, "device-token", CONFIG_TOPRAK_DEVICE_TOKEN);
    esp_http_client_set_post_field(client, json_body, strlen(json_body));

    esp_err_t err = esp_http_client_perform(client);
    int status = esp_http_client_get_status_code(client);
    esp_http_client_cleanup(client);

    if (err != ESP_OK) {
        ESP_LOGE(TAG, "HTTP POST başarısız: %s (%d)", esp_err_to_name(err), err);
        return -1;
    }
    ESP_LOGI(TAG, "Sunucu yanıtı: %d", status);
    return status;
}
#endif

void app_main(void)
{
    ESP_LOGI(TAG, "TOPRAK firmware başlatılıyor (v1.0)");

    // LED çıkış olarak ayarla
    gpio_set_direction(LED_PIN, GPIO_MODE_OUTPUT);
    gpio_set_level(LED_PIN, 1);

    // ADC yapılandırması (oneshot sürücü — IDF 6.0)
    adc_oneshot_unit_init_cfg_t unit_cfg = { .unit_id = ADC_UNIT_1 };
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit_cfg, &adc1_handle));
    adc_oneshot_chan_cfg_t chan_cfg = {
        .bitwidth = ADC_BITWIDTH_DEFAULT,
        .atten = ADC_ATTEN_DB_12,
    };
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc1_handle, SOIL_ADC_CHANNEL, &chan_cfg));
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc1_handle, LIGHT_ADC_CHANNEL, &chan_cfg));

    wifi_init();

#if CONFIG_TOPRAK_SD_ENABLED
    /* SD kuyruğu (§8): kart yoksa cihaz yine çalışır — ölçer ve doğrudan
     * gönderir; kuyruk hazır değilse flush atlanır (sahte başarı yok). */
    if (oq_init() == ESP_OK) {
        ESP_LOGI(TAG, "Çevrimdışı kuyruk aktif: %d bekleyen mesaj", oq_count());
    } else {
        ESP_LOGW(TAG, "SD kart yok/kurulamadı — çevrimdışı tampon devre dışı");
    }
    device_sync_init();
    char msg_id[OQ_MSG_ID_LEN];
#endif

    // Kalkış sırasında WiFi bağlantısının oturması için bekle
    vTaskDelay(pdMS_TO_TICKS(10000));

    while (1) {
        dht11_reading_t dht = dht11_read();
        int soil_raw = read_adc_smoothed(SOIL_ADC_CHANNEL);
        int light_raw = read_adc_smoothed(LIGHT_ADC_CHANNEL);

        // 12-bit ADC'yi % (0-100) ölçeğine çevir (kabaca)
        float soil_moisture = 100.0f - (soil_raw / 4095.0f * 100.0f);
        float light = (light_raw / 4095.0f) * 100.0f;

#if CONFIG_TOPRAK_SD_ENABLED
        /* 1) Örnek al ve SD kuyruğuna yaz (§8 — önce kalıcı yaz, sonra gönder:
         * gönderim kopsa bile veri kaybolmaz). */
        sensor_sample_t sample = {
            .temperature = dht.valid ? dht.temperature : NAN,
            .humidity = dht.valid ? dht.humidity : NAN,
            .soil_moisture = soil_moisture,
            .light = light,
            .timestamp_ms = esp_timer_get_time() / 1000,
        };
        bool dry_soil = soil_moisture < CONFIG_TOPRAK_DRY_SOIL_THRESHOLD;

        char json[512];
        device_sync_build_measurement(&sample, false, json, sizeof(json), msg_id);
        esp_err_t qerr = oq_enqueue(msg_id, json, false);
        if (qerr != ESP_OK) {
            ESP_LOGE(TAG, "Kuyruğa yazılamadı: %s", esp_err_to_name(qerr));
        }
        if (dry_soil) {
            /* P0 kritik olay (§12): ayrı event, her koşulda gönderilir */
            device_sync_build_measurement(&sample, true, json, sizeof(json), msg_id);
            oq_enqueue(msg_id, json, true);
            ESP_LOGW(TAG, "Toprak kurudu (%.1f%%) — P0 olay kuyruğa alındı", soil_moisture);
        }

        /* 2) İnternet varsa kuyruğu boşalt (backoff'da atlanır). */
        bool sent_ok = false;
        esp_err_t flush_err = device_sync_flush();
        if (flush_err == ESP_OK) {
            sent_ok = true;
        } else if (flush_err == ESP_ERR_NOT_FOUND) {
            sent_ok = true; /* gönderilecek birikim yok */
        }

        ESP_LOGI(TAG, "Kuyruk: %d mesaj bekliyor%s", oq_count(),
                 device_sync_in_backoff() ? " (retry backoff'unda, §11)" : "");
        gpio_set_level(LED_PIN, sent_ok ? 0 : 1);
#else
        char json[256];
        snprintf(json, sizeof(json),
                 "{\"temperature\":%.1f,\"humidity\":%.1f,"
                 "\"soil_moisture\":%.1f,\"light\":%.1f}",
                 dht.valid ? dht.temperature : 0.0f,
                 dht.valid ? dht.humidity : 0.0f,
                 soil_moisture, light);

        ESP_LOGI(TAG, "Gönderiliyor: %s", json);
        int status = post_sensor_data(json);
        gpio_set_level(LED_PIN, (status >= 200 && status < 300) ? 0 : 1);
#endif

#ifdef CONFIG_TOPRAK_DEEP_SLEEP
        ESP_LOGI(TAG, "Derin uykuya geçiliyor (%lu sn)...", (unsigned long)(CONFIG_TOPRAK_READ_INTERVAL_MS / 1000));
        esp_deep_sleep_enable_timer_wakeup((uint64_t)CONFIG_TOPRAK_READ_INTERVAL_MS * 1000ULL);
        esp_deep_sleep_start();
#else
        vTaskDelay(pdMS_TO_TICKS(CONFIG_TOPRAK_READ_INTERVAL_MS));
#endif
    }
}
