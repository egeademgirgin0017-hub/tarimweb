import React from 'react';
import { View, Text, Pressable, ActivityIndicator, StyleSheet } from 'react-native';
import { colors, radius, shadows } from '../constants/theme';

export function Card({ style, children }) {
  return <View style={[styles.card, style]}>{children}</View>;
}

const STATUS_COLORS = {
  online: colors.success,
  offline: colors.danger,
  'açık': colors.success,
  acik: colors.success,
  'kapalı': colors.textMuted,
  kapali: colors.textMuted,
  bekliyor: colors.warning,
};

export function Badge({ status }) {
  const key = String(status || '').toLowerCase();
  const color = STATUS_COLORS[key] || colors.textMuted;
  return (
    <View style={[styles.badge, { backgroundColor: color + '22' }]}>
      <View style={[styles.dot, { backgroundColor: color }]} />
      <Text style={[styles.badgeText, { color }]}>{status || 'Bilinmiyor'}</Text>
    </View>
  );
}

export function StatBox({ label, value, icon }) {
  return (
    <View style={styles.statBox}>
      <Text style={styles.statIcon}>{icon || '📊'}</Text>
      <Text style={styles.statValue}>{value}</Text>
      <Text style={styles.statLabel}>{label}</Text>
    </View>
  );
}

export function SectionTitle({ children }) {
  return <Text style={styles.sectionTitle}>{children}</Text>;
}

export function EmptyState({ icon, text }) {
  return (
    <View style={styles.empty}>
      <Text style={styles.emptyIcon}>{icon || '🌱'}</Text>
      <Text style={styles.emptyText}>{text || 'Veri yok'}</Text>
    </View>
  );
}

export function LoadingView({ text }) {
  return (
    <View style={styles.loading}>
      <ActivityIndicator size="large" color={colors.primary} />
      {text ? <Text style={styles.loadingText}>{text}</Text> : null}
    </View>
  );
}

export function AppButton({ title, onPress, loading, primary, danger, disabled, style }) {
  const bg = danger ? colors.danger : (primary === false ? colors.card : colors.primary);
  const fg = danger ? '#fff' : (primary === false ? colors.text : '#fff');
  const border = primary === false ? colors.border : null;
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled || loading}
      style={({ pressed }) => [
        styles.button,
        { backgroundColor: bg, borderColor: border, borderWidth: border ? 1 : 0 },
        pressed ? styles.buttonPressed : null,
        style,
      ]}
    >
      {loading ? <ActivityIndicator color={fg} /> : <Text style={[styles.buttonText, { color: fg }]}>{title}</Text>}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.card,
    borderRadius: radius.md,
    padding: 16,
    marginVertical:  6,
    ...shadows.card,
  },
  badge: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    paddingHorizontal:  10,
    paddingVertical:  4,
    borderRadius: radius.full,
  },
  dot: {
    width: 6,
    height:  6,
    borderRadius:  3,
    marginRight:  6,
  },
  badgeText: {
    fontSize: 12,
    fontWeight: '600',
  },
  statBox: {
    backgroundColor: colors.card,
    borderRadius: radius.md,
    padding: 12,
    alignItems: 'center',
    flex: 1,
    marginHorizontal:  4,
    ...shadows.card,
  },
  statIcon: {
    fontSize: 18,
    marginBottom:  4,
  },
  statValue: {
    fontSize: 18,
    fontWeight: '700',
    color: colors.primary,
  },
  statLabel: {
    fontSize:  11,
    color: colors.textMuted,
    marginTop:  2,
  },
  sectionTitle: {
    fontSize:  16,
    fontWeight: '700',
    color: colors.text,
    marginTop:  16,
    marginBottom:  8,
  },
  empty: {
    alignItems: 'center',
    paddingVertical:  32,
  },
  emptyIcon: {
    fontSize:  36,
  },
  emptyText: {
    color: colors.textMuted,
    marginTop:  8,
    fontSize:  14,
  },
  loading: {
    alignItems: 'center',
    paddingVertical:  40,
  },
  loadingText: {
    color: colors.textMuted,
    marginTop:  8,
  },
  button: {
    paddingVertical:  12,
    paddingHorizontal:  20,
    borderRadius: radius.md,
    alignItems: 'center',
    justifyContent: 'center',
    marginVertical:  4,
  },
  buttonPressed: {
    opacity:  0.85,
  },
  buttonText: {
    fontSize:  15,
    fontWeight: '700',
  },
});