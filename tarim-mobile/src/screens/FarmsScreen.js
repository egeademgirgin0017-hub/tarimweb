import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, TextInput, StyleSheet, ScrollView, TouchableOpacity } from 'react-native';
import { api } from '../services/api';
import { ENDPOINTS } from '../config/api';
import { Card, SectionTitle, EmptyState, LoadingView, AppButton } from '../components/UI';
import { colors, radius } from '../constants/theme';

export default function FarmsScreen() {
  const [farms, setFarms] = useState([]);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState(null);
  const [statsMap, setStatsMap] = useState({});
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState('');
  const [city, setCity] = useState('');
  const [district, setDistrict] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      const res = await api.get(ENDPOINTS.farms);
      setFarms(res.farms || []);
      setError(null);
    } catch (e) {
      setError(e.message || 'Tarlalar yüklenemedi.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const loadStats = async (farmId) => {
    setExpandedId((prev) => (prev === farmId ? null : farmId));
    if (statsMap[farmId] || expandedId === farmId) return;
    try {
      const stats = await api.get(ENDPOINTS.farmStats(farmId));
      setStatsMap((prev) => ({ ...prev, [farmId]: stats }));
    } catch {
      // istatistik yuklenemedi
    }
  };

  const createFarm = async () => {
    if (!name.trim()) {
      setError('Tarla adı zorunludur.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.post(ENDPOINTS.farms, { name: name.trim(), city: city.trim() || null, district: district.trim() || null });
      setName('');
      setCity('');
      setDistrict('');
      setShowForm(false);
      await load();
    } catch (e) {
      setError(e.message || 'Tarla oluşturulamadı.');
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <LoadingView text="Tarlalar yükleniyor..." />;

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
      <Text style={styles.heading}>Tarlalarım</Text>
      {error ? <Text style={styles.error}>{error}</Text> : null}

      <AppButton title={showForm ? 'Vazgeç' : '➕ Tarla Ekle'} onPress={() => setShowForm((v) => !v)} primary={showForm} />

      {showForm ? (
        <Card style={styles.form}>
          <TextInput style={styles.input} placeholder="Tarla adı *" placeholderTextColor={colors.textMuted} value={name} onChangeText={setName} />
          <TextInput style={styles.input} placeholder="Şehir" placeholderTextColor={colors.textMuted} value={city} onChangeText={setCity} />
          <TextInput style={styles.input} placeholder="İlçe" placeholderTextColor={colors.textMuted} value={district} onChangeText={setDistrict} />
          <AppButton title="Kaydet" onPress={createFarm} loading={saving} />
        </Card>
      ) : null}

      <SectionTitle>Tarlalar ({farms.length})</SectionTitle>
      {farms.length === 0 ? (
        <EmptyState icon="🌾" text="Henüz tarla eklenmemiş" />
      ) : (
        farms.map((f) => {
          const stats = statsMap[f._id];
          const expanded = expandedId === f._id;
          return (
            <Card key={f._id}>
              <TouchableOpacity style={styles.row} onPress={() => loadStats(f._id)}>
                <View style={styles.rowInfo}>
                  <Text style={styles.farmName}>{f.name}</Text>
                  <Text style={styles.farmMeta}>{[f.city, f.district].filter(Boolean).join(', ') || 'Konum yok'}</Text>
                </View>
                <Text style={styles.chevron}>{expanded ? '▾' : '▸'}</Text>
              </TouchableOpacity>

              {expanded ? (
                <View style={styles.detail}>
                  {stats ? (
                    <View>
                      <View style={styles.statGrid}>
                        <View style={styles.statCell}><Text style={styles.statValue}>{stats.device_count}</Text><Text style={styles.statLabel}>Cihaz</Text></View>
                        <View style={styles.statCell}><Text style={styles.statValue}>{stats.total_readings}</Text><Text style={styles.statLabel}>Ölçüm</Text></View>
                        <View style={styles.statCell}><Text style={styles.statValue}>{stats.valve_count}</Text><Text style={styles.statLabel}>Vana</Text></View>
                      </View>
                      {stats.devices && stats.devices.length > 0 ? (
                        <View style={styles.chips}>
                          {stats.devices.map((d) => <View key={d.id} style={styles.chip}><Text style={styles.chipText}>{d.name}</Text></View>)}
                        </View>
                      ) : (
                        <Text style={styles.muted}>Bu tarlaya bağlı cihaz yok.</Text>
                      )}
                    </View>
                  ) : (
                    <LoadingView text="İstatistikler yükleniyor..." />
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
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  rowInfo: {
    flex: 1,
  },
  farmName: {
    fontSize:  16,
    fontWeight: '700',
    color: colors.text,
  },
  farmMeta: {
    fontSize:  12,
    color: colors.textMuted,
    marginTop:  2,
  },
  chevron: {
    fontSize:  18,
    color: colors.textMuted,
  },
  detail: {
    marginTop:  12,
    borderTopWidth:  1,
    borderTopColor: colors.border,
    paddingTop:  12,
  },
  statGrid: {
    flexDirection: 'row',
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
  chips: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    marginTop:  10,
  },
  chip: {
    backgroundColor: colors.primaryLight,
    borderRadius: radius.full,
    paddingHorizontal:  10,
    paddingVertical:  6,
    marginRight:  6,
    marginBottom:  6,
  },
  chipText: {
    color: colors.primaryDark,
    fontSize:  12,
    fontWeight: '600',
  },
  muted: {
    color: colors.textMuted,
    fontSize:  12,
    marginTop:  8,
  },
});