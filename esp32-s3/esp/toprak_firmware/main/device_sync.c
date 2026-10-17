/* device_sync.c — cihaz-tarafı senkronizasyon uygulaması (§10/§11/§13.1)
 * bkz. device_sync.h
 * cJSON bağımlılığı kaldırıldı: tüm JSON üretimi/parçalanması snprintf ile.
 */
#include "device_sync.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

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

/* ---- §7 mesaj modeli (cJSON olmadan, snprintf ile) ---- */

void device_sync_build_measurement(const sensor_sample_t *sample, bool critical,
                                   char *out_json, unsigned out_len,
                                   char *out_msg_id)
{
    hex32(out_msg_id);

    /* readings dizisini önceden hazırla (P1 ölçümler için) */
    char readings_buf[256];
    readings_buf[0] = '\0';
    size_t rlen = 0;
    bool first = true;
    struct { const char *type; float value; bool valid; } items[] = {
        {"temperature", sample->temperature, !isnan(sample->temperature)},
        {"humidity",    sample->humidity,    !isnan(sample->humidity)},
        {"soil_moisture", sample->soil_moisture, true},
        {"light",       sample->light,       true},
    };
    for (size_t i = 0; i < sizeof(items) / sizeof(items[0]); i++) {
        if (!items[i].valid) continue;
        if (!first) {
            rlen += snprintf(readings_buf + rlen, sizeof(readings_buf) - rlen, ",");
        }
        first = false;
        rlen += snprintf(readings_buf + rlen, sizeof(readings_buf) - rlen,
                         "{\"type\":\"%s\",\"value\":%.2f}", items[i].type, items[i].value);
    }

    /* Ana nesneyi yaz (hâlâ kapatılmamış, son '}' eklenecek) */
    int written = snprintf(out_json, out_len,
        "{\"schema_version\":%u,\"message_id\":\"%s\",\"message_type\":\"%s\","
        "\"sequence_number\":%u,\"priority\":%u,\"clock_reliability\":\"unknown\"",
        SCHEMA_VERSION, out_msg_id,
        critical ? "critical_event" : "measurement",
        (unsigned)++s_seq, critical ? 0u : 1u);

    if (sample->timestamp_ms > 0 && written > 0 && (size_t)written < out_len) {
        int extra = snprintf(out_json + written, out_len - (size_t)written,
                             ",\"monotonic_ms\":%lld", (long long)sample->timestamp_ms);
        if (extra > 0) written += extra;
    }

    if (critical && written > 0 && (size_t)written < out_len - 1) {
        int extra = snprintf(out_json + written, out_len - (size_t)written,
                             ",\"payload\":{\"event_type\":\"soil_dry\","
                             "\"severity\":\"critical\",\"soil_moisture\":%.2f}",
                             sample->soil_moisture);
        if (extra > 0) written += extra;
    } else if (!critical && written > 0 && (size_t)written < out_len - 1) {
        int extra = snprintf(out_json + written, out_len - (size_t)written,
                             ",\"readings\":[%s]", readings_buf);
        if (extra > 0) written += extra;
    }

    /* Kapanış '}' ekle */
    size_t cur_len = strlen(out_json);
    if (cur_len > 0 && cur_len + 2 <= out_len) {
        out_json[cur_len] = '}';
        out_json[cur_len + 1] = '\0';
    } else if (out_len > 0) {
        out_json[out_len - 1] = '\0';
    }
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
    /* Basit JSON parse: {"results":[{"message_id":"...","status":"..."},...]} */
    int acked = 0, dead = 0, dup = 0;
    const char *p = body;
    bool found_results = false;

    /* "results" anahtarını ve '[''ı bul */
    while (*p) {
        if (strncmp(p, "\"results\"", 9) == 0) {
            p += 9;
            while (*p && *p != '[') p++;
            if (*p == '[') { found_results = true; p++; break; }
        }
        p++;
    }

    if (!found_results) {
        ESP_LOGW(TAG, "Yanıt JSON değil/results yok — dosyalar korundu");
        return;
    }

    while (*p) {
        /* bir nesne başı '{' bul */
        while (*p && *p != '{') p++;
        if (*p != '{') break;
        p++;

        /* "message_id":"<value>" çıkar */
        const char *key = strstr(p, "\"message_id\"");
        if (!key) break;
        key += strlen("\"message_id\"");
        while (*key && *key != ':') key++;
        if (*key != ':') break;
        key++;
        while (*key && *key != '"') key++;
        if (*key != '"') break;
        key++;
        const char *mid_end = strchr(key, '"');
        if (!mid_end) break;
        size_t mid_len = (size_t)(mid_end - key);
        if (mid_len >= OQ_MSG_ID_LEN) mid_len = OQ_MSG_ID_LEN - 1;
        char mid[OQ_MSG_ID_LEN];
        memcpy(mid, key, mid_len);
        mid[mid_len] = '\0';

        /* "status":"<value>" çıkar */
        const char *skey = strstr(mid_end, "\"status\"");
        if (!skey) break;
        skey += strlen("\"status\"");
        while (*skey && *skey != ':') skey++;
        if (*skey != ':') break;
        skey++;
        while (*skey && *skey != '"') skey++;
        if (*skey != '"') break;
        skey++;
        const char *stat_end = strchr(skey, '"');
        if (!stat_end) break;
        size_t stat_len = (size_t)(stat_end - skey);
        if (stat_len >= 16) stat_len = 15;
        char status[16];
        memcpy(status, skey, stat_len);
        status[stat_len] = '\0';

        /* eşleşen sent entry'yi bul ve işle */
        for (int j = 0; j < sent_n; j++) {
            if (strcmp(sent[j].message_id, mid) != 0) continue;
            if (strcmp(status, "accepted") == 0) {
                if (oq_ack(sent[j].filename) == ESP_OK) acked++;
            } else if (strcmp(status, "duplicate") == 0) {
                if (oq_ack(sent[j].filename) == ESP_OK) dup++;
            } else if (strcmp(status, "rejected") == 0) {
                if (oq_dead_letter(sent[j].filename) == ESP_OK) dead++;
            }
            break;
        }

        p = stat_end;
    }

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

    /* Batch gövdesi: {"measurements":[...],"events":[...]} (§13.1)
     * İki geçiş: önce P1 (measurements), sonra P0 (events). */
    char body[4096];
    size_t blen = 0;
    bool first = true;
    char content[512];

    blen += snprintf(body + blen, sizeof(body) - blen, "{\"measurements\":[");

    sent_entry_t sent[BATCH_MAX];
    int sent_n = 0;

    /* Geçiş 1: P1 (normal ölçüm) */
    for (int i = 0; i < n; i++) {
        if (batch[i].critical) continue;
        if (oq_read_entry(batch[i].filename, content, sizeof(content)) != ESP_OK) {
            ESP_LOGW(TAG, "Dosya okunamadı (atlandı): %s", batch[i].filename);
            continue;
        }
        if (!first) blen += snprintf(body + blen, sizeof(body) - blen, ",");
        first = false;
        blen += snprintf(body + blen, sizeof(body) - blen, "%s", content);
        snprintf(sent[sent_n].filename, sizeof(sent[sent_n].filename), "%s", batch[i].filename);
        snprintf(sent[sent_n].message_id, sizeof(sent[sent_n].message_id), "%s", batch[i].message_id);
        sent_n++;
    }

    /* measurements array'ını kapat, events array'ını aç */
    blen += snprintf(body + blen, sizeof(body) - blen, "],\"events\":[");
    first = true;

    /* Geçiş 2: P0 (kritik olay) */
    for (int i = 0; i < n; i++) {
        if (!batch[i].critical) continue;
        if (oq_read_entry(batch[i].filename, content, sizeof(content)) != ESP_OK) {
            ESP_LOGW(TAG, "Dosya okunamadı (atlandı): %s", batch[i].filename);
            continue;
        }
        if (!first) blen += snprintf(body + blen, sizeof(body) - blen, ",");
        first = false;
        blen += snprintf(body + blen, sizeof(body) - blen, "%s", content);
        snprintf(sent[sent_n].filename, sizeof(sent[sent_n].filename), "%s", batch[i].filename);
        snprintf(sent[sent_n].message_id, sizeof(sent[sent_n].message_id), "%s", batch[i].message_id);
        sent_n++;
    }

    if (sent_n == 0) {
        return ESP_ERR_NOT_FOUND;
    }

    blen += snprintf(body + blen, sizeof(body) - blen, "]}");

    char resp[2048];
    esp_err_t err = http_post_batch_full(body, resp, sizeof(resp));

    if (err != ESP_OK) {
        backoff_raise(); /* §11 — dosyalar kuyrukta kalır, veri kaybı yok */
        return ESP_FAIL;
    }

    backoff_reset();
    process_results(resp, sent, sent_n);
    ESP_LOGI(TAG, "Batch tamam: %d mesaj gönderildi, kuyrukta %d kaldı", sent_n, oq_count());
    return ESP_OK;
}