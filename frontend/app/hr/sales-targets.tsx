import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  Alert,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';
import { api } from '../../services/api';

import { BackButton } from '../../components/BackButton';
import { Ionicons } from '@expo/vector-icons';

// Sales target categories — directors set a SINGLE Gross Profit (GP) target per
// branch, which they then distribute to their teams. (Previously Gold/Diamond/
// Silver/Scheme/New-Customers/Repairs — simplified per user request.)
const TARGET_CATEGORIES = [
  { key: 'gp', label: 'Gross Profit (GP)', unit: 'AED', icon: 'trending-up' },
];

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

interface Branch {
  branch_id: string;
  name: string;
}

interface SalesTarget {
  branch_id: string;
  branch_name: string;
  category: string;
  target: number;
  achieved?: number;
}

export default function SalesTargets() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [selectedMonth, setSelectedMonth] = useState(new Date().getMonth() + 1);
  const [selectedYear, setSelectedYear] = useState(new Date().getFullYear());
  const [targets, setTargets] = useState<Record<string, Record<string, number>>>({});
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  useEffect(() => {
    loadData();
  }, [selectedMonth, selectedYear]);

  const loadData = async () => {
    setLoading(true);
    try {
      const [branchesRes, targetsRes] = await Promise.all([
        api.get('/branches'),
        api.get(`/sales-targets?month=${selectedMonth}&year=${selectedYear}`),
      ]);
      
      setBranches(branchesRes.data || []);
      
      // Convert targets array to nested object for easy editing
      const targetsMap: Record<string, Record<string, number>> = {};
      (targetsRes.data?.targets || []).forEach((t: any) => {
        if (!targetsMap[t.branch_id]) {
          targetsMap[t.branch_id] = {};
        }
        targetsMap[t.branch_id][t.category] = t.target || 0;
      });
      setTargets(targetsMap);
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
    }
  };

  const updateTarget = (branchId: string, category: string, value: string) => {
    const numValue = parseFloat(value) || 0;
    setTargets(prev => ({
      ...prev,
      [branchId]: {
        ...prev[branchId],
        [category]: numValue,
      },
    }));
  };

  const saveTargets = async () => {
    setSaving(true);
    try {
      // Convert targets object to array format for API
      const targetsList: any[] = [];
      Object.entries(targets).forEach(([branchId, categories]) => {
        const branch = branches.find(b => b.branch_id === branchId);
        Object.entries(categories).forEach(([category, target]) => {
          if (target > 0) {
            targetsList.push({
              branch_id: branchId,
              branch_name: branch?.name || branchId,
              category,
              target,
              month: selectedMonth,
              year: selectedYear,
            });
          }
        });
      });

      await api.post('/sales-targets', {
        month: selectedMonth,
        year: selectedYear,
        targets: targetsList,
      });

      setMessage({ type: 'success', text: 'Sales targets saved successfully!' });
      setTimeout(() => setMessage(null), 3000);
    } catch (error: any) {
      setMessage({ type: 'error', text: error.response?.data?.detail || 'Failed to save targets' });
      setTimeout(() => setMessage(null), 5000);
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading sales targets...</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <BackButton testID="back-button" />
        <Text style={styles.headerTitle}>Store Sales Targets</Text>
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
        {/* Info Box */}
        <View style={styles.infoBox}>
          <Text style={styles.infoText}>
            Set the monthly Gross Profit (GP) target for each branch. Directors then distribute this single GP target across their team members.
          </Text>
        </View>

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
                    {m}
                  </Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
          </View>
          <View style={styles.yearRow}>
            <TouchableOpacity style={styles.yearBtn} onPress={() => setSelectedYear(selectedYear - 1)}>
              <Text style={{ color: Colors.textPrimary }}>◀</Text>
            </TouchableOpacity>
            <Text style={styles.yearText}>{selectedYear}</Text>
            <TouchableOpacity style={styles.yearBtn} onPress={() => setSelectedYear(selectedYear + 1)}>
              <Text style={{ color: Colors.textPrimary }}>▶</Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* Target Categories Grid */}
        {branches.length === 0 ? (
          <View style={styles.emptyState}>
            <Ionicons name="storefront-outline" size={48} color={Colors.textPrimary} />
            <Text style={styles.emptyTitle}>No Branches Found</Text>
            <Text style={styles.emptySubtitle}>Add branches first to set sales targets</Text>
          </View>
        ) : (
          <>
            {TARGET_CATEGORIES.map((category) => (
              <View key={category.key} style={styles.categoryBlock}>
                <View style={styles.categoryHeader}>
                  <Ionicons name={category.icon} size={24} color={Colors.primary} />
                  <View>
                    <Text style={styles.categoryTitle}>{category.label}</Text>
                    <Text style={styles.categoryUnit}>Target in {category.unit}</Text>
                  </View>
                </View>
                
                {branches.map((branch) => (
                  <View key={branch.branch_id} style={styles.branchRow}>
                    <View style={styles.branchInfo}>
                      <Text style={styles.branchName}>{branch.name}</Text>
                    </View>
                    <View style={styles.inputWrap}>
                      <TextInput
                        style={styles.targetInput}
                        testID={`gp-target-input-${branch.branch_id}`}
                        value={targets[branch.branch_id]?.[category.key]?.toString() || ''}
                        onChangeText={(v) => updateTarget(branch.branch_id, category.key, v)}
                        placeholder="0"
                        keyboardType="numeric"
                        placeholderTextColor={Colors.textSecondary}
                      />
                      <Text style={styles.unitLabel}>{category.unit === 'AED' ? 'AED' : ''}</Text>
                    </View>
                  </View>
                ))}
              </View>
            ))}

            {/* Save Button */}
            <TouchableOpacity
              style={[styles.saveBtn, saving && styles.saveBtnDisabled]}
              onPress={saveTargets}
              disabled={saving}
              testID="save-gp-targets-btn"
            >
              {saving ? (
                <ActivityIndicator size="small" color={Colors.white} />
              ) : (
                <>
                  <Ionicons name="save-outline" size={18} color={Colors.textPrimary} />
                  <Text style={styles.saveBtnText}>Save Targets</Text>
                </>
              )}
            </TouchableOpacity>

            {/* Distribute GP to teams */}
            <TouchableOpacity
              style={styles.distributeBtn}
              onPress={() => router.push(`/director/distribute-gp?month=${selectedMonth}&year=${selectedYear}`)}
              testID="go-distribute-gp-btn"
            >
              <Ionicons name="people-outline" size={18} color={Colors.primary} />
              <Text style={styles.distributeBtnText}>Distribute GP to a Team →</Text>
            </TouchableOpacity>
          </>
        )}

        <View style={{ height: 40 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  loadingContainer: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  loadingText: { marginTop: 12, fontSize: 14, color: Colors.textSecondary },
  header: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    paddingHorizontal: 16, paddingVertical: 12, backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1, borderBottomColor: Colors.border,
  },
  backBtn: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center' },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  content: { flex: 1, padding: 16 },
  messageBar: {
    flexDirection: 'row', alignItems: 'center', gap: 8, padding: 12, marginHorizontal: 16, marginTop: 8, borderRadius: 8,
  },
  successBar: { backgroundColor: '#10b981' },
  errorBar: { backgroundColor: '#ef4444' },
  messageText: { color: '#fff', fontSize: 14, fontWeight: '500', flex: 1 },
  infoBox: {
    backgroundColor: Colors.primary + '10', borderRadius: 10, padding: 12, marginBottom: 16,
    borderLeftWidth: 3, borderLeftColor: Colors.primary,
  },
  infoText: { fontSize: 13, color: Colors.textSecondary, lineHeight: 18 },
  fieldLabel: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary, marginBottom: 8 },
  periodRow: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between', marginBottom: 20, gap: 16 },
  periodField: { flex: 1 },
  monthChip: {
    paddingHorizontal: 12, paddingVertical: 6, borderRadius: 16, marginRight: 8,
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
  categoryBlock: {
    backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 16, marginBottom: 16,
    borderWidth: 1, borderColor: Colors.border,
  },
  categoryHeader: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 12, paddingBottom: 12, borderBottomWidth: 1, borderBottomColor: Colors.border },
  categoryTitle: { fontSize: 16, fontWeight: '600', color: Colors.textPrimary },
  categoryUnit: { fontSize: 12, color: Colors.textSecondary },
  branchRow: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    paddingVertical: 10, borderTopWidth: 1, borderTopColor: Colors.border,
  },
  branchInfo: { flexDirection: 'row', alignItems: 'center', gap: 6, flex: 1 },
  branchName: { fontSize: 14, color: Colors.textPrimary, fontWeight: '500' },
  inputWrap: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  targetInput: {
    width: 120, height: 38, borderRadius: 8, borderWidth: 1, borderColor: Colors.border,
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
  distributeBtn: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8,
    backgroundColor: Colors.primary + '15', borderRadius: 12, paddingVertical: 13, marginTop: 10,
    borderWidth: 1, borderColor: Colors.primary,
  },
  distributeBtnText: { color: Colors.primary, fontSize: 15, fontWeight: '600' },
  emptyState: { alignItems: 'center', paddingVertical: 40 },
  emptyTitle: { fontSize: 16, fontWeight: '600', color: Colors.textPrimary, marginTop: 12 },
  emptySubtitle: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center', marginTop: 6, maxWidth: 280 },
});
