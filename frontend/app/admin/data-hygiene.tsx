import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  Platform,
  ActivityIndicator,
  Alert,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';
import { api } from '../../services/api';
import { BackButton } from '../../components/BackButton';
import { Ionicons } from '@expo/vector-icons';

interface Issue {
  key: string;
  label: string;
  severity: 'error' | 'warning' | 'info';
  count: number;
  items: any[];
  hint: string;
}
interface Report {
  generated_at: string;
  healthy: boolean;
  total_issues: number;
  branch_count: number;
  issues: Issue[];
}

const SEV: Record<string, { color: string; bg: string; icon: any; label: string }> = {
  error: { color: '#DC2626', bg: '#FEE2E2', icon: 'alert-circle', label: 'Needs fixing' },
  warning: { color: '#B45309', bg: '#FEF3C7', icon: 'warning', label: 'Review' },
  info: { color: '#1D4ED8', bg: '#DBEAFE', icon: 'information-circle', label: 'Info' },
};

function renderItem(item: any): string {
  if (item == null) return '';
  if (typeof item === 'string') return item;
  if (item.a && item.b) return `${item.a}  ↔  ${item.b}${item.reason ? `  (${item.reason})` : ''}`;
  if (item.name && item.code) return `${item.name}   ·   code: ${item.code}`;
  if (item.employee_id || item.role || item.branch_id) {
    const id = item.employee_id ? ` [${item.employee_id}]` : '';
    const br = item.branch_id ? `  →  ${item.branch_id}` : '';
    const role = item.role ? `  ·  ${item.role}` : '';
    return `${item.name || '(no name)'}${id}${br}${role}`;
  }
  if (item.name) return item.name;
  return JSON.stringify(item);
}

export default function DataHygiene() {
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const [report, setReport] = useState<Report | null>(null);
  const [loading, setLoading] = useState(true);
  const [cleaning, setCleaning] = useState(false);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  const hasAccess = user?.role === 'superadmin';

  useEffect(() => {
    if (hasAccess) loadReport();
  }, []);

  const loadReport = async () => {
    setLoading(true);
    try {
      const res = await api.get('/admin/data-hygiene');
      setReport(res.data);
    } catch (e) {
      console.error('data-hygiene load error', e);
    } finally {
      setLoading(false);
    }
  };

  const cleanTestData = async () => {
    const ok =
      Platform.OS === 'web'
        ? window.confirm('Remove all leftover TEST data (TEST_IMP_* users and TEST_ draft forms)? This only touches automated-test rows, never real staff.')
        : await new Promise<boolean>((resolve) =>
            Alert.alert('Clean test data', 'Remove all leftover TEST data? This only touches automated-test rows.', [
              { text: 'Cancel', style: 'cancel', onPress: () => resolve(false) },
              { text: 'Remove', style: 'destructive', onPress: () => resolve(true) },
            ]),
          );
    if (!ok) return;
    setCleaning(true);
    try {
      const res = await api.post('/admin/data-hygiene/cleanup-test-data', { confirm: true });
      const msg = res.data?.message || 'Cleanup complete.';
      Platform.OS === 'web' ? window.alert(msg) : Alert.alert('Done', msg);
      await loadReport();
    } catch (e: any) {
      const m = e?.response?.data?.detail || 'Cleanup failed.';
      Platform.OS === 'web' ? window.alert(m) : Alert.alert('Error', m);
    } finally {
      setCleaning(false);
    }
  };

  if (!hasAccess) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.accessDenied}>
          <Ionicons name="lock-closed-outline" size={28} color={Colors.error} />
          <Text style={styles.accessTitle}>Access Denied</Text>
          <Text style={styles.accessText}>Only Super Admin can view Data Hygiene.</Text>
          <TouchableOpacity style={styles.backBtn} onPress={() => router.replace('/admin')}>
            <Text style={styles.backBtnText}>Go Back</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  const hasTestData = report?.issues.some((i) => i.key === 'leftover_test_data');

  return (
    <SafeAreaView style={styles.container} data-testid="data-hygiene-screen">
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <BackButton onPress={() => router.replace('/admin')} />
          <View>
            <Text style={styles.headerTitle}>Data Hygiene</Text>
            <Text style={styles.headerSubtitle}>Branch & employee integrity check</Text>
          </View>
        </View>
        <TouchableOpacity style={styles.rescanBtn} onPress={loadReport} data-testid="rescan-button">
          <Ionicons name="refresh" size={18} color={Colors.white} />
          <Text style={styles.rescanText}>Rescan</Text>
        </TouchableOpacity>
      </View>

      <ScrollView style={styles.content} showsVerticalScrollIndicator={false}>
        {loading ? (
          <View style={styles.center}>
            <ActivityIndicator size="large" color={Colors.primary} />
            <Text style={styles.muted}>Scanning your data…</Text>
          </View>
        ) : report ? (
          <>
            {/* Summary banner */}
            {report.healthy ? (
              <View style={[styles.banner, { backgroundColor: '#D1FAE5' }]} data-testid="healthy-banner">
                <Ionicons name="checkmark-circle" size={26} color="#059669" />
                <View style={{ flex: 1 }}>
                  <Text style={[styles.bannerTitle, { color: '#065F46' }]}>All clean</Text>
                  <Text style={styles.bannerSub}>No data issues found across {report.branch_count} branches.</Text>
                </View>
              </View>
            ) : (
              <View style={[styles.banner, { backgroundColor: '#FEF3C7' }]} data-testid="issues-banner">
                <Ionicons name="construct" size={24} color="#B45309" />
                <View style={{ flex: 1 }}>
                  <Text style={[styles.bannerTitle, { color: '#92400E' }]}>
                    {report.total_issues} item{report.total_issues === 1 ? '' : 's'} need{report.total_issues === 1 ? 's' : ''} attention
                  </Text>
                  <Text style={styles.bannerSub}>Across {report.branch_count} branches · scanned {report.generated_at}</Text>
                </View>
              </View>
            )}

            {/* One-click test cleanup */}
            {hasTestData && (
              <TouchableOpacity
                style={styles.cleanBtn}
                onPress={cleanTestData}
                disabled={cleaning}
                data-testid="clean-test-data-button"
              >
                {cleaning ? (
                  <ActivityIndicator size="small" color={Colors.white} />
                ) : (
                  <Ionicons name="trash-outline" size={18} color={Colors.white} />
                )}
                <Text style={styles.cleanBtnText}>Clean leftover test data</Text>
              </TouchableOpacity>
            )}

            {/* Issue cards */}
            {report.issues.map((issue) => {
              const sev = SEV[issue.severity] || SEV.info;
              const open = !!expanded[issue.key];
              return (
                <View key={issue.key} style={[styles.card, { borderLeftColor: sev.color }]} data-testid={`issue-${issue.key}`}>
                  <TouchableOpacity
                    style={styles.cardHead}
                    onPress={() => setExpanded((p) => ({ ...p, [issue.key]: !p[issue.key] }))}
                  >
                    <View style={[styles.sevPill, { backgroundColor: sev.bg }]}>
                      <Ionicons name={sev.icon} size={16} color={sev.color} />
                    </View>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.cardTitle}>{issue.label}</Text>
                      <Text style={[styles.cardCount, { color: sev.color }]}>
                        {issue.count} {issue.count === 1 ? 'item' : 'items'} · {sev.label}
                      </Text>
                    </View>
                    <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={20} color={Colors.textSecondary} />
                  </TouchableOpacity>

                  {open && (
                    <View style={styles.cardBody}>
                      {issue.items.map((it, idx) => (
                        <View key={idx} style={styles.itemRow}>
                          <Text style={styles.itemDot}>•</Text>
                          <Text style={styles.itemText}>{renderItem(it)}</Text>
                        </View>
                      ))}
                      <Text style={styles.hint}>{issue.hint}</Text>
                    </View>
                  )}
                </View>
              );
            })}
            <View style={{ height: 40 }} />
          </>
        ) : (
          <View style={styles.center}>
            <Text style={styles.muted}>Could not load the report. Tap Rescan.</Text>
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 20,
    paddingVertical: 16,
    backgroundColor: Colors.white,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  headerLeft: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  headerTitle: { fontSize: 22, fontWeight: '700', color: Colors.primary },
  headerSubtitle: { fontSize: 13, color: Colors.textSecondary },
  rescanBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: Colors.primary,
    paddingVertical: 10,
    paddingHorizontal: 16,
    borderRadius: 10,
  },
  rescanText: { color: Colors.white, fontWeight: '600', fontSize: 13 },
  content: { flex: 1, padding: 20 },
  center: { alignItems: 'center', justifyContent: 'center', paddingVertical: 60, gap: 12 },
  muted: { color: Colors.textSecondary, fontSize: 14 },
  banner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    padding: 16,
    borderRadius: 14,
    marginBottom: 16,
  },
  bannerTitle: { fontSize: 16, fontWeight: '700' },
  bannerSub: { fontSize: 13, color: Colors.textSecondary, marginTop: 2 },
  cleanBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    backgroundColor: '#B45309',
    paddingVertical: 12,
    borderRadius: 10,
    marginBottom: 18,
  },
  cleanBtnText: { color: Colors.white, fontWeight: '700', fontSize: 14 },
  card: {
    backgroundColor: Colors.white,
    borderRadius: 14,
    borderLeftWidth: 4,
    marginBottom: 14,
    ...Platform.select({ web: { boxShadow: '0 2px 8px rgba(0,0,0,0.06)' }, default: { elevation: 2 } }),
  },
  cardHead: { flexDirection: 'row', alignItems: 'center', gap: 12, padding: 16 },
  sevPill: { width: 34, height: 34, borderRadius: 10, alignItems: 'center', justifyContent: 'center' },
  cardTitle: { fontSize: 15, fontWeight: '600', color: Colors.textPrimary },
  cardCount: { fontSize: 12, fontWeight: '600', marginTop: 2 },
  cardBody: {
    paddingHorizontal: 16,
    paddingBottom: 16,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
    paddingTop: 12,
  },
  itemRow: { flexDirection: 'row', gap: 8, marginBottom: 6 },
  itemDot: { color: Colors.textSecondary },
  itemText: { flex: 1, fontSize: 13, color: Colors.textPrimary },
  hint: {
    marginTop: 10,
    fontSize: 12,
    fontStyle: 'italic',
    color: Colors.textSecondary,
    backgroundColor: Colors.background,
    padding: 10,
    borderRadius: 8,
  },
  accessDenied: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 40, gap: 10 },
  accessTitle: { fontSize: 22, fontWeight: '700', color: Colors.error },
  accessText: { fontSize: 14, color: Colors.textSecondary, textAlign: 'center' },
  backBtn: { marginTop: 16, backgroundColor: Colors.primary, paddingVertical: 12, paddingHorizontal: 24, borderRadius: 8 },
  backBtnText: { color: Colors.white, fontWeight: '600' },
});
