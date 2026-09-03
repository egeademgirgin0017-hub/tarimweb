import React, { useState } from 'react';
import { View, Text, TextInput, StyleSheet, ScrollView, KeyboardAvoidingView, Platform } from 'react-native';
import { useAuth } from '../context/AuthContext';
import { AppButton } from '../components/UI';
import { colors, radius } from '../constants/theme';

export default function RegisterScreen({ navigation }) {
  const { register } = useAuth();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [city, setCity] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleRegister = async () => {
    if (!name.trim() || !email.trim() || password.length < 8) {
      setError('Ad, geçerli e-posta ve en az 8 karakterli şifre girin.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      await register({ name: name.trim(), email: email.trim().toLowerCase(), password, city: city.trim() || null });
      navigation.goBack();
    } catch (e) {
      setError(e.message || 'Kayıt başarısız.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
        <View style={styles.header}>
          <Text style={styles.title}>Kayıt Ol</Text>
          <Text style={styles.subtitle}>TOPRAK hesabı oluştur</Text>
        </View>

        <View style={styles.form}>
          {error ? <Text style={styles.error}>{error}</Text> : null}
          <TextInput style={styles.input} placeholder="Ad Soyad" placeholderTextColor={colors.textMuted} value={name} onChangeText={setName} />
          <TextInput style={styles.input} placeholder="E-posta" placeholderTextColor={colors.textMuted} value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" autoCorrect={false} />
          <TextInput style={styles.input} placeholder="Şifre (en az 8 karakter)" placeholderTextColor={colors.textMuted} value={password} onChangeText={setPassword} secureTextEntry />
          <TextInput style={styles.input} placeholder="Şehir (opsiyonel)" placeholderTextColor={colors.textMuted} value={city} onChangeText={setCity} />
          <AppButton title="Kayıt Ol" onPress={handleRegister} loading={loading} />
          <AppButton title="← Girişe Dön" onPress={() => navigation.goBack()} primary={false} />
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: {
    flex: 1,
    backgroundColor: colors.primaryDark,
  },
  container: {
    flexGrow: 1,
    justifyContent: 'center',
    padding: 24,
    backgroundColor: colors.primaryDark,
  },
  header: {
    alignItems: 'center',
    marginBottom: 24,
  },
  title: {
    fontSize:  26,
    fontWeight: '800',
    color: '#fff',
  },
  subtitle: {
    fontSize:  14,
    color: 'rgba(255,255,255,0.85)',
    marginTop:  4,
  },
  form: {
    backgroundColor: colors.card,
    borderRadius: radius.lg,
    padding: 20,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 3 },
    shadowOpacity: 0.15,
    shadowRadius: 10,
    elevation: 5,
  },
  input: {
    borderWidth:  1,
    borderColor: colors.border,
    borderRadius: radius.md,
    paddingHorizontal:  14,
    paddingVertical:  12,
    fontSize:  15,
    marginBottom:  12,
    color: colors.text,
    backgroundColor: '#fff',
  },
  error: {
    color: colors.danger,
    fontSize:  13,
    marginBottom:  10,
    textAlign: 'center',
  },
});