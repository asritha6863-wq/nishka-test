import React, { useState, useEffect, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useLocalSearchParams } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';
import { api } from '../../services/api';
import { BackButton } from '../../components/BackButton';
import { Ionicons } from '@expo/vector-icons';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

interface Branch { branch_id: string; name: string; }
interface TeamEmployee {
  employee_id: string;
  employee_name: string;
  designation: string;
  current_gp_target: number;
  current_sales_target: number;
  history_gp: number;
}

const fmt = (n: number) => Math.round(n || 0).toLocaleString();

// Largest-remainder rounding so allocations sum exactly to `total`.
function balancedSplit(weights: number[], total: number): number[] {
  const sum = weights.reduce((a, b) => a + Math.max(0, b), 0);
  let out: number[];
  if (sum <= 0) {
    const base = weights.length ? Math.round(total / weights.length) : 0;
    out = weights.map(() => base);
  } else {
    out = weights.map((w) => Math.round((Math.max(0, w) / sum) * total));
  }
  const diff = Math.round(total - out.reduce((a, b) => a + b, 0));
  if (diff !== 0 && out.length) {
    let topIdx = 0;
    out.forEach((v, i) => { if (v > out[topIdx]) topIdx = i; });
    out[topIdx] += diff;
  }
  return out;
}

export default function DistributeGP() {
  const params = useLocalSearchParams<{ branch?: string; month?: string; year?: string }>();
  const user = useAuthStore((s) => s.user);

  const [branches, setBranches] = useState<Branch[]>([]);
  const [branch, setBranch] = useState<string>((params.branch as string) || '');
  const [month, setMonth] = useState<number>(params.month ? parseInt(params.month as string) : new Date().getMonth() + 1);
  const [year, setYear] = useState<number>(params.year ? parseInt(params.year as string) : new Date().getFullYear());
  const [branchGp, setBranchGp] = useState<number>(0);
  const [gpSource, setGpSource] = useState<string>('none');
  const [employees, setEmployees] = useState<TeamEmployee[]>([]);
  const [alloc, setAlloc] = useState<Record<string, number>>({});
  const [rationale, setRationale] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [aiLoading, setAiLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ type: 'success' | 'error' | 'info'; text: string } | null>(null);

  const flash = (type: 'success' | 'error' | 'info', text: string, ms = 4000) => {
    setMessage({ type, text });
    setTimeout(() => setMessage(null), ms);
  };

  useEffect(() => {
    // pt.488 — a scoped director sees only their stores (Assigned Branches ∪ directed)
    Promise.all([
      api.get('/branches'),
      api.get(`/branches/my-scope?employee_id=${encodeURIComponent(user?.employee_id || '')}`).catch(() => ({ data: null })),
    ]).then(([r, sc]) => {
      const scope: string[] | null = sc.data && !sc.data.global ? (sc.data.branches || []) : null;
      const list = (r.data || []).filter((b: any) => !scope || scope.includes(String(b.branch_id || '').toUpperCase()));
      setBranches(list);
      if (!branch && scope && list.length) setBranch((list.find((b: any) => b.branch_id === user?.branch_id) || list[0]).branch_id);
    }).catch(() => {});
  }, [user?.employee_id]);

  const loadTeam = useCallback(async () => {
    if (!branch) return;
    setLoading(true);
    setRationale({});
    try {
      const r = await api.get(`/gp-distribution/team?branch=${encodeURIComponent(branch)}&month=${month}&year=${year}&history_months=3`);
      const emps: TeamEmployee[] = r.data?.employees || [];
      setEmployees(emps);
      setBranchGp(r.data?.branch_gp_target || 0);
      setGpSource(r.data?.branch_gp_target_source || 'none');
      const a: Record<string, number> = {};
      emps.forEach((e) => { a[e.employee_id] = e.current_gp_target || 0; });
      setAlloc(a);
    } catch (e: any) {
      flash('error', e.response?.data?.detail || 'Failed to load team');
      setEmployees([]);
    } finally {
      setLoading(false);
    }
  }, [branch, month, year]);

  useEffect(() => { loadTeam(); }, [loadTeam]);

  const totalAllocated = Object.values(alloc).reduce((a, b) => a + (b || 0), 0);
  const remaining = Math.round(branchGp - totalAllocated);
  const balanced = branchGp > 0 && Math.abs(remaining) < 1;

  const applySplit = (weights: number[]) => {
    const values = balancedSplit(weights, branchGp);
    const a: Record<string, number> = {};
    employees.forEach((e, i) => { a[e.employee_id] = values[i]; });
    setAlloc(a);
    setRationale({});
  };

  const smartSplit = () => {
    if (branchGp <= 0) return flash('error', 'Set a branch GP target first');
    applySplit(employees.map((e) => e.history_gp));
    flash('info', 'Split by last 3-month GP contribution', 2500);
  };

  const equalSplit = () => {
    if (branchGp <= 0) return flash('error', 'Set a branch GP target first');
    applySplit(employees.map(() => 1));
    flash('info', 'Split equally across the team', 2500);
  };

  const aiRefine = async () => {
    if (branchGp <= 0) return flash('error', 'Set a branch GP target first');
    if (!employees.length) return;
    setAiLoading(true);
    try {
      const r = await api.post('/gp-distribution/ai-refine', {
        branch, month, year, branch_gp_target: branchGp,
        employees: employees.map((e) => ({ employee_name: e.employee_name, designation: e.designation, history_gp: e.history_gp })),
      });
      const a: Record<string, number> = {};
      const rat: Record<string, string> = {};
      (r.data?.suggestions || []).forEach((s: any) => {
        const emp = employees.find((e) => e.employee_name === s.employee_name);
        if (emp) { a[emp.employee_id] = Math.round(s.gp_target || 0); rat[emp.employee_id] = s.rationale || ''; }
      });
      employees.forEach((e) => { if (a[e.employee_id] === undefined) a[e.employee_id] = 0; });
      setAlloc(a);
      setRationale(rat);
      flash(r.data?.source === 'ai' ? 'success' : 'info', r.data?.source === 'ai' ? 'AI suggested a split — review & save' : (r.data?.note || 'Used proportional split'));
    } catch (e: any) {
      flash('error', e.response?.data?.detail || 'AI refine failed');
    } finally {
      setAiLoading(false);
    }
  };

  const save = async () => {
    if (!balanced) return flash('error', `Total must equal branch GP. ${remaining > 0 ? `AED ${fmt(remaining)} left to allocate` : `AED ${fmt(-remaining)} over budget`}`);
    setSaving(true);
    try {
      const payload = employees.map((e) => ({
        employee_name: e.employee_name,
        branch,
        month, year,
        gp_target_amount: alloc[e.employee_id] || 0,
        target_amount: e.current_sales_target || 0,
      }));
      const r = await api.post(`/sales-dashboard/targets/employee/bulk?assigned_by=${encodeURIComponent(user?.employee_id || 'SYSTEM')}`, payload);
      const locked = r.data?.skipped_count || 0;
      flash('success', `Saved GP targets for ${r.data?.updated || 0} team members${locked ? ` (${locked} skipped — branch lock)` : ''}`);
    } catch (e: any) {
      flash('error', e.response?.data?.detail || 'Failed to save');
    } finally {
      setSaving(false);
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton testID="back-button" />
        <Text style={styles.headerTitle}>Distribute GP to Team</Text>
        <View style={{ width: 40 }} />
      </View>

      {message && (
        <View style={[styles.messageBar, message.type === 'success' ? styles.successBar : message.type === 'error' ? styles.errorBar : styles.infoBar]}>
          <Text style={styles.messageText} testID="distribute-gp-message">{message.text}</Text>
        </View>
      )}

      <ScrollView style={styles.content} showsVerticalScrollIndicator={false}>
        {/* Branch picker */}
        <Text style={styles.fieldLabel}>Branch</Text>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 14 }}>
          {branches.map((b) => (
            <TouchableOpacity
              key={b.branch_id}
              style={[styles.chip, branch === b.branch_id && styles.chipActive]}
              onPress={() => setBranch(b.branch_id)}
              testID={`branch-chip-${b.branch_id}`}
            >
              <Text style={[styles.chipText, branch === b.branch_id && styles.chipTextActive]} numberOfLines={1}>{b.name}</Text>
            </TouchableOpacity>
          ))}
        </ScrollView>

        {/* Month / Year */}
        <View style={styles.periodRow}>
          <View style={{ flex: 1 }}>
            <Text style={styles.fieldLabel}>Month</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false}>
              {MONTHS.map((m, i) => (
                <TouchableOpacity key={i} style={[styles.monthChip, month === i + 1 && styles.chipActive]} onPress={() => setMonth(i + 1)}>
                  <Text style={[styles.monthChipText, month === i + 1 && styles.chipTextActive]}>{m}</Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
          </View>
          <View style={styles.yearRow}>
            <TouchableOpacity style={styles.yearBtn} onPress={() => setYear(year - 1)}><Text style={{ color: Colors.textPrimary }}>◀</Text></TouchableOpacity>
            <Text style={styles.yearText}>{year}</Text>
            <TouchableOpacity style={styles.yearBtn} onPress={() => setYear(year + 1)}><Text style={{ color: Colors.textPrimary }}>▶</Text></TouchableOpacity>
          </View>
        </View>

        {!branch ? (
          <View style={styles.emptyState}>
            <Ionicons name="git-branch-outline" size={44} color={Colors.textSecondary} />
            <Text style={styles.emptyTitle}>Pick a branch to start</Text>
          </View>
        ) : loading ? (
          <View style={{ paddingVertical: 40 }}><ActivityIndicator size="large" color={Colors.primary} /></View>
        ) : (
          <>
            {/* Branch GP target */}
            <View style={styles.gpCard}>
              <View style={{ flex: 1 }}>
                <Text style={styles.gpLabel}>Branch GP Target (AED)</Text>
                <Text style={styles.gpHint}>
                  {gpSource === 'hr_store_targets' ? 'Auto-filled from Store Sales Targets — editable' : 'No HR target set — enter the branch GP'}
                </Text>
              </View>
              <TextInput
                style={styles.gpInput}
                testID="branch-gp-input"
                value={branchGp ? String(branchGp) : ''}
                onChangeText={(v) => setBranchGp(parseFloat(v) || 0)}
                placeholder="0"
                keyboardType="numeric"
                placeholderTextColor={Colors.textSecondary}
              />
            </View>

            {/* Remaining bar */}
            <View style={[styles.remainBar, balanced ? styles.remainOk : remaining < 0 ? styles.remainOver : styles.remainUnder]}>
              <Text style={styles.remainText} testID="remaining-text">
                {balanced ? 'Balanced — allocations match branch GP' : remaining > 0 ? `AED ${fmt(remaining)} left to allocate` : `AED ${fmt(-remaining)} over budget`}
              </Text>
              <Text style={styles.remainTotal}>Allocated AED {fmt(totalAllocated)} / {fmt(branchGp)}</Text>
            </View>

            {/* Split buttons */}
            <View style={styles.splitRow}>
              <TouchableOpacity style={styles.splitBtn} onPress={smartSplit} testID="smart-split-btn">
                <Ionicons name="bar-chart-outline" size={16} color={Colors.primary} />
                <Text style={styles.splitBtnText}>Smart split</Text>
              </TouchableOpacity>
              <TouchableOpacity style={styles.splitBtn} onPress={equalSplit} testID="equal-split-btn">
                <Ionicons name="reorder-four-outline" size={16} color={Colors.primary} />
                <Text style={styles.splitBtnText}>Equal</Text>
              </TouchableOpacity>
              <TouchableOpacity style={[styles.splitBtn, styles.aiBtn]} onPress={aiRefine} disabled={aiLoading} testID="ai-refine-btn">
                {aiLoading ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="sparkles-outline" size={16} color="#fff" />}
                <Text style={[styles.splitBtnText, { color: '#fff' }]}>AI refine</Text>
              </TouchableOpacity>
            </View>

            {employees.length === 0 ? (
              <View style={styles.emptyState}>
                <Ionicons name="people-outline" size={44} color={Colors.textSecondary} />
                <Text style={styles.emptyTitle}>No active employees in this branch</Text>
              </View>
            ) : (
              employees.map((e) => (
                <View key={e.employee_id} style={styles.empRow}>
                  <View style={{ flex: 1, paddingRight: 8 }}>
                    <Text style={styles.empName} numberOfLines={1}>{e.employee_name}</Text>
                    <Text style={styles.empMeta} numberOfLines={1}>
                      {e.designation || 'Staff'} · 3mo GP AED {fmt(e.history_gp)}
                    </Text>
                    {!!rationale[e.employee_id] && (
                      <Text style={styles.empRationale} numberOfLines={2}>AI: {rationale[e.employee_id]}</Text>
                    )}
                  </View>
                  <TextInput
                    style={styles.empInput}
                    testID={`gp-alloc-input-${e.employee_id}`}
                    value={alloc[e.employee_id] ? String(alloc[e.employee_id]) : ''}
                    onChangeText={(v) => setAlloc((prev) => ({ ...prev, [e.employee_id]: parseFloat(v) || 0 }))}
                    placeholder="0"
                    keyboardType="numeric"
                    placeholderTextColor={Colors.textSecondary}
                  />
                </View>
              ))
            )}

            <TouchableOpacity
              style={[styles.saveBtn, (!balanced || saving) && styles.saveBtnDisabled]}
              onPress={save}
              disabled={!balanced || saving}
              testID="save-distribution-btn"
            >
              {saving ? <ActivityIndicator size="small" color="#fff" /> : (
                <>
                  <Ionicons name="save-outline" size={18} color="#fff" />
                  <Text style={styles.saveBtnText}>Save Team GP Targets</Text>
                </>
              )}
            </TouchableOpacity>
          </>
        )}
        <View style={{ height: 50 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    paddingHorizontal: 16, paddingVertical: 12, backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1, borderBottomColor: Colors.border,
  },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  content: { flex: 1, padding: 16 },
  messageBar: { flexDirection: 'row', alignItems: 'center', gap: 8, padding: 12, marginHorizontal: 16, marginTop: 8, borderRadius: 8 },
  successBar: { backgroundColor: '#10b981' },
  errorBar: { backgroundColor: '#ef4444' },
  infoBar: { backgroundColor: Colors.primary },
  messageText: { color: '#fff', fontSize: 14, fontWeight: '500', flex: 1 },
  fieldLabel: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary, marginBottom: 8 },
  chip: { paddingHorizontal: 14, paddingVertical: 8, borderRadius: 18, marginRight: 8, backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, maxWidth: 180 },
  chipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipText: { fontSize: 13, color: Colors.textSecondary, fontWeight: '500' },
  chipTextActive: { color: '#fff' },
  periodRow: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between', marginBottom: 16, gap: 16 },
  monthChip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 16, marginRight: 8, backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border },
  monthChipText: { fontSize: 12, color: Colors.textSecondary, fontWeight: '500' },
  yearRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, marginTop: 24 },
  yearBtn: { width: 32, height: 32, borderRadius: 16, alignItems: 'center', justifyContent: 'center', backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border },
  yearText: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  gpCard: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 16, borderWidth: 1, borderColor: Colors.border, marginBottom: 12 },
  gpLabel: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  gpHint: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
  gpInput: { width: 140, height: 42, borderRadius: 8, borderWidth: 1, borderColor: Colors.primary, paddingHorizontal: 10, fontSize: 16, fontWeight: '700', color: Colors.textPrimary, textAlign: 'right', backgroundColor: Colors.background },
  remainBar: { borderRadius: 10, padding: 12, marginBottom: 14 },
  remainOk: { backgroundColor: '#10b98122', borderWidth: 1, borderColor: '#10b981' },
  remainUnder: { backgroundColor: '#f59e0b22', borderWidth: 1, borderColor: '#f59e0b' },
  remainOver: { backgroundColor: '#ef444422', borderWidth: 1, borderColor: '#ef4444' },
  remainText: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  remainTotal: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  splitRow: { flexDirection: 'row', gap: 8, marginBottom: 14 },
  splitBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, paddingVertical: 10, borderRadius: 10, backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.primary },
  splitBtnText: { fontSize: 13, fontWeight: '600', color: Colors.primary },
  aiBtn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  empRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', backgroundColor: Colors.cardBackground, borderRadius: 10, padding: 12, marginBottom: 8, borderWidth: 1, borderColor: Colors.border },
  empName: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary },
  empMeta: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
  empRationale: { fontSize: 11, color: Colors.primary, marginTop: 4, fontStyle: 'italic' },
  empInput: { width: 120, height: 40, borderRadius: 8, borderWidth: 1, borderColor: Colors.border, paddingHorizontal: 10, fontSize: 14, color: Colors.textPrimary, textAlign: 'right', backgroundColor: Colors.background },
  saveBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: Colors.primary, borderRadius: 12, paddingVertical: 14, marginTop: 8 },
  saveBtnDisabled: { opacity: 0.5 },
  saveBtnText: { color: '#fff', fontSize: 16, fontWeight: '700' },
  emptyState: { alignItems: 'center', paddingVertical: 40 },
  emptyTitle: { fontSize: 15, fontWeight: '600', color: Colors.textPrimary, marginTop: 12 },
});
