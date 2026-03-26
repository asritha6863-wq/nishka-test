import React, { useState } from 'react';
import { View, Text, TextInput, ScrollView, TouchableOpacity, Alert, StyleSheet, SafeAreaView } from 'react-native';
import { router } from 'expo-router';
import { Colors } from '../constants/Colors';
import { useAuthStore } from '../store/authStore';
import api from '../services/api';

export default function EmployeeFeedback() {
  const user = useAuthStore((state) => state.user);
  const [subject, setSubject] = useState('');
  const [message, setMessage] = useState('');
  const [category, setCategory] = useState('general');
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);

  const categories = [
    { key: 'general', label: 'General' },
    { key: 'suggestion', label: 'Suggestion' },
    { key: 'complaint', label: 'Complaint' },
    { key: 'appreciation', label: 'Appreciation' },
    { key: 'concern', label: 'Concern' },
  ];

  const handleSubmit = async () => {
    if (!subject.trim() || !message.trim()) {
      Alert.alert('Error', 'Please fill in both subject and message');
      return;
    }
    setSubmitting(true);
    try {
      await api.post('/feedback', {
        from_employee_id: user?.employee_id,
        from_name: user?.name,
        to_employee_id: '007',
        subject: subject.trim(),
        message: message.trim(),
        category,
      });
      setSubmitted(true);
      setSubject('');
      setMessage('');
    } catch (error) {
      Alert.alert('Error', 'Failed to submit feedback. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  if (submitted) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.successContainer}>
          <Text style={styles.successIcon}>*</Text>
          <Text style={styles.successTitle}>Feedback Submitted</Text>
          <Text style={styles.successText}>
            Your feedback has been sent to the COO. Thank you for sharing your thoughts.
          </Text>
          <TouchableOpacity style={styles.primaryBtn} onPress={() => setSubmitted(false)}>
            <Text style={styles.primaryBtnText}>Submit Another</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.secondaryBtn} onPress={() => router.back()}>
            <Text style={styles.secondaryBtnText}>Go Back</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView style={styles.scroll}>
        <View style={styles.header}>
          <TouchableOpacity onPress={() => router.back()} style={styles.backBtn}>
            <Text style={{ fontSize: 18, color: Colors.primary }}>{'< Back'}</Text>
          </TouchableOpacity>
          <Text style={styles.title}>Employee Feedback</Text>
          <Text style={styles.subtitle}>Your feedback will be sent directly to COO</Text>
        </View>

        <View style={styles.card}>
          <Text style={styles.label}>Category</Text>
          <View style={styles.categoryRow}>
            {categories.map(c => (
              <TouchableOpacity
                key={c.key}
                style={[styles.categoryChip, category === c.key && styles.categoryChipActive]}
                onPress={() => setCategory(c.key)}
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
            onChangeText={setSubject}
            placeholder="Brief subject of your feedback"
            placeholderTextColor={Colors.textDisabled}
          />

          <Text style={styles.label}>Message</Text>
          <TextInput
            style={[styles.input, styles.textArea]}
            value={message}
            onChangeText={setMessage}
            placeholder="Share your detailed feedback here..."
            placeholderTextColor={Colors.textDisabled}
            multiline
            numberOfLines={6}
            textAlignVertical="top"
          />

          <TouchableOpacity
            style={[styles.submitBtn, submitting && { opacity: 0.6 }]}
            onPress={handleSubmit}
            disabled={submitting}
          >
            <Text style={styles.submitBtnText}>{submitting ? 'Submitting...' : 'Submit Feedback'}</Text>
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
  backBtn: { marginBottom: 12 },
  title: { fontSize: 24, fontWeight: 'bold', color: Colors.textPrimary, marginBottom: 4 },
  subtitle: { fontSize: 14, color: Colors.textSecondary },
  card: { backgroundColor: Colors.cardBackground, margin: 16, padding: 20, borderRadius: 16, borderWidth: 1, borderColor: Colors.border },
  label: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary, marginBottom: 8, marginTop: 16 },
  input: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 14, fontSize: 16, color: Colors.textPrimary },
  textArea: { minHeight: 140 },
  categoryRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  categoryChip: { paddingHorizontal: 16, paddingVertical: 8, borderRadius: 20, backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border },
  categoryChipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  categoryText: { fontSize: 13, color: Colors.textSecondary },
  categoryTextActive: { color: '#fff', fontWeight: '600' },
  submitBtn: { backgroundColor: Colors.primary, padding: 16, borderRadius: 12, alignItems: 'center', marginTop: 24 },
  submitBtnText: { color: '#fff', fontSize: 16, fontWeight: '700' },
  successContainer: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 32 },
  successIcon: { fontSize: 48, marginBottom: 16 },
  successTitle: { fontSize: 24, fontWeight: 'bold', color: Colors.textPrimary, marginBottom: 8 },
  successText: { fontSize: 16, color: Colors.textSecondary, textAlign: 'center', marginBottom: 24 },
  primaryBtn: { backgroundColor: Colors.primary, padding: 14, borderRadius: 12, width: '100%', alignItems: 'center', marginBottom: 12 },
  primaryBtnText: { color: '#fff', fontSize: 16, fontWeight: '600' },
  secondaryBtn: { padding: 14, width: '100%', alignItems: 'center' },
  secondaryBtnText: { color: Colors.primary, fontSize: 16, fontWeight: '600' },
});
