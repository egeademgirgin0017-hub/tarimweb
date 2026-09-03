import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, TextInput, StyleSheet, ScrollView, Switch, Alert } from 'react-native';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';
import { ENDPOINTS } from '../config/api';
import { Card, SectionTitle, AppButton } from '../components/UI';
import { colors, radius } from '../constants/theme';

const PREFS = [
  { key: 'alert_soil_low', label: 'Düşük toprak nemi uyarısı', icon: '💧' },
  { key: 'alert_high_temp', label: 'Yüksek sıcaklık uyarısı', icon: '🌡️' },
  { key: 'alert_device_offline', label: 'Cihaz çevrimdışı uyarısı', icon: '📡' },
  { key: 'weekly_email', label: 'Haftalık e-posta özeti', icon: '📧' },
  { key: 'email_on_alert', label: 'Uyarı e-postaları', icon: '✉️' },
  { key: 'push_notifications', label: 'Push bildirimleri', icon: '🔔' },
];

export default function ProfileScreen() {
  const { user, logout, refreshMe, updateUser } = useAuth();
  const [prefs, setPrefs] = useState({});
  const [thresholds, setThresholds] = useState({});
  const [soilLow, setSoilLow] = useState('25');
  const [highTemp, setHighTemp] = useState('40');
  const [lowLight, setLowLight] = useState('50');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      const [me, prefRes, thrRes] = await Promise.all([
        api.get(ENDPOINTS.me),
        api.get(ENDPOINTS.preferences),
        api.get(ENDPOINTS.thresholds),
      ]);
      updateUser(me);
      setPrefs(prefRes.preferences || {});
      const t = thrRes.thresholds || {};
      setThresholds(t);
      setSoilLow(String(t.soil_low ?? 25));
      setHighTemp(String(t.high_temp ?? 40));
      setLowLight(String(t.low_light ??  50));
      setError(null);
    } catch (e) {
      setError(e.message || 'Profil yüklenemedi.');
    } finally {
      setLoading(false);
    }
  }, [updateUser]);

  useEffect(() => {
    load();
  }, [load]);

  const togglePref = async (key, value) => {
    const next = { ...prefs, [key]: value };
    setPrefs(next);
    try {
      await api.put(ENDPOINTS.preferences, { [key]: value });
    } catch (e) {
      setPrefs(prefs);
      setError(e.message || 'Tercih kaydedilemedi.');
    }
  };

  const saveThresholds = async () => {
    const soilLowNum = Number(soilLow);
    const highTempNum = Number(highTemp);
    const lowLightNum = Number(lowLight);
    if (Number.isNaN(soilLowNum) || Number.isNaN(highTempNum) || Number.isNaN(lowLightNum)) {
      setError('Eşikler sayısal olmalı.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.put(ENDPOINTS.thresholds, {
        soil_low: soilLowNum,
        high_temp: highTempNum,
        low_light: lowLightNum,
      });
      Alert.alert('Başarılı', 'Uyarı eşikleri güncellendi.');
    } catch (e) {
      setError(e.message || 'Eşikler kaydedilemedi.');
    } finally {
      setSaving(false);
    }
  };

  const handleLogout = async () => {
    await logout();
  };

  if (loading) return null;

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
      <Card style={styles.profileCard}>
        <View style={styles.avatar}><Text style={styles.avatarText}>👤</Text></View>
        <Text style={styles.name}>{user?.name || 'Kullanıcı'}</Text>
        <Text style={styles.email}>{user?.email || ''}</Text>
        {user?.city ? <View style={styles.cityChip}><Text style={styles.cityText}>📍 {user.city}</Text></View> : null}
      </Card>

      {error ? <Text style={styles.error}>{error}</Text> : null}

      <SectionTitle>Bildirim Tercihleri</SectionTitle>
      <Card>
        {PREFS.map((p) => (
          <View key={p.key} style={styles.prefRow}>
            <Text style={styles.prefLabel}>{p.icon} {p.label}</Text>
            <Switch
              value={Boolean(prefs[p.key])}
              onValueChange={(v) => togglePref(p.key, v)}
              trackColor={{ false: colors.border, true: colors.primary }}
              thumbColor="#fff"
            />
          </View>
        ))}
      </Card>

      <SectionTitle>Uyarı Eşikleri</SectionTitle>
      <Card>
        <View style={styles.thresholdRow}>
          <View style={styles.thresholdField}>
            <Text style={styles.thresholdLabel}>Nem alt sınırı (%)</Text>
            <TextInput style={styles.input} value={soilLow} onChangeText={setSoilLow} keyboardType="numeric" />
          </View>
          <View style={styles.thresholdField}>
            <Text style={styles.thresholdLabel}>Sıcaklık üst sınırı (°C)</Text>
            <TextInput style={styles.input} value={highTemp} onChangeText={setHighTemp} keyboardType="numeric" />
          </View>
        </View>
        <View style={styles.thresholdRow}>
          <View style={styles.thresholdField}>
            <Text style={styles.thresholdLabel}>Düşük ışık (lx)</Text>
            <TextInput style={styles.input} value={lowLight} onChangeText={setLowLight} keyboardType="numeric" />
          </View>
        </View>
        <AppButton title="Eşikleri Kaydet" onPress={saveThresholds} loading={saving} />
      </Card>

      <View style={styles.logoutWrap}>
        <AppButton title="Çıkış Yap" onPress={handleLogout} danger />
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: {
    flex:  1,
    backgroundColor: colors.background,
  },
  content: {
    padding: 16,
    paddingBottom:  32,
  },
  profileCard: {
    alignItems: 'center',
    paddingVertical:  20,
  },
  avatar: {
    width: 56,
    height:  56,
    borderRadius:  28,
    backgroundColor: colors.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom:  8,
  },
  avatarText: {
    fontSize:  26,
  },
  name: {
    fontSize:  20,
    fontWeight: '800',
    color: colors.text,
  },
  email: {
    fontSize:  13,
    color: colors.textMuted,
    marginTop:  2,
  },
  cityChip: {
    marginTop:  8,
    backgroundColor: colors.primaryLight,
    borderRadius: radius.full,
    paddingHorizontal:  12,
    paddingVertical:  4,
  },
  cityText: {
    color: colors.primaryDark,
    fontSize:  12,
    fontWeight: '600',
  },
  error: {
    color: colors.danger,
    marginTop:  10,
  },
  prefRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical:  6,
  },
  prefLabel: {
    fontSize:  14,
    color: colors.text,
    flex:  1,
    marginRight:  8,
  },
  thresholdRow: {
    flexDirection: 'row',
    marginBottom:  8,
  },
  thresholdField: {
    flex:  1,
    marginHorizontal:  4,
  },
  thresholdLabel: {
    fontSize:  12,
    color: colors.textMuted,
    marginBottom:  4,
  },
  input: {
    borderWidth:  1,
    borderColor: colors.border,
    borderRadius: radius.md,
    paddingHorizontal:  12,
    paddingVertical:  10,
    fontSize:  15,
    color: colors.text,
    backgroundColor: '#fff',
  },
  logoutWrap: {
    marginTop:  24,
  },
});