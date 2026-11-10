/* TOPRAK - Çoklu Dil Desteği (i18n) - Türkçe / İngilizce */

(function () {
  "use strict";

  const STORAGE_KEY = "toprak-lang";
  const SUPPORTED = ["tr", "en"];

  const translations = {
    tr: {
      // Navigation
      nav_dashboard: "Gösterge Paneli",
      nav_devices: "Cihazlar",
      nav_fields: "Tarla",
      nav_irrigation: "Sulama",
      nav_soil: "Toprak",
      nav_fertilizer: "Gübre",
      nav_harvest: "Hasat",
      nav_rotation: "Dönüşüm",
      nav_weather: "Hava Durumu",
      nav_settings: "Ayarlar",
      nav_logout: "Çıkış",

      // Dashboard
      dash_title: "Tarım Gösterge Paneli",
      dash_live_data: "Canlı Veri",
      dash_device_health: "Cihaz Sağlığı",
      dash_online: "Çevrimiçi",
      dash_offline: "Çevrimdışı",
      dash_avg_temp: "Ortalama Sıcaklık",
      dash_avg_moisture: "Ortalama Toprak Nem",
      dash_avg_humidity: "Ortalama Nem",
      dash_avg_ph: "Ortalama pH",
      dash_alerts: "Uyarılar",
      dash_no_alerts: "Uyarı yok",
      dash_view_all: "Tümünü Görüntüle",

      // Alerts
      alert_title: "Uyarı Yönetimi",
      alert_mark_read: "Okundu İşaretle",
      alert_mark_all_read: "Tümünü Okundu İşaretle",
      alert_delete: "Sil",
      alert_confirm_delete: "Bu uyarıyı silmek istediğinizden emin misiniz?",
      alert_no_data: "Uyarı verisi yok",

      // Settings
      settings_title: "Ayarlar",
      settings_language: "Dil",
      settings_language_tr: "Türkçe",
      settings_language_en: "İngilizce",
      settings_theme: "Tema",
      settings_theme_light: "Açık Mod",
      settings_theme_dark: "Karanlık Mod",
      settings_notifications: "Bildirimler",
      settings_notif_email: "E-posta Bildirimleri",
      settings_notif_sms: "SMS Bildirimleri",
      settings_notif_push: "Push Bildirimleri",
      settings_email_address: "E-posta Adresi",
      settings_phone_number: "Telefon Numarası",
      settings_save: "Kaydet",
      settings_saved: "Ayarlar kaydedildi",

      // Common
      common_save: "Kaydet",
      common_cancel: "İptal",
      common_delete: "Sil",
      common_edit: "Düzenle",
      common_search: "Ara",
      common_loading: "Yükleniyor...",
      common_error: "Hata oluştu",
      common_success: "Başarılı",
      common_close: "Kapat",

      // Irrigation
      irrig_title: "Sulama Optimizasyonu",
      irrig_current_moisture: "Mevcut Toprak Nem",
      irrig_action: "Eylem",
      irrig_action_needed: "Sulama Gerekli",
      irrig_action_stop: "Sulama Durdur",
      irrig_action_optimal: "Optimal",
      irrig_duration: "Önerilen Süre (dakika)",
      irrig_priority: "Öncelik",

      // Weather
      weather_title: "Hava Durumu",
      weather_temp: "Sıcaklık",
      weather_humidity: "Nem",
      weather_forecast: "Tahmin",

      // ML / AI
      ml_title: "Yapay Zeka Tahminleri",
      ml_yield: "Verim Tahmini",
      ml_disease: "Hastalık Riski",
      ml_feature_importance: "Özellik Önem Derecesi",

      // Notifications
      notif_title: "Bildirim Ayarları",
      notif_email_test: "Test E-postası Gönder",
      notif_sms_test: "Test SMS'i Gönder",
      notif_email_sent: "Test e-postası gönderildi",
      notif_sms_sent: "Test SMS'i gönderildi",
      notif_preferences: "Bildirim Tercihleri",
    },
    en: {
      // Navigation
      nav_dashboard: "Dashboard",
      nav_devices: "Devices",
      nav_fields: "Fields",
      nav_irrigation: "Irrigation",
      nav_soil: "Soil",
      nav_fertilizer: "Fertilizer",
      nav_harvest: "Harvest",
      nav_rotation: "Rotation",
      nav_weather: "Weather",
      nav_settings: "Settings",
      nav_logout: "Logout",

      // Dashboard
      dash_title: "Farming Dashboard",
      dash_live_data: "Live Data",
      dash_device_health: "Device Health",
      dash_online: "Online",
      dash_offline: "Offline",
      dash_avg_temp: "Avg Temperature",
      dash_avg_moisture: "Avg Soil Moisture",
      dash_avg_humidity: "Avg Humidity",
      dash_avg_ph: "Avg pH",
      dash_alerts: "Alerts",
      dash_no_alerts: "No alerts",
      dash_view_all: "View All",

      // Alerts
      alert_title: "Alert Management",
      alert_mark_read: "Mark as Read",
      alert_mark_all_read: "Mark All as Read",
      alert_delete: "Delete",
      alert_confirm_delete: "Are you sure you want to delete this alert?",
      alert_no_data: "No alert data",

      // Settings
      settings_title: "Settings",
      settings_language: "Language",
      settings_language_tr: "Turkish",
      settings_language_en: "English",
      settings_theme: "Theme",
      settings_theme_light: "Light Mode",
      settings_theme_dark: "Dark Mode",
      settings_notifications: "Notifications",
      settings_notif_email: "Email Notifications",
      settings_notif_sms: "SMS Notifications",
      settings_notif_push: "Push Notifications",
      settings_email_address: "Email Address",
      settings_phone_number: "Phone Number",
      settings_save: "Save",
      settings_saved: "Settings saved",

      // Common
      common_save: "Save",
      common_cancel: "Cancel",
      common_delete: "Delete",
      common_edit: "Edit",
      common_search: "Search",
      common_loading: "Loading...",
      common_error: "Error occurred",
      common_success: "Success",
      common_close: "Close",

      // Irrigation
      irrig_title: "Irrigation Optimization",
      irrig_current_moisture: "Current Soil Moisture",
      irrig_action: "Action",
      irrig_action_needed: "Irrigation Needed",
      irrig_action_stop: "Stop Irrigation",
      irrig_action_optimal: "Optimal",
      irrig_duration: "Recommended Duration (min)",
      irrig_priority: "Priority",

      // Weather
      weather_title: "Weather",
      weather_temp: "Temperature",
      weather_humidity: "Humidity",
      weather_forecast: "Forecast",

      // ML / AI
      ml_title: "AI Predictions",
      ml_yield: "Yield Prediction",
      ml_disease: "Disease Risk",
      ml_feature_importance: "Feature Importance",

      // Notifications
      notif_title: "Notification Settings",
      notif_email_test: "Send Test Email",
      notif_sms_test: "Send Test SMS",
      notif_email_sent: "Test email sent",
      notif_sms_sent: "Test SMS sent",
      notif_preferences: "Notification Preferences",
    },
  };

  let currentLang = "tr";

  function getLang() {
    return currentLang;
  }

  function setLang(lang) {
    if (!SUPPORTED.includes(lang)) return;
    currentLang = lang;
    try {
      localStorage.setItem(STORAGE_KEY, lang);
    } catch (e) {}
    document.documentElement.lang = lang;
    updatePage();
    dispatchLangChange();
  }

  function init() {
    let saved = null;
    try {
      saved = localStorage.getItem(STORAGE_KEY);
    } catch (e) {}
    if (SUPPORTED.includes(saved)) {
      currentLang = saved;
    } else if (
      window.navigator &&
      window.navigator.language &&
      window.navigator.language.startsWith("en")
    ) {
      currentLang = "en";
    }
    document.documentElement.lang = currentLang;
    updatePage();
  }

  function t(key) {
    const langTranslations = translations[currentLang] || translations.tr;
    return langTranslations[key] || key;
  }

  function updatePage() {
    // Translate elements with data-i18n attribute
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.getAttribute("data-i18n");
      el.textContent = t(key);
    });

    // Translate placeholders with data-i18n-placeholder
    document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
      const key = el.getAttribute("data-i18n-placeholder");
      el.placeholder = t(key);
    });

    // Translate titles with data-i18n-title
    document.querySelectorAll("[data-i18n-title]").forEach((el) => {
      const key = el.getAttribute("data-i18n-title");
      el.title = t(key);
    });
  }

  function dispatchLangChange() {
    window.dispatchEvent(new CustomEvent("toprak-lang-change", { detail: { lang: currentLang } }));
  }

  // Expose globally
  window.TOPRAK_I18N = {
    init,
    t,
    setLang,
    getLang,
    translations,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();