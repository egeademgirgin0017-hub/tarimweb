// Backend API adresi — ortam değişkeninden gelir, koda gömülmez.
// Geliştirme: EXPO_PUBLIC_API_URL=http://<bilgisayar-ip>:8000
// Üretim:     EXPO_PUBLIC_API_URL=https://api.senin-domainin.com
// Port kontratı: backend 8000 dinler (GUNICORN_BIND + nginx upstream).
export const API_URL =
  process.env.EXPO_PUBLIC_API_URL || 'http://192.168.1.124:8000';

export const ENDPOINTS = {
  login: '/api/authentication/login',
  register: '/api/users/register',
  me: '/api/users/me',
  preferences: '/api/users/preferences',
  thresholds: '/api/users/thresholds',
  farms: '/api/farms',
  farmStats: (id) => `/api/farms/${id}/stats`,
  devices: '/api/devices',
  deviceStats: (id) => `/api/devices/${id}/stats`,
  sensorData: (id, limit = 50) => `/api/sensors/data/${id}?limit=${limit}`,
  simulate: '/api/sensors/simulate',
  irrigation: '/api/irrigation',
  irrigationRules: '/api/irrigation/rules',
};