import { API_URL } from '../config/api';

// Güvenli saklama: expo-secure-store varsa onu, yoksa AsyncStorage fallback.
// SecureStore root'lu cihazda da AsyncStorage kadar açık değildir.
let _secureStore = null;
try {
  _secureStore = require('expo-secure-store');
} catch {
  _secureStore = null;
}
import AsyncStorage from '@react-native-async-storage/async-storage';

const TOKEN_KEY = 'tarim_token';
const REFRESH_KEY = 'tarim_refresh_token';

let authToken = null;
let refreshToken = null;
const REQUEST_TIMEOUT_MS = 15000;

async function _save(key, value) {
  if (_secureStore) {
    if (value) await _secureStore.setItemAsync(key, value);
    else await _secureStore.deleteItemAsync(key);
  } else if (value) {
    await AsyncStorage.setItem(key, value);
  } else {
    await AsyncStorage.removeItem(key);
  }
}

async function _load(key) {
  try {
    if (_secureStore) return await _secureStore.getItemAsync(key);
  } catch {
    // fallback'e düş
  }
  return AsyncStorage.getItem(key);
}

export const getToken = () => authToken;

export const setToken = async (token, refresh = null) => {
  authToken = token;
  if (refresh !== null) refreshToken = refresh;
  await _save(TOKEN_KEY, token);
  if (refresh !== null) await _save(REFRESH_KEY, refresh);
};

export const restoreToken = async () => {
  authToken = await _load(TOKEN_KEY);
  refreshToken = await _load(REFRESH_KEY);
  return authToken;
};

export const clearToken = async () => {
  authToken = null;
  refreshToken = null;
  await _save(TOKEN_KEY, null);
  await _save(REFRESH_KEY, null);
};

class ApiError extends Error {
  constructor(message, status = 500) {
    super(message);
    this.status = status;
  }
}

async function _tryRefresh() {
  if (!refreshToken) return null;
  try {
    const resp = await fetch(`${API_URL}/api/authentication/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    const data = await resp.json().catch(() => null);
    if (resp.ok && data && data.token) {
      await setToken(data.token, data.refresh_token || refreshToken);
      return data.token;
    }
  } catch {
    // refresh başarısız -> logout gerekir
  }
  return null;
}

async function request(path, options = {}, _retried = false) {
  const headers = {
    'Content-Type': 'application/json',
    ...options.headers,
  };

  if (authToken) {
    headers.Authorization = `Bearer ${authToken}`;
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  let response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers,
      signal: controller.signal,
    });
  } catch (err) {
    clearTimeout(timer);
    if (err && err.name === 'AbortError') {
      throw new ApiError('İstek zaman aşımına uğradı. Tekrar deneyin.', 0);
    }
    throw new ApiError('Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol edin.', 0);
  } finally {
    clearTimeout(timer);
  }

  let data = null;
  try {
    data = await response.json();
  } catch {
    // boş yanıt olabilir
  }

  // Access token öldüyse refresh dene (tek seferlik)
  if (response.status === 401 && !_retried && !path.includes('/authentication/')) {
    const fresh = await _tryRefresh();
    if (fresh) return request(path, options, true);
    await clearToken();
  }

  if (!response.ok) {
    throw new ApiError((data && data.error) || `İstek başarısız (${response.status})`, response.status);
  }

  return data;
}

export const api = {
  get: (path) => request(path, { method: 'GET' }),
  post: (path, body) => request(path, { method: 'POST', body: JSON.stringify(body) }),
  put: (path, body) => request(path, { method: 'PUT', body: JSON.stringify(body) }),
  patch: (path, body) => request(path, { method: 'PATCH', body: JSON.stringify(body) }),
  delete: (path) => request(path, { method: 'DELETE' }),
};