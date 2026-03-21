import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  TextInput,
  Alert,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { formAPI, branchAPI, storeTargetAPI } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';

const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December'
];

export default function StoreTargets() {
  const router = useRouter();
  const params = useLocalSearchParams();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [forms, setForms] = useState<any[]>([]);
  const [branches, setBranches] = useState<any[]>([]);
  const [selectedForm, setSelectedForm] = useState<any>(null);
  const [selectedMonth, setSelectedMonth] = useState(new Date().getMonth() + 1);
  const [selectedYear, setSelectedYear] = useState(new Date().getFullYear());
  const [existingTargets, setExistingTargets] = useState<any[]>([]);
  const [targetValues, setTargetValues] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  useEffect(() => {
    loadData();
  }, []);

  useEffect(() => {
    if (selectedForm) {
      loadExistingTargets();
    }
  }, [selectedForm, selectedMonth, selectedYear]);

  const loadData = async () => {
    try {
      const [formsRes, branchesRes] = await Promise.all([
        formAPI.getAllForms('published'),
        branchAPI.getAllBranches(),
      ]);
      setForms(formsRes.data || []);
      setBranches((branchesRes.data || []).filter((b: any) => b.branch_id !== 'HEAD_OFFICE'));
      
      // Auto-select form if passed in params
      if (params.form_id && formsRes.data) {
        const f = formsRes.data.find((f: any) => f.form_id === params.form_id);
        if (f) setSelectedForm(f);
      }
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
    }
  };

  const loadExistingTargets = async () => {
    if (!selectedForm) return;
    try {
      const res = await storeTargetAPI.getByForm(selectedForm.form_id, selectedMonth, selectedYear);
      setExistingTargets(res.data || []);
      
      // Pre-fill values
      const values: Record<string, string> = {};
      (res.data || []).forEach((t: any) => {
        values[`${t.question_id}_${t.branch_id}`] = String(t.target_value);
      });
      setTargetValues(values);
    } catch (error) {
      console.error('Error loading existing targets:', error);
    }
  };

  const showMessage = (type: 'success' | 'error', text: string) => {
    setMessage({ type, text });
    setTimeout(() => setMessage(null), 4000);
  };

  const handleSave = async () => {
    if (!selectedForm || !user) return;
    
    setSaving(true);
    try {
      const targets: any[] = [];
      const questions = selectedForm.questions || [];
      
      for (const q of questions) {
        if (!['sales_target', 'gp_target', 'expense_target'].includes(q.question_type)) continue;
        
        for (const branch of branches) {
          const key = `${q.question_id}_${branch.branch_id}`;
          const val = parseFloat(targetValues[key] || '0');
          if (val > 0) {
            targets.push({
              question_id: q.question_id,
              branch_id: branch.branch_id,
              target_value: val,
            });
          }
        }
      }
      
      if (targets.length === 0) {
        showMessage('error', 'Please enter at least one target value');
        setSaving(false);
        return;
      }
      
      await storeTargetAPI.createBulk({
        form_id: selectedForm.form_id,
        month: selectedMonth,
        year: selectedYear,
        targets,
      }, user.employee_id);
      
      showMessage('success', `Saved ${targets.length} store targets successfully!`);
      loadExistingTargets();
    } catch (error: any) {
      showMessage('error', error.response?.data?.detail || 'Failed to save targets');
    } finally {
      setSaving(false);
    }
  };

  const getTargetQuestions = () => {
    if (!selectedForm) return [];
    return (selectedForm.questions || []).filter((q: any) =>
      ['sales_target', 'gp_target', 'expense_target'].includes(q.question_type)
    );
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <ActivityIndicator size="large" color={Colors.primary} style={{ marginTop: 40 }} />
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backBtn} data-testid="back-button">
          <Text style={{ fontSize: 24, color: Colors.textPrimary }}>←</Text>
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Branch Performance Targets</Text>
        <View style={{ width: 40 }} />
      </View>

      {/* Message */}
      {message && (
        <View style={[styles.messageBar, message.type === 'success' ? styles.successBar : styles.errorBar]}>
          <Text style={{ fontSize: 18, color: "#fff" }}>•</Text>
          <Text style={styles.messageText}>{message.text}</Text>
        </View>
      )}

      <ScrollView style={styles.content} showsVerticalScrollIndicator={false}>
        {/* Explanation */}
        <View style={styles.infoBox}>
          <Text style={styles.infoText}>
            Set monthly sales/performance targets for each branch. Select a published assessment form first, then enter target values for each branch.
          </Text>
        </View>

        {/* Form Selector */}
        <Text style={styles.sectionTitle}>Select Assessment Form</Text>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.formPicker}>
          {forms.map((f) => (
            <TouchableOpacity
              key={f.form_id}
              style={[styles.formChip, selectedForm?.form_id === f.form_id && styles.formChipActive]}
              onPress={() => setSelectedForm(f)}
              data-testid={`form-chip-${f.form_id}`}
            >
              <Text style={[styles.formChipText, selectedForm?.form_id === f.form_id && styles.formChipTextActive]}>
                {f.title}
              </Text>
            </TouchableOpacity>
          ))}
          {forms.length === 0 && <Text style={styles.emptyText}>No published forms available</Text>}
        </ScrollView>

        {/* Month/Year Selector */}
        <View style={styles.periodRow}>
          <View style={styles.periodField}>
            <Text style={styles.fieldLabel}>Month</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false}>
              {MONTHS.map((m, i) => (
                <TouchableOpacity
                  key={i}
                  style={[styles.monthChip, selectedMonth === i + 1 && styles.monthChipActive]}
                  onPress={() => setSelectedMonth(i + 1)}
                >
                  <Text style={[styles.monthChipText, selectedMonth === i + 1 && styles.monthChipTextActive]}>
                    {m.slice(0, 3)}
                  </Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
          </View>
          <View style={[styles.periodField, { maxWidth: 120 }]}>
            <Text style={styles.fieldLabel}>Year</Text>
            <View style={styles.yearRow}>
              <TouchableOpacity onPress={() => setSelectedYear(y => y - 1)} style={styles.yearBtn}>
                <Text style={{ fontSize: 18, color: Colors.textPrimary }}>‹</Text>
              </TouchableOpacity>
              <Text style={styles.yearText}>{selectedYear}</Text>
              <TouchableOpacity onPress={() => setSelectedYear(y => y + 1)} style={styles.yearBtn}>
                <Text style={{ fontSize: 18, color: Colors.textPrimary }}>›</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>

        {/* Target Entry Table */}
        {selectedForm && getTargetQuestions().length > 0 && (
          <View style={styles.tableContainer}>
            <Text style={styles.sectionTitle}>
              Set Targets for {MONTHS[selectedMonth - 1]} {selectedYear}
            </Text>
            <Text style={styles.subtitle}>
              Enter target values for each store and goal. Directors will distribute these to employees.
            </Text>

            {getTargetQuestions().map((q: any) => (
              <View key={q.question_id} style={styles.questionBlock}>
                <View style={styles.questionHeader}>
                  <View style={styles.questionInfo}>
                    <Text style={styles.questionTitle}>{q.question_text}</Text>
                    <View style={styles.tagRow}>
                      {q.product_category && (
                        <View style={styles.tag}>
                          <Text style={styles.tagText}>{q.product_category}</Text>
                        </View>
                      )}
                      {q.measurement_unit && (
                        <View style={[styles.tag, { backgroundColor: Colors.info + '20' }]}>
                          <Text style={[styles.tagText, { color: Colors.info }]}>{q.measurement_unit}</Text>
                        </View>
                      )}
                      <View style={[styles.tag, { backgroundColor: Colors.warning + '20' }]}>
                        <Text style={[styles.tagText, { color: Colors.warning }]}>W: {q.weightage}</Text>
                      </View>
                    </View>
                  </View>
                </View>

                {branches.map((branch) => {
                  const key = `${q.question_id}_${branch.branch_id}`;
                  const existing = existingTargets.find(
                    (t: any) => t.question_id === q.question_id && t.branch_id === branch.branch_id
                  );
                  return (
                    <View key={key} style={styles.branchRow}>
                      <View style={styles.branchInfo}>
                        <Text style={{ fontSize: 16, color: Colors.textSecondary }}>🏪</Text>
                        <Text style={styles.branchName}>{branch.name}</Text>
                      </View>
                      <View style={styles.inputWrap}>
                        <TextInput
                          style={styles.targetInput}
                          value={targetValues[key] || ''}
                          onChangeText={(v) => setTargetValues(prev => ({ ...prev, [key]: v }))}
                          placeholder="0"
                          placeholderTextColor={Colors.textDisabled}
                          keyboardType="numeric"
                          data-testid={`target-input-${key}`}
                        />
                        {q.measurement_unit && (
                          <Text style={styles.unitLabel}>
                            {q.measurement_unit === 'grams' ? 'g' : q.measurement_unit === 'aed' ? 'AED' : ''}
                          </Text>
                        )}
                      </View>
                      {existing && (
                        <Text style={{ fontSize: 18, color: Colors.success }}>✅</Text>
                      )}
                    </View>
                  );
                })}
              </View>
            ))}

            {/* Save Button */}
            <TouchableOpacity
              style={[styles.saveBtn, saving && styles.saveBtnDisabled]}
              onPress={handleSave}
              disabled={saving}
              data-testid="save-store-targets-btn"
            >
              {saving ? (
                <ActivityIndicator color="#fff" size="small" />
              ) : (
                <>
                  <Text style={{ fontSize: 20 }}>💾</Text>
                  <Text style={styles.saveBtnText}>Save Store Targets</Text>
                </>
              )}
            </TouchableOpacity>
          </View>
        )}

        {selectedForm && getTargetQuestions().length === 0 && (
          <View style={styles.emptyState}>
            <Text style={{ fontSize: 24, color: Colors.textDisabled }}>⚠️</Text>
            <Text style={styles.emptyTitle}>No Target Questions</Text>
            <Text style={styles.emptySubtitle}>
              This form has no target-based questions (sales_target, gp_target, expense_target).
              Add target questions to the form first.
            </Text>
          </View>
        )}

        {!selectedForm && (
          <View style={styles.emptyState}>
            <Text style={{ fontSize: 24, color: Colors.textDisabled }}>📄</Text>
            <Text style={styles.emptyTitle}>Select a Form</Text>
            <Text style={styles.emptySubtitle}>
              Choose a published form above to set store-level targets.
            </Text>
          </View>
        )}

        <View style={{ height: 40 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    paddingHorizontal: 16, paddingVertical: 14,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1, borderBottomColor: Colors.border,
  },
  backBtn: { padding: 12, paddingHorizontal: 16, borderRadius: 12, backgroundColor: '#FFFFFF', marginRight: 16, shadowColor: '#000', shadowOffset: { width: 0, height: 1 }, shadowOpacity: 0.1, shadowRadius: 2, elevation: 2 },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  content: { flex: 1, padding: 16 },
  messageBar: {
    flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, paddingVertical: 10,
    marginHorizontal: 16, marginTop: 8, borderRadius: 8, gap: 8,
  },
  successBar: { backgroundColor: Colors.success },
  errorBar: { backgroundColor: Colors.error },
  messageText: { color: Colors.textPrimary, fontSize: 14, fontWeight: '500', flex: 1 },
  sectionTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, marginBottom: 8 },
  subtitle: { fontSize: 13, color: Colors.textSecondary, marginBottom: 16 },
  formPicker: { marginBottom: 16 },
  formChip: {
    paddingHorizontal: 16, paddingVertical: 10, borderRadius: 20, marginRight: 8,
    backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border,
  },
  formChipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  formChipText: { fontSize: 13, color: Colors.textSecondary, fontWeight: '500' },
  formChipTextActive: { color: Colors.textPrimary },
  periodRow: { flexDirection: 'row', gap: 12, marginBottom: 16 },
  periodField: { flex: 1 },
  fieldLabel: { fontSize: 12, color: Colors.textSecondary, fontWeight: '600', marginBottom: 6 },
  monthChip: {
    paddingHorizontal: 12, paddingVertical: 8, borderRadius: 16, marginRight: 6,
    backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border,
  },
  monthChipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  monthChipText: { fontSize: 12, color: Colors.textSecondary, fontWeight: '500' },
  monthChipTextActive: { color: Colors.textPrimary },
  yearRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8 },
  yearBtn: {
    width: 32, height: 32, borderRadius: 16, alignItems: 'center', justifyContent: 'center',
    backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border,
  },
  yearText: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  tableContainer: { marginTop: 8 },
  questionBlock: {
    backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 16, marginBottom: 16,
    borderWidth: 1, borderColor: Colors.border,
  },
  questionHeader: { marginBottom: 12 },
  questionInfo: {},
  questionTitle: { fontSize: 15, fontWeight: '600', color: Colors.textPrimary, marginBottom: 6 },
  tagRow: { flexDirection: 'row', gap: 6, flexWrap: 'wrap' },
  tag: {
    paddingHorizontal: 8, paddingVertical: 3, borderRadius: 10,
    backgroundColor: Colors.primary + '15',
  },
  tagText: { fontSize: 11, fontWeight: '600', color: Colors.primary },
  branchRow: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    paddingVertical: 10, borderTopWidth: 1, borderTopColor: Colors.border,
  },
  branchInfo: { flexDirection: 'row', alignItems: 'center', gap: 6, flex: 1 },
  branchName: { fontSize: 13, color: Colors.textPrimary, fontWeight: '500' },
  inputWrap: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  targetInput: {
    width: 100, height: 38, borderRadius: 8, borderWidth: 1, borderColor: Colors.border,
    paddingHorizontal: 10, fontSize: 14, color: Colors.textPrimary, textAlign: 'right',
    backgroundColor: Colors.background,
  },
  unitLabel: { fontSize: 12, color: Colors.textSecondary, fontWeight: '500', width: 30 },
  saveBtn: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8,
    backgroundColor: Colors.primary, borderRadius: 12, paddingVertical: 14, marginTop: 8,
  },
  saveBtnDisabled: { opacity: 0.6 },
  saveBtnText: { color: Colors.textPrimary, fontSize: 16, fontWeight: '600' },
  emptyState: { alignItems: 'center', paddingVertical: 40 },
  emptyTitle: { fontSize: 16, fontWeight: '600', color: Colors.textPrimary, marginTop: 12 },
  emptySubtitle: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center', marginTop: 6, maxWidth: 280 },
  emptyText: { fontSize: 13, color: Colors.textSecondary, paddingVertical: 8 },
  infoBox: {
    backgroundColor: Colors.primary + '10',
    borderRadius: 10,
    padding: 12,
    marginBottom: 16,
    borderLeftWidth: 3,
    borderLeftColor: Colors.primary,
  },
  infoText: { fontSize: 13, color: Colors.textSecondary, lineHeight: 18 },
});
