/**
 * My Team — active staff a director owns, with a current-month snapshot
 * (net sales + GP vs target + achievement %). Features:
 *  - Behind Alerts: default sort floats anyone under 80% of target to the top.
 *  - Period toggle: this month vs last completed month.
 *  - Excel export of the team snapshot.
 *  - View Any Team: HQ picker (backend `of` param).
 */
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity,
  ActivityIndicator, RefreshControl, Modal, TextInput, Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { BackButton } from '../../components/BackButton';
import { useAuthStore } from '../../store/authStore';
import { DownloadOnly } from '../../components/DownloadOnly';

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

// Current + previous month in UAE time (client-side, matches backend uae_now).
const uaePeriods = () => {
  const d = new Date(new Date().toLocaleString('en-US', { timeZone: 'Asia/Dubai' }));
  const y = d.getFullYear(), m = d.getMonth() + 1;
  const prev = m === 1 ? { year: y - 1, month: 12 } : { year: y, month: m - 1 };
  return { thisP: { year: y, month: m }, lastP: prev };
};

const isBehind = (m: Member) => m.has_target && m.achievement_pct != null && m.achievement_pct < 80;

// Web-aware alert (Alert.alert no-ops on react-native-web).
const notify = (title: string, message?: string) => {
  if (Platform.OS === 'web') {
    if (typeof window !== 'undefined' && window.alert) window.alert(message ? `${title}\n\n${message}` : title);
    return;
  }
  const { Alert } = require('react-native');
  Alert.alert(title, message);
};

export default function MyTeamPage() {
  const router = useRouter();
  const user = useAuthStore(s => s.user);
  const eid = user?.employee_id;
  const isHQ = HQ_ROLES.includes(String(user?.role || '').toLowerCase());
  const { thisP, lastP } = useMemo(uaePeriods, []);

  const [viewingId, setViewingId] = useState<string | null>(isHQ ? null : (eid || null));
  const [periodMode, setPeriodMode] = useState<'this' | 'last'>('this');
  const [sortMode, setSortMode] = useState<'behind' | 'branch'>('behind');
  const [loading, setLoading] = useState(!isHQ);
  const [refreshing, setRefreshing] = useState(false);
  const [members, setMembers] = useState<Member[]>([]);
  const [dirName, setDirName] = useState('');
  const [period, setPeriod] = useState<{ year: number; month: number } | null>(null);

  const [directors, setDirectors] = useState<Director[]>([]);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [pickerSearch, setPickerSearch] = useState('');

  const [emailOpen, setEmailOpen] = useState(false);
  const [emailTo, setEmailTo] = useState('');
  const [emailBusy, setEmailBusy] = useState(false);

  const activePeriod = periodMode === 'this' ? thisP : lastP;

  const [scheme, setScheme] = useState<Record<string, any>>({});  // pt.381
  const load = useCallback(async () => {
    if (!eid || !viewingId) { setLoading(false); return; }
    setLoading(true);
    try {
      const params: any = { employee_id: eid, year: activePeriod.year, month: activePeriod.month };
      if (viewingId !== eid) params.of = viewingId;
      const [r, sch] = await Promise.all([
        api.get('/sales-dashboard/targets/my-team', { params }),
        // pt.381 — scheme AED vs scheme target per member (director-scoped)
        api.get('/scheme-targets/month', { params: { year: activePeriod.year, month: activePeriod.month, employee_id: eid } }).catch(() => ({ data: { rows: [] } })),
      ]);
      const sm: Record<string, any> = {};
      (sch.data?.rows || []).forEach((x: any) => { if (x.employee_id) sm[x.employee_id] = x; sm['N:' + (x.name || '').toUpperCase()] = x; });
      setScheme(sm);
      setMembers(r.data?.members || []);
      setDirName(r.data?.director_name || '');
      setPeriod(r.data?.period || null);
    } catch {
      setMembers([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [eid, viewingId, activePeriod.year, activePeriod.month]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { if (!isHQ && eid && !viewingId) setViewingId(eid); }, [isHQ, eid, viewingId]);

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

  const behindCount = members.filter(isBehind).length;

  const exportExcel = () => {
    if (!viewingId) return;
    let url = `${api.defaults.baseURL}/sales-dashboard/targets/my-team/export?employee_id=${eid}&year=${activePeriod.year}&month=${activePeriod.month}`;
    if (viewingId !== eid) url += `&of=${viewingId}`;
    if (Platform.OS === 'web' && typeof window !== 'undefined') window.open(url, '_blank');
    else import('expo-linking').then(L => L.openURL(url)).catch(() => {});
  };

  const openEmail = () => {
    setEmailTo(user?.work_email || user?.email || '');
    setEmailOpen(true);
  };

  const sendEmail = async () => {
    const recipients = emailTo.split(/[,;\s]+/).map(s => s.trim()).filter(Boolean);
    const valid = recipients.filter(r => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(r));
    if (valid.length === 0) { notify('Invalid email', 'Enter at least one valid recipient email address.'); return; }
    setEmailBusy(true);
    try {
      let url = `/sales-dashboard/targets/my-team/email?employee_id=${eid}&year=${activePeriod.year}&month=${activePeriod.month}`;
      if (viewingId && viewingId !== eid) url += `&of=${viewingId}`;
      const r = await api.post(url, { recipients: valid });
      setEmailOpen(false);
      if (r.data?.suppressed) {
        notify('Preview mode', r.data?.message || 'Email will deliver on the live app.');
      } else {
        notify('Sent', r.data?.message || `Team snapshot emailed to ${valid.length} recipient(s).`);
      }
    } catch (e: any) {
      notify('Error', e?.response?.data?.detail || e?.message || 'Failed to send email.');
    } finally {
      setEmailBusy(false);
    }
  };

  // Behind-first: most-behind on top, no-target at the bottom.
  const flatSorted = useMemo(() => {
    const key = (m: Member) => (m.has_target && m.achievement_pct != null ? m.achievement_pct : 100001);
    return [...members].sort((a, b) => key(a) - key(b) || (a.name || '').localeCompare(b.name || ''));
  }, [members]);

  const byBranch: Record<string, Member[]> = {};
  for (const m of members) { const b = m.branch || 'Unassigned'; (byBranch[b] = byBranch[b] || []).push(m); }
  const branches = Object.keys(byBranch).sort();
  const periodLabel = period ? `${MONTHS[period.month - 1]} ${period.year}` : '';
  const filteredDirs = directors.filter(d => !pickerSearch || d.name.toLowerCase().includes(pickerSearch.toLowerCase()) || (d.branch || '').toLowerCase().includes(pickerSearch.toLowerCase()));

  const renderMember = (m: Member, showBranch: boolean) => {
    const a = achStyle(m.achievement_pct);
    const behind = isBehind(m);
    return (
      <View key={m.employee_id} style={[styles.memberCard, behind && styles.memberCardBehind]} testID={`my-team-member-${m.employee_id}`}>
        <View style={styles.memberTop}>
          <View style={styles.avatar}><Text style={styles.avatarText}>{initials(m.name)}</Text></View>
          <View style={{ flex: 1 }}>
            <View style={styles.nameRow}>
              <Text style={styles.memberName} numberOfLines={1}>{m.name}</Text>
              {behind ? <View style={styles.behindTag} testID={`my-team-behind-${m.employee_id}`}><Text style={styles.behindTagText}>BEHIND</Text></View> : null}
            </View>
            <Text style={styles.memberMeta} numberOfLines={1}>
              {showBranch ? `${m.branch} · ` : ''}{m.designation || m.role || '—'}{m.employee_id ? ` · #${m.employee_id}` : ''}
            </Text>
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
          <View style={styles.snapCol}><Text style={styles.snapLabel}>Net sales</Text><Text style={styles.snapVal}>AED {fmtAED(m.net_sales)}</Text></View>
          <View style={styles.snapCol}><Text style={styles.snapLabel}>GP</Text><Text style={styles.snapVal}>AED {fmtAED(m.gp)}</Text></View>
          <View style={styles.snapCol}><Text style={styles.snapLabel}>GP target</Text><Text style={styles.snapVal}>{m.gp_target > 0 ? `AED ${fmtAED(m.gp_target)}` : '—'}</Text></View>
        </View>
        {m.has_target && m.achievement_pct != null ? (
          <View style={styles.barTrack}><View style={[styles.barFill, { width: `${Math.min(100, m.achievement_pct)}%`, backgroundColor: a.fg }]} /></View>
        ) : null}
        {(() => {
          const sr = scheme[m.employee_id] || scheme['N:' + (m.name || '').toUpperCase()];
          if (!sr || (!sr.actual && !sr.target)) return null;
          const pct = sr.target > 0 ? Math.round((sr.actual / sr.target) * 100) : null;
          const tone = pct === null ? '#9D174D' : pct >= 95 ? '#16A34A' : pct >= 70 ? '#D97706' : '#DC2626';
          return (
            <View style={styles.schemeRow} testID={`my-team-scheme-${m.employee_id}`}>
              <Ionicons name="wallet-outline" size={11} color="#9D174D" />
              <Text style={styles.schemeText} numberOfLines={1}>Schemes AED {fmtAED(sr.actual)}{sr.target > 0 ? ` / ${fmtAED(sr.target)}` : ''} · {sr.count} joined{sr.pending_count ? ` · ${sr.pending_count} pending` : ''}</Text>
              <Text style={[styles.schemePct, { color: tone }]}>{pct !== null ? `${pct}%` : 'no target'}</Text>
            </View>
          );
        })()}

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
  };

  return (
    <SafeAreaView style={styles.container} testID="my-team-screen">
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle} testID="my-team-title">My Team</Text>
        {members.length > 0 ? (
          <DownloadOnly><TouchableOpacity style={styles.emailBtn} onPress={openEmail} testID="my-team-email-btn">
            <Ionicons name="mail-outline" size={14} color="#fff" />
            <Text style={styles.exportBtnText}>Email</Text>
          </TouchableOpacity></DownloadOnly>
        ) : null}
        {members.length > 0 ? (
          <DownloadOnly><TouchableOpacity style={styles.exportBtn} onPress={exportExcel} testID="my-team-export-btn">
            <Ionicons name="download-outline" size={14} color="#fff" />
            <Text style={styles.exportBtnText}>Excel</Text>
          </TouchableOpacity></DownloadOnly>
        ) : null}
        <View style={styles.countPill} testID="my-team-count"><Ionicons name="people" size={13} color="#fff" /><Text style={styles.countPillText}>{members.length}</Text></View>
      </View>

      {isHQ ? (
        <TouchableOpacity style={styles.pickerBar} onPress={() => setPickerOpen(true)} testID="my-team-director-picker">
          <Ionicons name="swap-horizontal" size={15} color={Colors.primary} />
          <Text style={styles.pickerBarText} numberOfLines={1}>{viewingId ? `Viewing: ${dirName || '…'}` : 'Select a director to view their team'}</Text>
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
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 40 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
          {/* Toolbar: period + sort toggles + behind badge */}
          <View style={styles.toolbar}>
            <View style={styles.segment}>
              <TouchableOpacity style={[styles.segBtn, periodMode === 'this' && styles.segBtnActive]} onPress={() => setPeriodMode('this')} testID="my-team-period-this"><Text style={[styles.segText, periodMode === 'this' && styles.segTextActive]}>This month</Text></TouchableOpacity>
              <TouchableOpacity style={[styles.segBtn, periodMode === 'last' && styles.segBtnActive]} onPress={() => setPeriodMode('last')} testID="my-team-period-last"><Text style={[styles.segText, periodMode === 'last' && styles.segTextActive]}>Last month</Text></TouchableOpacity>
            </View>
            <View style={styles.segment}>
              <TouchableOpacity style={[styles.segBtn, sortMode === 'behind' && styles.segBtnActive]} onPress={() => setSortMode('behind')} testID="my-team-sort-behind"><Text style={[styles.segText, sortMode === 'behind' && styles.segTextActive]}>Behind first</Text></TouchableOpacity>
              <TouchableOpacity style={[styles.segBtn, sortMode === 'branch' && styles.segBtnActive]} onPress={() => setSortMode('branch')} testID="my-team-sort-branch"><Text style={[styles.segText, sortMode === 'branch' && styles.segTextActive]}>By branch</Text></TouchableOpacity>
            </View>
          </View>

          <View style={styles.metaRow}>
            <Text style={styles.subtle}>{dirName ? `${dirName} · ` : ''}{members.length} {members.length === 1 ? 'person' : 'people'}{periodLabel ? ` · ${periodLabel}` : ''}</Text>
            {behindCount > 0 ? (
              <View style={styles.behindBadge} testID="my-team-behind-badge"><Ionicons name="alert-circle" size={13} color="#B91C1C" /><Text style={styles.behindBadgeText}>{behindCount} behind target</Text></View>
            ) : members.length > 0 ? (
              <View style={styles.onTrackBadge}><Ionicons name="checkmark-circle" size={13} color="#15803D" /><Text style={styles.onTrackText}>All on track</Text></View>
            ) : null}
          </View>

          {members.length === 0 ? (
            <View style={styles.emptyCard} testID="my-team-empty">
              <Ionicons name="people-outline" size={40} color={Colors.textDisabled} />
              <Text style={styles.emptyTitle}>No team members yet</Text>
              <Text style={styles.emptySub}>Nobody is assigned here in the Reporting Hierarchy. Link salespeople from the Unassigned Staff screen.</Text>
            </View>
          ) : sortMode === 'behind' ? (
            flatSorted.map(m => renderMember(m, true))
          ) : branches.map(branch => (
            <View key={branch} style={styles.branchBlock}>
              <Text style={styles.branchLabel} testID={`my-team-branch-${branch}`}>{branch} · {byBranch[branch].length}</Text>
              {byBranch[branch].map(m => renderMember(m, false))}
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
            <TextInput style={styles.searchInput} placeholder="Search director or branch…" placeholderTextColor={Colors.textDisabled} value={pickerSearch} onChangeText={setPickerSearch} testID="my-team-picker-search" />
            <ScrollView style={{ maxHeight: 420 }}>
              {filteredDirs.map(d => (
                <TouchableOpacity key={d.employee_id} style={[styles.dirRow, viewingId === d.employee_id && styles.dirRowActive]} onPress={() => { setViewingId(d.employee_id); setPickerOpen(false); setPickerSearch(''); }} testID={`my-team-picker-dir-${d.employee_id}`}>
                  <View style={{ flex: 1 }}><Text style={styles.dirName}>{d.name}</Text><Text style={styles.dirMeta}>{d.branch || '—'} · #{d.employee_id}</Text></View>
                  <View style={styles.dirCountBadge}><Text style={styles.dirCountText}>{d.team_count}</Text></View>
                </TouchableOpacity>
              ))}
              {filteredDirs.length === 0 ? <Text style={styles.dirEmpty}>No directors match.</Text> : null}
            </ScrollView>
          </View>
        </View>
      </Modal>

      {/* Email team snapshot */}
      <Modal visible={emailOpen} transparent animationType="fade" onRequestClose={() => setEmailOpen(false)}>
        <View style={styles.modalBackdropCenter}>
          <View style={styles.emailCard} testID="my-team-email-modal">
            <View style={styles.sheetHead}>
              <Text style={styles.sheetTitle}>Email team snapshot</Text>
              <TouchableOpacity onPress={() => setEmailOpen(false)} testID="my-team-email-close"><Ionicons name="close" size={22} color={Colors.textSecondary} /></TouchableOpacity>
            </View>
            <Text style={styles.emailHelp}>
              Sends the {periodLabel || 'current month'} Excel snapshot{dirName ? ` for ${dirName}` : ''} as an attachment.
              Separate multiple emails with a comma.
            </Text>
            <TextInput
              style={styles.searchInput}
              placeholder="recipient@nishkajewellery.com"
              placeholderTextColor={Colors.textDisabled}
              value={emailTo}
              onChangeText={setEmailTo}
              autoCapitalize="none"
              keyboardType="email-address"
              testID="my-team-email-input"
            />
            <TouchableOpacity
              style={[styles.emailSendBtn, emailBusy && { opacity: 0.6 }]}
              onPress={sendEmail}
              disabled={emailBusy}
              testID="my-team-email-send"
            >
              {emailBusy ? <ActivityIndicator size="small" color="#fff" /> : (
                <>
                  <Ionicons name="send" size={15} color="#fff" />
                  <Text style={styles.emailSendText}>Send</Text>
                </>
              )}
            </TouchableOpacity>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 16, paddingVertical: 12, backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border },
  headerTitle: { flex: 1, fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  exportBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#16A34A', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 6 },
  emailBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#0EA5E9', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 6 },
  exportBtnText: { color: '#fff', fontWeight: '800', fontSize: 12 },
  countPill: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#0EA5E9', borderRadius: 20, paddingHorizontal: 10, paddingVertical: 4 },
  countPillText: { color: '#fff', fontWeight: '800', fontSize: 13 },
  pickerBar: { flexDirection: 'row', alignItems: 'center', gap: 8, marginHorizontal: 16, marginTop: 12, paddingHorizontal: 12, paddingVertical: 10, backgroundColor: '#EFF6FF', borderRadius: 10, borderWidth: 1, borderColor: '#BFDBFE' },
  pickerBarText: { flex: 1, fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  centerFill: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24 },
  toolbar: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 10 },
  segment: { flexDirection: 'row', backgroundColor: '#F1F5F9', borderRadius: 9, padding: 3 },
  segBtn: { paddingHorizontal: 12, paddingVertical: 7, borderRadius: 7 },
  segBtnActive: { backgroundColor: Colors.cardBackground, shadowColor: '#000', shadowOpacity: 0.08, shadowRadius: 3, shadowOffset: { width: 0, height: 1 } },
  segText: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary },
  segTextActive: { color: Colors.primary },
  metaRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 14, gap: 8 },
  subtle: { flex: 1, fontSize: 12.5, color: Colors.textSecondary, lineHeight: 18 },
  behindBadge: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#FEE2E2', borderRadius: 8, paddingHorizontal: 9, paddingVertical: 4 },
  behindBadgeText: { fontSize: 11.5, fontWeight: '800', color: '#B91C1C' },
  onTrackBadge: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#DCFCE7', borderRadius: 8, paddingHorizontal: 9, paddingVertical: 4 },
  onTrackText: { fontSize: 11.5, fontWeight: '800', color: '#15803D' },
  branchBlock: { marginBottom: 16 },
  branchLabel: { fontSize: 12, fontWeight: '800', color: '#0EA5E9', textTransform: 'uppercase', letterSpacing: 0.5, marginBottom: 8 },
  memberCard: { backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 12, marginBottom: 8, borderWidth: 1, borderColor: Colors.border },
  memberCardBehind: { borderLeftWidth: 4, borderLeftColor: '#DC2626' },
  memberTop: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  avatar: { width: 38, height: 38, borderRadius: 19, backgroundColor: '#E0F2FE', alignItems: 'center', justifyContent: 'center' },
  avatarText: { color: '#0369A1', fontWeight: '800', fontSize: 13 },
  nameRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  memberName: { fontSize: 14.5, fontWeight: '700', color: Colors.textPrimary, flexShrink: 1 },
  behindTag: { backgroundColor: '#DC2626', borderRadius: 5, paddingHorizontal: 5, paddingVertical: 1 },
  behindTagText: { fontSize: 8.5, fontWeight: '900', color: '#fff', letterSpacing: 0.5 },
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
  schemeRow: { flexDirection: 'row', alignItems: 'center', gap: 5, marginTop: 6, paddingHorizontal: 8, paddingVertical: 4, borderRadius: 8, backgroundColor: '#FDF2F8' },
  schemeText: { flex: 1, fontSize: 10.5, fontWeight: '600', color: '#831843' },
  schemePct: { fontSize: 11, fontWeight: '800' },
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
  modalBackdropCenter: { flex: 1, backgroundColor: 'rgba(0,0,0,0.4)', justifyContent: 'center', alignItems: 'center', padding: 20 },
  emailCard: { width: '100%', maxWidth: 420, backgroundColor: Colors.cardBackground, borderRadius: 16, padding: 18 },
  emailHelp: { fontSize: 12.5, color: Colors.textSecondary, lineHeight: 18, marginBottom: 12 },
  emailSendBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: Colors.primary, borderRadius: 10, paddingVertical: 12, marginTop: 4 },
  emailSendText: { color: '#fff', fontWeight: '800', fontSize: 14 },
});
