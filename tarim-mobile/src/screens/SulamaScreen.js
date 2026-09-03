import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, TextInput, StyleSheet, ScrollView, TouchableOpacity } from 'react-native';
import { api } from '../services/api';
import { ENDPOINTS } from '../config/api';
import { Card, Badge, SectionTitle, EmptyState, LoadingView, AppButton } from '../components/UI';
import { colors, radius } from '../constants/theme';

export default function SulamaScreen() {
  const [valves, setValves] = useState([]);
  const [rules, setRules] = useState([]);
  const [farms, setFarms] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState('');
  const [farmId, setFarmId] = useState(null);
  const [saving, setSaving] = useState(false);
  const [ruleValve, setRuleValve] = useState(null);
  const [ruleThreshold, setRuleThreshold] = useState('');
  const [ruleSaving, setRuleSaving] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      const [valveRes, ruleRes, farmRes] = await Promise.all([
        api.get(ENDPOINTS.irrigation),
        api.get(ENDPOINTS.irrigationRules),
        api.get(ENDPOINTS.farms),
      ]);
      setValves(valveRes.valves || []);
      setRules(ruleRes.rules || []);
      setFarms(farmRes.farms || []);
      setError(null);
    } catch (e) {
      setError(e.message || 'Sulama verileri yüklenemedi.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const toggleValve = async (v) => {
    const next = v.status === 'açık' ? 'kapalı' : 'açık';
    try {
      await api.patch(ENDPOINTS.irrigation + '/' + v._id, { status: next });
      await load();
    } catch (e) {
      setError(e.message || 'Vana durumu güncellenemedi.');
    }
  };

  const createValve = async () => {
    if (!name.trim()) {
      setError('Vana adı zorunludur.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.post(ENDPOINTS.irrigation, { name: name.trim(), farm_id: farmId || null, status: 'kapalı' });
      setName('');
      setFarmId(null);
      setShowForm(false);
      await load();
    } catch (e) {
      setError(e.message || 'Vana oluşturulamadı.');
    } finally {
      setSaving(false);
    }
  };

  const createRule = async () => {
    if (!ruleValve || !ruleThreshold) {
      setError('Vana ve nem eşiği girin.');
      return;
    }
    setRuleSaving(true);
    setError(null);
    try {
      await api.post(ENDPOINTS.irrigationRules, {
        valve_id: ruleValve,
        soil_below: Number(ruleThreshold),
        enabled: true,
      });
      setRuleValve(null);
      setRuleThreshold('');
      await load();
    } catch (e) {
      setError(e.message || 'Kural oluşturulamadı.');
    } finally {
      setRuleSaving(false);
    }
  };

  const toggleRule = async (r) => {
    try {
      await api.patch(ENDPOINTS.irrigationRules + '/' + r._id, { enabled: !r.enabled });
      await load();
    } catch (e) {
      setError(e.message || 'Kural güncellenemedi.');
    }
  };

  if (loading) return <LoadingView text="Sulama verileri yükleniyor..." />;

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
      <Text style={styles.heading}>Sulama Yönetimi</Text>
      {error ? <Text style={styles.error}>{error}</Text> : null}

      <SectionTitle>Sulama Vanaları ({valves.length})</SectionTitle>
      <AppButton title={showForm ? 'Vazgeç' : '➕ Vana Ekle'} onPress={() => setShowForm((v) => !v)} primary={showForm} />

      {showForm ? (
        <Card style={styles.form}>
          <TextInput style={styles.input} placeholder="Vana adı *" placeholderTextColor={colors.textMuted} value={name} onChangeText={setName} />
          <Text style={styles.label}>Bağlı tarla (opsiyonel)</Text>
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
          <AppButton title="Kaydet" onPress={createValve} loading={saving} />
        </Card>
      ) : null}

      {valves.length === 0 ? (
        <EmptyState icon="💧" text="Henüz vana eklenmemiş" />
      ) : (
        valves.map((v) => (
          <Card key={v._id}>
            <View style={styles.row}>
              <View style={styles.rowInfo}>
                <Text style={styles.valveName}>{v.name}</Text>
                <Text style={styles.valveMeta}>
                  {v.farm_name ? v.farm_name : 'Tarla yok'}
                  {v.schedule ? ' · ' + v.schedule : ''}
                </Text>
              </View>
              <Badge status={v.status} />
            </View>
            <View style={styles.rowActions}>
              <AppButton
                title={v.status === 'açık' ? 'Kapat' : 'Aç'}
                onPress={() => toggleValve(v)}
                style={styles.smallButton}
              />
            </View>
          </Card>
        ))
      )}

      <SectionTitle>Otomatik Sulama Kuralları ({rules.length})</SectionTitle>
      <Card style={styles.form}>
        <Text style={styles.label}>Vana seç (toprak nemi düşünce açılacak)</Text>
        <View style={styles.chips}>
          {valves.map((v) => (
            <TouchableOpacity
              key={v._id}
              style={[styles.chip, ruleValve === v._id ? styles.chipActive : null]}
              onPress={() => setRuleValve(ruleValve === v._id ? null : v._id)}
            >
              <Text style={[styles.chipText, ruleValve === v._id ? styles.chipTextActive : null]}>{v.name}</Text>
            </TouchableOpacity>
          ))}
        </View>
        <TextInput
          style={styles.input}
          placeholder="Nem eşiği (%)"
          placeholderTextColor={colors.textMuted}
          value={ruleThreshold}
          onChangeText={setRuleThreshold}
          keyboardType="numeric"
        />
        <AppButton title="Kural Ekle" onPress={createRule} loading={ruleSaving} />
      </Card>

      {rules.length === 0 ? (
        <EmptyState icon="⚙️" text="Henüz kural eklenmemiş" />
      ) : (
        rules.map((r) => (
          <Card key={r._id} style={styles.ruleCard}>
            <View style={styles.row}>
              <View style={styles.rowInfo}>
                <Text style={styles.ruleText}>Nem &lt; %{r.soil_below} → {r.valve_name}</Text>
                <Badge status={r.enabled ? 'Aktif' : 'Kapalı'} />
              </View>
              <AppButton
                title={r.enabled ? 'Kapat' : 'Aç'}
                onPress={() => toggleRule(r)}
                style={styles.smallButton}
              />
            </View>
          </Card>
        ))
      )}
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
    marginVertical:  8,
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
    flex:  1,
    marginRight:  10,
  },
  rowActions: {
    marginTop:  8,
  },
  valveName: {
    fontSize:  16,
    fontWeight: '700',
    color: colors.text,
  },
  valveMeta: {
    fontSize:  12,
    color: colors.textMuted,
    marginTop:  2,
  },
  ruleCard: {
    marginVertical:  6,
  },
  ruleText: {
    fontSize:  14,
    fontWeight: '600',
    color: colors.text,
    marginBottom:  4,
  },
  smallButton: {
    paddingVertical:  6,
    paddingHorizontal:  14,
    alignSelf: 'flex-start',
  },
});