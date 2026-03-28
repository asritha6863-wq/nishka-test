import React, { useState, useMemo } from 'react';
import { View, Text, TextInput, TouchableOpacity, Alert, StyleSheet, SafeAreaView, ScrollView } from 'react-native';
import { router } from 'expo-router';
import { Colors } from '../constants/Colors';
import { BackButton } from '../components/BackButton';
import { useAuthStore } from '../store/authStore';
import { api } from '../services/api';

export default function ChangePassword() {
  const user = useAuthStore((state) => state.user);
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const passwordChecks = useMemo(() => {
    return [
      { label: 'At least 8 characters', met: newPassword.length >= 8 },
      { label: 'One uppercase letter (A-Z)', met: /[A-Z]/.test(newPassword) },
      { label: 'One lowercase letter (a-z)', met: /[a-z]/.test(newPassword) },
      { label: 'One number (0-9)', met: /\d/.test(newPassword) },
      { label: 'One special character (!@#$%^&*)', met: /[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]/.test(newPassword) },
    ];
  }, [newPassword]);

  const allChecksMet = passwordChecks.every(c => c.met);
  const passwordsMatch = newPassword.length > 0 && confirmPassword.length > 0 && newPassword === confirmPassword;

  const handleChangePassword = async () => {
    if (!currentPassword) {
      Alert.alert('Required', 'Please enter your current password');
      return;
    }
    if (!allChecksMet) {
      Alert.alert('Weak Password', 'Please meet all password requirements');
      return;
    }
    if (!passwordsMatch) {
      Alert.alert('Mismatch', 'New passwords do not match');
      return;
    }

    setSubmitting(true);
    try {
      await api.post('/password/change', {
        employee_id: user?.employee_id,
        current_password: currentPassword,
        new_password: newPassword,
      });
      Alert.alert('Success', 'Password changed successfully', [
        { text: 'OK', onPress: () => router.back() }
      ]);
    } catch (error: any) {
      const detail = error?.response?.data?.detail;
      const msg = typeof detail === 'string' ? detail : detail?.message || 'Failed to change password';
      Alert.alert('Error', msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView style={styles.scroll}>
        <View style={styles.header}>
          <BackButton />
          <Text style={styles.title}>Change Password</Text>
          <Text style={styles.subtitle}>Keep your account secure</Text>
        </View>

        <View style={styles.card}>
          <Text style={styles.label}>Current Password</Text>
          <TextInput
            style={styles.input}
            value={currentPassword}
            onChangeText={setCurrentPassword}
            placeholder="Type your current password"
            placeholderTextColor={Colors.textDisabled}
            secureTextEntry
            data-testid="current-password-input"
          />
          {currentPassword.length === 0 && (
            <Text style={styles.hintText}>Enter the password you use to log in</Text>
          )}

          <Text style={[styles.label, { marginTop: 20 }]}>New Password</Text>
          <TextInput
            style={styles.input}
            value={newPassword}
            onChangeText={setNewPassword}
            placeholder="Create a new password"
            placeholderTextColor={Colors.textDisabled}
            secureTextEntry
            data-testid="new-password-input"
          />

          {newPassword.length > 0 && (
            <View style={styles.checkList} data-testid="password-requirements">
              {passwordChecks.map((check, idx) => (
                <View key={idx} style={styles.checkRow}>
                  <Text style={[styles.checkIcon, check.met ? styles.checkMet : styles.checkUnmet]}>
                    {check.met ? '\u2713' : '\u2715'}
                  </Text>
                  <Text style={[styles.checkLabel, check.met && styles.checkLabelMet]}>{check.label}</Text>
                </View>
              ))}
            </View>
          )}

          <Text style={[styles.label, { marginTop: 20 }]}>Confirm New Password</Text>
          <TextInput
            style={styles.input}
            value={confirmPassword}
            onChangeText={setConfirmPassword}
            placeholder="Re-enter new password"
            placeholderTextColor={Colors.textDisabled}
            secureTextEntry
            data-testid="confirm-password-input"
          />
          {confirmPassword.length > 0 && (
            <Text style={[styles.matchText, passwordsMatch ? styles.matchGood : styles.matchBad]}>
              {passwordsMatch ? '\u2713 Passwords match' : '\u2715 Passwords do not match'}
            </Text>
          )}

          <TouchableOpacity
            style={[styles.submitBtn, (!allChecksMet || !passwordsMatch || submitting) && { opacity: 0.5 }]}
            onPress={handleChangePassword}
            disabled={!allChecksMet || !passwordsMatch || submitting}
            data-testid="update-password-btn"
          >
            <Text style={styles.submitBtnText}>{submitting ? 'Updating...' : 'Update Password'}</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  scroll: { flex: 1 },
  header: { padding: 20, paddingTop: 12 },
  title: { fontSize: 24, fontWeight: 'bold', color: Colors.textPrimary, marginBottom: 4 },
  subtitle: { fontSize: 14, color: Colors.textSecondary },
  card: { backgroundColor: Colors.cardBackground, margin: 16, padding: 20, borderRadius: 16, borderWidth: 1, borderColor: Colors.border },
  label: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary, marginBottom: 8, marginTop: 16 },
  input: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 14, fontSize: 16, color: Colors.textPrimary },
  hintText: { fontSize: 12, color: Colors.textSecondary, marginTop: 6, fontStyle: 'italic' },
  checkList: { marginTop: 10, gap: 6 },
  checkRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  checkIcon: { fontSize: 14, fontWeight: '700', width: 18, textAlign: 'center' },
  checkMet: { color: '#2E7D32' },
  checkUnmet: { color: '#C04365' },
  checkLabel: { fontSize: 13, color: Colors.textSecondary },
  checkLabelMet: { color: '#2E7D32' },
  matchText: { fontSize: 13, marginTop: 6, fontWeight: '500' },
  matchGood: { color: '#2E7D32' },
  matchBad: { color: '#C04365' },
  submitBtn: { backgroundColor: Colors.primary, padding: 16, borderRadius: 12, alignItems: 'center', marginTop: 24 },
  submitBtnText: { color: '#fff', fontSize: 16, fontWeight: '700' },
});
