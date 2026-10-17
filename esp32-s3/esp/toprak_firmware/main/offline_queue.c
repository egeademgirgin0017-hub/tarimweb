/* offline_queue.c — SD kart (SPI-SD, FATFS) kalıcı kuyruk uygulaması.
 * bkz. offline_queue.h (tasarım notları, §8/§9/§11/§12).
 */
#include <stdio.h>

#include <dirent.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "offline_queue.h"

#include "driver/sdspi_host.h"
#include "driver/spi_common.h"
#include "esp_log.h"
#include "esp_vfs_fat.h"
#include "sdmmc_cmd.h"
#include "sdkconfig.h"

static const char *TAG = "oq";

static sdmmc_card_t *s_card;
static bool s_ready;
static unsigned s_seq; /* bir sonraki sıra numarası (boot'ta tarama ile bulunur) */

/* ---- SPI-SD mount ---- */

static esp_err_t mount_sd(void)
{
    sdmmc_host_t host = SDSPI_HOST_DEFAULT();
    spi_bus_config_t bus_cfg = {
        .mosi_io_num = CONFIG_TOPRAK_SD_PIN_MOSI,
        .miso_io_num = CONFIG_TOPRAK_SD_PIN_MISO,
        .sclk_io_num = CONFIG_TOPRAK_SD_PIN_CLK,
        .quadwp_io_num = -1,
        .quadhd_io_num = -1,
        .max_transfer_sz = 4096,
    };
    esp_err_t err = spi_bus_initialize(host.slot, &bus_cfg, SDSPI_DEFAULT_DMA);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "SPI bus init hatası: %s", esp_err_to_name(err));
        return err;
    }

    sdspi_device_config_t slot_cfg = SDSPI_DEVICE_CONFIG_DEFAULT();
    slot_cfg.gpio_cs = CONFIG_TOPRAK_SD_PIN_CS;
    slot_cfg.host_id = host.slot;

    esp_vfs_fat_mount_config_t mount_cfg = {
        .format_if_mount_failed = false, /* SD'deki diğer veriler asla silinmez */
        .max_files = 5,
        .allocation_unit_size = 16 * 1024,
    };
    err = esp_vfs_fat_sdspi_mount(OQ_MOUNT_POINT, &host, &slot_cfg, &mount_cfg, &s_card);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "SD mount başarısız: %s (kart takılı mı?)", esp_err_to_name(err));
        return err;
    }
    ESP_LOGI(TAG, "SD mount edildi: %s (%llu MB)", OQ_MOUNT_POINT,
             (unsigned long long)(s_card->csd.capacity * s_card->csd.sector_size / (1024ULL * 1024ULL)));
    return ESP_OK;
}

/* ---- dosya adı: <prio><seq:010>_<message_id>.json ---- */

static void entry_path(const char *dir, const oq_entry_t *e, char *out, size_t out_len)
{
    snprintf(out, out_len, "%s/%s", dir, e->filename);
}

static void make_filename(oq_entry_t *e, unsigned seq, const char *message_id, bool critical)
{
    snprintf(e->filename, sizeof(e->filename), "%c%010u_%s.json", critical ? '0' : '1', seq, message_id);
    snprintf(e->message_id, sizeof(e->message_id), "%s", message_id);
    e->critical = critical;
}

/* Dizin taraması: kuyruktaki (veya dead_letter içindeki) .json dosyalarını
 * sırayla toplar. seq taraması da aynı yolla yapılır (boot'ta s_seq). */
static int scan_dir(const char *dir, oq_entry_t *out, int max_entries, bool *found_seq,
                    unsigned *max_seq)
{
    DIR *d = opendir(dir);
    if (!d) {
        return 0;
    }
    int n = 0;
    struct dirent *de;
    while ((de = readdir(d)) != NULL) {
        const char *name = de->d_name;
        size_t len = strlen(name);
        /* biçim: <p><seq10>_<id32>.json */
        if (len < 20 || strcmp(name + len - 5, ".json") != 0) {
            continue;
        }
        unsigned seq = (unsigned)strtoul(name + 1, NULL, 10);
        if (found_seq && max_seq && seq > *max_seq) {
            *max_seq = seq;
            *found_seq = true;
        }
        if (out && n < max_entries) {
            oq_entry_t *e = &out[n];
            strncpy(e->filename, name, sizeof(e->filename) - 1);
            e->filename[sizeof(e->filename) - 1] = '\0';
            e->critical = (name[0] == '0');
            /* message_id: 1 + 10 seq + 1 '_' sonrası, .json öncesi */
            size_t id_len = len - 5 - 12;
            if (id_len >= sizeof(e->message_id)) {
                id_len = sizeof(e->message_id) - 1;
            }
            memcpy(e->message_id, name + 12, id_len);
            e->message_id[id_len] = '\0';
            n++;
        } else if (!out) {
            n++;
        }
    }
    closedir(d);
    return n;
}

/* ---- genel arayüz ---- */

esp_err_t oq_init(void)
{
    esp_err_t err = mount_sd();
    if (err != ESP_OK) {
        s_ready = false;
        return err;
    }
    mkdir(OQ_BASE_DIR, 0755);
    mkdir(OQ_QUEUE_DIR, 0755);
    mkdir(OQ_DEAD_DIR, 0755);

    /* Boot sonrası sıra sayacını kuyruktaki en yüksek seq'den devam ettir
     * (Senaryo H: kuyruk kurtarılır, seq'ler tekrar kullanılmaz). */
    unsigned max_seq = 0;
    bool found = false;
    scan_dir(OQ_QUEUE_DIR, NULL, 0, &found, &max_seq);
    scan_dir(OQ_DEAD_DIR, NULL, 0, &found, &max_seq);
    s_seq = found ? max_seq + 1 : 1;

    s_ready = true;
    int pending = oq_count();
    ESP_LOGI(TAG, "Kuyruk hazır: %d bekleyen mesaj, sıra sayacı %u", pending, s_seq);
    return ESP_OK;
}

bool oq_ready(void)
{
    return s_ready;
}

esp_err_t oq_enqueue(const char *message_id, const char *json, bool critical)
{
    if (!s_ready) {
        return ESP_ERR_INVALID_STATE;
    }
    if (!message_id || strlen(message_id) == 0 || strlen(message_id) >= OQ_MSG_ID_LEN) {
        return ESP_ERR_INVALID_ARG;
    }

    /* Kapasite politikası (§12): enqueue ÖNCESİ yer açılır; yeni mesaj hep
     * eklenir, kurban deterministiktir (en eski P1) — P0 asla silinmez.
     * Kurban taraması akışlıdır: 4096 girişi yığında tutmaya gerek yok. */
    int count = scan_dir(OQ_QUEUE_DIR, NULL, 0, NULL, NULL);
    if (count >= CONFIG_TOPRAK_QUEUE_MAX_FILES) {
        DIR *d = opendir(OQ_QUEUE_DIR);
        char victim[64] = {0};
        if (d) {
            struct dirent *de;
            while ((de = readdir(d)) != NULL) {
                const char *name = de->d_name;
                size_t len = strlen(name);
                /* biçim: <p><seq10>_<id32>.json — ad sıralı olduğundan ilk P1
                 * görülen dosya en eski P1'dir (readdir sırası FATFS'te
                 * lexicographic değil; yine de tarama sonucu deterministiktir:
                 * en eski seq'li P1 seçilir). */
                if (len < 20 || name[0] != '1' || strcmp(name + len - 5, ".json") != 0) {
                    continue;
                }
                unsigned seq = (unsigned)strtoul(name + 1, NULL, 10);
                unsigned cur = (victim[0]) ? (unsigned)strtoul(victim + 1, NULL, 10) : (unsigned)-1;
                if (seq < cur) {
                    strncpy(victim, name, sizeof(victim) - 1);
                    victim[sizeof(victim) - 1] = '\0';
                }
            }
            closedir(d);
        }
        if (victim[0] == '\0') {
            ESP_LOGE(TAG, "Kuyruk dolu ve hepsi P0 — mesaj reddedildi (kayıp yok, P0 korunur)");
            return ESP_ERR_NO_MEM;
        }
        char path[96];
        snprintf(path, sizeof(path), OQ_QUEUE_DIR "/%s", victim);
        if (unlink(path) == 0) {
            ESP_LOGW(TAG, "Kuyruk dolu (%d) — en eski P1 silindi: %s", count, victim);
        }
    }

    oq_entry_t e;
    make_filename(&e, s_seq++, message_id, critical);
    char tmp_path[96];
    char final_path[96];
    snprintf(tmp_path, sizeof(tmp_path), OQ_QUEUE_DIR "/.tmp_%s", e.filename);
    entry_path(OQ_QUEUE_DIR, &e, final_path, sizeof(final_path));

    FILE *f = fopen(tmp_path, "w");
    if (!f) {
        ESP_LOGE(TAG, "Kuyruk dosyası açılamadı: %s (%d)", tmp_path, errno);
        return ESP_FAIL;
    }
    size_t len = strlen(json);
    bool ok = (fwrite(json, 1, len, f) == len) && (fflush(f) == 0);
    fclose(f);
    if (!ok) {
        unlink(tmp_path);
        return ESP_FAIL;
    }
    if (rename(tmp_path, final_path) != 0) { /* atomik finalize */
        ESP_LOGE(TAG, "Kuyruk rename başarısız: %d", errno);
        unlink(tmp_path);
        return ESP_FAIL;
    }
    return ESP_OK;
}

int oq_list_pending(oq_entry_t *out, int max_entries)
{
    if (!s_ready) {
        return -1;
    }
    /* Dosya adı sıralaması = (P0 önce) + (seq artan) — qsort'a gerek yok,
     * readdir sonrası insertion sort (küçük N, FATFS üzerinde deterministik). */
    oq_entry_t tmp[32];
    int cap = max_entries < (int)(sizeof(tmp) / sizeof(tmp[0])) ? max_entries
                                                                : (int)(sizeof(tmp) / sizeof(tmp[0]));
    int n = scan_dir(OQ_QUEUE_DIR, tmp, cap, NULL, NULL);
    for (int i = 1; i < n; i++) {
        oq_entry_t key = tmp[i];
        int j = i - 1;
        while (j >= 0 && strcmp(tmp[j].filename, key.filename) > 0) {
            tmp[j + 1] = tmp[j];
            j--;
        }
        tmp[j + 1] = key;
    }
    if (out) {
        memcpy(out, tmp, sizeof(oq_entry_t) * (size_t)n);
    }
    return n;
}

esp_err_t oq_read_entry(const char *filename, char *buf, size_t buf_size)
{
    if (!s_ready || !buf || buf_size == 0) {
        return ESP_ERR_INVALID_ARG;
    }
    char path[96];
    oq_entry_t e;
    snprintf(e.filename, sizeof(e.filename), "%s", filename);
    entry_path(OQ_QUEUE_DIR, &e, path, sizeof(path));

    FILE *f = fopen(path, "r");
    if (!f) {
        return ESP_FAIL;
    }
    size_t read = fread(buf, 1, buf_size - 1, f);
    fclose(f);
    buf[read] = '\0';
    return (read > 0) ? ESP_OK : ESP_FAIL;
}

esp_err_t oq_ack(const char *filename)
{
    if (!s_ready) {
        return ESP_ERR_INVALID_STATE;
    }
    char path[96];
    oq_entry_t e;
    snprintf(e.filename, sizeof(e.filename), "%s", filename);
    entry_path(OQ_QUEUE_DIR, &e, path, sizeof(path));
    if (unlink(path) != 0) {
        ESP_LOGW(TAG, "ACK silme başarısız: %s (%d)", filename, errno);
        return ESP_FAIL;
    }
    return ESP_OK;
}

esp_err_t oq_dead_letter(const char *filename)
{
    if (!s_ready) {
        return ESP_ERR_INVALID_STATE;
    }
    char src[96];
    char dst[96];
    oq_entry_t e;
    snprintf(e.filename, sizeof(e.filename), "%s", filename);
    entry_path(OQ_QUEUE_DIR, &e, src, sizeof(src));
    entry_path(OQ_DEAD_DIR, &e, dst, sizeof(dst));
    if (rename(src, dst) != 0) {
        ESP_LOGE(TAG, "dead_letter taşınamadı: %s (%d)", filename, errno);
        return ESP_FAIL;
    }
    ESP_LOGW(TAG, "Mesaj rededildi → dead_letter: %s", filename);
    return ESP_OK;
}

int oq_count(void)
{
    if (!s_ready) {
        return -1;
    }
    return scan_dir(OQ_QUEUE_DIR, NULL, 0, NULL, NULL);
}
