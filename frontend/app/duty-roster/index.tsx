import React, { useState, useCallback, useEffect } from 'react';
import { blockedNames } from '../../components/duty/blocked';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, Modal, Switch } from 'react-native';
import { showAlert, confirmDialog } from '../../utils/dialog';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { router, useFocusEffect } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { SwapList, Swap } from '../../components/duty/SwapList';
import { SwapSummary } from '../../components/duty/SwapSummary';

import { TopBar, HeaderActions } from '../../components/ui/TopBar';
// pt.418 — Duty Roster module in the app: store managers plan, Store Directors approve, swaps get decided — same APIs as the portal
type Me = { employee_id: string; can_plan: boolean; view_all: boolean; is_owner: boolean; is_hr: boolean; maker_stores: string[]; approver_stores: string[]; stores: string[]; can_hr_approve: boolean; pending: { rosters: number; changes: number; swaps: number }; off_blocked_days?: string[] };
type RosterSum = { roster_id: string; branch: string; date_from: string; date_to: string; status: string; version?: number; staff_count: number; created_by_name?: string; rejected_reason?: string; change_count?: number; edit_count?: number; revision_status?: string | null; revision_by?: string | null };

const STATUS: Record<string, [string, string, string]> = { draft: ['#F1F5F9', '#475569', 'Draft'], pending_director: ['#FEF3C7', '#92400E', 'Awaiting Store Director'], published: ['#DCFCE7', '#047857', 'Published'], rejected: ['#FEE2E2', '#B91C1C', 'Rejected'] };
const nice = (iso: string) => { const d = new Date(iso + 'T00:00:00'); return `${['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][d.getDay()]} ${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`; };
const isoOf = (d: Date) => d.toISOString().slice(0, 10);
const mondays = () => { const d = new Date(); d.setDate(d.getDate() - ((d.getDay() + 6) % 7)); return [0, 1, 2, 3, 4].map((w) => { const x = new Date(d); x.setDate(x.getDate() + w * 7); return isoOf(x); }); };

export default function DutyRosterHome() {
  const user = useAuthStore((s) => s.user);
  const eid = user?.employee_id || '';
  const [me, setMe] = useState<Me | null>(null);
  const [store, setStore] = useState('');
  const [rosters, setRosters] = useState<RosterSum[]>([]);
  const [swaps, setSwaps] = useState<Swap[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [showNew, setShowNew] = useState(false);
  const [newFrom, setNewFrom] = useState(mondays()[1]);
  const [newDays, setNewDays] = useState(7);
  const [copyLast, setCopyLast] = useState(true);
  const [copyFrom, setCopyFrom] = useState<RosterSum | null>(null); // pt.419 — "Repeat last week" pre-fills the sheet from this roster
  const [creating, setCreating] = useState(false);
  const [denied, setDenied] = useState(false);
  const pendingTotal = me ? (me.pending?.rosters || 0) + (me.pending?.changes || 0) + (me.pending?.swaps || 0) : 0;
  const hasInbox = !!me && (me.is_owner || me.can_hr_approve || me.maker_stores.length > 0 || me.approver_stores.length > 0);

  const ALL = '__all__';   // pt.484 — HR / owner land on an all-stores overview (what each store has planned, and its status)
  const load = useCallback(async (st?: string) => {
    if (!eid) return;
    try {
      const m = (await api.get('/duty-roster/me', { params: { employee_id: eid } })).data as Me;
      setMe(m);
      const b = st || store || (m.view_all && !m.maker_stores.length && !m.approver_stores.length ? ALL : '') || m.maker_stores[0] || m.approver_stores[0] || m.stores[0] || '';
      if (!b) { setDenied(true); setLoading(false); return; }
      setStore(b);
      if (b === ALL) {
        const r = await api.get('/duty-roster/rosters', { params: { employee_id: eid, limit: 120 } });
        setRosters(r.data.rosters || []);
        setSwaps([]);
        return;
      }
      const [r, s] = await Promise.all([
        api.get('/duty-roster/rosters', { params: { employee_id: eid, branch: b, limit: 12 } }),
        api.get('/duty-roster/swaps', { params: { employee_id: eid, scope: 'manage', branch: b, limit: 30 } }).catch(() => ({ data: { swaps: [] } })),
      ]);
      setRosters(r.data.rosters || []);
      setSwaps((s.data.swaps || []).filter((x: Swap) => x.status === 'pending_manager' || x.can?.approve));
    } catch (e: any) { if (e?.response?.status === 403) setDenied(true); } finally { setLoading(false); }
  }, [eid, store]);
  useFocusEffect(useCallback(() => { load(); }, [eid])); // eslint-disable-line react-hooks/exhaustive-deps
  const onRefresh = useCallback(async () => { setRefreshing(true); await load(); setRefreshing(false); }, [load]);

  const allView = store === ALL;
  const canPlan = !!me && !allView && (me.is_owner || me.maker_stores.includes(store));
  const canNudge = !!me && (me.is_owner || me.is_hr);
  // pt.485 — nudges already sent today (per store) + digest preview
  const [nudged, setNudged] = useState<Record<string, any>>({});
  const [nudging, setNudging] = useState<string | null>(null);
  useEffect(() => {
    if (!eid || !allView || !canNudge) return;
    api.get('/duty-roster/nudge/today', { params: { employee_id: eid } }).then((r) => setNudged(r.data || {})).catch(() => {});
  }, [eid, allView, canNudge, rosters]);
  const nudge = async (branch: string, state: string) => {
    const ok = await confirmDialog(`Nudge ${branch}?`, state === 'pending' ? `WhatsApp the Store Director(s) to approve this week's roster.` : `WhatsApp the store manager(s) to plan and send this week's roster.`, 'Send WhatsApp');
    if (!ok) return;
    setNudging(branch);
    try {
      const r = await api.post('/duty-roster/nudge', { branch }, { params: { employee_id: eid } });
      if (r.data?.already) {
        const l = r.data.last;
        const again = await confirmDialog('Already nudged today', `${l.by_name || l.by} nudged ${branch} at ${new Date(l.at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}. Send again?`, 'Send again');
        if (again) {
          const r2 = await api.post('/duty-roster/nudge', { branch, force: true }, { params: { employee_id: eid } });
          showAlert('Sent', `WhatsApp sent to ${(r2.data.to || []).map((x: any) => x.name).join(', ')}`);
        }
      } else {
        showAlert('Sent', `WhatsApp sent to ${(r.data.to || []).map((x: any) => x.name).join(', ') || 'the store'} for week ${r.data.week}.`);
      }
      const t = await api.get('/duty-roster/nudge/today', { params: { employee_id: eid } }); setNudged(t.data || {});
    } catch (e: any) { showAlert('Could not nudge', e?.response?.data?.detail || 'Try again'); } finally { setNudging(null); }
  };
  const previewDigest = async (sendMe: boolean) => {
    try {
      const r = await api.post('/duty-roster/digest/run', null, { params: { employee_id: eid, dry_run: !sendMe, only_me: sendMe } });
      if (sendMe) showAlert('Digest sent to you', `Week ${r.data.week || ''}: check WhatsApp / the bell.`);
      else showAlert(`Monday digest preview · goes to ${(r.data.would_notify || []).length} people`, r.data.text || '');
    } catch (e: any) { showAlert('Digest', e?.response?.data?.detail || 'Try again'); }
  };
  // pt.484 — per-store overview: latest roster for each store (or none yet)
  const overview = React.useMemo(() => {
    if (!me || !allView) return [];
    const byStore: Record<string, RosterSum[]> = {};
    rosters.forEach((r) => { (byStore[r.branch] = byStore[r.branch] || []).push(r); });
    return me.stores.map((b) => {
      const list = (byStore[b] || []).sort((x, y) => y.date_from.localeCompare(x.date_from));
      const today = isoOf(new Date());
      const live = list.find((r) => r.status === 'published' && r.date_from <= today && r.date_to >= today);
      const waiting = list.filter((r) => r.status === 'pending_director' || r.revision_status === 'pending_director').length;
      const drafts = list.filter((r) => r.status === 'draft').length;
      return { branch: b, latest: list[0], live, waiting, drafts, count: list.length };
    });
  }, [me, rosters, allView]);
  const dayAfter = (iso: string) => { const d = new Date(iso + 'T00:00:00'); d.setDate(d.getDate() + 1); return isoOf(d); };
  const lengthOf = (r: RosterSum) => Math.round((new Date(r.date_to + 'T00:00:00').getTime() - new Date(r.date_from + 'T00:00:00').getTime()) / 864e5) + 1;
  const openNew = (from?: RosterSum) => { setCopyFrom(from || null); setNewFrom(from ? dayAfter(from.date_to) : mondays()[1]); setNewDays(from ? lengthOf(from) : 7); setCopyLast(true); setShowNew(true); };
  const canRepeat = (r: RosterSum) => canPlan && r.status === 'published' && !rosters.some((x) => x.status !== 'rejected' && x.date_from === dayAfter(r.date_to));
  const create = async () => {
    setCreating(true);
    try {
      const last = copyFrom || rosters.find((r) => r.status === 'published' || r.status === 'pending_director');
      const r = await api.post('/duty-roster/rosters', { employee_id: eid, branch: store, date_from: newFrom, days: newDays, copy_from: copyLast && last ? last.roster_id : undefined });
      setShowNew(false);
      router.push(`/duty-roster/${r.data.roster_id}` as any);
    } catch (e: any) {
      const d = e?.response?.data?.detail; showAlert('Cannot create', typeof d === 'string' ? d : (d?.detail || 'Please try again'));
    } finally { setCreating(false); }
  };

  if (loading) return <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}><View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View></SafeAreaView>;
  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      <TopBar compact title="Duty Roster" right={<HeaderActions><TouchableOpacity onPress={() => router.push('/attendance/my-roster' as any)} testID="dr-my-duty"><Ionicons name="person-circle-outline" size={26} color={Colors.primary} /></TouchableOpacity></HeaderActions>} />
      {denied || !me ? (
        <View style={styles.center} testID="dr-denied"><Ionicons name="lock-closed-outline" size={44} color="#CBD5E1" /><Text style={styles.emptyTitle}>No roster authority yet</Text><Text style={styles.emptySub}>Ask HR or the owner to tick Duty Roster for you in Portal Access, or to list you as planner for your store.</Text></View>
      ) : (
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 40 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}>
          {me.stores.length > 1 && (
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 12 }}>
              {me.view_all && <TouchableOpacity onPress={() => { setStore(ALL); setLoading(true); load(ALL); }} style={[styles.chip, allView && styles.chipOn]} testID="dr-store-all"><Text style={[styles.chipText, allView && { color: '#fff' }]}>All stores</Text></TouchableOpacity>}
              {me.stores.map((b) => <TouchableOpacity key={b} onPress={() => { setStore(b); setLoading(true); load(b); }} style={[styles.chip, store === b && styles.chipOn]} testID={`dr-store-${b}`}><Text style={[styles.chipText, store === b && { color: '#fff' }]}>{b}</Text></TouchableOpacity>)}
            </ScrollView>
          )}
          <View style={styles.roleRow} testID="dr-role">
            <Text style={styles.roleText}>{allView ? `All stores · ${me.is_owner ? 'Owner' : 'HR'} — every store's roster, any status` : `${store} · ${me.is_owner ? 'Owner' : me.maker_stores.includes(store) ? 'Store manager — you plan' : me.approver_stores.includes(store) ? 'Store Director — you approve' : me.view_all ? 'HR — final approval of changes' : 'Viewer'}`}</Text>
          </View>
          {hasInbox && (
            <TouchableOpacity style={styles.inboxBtn} onPress={() => router.push('/duty-roster/inbox' as any)} testID="dr-inbox">
              <Ionicons name="checkmark-done-circle-outline" size={20} color="#92400E" />
              <Text style={styles.inboxText}>Approvals inbox</Text>
              <View style={[styles.countPill, pendingTotal === 0 && { backgroundColor: '#DCFCE7' }]}><Text style={[styles.countText, pendingTotal === 0 && { color: '#047857' }]} testID="dr-inbox-badge">{pendingTotal}</Text></View>
              <Ionicons name="chevron-forward" size={16} color="#92400E" />
            </TouchableOpacity>
          )}
          {(canPlan || (!!me && !allView && (me.is_owner || me.is_hr || me.approver_stores.includes(store)))) && (
            <View style={{ flexDirection: 'row', gap: 8 }}>
              <TouchableOpacity style={[styles.woBtn, { flex: 1 }]} onPress={() => router.push(`/duty-roster/weekly-off?branch=${encodeURIComponent(store)}` as any)} testID="dr-weekly-off">
                <Ionicons name="calendar-clear-outline" size={18} color="#9A3412" />
                <Text style={styles.woText}>Weekly offs</Text>
                <Ionicons name="chevron-forward" size={16} color="#9A3412" />
              </TouchableOpacity>
              <TouchableOpacity style={[styles.woBtn, { flex: 1, backgroundColor: '#EFF6FF', borderColor: '#BFDBFE' }]} onPress={() => router.push(`/duty-roster/fairness?branch=${encodeURIComponent(store)}` as any)} testID="dr-fairness">
                <Ionicons name="podium-outline" size={18} color="#1D4ED8" />
                <Text style={[styles.woText, { color: '#1D4ED8' }]}>Fairness</Text>
                <Ionicons name="chevron-forward" size={16} color="#1D4ED8" />
              </TouchableOpacity>
            </View>
          )}
          {canPlan && (
            <TouchableOpacity style={styles.newBtn} onPress={() => openNew()} testID="dr-new">
              <Ionicons name="add-circle" size={20} color="#fff" /><Text style={styles.newText}>New roster</Text>
            </TouchableOpacity>
          )}
          {allView && (
            <View testID="dr-overview">
              <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
                <Text style={styles.section}>Store by store</Text>
                {canNudge && (
                  <View style={{ flexDirection: 'row', gap: 12 }}>
                    <TouchableOpacity onPress={() => previewDigest(false)} testID="dr-digest-preview"><Text style={{ fontSize: 12, color: '#0F766E', fontWeight: '700' }}>Monday digest</Text></TouchableOpacity>
                    <TouchableOpacity onPress={() => previewDigest(true)} testID="dr-digest-send-me"><Text style={{ fontSize: 12, color: '#0F766E', fontWeight: '700' }}>Send me now</Text></TouchableOpacity>
                  </View>
                )}
              </View>
              {overview.map((o) => {
                const st = o.latest ? (STATUS[o.latest.status] || ['#F1F5F9', '#475569', o.latest.status]) : ['#FEE2E2', '#B91C1C', 'No roster yet'];
                const weekState = o.live ? 'published' : (o.waiting ? 'pending' : (o.drafts ? 'draft' : 'none'));
                const n = nudged[o.branch];
                return (
                  <TouchableOpacity key={o.branch} style={styles.card} onPress={() => { if (o.latest) router.push(`/duty-roster/${o.latest.roster_id}` as any); else { setStore(o.branch); setLoading(true); load(o.branch); } }} testID={`dr-overview-${o.branch}`}>
                    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.cardTitle}>{o.branch}</Text>
                        {o.latest ? (
                          <Text style={styles.cardSub}>Latest {nice(o.latest.date_from)} → {nice(o.latest.date_to)}{o.latest.created_by_name ? ` · by ${o.latest.created_by_name}` : ''} · {o.count} roster{o.count === 1 ? '' : 's'}</Text>
                        ) : (
                          <Text style={[styles.cardSub, { color: '#B91C1C' }]}>The store has not planned any week yet.</Text>
                        )}
                        {(o.waiting > 0 || o.drafts > 0) && <Text style={[styles.cardSub, { color: '#92400E', fontWeight: '700' }]}>{[o.waiting ? `${o.waiting} waiting for approval` : '', o.drafts ? `${o.drafts} draft${o.drafts === 1 ? '' : 's'} in progress` : ''].filter(Boolean).join(' · ')}</Text>}
                        {!o.live && o.latest && <Text style={[styles.cardSub, { color: '#B91C1C' }]}>No published roster for this week</Text>}
                        {!!n && <Text style={[styles.cardSub, { color: '#0F766E' }]}>Nudged today {new Date(n.at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} by {n.by_name || n.by} → {(n.to || []).map((x: any) => x.name).join(', ')}</Text>}
                      </View>
                      <View style={[styles.badge, { backgroundColor: st[0] }]}><Text style={[styles.badgeText, { color: st[1] }]}>{st[2]}</Text></View>
                      <Ionicons name="chevron-forward" size={18} color="#94A3B8" />
                    </View>
                    {canNudge && !o.live && (
                      <TouchableOpacity onPress={() => nudge(o.branch, weekState)} disabled={nudging === o.branch} style={styles.nudgeBtn} testID={`dr-nudge-${o.branch}`}>
                        <Ionicons name="logo-whatsapp" size={14} color="#fff" />
                        <Text style={styles.nudgeTxt}>{nudging === o.branch ? 'Sending…' : weekState === 'pending' ? 'Nudge director to approve' : weekState === 'draft' ? 'Nudge manager to send the draft' : 'Nudge manager to plan this week'}</Text>
                      </TouchableOpacity>
                    )}
                  </TouchableOpacity>
                );
              })}
            </View>
          )}
          <Text style={styles.section}>{allView ? 'All rosters (newest first)' : 'Rosters'}</Text>
          {rosters.length === 0 && <View style={styles.empty} testID="dr-empty"><Text style={styles.emptySub}>{allView ? 'No store has planned a roster yet.' : `No roster planned for ${store} yet.`}</Text></View>}
          {rosters.map((r) => {
            const st = STATUS[r.status] || ['#F1F5F9', '#475569', r.status];
            return (
              <View key={r.roster_id} style={styles.card}>
                <TouchableOpacity style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }} onPress={() => router.push(`/duty-roster/${r.roster_id}` as any)} testID={`dr-roster-${r.roster_id}`}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.cardTitle}>{allView ? `${r.branch} · ` : ''}{nice(r.date_from)} → {nice(r.date_to)}</Text>
                    <Text style={styles.cardSub}>{r.staff_count} staff{r.version ? ` · v${r.version}` : ''}{r.status === 'published' ? ` · edited ${r.edit_count || 0}×` : ''}{r.change_count ? ` · ${r.change_count} change(s)` : ''}{r.created_by_name ? ` · by ${r.created_by_name}` : ''}</Text>
                    {!!r.revision_status && <Text style={[styles.cardSub, { color: '#92400E', fontWeight: '700' }]} testID={`dr-roster-rev-${r.roster_id}`}>{r.revision_status === 'pending_director' ? `Edit by ${r.revision_by || 'manager'} waiting for the store head` : 'Edit in progress — not sent yet'}</Text>}
                    {!!r.rejected_reason && <Text style={[styles.cardSub, { color: '#B91C1C' }]}>Rejected: {r.rejected_reason}</Text>}
                  </View>
                  <View style={[styles.badge, { backgroundColor: st[0] }]}><Text style={[styles.badgeText, { color: st[1] }]}>{st[2]}</Text></View>
                  <Ionicons name="chevron-forward" size={18} color="#94A3B8" />
                </TouchableOpacity>
                {canRepeat(r) && (
                  <TouchableOpacity style={styles.repeatBtn} onPress={() => openNew(r)} testID={`dr-repeat-${r.roster_id}`}>
                    <Ionicons name="repeat" size={16} color={Colors.primary} /><Text style={styles.repeatText}>Repeat for the week of {nice(dayAfter(r.date_to))}</Text>
                  </TouchableOpacity>
                )}
              </View>
            );
          })}
          {swaps.length > 0 && <View style={{ marginTop: 16 }}><Text style={styles.section}>Shift swaps to decide</Text><SwapList swaps={swaps} employeeId={eid} onChanged={load} manage /></View>}
          {hasInbox && <SwapSummary employeeId={eid} branch={allView ? undefined : store} />}
        </ScrollView>
      )}
      <Modal visible={showNew} transparent animationType="slide" onRequestClose={() => setShowNew(false)}>
        <View style={styles.backdrop}>
          <View style={styles.sheet} testID="dr-new-sheet">
            <View style={styles.sheetHead}><Text style={styles.sheetTitle}>{copyFrom ? 'Repeat roster' : 'New roster'} · {store}</Text><TouchableOpacity onPress={() => setShowNew(false)}><Ionicons name="close" size={22} color="#64748B" /></TouchableOpacity></View>
            {!!copyFrom && <Text style={styles.repeatHint} testID="dr-new-repeat-hint">Same pattern as {nice(copyFrom.date_from)} → {nice(copyFrom.date_to)}, shifted forward. Weekly offs that would land on a blocked day are dropped — adjust, then submit.</Text>}
            <Text style={styles.label}>Week starting (Monday)</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false}>
              {(copyFrom && !mondays().includes(newFrom) ? [newFrom, ...mondays()] : mondays()).map((m) => <TouchableOpacity key={m} onPress={() => setNewFrom(m)} style={[styles.chip, newFrom === m && styles.chipOn]} testID={`dr-new-from-${m}`}><Text style={[styles.chipText, newFrom === m && { color: '#fff' }]}>{nice(m)}</Text></TouchableOpacity>)}
            </ScrollView>
            <Text style={styles.label}>Length</Text>
            <View style={{ flexDirection: 'row', gap: 8 }}>
              {([3, 7, 14].includes(newDays) ? [3, 7, 14] : [3, 7, 14, newDays]).map((n) => <TouchableOpacity key={n} onPress={() => setNewDays(n)} style={[styles.chip, newDays === n && styles.chipOn]} testID={`dr-new-days-${n}`}><Text style={[styles.chipText, newDays === n && { color: '#fff' }]}>{n === 7 ? '1 week' : n === 14 ? '2 weeks' : `${n} days`}</Text></TouchableOpacity>)}
            </View>
            <View style={styles.switchRow}><Text style={styles.switchText}>{copyFrom ? `Start from that roster's pattern` : `Start from the last roster's pattern`}</Text><Switch value={copyLast} onValueChange={setCopyLast} testID="dr-new-copy" /></View>
            <TouchableOpacity onPress={create} disabled={creating} style={[styles.newBtn, { marginTop: 14 }, creating && { opacity: 0.6 }]} testID="dr-new-create"><Text style={styles.newText}>{creating ? 'Creating…' : copyFrom ? 'Create & open' : 'Create draft'}</Text></TouchableOpacity>
            <Text style={styles.hint}>Approved leave is filled in as LEAVE automatically. {blockedNames(me?.off_blocked_days) ? `Weekly off is not allowed on ${blockedNames(me?.off_blocked_days)}.` : ''}</Text>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingVertical: 12, backgroundColor: Colors.white, borderBottomWidth: 1, borderBottomColor: Colors.border },
  headerTitle: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 30 },
  chip: { borderWidth: 1, borderColor: '#E2E8F0', backgroundColor: '#fff', borderRadius: 999, paddingHorizontal: 14, paddingVertical: 8, marginRight: 8 },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipText: { fontSize: 13, fontWeight: '700', color: '#334155' },
  roleRow: { backgroundColor: '#F5F3FF', borderRadius: 10, padding: 10, marginBottom: 12 },
  roleText: { fontSize: 12.5, color: '#5B21B6', fontWeight: '700' },
  newBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: Colors.primary, borderRadius: 12, paddingVertical: 13, marginBottom: 16 },
  newText: { color: '#fff', fontWeight: '800', fontSize: 15 },
  section: { fontSize: 12, fontWeight: '800', color: '#64748B', letterSpacing: 0.6, marginBottom: 8, textTransform: 'uppercase' },
  card: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: '#E2E8F0', padding: 14, marginBottom: 10 },
  repeatBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 10, paddingTop: 10, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  repeatText: { fontSize: 12.5, fontWeight: '800', color: Colors.primary },
  repeatHint: { fontSize: 12, color: '#5B21B6', backgroundColor: '#F5F3FF', borderRadius: 8, padding: 8, marginTop: 6, lineHeight: 17 },
  inboxBtn: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 12, paddingVertical: 11, paddingHorizontal: 12, marginBottom: 12 },
  woBtn: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#FFF7ED', borderWidth: 1, borderColor: '#FDBA74', borderRadius: 12, paddingVertical: 11, paddingHorizontal: 12, marginBottom: 12 },
  woText: { flex: 1, fontSize: 14, fontWeight: '800', color: '#9A3412' },
  inboxText: { flex: 1, fontSize: 14, fontWeight: '800', color: '#92400E' },
  countPill: { minWidth: 26, height: 26, borderRadius: 13, backgroundColor: '#FEF3C7', alignItems: 'center', justifyContent: 'center', paddingHorizontal: 7 },
  countText: { fontSize: 12.5, fontWeight: '800', color: '#92400E' },
  cardTitle: { fontSize: 15, fontWeight: '800', color: '#1E293B' },
  cardSub: { fontSize: 12, color: '#64748B', marginTop: 2 },
  badge: { borderRadius: 999, paddingHorizontal: 10, paddingVertical: 4 },
  badgeText: { fontSize: 11, fontWeight: '800' },
  nudgeBtn: { marginTop: 10, alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#15803D', borderRadius: 8, paddingHorizontal: 12, paddingVertical: 7 },
  nudgeTxt: { color: '#fff', fontSize: 12, fontWeight: '700' },
  empty: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: '#E2E8F0', borderStyle: 'dashed', padding: 22, alignItems: 'center' },
  emptyTitle: { fontSize: 16, fontWeight: '800', color: '#334155', marginTop: 12 },
  emptySub: { fontSize: 13, color: '#64748B', textAlign: 'center', lineHeight: 19, marginTop: 6 },
  backdrop: { flex: 1, backgroundColor: 'rgba(15,23,42,0.45)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 18, paddingBottom: 30 },
  sheetHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 },
  sheetTitle: { fontSize: 16, fontWeight: '800', color: '#1E293B' },
  label: { fontSize: 12, fontWeight: '800', color: '#475569', marginTop: 12, marginBottom: 8 },
  switchRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 14 },
  switchText: { fontSize: 13.5, color: '#334155', fontWeight: '600' },
  hint: { fontSize: 11.5, color: '#94A3B8', marginTop: 10, lineHeight: 16 },
});
