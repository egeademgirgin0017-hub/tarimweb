import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, RefreshControl, TouchableOpacity } from 'react-native';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';
import { ENDPOINTS } from '../config/api';
import { Card, Badge, StatBox, SectionTitle, EmptyState, LoadingView } from '../components/UI';
import { colors } from '../constants/theme';
import { formatDate, formatNumber } from '../utils/format';

export default function DashboardScreen({ navigation }) {
  const { user } = useAuth();
  const [farms, setFarms] = useState([]);
  const [devices, setDevices] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      const [farmRes, devRes] = await Promise.all([
        api.get(ENDPOINTS.farms),
        api.get(ENDPOINTS.devices),
      ]);
      setFarms(farmRes.farms || []);
      setDevices(devRes.devices || []);
      setError(null);
    } catch (e) {
      setError(e.message || 'Veri yüklenemedi.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    await load();
    setRefreshing(false);
  }, [load]);

  if (loading) return <LoadingView text="Yükleniyor..." />;

  const firstName = (user?.name || '').split(' ')[0] || '';
  const onlineCount = devices.filter((d) => d.status === 'online').length;

  return (
    <ScrollView
      style={styles.screen}
      contentContainerStyle={styles.content}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.primary} />}
    >
      <Text style={styles.greeting}>Merhaba, {firstName} 👋</Text>
      <Text style={styles.date}>{formatDate(new Date().toISOString())}</Text>

      {error ? <Text style={styles.error}>{error}</Text> : null}

      <View style={styles.stats}>
        <StatBox icon="🌾" label="Tarla" value={farms.length} />
        <StatBox icon="📡" label="Cihaz" value={devices.length} />
        <StatBox icon="✅" label="Çevrimiçi" value={onlineCount} />
      </View>

      <SectionTitle>Son Cihaz Verileri</SectionTitle>
      {devices.length === 0 ? (
        <EmptyState icon="📡" text="Henüz cihaz eklenmemiş" />
      ) : (
        devices.slice(0, 5).map((d) => (
          <TouchableOpacity key={d._id} onPress={() => navigation.navigate('Devices')}>
            <Card style={styles.deviceRow}>
              <View style={styles.deviceInfo}>
                <Text style={styles.deviceName}>{d.device_name}</Text>
                <Text style={styles.deviceMeta}>
                  Nem: {formatNumber(d.last_soil_moisture, 0)}% · Sıcaklık: {formatNumber(d.last_temperature, 1)}°C
                </Text>
              </View>
              <Badge status={d.status} />
            </Card>
          </TouchableOpacity>
        ))
      )}

      <SectionTitle>Tarlalarım</SectionTitle>
      {farms.length === 0 ? (
        <EmptyState icon="🌾" text="Henüz tarla eklenmemiş" />
      ) : (
        farms.map((f) => (
          <Card key={f._id} style={styles.farmRow}>
            <View>
              <Text style={styles.farmName}>{f.name}</Text>
              <Text style={styles.deviceMeta}>{[f.city, f.district].filter(Boolean).join(', ') || 'Konum yok'}</Text>
            </View>
            <Text style={styles.chevron}>›</Text>
          </Card>
        ))
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: {
    flex: 1,
    backgroundColor: colors.background,
  },
  content: {
    padding: 16,
    paddingBottom: 32,
  },
  greeting: {
    fontSize:  22,
    fontWeight: '800',
    color: colors.text,
  },
  date: {
    fontSize:  13,
    color: colors.textMuted,
    marginTop:  2,
    marginBottom:  12,
  },
  error: {
    color: colors.danger,
    marginBottom:  10,
  },
  stats: {
    flexDirection: 'row',
    marginHorizontal: -4,
  },
  deviceRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  deviceInfo: {
    flex: 1,
    marginRight:  10,
  },
  deviceName: {
    fontSize:  15,
    fontWeight: '700',
    color: colors.text,
  },
  deviceMeta: {
    fontSize:  12,
    color: colors.textMuted,
    marginTop:  2,
  },
  farmRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  farmName: {
    fontSize:  15,
    fontWeight: '700',
    color: colors.text,
  },
  chevron: {
    fontSize:  20,
    color: colors.textMuted,
  },
});