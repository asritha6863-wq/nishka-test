import React from 'react';
import { View, Text, StyleSheet } from 'react-native';

export const passwordChecks = (password: string) => ({
  length: password.length >= 8,
  uppercase: /[A-Z]/.test(password),
  lowercase: /[a-z]/.test(password),
  number: /\d/.test(password),
  special: /[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]/.test(password),
});

export const passwordMeetsPolicy = (password: string) => Object.values(passwordChecks(password)).every(Boolean);

export const PasswordStrengthIndicator = ({ password }: { password: string }) => {
  const checks = passwordChecks(password);
  const passedCount = Object.values(checks).filter(Boolean).length;
  const strength = passedCount <= 2 ? 'weak' : passedCount <= 4 ? 'medium' : 'strong';
  const strengthColor = strength === 'weak' ? '#dc2626' : strength === 'medium' ? '#f59e0b' : '#10b981';

  return (
    <View style={styles.container} testID="password-strength">
      <View style={styles.barContainer}>
        <View style={[styles.bar, { backgroundColor: passedCount >= 1 ? strengthColor : '#e5e7eb' }]} />
        <View style={[styles.bar, { backgroundColor: passedCount >= 3 ? strengthColor : '#e5e7eb' }]} />
        <View style={[styles.bar, { backgroundColor: passedCount >= 5 ? strengthColor : '#e5e7eb' }]} />
      </View>
      <Text style={[styles.label, { color: strengthColor }]}>{strength.charAt(0).toUpperCase() + strength.slice(1)}</Text>
      <View style={styles.checkList}>
        <Text style={[styles.check, checks.length && styles.checkPassed]}>{checks.length ? '✓' : '○'} At least 8 characters</Text>
        <Text style={[styles.check, checks.uppercase && styles.checkPassed]}>{checks.uppercase ? '✓' : '○'} One uppercase letter</Text>
        <Text style={[styles.check, checks.lowercase && styles.checkPassed]}>{checks.lowercase ? '✓' : '○'} One lowercase letter</Text>
        <Text style={[styles.check, checks.number && styles.checkPassed]}>{checks.number ? '✓' : '○'} One number</Text>
        <Text style={[styles.check, checks.special && styles.checkPassed]}>{checks.special ? '✓' : '○'} One special character (!@#$%^&*)</Text>
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  container: { marginTop: 8 },
  barContainer: { flexDirection: 'row', gap: 4, marginBottom: 4 },
  bar: { flex: 1, height: 4, borderRadius: 2 },
  label: { fontSize: 12, fontWeight: '600', marginBottom: 8 },
  checkList: { gap: 2 },
  check: { fontSize: 11, color: '#9ca3af' },
  checkPassed: { color: '#10b981' },
});
