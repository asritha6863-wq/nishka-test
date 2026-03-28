import React, { useState, useEffect } from 'react';
import { View, Text, TextInput, ScrollView, TouchableOpacity, StyleSheet, SafeAreaView, Alert } from 'react-native';
import { router } from 'expo-router';
import { Colors } from '../constants/Colors';
import { BackButton } from '../components/BackButton';
import { useAuthStore } from '../store/authStore';
import { api } from '../services/api';

const EDITABLE_FIELDS = [
  { key: 'name', label: 'Full Name', placeholder: 'Your full name' },
  { key: 'email', label: 'Email', placeholder: 'your.email@example.com', keyboard: 'email-address' },
  { key: 'phone', label: 'Phone Number', placeholder: '+971 XX XXX XXXX', keyboard: 'phone-pad' },
  { key: 'address', label: 'Address', placeholder: 'Your current address', multiline: true },
  { key: 'nationality', label: 'Nationality', placeholder: 'e.g. Indian, Filipino' },
  { key: 'date_of_birth', label: 'Date of Birth', placeholder: 'DD/MM/YYYY' },
  { key: 'emergency_contact', label: 'Emergency Contact Name', placeholder: 'Emergency contact person' },
  { key: 'emergency_phone', label: 'Emergency Phone', placeholder: '+971 XX XXX XXXX', keyboard: 'phone-pad' },
];

export default function EditProfile() {
  const user = useAuthStore((s) => s.user);
  const [fields, setFields] = useState<Record<string, string>>({});
  const [original, setOriginal] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [pendingRequest, setPendingRequest] = useState<any>(null);
  const [successMsg, setSuccessMsg] = useState('');

  useEffect(() => {
    const init: Record<string, string> = {};
    EDITABLE_FIELDS.forEach(f => { init[f.key] = (user as any)?.[f.key] || ''; });
    setFields(init);
    setOriginal(init);
    checkPending();
  }, [user]);

  const checkPending = async () => {
    try {
      const res = await api.get(`/profile-update-requests?employee_id=${user?.employee_id}&status=pending`);
      if (res.data && res.data.length > 0) {
        setPendingRequest(res.data[0]);
      }
    } catch (e) {}
  };

  const changedFields = () => {
    const changes: Record<string, string> = {};
    EDITABLE_FIELDS.forEach(f => {
      if (fields[f.key] !== original[f.key] && fields[f.key].trim()) {
        changes[f.key] = fields[f.key].trim();
      }
    });
    return changes;
  };

  const handleSubmit = async () => {
    const changes = changedFields();
    if (Object.keys(changes).length === 0) {
      Alert.alert('No Changes', 'Please modify at least one field to submit.');
      return;
    }
    setSubmitting(true);
    try {
      await api.post('/profile-update-requests', {
        employee_id: user?.employee_id,
        employee_name: user?.name || '',
        changes,
      });
      setSuccessMsg('Your update request has been submitted for review by HR.');
    } catch (err: any) {
      const msg = err?.response?.data?.detail || 'Failed to submit request';
      Alert.alert('Error', typeof msg === 'string' ? msg : 'Submission failed');
    } finally {
      setSubmitting(false);
    }
  };

  if (successMsg) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.centerWrap}>
          <Text style={styles.successTitle}>Request Submitted</Text>
          <Text style={styles.successText}>{successMsg}</Text>
          <TouchableOpacity style={styles.primaryBtn} onPress={() => router.back()}>
            <Text style={styles.primaryBtnText}>Back to Profile</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  if (pendingRequest) {
    return (
      <SafeAreaView style={styles.container}>
        <ScrollView style={styles.scroll}>
          <View style={styles.header}>
            <BackButton />
            <Text style={styles.title}>Edit Profile</Text>
          </View>
          <View style={styles.pendingCard}>
            <Text style={styles.pendingTitle}>Pending Review</Text>
            <Text style={styles.pendingText}>
              You already have a profile update waiting for HR approval. Please wait for it to be reviewed before submitting new changes.
            </Text>
            <View style={styles.changesList}>
              {Object.entries(pendingRequest.changes || {}).map(([k, v]) => (
                <View key={k} style={styles.changeRow}>
                  <Text style={styles.changeLabel}>{k.replace(/_/g, ' ')}</Text>
                  <Text style={styles.changeValue}>{String(v)}</Text>
                </View>
              ))}
            </View>
            <Text style={styles.pendingDate}>Submitted: {new Date(pendingRequest.created_at).toLocaleDateString()}</Text>
          </View>
        </ScrollView>
      </SafeAreaView>
    );
  }

  const hasChanges = Object.keys(changedFields()).length > 0;

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView style={styles.scroll} keyboardShouldPersistTaps="handled">
        <View style={styles.header}>
          <BackButton />
          <Text style={styles.title}>Edit Profile</Text>
          <Text style={styles.subtitle}>Changes will be sent to HR for approval</Text>
        </View>

        <View style={styles.card}>
          {EDITABLE_FIELDS.map(f => (
            <View key={f.key} style={styles.fieldWrap}>
              <Text style={styles.label}>{f.label}</Text>
              <TextInput
                style={[styles.input, f.multiline && styles.multiline]}
                value={fields[f.key]}
                onChangeText={t => setFields(prev => ({ ...prev, [f.key]: t }))}
                placeholder={f.placeholder}
                placeholderTextColor={Colors.textDisabled}
                keyboardType={(f as any).keyboard || 'default'}
                multiline={f.multiline}
                data-testid={`edit-${f.key}`}
              />
              {fields[f.key] !== original[f.key] && fields[f.key].trim() !== '' && (
                <Text style={styles.changedHint}>Changed</Text>
              )}
            </View>
          ))}

          <TouchableOpacity
            style={[styles.submitBtn, (!hasChanges || submitting) && { opacity: 0.5 }]}
            onPress={handleSubmit}
            disabled={!hasChanges || submitting}
            data-testid="submit-profile-update-btn"
          >
            <Text style={styles.submitBtnText}>{submitting ? 'Submitting...' : 'Submit for Approval'}</Text>
          </TouchableOpacity>
        </View>
        <View style={{ height: 40 }} />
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
  fieldWrap: { marginBottom: 16 },
  label: { fontSize: 12, fontWeight: '600', color: Colors.textSecondary, marginBottom: 6, textTransform: 'uppercase', letterSpacing: 0.5 },
  input: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 14, fontSize: 16, color: Colors.textPrimary },
  multiline: { minHeight: 80, textAlignVertical: 'top' },
  changedHint: { fontSize: 11, color: '#2563EB', marginTop: 4, fontWeight: '600' },
  submitBtn: { backgroundColor: Colors.primary, padding: 16, borderRadius: 12, alignItems: 'center', marginTop: 8 },
  submitBtnText: { color: '#fff', fontSize: 16, fontWeight: '700' },
  centerWrap: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 32 },
  successTitle: { fontSize: 22, fontWeight: 'bold', color: Colors.textPrimary, marginBottom: 8 },
  successText: { fontSize: 15, color: Colors.textSecondary, textAlign: 'center', marginBottom: 24, lineHeight: 22 },
  primaryBtn: { backgroundColor: Colors.primary, padding: 14, borderRadius: 12, width: '100%', alignItems: 'center' },
  primaryBtnText: { color: '#fff', fontSize: 16, fontWeight: '600' },
  pendingCard: { backgroundColor: '#FEF3C7', margin: 16, padding: 20, borderRadius: 16, borderWidth: 1, borderColor: '#FDE68A' },
  pendingTitle: { fontSize: 18, fontWeight: '700', color: '#92400E', marginBottom: 8 },
  pendingText: { fontSize: 14, color: '#78350F', marginBottom: 12, lineHeight: 20 },
  changesList: { marginBottom: 12 },
  changeRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: '#FDE68A' },
  changeLabel: { fontSize: 13, color: '#92400E', textTransform: 'capitalize', fontWeight: '500' },
  changeValue: { fontSize: 13, color: '#78350F', maxWidth: '60%', textAlign: 'right' },
  pendingDate: { fontSize: 12, color: '#A16207' },
});
