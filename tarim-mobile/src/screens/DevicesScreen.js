import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, TextInput, StyleSheet, ScrollView, TouchableOpacity, Alert } from 'react-native';
import { api } from '../services/api';
import { ENDPOINTS } from '../config/api';
import { Card, Badge, SectionTitle, EmptyState, LoadingView, AppButton } from '../components/UI';
import { colors, radius } from '../constants/theme';
import { formatDateTime, formatNumber } from '../utils/format';

export default function DevicesScreen() {
  const [devices, setDevices] = useState([]);
  const [farms, setFarms] = useState([]);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState(null);
  const [detailMap, setDetailMap] = useState({});
  const [showForm, setShowForm] = useState(false);
  const [deviceName, setDeviceName] = useState('');
  const [location, setLocation] = useState('');
  const [farmId, setFarmId] = useState(null);
  const [registering, setRegistering] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      const [devRes, farmRes] = await Promise.all([
        api.get(ENDPOINTS.devices),
        api.get(ENDPOINTS.farms),
      ]);
      setDevices(devRes.devices || []);
      setFarms(farmRes.farms || []);
      setError(null);
    } catch (e) {
      setError(e.message || 'Cihazlar yüklenemedi.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const loadDetail = async (deviceId) => {
    setExpandedId((prev) => (prev === deviceId ? null : deviceId));
    if (detailMap[deviceId] || expandedId === deviceId) return;
    try {
      const [readings, stats] = await Promise.all([
        api.get(ENDPOINTS.sensorData(deviceId, 25)),
        api.get(ENDPOINTS.deviceStats(deviceId)),
      ]);
      setDetailMap((prev) => ({ ...prev, [deviceId]: { readings: readings.readings || [], stats } }));
    } catch {
      // detay yuklenemedi
    }
  };

  const runSimulation = async (deviceId) => {
    try {
      await api.post(ENDPOINTS.simulate, { device_id: deviceId, count: 12 });
      Alert.alert('Başarılı', 'Sahte ölçümler kaydedildi.');
      const [readings, stats] = await Promise.all([
        api.get(ENDPOINTS.sensorData(deviceId, 25)),
        api.get(ENDPOINTS.deviceStats(deviceId)),
      ]);
      setDetailMap((prev) => ({ ...prev, [deviceId]: { readings: readings.readings || [], stats } }));
      await load();
    } catch (e) {
      Alert.alert('Hata', e.message || 'Simülasyon başarısız.');
    }
  };

  const registerDevice = async () => {
    if (!deviceName.trim()) {
      setError('Cihaz adı zorunludur.');
      return;
    }
    setRegistering(true);
    setError(null);
    try {
      await api.post(ENDPOINTS.devices, { device_name: deviceName.trim(), location: location.trim() || null, farm_id: farmId || null });
      setDeviceName('');
      setLocation('');
      setFarmId(null);
      setShowForm(false);
      await load();
    } catch (e) {
      setError(e.message || 'Cihaz kaydedilemedi.');
    } finally {
      setRegistering(false);
    }
  };

  if (loading) return <LoadingView text="Cihazlar yükleniyor..." />;

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
      <Text style={styles.heading}>Cihazlar</Text>
      {error ? <Text style={styles.error}>{error}</Text> : null}

      <AppButton title={showForm ? 'Vazgeç' : '➕ Cihaz Ekle'} onPress={() => setShowForm((v) => !v)} primary={showForm} />

      {showForm ? (
        <Card style={styles.form}>
          <TextInput style={styles.input} placeholder="Cihaz adı *" placeholderTextColor={colors.textMuted} value={deviceName} onChangeText={setDeviceName} />
          <TextInput style={styles.input} placeholder="Konum (opsiyonel)" placeholderTextColor={colors.textMuted} value={location} onChangeText={setLocation} />
          <Text style={styles.label}>Tarla (opsiyonel)</Text>
          <View style={styles.chips}>
            {farms.map((f) => (
              <TouchableOpacity
                key={f._id}
                style={[styles.chip, farmId === f._id ? styles.chipActive : null]}
                onPress={() => setFarmId(farmId === f._id ? null : f._id)}
              >
                <Text style={[styles.chipText, farmId === f._id ? styles.chipTextActive : null]}>{f.name}</Text>
              </TouchableOpacity>
            ))}
          </View>
          <AppButton title="Kaydet" onPress={registerDevice} loading={registering} />
        </Card>
      ) : null}

      <SectionTitle>Cihazlar ({devices.length})</SectionTitle>
      {devices.length === 0 ? (
        <EmptyState icon="📡" text="Henüz cihaz eklenmemiş" />
      ) : (
        devices.map((d) => {
          const expanded = expandedId === d._id;
          const detail = detailMap[d._id];
          const stats = detail ? detail.stats : null;
          const readings = detail ? detail.readings : [];
          return (
            <Card key={d._id}>
              <TouchableOpacity style={styles.row} onPress={() => loadDetail(d._id)}>
                <View style={styles.rowInfo}>
                  <Text style={styles.deviceName}>{d.device_name}</Text>
                  <Text style={styles.deviceMeta}>
                    {d.farm_name ? d.farm_name + ' · ' : ''}{d.location || ''}
                    {d.last_seen ? ' · Son: ' + formatDateTime(d.last_seen) : ''}
                  </Text>
                </View>
                <Badge status={d.status} />
              </TouchableOpacity>

              {expanded ? (
                <View style={styles.detail}>
                  {stats ? (
                    <View>
                      <View style={styles.statGrid}>
                        <View style={styles.statCell}><Text style={styles.statValue}>{formatNumber(stats.soil_moisture ? stats.soil_moisture.latest : null, 0)}%</Text><Text style={styles.statLabel}>Son Nem</Text></View>
                        <View style={styles.statCell}><Text style={styles.statValue}>{formatNumber(stats.temperature ? stats.temperature.latest : null, 1)}°C</Text><Text style={styles.statLabel}>Son Sıcaklık</Text></View>
                        <View style={styles.statCell}><Text style={styles.statValue}>{stats.total_readings || 0}</Text><Text style={styles.statLabel}>Ölçüm</Text></View>
                      </View>
                      <AppButton title="▶ Simülasyon Çalıştır" onPress={() => runSimulation(d._id)} />
                      {readings.length >  0 ? (
                        <View style={styles.readings}>
                          <Text style={styles.readingHeader}>Son Ölçümler</Text>
                          {readings.slice(0, 10).map((r) => (
                            <View key={r._id} style={styles.readingRow}>
                              <Text style={styles.readingTime}>{formatDateTime(r.timestamp)}</Text>
                              <Text style={styles.readingVal}>💧 {formatNumber(r.soil_moisture, 0)}%</Text>
                              <Text style={styles.readingVal}>🌡 {formatNumber(r.temperature, 1)}°C</Text>
                              <Text style={styles.readingVal}>💨 {formatNumber(r.humidity, 0)}%</Text>
                            </View>
                          ))}
                        </View>
                      ) : null}
                    </View>
                  ) : (
                    <LoadingView text="Detay yükleniyor..." />
                  )}
                </View>
              ) : null}
            </Card>
          );
        })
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
    paddingBottom:  32,
  },
  heading: {
    fontSize:  22,
    fontWeight: '800',
    color: colors.text,
    marginBottom:  8,
  },
  error: {
    color: colors.danger,
    marginBottom:  10,
  },
  form: {
    marginTop:  8,
  },
  input: {
    borderWidth:  1,
    borderColor: colors.border,
    borderRadius: radius.md,
    paddingHorizontal:  14,
    paddingVertical:  12,
    fontSize:  15,
    marginBottom:  10,
    color: colors.text,
    backgroundColor: '#fff',
  },
  label: {
    fontSize:  13,
    color: colors.textMuted,
    marginBottom:  4,
  },
  chips: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    marginBottom:  10,
  },
  chip: {
    backgroundColor: colors.primaryLight,
    borderRadius: radius.full,
    paddingHorizontal:  10,
    paddingVertical:  6,
    marginRight:  6,
    marginBottom:  6,
  },
  chipActive: {
    backgroundColor: colors.primary,
  },
  chipText: {
    color: colors.primaryDark,
    fontSize:  12,
    fontWeight: '600',
  },
  chipTextActive: {
    color: '#fff',
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  rowInfo: {
    flex: 1,
    marginRight:  10,
  },
  deviceName: {
    fontSize:  16,
    fontWeight: '700',
    color: colors.text,
  },
  deviceMeta: {
    fontSize:  12,
    color: colors.textMuted,
    marginTop:  2,
  },
  detail: {
    marginTop:  12,
    borderTopWidth:  1,
    borderTopColor: colors.border,
    paddingTop:  12,
  },
  statGrid: {
    flexDirection: 'row',
    marginBottom:  8,
  },
  statCell: {
    flex: 1,
    alignItems: 'center',
    backgroundColor: colors.primaryLight,
    borderRadius: 8,
    paddingVertical:  10,
    marginHorizontal:  4,
  },
  statValue: {
    fontSize:  16,
    fontWeight: '700',
    color: colors.primary,
  },
  statLabel: {
    fontSize:  11,
    color: colors.textMuted,
    marginTop:  2,
  },
  readings: {
    marginTop:  8,
  },
  readingHeader: {
    fontSize:  13,
    fontWeight: '700',
    color: colors.text,
    marginBottom:  4,
  },
  readingRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical:  5,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.border,
  },
  readingTime: {
    flex:  2,
    fontSize:  11,
    color: colors.textMuted,
  },
  readingVal: {
    flex:  1,
    fontSize:  11,
    color: colors.text,
    textAlign: 'right',
  },
});