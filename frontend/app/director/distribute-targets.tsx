import React, { useCallback, useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  TextInput,
  RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { storeTargetAPI, employeeTargetAPI, formAPI, api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';

import { BackButton } from '../../components/BackButton';
import { Ionicons } from '@expo/vector-icons';

const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December'
];

export default function DistributeTargets() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [storeTargets, setStoreTargets] = useState<any[]>([]);
  const [employees, setEmployees] = useState<any[]>([]);
  const [distributions, setDistributions] = useState<Record<string, string>>({});
  const [summaries, setSummaries] = useState<Record<string, any>>({});
  const [forms, setForms] = useState<any[]>([]);
  const [selectedForm, setSelectedForm] = useState<any>(null);
  const [selectedMonth, setSelectedMonth] = useState(new Date().getMonth() + 1);
  const [selectedYear, setSelectedYear] = useState(new Date().getFullYear());
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  // pt.487 — every store in the director's scope (Assigned Branches ∪ directed), not just the stationed one
  const [stores, setStores] = useState<string[]>([]);
  const [branch, setBranch] = useState<string>(user?.branch_id || '');

  useEffect(() => {
    if (!user?.employee_id) return;
    api.get(`/branches/my-scope?employee_id=${encodeURIComponent(user.employee_id)}`).then((r) => {
      const list: string[] = r.data?.global ? [] : (r.data?.branches || []);
      setStores(list);
      if (list.length && !list.includes(String(user.branch_id || '').toUpperCase())) setBranch(list[0]);
    }).catch(() => {});
  }, [user?.employee_id]);

  useEffect(() => {
    loadInitialData();
  }, [branch]);

  useEffect(() => {
    if (selectedForm && branch) {
      loadTargets();
    }
  }, [selectedForm, selectedMonth, selectedYear, branch]);

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    try {
      await loadInitialData();
      if (selectedForm && branch) await loadTargets();
    } finally {
      setRefreshing(false);
    }
  }, [selectedForm, user, branch]);

  const loadInitialData = async () => {
    if (!user || !branch) return;
    try {
      const [formsRes, empRes] = await Promise.all([
        formAPI.getAllForms('published'),
        api.get(`/users/branch/${branch}`),
      ]);
      setForms(formsRes.data || []);
      setEmployees((empRes.data || []).filter((e: any) => e.role === 'employee'));
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
    }
  };

  const loadTargets = async () => {
    if (!selectedForm || !branch) return;
    try {
      const res = await storeTargetAPI.getByBranch(
        branch, selectedForm.form_id, selectedMonth, selectedYear
      );
      setStoreTargets(res.data || []);

      // Load existing distributions and summaries
      const newDist: Record<string, string> = {};
      const newSummaries: Record<string, any> = {};
      
      for (const st of (res.data || [])) {
        try {
          const summaryRes = await storeTargetAPI.getDistributionSummary(st.store_target_id);
          newSummaries[st.store_target_id] = summaryRes.data;
          for (const d of (summaryRes.data?.distributions || [])) {
            newDist[`${st.store_target_id}_${d.employee_id}`] = String(d.target_value);
          }
        } catch {}
      }
      
      setDistributions(newDist);
      setSummaries(newSummaries);
    } catch (error) {
      console.error('Error loading targets:', error);
    }
  };

  const showMessage = (type: 'success' | 'error', text: string) => {
    setMessage({ type, text });
    setTimeout(() => setMessage(null), 4000);
  };

  const getDistributedTotal = (storeTargetId: string) => {
    let total = 0;
    employees.forEach(emp => {
      const key = `${storeTargetId}_${emp.employee_id}`;
      total += parseFloat(distributions[key] || '0');
    });
    return total;
  };

  const handleDistribute = async (storeTarget: any) => {
    if (!user || !selectedForm) return;
    setSaving(true);

    try {
      const dists: any[] = [];
      employees.forEach(emp => {
        const key = `${storeTarget.store_target_id}_${emp.employee_id}`;
        const val = parseFloat(distributions[key] || '0');
        if (val > 0) {
          dists.push({ employee_id: emp.employee_id, target_value: val });
        }
      });

      const totalDist = dists.reduce((sum, d) => sum + d.target_value, 0);
      if (totalDist > storeTarget.target_value * 1.001) {
        showMessage('error', `Total (${totalDist}) exceeds store target (${storeTarget.target_value})`);
        setSaving(false);
        return;
      }

      // Get form question info
      const question = (selectedForm.questions || []).find(
        (q: any) => q.question_id === storeTarget.question_id
      );

      await employeeTargetAPI.distribute({
        form_id: selectedForm.form_id,
        question_id: storeTarget.question_id,
        branch_id: branch,
        store_target_id: storeTarget.store_target_id,
        month: selectedMonth,
        year: selectedYear,
        distributions: dists,
      }, user.employee_id);

      showMessage('success', `Targets distributed for "${question?.question_text || 'Goal'}"`);
      loadTargets();
    } catch (error: any) {
      showMessage('error', error.response?.data?.detail || 'Failed to distribute');
    } finally {
      setSaving(false);
    }
  };

  const handleEvenSplit = (storeTarget: any) => {
    if (employees.length === 0) return;
    const perPerson = Math.floor((storeTarget.target_value / employees.length) * 100) / 100;
    const remainder = storeTarget.target_value - (perPerson * employees.length);
    
    const newDist = { ...distributions };
    employees.forEach((emp, i) => {
      const key = `${storeTarget.store_target_id}_${emp.employee_id}`;
      newDist[key] = String(i === 0 ? perPerson + remainder : perPerson);
    });
    setDistributions(newDist);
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
        <BackButton testID="back-button" />
        <Text style={styles.headerTitle}>Distribute Targets</Text>
        <View style={{ width: 40 }} />
      </View>

      {message && (
        <View style={[styles.messageBar, message.type === 'success' ? styles.successBar : styles.errorBar]}>
          <Text style={{ fontSize: 18, color: "#fff" }}>•</Text>
          <Text style={styles.messageText}>{message.text}</Text>
        </View>
      )}

      <ScrollView
        style={styles.content}
        showsVerticalScrollIndicator={false}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} colors={[Colors.primary]} />}
      >
        {stores.length > 1 && (
          <>
            <Text style={styles.sectionTitle}>Store</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 16 }}>
              {stores.map((b) => (
                <TouchableOpacity key={b} style={[styles.chip, branch === b && styles.chipActive]} onPress={() => setBranch(b)} testID={`dt-store-${b.replace(/\s+/g, '-').toLowerCase()}`}>
                  <Text style={[styles.chipText, branch === b && styles.chipTextActive]}>{b}</Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
          </>
        )}
        {/* Form Selector */}
        <Text style={styles.sectionTitle}>Select Form</Text>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 16 }}>
          {forms.map((f) => (
            <TouchableOpacity
              key={f.form_id}
              style={[styles.chip, selectedForm?.form_id === f.form_id && styles.chipActive]}
              onPress={() => setSelectedForm(f)}
              data-testid={`form-chip-${f.form_id}`}
            >
              <Text style={[styles.chipText, selectedForm?.form_id === f.form_id && styles.chipTextActive]}>
                {f.title}
              </Text>
            </TouchableOpacity>
          ))}
        </ScrollView>

        {/* Period Selector */}
        <View style={styles.periodRow}>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flex: 1 }}>
            {MONTHS.map((m, i) => (
              <TouchableOpacity
                key={i}
                style={[styles.monthChip, selectedMonth === i + 1 && styles.chipActive]}
                onPress={() => setSelectedMonth(i + 1)}
              >
                <Text style={[styles.monthChipText, selectedMonth === i + 1 && styles.chipTextActive]}>
                  {m.slice(0, 3)}
                </Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
          <View style={styles.yearRow}>
            <TouchableOpacity onPress={() => setSelectedYear(y => y - 1)} style={styles.yearBtn}>
              <Text style={{ fontSize: 16, color: Colors.textPrimary }}>‹</Text>
            </TouchableOpacity>
            <Text style={styles.yearText}>{selectedYear}</Text>
            <TouchableOpacity onPress={() => setSelectedYear(y => y + 1)} style={styles.yearBtn}>
              <Text style={{ fontSize: 16, color: Colors.textPrimary }}>›</Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* Store Targets List */}
        {storeTargets.length > 0 ? (
          storeTargets.map((st) => {
            const question = selectedForm?.questions?.find((q: any) => q.question_id === st.question_id);
            const distributed = getDistributedTotal(st.store_target_id);
            const remaining = st.target_value - distributed;
            const summary = summaries[st.store_target_id];
            const isFullyDistributed = summary?.is_fully_distributed;

            return (
              <View key={st.store_target_id} style={styles.targetCard}>
                <View style={styles.targetHeader}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.targetTitle}>{question?.question_text || 'Goal'}</Text>
                    <View style={styles.metaRow}>
                      {question?.product_category && (
                        <View style={styles.tag}>
                          <Text style={styles.tagText}>{question.product_category}</Text>
                        </View>
                      )}
                      <View style={[styles.tag, { backgroundColor: Colors.warning + '20' }]}>
                        <Text style={[styles.tagText, { color: Colors.warning }]}>W: {question?.weightage || 0}</Text>
                      </View>
                    </View>
                  </View>
                  <View style={styles.storeTargetBadge}>
                    <Text style={styles.storeTargetLabel}>Store Target</Text>
                    <Text style={styles.storeTargetValue}>{st.target_value}</Text>
                    <Text style={styles.storeTargetUnit}>
                      {question?.measurement_unit === 'grams' ? 'g' : question?.measurement_unit === 'aed' ? 'AED' : ''}
                    </Text>
                  </View>
                </View>

                {/* Progress Bar */}
                <View style={styles.progressSection}>
                  <View style={styles.progressBar}>
                    <View style={[
                      styles.progressFill,
                      { width: `${Math.min((distributed / st.target_value) * 100, 100)}%` },
                      distributed > st.target_value ? { backgroundColor: Colors.error } : {}
                    ]} />
                  </View>
                  <View style={styles.progressLabels}>
                    <Text style={[styles.progressText, distributed > st.target_value && { color: Colors.error }]}>
                      Distributed: {distributed.toFixed(1)}
                    </Text>
                    <Text style={styles.progressText}>
                      Remaining: {remaining.toFixed(1)}
                    </Text>
                  </View>
                </View>

                {/* Even Split Button */}
                <TouchableOpacity
                  style={styles.splitBtn}
                  onPress={() => handleEvenSplit(st)}
                  data-testid={`even-split-${st.store_target_id}`}
                >
                  <Ionicons name="swap-horizontal-outline" size={16} color={Colors.primary} />
                  <Text style={styles.splitBtnText}>Split Evenly</Text>
                </TouchableOpacity>

                {/* Employee Distribution */}
                {employees.map((emp) => {
                  const key = `${st.store_target_id}_${emp.employee_id}`;
                  return (
                    <View key={key} style={styles.empRow}>
                      <View style={styles.empInfo}>
                        <View style={styles.empAvatar}>
                          <Text style={styles.empInitial}>{emp.name[0]}</Text>
                        </View>
                        <Text style={styles.empName}>{emp.name}</Text>
                      </View>
                      <TextInput
                        style={styles.empInput}
                        value={distributions[key] || ''}
                        onChangeText={(v) => setDistributions(prev => ({ ...prev, [key]: v }))}
                        placeholder="0"
                        placeholderTextColor={Colors.textDisabled}
                        keyboardType="numeric"
                        data-testid={`dist-input-${key}`}
                      />
                    </View>
                  );
                })}

                {/* Save Button */}
                <TouchableOpacity
                  style={[styles.saveBtn, saving && styles.saveBtnDisabled]}
                  onPress={() => handleDistribute(st)}
                  disabled={saving}
                  data-testid={`distribute-btn-${st.store_target_id}`}
                >
                  {saving ? (
                    <ActivityIndicator color="#fff" size="small" />
                  ) : (
                    <>
                      <Ionicons name="checkmark-circle" size={18} color={Colors.textPrimary} />
                      <Text style={styles.saveBtnText}>
                        {isFullyDistributed ? 'Update Distribution' : 'Distribute Targets'}
                      </Text>
                    </>
                  )}
                </TouchableOpacity>
              </View>
            );
          })
        ) : selectedForm ? (
          <View style={styles.emptyState}>
            <Ionicons name="locate-outline" size={24} color={Colors.textDisabled} />
            <Text style={styles.emptyTitle}>No Store Targets Set</Text>
            <Text style={styles.emptySubtitle}>
              HR hasn't set any targets for your store for this period yet.
            </Text>
          </View>
        ) : (
          <View style={styles.emptyState}>
            <Ionicons name="document-outline" size={24} color={Colors.textDisabled} />
            <Text style={styles.emptyTitle}>Select a Form</Text>
            <Text style={styles.emptySubtitle}>Choose a form to view and distribute targets.</Text>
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
  chip: {
    paddingHorizontal: 16, paddingVertical: 10, borderRadius: 20, marginRight: 8,
    backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border,
  },
  chipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipText: { fontSize: 13, color: Colors.textSecondary, fontWeight: '500' },
  chipTextActive: { color: Colors.textPrimary },
  periodRow: { flexDirection: 'row', alignItems: 'center', marginBottom: 16, gap: 12 },
  monthChip: {
    paddingHorizontal: 10, paddingVertical: 7, borderRadius: 14, marginRight: 4,
    backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border,
  },
  monthChipText: { fontSize: 11, color: Colors.textSecondary, fontWeight: '500' },
  yearRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  yearBtn: {
    width: 28, height: 28, borderRadius: 14, alignItems: 'center', justifyContent: 'center',
    backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border,
  },
  yearText: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  targetCard: {
    backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 16, marginBottom: 16,
    borderWidth: 1, borderColor: Colors.border,
  },
  targetHeader: { flexDirection: 'row', justifyContent: 'space-between', marginBottom: 12 },
  targetTitle: { fontSize: 15, fontWeight: '600', color: Colors.textPrimary, marginBottom: 6 },
  metaRow: { flexDirection: 'row', gap: 6 },
  tag: {
    paddingHorizontal: 8, paddingVertical: 3, borderRadius: 10,
    backgroundColor: Colors.primary + '15',
  },
  tagText: { fontSize: 11, fontWeight: '600', color: Colors.primary },
  storeTargetBadge: {
    alignItems: 'center', paddingHorizontal: 12, paddingVertical: 8, borderRadius: 10,
    backgroundColor: Colors.primary + '10',
  },
  storeTargetLabel: { fontSize: 10, color: Colors.textSecondary, fontWeight: '500' },
  storeTargetValue: { fontSize: 20, fontWeight: '800', color: Colors.primary },
  storeTargetUnit: { fontSize: 10, color: Colors.textSecondary },
  progressSection: { marginBottom: 12 },
  progressBar: {
    height: 6, borderRadius: 3, backgroundColor: Colors.border, overflow: 'hidden',
  },
  progressFill: {
    height: '100%', borderRadius: 3, backgroundColor: Colors.success,
  },
  progressLabels: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 4 },
  progressText: { fontSize: 11, color: Colors.textSecondary },
  splitBtn: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6,
    paddingVertical: 8, marginBottom: 8, borderRadius: 8,
    backgroundColor: Colors.primary + '10', borderWidth: 1, borderColor: Colors.primary + '30',
  },
  splitBtnText: { fontSize: 13, color: Colors.primary, fontWeight: '600' },
  empRow: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    paddingVertical: 10, borderTopWidth: 1, borderTopColor: Colors.border,
  },
  empInfo: { flexDirection: 'row', alignItems: 'center', gap: 10, flex: 1 },
  empAvatar: {
    width: 32, height: 32, borderRadius: 16, backgroundColor: Colors.primary + '20',
    alignItems: 'center', justifyContent: 'center',
  },
  empInitial: { fontSize: 14, fontWeight: '700', color: Colors.primary },
  empName: { fontSize: 14, color: Colors.textPrimary, fontWeight: '500' },
  empInput: {
    width: 100, height: 38, borderRadius: 8, borderWidth: 1, borderColor: Colors.border,
    paddingHorizontal: 10, fontSize: 14, color: Colors.textPrimary, textAlign: 'right',
    backgroundColor: Colors.background,
  },
  saveBtn: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8,
    backgroundColor: Colors.primary, borderRadius: 10, paddingVertical: 12, marginTop: 12,
  },
  saveBtnDisabled: { opacity: 0.6 },
  saveBtnText: { color: Colors.textPrimary, fontSize: 14, fontWeight: '600' },
  emptyState: { alignItems: 'center', paddingVertical: 40 },
  emptyTitle: { fontSize: 16, fontWeight: '600', color: Colors.textPrimary, marginTop: 12 },
  emptySubtitle: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center', marginTop: 6, maxWidth: 280 },
});
