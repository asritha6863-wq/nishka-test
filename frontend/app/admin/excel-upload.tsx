import React, { useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, TextInput, Platform } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import * as DocumentPicker from 'expo-document-picker';

export default function ExcelUpload() {
  const router = useRouter();
  const [uploading, setUploading] = useState(false);
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  const [month, setMonth] = useState(String(new Date().getMonth() + 1));
  const [year, setYear] = useState(String(new Date().getFullYear()));
  const [uploadResults, setUploadResults] = useState<any>(null);

  const downloadTemplate = async (type: string) => {
    try {
      const url = `${api.defaults.baseURL}/excel/template/${type}`;
      if (Platform.OS === 'web') {
        window.open(url, '_blank');
      }
    } catch (error) {
      setMessage({ type: 'error', text: 'Failed to download template' });
    }
  };

  const pickAndUpload = async (uploadType: 'targets' | 'sales') => {
    try {
      const result = await DocumentPicker.getDocumentAsync({
        type: ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/vnd.ms-excel'],
      });

      if (result.canceled) return;

      const file = result.assets[0];
      setUploading(true);
      setMessage(null);
      setUploadResults(null);

      const formData = new FormData();
      
      if (Platform.OS === 'web') {
        const response = await fetch(file.uri);
        const blob = await response.blob();
        formData.append('file', blob, file.name);
      } else {
        formData.append('file', { uri: file.uri, name: file.name, type: file.mimeType } as any);
      }

      const endpoint = uploadType === 'targets' ? 'upload-targets' : 'upload-sales';
      const res = await api.post(
        `/excel/${endpoint}?month=${month}&year=${year}`,
        formData,
        { headers: { 'Content-Type': 'multipart/form-data' } }
      );

      setUploadResults(res.data);
      setMessage({ type: 'success', text: res.data.message });
    } catch (error: any) {
      const detail = error.response?.data?.detail || error.message || 'Upload failed';
      setMessage({ type: 'error', text: detail });
    } finally {
      setUploading(false);
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Text style={{ fontSize: 20, fontWeight: 'bold', color: Colors.primary }}>←</Text>
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Excel Upload</Text>
        <Text style={styles.headerSub}>Upload Targets & Sales Data</Text>
      </View>

      <ScrollView style={styles.scrollView} contentContainerStyle={{ paddingBottom: 40 }}>
        {/* Message Banner */}
        {message && (
          <View style={[styles.banner, message.type === 'success' ? styles.successBanner : styles.errorBanner]}>
            <Text style={{ fontSize: 18 }}>{message.type === 'success' ? '✅' : '⚠️'}</Text>
            <Text style={[styles.bannerText, { color: message.type === 'success' ? Colors.success : Colors.error }]}>{message.text}</Text>
            <TouchableOpacity onPress={() => setMessage(null)}>
              <Text style={{ fontSize: 16, color: Colors.textSecondary }}>✕</Text>
            </TouchableOpacity>
          </View>
        )}

        {/* Month/Year Selector */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Select Period</Text>
          <View style={styles.periodRow}>
            <View style={styles.periodField}>
              <Text style={styles.label}>Month</Text>
              <TextInput style={styles.input} value={month} onChangeText={setMonth} keyboardType="number-pad" placeholder="1-12" placeholderTextColor={Colors.textDisabled} />
            </View>
            <View style={styles.periodField}>
              <Text style={styles.label}>Year</Text>
              <TextInput style={styles.input} value={year} onChangeText={setYear} keyboardType="number-pad" placeholder="2026" placeholderTextColor={Colors.textDisabled} />
            </View>
          </View>
        </View>

        {/* Upload Targets */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Upload Targets</Text>
          <Text style={styles.description}>Upload employee targets per category (Gold, Diamond, etc.)</Text>
          <Text style={styles.columns}>Columns: employee_id, branch_id, category, target_amount</Text>
          <View style={styles.buttonRow}>
            <TouchableOpacity style={styles.templateBtn} onPress={() => downloadTemplate('targets')}>
              <Text style={{ fontSize: 16 }}>⬇️</Text>
              <Text style={styles.templateBtnText}>Download Template</Text>
            </TouchableOpacity>
            <TouchableOpacity style={[styles.uploadBtn, uploading && styles.btnDisabled]} onPress={() => pickAndUpload('targets')} disabled={uploading}>
              {uploading ? <ActivityIndicator size="small" color={Colors.white} /> : <Text style={{ fontSize: 16 }}>📤</Text>}
              <Text style={styles.uploadBtnText}>{uploading ? 'Uploading...' : 'Upload Targets'}</Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* Upload Sales */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Upload Sales Data</Text>
          <Text style={styles.description}>Upload actual sales achieved by employees</Text>
          <Text style={styles.columns}>Columns: employee_id, branch_id, category, sales_amount</Text>
          <View style={styles.buttonRow}>
            <TouchableOpacity style={styles.templateBtn} onPress={() => downloadTemplate('sales')}>
              <Text style={{ fontSize: 16 }}>⬇️</Text>
              <Text style={styles.templateBtnText}>Download Template</Text>
            </TouchableOpacity>
            <TouchableOpacity style={[styles.uploadBtn, styles.salesBtn, uploading && styles.btnDisabled]} onPress={() => pickAndUpload('sales')} disabled={uploading}>
              {uploading ? <ActivityIndicator size="small" color={Colors.white} /> : <Text style={{ fontSize: 16 }}>📤</Text>}
              <Text style={styles.uploadBtnText}>{uploading ? 'Uploading...' : 'Upload Sales'}</Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* Upload Results */}
        {uploadResults?.errors?.length > 0 && (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Upload Warnings</Text>
            {uploadResults.errors.map((err: string, i: number) => (
              <Text key={i} style={styles.errorRow}>⚠️ {err}</Text>
            ))}
          </View>
        )}

        {/* Info Card */}
        <View style={styles.section}>
          <View style={styles.infoCard}>
            <Text style={{ fontSize: 18, marginBottom: 8 }}>ℹ️ How it works</Text>
            <Text style={styles.infoText}>1. Download the Excel template</Text>
            <Text style={styles.infoText}>2. Fill in employee targets or sales data</Text>
            <Text style={styles.infoText}>3. Select the month and year</Text>
            <Text style={styles.infoText}>4. Upload the filled Excel file</Text>
            <Text style={styles.infoText}>5. Existing data for same employee+category+month will be updated</Text>
            <Text style={[styles.infoText, { marginTop: 8, fontStyle: 'italic', color: Colors.textDisabled }]}>
              This is a temporary solution until ERP/HRMS API integration is done.
            </Text>
          </View>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { paddingHorizontal: 20, paddingVertical: 16, backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border },
  backButton: { marginBottom: 8 },
  headerTitle: { fontSize: 22, fontWeight: 'bold', color: Colors.textPrimary },
  headerSub: { fontSize: 13, color: Colors.textSecondary, marginTop: 2 },
  scrollView: { flex: 1 },
  section: { paddingHorizontal: 20, paddingVertical: 12 },
  sectionTitle: { fontSize: 17, fontWeight: '700', color: Colors.textPrimary, marginBottom: 8 },
  description: { fontSize: 13, color: Colors.textSecondary, marginBottom: 4 },
  columns: { fontSize: 12, color: Colors.primary, fontWeight: '600', marginBottom: 12, backgroundColor: Colors.primaryLight, padding: 8, borderRadius: 6 },
  label: { fontSize: 13, color: Colors.textSecondary, marginBottom: 4 },
  input: { backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, borderRadius: 8, padding: 12, color: Colors.textPrimary, fontSize: 16, textAlign: 'center', fontWeight: 'bold' },
  periodRow: { flexDirection: 'row', gap: 12 },
  periodField: { flex: 1 },
  buttonRow: { flexDirection: 'row', gap: 10 },
  templateBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, padding: 14, borderRadius: 10, backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border },
  templateBtnText: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  uploadBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, padding: 14, borderRadius: 10, backgroundColor: Colors.primary },
  salesBtn: { backgroundColor: Colors.success },
  uploadBtnText: { fontSize: 13, fontWeight: '600', color: Colors.white },
  btnDisabled: { opacity: 0.5 },
  banner: { flexDirection: 'row', alignItems: 'center', marginHorizontal: 20, marginTop: 12, padding: 12, borderRadius: 8, gap: 8 },
  successBanner: { backgroundColor: '#E8F5E9', borderWidth: 1, borderColor: Colors.success },
  errorBanner: { backgroundColor: '#FFEBEE', borderWidth: 1, borderColor: Colors.error },
  bannerText: { flex: 1, fontSize: 13, fontWeight: '600' },
  errorRow: { fontSize: 13, color: Colors.error, marginBottom: 4 },
  infoCard: { backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 16, borderWidth: 1, borderColor: Colors.border },
  infoText: { fontSize: 13, color: Colors.textSecondary, marginBottom: 4, paddingLeft: 8 },
});
