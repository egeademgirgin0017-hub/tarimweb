import React, { createContext, useContext, useCallback, useEffect, useState } from 'react';
import { api, setToken as persistToken, restoreToken } from '../services/api';
import { ENDPOINTS } from '../config/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [token, setTokenState] = useState(null);
  const [loading, setLoading] = useState(true);

  const refreshMe = useCallback(async () => {
    const me = await api.get(ENDPOINTS.me);
    setUser(me);
    return me;
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const t = await restoreToken();
        if (t) {
          setTokenState(t);
          await refreshMe();
        }
      } catch (e) {
        // token gecersiz olabilir
      } finally {
        setLoading(false);
      }
    })();
  }, [refreshMe]);

  const login = useCallback(async (email, password) => {
    const data = await api.post(ENDPOINTS.login, { email, password });
    await persistToken(data.token);
    setTokenState(data.token);
    setUser({ name: data.name, email: data.email, city: data.city });
    return data;
  }, []);

  const register = useCallback(async (payload) => {
    return api.post(ENDPOINTS.register, payload);
  }, []);

  const logout = useCallback(async () => {
    await persistToken(null);
    setTokenState(null);
    setUser(null);
  }, []);

  const updateUser = useCallback((me) => {
    setUser(me);
  }, []);

  return (
    <AuthContext.Provider value={{ user, token, loading, login, register, logout, refreshMe, updateUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}