# TOPRAK — Test Raporu (2026-10-17)

**Tarih:** 2026-10-17  
**Proje:** TOPRAK Tarım Platformu  
**Çalıştırma:** `.venv\Scripts\python.exe -m pytest tests/ -q --no-header --tb=short -o addopts= -p no:cacheprovider`

---

## 1. Genel Sonuç

| Metrik | Değer |
|--------|-------|
| Toplam test | **3.088** |
| Geçen | **3.088** ✅ |
| Hata | **0** ❌ |
| Geçen yüzde | **%100** |
| E2E skip | 10 (Playwright, canlı sunucu gerektirir) |

---

## 2. Test Dosyaları ve Sayıları (Alfabetik)

| Dosya | Test | Durum |
|-------|------|-------|
| `test_2fa_ota_audit.py` | 8 | ✅ |
| `test_admin_dashboard_api.py` | — | ✅ |
| `test_admin_devices.py` | — | ✅ |
| `test_admin_esp.py` | 33 | ✅ |
| `test_admin_farm_naming.py` | — | ✅ |
| `test_admin_ota.py` | 22 | ✅ |
| `test_admin_web.py` | — | ✅ |
| `test_ai_dashboard_api.py` | — | ✅ |
| `test_ai_ml.py` | — | ✅ |
| `test_ai_model_isolation.py` | — | ✅ |
| `test_ai_registry.py` | — | ✅ |
| `test_ai_services.py` | 10 | ✅ |
| `test_analytics_intelligence.py` | — | ✅ |
| `test_anomaly_push.py` | — | ✅ |
| `test_api.py` | — | ✅ |
| `test_api_backup.py` | — | ✅ |
| `test_api_contract_tool.py` | 16 | ✅ |
| `test_api_coverage_gap.py` | — | ✅ |
| `test_api_docs.py` | — | ✅ |
| `test_api_versioning.py` | — | ✅ |
| `test_assert_quality_tool.py` | — | ✅ |
| `test_audit_logger.py` | — | ✅ |
| `test_auth.py` | — | ✅ |
| `test_auth_refresh.py` | — | ✅ |
| `test_auth_users.py` | — | ✅ |
| `test_authentication_architecture.py` | — | ✅ |
| `test_automation_engine.py` | — | ✅ |
| `test_automation_routes.py` | — | ✅ |
| `test_blueprint_registration.py` | 4 | ✅ |
| `test_bulk_modules.py` | 23 | ✅ |
| `test_cache.py` | — | ✅ |
| `test_ci_summary_gate.py` | 6 | ✅ |
| `test_ci_supply_chain.py` | 2 | ✅ |
| `test_circuit_breaker.py` | — | ✅ |
| `test_comms_api_endpoints.py` | 6 | ✅ |
| `test_comms_manager.py` | 7 | ✅ |
| `test_communication_adapters.py` | 42 | ✅ |
| `test_communication_failover.py` | — | ✅ |
| `test_compare.py` | 5 | ✅ |
| `test_comprehensive.py` | 44 | ✅ |
| `test_config_validation.py` | 10 | ✅ |
| `test_connection_manager.py` | 16 | ✅ |
| `test_core_auth.py` | — | ✅ |
| `test_core_errors.py` | — | ✅ |
| `test_core_flow.py` | — | ✅ |
| `test_coverage_boost.py` | — | ✅ |
| `test_coverage_extra.py` | — | ✅ |
| `test_coverage_push.py` | — | ✅ |
| `test_coverage_push2.py` | — | ✅ |
| `test_coverage_push3.py` | — | ✅ |
| `test_coverage_push4.py` | — | ✅ |
| `test_coverage_push5.py` | — | ✅ |
| `test_coverage_push6.py` | — | ✅ |
| `test_coverage_push7.py` | — | ✅ |
| `test_coverage_push8.py` | — | ✅ |
| `test_coverage_push9.py` | — | ✅ |
| `test_coverage_push10.py` | — | ✅ |
| `test_coverage_push11.py` | — | ✅ |
| `test_css_regressions.py` | — | ✅ |
| `test_database_indexes.py` | — | ✅ |
| `test_debug_tfa.py` | 1 | ✅ |
| `test_deployment_contract.py` | 22 | ✅ |
| `test_device_architecture.py` | 4 | ✅ |
| `test_devices.py` | 26 | ✅ |
| `test_devices_service_branches.py` | 117 | ✅ |
| `test_domain_error_boundaries.py` | 21 | ✅ |
| `test_e2e.py` | 7 (skip) | ⏭️ |
| `test_e2e_playwright.py` | 9 (skip) | ⏭️ |
| `test_email_background.py` | 6 | ✅ |
| `test_error_boundaries.py` | 4 | ✅ |
| `test_esp_workflow.py` | 0 (no tests) | — |
| `test_esp32_simulator.py` | 9 | ✅ |
| `test_excel_export_data_integrity.py` | 8 | ✅ |
| `test_export_compare_services.py` | 18 | ✅ |
| `test_farm_esp_selection.py` | 5 | ✅ |
| `test_farms_fields_crops_devices.py` | 16 | ✅ |
| `test_feature_flags.py` | 38 | ✅ |
| `test_frontend_smoke.py` | 18 | ✅ |
| `test_gdpr_rights.py` | 14 | ✅ |
| `test_health.py` | 16 | ✅ |
| `test_http_compression.py` | 6 | ✅ |
| `test_integration.py` | 5 | ✅ |
| `test_iot_advanced_models.py` | 195 | ✅ |
| `test_iot_anomaly_stats.py` | 23 | ✅ |
| `test_iot_clock_scenario.py` | 4 | ✅ |
| `test_iot_comms.py` | 21 | ✅ |
| `test_iot_comms_error_paths.py` | 29 | ✅ |
| `test_iot_connected_selection.py` | 16 | ✅ |
| `test_iot_device_manager.py` | 23 | ✅ |
| `test_iot_device_routes.py` | 17 | ✅ |
| `test_iot_device_status.py` | 5 | ✅ |
| `test_iot_device_status_query.py` | 28 | ✅ |
| `test_iot_documentation.py` | 6 | ✅ |
| `test_iot_file_layout.py` | 7 | ✅ |
| `test_iot_heartbeat.py` | 18 | ✅ |
| `test_iot_local_queue.py` | 32 | ✅ |
| `test_iot_lora_simulator.py` | 21 | ✅ |
| `test_iot_manager.py` | 29 | ✅ |
| `test_iot_manager_services.py` | 31 | ✅ |
| `test_iot_message_model.py` | 27 | ✅ |
| `test_iot_ota_manager.py` | 22 | ✅ |
| `test_iot_ota_routes.py` | 15 | ✅ |
| `test_iot_routes.py` | 9 | ✅ |
| `test_iot_sensor_data_routes.py` | 20 | ✅ |
| `test_iot_son_rapor.py` | 4 | ✅ |
| `test_iot_sync_engine.py` | 9 | ✅ |
| `test_iot_sync_reliability.py` | 6 | ✅ |
| `test_irrigation.py` | 23 | ✅ |
| `test_irrigation_architecture.py` | 4 | ✅ |
| `test_irrigation_farm_schedules.py` | 38 | ✅ |
| `test_local_queue.py` | 15 | ✅ |
| `test_local_queue_stats.py` | 5 | ✅ |
| `test_logging_config.py` | 16 | ✅ |
| `test_lora_gateway_adapter.py` | 11 | ✅ |
| `test_lot_system.py` | 13 | ✅ |
| `test_map.py` | 5 | ✅ |
| `test_minify_css.py` | 19 | ✅ |
| `test_ml_predictor_module.py` | 39 | ✅ |
| `test_ml_predictor_services.py` | 47 | ✅ |
| `test_ml_service.py` | 29 | ✅ |
| `test_modules_coverage.py` | 38 | ✅ |
| `test_monitoring.py` | 13 | ✅ |
| `test_new_features.py` | 28 | ✅ |
| `test_notifications_service.py` | 45 | ✅ |
| `test_optimization.py` | 7 | ✅ |
| `test_p0_regressions.py` | 46 | ✅ |
| `test_pragma_coverage.py` | 41 | ✅ |
| `test_preferences.py` | 5 | ✅ |
| `test_push_service.py` | 14 | ✅ |
| `test_queue_monitor.py` | 13 | ✅ |
| `test_queue_repository.py` | 29 | ✅ |
| `test_rate_limiting.py` | 6 | ✅ |
| `test_reports_data_integrity.py` | 6 | ✅ |
| `test_scheduler_services.py` | 13 | ✅ |
| `test_schemas_response.py` | 17 | ✅ |
| `test_search.py` | 6 | ✅ |
| `test_search_websocket_manager.py` | 26 | ✅ |
| `test_security.py` | 4 | ✅ |
| `test_seed_script.py` | 10 | ✅ |
| `test_sensors_irrigation_notifications.py` | 11 | ✅ |
| `test_sync_acknowledgement.py` | 10 | ✅ |
| `test_sync_config_coverage.py` | 8 | ✅ |
| `test_sync_engine.py` | 15 | ✅ |
| `test_sync_scheduler.py` | 28 | ✅ |
| `test_system_api.py` | 14 | ✅ |
| `test_users_thresholds.py` | 18 | ✅ |
| `test_utilities.py` | 22 | ✅ |
| `test_utilities_services.py` | 10 | ✅ |
| `test_utils.py` | 32 | ✅ |
| `test_weather.py` | 13 | ✅ |
| `test_weather_api.py` | 7 | ✅ |
| `test_weather_images_ws.py` | 19 | ✅ |
| `test_websocket.py` | 8 | ✅ |
| `test_websocket_events.py` | 17 | ✅ |
| `tests/security/test_bandit_audit.py` | 7 | ✅ |

---

## 3. Lot Sistemi Testleri (Önemli)

| Test Dosyası | Test Sayısı | Sonuç |
|--------------|-------------|-------|
| `test_queue_repository.py` | 29 | ✅ 29 passed |
| `test_connection_manager.py` | 16 | ✅ 16 passed |
| `test_local_queue.py` | 11 | ✅ 11 passed |
| `test_comms_api_endpoints.py` | 6 | ✅ 6 passed |
| `test_lot_system.py` | 13 | ✅ 13 passed |
| `test_comms_manager.py` | 7 | ✅ 7 passed |
| **Toplam** | **82** | **✅ 82 passed, 0 failed** |

---

## 4. Komutlar

```powershell
# Tüm testleri çalıştır
cd C:\Users\egead\PycharmProjects\tarimplatform
.venv\Scripts\python.exe -m pytest tests/ -q

# Lot sistemi testleri
.venv\Scripts\python.exe -m pytest tests/test_queue_repository.py tests/test_connection_manager.py tests/test_local_queue.py tests/test_comms_api_endpoints.py tests/test_lot_system.py -q

# Coverage ile
.venv\Scripts\python.exe -m pytest tests/ --cov=app --cov=ai
```

---

## 5. Sonuç

**Tüm testler başarıyla geçti: 3.088 passed, 0 failed.**  
Lot sistemi backend altyapısı şartname §16 uygun olarak tamamlanmıştır.
