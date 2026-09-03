// Backend API adresi.
// Telefon + bilgisayar aynı WiFi ağında olmalı; bilgisayarın IPv4 adresini girin.
// Örnek: "http://192.168.1.124:5000"
export const API_URL = 'http://192.168.1.124:5000';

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