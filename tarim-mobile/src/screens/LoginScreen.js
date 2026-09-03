import React, { useState } from 'react';
import { View, Text, TextInput, StyleSheet, ScrollView, KeyboardAvoidingView, Platform, Alert } from 'react-native';
import { useAuth } from '../context/AuthContext';
import { AppButton } from '../components/UI';
import { colors, radius } from '../constants/theme';

export default function LoginScreen({ navigation }) {
  const { login } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleLogin = async () => {
    if (!email.trim() || !password) {
      setError('E-posta ve şifre girin.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      await login(email.trim(), password);
      // token olustugunda App otomatik olarak ana ekrana gecer
    } catch (e) {
      setError(e.message || 'Giriş başarısız.');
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
        <View style={styles.brand}>
          <Text style={styles.logo}>🌱</Text>
          <Text style={styles.title}>TOPRAK</Text>
          <Text style={styles.subtitle}>Akıllı Tarım İzleme Platformu</Text>
        </View>

        <View style={styles.form}>
          {error ? <Text style={styles.error}>{error}</Text> : null}
          <TextInput
            style={styles.input}
            placeholder="E-posta"
            placeholderTextColor={colors.textMuted}
            value={email}
            onChangeText={setEmail}
            autoCapitalize="none"
            keyboardType="email-address"
            autoCorrect={false}
          />
          <TextInput
            style={styles.input}
            placeholder="Şifre"
            placeholderTextColor={colors.textMuted}
            value={password}
            onChangeText={setPassword}
            secureTextEntry
          />
          <AppButton title="Giriş Yap" onPress={handleLogin} loading={loading} />
          <AppButton
            title="Hesabın yok mu? Kayıt Ol"
            onPress={() => navigation.navigate('Register')}
            primary={false}
          />
        </View>

        <Text style={styles.hint}>Telefon ve bilgisayar aynı WiFi ağında olmalıdır.</Text>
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
  brand: {
    alignItems: 'center',
    marginBottom: 32,
  },
  logo: {
    fontSize: 64,
  },
  title: {
    fontSize: 32,
    fontWeight: '800',
    color: '#fff',
    marginTop: 8,
  },
  subtitle: {
    fontSize:  14,
    color: 'rgba(255,255,255,0.85)',
    marginTop:  6,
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
    borderWidth: 1,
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
  hint: {
    color: 'rgba(255,255,255,0.7)',
    textAlign: 'center',
    fontSize:  12,
    marginTop:  20,
  },
});