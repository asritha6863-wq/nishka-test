import React, { useState } from 'react';
import { View, Text, TextInput, ScrollView, TouchableOpacity, StyleSheet, SafeAreaView, Platform } from 'react-native';
import { router } from 'expo-router';
import { Colors } from '../constants/Colors';
import { BackButton } from '../components/BackButton';
import { useAuthStore } from '../store/authStore';
import { api } from '../services/api';

export default function EmployeeFeedback() {
  const user = useAuthStore((state) => state.user);
  const [subject, setSubject] = useState('');
  const [message, setMessage] = useState('');
  const [category, setCategory] = useState('general');
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const categories = [
    { key: 'general', label: 'General' },
    { key: 'suggestion', label: 'Suggestion' },
    { key: 'complaint', label: 'Complaint' },
    { key: 'appreciation', label: 'Appreciation' },
    { key: 'concern', label: 'Concern' },
  ];

  const handleSubmit = async () => {
    setErrorMsg('');
    if (!subject.trim() || !message.trim()) {
      setErrorMsg('Please fill in both subject and message');
      return;
    }
    setSubmitting(true);
    try {
      const payload = {
        from_employee_id: user?.employee_id || 'unknown',
        from_name: user?.name || 'Anonymous',
        subject: subject.trim(),
        message: message.trim(),
        category,
      };
      await api.post('/feedback', payload);
      setSubmitted(true);
      setSubject('');
      setMessage('');
    } catch (error: any) {
      const msg = error?.response?.data?.detail || error?.message || 'Failed to submit feedback. Please try again.';
      setErrorMsg(typeof msg === 'string' ? msg : 'Submission failed. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  if (submitted) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.successContainer}>
          <Text style={styles.successIcon}>*</Text>
          <Text style={styles.successTitle}>Thank You!</Text>
          <Text style={styles.successText}>
            Your voice matters and we truly appreciate you taking the time to share. Every piece of feedback helps us grow stronger together.
          </Text>
          <TouchableOpacity
            style={styles.primaryBtn}
            onPress={() => setSubmitted(false)}
            data-testid="submit-another-btn"
          >
            <Text style={styles.primaryBtnText}>Submit Another</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={styles.secondaryBtn}
            onPress={() => router.back()}
            data-testid="go-back-btn"
          >
            <Text style={styles.secondaryBtnText}>Go Back</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView style={styles.scroll} keyboardShouldPersistTaps="handled">
        <View style={styles.header}>
          <BackButton />
          <Text style={styles.title}>Employee Feedback</Text>
          <Text style={styles.subtitle}>Your valuable input helps us improve and build a better workplace for everyone</Text>
        </View>

        <View style={styles.card}>
          <Text style={styles.label}>Category</Text>
          <View style={styles.categoryRow}>
            {categories.map(c => (
              <TouchableOpacity
                key={c.key}
                style={[styles.categoryChip, category === c.key && styles.categoryChipActive]}
                onPress={() => setCategory(c.key)}
                data-testid={`category-${c.key}`}
              >
                <Text style={[styles.categoryText, category === c.key && styles.categoryTextActive]}>
                  {c.label}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          <Text style={styles.label}>Subject</Text>
          <TextInput
            style={styles.input}
            value={subject}
            onChangeText={(t) => { setSubject(t); setErrorMsg(''); }}
            placeholder="Brief subject of your feedback"
            placeholderTextColor={Colors.textDisabled}
            data-testid="feedback-subject-input"
          />

          <Text style={styles.label}>Message</Text>
          <TextInput
            style={[styles.input, styles.textArea]}
            value={message}
            onChangeText={(t) => { setMessage(t); setErrorMsg(''); }}
            placeholder="Share your detailed feedback here..."
            placeholderTextColor={Colors.textDisabled}
            multiline
            numberOfLines={6}
            textAlignVertical="top"
            data-testid="feedback-message-input"
          />

          {errorMsg ? (
            <View style={styles.errorBox} data-testid="feedback-error">
              <Text style={styles.errorText}>{errorMsg}</Text>
            </View>
          ) : null}

          <TouchableOpacity
            style={[styles.submitBtn, submitting && { opacity: 0.6 }]}
            onPress={handleSubmit}
            disabled={submitting}
            activeOpacity={0.7}
            data-testid="submit-feedback-btn"
          >
            <Text style={styles.submitBtnText}>{submitting ? 'Submitting...' : 'Submit Feedback'}</Text>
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
  subtitle: { fontSize: 14, color: Colors.textSecondary, lineHeight: 20 },
  card: { backgroundColor: Colors.cardBackground, margin: 16, padding: 20, borderRadius: 16, borderWidth: 1, borderColor: Colors.border },
  label: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary, marginBottom: 8, marginTop: 16 },
  input: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 14, fontSize: 16, color: Colors.textPrimary },
  textArea: { minHeight: 140 },
  categoryRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  categoryChip: { paddingHorizontal: 16, paddingVertical: 8, borderRadius: 20, backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border },
  categoryChipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  categoryText: { fontSize: 13, color: Colors.textSecondary },
  categoryTextActive: { color: '#fff', fontWeight: '600' },
  errorBox: { backgroundColor: '#FEF2F2', borderWidth: 1, borderColor: '#FECACA', borderRadius: 10, padding: 12, marginTop: 12 },
  errorText: { color: '#DC2626', fontSize: 14 },
  submitBtn: { backgroundColor: Colors.primary, padding: 16, borderRadius: 12, alignItems: 'center', marginTop: 24 },
  submitBtnText: { color: '#fff', fontSize: 16, fontWeight: '700' },
  successContainer: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 32 },
  successIcon: { fontSize: 48, marginBottom: 16 },
  successTitle: { fontSize: 24, fontWeight: 'bold', color: Colors.textPrimary, marginBottom: 8 },
  successText: { fontSize: 16, color: Colors.textSecondary, textAlign: 'center', marginBottom: 24, lineHeight: 24 },
  primaryBtn: { backgroundColor: Colors.primary, padding: 14, borderRadius: 12, width: '100%', alignItems: 'center', marginBottom: 12 },
  primaryBtnText: { color: '#fff', fontSize: 16, fontWeight: '600' },
  secondaryBtn: { padding: 14, width: '100%', alignItems: 'center' },
  secondaryBtnText: { color: Colors.primary, fontSize: 16, fontWeight: '600' },
});
