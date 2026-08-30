/*
 * ESP32-S3-DevKitC-1 Tarim Platform Sensor Client
 * WiFi baglanti, sensor okuma, HTTP POST veri gonderimi
 */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/event_groups.h"
#include "esp_wifi.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_http_client.h"
#include "esp_sleep.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "nvs_flash.h"
#include "driver/gpio.h"
#include "cJSON.h"

// YAPILANDIRMA
#define WIFI_SSID "WiFi_Adiniz"
#define WIFI_PASS "WiFi_Sifreniz"
#define API_BASE "http://192.168.1.100:5000"  // Bilgisayar IP
#define DEVICE_TOKEN "BURAYA_TOKEN_YAPISTIRIN"
#define SEND_INTERVAL_MS 30000

#define SOIL_ADC_CH ADC_CHANNEL_0  // GPIO1
#define LIGHT_ADC_CH ADC_CHANNEL_1 // GPIO2
#define LED_GPIO GPIO_NUM_46

static const char *TAG = "TARIM";
static EventGroupHandle_t s_wifi_event_group;
#define WIFI_CONNECTED_BIT BIT0
#define WIFI_FAIL_BIT BIT1

static adc_oneshot_unit_handle_t adc1_handle;
static adc_cali_handle_t adc1_cali_handle = NULL;

static void wifi_init_sta(void);
static void adc_init(void);
static float read_soil(void);
static float read_light(void);
static esp_err_t send_data(float t, float h, float s, float l);

// WiFi
static int s_retry_num = 0;
static void wifi_event_handler(void* arg, esp_event_base_t event_base, int32_t event_id, void* event_data) {
    if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_DISCONNECTED) {
        if (s_retry_num < 10) { esp_wifi_connect(); s_retry_num++; ESP_LOGI(TAG, "WiFi retry %d", s_retry_num); }
        else { xEventGroupSetBits(s_wifi_event_group, WIFI_FAIL_BIT); ESP_LOGE(TAG, "WiFi fail"); }
    } else if (event_base == IP_EVENT && event_id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t* e = (ip_event_got_ip_t*) event_data;
        ESP_LOGI(TAG, "WiFi OK! IP: " IPSTR, IP2STR(&e->ip_info.ip));
        s_retry_num = 0;
        xEventGroupSetBits(s_wifi_event_group, WIFI_CONNECTED_BIT);
    }
}

static void wifi_init_sta(void) {
    s_wifi_event_group = xEventGroupCreate();
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();
    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    esp_event_handler_instance_t id, ip;
    ESP_ERROR_CHECK(esp_event_handler_instance_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL, &id));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(IP_EVENT, IP_EVENT_STA_GOT_IP, &wifi_event_handler, NULL, &ip));
    wifi_config_t wc = { .sta = { .ssid = WIFI_SSID, .password = WIFI_PASS, .threshold.authmode = WIFI_AUTH_WPA2_PSK } };
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wc));
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_LOGI(TAG, "WiFi: %s", WIFI_SSID);

// HTTP
esp_err_t http_handler(esp_http_client_event_t *evt) {
    if (evt->event_id == HTTP_EVENT_ON_DATA) {
        ESP_LOGI(TAG, "Response: %.*s", evt->data_len, (char*)evt->data);
    }
    return ESP_OK;
}

static esp_err_t send_data(float temp, float hum, float soil, float light) {
    char url[128];
    snprintf(url, sizeof(url), "%s/api/sensors/data", API_BASE);
    
    // JSON
    cJSON *root = cJSON_CreateObject();
    cJSON_AddNumberToObject(root, "temperature", temp);
    cJSON_AddNumberToObject(root, "humidity", hum);
    cJSON_AddNumberToObject(root, "soil_moisture", soil);
    cJSON_AddNumberToObject(root, "light", light);
    char *json = cJSON_Print(root);
    ESP_LOGI(TAG, "Send: %s", json);
    
    // HTTP
    esp_http_client_config_t cfg = { .url = url, .event_handler = http_handler, .method = HTTP_METHOD_POST, .timeout_ms = 10000 };
    esp_http_client_handle_t c = esp_http_client_init(&cfg);
    esp_http_client_set_header(c, "Content-Type", "application/json");
    esp_http_client_set_header(c, "device-token", DEVICE_TOKEN);
    esp_http_client_set_post_field(c, json, strlen(json));
    
    esp_err_t err = esp_http_client_perform(c);
    if (err == ESP_OK) {
        int sc = esp_http_client_get_status_code(c);
        ESP_LOGI(TAG, "HTTP %d", sc);
        if (sc == 201) { gpio_set_level(LED_GPIO, 1); vTaskDelay(pdMS_TO_TICKS(200)); gpio_set_level(LED_GPIO, 0); }
        else if (sc == 401) ESP_LOGE(TAG, "TOKEN ERROR!");
    } else {
        ESP_LOGE(TAG, "HTTP fail: %s", esp_err_to_name(err));
    }
    
    free(json);
    cJSON_Delete(root);
    esp_http_client_cleanup(c);
    return err;
}

void app_main(void) {
    ESP_LOGI(TAG, "=== ESP32-S3 Tarim Sensor ===");
    
    // NVS
    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        ret = nvs_flash_init();
    }
    ESP_ERROR_CHECK(ret);
    
    // LED
    gpio_reset_pin(LED_GPIO);
    gpio_set_direction(LED_GPIO, GPIO_MODE_OUTPUT);
    gpio_set_level(LED_GPIO, 0);
    
    // Init
    adc_init();
    wifi_init_sta();
    
    int cnt = 0;
    while (1) {
        float soil = read_soil();
        float light = read_light();
        float temp = 18.0f + (float)(esp_random() % 170) / 10.0f;  // Demo
        float hum = 40.0f + (float)(esp_random() % 400) / 10.0f;   // Demo
        
        ESP_LOGI(TAG, "#%d T:%.1f H:%.1f S:%.1f L:%.0f", ++cnt, temp, hum, soil, light);
        send_data(temp, hum, soil, light);
        
        vTaskDelay(pdMS_TO_TICKS(SEND_INTERVAL_MS));
    }
}

    EventBits_t b = xEventGroupWaitBits(s_wifi_event_group, WIFI_CONNECTED_BIT | WIFI_FAIL_BIT, pdFALSE, pdFALSE, portMAX_DELAY);
    if (b & WIFI_CONNECTED_BIT) ESP_LOGI(TAG, "WiFi connected");
    else ESP_LOGE(TAG, "WiFi failed");
}

// ADC
static void adc_init(void) {
    adc_oneshot_unit_init_config_t uc = { .unit_id = ADC_UNIT_1, .ulp_mode = ADC_ULP_MODE_DISABLE };
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&uc, &adc1_handle));
    adc_oneshot_chan_cfg_t cc = { .atten = ADC_ATTEN_DB_11, .bitwidth = ADC_BITWIDTH_DEFAULT };
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc1_handle, SOIL_ADC_CH, &cc));
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc1_handle, LIGHT_ADC_CH, &cc));
    adc_cali_curve_fitting_config_t cali = { .unit_id = ADC_UNIT_1, .atten = ADC_ATTEN_DB_11, .bitwidth = ADC_BITWIDTH_DEFAULT };
    if (adc_cali_create_scheme_curve_fitting(&cali, &adc1_cali_handle) == ESP_OK) ESP_LOGI(TAG, "ADC calib OK");
    ESP_LOGI(TAG, "ADC ready");
}

static float read_soil(void) {
    int raw; adc_oneshot_read(adc1_handle, SOIL_ADC_CH, &raw);
    float v = 0; int mv;
    if (adc1_cali_handle && adc_cali_raw_to_voltage(adc1_cali_handle, raw, &mv) == ESP_OK) v = mv / 1000.0f;
    float m = (1.0f - v / 3.3f) * 100.0f;
    if (m < 0) m = 0; if (m > 100) m = 100;
    ESP_LOGI(TAG, "Soil: raw=%d v=%.2f %.1f%%", raw, v, m);
    return m;
}

static float read_light(void) {
    int raw; adc_oneshot_read(adc1_handle, LIGHT_ADC_CH, &raw);
    float v = 0; int mv;
    if (adc1_cali_handle && adc_cali_raw_to_voltage(adc1_cali_handle, raw, &mv) == ESP_OK) v = mv / 1000.0f;
    float l = (v / 3.3f) * 1000.0f;
    ESP_LOGI(TAG, "Light: raw=%d v=%.2f %.0flux", raw, v, l);
    return l;
}
