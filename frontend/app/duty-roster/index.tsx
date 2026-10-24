import React, { useEffect, useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, Modal, Alert, Switch } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { SwapList, Swap } from '../../components/duty/SwapList';

// pt.418 — Duty Roster module in the app: store managers plan, Store Directors approve, swaps get decided — same APIs as the portal
type Me = { employee_id: string; can_plan: boolean; view_all: boolean; is_owner: boolean; maker_stores: string[]; approver_stores: string[]; stores: string[]; can_hr_approve: boolean; pending: { rosters: number; changes: number; swaps: number } };
type RosterSum = { roster_id: string; branch: string; date_from: string; date_to: string; status: string; version?: number; staff_count: number; created_by_name?: string; rejected_reason?: string; change_count?: number };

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
  const [creating, setCreating] = useState(false);
  const [denied, setDenied] = useState(false);

  const load = useCallback(async (st?: string) => {
    if (!eid) return;
    try {
      const m = (await api.get('/duty-roster/me', { params: { employee_id: eid } })).data as Me;
      setMe(m);
      const b = st || store || m.maker_stores[0] || m.approver_stores[0] || m.stores[0] || '';
      if (!b) { setDenied(true); setLoading(false); return; }
      setStore(b);
      const [r, s] = await Promise.all([
        api.get('/duty-roster/rosters', { params: { employee_id: eid, branch: b, limit: 12 } }),
        api.get('/duty-roster/swaps', { params: { employee_id: eid, scope: 'manage', branch: b, limit: 30 } }).catch(() => ({ data: { swaps: [] } })),
      ]);
      setRosters(r.data.rosters || []);
      setSwaps((s.data.swaps || []).filter((x: Swap) => x.status === 'pending_manager' || x.can?.approve));
    } catch (e: any) { if (e?.response?.status === 403) setDenied(true); } finally { setLoading(false); }
  }, [eid, store]);
  useEffect(() => { load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const onRefresh = useCallback(async () => { setRefreshing(true); await load(); setRefreshing(false); }, [load]);

  const canPlan = !!me && (me.is_owner || me.maker_stores.includes(store));
  const create = async () => {
    setCreating(true);
    try {
      const last = rosters.find((r) => r.status === 'published' || r.status === 'pending_director');
      const r = await api.post('/duty-roster/rosters', { employee_id: eid, branch: store, date_from: newFrom, days: newDays, copy_from: copyLast && last ? last.roster_id : undefined });
      setShowNew(false);
      router.push(`/duty-roster/${r.data.roster_id}` as any);
    } catch (e: any) {
      const d = e?.response?.data?.detail; Alert.alert('Cannot create', typeof d === 'string' ? d : (d?.detail || 'Please try again'));
    } finally { setCreating(false); }
  };

  if (loading) return <SafeAreaView style={styles.container}><View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View></SafeAreaView>;
  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton testID="dr-back" />
        <Text style={styles.headerTitle}>Duty Roster</Text>
        <TouchableOpacity onPress={() => router.push('/attendance/my-roster' as any)} testID="dr-my-duty"><Ionicons name="person-circle-outline" size={26} color={Colors.primary} /></TouchableOpacity>
      </View>
      {denied || !me ? (
        <View style={styles.center} testID="dr-denied"><Ionicons name="lock-closed-outline" size={44} color="#CBD5E1" /><Text style={styles.emptyTitle}>No roster authority yet</Text><Text style={styles.emptySub}>Ask HR or the owner to tick Duty Roster for you in Portal Access, or to list you as planner for your store.</Text></View>
      ) : (
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 40 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}>
          {me.stores.length > 1 && (
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 12 }}>
              {me.stores.map((b) => <TouchableOpacity key={b} onPress={() => { setStore(b); setLoading(true); load(b); }} style={[styles.chip, store === b && styles.chipOn]} testID={`dr-store-${b}`}><Text style={[styles.chipText, store === b && { color: '#fff' }]}>{b}</Text></TouchableOpacity>)}
            </ScrollView>
          )}
          <View style={styles.roleRow} testID="dr-role">
            <Text style={styles.roleText}>{store} · {me.is_owner ? 'Owner' : me.maker_stores.includes(store) ? 'Store manager — you plan' : me.approver_stores.includes(store) ? 'Store Director — you approve' : me.view_all ? 'HR — final approval of changes' : 'Viewer'}</Text>
          </View>
          {canPlan && (
            <TouchableOpacity style={styles.newBtn} onPress={() => setShowNew(true)} testID="dr-new">
              <Ionicons name="add-circle" size={20} color="#fff" /><Text style={styles.newText}>New roster</Text>
            </TouchableOpacity>
          )}
          <Text style={styles.section}>Rosters</Text>
          {rosters.length === 0 && <View style={styles.empty} testID="dr-empty"><Text style={styles.emptySub}>No roster planned for {store} yet.</Text></View>}
          {rosters.map((r) => {
            const st = STATUS[r.status] || ['#F1F5F9', '#475569', r.status];
            return (
              <TouchableOpacity key={r.roster_id} style={styles.card} onPress={() => router.push(`/duty-roster/${r.roster_id}` as any)} testID={`dr-roster-${r.roster_id}`}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.cardTitle}>{nice(r.date_from)} → {nice(r.date_to)}</Text>
                  <Text style={styles.cardSub}>{r.staff_count} staff{r.version ? ` · v${r.version}` : ''}{r.change_count ? ` · ${r.change_count} change(s)` : ''}{r.created_by_name ? ` · by ${r.created_by_name}` : ''}</Text>
                  {!!r.rejected_reason && <Text style={[styles.cardSub, { color: '#B91C1C' }]}>Rejected: {r.rejected_reason}</Text>}
                </View>
                <View style={[styles.badge, { backgroundColor: st[0] }]}><Text style={[styles.badgeText, { color: st[1] }]}>{st[2]}</Text></View>
                <Ionicons name="chevron-forward" size={18} color="#94A3B8" />
              </TouchableOpacity>
            );
          })}
          {swaps.length > 0 && <View style={{ marginTop: 16 }}><Text style={styles.section}>Shift swaps to decide</Text><SwapList swaps={swaps} employeeId={eid} onChanged={load} manage /></View>}
        </ScrollView>
      )}
      <Modal visible={showNew} transparent animationType="slide" onRequestClose={() => setShowNew(false)}>
        <View style={styles.backdrop}>
          <View style={styles.sheet} testID="dr-new-sheet">
            <View style={styles.sheetHead}><Text style={styles.sheetTitle}>New roster · {store}</Text><TouchableOpacity onPress={() => setShowNew(false)}><Ionicons name="close" size={22} color="#64748B" /></TouchableOpacity></View>
            <Text style={styles.label}>Week starting (Monday)</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false}>
              {mondays().map((m) => <TouchableOpacity key={m} onPress={() => setNewFrom(m)} style={[styles.chip, newFrom === m && styles.chipOn]} testID={`dr-new-from-${m}`}><Text style={[styles.chipText, newFrom === m && { color: '#fff' }]}>{nice(m)}</Text></TouchableOpacity>)}
            </ScrollView>
            <Text style={styles.label}>Length</Text>
            <View style={{ flexDirection: 'row', gap: 8 }}>
              {[3, 7, 14].map((n) => <TouchableOpacity key={n} onPress={() => setNewDays(n)} style={[styles.chip, newDays === n && styles.chipOn]} testID={`dr-new-days-${n}`}><Text style={[styles.chipText, newDays === n && { color: '#fff' }]}>{n === 7 ? '1 week' : n === 14 ? '2 weeks' : '3 days'}</Text></TouchableOpacity>)}
            </View>
            <View style={styles.switchRow}><Text style={styles.switchText}>Start from the last roster's pattern</Text><Switch value={copyLast} onValueChange={setCopyLast} testID="dr-new-copy" /></View>
            <TouchableOpacity onPress={create} disabled={creating} style={[styles.newBtn, { marginTop: 14 }, creating && { opacity: 0.6 }]} testID="dr-new-create"><Text style={styles.newText}>{creating ? 'Creating…' : 'Create draft'}</Text></TouchableOpacity>
            <Text style={styles.hint}>Approved leave is filled in as LEAVE automatically. Weekly off is not allowed on Friday, Saturday or Sunday.</Text>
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
  card: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: '#E2E8F0', padding: 14, marginBottom: 10 },
  cardTitle: { fontSize: 15, fontWeight: '800', color: '#1E293B' },
  cardSub: { fontSize: 12, color: '#64748B', marginTop: 2 },
  badge: { borderRadius: 999, paddingHorizontal: 10, paddingVertical: 4 },
  badgeText: { fontSize: 11, fontWeight: '800' },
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
