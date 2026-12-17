import React, { useEffect, useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TextInput, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';
import { useAuthStore } from '../store/authStore';
import { api } from '../services/api';
import { BackButton } from '../components/BackButton';

import { TopBar, HeaderActions } from '../components/ui/TopBar';
// `at` is a UAE wall-clock ISO string → format DD/MM/YYYY HH:MM from the prefix.
const fmtAt = (at?: string) => {
  if (!at) return '—';
  const m = String(at).match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/);
  if (!m) return String(at);
  return `${m[3]}/${m[2]}/${m[1]} ${m[4]}:${m[5]}`;
};

export default function SecurityLogScreen() {
  const user = useAuthStore((s) => s.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [data, setData] = useState<any>(null);
  const [forbidden, setForbidden] = useState(false);
  const [q, setQ] = useState('');
  const [method, setMethod] = useState('');
  const [platform, setPlatform] = useState('');
  const [branch, setBranch] = useState('');
  const [trends, setTrends] = useState<any>(null);
  const searchTimer = React.useRef<any>(null);

  const load = useCallback(async (opts?: { q?: string; method?: string; platform?: string; branch?: string }) => {
    const params: any = { employee_id: user?.employee_id || '', limit: 300 };
    const qq = opts?.q ?? q; const mm = opts?.method ?? method; const pp = opts?.platform ?? platform; const bb = opts?.branch ?? branch;
    if (qq) params.q = qq;
    if (mm) params.method = mm;
    if (pp) params.platform = pp;
    if (bb) params.branch = bb;
    try {
      const res = await api.get('/security/screenshot-attempts', { params });
      setData(res.data); setForbidden(false);
      try { const tr = await api.get('/security/attempt-trends', { params: { employee_id: user?.employee_id || '', weeks: 6 } }); setTrends(tr.data); } catch { /* keep prior */ }
    } catch (e: any) {
      if (e?.response?.status === 403) setForbidden(true);
      setData(null);
    }
    setLoading(false); setRefreshing(false);
  }, [user?.employee_id, q, method, platform, branch]);

  useEffect(() => { load(); }, []);
  const onRefresh = () => { setRefreshing(true); load(); };
  const onSearch = (v: string) => {
    setQ(v);
    if (searchTimer.current) clearTimeout(searchTimer.current);
    searchTimer.current = setTimeout(() => load({ q: v }), 350);
  };
  const toggleMethod = (m: string) => { const n = method === m ? '' : m; setMethod(n); load({ method: n }); };
  const togglePlatform = (p: string) => { const n = platform === p ? '' : p; setPlatform(n); load({ platform: n }); };

  const rows: any[] = data?.attempts || [];

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      <TopBar compact title="Security Log" sub={<>{data?.scoped ? 'Blocked screenshot attempts — your store(s) only' : 'Blocked screenshot attempts'}</>} right={<HeaderActions><View style={styles.headerRow}>
          
          <View style={{ flex: 1 }}>
            
            
          </View>
          <Ionicons name="shield-checkmark" size={22} color="#EF4444" />
        </View></HeaderActions>} />

      {loading ? (
        <View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View>
      ) : forbidden ? (
        <View style={styles.center}>
          <Ionicons name="lock-closed-outline" size={40} color="#CBD5E1" />
          <Text style={styles.forbidden}>You do not have access to the security log.</Text>
        </View>
      ) : (
        <ScrollView refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />} contentContainerStyle={{ padding: 16 }}>
          <View style={styles.statsCard} testID="security-log-page">
            <Text style={styles.statsText}><Text style={styles.statsNum}>{data?.total_all || 0}</Text> total · <Text style={[styles.statsNum, { color: '#EF4444' }]}>{data?.last_24h || 0}</Text> in last 24h</Text>
          </View>

          {trends && trends.total > 0 && (
            <View style={styles.trendCard} testID="sec-log-trends">
              <Text style={styles.trendTitle}>Attempt trends · last {trends.weeks} weeks</Text>
              {(trends.spikes || []).length > 0 && (
                <Text style={styles.spikeLine} testID="sec-log-spikes">▲ Spike: {(trends.spikes || []).map((s: any) => `${s.branch} (${s.current})`).join(', ')} — oversight notified</Text>
              )}
              <View style={styles.trendBars}>
                {(trends.week_totals || []).map((v: number, i: number) => {
                  const max = Math.max(...(trends.week_totals || [1]), 1);
                  return (
                    <View key={i} style={styles.trendCol}>
                      <Text style={styles.trendVal}>{v}</Text>
                      <View style={[styles.trendBar, { height: Math.max(4, Math.round((v / max) * 64)) }]} />
                      <Text style={styles.trendLabel}>{trends.labels[i]}</Text>
                    </View>
                  );
                })}
              </View>
              {(trends.branches || []).slice(0, 4).map((b: any, i: number) => {
                const maxB = Math.max(...(trends.branches || []).map((x: any) => x.total), 1);
                const isSpike = (trends.spikes || []).some((s: any) => s.branch === b.branch);
                return (
                  <TouchableOpacity key={i} style={styles.trendBranchRow} testID={`sec-log-branch-${b.branch}`} onPress={() => { setBranch(b.branch); load({ branch: b.branch }); }}>
                    <Text style={[styles.trendBranchName, isSpike && { color: '#B91C1C', fontWeight: '700' }]} numberOfLines={1}>{isSpike ? '▲ ' : ''}{b.branch}</Text>
                    <View style={styles.trendBranchTrack}><View style={[styles.trendBranchFill, { width: `${Math.round((b.total / maxB) * 100)}%` }, isSpike && { backgroundColor: '#DC2626' }]} /></View>
                    <Text style={[styles.trendBranchVal, isSpike && { color: '#B91C1C' }]}>{b.total}</Text>
                  </TouchableOpacity>
                );
              })}
              <Text style={styles.trendHint}>Tap a store to see who and when below.</Text>
            </View>
          )}
          {branch ? (
            <View style={styles.branchChip} testID="sec-log-branch-chip">
              <Text style={styles.branchChipText}>Store: {branch}</Text>
              <TouchableOpacity onPress={() => { setBranch(''); load({ branch: '' }); }} testID="sec-log-branch-clear"><Text style={styles.branchChipClear}>✕ clear</Text></TouchableOpacity>
            </View>
          ) : null}

          {/* Search */}
          <View style={styles.searchWrap}>
            <Ionicons name="search" size={16} color="#94A3B8" />
            <TextInput
              style={styles.searchInput}
              placeholder="Search staff, ID or page…"
              value={q}
              onChangeText={onSearch}
              testID="sec-log-search"
              placeholderTextColor="#94A3B8"
            />
          </View>

          {/* Method + platform chips */}
          {(data?.methods?.length > 0) && (
            <View style={styles.chipSection}>
              <Text style={styles.chipLabel}>Method</Text>
              <View style={styles.chipRow}>
                {(data.methods || []).map((m: string) => (
                  <TouchableOpacity key={m} onPress={() => toggleMethod(m)} style={[styles.chip, method === m && styles.chipOn]} testID={`sec-log-method-${m}`}>
                    <Text style={[styles.chipText, method === m && styles.chipTextOn]}>{m}</Text>
                  </TouchableOpacity>
                ))}
              </View>
            </View>
          )}
          {(data?.platforms?.length > 0) && (
            <View style={styles.chipSection}>
              <Text style={styles.chipLabel}>Platform</Text>
              <View style={styles.chipRow}>
                {(data.platforms || []).map((p: string) => (
                  <TouchableOpacity key={p} onPress={() => togglePlatform(p)} style={[styles.chip, platform === p && styles.chipOn]} testID={`sec-log-platform-${p}`}>
                    <Text style={[styles.chipText, platform === p && styles.chipTextOn]}>{p}</Text>
                  </TouchableOpacity>
                ))}
              </View>
            </View>
          )}

          {/* Rows */}
          {rows.length === 0 ? (
            <View style={styles.emptyCard}>
              <Ionicons name="checkmark-circle-outline" size={34} color="#10B981" />
              <Text style={styles.emptyText}>No screenshot attempts match these filters.</Text>
            </View>
          ) : (
            rows.map((r, i) => (
              <View key={i} style={styles.row} testID={`sec-log-row-${i}`}>
                <View style={styles.rowTop}>
                  <Text style={styles.rowName}>{r.name || 'Unknown'}{r.employee_id ? ` · ${r.employee_id}` : ''}</Text>
                  <View style={[styles.methodPill, r.method === 'possible-capture' && styles.methodPillAmber]}><Text style={[styles.methodPillText, r.method === 'possible-capture' && styles.methodPillTextAmber]}>{r.method || 'unknown'}</Text></View>
                </View>
                <Text style={styles.rowMeta}>{fmtAt(r.at)} GST · {r.platform || '—'}</Text>
                {!!r.page && <Text style={styles.rowPage} numberOfLines={1}>{r.page}</Text>}
              </View>
            ))
          )}
          <Text style={styles.footNote}>Web/OS screenshots cannot be fully blocked — these are detected attempts (PrintScreen, print/save, right-click, native capture) that were warned and logged. "possible-capture" (amber) = the window lost focus (a likely snip/OS screenshot) — we log who was on screen even though the capture itself can't be blocked.</Text>
          <View style={{ height: 30 }} />
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 24 },
  forbidden: { marginTop: 12, color: '#64748B', fontSize: 14, textAlign: 'center' },
  header: { backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border, paddingHorizontal: 16, paddingVertical: 12 },
  headerRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  headerTitle: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary },
  headerSub: { fontSize: 12, color: Colors.textSecondary },
  statsCard: { backgroundColor: '#FEF2F2', borderWidth: 1, borderColor: '#FECACA', borderRadius: 12, padding: 12, marginBottom: 12 },
  statsText: { fontSize: 13, color: '#7F1D1D' },
  statsNum: { fontWeight: '800', color: '#1F2937' },
  trendCard: { backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, borderLeftWidth: 4, borderLeftColor: '#6366F1', borderRadius: 12, padding: 12, marginBottom: 12 },
  trendTitle: { fontSize: 13, fontWeight: '800', color: '#334155', marginBottom: 10 },
  trendBars: { flexDirection: 'row', alignItems: 'flex-end', gap: 8, height: 92, marginBottom: 6 },
  trendCol: { flex: 1, alignItems: 'center', justifyContent: 'flex-end' },
  trendVal: { fontSize: 10, fontWeight: '700', color: '#4338CA', marginBottom: 2 },
  trendBar: { width: '80%', maxWidth: 34, backgroundColor: '#6366F1', borderTopLeftRadius: 5, borderTopRightRadius: 5 },
  trendLabel: { fontSize: 9, color: '#94A3B8', marginTop: 3 },
  trendBranchRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 5 },
  trendBranchName: { width: 96, fontSize: 12, color: '#475569' },
  trendBranchTrack: { flex: 1, height: 12, backgroundColor: '#EEF2F7', borderRadius: 6, overflow: 'hidden' },
  trendBranchFill: { height: '100%', backgroundColor: '#6366F1' },
  trendBranchVal: { width: 28, textAlign: 'right', fontSize: 12, fontWeight: '700', color: '#4338CA' },
  trendHint: { fontSize: 11, color: '#94A3B8', marginTop: 8, fontStyle: 'italic' },
  spikeLine: { fontSize: 12, fontWeight: '700', color: '#B91C1C', marginBottom: 8 },
  branchChip: { flexDirection: 'row', alignItems: 'center', gap: 10, alignSelf: 'flex-start', backgroundColor: '#EEF2FF', borderWidth: 1, borderColor: '#C7D2FE', borderRadius: 999, paddingHorizontal: 14, paddingVertical: 7, marginBottom: 12 },
  branchChipText: { fontSize: 13, fontWeight: '700', color: '#4338CA' },
  branchChipClear: { fontSize: 13, fontWeight: '700', color: '#6366F1' },
  searchWrap: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, marginBottom: 12 },
  searchInput: { flex: 1, paddingVertical: 10, fontSize: 14, color: Colors.textPrimary },
  chipSection: { marginBottom: 10 },
  chipLabel: { fontSize: 11, fontWeight: '700', color: '#94A3B8', textTransform: 'uppercase', marginBottom: 6 },
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: '#E2E8F0', backgroundColor: '#fff' },
  chipOn: { backgroundColor: '#FEE2E2', borderColor: '#EF4444' },
  chipText: { fontSize: 12, color: '#475569', fontWeight: '600' },
  chipTextOn: { color: '#B91C1C' },
  emptyCard: { alignItems: 'center', padding: 30, backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border },
  emptyText: { marginTop: 8, color: '#64748B', fontSize: 13 },
  row: { backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, borderLeftWidth: 4, borderLeftColor: '#EF4444', padding: 12, marginBottom: 8 },
  rowTop: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  rowName: { flex: 1, fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  methodPill: { backgroundColor: '#FEE2E2', borderRadius: 6, paddingHorizontal: 8, paddingVertical: 3 },
  methodPillText: { color: '#B91C1C', fontSize: 11, fontWeight: '700' },
  methodPillAmber: { backgroundColor: '#FEF3C7' },
  methodPillTextAmber: { color: '#B45309' },
  rowMeta: { fontSize: 12, color: '#64748B', marginTop: 4 },
  rowPage: { fontSize: 11, color: '#94A3B8', marginTop: 3 },
  footNote: { fontSize: 11, color: '#94A3B8', marginTop: 14, lineHeight: 16 },
});
