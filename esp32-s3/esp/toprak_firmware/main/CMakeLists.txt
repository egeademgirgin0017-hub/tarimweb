idf_component_register(SRCS "toprak_firmware.c" "offline_queue.c" "device_sync.c"
                       INCLUDE_DIRS "."
                       REQUIRES esp_wifi esp_http_client nvs_flash esp_netif
                                esp_driver_gpio esp_adc esp_rom esp_driver_spi
                                esp_driver_sdspi sdmmc fatfs cjson esp_timer)
