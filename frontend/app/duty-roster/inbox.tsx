import React, { useEffect, useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, Modal, TextInput } from 'react-native';
import { confirmDialog, showAlert } from '../../utils/dialog';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { SwapList, Swap } from '../../components/duty/SwapList';
import { CoverList, Cover } from '../../components/duty/CoverList';
import { SickNoteCard, SickNote } from '../../components/duty/SickNoteCard';

// pt.419 — one approvals inbox: rosters awaiting the Store Director, change requests (Director → HR / owner), shift swaps (store manager)
type RosterSum = { roster_id: string; branch: string; date_from: string; date_to: string; staff_count: number; created_by_name?: string; submitted_at?: string; revision_status?: string | null; revision_by?: string | null };
type Change = { change_id: string; roster_id: string; branch: string; status: string; requested_by_name: string; requested_at: string; items: { name: string; date: string; from_label: string; to_label: string; reason: string }[]; can: { decide: boolean } };
type Inbox = { rosters: RosterSum[]; changes: Change[]; swaps: Swap[]; covers: Cover[]; sick_notes: SickNote[]; counts: { rosters: number; changes: number; swaps: number; covers: number; sick_notes: number; total: number } };

const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const nice = (iso: string) => { const d = new Date(iso + 'T00:00:00'); return `${DOW[d.getDay()]} ${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`; };
const ago = (iso?: string) => { if (!iso) return ''; const h = Math.round((Date.now() - new Date(iso).getTime()) / 36e5); return h < 1 ? 'just now' : h < 24 ? `${h} h ago` : `${Math.round(h / 24)} d ago`; };

export default function ApprovalsInbox() {
  const user = useAuthStore((s) => s.user);
  const eid = user?.employee_id || '';
  const [data, setData] = useState<Inbox | null>(null);
  const [denied, setDenied] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [busy, setBusy] = useState('');
  const [reject, setReject] = useState<{ kind: 'roster' | 'change'; id: string; title: string } | null>(null);
  const [reason, setReason] = useState('');

  const load = useCallback(async () => {
    if (!eid) return;
    try { setData((await api.get('/duty-roster/inbox', { params: { employee_id: eid } })).data); }
    catch (e: any) { if (e?.response?.status === 403) setDenied(true); }
  }, [eid]);
  useEffect(() => { load(); }, [load]);
  const onRefresh = useCallback(async () => { setRefreshing(true); await load(); setRefreshing(false); }, [load]);

  const act = async (key: string, url: string, body: any, done?: string) => {
    setBusy(key);
    try { await api.post(url, { employee_id: eid, ...body }); setReject(null); setReason(''); if (done) showAlert('Done', done); await load(); }
    catch (e: any) { const d = e?.response?.data?.detail; showAlert('Not applied', typeof d === 'string' ? d : (d?.detail || 'Please try again')); }
    finally { setBusy(''); }
  };

  if (denied) return <SafeAreaView style={styles.container}><View style={styles.header}><BackButton testID="dr-inbox-back" /><Text style={styles.headerTitle}>Approvals</Text><View style={{ width: 26 }} /></View><View style={styles.center} testID="dr-inbox-denied"><Ionicons name="lock-closed-outline" size={44} color="#CBD5E1" /><Text style={styles.emptyTitle}>Nothing for you to approve</Text><Text style={styles.emptySub}>Only store managers, Store Directors, HR and the owner have an approvals inbox.</Text></View></SafeAreaView>;
  if (!data) return <SafeAreaView style={styles.container}><View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View></SafeAreaView>;

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton testID="dr-inbox-back" />
        <Text style={styles.headerTitle}>Approvals</Text>
        <View style={[styles.countPill, data.counts.total === 0 && { backgroundColor: '#DCFCE7' }]} testID="dr-inbox-count"><Text style={[styles.countText, data.counts.total === 0 && { color: '#047857' }]}>{data.counts.total}</Text></View>
      </View>
      <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 40 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}>
        {data.counts.total === 0 && <View style={styles.empty} testID="dr-inbox-empty"><Ionicons name="checkmark-done-circle-outline" size={40} color="#047857" /><Text style={styles.emptyTitle}>All caught up</Text><Text style={styles.emptySub}>No rosters, today's changes, shift swaps, emergency covers or sick notes are waiting for you.</Text></View>}

        {data.rosters.length > 0 && <Text style={styles.section} testID="dr-inbox-rosters">Rosters awaiting your approval · {data.rosters.length}</Text>}
        {data.rosters.map((r) => (
          <View key={r.roster_id} style={styles.card} testID={`dr-inbox-roster-${r.roster_id}`}>
            <TouchableOpacity onPress={() => router.push(`/duty-roster/${r.roster_id}` as any)} style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }} testID={`dr-inbox-roster-open-${r.roster_id}`}>
              <View style={{ flex: 1 }}>
                <Text style={styles.title}>{r.branch} · {nice(r.date_from)} → {nice(r.date_to)}</Text>
                <Text style={styles.sub}>{r.revision_status === 'pending_director' ? `Change to the approved week by ${r.revision_by || '—'}` : `${r.staff_count} staff · planned by ${r.created_by_name || '—'}`}{r.submitted_at && r.revision_status !== 'pending_director' ? ` · sent ${ago(r.submitted_at)}` : ''}</Text>
              </View>
              <Text style={styles.link}>Review</Text><Ionicons name="chevron-forward" size={16} color={Colors.primary} />
            </TouchableOpacity>
            <View style={styles.actions}>
              <TouchableOpacity disabled={!!busy} onPress={async () => { const rev = r.revision_status === 'pending_director'; if (await confirmDialog(rev ? 'Approve the change?' : 'Approve & publish?', rev ? `${r.branch} ${nice(r.date_from)} → ${nice(r.date_to)}: only the staff whose days changed are notified.` : `${r.branch} ${nice(r.date_from)} → ${nice(r.date_to)}: staff get a WhatsApp + app notification.`, 'Approve')) act(r.roster_id, `/duty-roster/rosters/${r.roster_id}/approve`, {}, rev ? 'Change approved — the staff concerned were told.' : 'Roster published.'); }} style={[styles.btn, { backgroundColor: '#047857' }, !!busy && { opacity: 0.5 }]} testID={`dr-inbox-roster-approve-${r.roster_id}`}><Text style={styles.btnText}>{busy === r.roster_id ? 'Working…' : r.revision_status === 'pending_director' ? 'Approve change' : 'Approve & publish'}</Text></TouchableOpacity>
              <TouchableOpacity disabled={!!busy} onPress={() => { setReject({ kind: 'roster', id: r.roster_id, title: `${r.branch} ${nice(r.date_from)}` }); setReason(''); }} style={[styles.btn, styles.btnOutline]} testID={`dr-inbox-roster-reject-${r.roster_id}`}><Text style={[styles.btnText, { color: '#B91C1C' }]}>Send back</Text></TouchableOpacity>
            </View>
          </View>
        ))}

        {data.changes.length > 0 && <Text style={[styles.section, { marginTop: 14 }]} testID="dr-inbox-changes">Change requests · {data.changes.length}</Text>}
        {data.changes.map((c) => (
          <View key={c.change_id} style={[styles.card, { borderColor: '#DDD6FE' }]} testID={`dr-inbox-change-${c.change_id}`}>
            <TouchableOpacity onPress={() => router.push(`/duty-roster/${c.roster_id}` as any)} testID={`dr-inbox-change-open-${c.change_id}`}>
              <Text style={styles.title}>{c.branch} · by {c.requested_by_name} <Text style={{ color: c.status === 'pending_hr' ? '#6D28D9' : '#92400E' }}>· {c.status === 'pending_hr' ? 'awaiting HR / owner' : 'awaiting Store Director'}</Text></Text>
              <Text style={styles.sub}>{ago(c.requested_at)}</Text>
            </TouchableOpacity>
            {c.items.map((it, i) => <Text key={i} style={styles.item}>{it.name} · {nice(it.date)}: {it.from_label} → <Text style={{ fontWeight: '800', color: '#1E293B' }}>{it.to_label}</Text> — {it.reason}</Text>)}
            {c.can.decide && (
              <View style={styles.actions}>
                <TouchableOpacity disabled={!!busy} onPress={() => act(c.change_id, `/duty-roster/changes/${c.change_id}/approve`, {}, c.status === 'pending_hr' ? 'Change applied — staff notified.' : 'Approved — now with HR / owner for the final approval.')} style={[styles.btn, { backgroundColor: c.status === 'pending_hr' ? '#6D28D9' : '#047857' }, !!busy && { opacity: 0.5 }]} testID={`dr-inbox-change-approve-${c.change_id}`}><Text style={styles.btnText}>{busy === c.change_id ? 'Working…' : c.status === 'pending_hr' ? 'Final approve' : 'Approve'}</Text></TouchableOpacity>
                <TouchableOpacity disabled={!!busy} onPress={() => { setReject({ kind: 'change', id: c.change_id, title: `${c.branch} change by ${c.requested_by_name}` }); setReason(''); }} style={[styles.btn, styles.btnOutline]} testID={`dr-inbox-change-reject-${c.change_id}`}><Text style={[styles.btnText, { color: '#B91C1C' }]}>Reject</Text></TouchableOpacity>
              </View>
            )}
          </View>
        ))}

        {data.swaps.length > 0 && <View style={{ marginTop: 14 }}><Text style={styles.section} testID="dr-inbox-swaps">Shift swaps to decide · {data.swaps.length}</Text><SwapList swaps={data.swaps} employeeId={eid} onChanged={load} manage /></View>}
        {(data.covers || []).length > 0 && <View style={{ marginTop: 14 }}><Text style={styles.section} testID="dr-inbox-covers">Emergency cover — pick who covers · {data.covers.length}</Text><CoverList covers={data.covers} employeeId={eid} onChanged={load} manage /></View>}
        {(data.sick_notes || []).length > 0 && <View style={{ marginTop: 14 }}><Text style={styles.section} testID="dr-inbox-sick-notes">Sick notes · {data.sick_notes.length}</Text><SickNoteCard notes={data.sick_notes} employeeId={eid} onChanged={load} hr /></View>}
      </ScrollView>
      <Modal visible={!!reject} transparent animationType="fade" onRequestClose={() => setReject(null)}>
        <View style={styles.centerModal}><View style={styles.dialog} testID="dr-inbox-reject-dialog">
          <Text style={styles.dialogTitle}>{reject?.kind === 'roster' ? 'Send roster back' : 'Reject change'}</Text>
          <Text style={styles.sub}>{reject?.title}</Text>
          <TextInput value={reason} onChangeText={setReason} autoFocus placeholder="Tell the planner what to fix (required)" style={styles.input} testID="dr-inbox-reject-input" multiline />
          <View style={styles.actions}><TouchableOpacity onPress={() => setReject(null)} style={[styles.btn, styles.btnOutline]}><Text style={[styles.btnText, { color: '#64748B' }]}>Back</Text></TouchableOpacity><TouchableOpacity disabled={!reason.trim() || !!busy} onPress={() => reject && act(reject.id, reject.kind === 'roster' ? `/duty-roster/rosters/${reject.id}/reject` : `/duty-roster/changes/${reject.id}/reject`, { reason: reason.trim() })} style={[styles.btn, { backgroundColor: '#B91C1C', opacity: reason.trim() ? 1 : 0.5 }]} testID="dr-inbox-reject-send"><Text style={styles.btnText}>Reject</Text></TouchableOpacity></View>
        </View></View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingVertical: 12, backgroundColor: Colors.white, borderBottomWidth: 1, borderBottomColor: Colors.border },
  headerTitle: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  countPill: { minWidth: 28, height: 28, borderRadius: 14, backgroundColor: '#FEF3C7', alignItems: 'center', justifyContent: 'center', paddingHorizontal: 8 },
  countText: { fontSize: 13, fontWeight: '800', color: '#92400E' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 30 },
  section: { fontSize: 12, fontWeight: '800', color: '#64748B', letterSpacing: 0.6, marginBottom: 8, textTransform: 'uppercase' },
  card: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: '#E2E8F0', padding: 14, marginBottom: 10 },
  title: { fontSize: 14.5, fontWeight: '800', color: '#1E293B' },
  sub: { fontSize: 12, color: '#64748B', marginTop: 2 },
  link: { fontSize: 12.5, fontWeight: '800', color: Colors.primary },
  item: { fontSize: 12, color: '#475569', marginTop: 6, lineHeight: 17 },
  actions: { flexDirection: 'row', gap: 8, marginTop: 12, justifyContent: 'flex-end' },
  btn: { borderRadius: 999, paddingHorizontal: 14, paddingVertical: 9, backgroundColor: Colors.primary },
  btnOutline: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#E2E8F0' },
  btnText: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
  empty: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: '#E2E8F0', padding: 26, alignItems: 'center' },
  emptyTitle: { fontSize: 16, fontWeight: '800', color: '#334155', marginTop: 10 },
  emptySub: { fontSize: 13, color: '#64748B', textAlign: 'center', lineHeight: 19, marginTop: 6 },
  centerModal: { flex: 1, backgroundColor: 'rgba(15,23,42,0.45)', alignItems: 'center', justifyContent: 'center', padding: 20 },
  dialog: { backgroundColor: '#fff', borderRadius: 16, padding: 18, width: '100%', maxWidth: 420 },
  dialogTitle: { fontSize: 16, fontWeight: '800', color: '#1E293B', marginBottom: 4 },
  input: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 10, padding: 10, fontSize: 14, color: '#1E293B', marginTop: 10, minHeight: 60 },
});
