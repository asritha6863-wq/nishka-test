import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  RefreshControl,
  Platform,
  Share,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { formatDateTimeDDMMYYYY } from '../../utils/dateFormat';
import { DownloadOnly } from '../../components/DownloadOnly';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

// Roles permitted to view the target audit trail — mirrors the Set Sales
// Targets gate so anyone who can change a target can review the history.
const FALLBACK_ALLOWED_ROLES = ['director', 'coo', 'chairman', 'superadmin', 'md', 'hr'];

const fmtAED = (v: number | undefined | null): string => {
  const n = Number(v || 0);
  return n.toLocaleString('en-AE', { maximumFractionDigits: 0 });
};

interface Change {
  label: string;
  oldValue: number;
  newValue: number;
}

interface NormalizedEntry {
  key: string;
  employeeName: string;
  branch: string;
  month: number;
  year: number;
  changes: Change[];
  by: string;
  role: string;
  source: string;
  at: string;
}

// The `employee_target_audit` collection stores two document shapes:
//  A) manual bulk-save  → { field, old_value, new_value, changed_by_name, changed_by_role }
//  B) excel-upload path → { audit_id, field_sales_prev/new, field_gp_prev/new, source }
// Normalise both into a single render-friendly structure.
const normalizeEntry = (e: any, idx: number): NormalizedEntry => {
  const changes: Change[] = [];
  if (e.field !== undefined && e.field !== null) {
    changes.push({
      label: e.field === 'gp_target_amount' ? 'GP Target' : e.field === 'scheme_target_amount' ? 'Scheme Target' : 'Sales Target',
      oldValue: Number(e.old_value || 0),
      newValue: Number(e.new_value || 0),
    });
  } else {
    const sPrev = Number(e.field_sales_prev || 0);
    const sNew = Number(e.field_sales_new || 0);
    const gPrev = Number(e.field_gp_prev || 0);
    const gNew = Number(e.field_gp_new || 0);
    if (Math.abs(sPrev - sNew) > 0.01) {
      changes.push({ label: 'Sales Target', oldValue: sPrev, newValue: sNew });
    }
    if (Math.abs(gPrev - gNew) > 0.01) {
      changes.push({ label: 'GP Target', oldValue: gPrev, newValue: gNew });
    }
  }
  return {
    key: e.audit_id || `${e.employee_name}-${e.changed_at}-${e.field || ''}-${idx}`,
    employeeName: e.employee_name || '—',
    branch: e.branch || '—',
    month: Number(e.month || 0),
    year: Number(e.year || 0),
    changes,
    by: e.changed_by_name || e.changed_by || 'system',
    role: e.changed_by_role || '',
    source: e.source || (e.changed_by === 'excel-upload' ? 'excel-upload' : 'manual'),
    at: e.changed_at || '',
  };
};

export default function TargetAuditLog() {
  const user = useAuthStore((s) => s.user);
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const userRole = (user?.role || '').toLowerCase();
  const allowed =
    hasPermission('sales_targets', 'view') ||
    hasPermission('sales_dashboard', 'view') ||
    FALLBACK_ALLOWED_ROLES.includes(userRole);

  const now = new Date();
  const [year, setYear] = useState<number>(now.getFullYear());
  const [month, setMonth] = useState<number | null>(null); // null = all months
  const [branch, setBranch] = useState<string>('ALL');
  const [search, setSearch] = useState<string>('');
  const [fieldFilter, setFieldFilter] = useState<'all' | 'gp' | 'scheme' | 'sales'>('all');

  const [rawEntries, setRawEntries] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    if (!allowed) {
      setLoading(false);
      return;
    }
    try {
      const params = new URLSearchParams();
      params.append('limit', '500');
      if (year) params.append('year', String(year));
      if (month) params.append('month', String(month));
      const res = await api.get(`/sales-dashboard/targets/audit?${params.toString()}`);
      setRawEntries(res.data?.entries || []);
    } catch (e) {
      console.log('audit-log fetch error', e);
      setRawEntries([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [allowed, year, month]);

  useEffect(() => {
    setLoading(true);
    load();
  }, [load]);

  const normalized = useMemo(
    () => rawEntries.map((e, i) => normalizeEntry(e, i)),
    [rawEntries]
  );

  // Branch chips derived from the loaded set so the filter only offers
  // branches that actually have audit activity.
  const branchOptions = useMemo(() => {
    const set = new Set<string>();
    normalized.forEach((e) => { if (e.branch && e.branch !== '—') set.add(e.branch); });
    return ['ALL', ...Array.from(set).sort()];
  }, [normalized]);

  const filtered = useMemo(() => {
    const q = search.trim().toUpperCase();
    return normalized.filter((e) => {
      if (branch !== 'ALL' && e.branch !== branch) return false;
      if (q && !e.employeeName.toUpperCase().includes(q)) return false;
      if (fieldFilter !== 'all') {
        const wanted = fieldFilter === 'gp' ? 'GP Target' : fieldFilter === 'scheme' ? 'Scheme Target' : 'Sales Target';
        if (!e.changes.some((c) => c.label === wanted)) return false;
      }
      // Hide entries that ended up with no displayable change rows.
      return e.changes.length > 0;
    });
  }, [normalized, branch, search, fieldFilter]);

  // Export the currently-filtered audit entries to a CSV (one row per change).
  // Respects every active filter (year/month/branch/employee/field).
  const handleExport = () => {
    if (filtered.length === 0) {
      if (Platform.OS === 'web' && typeof window !== 'undefined') window.alert('Nothing to export for the current filter.');
      return;
    }
    const csvEscape = (v: any) => {
      const sv = String(v ?? '');
      return /[",\n]/.test(sv) ? `"${sv.replace(/"/g, '""')}"` : sv;
    };
    const rows: string[][] = [[
      'Employee', 'Branch', 'Period', 'Field', 'Old (AED)', 'New (AED)', 'Changed By', 'Role', 'Source', 'Changed At',
    ]];
    filtered.forEach((e) => {
      const period = e.month ? `${MONTHS[e.month - 1]} ${e.year}` : String(e.year);
      e.changes.forEach((c) => {
        rows.push([
          e.employeeName, e.branch, period, c.label,
          String(Math.round(c.oldValue)), String(Math.round(c.newValue)),
          e.by, e.role, e.source, formatDateTimeDDMMYYYY(e.at),
        ]);
      });
    });
    const csv = rows.map((r) => r.map(csvEscape).join(',')).join('\n');
    const d = new Date();
    const pad = (n: number) => String(n).padStart(2, '0');
    const stamp = `${pad(d.getDate())}-${pad(d.getMonth() + 1)}-${d.getFullYear()}`;
    const filename = `Target_Audit_Log_${stamp}.csv`;
    if (Platform.OS === 'web' && typeof document !== 'undefined') {
      const blob = new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } else {
      Share.share({ message: csv, title: filename }).catch(() => {});
    }
  };

  if (!allowed) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.header}>
          <BackButton />
          <Text style={styles.headerTitle}>Target Audit Log</Text>
          <View style={{ width: 40 }} />
        </View>
        <View style={styles.centerFill}>
          <Ionicons name="lock-closed" size={56} color={Colors.textSecondary} />
          <Text style={styles.deniedTitle}>Access Restricted</Text>
          <Text style={styles.deniedText}>
            Only Directors, COO, MD, Chairman, HR, or SuperAdmin can view the target audit trail.
          </Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>Target Audit Log</Text>
          <Text style={styles.headerSub}>Who changed which target, when</Text>
        </View>
        <DownloadOnly><TouchableOpacity
          style={[styles.exportBtn, filtered.length === 0 && { opacity: 0.4 }]}
          onPress={handleExport}
          disabled={filtered.length === 0}
          testID="audit-export-csv"
          data-testid="audit-export-csv"
        >
          <Ionicons name="download-outline" size={16} color={Colors.white} />
          <Text style={styles.exportBtnText}>CSV</Text>
        </TouchableOpacity></DownloadOnly>
      </View>

      {/* Filters */}
      <View style={styles.filters}>
        {/* Year stepper + Month dropdown row */}
        <View style={styles.filterRow}>
          <View style={styles.yearStepper}>
            <TouchableOpacity
              style={styles.stepBtn}
              onPress={() => setYear((y) => y - 1)}
              testID="audit-year-prev"
              data-testid="audit-year-prev"
            >
              <Ionicons name="chevron-back" size={18} color={Colors.primary} />
            </TouchableOpacity>
            <Text style={styles.yearText} testID="audit-year-label" data-testid="audit-year-label">{year}</Text>
            <TouchableOpacity
              style={styles.stepBtn}
              onPress={() => setYear((y) => Math.min(y + 1, now.getFullYear() + 1))}
              testID="audit-year-next"
              data-testid="audit-year-next"
            >
              <Ionicons name="chevron-forward" size={18} color={Colors.primary} />
            </TouchableOpacity>
          </View>
          <View style={styles.searchBox}>
            <Ionicons name="search" size={16} color={Colors.textSecondary} />
            <TextInput
              style={styles.searchInput}
              placeholder="Search employee…"
              placeholderTextColor={Colors.textDisabled}
              value={search}
              onChangeText={setSearch}
              testID="audit-search-input"
              data-testid="audit-search-input"
            />
            {search.length > 0 && (
              <TouchableOpacity onPress={() => setSearch('')} testID="audit-search-clear">
                <Ionicons name="close-circle" size={16} color={Colors.textSecondary} />
              </TouchableOpacity>
            )}
          </View>
        </View>

        {/* Month chips */}
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chipRow}>
          <Chip label="All months" active={month === null} onPress={() => setMonth(null)} testID="audit-month-all" />
          {MONTHS.map((m, i) => (
            <Chip key={m} label={m} active={month === i + 1} onPress={() => setMonth(i + 1)} testID={`audit-month-${i + 1}`} />
          ))}
        </ScrollView>

        {/* Branch chips */}
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chipRow}>
          {branchOptions.map((b) => (
            <Chip
              key={b}
              label={b === 'ALL' ? 'All branches' : b}
              active={branch === b}
              onPress={() => setBranch(b)}
              testID={`audit-branch-${b}`}
            />
          ))}
        </ScrollView>

        {/* Field-type segmented control */}
        <View style={styles.segment}>
          {(['all', 'gp', 'scheme', 'sales'] as const).map((f) => (
            <TouchableOpacity
              key={f}
              style={[styles.segmentBtn, fieldFilter === f && styles.segmentBtnActive]}
              onPress={() => setFieldFilter(f)}
              testID={`audit-field-${f}`}
              data-testid={`audit-field-${f}`}
            >
              <Text style={[styles.segmentText, fieldFilter === f && styles.segmentTextActive]}>
                {f === 'all' ? 'All fields' : f === 'gp' ? 'GP only' : f === 'scheme' ? 'Schemes only' : 'Sales only'}
              </Text>
            </TouchableOpacity>
          ))}
        </View>
      </View>

      {loading ? (
        <View style={styles.centerFill}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      ) : (
        <ScrollView
          style={{ flex: 1 }}
          contentContainerStyle={{ padding: 14, paddingBottom: 60 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}
        >
          <Text style={styles.countLabel} testID="audit-count-label">
            {filtered.length} change{filtered.length === 1 ? '' : 's'}
            {month ? ` · ${MONTHS[month - 1]} ${year}` : ` · ${year}`}
          </Text>

          {filtered.length === 0 ? (
            <View style={styles.emptyCard} testID="audit-empty">
              <Ionicons name="document-text-outline" size={42} color={Colors.textSecondary} />
              <Text style={styles.emptyText}>No target changes recorded for this filter.</Text>
            </View>
          ) : (
            filtered.map((e) => (
              <View key={e.key} style={styles.card} testID="audit-entry-card">
                <View style={styles.cardHead}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.empName} numberOfLines={1}>{e.employeeName}</Text>
                    <View style={styles.metaRow}>
                      <View style={styles.branchChip}>
                        <Text style={styles.branchChipText}>{e.branch}</Text>
                      </View>
                      <Text style={styles.periodText}>{e.month ? `${MONTHS[e.month - 1]} ${e.year}` : e.year}</Text>
                    </View>
                  </View>
                  <View
                    style={[
                      styles.sourceBadge,
                      e.source === 'excel-upload' ? styles.sourceExcel : styles.sourceManual,
                    ]}
                  >
                    <Ionicons
                      name={e.source === 'excel-upload' ? 'cloud-upload-outline' : 'create-outline'}
                      size={11}
                      color={e.source === 'excel-upload' ? Colors.info : Colors.primary}
                    />
                    <Text
                      style={[
                        styles.sourceText,
                        { color: e.source === 'excel-upload' ? Colors.info : Colors.primary },
                      ]}
                    >
                      {e.source === 'excel-upload' ? 'Excel' : 'Manual'}
                    </Text>
                  </View>
                </View>

                {e.changes.map((c, ci) => (
                  <View key={ci} style={styles.changeRow}>
                    <Text style={styles.changeLabel}>{c.label}</Text>
                    <View style={styles.changeValues}>
                      <Text style={styles.oldVal}>AED {fmtAED(c.oldValue)}</Text>
                      <Ionicons name="arrow-forward" size={11} color={Colors.textSecondary} />
                      <Text style={[styles.newVal, c.newValue >= c.oldValue ? styles.up : styles.down]}>
                        AED {fmtAED(c.newValue)}
                      </Text>
                    </View>
                  </View>
                ))}

                <View style={styles.cardFoot}>
                  <Ionicons name="person-circle-outline" size={13} color={Colors.textSecondary} />
                  <Text style={styles.footText}>
                    {e.by}{e.role ? ` (${e.role})` : ''} · {formatDateTimeDDMMYYYY(e.at)}
                  </Text>
                </View>
              </View>
            ))
          )}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const Chip = ({
  label,
  active,
  onPress,
  testID,
}: {
  label: string;
  active: boolean;
  onPress: () => void;
  testID?: string;
}) => (
  <TouchableOpacity
    style={[styles.chip, active && styles.chipActive]}
    onPress={onPress}
    testID={testID}
    data-testid={testID}
  >
    <Text style={[styles.chipText, active && styles.chipTextActive]}>{label}</Text>
  </TouchableOpacity>
);

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 14,
    paddingVertical: 12,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    gap: 8,
  },
  headerTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  headerSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  exportBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: Colors.primary,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 10,
  },
  exportBtnText: { color: Colors.white, fontWeight: '700', fontSize: 12 },
  centerFill: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 24 },
  deniedTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary, marginTop: 14 },
  deniedText: { fontSize: 13, color: Colors.textSecondary, marginTop: 6, textAlign: 'center' },

  filters: {
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    paddingVertical: 10,
    gap: 8,
  },
  filterRow: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 14, gap: 10 },
  yearStepper: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.background,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  stepBtn: { paddingHorizontal: 8, paddingVertical: 8 },
  yearText: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary, minWidth: 44, textAlign: 'center' },
  searchBox: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.background,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: Colors.border,
    paddingHorizontal: 10,
    gap: 6,
  },
  searchInput: { flex: 1, paddingVertical: 8, fontSize: 13, color: Colors.textPrimary },
  chipRow: { paddingHorizontal: 14, gap: 8 },
  chip: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 16,
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  chipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipText: { fontSize: 12, color: Colors.textSecondary, fontWeight: '500' },
  chipTextActive: { color: Colors.white, fontWeight: '700' },
  segment: {
    flexDirection: 'row',
    marginHorizontal: 14,
    backgroundColor: Colors.background,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: Colors.border,
    padding: 3,
    gap: 3,
  },
  segmentBtn: { flex: 1, paddingVertical: 7, borderRadius: 8, alignItems: 'center' },
  segmentBtnActive: { backgroundColor: Colors.cardBackground, shadowColor: Colors.primaryDark, shadowOpacity: 0.08, shadowRadius: 3, shadowOffset: { width: 0, height: 1 }, elevation: 1 },
  segmentText: { fontSize: 12, color: Colors.textSecondary, fontWeight: '600' },
  segmentTextActive: { color: Colors.primary, fontWeight: '700' },

  countLabel: { fontSize: 12, color: Colors.textSecondary, fontWeight: '600', marginBottom: 10 },
  emptyCard: { alignItems: 'center', padding: 40, gap: 10 },
  emptyText: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center' },

  card: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: Colors.border,
    padding: 14,
    marginBottom: 10,
  },
  cardHead: { flexDirection: 'row', alignItems: 'flex-start', gap: 8 },
  empName: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  metaRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 4 },
  branchChip: { backgroundColor: Colors.primaryLighter, paddingHorizontal: 8, paddingVertical: 2, borderRadius: 6 },
  branchChipText: { fontSize: 10, fontWeight: '700', color: Colors.primaryDark },
  periodText: { fontSize: 11, color: Colors.textSecondary },
  sourceBadge: { flexDirection: 'row', alignItems: 'center', gap: 3, paddingHorizontal: 8, paddingVertical: 4, borderRadius: 8 },
  sourceExcel: { backgroundColor: '#2196F320' },
  sourceManual: { backgroundColor: Colors.primaryLighter },
  sourceText: { fontSize: 10, fontWeight: '700' },

  changeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: 10,
    paddingTop: 8,
    borderTopWidth: 1,
    borderTopColor: Colors.background,
  },
  changeLabel: { fontSize: 12, fontWeight: '600', color: Colors.textPrimary },
  changeValues: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  oldVal: { fontSize: 12, color: Colors.textSecondary, textDecorationLine: 'line-through' },
  newVal: { fontSize: 13, fontWeight: '700' },
  up: { color: Colors.success },
  down: { color: Colors.error },

  cardFoot: { flexDirection: 'row', alignItems: 'center', gap: 5, marginTop: 10 },
  footText: { fontSize: 11, color: Colors.textSecondary },
});
