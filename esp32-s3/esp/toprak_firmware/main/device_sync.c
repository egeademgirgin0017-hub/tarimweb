/* device_sync.c — cihaz-tarafı senkronizasyon uygulaması (§10/§11/§13.1)
 * bkz. device_sync.h
 */
#include "device_sync.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "cJSON.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "offline_queue.h"
#include "sdkconfig.h"

static const char *TAG = "dsync";

#define SCHEMA_VERSION   1
#define BACKOFF_BASE_MS  CONFIG_TOPRAK_RETRY_BASE_MS
#define BACKOFF_CAP_MS   600000 /* §11 üst sınır: 10 dk */
#define BATCH_MAX        CONFIG_TOPRAK_SYNC_BATCH_MAX

static uint32_t s_backoff_ms;     /* 0 = bekleme yok */
static int64_t  s_next_retry_us;  /* esp_timer referansı */
static uint32_t s_seq;            /* boot içinde artan yerel sıra numarası */

/* ---- yardımcılar ---- */

static void hex32(char *out /* 33 bayt */)
{
    uint32_t a = esp_random();
    uint32_t b = esp_random();
    snprintf(out, 33, "%08x%08x", (unsigned)a, (unsigned)b);
}

bool device_sync_in_backoff(void)
{
    return s_backoff_ms > 0 && esp_timer_get_time() < s_next_retry_us;
}

unsigned device_sync_backoff_ms(void)
{
    return s_backoff_ms;
}

static void backoff_raise(void)
{
    /* §11: üstel geri çekilme + jitter. taban 5s → 10s → ... → 10 dk cap. */
    uint32_t next = (s_backoff_ms == 0) ? BACKOFF_BASE_MS : s_backoff_ms * 2;
    if (next > BACKOFF_CAP_MS) {
        next = BACKOFF_CAP_MS;
    }
    uint32_t jitter = next / 2;
    s_backoff_ms = next - jitter / 2 + (jitter > 0 ? (esp_random() % jitter) : 0);
    s_next_retry_us = esp_timer_get_time() + (int64_t)s_backoff_ms * 1000;
    ESP_LOGW(TAG, "Backoff: %u ms (§11)", (unsigned)s_backoff_ms);
}

static void backoff_reset(void)
{
    if (s_backoff_ms > 0) {
        ESP_LOGI(TAG, "Başarılı sync — backoff sıfırlandı");
    }
    s_backoff_ms = 0;
    s_next_retry_us = 0;
}

/* ---- §7 mesaj modeli ---- */

void device_sync_build_measurement(const sensor_sample_t *sample, bool critical,
                                   char *out_json, unsigned out_len,
                                   char *out_msg_id)
{
    hex32(out_msg_id);

    /* created_at: SNTP senkronu yoksa sahte epoch üretme (§7 clock reliability).
     * Firmware SNTP yapılandırması olmadığından "unknown" + monotonic ms taşınır;
     * sunucu-sync kaydında gerçek kayıt zamanını server UTC olarak damgalar. */
    cJSON *root = cJSON_CreateObject();
    cJSON_AddNumberToObject(root, "schema_version", SCHEMA_VERSION);
    cJSON_AddStringToObject(root, "message_id", out_msg_id);
    cJSON_AddStringToObject(root, "message_type", critical ? "critical_event" : "measurement");
    cJSON_AddNumberToObject(root, "sequence_number", (double)++s_seq);
    cJSON_AddNumberToObject(root, "priority", critical ? 0 : 1);
    cJSON_AddStringToObject(root, "clock_reliability", "unknown");
    if (sample->timestamp_ms > 0) {
        cJSON_AddNumberToObject(root, "monotonic_ms", (double)sample->timestamp_ms);
    }

    if (critical) {
        cJSON *payload = cJSON_CreateObject();
        cJSON_AddStringToObject(payload, "event_type", "soil_dry");
        cJSON_AddStringToObject(payload, "severity", "critical");
        cJSON_AddNumberToObject(payload, "soil_moisture", sample->soil_moisture);
        cJSON_AddItemToObject(root, "payload", payload);
    } else {
        cJSON *readings = cJSON_CreateArray();
        struct { const char *type; float value; bool valid; } items[] = {
            {"temperature", sample->temperature, !isnan(sample->temperature)},
            {"humidity", sample->humidity, !isnan(sample->humidity)},
            {"soil_moisture", sample->soil_moisture, true},
            {"light", sample->light, true},
        };
        for (size_t i = 0; i < sizeof(items) / sizeof(items[0]); i++) {
            if (!items[i].valid) {
                continue;
            }
            cJSON *r = cJSON_CreateObject();
            cJSON_AddStringToObject(r, "type", items[i].type);
            cJSON_AddNumberToObject(r, "value", items[i].value);
            cJSON_AddItemToArray(readings, r);
        }
        cJSON_AddItemToObject(root, "readings", readings);
    }

    char *printed = cJSON_PrintUnformatted(root);
    snprintf(out_json, out_len, "%s", printed ? printed : "{}");
    free(printed);
    cJSON_Delete(root);
}

/* ---- batch flush ---- */

typedef struct {
    char filename[48];
    char message_id[OQ_MSG_ID_LEN];
} sent_entry_t;

/* results[] yanıtını işler: her message_id için durum → ACK / dead_letter.
 * Yanıt eksik/parsesizse HİÇBİR dosya silinmez (kayıp yok, §9). */
static void process_results(const char *body, sent_entry_t *sent, int sent_n)
{
    cJSON *root = cJSON_Parse(body);
    if (!root) {
        ESP_LOGW(TAG, "Yanıt JSON değil — dosyalar korundu (yeniden gönderimde duplicate önleme devrede)");
        return;
    }
    cJSON *results = cJSON_GetObjectItem(root, "results");
    int acked = 0, dead = 0, dup = 0;
    if (cJSON_IsArray(results)) {
        for (int i = 0; i < cJSON_GetArraySize(results); i++) {
            cJSON *r = cJSON_GetArrayItem(results, i);
            cJSON *mid = cJSON_GetObjectItem(r, "message_id");
            cJSON *status = cJSON_GetObjectItem(r, "status");
            if (!cJSON_IsString(mid) || !cJSON_IsString(status)) {
                continue;
            }
            for (int j = 0; j < sent_n; j++) {
                if (strcmp(sent[j].message_id, mid->valuestring) != 0) {
                    continue;
                }
                if (strcmp(status->valuestring, "accepted") == 0) {
                    if (oq_ack(sent[j].filename) == ESP_OK) {
                        acked++;
                    }
                } else if (strcmp(status->valuestring, "duplicate") == 0) {
                    /* §9: mükerrer = istemci için kabul; kuyruktan düş ( Senaryo D ) */
                    if (oq_ack(sent[j].filename) == ESP_OK) {
                        dup++;
                    }
                } else if (strcmp(status->valuestring, "rejected") == 0) {
                    if (oq_dead_letter(sent[j].filename) == ESP_OK) {
                        dead++;
                    }
                }
                break;
            }
        }
    }
    cJSON_Delete(root);
    ESP_LOGI(TAG, "Sonuçlar: %d kabul, %d mükerrer, %d dead_letter", acked, dup, dead);
}

/* Yanıt gövdesini toplayarak POST (callback tabanlı). */
typedef struct { char buf[2048]; int len; } resp_capture_t;

static esp_err_t on_response(esp_http_client_event_t *evt)
{
    resp_capture_t *cap = (resp_capture_t *)evt->user_data;
    if (evt->event_id == HTTP_EVENT_ON_DATA && cap && cap->len < (int)sizeof(cap->buf) - 1) {
        int n = evt->data_len;
        if (n > (int)sizeof(cap->buf) - 1 - cap->len) {
            n = (int)sizeof(cap->buf) - 1 - cap->len;
        }
        memcpy(cap->buf + cap->len, evt->data, (size_t)n);
        cap->len += n;
    }
    return ESP_OK;
}

static esp_err_t http_post_batch_full(const char *json_body, char *out_resp, int out_len)
{
    resp_capture_t cap = {0};
    esp_http_client_config_t config = {
        .url = CONFIG_TOPRAK_SYNC_URL,
        .method = HTTP_METHOD_POST,
        .timeout_ms = 15000,
        .event_handler = on_response,
        .user_data = &cap,
    };
    esp_http_client_handle_t client = esp_http_client_init(&config);
    esp_http_client_set_header(client, "Content-Type", "application/json");
    esp_http_client_set_header(client, "device-token", CONFIG_TOPRAK_DEVICE_TOKEN);
    esp_http_client_set_post_field(client, json_body, strlen(json_body));

    esp_err_t err = esp_http_client_perform(client);
    int status = esp_http_client_get_status_code(client);
    esp_http_client_cleanup(client);

    cap.buf[cap.len] = '\0';
    if (out_resp && out_len > 0) {
        snprintf(out_resp, (size_t)out_len, "%s", cap.buf);
    }

    if (err != ESP_OK) {
        ESP_LOGE(TAG, "Sync POST başarısız: %s", esp_err_to_name(err));
        return ESP_FAIL;
    }
    if (status >= 200 && status < 300) {
        return ESP_OK;
    }
    ESP_LOGE(TAG, "Sync HTTP %d", status);
    return ESP_FAIL;
}

void device_sync_init(void)
{
    s_backoff_ms = 0;
    s_next_retry_us = 0;
    s_seq = 0;
}

esp_err_t device_sync_flush(void)
{
    if (!oq_ready()) {
        return ESP_ERR_INVALID_STATE;
    }
    if (device_sync_in_backoff()) {
        return ESP_ERR_INVALID_STATE;
    }

    oq_entry_t batch[BATCH_MAX];
    int n = oq_list_pending(batch, BATCH_MAX);
    if (n <= 0) {
        return ESP_ERR_NOT_FOUND;
    }

    /* Batch gövdesi: {"measurements":[...], "events":[...]} (§13.1)
     * Mesaj JSON'ları zaten dosyada; içeriklerini doğrudan diziye gömüyoruz. */
    cJSON *root = cJSON_CreateObject();
    cJSON *measurements = cJSON_CreateArray();
    cJSON *events = cJSON_CreateArray();
    cJSON_AddItemToObject(root, "measurements", measurements);
    cJSON_AddItemToObject(root, "events", events);

    sent_entry_t sent[BATCH_MAX];
    int sent_n = 0;
    char content[512];
    for (int i = 0; i < n; i++) {
        if (oq_read_entry(batch[i].filename, content, sizeof(content)) != ESP_OK) {
            ESP_LOGW(TAG, "Dosya okunamadı (atlandı): %s", batch[i].filename);
            continue;
        }
        cJSON *msg = cJSON_Parse(content);
        if (!msg) {
            /* bozuk kayıt → dead_letter (kaybolmasın, incelemeye) */
            oq_dead_letter(batch[i].filename);
            continue;
        }
        cJSON *arr = batch[i].critical ? events : measurements;
        cJSON_AddItemToArray(arr, msg);
        snprintf(sent[sent_n].filename, sizeof(sent[sent_n].filename), "%s", batch[i].filename);
        snprintf(sent[sent_n].message_id, sizeof(sent[sent_n].message_id), "%s", batch[i].message_id);
        sent_n++;
    }

    if (sent_n == 0) {
        cJSON_Delete(root);
        return ESP_ERR_NOT_FOUND;
    }

    char *body = cJSON_PrintUnformatted(root);
    cJSON_Delete(root);
    if (!body) {
        return ESP_ERR_NO_MEM;
    }

    char resp[2048];
    esp_err_t err = http_post_batch_full(body, resp, sizeof(resp));
    free(body);

    if (err != ESP_OK) {
        backoff_raise(); /* §11 — dosyalar kuyrukta kalır, veri kaybı yok */
        return ESP_FAIL;
    }

    backoff_reset();
    process_results(resp, sent, sent_n);
    ESP_LOGI(TAG, "Batch tamam: %d mesaj gönderildi, kuyrukta %d kaldı", sent_n, oq_count());
    return ESP_OK;
}
