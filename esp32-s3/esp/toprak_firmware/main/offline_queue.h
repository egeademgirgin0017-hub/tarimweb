/* offline_queue.h — SD kart üzerinde kalıcı çevrimdışı mesaj kuyruğu
 *
 * Şartname: yapilmasi_gereken_lot_sistemi §8 (yerel kalıcı kuyruk),
 * §12 (kapasite/öncelik), §9 (message_id ile mükerrer önleme).
 *
 * Tasarım:
 *   - FATFS mount: /sdcard (SPI-SD, pinler Kconfig'ten)
 *   - Kuyruk: /sdcard/toprak/queue/ altında dosya-başına-mesaj
 *     Dosya adı: <prio><seq:010>_<message_id>.json
 *       prio '0' = P0 (kritik olay — asla otomatik silinmez, önce gönderilir)
 *       prio '1' = P1 (normal ölçüm — dolulukta en eski kurban)
 *   - Atomik yazma: önce .tmp, sonra rename (kısmi yazma okunmaz)
 *   - ACK = dosya silme; REDDEDİLEN mesaj dead_letter/ altına taşınır
 *
 * Donanım doğrulanması Aşama 7/8'e aittir (§23.15); bu modül üretim
 * firmware'inin parçasıdır, sahte bir sürümü DEĞİLDİR.
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

#define OQ_MOUNT_POINT   "/sdcard"
#define OQ_BASE_DIR      OQ_MOUNT_POINT "/toprak"
#define OQ_QUEUE_DIR     OQ_BASE_DIR "/queue"
#define OQ_DEAD_DIR      OQ_BASE_DIR "/dead_letter"
#define OQ_MSG_ID_LEN    33 /* 32 hex + NUL */

/* Kuyrukta bekleyen bir mesajın listelenmiş hali. */
typedef struct {
    char filename[48];   /* /sdcard/toprak/queue/ altındaki tam ad */
    char message_id[OQ_MSG_ID_LEN];
    bool critical;       /* P0 mi? */
} oq_entry_t;

/* SD kartı mount eder, kuyruk dizinlerini açar, sıra sayacını tarar.
 * SD yoksa/fail olursa ESP_FAIL döner ve kuyruk devre dışı kalır;
 * cihaz yine ölçer ve (varsa) doğrudan gönderir — sahte başarı yok. */
esp_err_t oq_init(void);

/* Kuyruk mount edilmiş ve kullanılabilir mi? */
bool oq_ready(void);

/* Mesajı kuyruğa yazar (atomik: tmp + rename).
 * `message_id` benzersiz olmalı (§9); dosya adına gömülür.
 * Kapasite (TOPRAK_QUEUE_MAX_FILES) doluysa ÖNCE en eski P1 silinir,
 * yer yoksa yeni mesaj reddedilir (ESP_ERR_NO_MEM) — P0 asla silinmez (§12). */
esp_err_t oq_enqueue(const char *message_id, const char *json, bool critical);

/* Sıralı (P0 önce, sonra seq) en fazla `max_entries` bekleyen mesajı listeler.
 * Dönen sayı: bulunan giriş sayısı (0 = kuyruk boş). */
int oq_list_pending(oq_entry_t *out, int max_entries);

/* `filename` dosyasının içeriğini okur (NUL-terminated). */
esp_err_t oq_read_entry(const char *filename, char *buf, size_t buf_size);

/* Kabul/duplicate edilen mesajı kuyruktan siler (§13.1 ACK). */
esp_err_t oq_ack(const char *filename);

/* Sunucanın reddettiği (rejected) mesajı dead_letter/ altına taşır —
 * kaybolmaz, inceleme için saklanır (§11). */
esp_err_t oq_dead_letter(const char *filename);

/* Kuyruktaki bekleyen mesaj sayısı (SD yoksa -1). */
int oq_count(void);

#ifdef __cplusplus
}
#endif
