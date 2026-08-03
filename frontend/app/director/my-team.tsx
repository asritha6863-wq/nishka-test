/**
 * My Team — active staff a director owns (users.director_id == director), each
 * with a current-month snapshot (net sales + GP vs target + achievement %).
 * HQ roles get a director picker (View Any Team) via the backend `of` param.
 */
import React, { useCallback, useEffect, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity,
  ActivityIndicator, RefreshControl, Modal, TextInput,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { BackButton } from '../../components/BackButton';
import { useAuthStore } from '../../store/authStore';

const MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December'];
const HQ_ROLES = ['superadmin', 'coo', 'md', 'chairman', 'hr'];

type Member = {
  employee_id: string; name: string; designation: string; role: string; branch: string;
  sales_eligible?: boolean;
  net_sales: number; gp: number; gp_target: number; sales_target: number;
  achievement_pct: number | null; has_target: boolean;
};
type Director = { employee_id: string; name: string; branch: string; team_count: number };

const fmtAED = (n: number) => {
  const v = Math.round(n || 0);
  if (Math.abs(v) >= 1000) return `${(v / 1000).toFixed(v % 1000 === 0 ? 0 : 1)}k`;
  return String(v);
};

export default function MyTeamPage() {
  const router = useRouter();
  const user = useAuthStore(s => s.user);
  const eid = user?.employee_id;
  const isHQ = HQ_ROLES.includes(String(user?.role || '').toLowerCase());

  const [viewingId, setViewingId] = useState<string | null>(isHQ ? null : (eid || null));
  const [loading, setLoading] = useState(!isHQ);
  const [refreshing, setRefreshing] = useState(false);
  const [members, setMembers] = useState<Member[]>([]);
  const [dirName, setDirName] = useState('');
  const [period, setPeriod] = useState<{ year: number; month: number } | null>(null);

  const [directors, setDirectors] = useState<Director[]>([]);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [pickerSearch, setPickerSearch] = useState('');

  const load = useCallback(async () => {
    if (!eid || !viewingId) { setLoading(false); return; }
    setLoading(true);
    try {
      const params: any = { employee_id: eid };
      if (viewingId !== eid) params.of = viewingId;
      const r = await api.get('/sales-dashboard/targets/my-team', { params });
      setMembers(r.data?.members || []);
      setDirName(r.data?.director_name || '');
      setPeriod(r.data?.period || null);
    } catch {
      setMembers([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [eid, viewingId]);

  useEffect(() => { load(); }, [load]);

  // A non-HQ director may render before the auth store hydrates eid — set their
  // own team once eid resolves so they never get stuck on the pick prompt.
  useEffect(() => {
    if (!isHQ && eid && !viewingId) setViewingId(eid);
  }, [isHQ, eid, viewingId]);

  useEffect(() => {
    if (!isHQ || !eid) return;
    api.get('/sales-dashboard/targets/directors-list', { params: { employee_id: eid } })
      .then(r => setDirectors(r.data?.directors || []))
      .catch(() => setDirectors([]));
  }, [isHQ, eid]);

  const initials = (n: string) => n.split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join('').toUpperCase();

  const achStyle = (pct: number | null) => {
    if (pct == null) return { bg: '#F1F5F9', fg: '#64748B' };
    if (pct >= 100) return { bg: '#DCFCE7', fg: '#15803D' };
    if (pct >= 80) return { bg: '#FEF9C3', fg: '#A16207' };
    return { bg: '#FEE2E2', fg: '#B91C1C' };
  };

  const byBranch: Record<string, Member[]> = {};
  for (const m of members) { const b = m.branch || 'Unassigned'; (byBranch[b] = byBranch[b] || []).push(m); }
  const branches = Object.keys(byBranch).sort();
  const periodLabel = period ? `${MONTHS[period.month - 1]} ${period.year}` : '';

  const filteredDirs = directors.filter(d =>
    !pickerSearch || d.name.toLowerCase().includes(pickerSearch.toLowerCase()) || (d.branch || '').toLowerCase().includes(pickerSearch.toLowerCase()));

  return (
    <SafeAreaView style={styles.container} testID="my-team-screen">
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle} testID="my-team-title">My Team</Text>
        <View style={styles.countPill} testID="my-team-count">
          <Ionicons name="people" size={13} color="#fff" />
          <Text style={styles.countPillText}>{members.length}</Text>
        </View>
      </View>

      {isHQ ? (
        <TouchableOpacity style={styles.pickerBar} onPress={() => setPickerOpen(true)} testID="my-team-director-picker">
          <Ionicons name="swap-horizontal" size={15} color={Colors.primary} />
          <Text style={styles.pickerBarText} numberOfLines={1}>
            {viewingId ? `Viewing: ${dirName || '…'}` : 'Select a director to view their team'}
          </Text>
          <Ionicons name="chevron-down" size={15} color={Colors.textSecondary} />
        </TouchableOpacity>
      ) : null}

      {loading ? (
        <View style={styles.centerFill}><ActivityIndicator size="large" color={Colors.primary} /></View>
      ) : isHQ && !viewingId ? (
        <View style={styles.centerFill}>
          <View style={styles.emptyCard} testID="my-team-pick-prompt">
            <Ionicons name="people-circle-outline" size={44} color={Colors.textDisabled} />
            <Text style={styles.emptyTitle}>Pick a director</Text>
            <Text style={styles.emptySub}>Choose a director above to see their team and this month&apos;s performance.</Text>
          </View>
        </View>
      ) : (
        <ScrollView
          contentContainerStyle={{ padding: 16, paddingBottom: 40 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}
        >
          <Text style={styles.subtle}>
            {dirName ? `${dirName} — ` : ''}{members.length} active {members.length === 1 ? 'person' : 'people'}{periodLabel ? ` · ${periodLabel}` : ''}. Tap a name for quick actions.
          </Text>

          {members.length === 0 ? (
            <View style={styles.emptyCard} testID="my-team-empty">
              <Ionicons name="people-outline" size={40} color={Colors.textDisabled} />
              <Text style={styles.emptyTitle}>No team members yet</Text>
              <Text style={styles.emptySub}>Nobody is assigned here in the Reporting Hierarchy. Link salespeople from the Unassigned Staff screen.</Text>
            </View>
          ) : branches.map(branch => (
            <View key={branch} style={styles.branchBlock}>
              <Text style={styles.branchLabel} testID={`my-team-branch-${branch}`}>{branch} · {byBranch[branch].length}</Text>
              {byBranch[branch].map(m => {
                const a = achStyle(m.achievement_pct);
                return (
                  <View key={m.employee_id} style={styles.memberCard} testID={`my-team-member-${m.employee_id}`}>
                    <View style={styles.memberTop}>
                      <View style={styles.avatar}><Text style={styles.avatarText}>{initials(m.name)}</Text></View>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.memberName} numberOfLines={1}>{m.name}</Text>
                        <Text style={styles.memberMeta} numberOfLines={1}>{m.designation || m.role || '—'}{m.employee_id ? ` · #${m.employee_id}` : ''}</Text>
                      </View>
                      {m.has_target ? (
                        <View style={[styles.achPill, { backgroundColor: a.bg }]} testID={`my-team-ach-${m.employee_id}`}>
                          <Text style={[styles.achPillText, { color: a.fg }]}>{m.achievement_pct != null ? `${m.achievement_pct}%` : '—'}</Text>
                        </View>
                      ) : (
                        <View style={styles.noTargetTag}><Text style={styles.noTargetText}>no target</Text></View>
                      )}
                    </View>

                    <View style={styles.snapRow} testID={`my-team-snapshot-${m.employee_id}`}>
                      <View style={styles.snapCol}>
                        <Text style={styles.snapLabel}>Net sales</Text>
                        <Text style={styles.snapVal}>AED {fmtAED(m.net_sales)}</Text>
                      </View>
                      <View style={styles.snapCol}>
                        <Text style={styles.snapLabel}>GP</Text>
                        <Text style={styles.snapVal}>AED {fmtAED(m.gp)}</Text>
                      </View>
                      <View style={styles.snapCol}>
                        <Text style={styles.snapLabel}>GP target</Text>
                        <Text style={styles.snapVal}>{m.gp_target > 0 ? `AED ${fmtAED(m.gp_target)}` : '—'}</Text>
                      </View>
                    </View>
                    {m.has_target && m.achievement_pct != null ? (
                      <View style={styles.barTrack}>
                        <View style={[styles.barFill, { width: `${Math.min(100, m.achievement_pct)}%`, backgroundColor: a.fg }]} />
                      </View>
                    ) : null}

                    <View style={styles.actionRow}>
                      <TouchableOpacity style={styles.actionBtn} onPress={() => router.push({ pathname: '/director/performance-review', params: { focus_sp: m.name } })} testID={`my-team-perf-${m.employee_id}`}>
                        <Ionicons name="speedometer-outline" size={13} color={Colors.primary} />
                        <Text style={styles.actionText}>Performance</Text>
                      </TouchableOpacity>
                      <TouchableOpacity style={styles.actionBtn} onPress={() => router.push({ pathname: '/director/employee-sales-targets', params: { focus: m.name } })} testID={`my-team-target-${m.employee_id}`}>
                        <Ionicons name="flag-outline" size={13} color="#C04365" />
                        <Text style={[styles.actionText, { color: '#C04365' }]}>Set target</Text>
                      </TouchableOpacity>
                    </View>
                  </View>
                );
              })}
            </View>
          ))}
        </ScrollView>
      )}

      {/* HQ director picker */}
      <Modal visible={pickerOpen} transparent animationType="slide" onRequestClose={() => setPickerOpen(false)}>
        <View style={styles.modalBackdrop}>
          <View style={styles.modalSheet} testID="my-team-picker-modal">
            <View style={styles.sheetHead}>
              <Text style={styles.sheetTitle}>Choose a director</Text>
              <TouchableOpacity onPress={() => setPickerOpen(false)} testID="my-team-picker-close"><Ionicons name="close" size={22} color={Colors.textSecondary} /></TouchableOpacity>
            </View>
            <TextInput
              style={styles.searchInput}
              placeholder="Search director or branch…"
              placeholderTextColor={Colors.textDisabled}
              value={pickerSearch}
              onChangeText={setPickerSearch}
              testID="my-team-picker-search"
            />
            <ScrollView style={{ maxHeight: 420 }}>
              {filteredDirs.map(d => (
                <TouchableOpacity
                  key={d.employee_id}
                  style={[styles.dirRow, viewingId === d.employee_id && styles.dirRowActive]}
                  onPress={() => { setViewingId(d.employee_id); setPickerOpen(false); setPickerSearch(''); }}
                  testID={`my-team-picker-dir-${d.employee_id}`}
                >
                  <View style={{ flex: 1 }}>
                    <Text style={styles.dirName}>{d.name}</Text>
                    <Text style={styles.dirMeta}>{d.branch || '—'} · #{d.employee_id}</Text>
                  </View>
                  <View style={styles.dirCountBadge}><Text style={styles.dirCountText}>{d.team_count}</Text></View>
                </TouchableOpacity>
              ))}
              {filteredDirs.length === 0 ? <Text style={styles.dirEmpty}>No directors match.</Text> : null}
            </ScrollView>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 16, paddingVertical: 12, backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border },
  headerTitle: { flex: 1, fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  countPill: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#0EA5E9', borderRadius: 20, paddingHorizontal: 10, paddingVertical: 4 },
  countPillText: { color: '#fff', fontWeight: '800', fontSize: 13 },
  pickerBar: { flexDirection: 'row', alignItems: 'center', gap: 8, marginHorizontal: 16, marginTop: 12, paddingHorizontal: 12, paddingVertical: 10, backgroundColor: '#EFF6FF', borderRadius: 10, borderWidth: 1, borderColor: '#BFDBFE' },
  pickerBarText: { flex: 1, fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  centerFill: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24 },
  subtle: { fontSize: 12.5, color: Colors.textSecondary, marginBottom: 14, lineHeight: 18 },
  branchBlock: { marginBottom: 16 },
  branchLabel: { fontSize: 12, fontWeight: '800', color: '#0EA5E9', textTransform: 'uppercase', letterSpacing: 0.5, marginBottom: 8 },
  memberCard: { backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 12, marginBottom: 8, borderWidth: 1, borderColor: Colors.border },
  memberTop: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  avatar: { width: 38, height: 38, borderRadius: 19, backgroundColor: '#E0F2FE', alignItems: 'center', justifyContent: 'center' },
  avatarText: { color: '#0369A1', fontWeight: '800', fontSize: 13 },
  memberName: { fontSize: 14.5, fontWeight: '700', color: Colors.textPrimary },
  memberMeta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 1 },
  achPill: { borderRadius: 8, paddingHorizontal: 9, paddingVertical: 4, minWidth: 46, alignItems: 'center' },
  achPillText: { fontSize: 13, fontWeight: '800' },
  noTargetTag: { backgroundColor: '#F1F5F9', borderRadius: 6, paddingHorizontal: 7, paddingVertical: 3 },
  noTargetText: { fontSize: 9.5, fontWeight: '700', color: '#64748B' },
  snapRow: { flexDirection: 'row', marginTop: 10, gap: 8 },
  snapCol: { flex: 1, backgroundColor: '#F8FAFC', borderRadius: 8, paddingVertical: 7, paddingHorizontal: 8 },
  snapLabel: { fontSize: 9.5, color: Colors.textSecondary, fontWeight: '600', textTransform: 'uppercase', letterSpacing: 0.3 },
  snapVal: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary, marginTop: 2 },
  barTrack: { height: 5, borderRadius: 3, backgroundColor: '#EEF2F6', marginTop: 8, overflow: 'hidden' },
  barFill: { height: 5, borderRadius: 3 },
  actionRow: { flexDirection: 'row', gap: 8, marginTop: 10 },
  actionBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 5, backgroundColor: '#F8FAFC', borderRadius: 8, paddingVertical: 8, borderWidth: 1, borderColor: Colors.border },
  actionText: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  emptyCard: { alignItems: 'center', padding: 30, backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, gap: 8 },
  emptyTitle: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  emptySub: { fontSize: 12.5, color: Colors.textSecondary, textAlign: 'center', lineHeight: 18 },
  modalBackdrop: { flex: 1, backgroundColor: 'rgba(0,0,0,0.4)', justifyContent: 'flex-end' },
  modalSheet: { backgroundColor: Colors.cardBackground, borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 16, paddingBottom: 28 },
  sheetHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 },
  sheetTitle: { fontSize: 16, fontWeight: '800', color: Colors.textPrimary },
  searchInput: { backgroundColor: '#F1F5F9', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 13, color: Colors.textPrimary, marginBottom: 10 },
  dirRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 11, paddingHorizontal: 10, borderRadius: 10, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  dirRowActive: { backgroundColor: '#EFF6FF' },
  dirName: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  dirMeta: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  dirCountBadge: { backgroundColor: '#E0F2FE', borderRadius: 12, paddingHorizontal: 9, paddingVertical: 3 },
  dirCountText: { fontSize: 12, fontWeight: '800', color: '#0369A1' },
  dirEmpty: { fontSize: 12.5, color: Colors.textSecondary, textAlign: 'center', padding: 20 },
});
