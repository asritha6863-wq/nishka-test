/**
 * pt.385 — Scheme Follow-up desk: ONLY the customers who need a call — first payment pending, due this week,
 * overdue, stopped 3+ months. No incentive figures, no fund-transfer / withdraw / completed / paid lists.
 * Store management see their stores; an employee granted `scheme_followup` in the Permission Center sees
 * their store (or all stores with `view_all`). Every call / WhatsApp is logged so "reminders pending" is clear.
 */
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, TextInput, Linking, Platform, Alert, Modal } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { BackButton } from '../../components/BackButton';
import { isoToDisplayDate } from '../../utils/dateFormat';

const BUCKETS: { key: string; label: string; color: string; icon: any }[] = [
  { key: 'to_call', label: 'To call', color: '#9D174D', icon: 'call-outline' },
  { key: 'overdue', label: 'Overdue', color: '#DC2626', icon: 'alert-circle-outline' },
  { key: 'due_soon', label: 'Due in 7 days', color: '#D97706', icon: 'time-outline' },
  { key: 'pending', label: 'First payment pending', color: '#6B7280', icon: 'hourglass-outline' },
  { key: 'lapsed', label: 'Stopped 3+ months', color: '#7F1D1D', icon: 'close-circle-outline' },
  { key: 'promised', label: 'Promised a date', color: '#2563EB', icon: 'calendar-outline' },
  { key: 'reminded', label: 'Reminded (7 days)', color: '#047857', icon: 'checkmark-done-outline' },
];
const OUTCOMES = [['reached', 'Spoke to customer'], ['no_answer', 'No answer'], ['promised', 'Promised to pay'], ['paid', 'Says already paid'], ['will_close', 'Wants to close'], ['wrong_number', 'Wrong number']];
const notify = (title: string, msg: string) => { if (Platform.OS === 'web') window.alert(`${title}\n\n${msg}`); else Alert.alert(title, msg); };
const fmt = (n: number | undefined) => (n ?? 0).toLocaleString(undefined, { maximumFractionDigits: 0 });

export default function SchemeFollowup() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [bucket, setBucket] = useState('to_call');
  const [branch, setBranch] = useState('');
  const [q, setQ] = useState('');
  const [logFor, setLogFor] = useState<any>(null);
  const [channel, setChannel] = useState('call');
  const [outcome, setOutcome] = useState('reached');
  const [note, setNote] = useState('');
  const [promised, setPromised] = useState('');
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const reqSeq = useRef(0);
  const load = useCallback(async () => {
    const seq = ++reqSeq.current;
    try {
      const r = await api.get('/scheme-followup', { params: { bucket, branch: branch || undefined, q: q || undefined, limit: 150 } });
      if (seq !== reqSeq.current) return; // a newer filter change already fired — ignore this stale answer
      setData(r.data); setErr(null);
    } catch (e: any) { if (seq === reqSeq.current) setErr(e?.response?.data?.detail || 'Could not load the follow-up list'); }
    finally { if (seq === reqSeq.current) { setLoading(false); setRefreshing(false); } }
  }, [bucket, branch, q]);
  useEffect(() => { const t = setTimeout(load, q ? 350 : 0); return () => clearTimeout(t); }, [load, q]);

  const openLog = (r: any, ch: string) => { setLogFor(r); setChannel(ch); setOutcome('reached'); setNote(''); setPromised(''); };
  const saveLog = async () => {
    if (!logFor) return;
    setSaving(true);
    try {
      await api.post(`/scheme-followup/${encodeURIComponent(logFor.invoice_number)}/log`, { channel, outcome, note, promised_date: outcome === 'promised' ? promised : undefined });
      setLogFor(null); load();
    } catch (e: any) { notify('Could not save', e?.response?.data?.detail || 'Failed'); }
    finally { setSaving(false); }
  };
  const whatsapp = (r: any) => { if (r.wa_link) Linking.openURL(r.wa_link); openLog(r, 'whatsapp'); };
  const call = (r: any) => { if (r.tel) Linking.openURL(r.tel); openLog(r, 'call'); };

  const counts = data?.counts || {};
  return (
    <SafeAreaView style={styles.container} testID="scheme-followup-page">
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.title}>Scheme Follow-up</Text>
        <View style={{ width: 40 }} />
      </View>
      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ padding: 12, paddingBottom: 80 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
        {err ? <View style={styles.errBox} testID="sf-error"><Ionicons name="lock-closed-outline" size={16} color="#B91C1C" /><Text style={styles.errText}>{err}</Text></View> : null}
        {data && (
          <View style={styles.summary} testID="sf-summary">
            <Text style={styles.summaryText}>
              {counts.to_call || 0} to call · {counts.overdue || 0} overdue · {counts.due_soon || 0} due this week · {counts.pending || 0} never paid · {counts.lapsed || 0} stopped 3+ months · {counts.reminded || 0} reminded in the last 7 days
              {data.report?.report_as_of ? ` · report ${isoToDisplayDate(data.report.report_as_of)}` : ''}
            </Text>
            {data.auto_nudge?.enabled ? <Text style={styles.hint}>Automatic WhatsApp reminders are ON for customers up to {data.auto_nudge.max_months} months overdue (every {data.auto_nudge.every_days} days) — they appear here as "Reminded".</Text> : null}
          </View>
        )}
        <View style={styles.searchRow}>
          <Ionicons name="search" size={15} color="#9CA3AF" />
          <TextInput style={styles.search} placeholder="Customer, mobile, invoice or seller" placeholderTextColor="#9CA3AF" value={q} onChangeText={setQ} testID="sf-search" />
          {!!q && <TouchableOpacity onPress={() => setQ('')}><Ionicons name="close-circle" size={16} color="#9CA3AF" /></TouchableOpacity>}
        </View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 8 }}>
          <View style={{ flexDirection: 'row', gap: 6 }}>
            {BUCKETS.map(b => (
              <TouchableOpacity key={b.key} onPress={() => setBucket(b.key)} style={[styles.chip, bucket === b.key && { backgroundColor: b.color }]} testID={`sf-bucket-${b.key}`}>
                <Ionicons name={b.icon} size={12} color={bucket === b.key ? '#FFF' : b.color} />
                <Text style={[styles.chipText, { marginLeft: 4 }, bucket === b.key && { color: '#FFF' }]}>{b.label} · {counts[b.key] || 0}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </ScrollView>
        {(data?.branches || []).length > 1 && (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 8 }}>
            <View style={{ flexDirection: 'row', gap: 6 }}>
              {['', ...data.branches].map((b: string) => (
                <TouchableOpacity key={b || 'all'} onPress={() => setBranch(b)} style={[styles.chip, branch === b && styles.chipActive]} testID={`sf-branch-${b || 'all'}`}>
                  <Text style={[styles.chipText, branch === b && { color: '#FFF' }]}>{b || 'All stores'}</Text>
                </TouchableOpacity>
              ))}
            </View>
          </ScrollView>
        )}
        {loading ? <ActivityIndicator size="large" color={Colors.primary} style={{ marginTop: 40 }} /> : !data?.rows?.length ? (
          <Text style={styles.empty}>{err ? '' : 'Nobody to call in this list.'}</Text>
        ) : data.rows.map((r: any) => {
          const st = BUCKETS.find(b => b.key === r.state) || BUCKETS[0];
          const fu = r.followup || {};
          return (
            <View key={r.invoice_number} style={[styles.row, { borderLeftColor: st.color }]} testID={`sf-row-${r.invoice_number}`}>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                <Text style={styles.name}>{r.customer}</Text>
                <View style={[styles.pill, { backgroundColor: st.color + '22' }]}>
                  <Text style={[styles.pillText, { color: st.color }]}>{r.state === 'overdue' || r.state === 'lapsed' ? `${r.days_overdue} days · ${r.months_missed} month${r.months_missed === 1 ? '' : 's'} missed` : r.state === 'due_soon' ? `due ${isoToDisplayDate(r.next_payment_date)}` : r.state === 'pending' ? 'first payment pending' : st.label}</Text>
                </View>
                {fu.reminded ? <View style={[styles.pill, { backgroundColor: '#D1FAE5' }]}><Text style={[styles.pillText, { color: '#047857' }]}>reminded {fu.last_at ? isoToDisplayDate(String(fu.last_at).slice(0, 10)) : ''} · {fu.channel === 'whatsapp_auto' ? 'auto WhatsApp' : fu.channel}</Text></View> : null}
                {fu.promised_date ? <View style={[styles.pill, { backgroundColor: '#DBEAFE' }]}><Text style={[styles.pillText, { color: '#1D4ED8' }]}>promised {isoToDisplayDate(fu.promised_date)}</Text></View> : null}
              </View>
              <Text style={styles.meta}>
                {r.scheme_type} · AED {fmt(r.inst_amount)}/mo · paid {r.paid_n}/{r.total_n || '—'}{r.next_payment_date ? ` · due ${isoToDisplayDate(r.next_payment_date)}` : ''}{r.amount_due ? ` · AED ${fmt(r.amount_due)} to collect` : ''}
              </Text>
              <Text style={styles.sub}>{r.mobile || 'no mobile'} · {r.branch} · seller {r.seller || '—'} · {r.invoice_number}{fu.note ? ` · "${fu.note}"` : ''}</Text>
              <View style={{ flexDirection: 'row', gap: 8, marginTop: 8 }}>
                <TouchableOpacity onPress={() => call(r)} disabled={!r.tel} style={[styles.actBtn, !r.tel && { opacity: 0.4 }]} testID={`sf-call-${r.invoice_number}`}>
                  <Ionicons name="call" size={14} color="#FFF" /><Text style={styles.actText}>Call</Text>
                </TouchableOpacity>
                <TouchableOpacity onPress={() => whatsapp(r)} disabled={!r.wa_link} style={[styles.actBtn, { backgroundColor: '#128C7E' }, !r.wa_link && { opacity: 0.4 }]} testID={`sf-wa-${r.invoice_number}`}>
                  <Ionicons name="logo-whatsapp" size={14} color="#FFF" /><Text style={styles.actText}>WhatsApp</Text>
                </TouchableOpacity>
                {data.can_edit && (
                  <TouchableOpacity onPress={() => openLog(r, 'call')} style={[styles.actBtn, { backgroundColor: '#374151' }]} testID={`sf-log-${r.invoice_number}`}>
                    <Ionicons name="create-outline" size={14} color="#FFF" /><Text style={styles.actText}>Mark reminded</Text>
                  </TouchableOpacity>
                )}
              </View>
            </View>
          );
        })}
        {data && data.total > data.rows.length && <Text style={styles.empty}>Showing {data.rows.length} of {data.total} — search to narrow down.</Text>}
      </ScrollView>
      <Modal visible={!!logFor} transparent animationType="fade" onRequestClose={() => setLogFor(null)}>
        <View style={styles.modalBg}>
          <View style={styles.modal} testID="sf-log-modal">
            <Text style={styles.modalTitle}>{logFor?.customer}</Text>
            <Text style={styles.sub}>{logFor?.scheme_type} · AED {fmt(logFor?.amount_due)} to collect</Text>
            <Text style={styles.label}>How did you reach out?</Text>
            <View style={{ flexDirection: 'row', gap: 6 }}>
              {[['call', 'Call'], ['whatsapp', 'WhatsApp'], ['visit', 'Visited store']].map(([k, l]) => (
                <TouchableOpacity key={k} onPress={() => setChannel(k)} style={[styles.chip, channel === k && styles.chipActive]} testID={`sf-channel-${k}`}><Text style={[styles.chipText, channel === k && { color: '#FFF' }]}>{l}</Text></TouchableOpacity>
              ))}
            </View>
            <Text style={styles.label}>Outcome</Text>
            <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap' }}>
              {OUTCOMES.map(([k, l]) => (
                <TouchableOpacity key={k} onPress={() => setOutcome(k)} style={[styles.chip, outcome === k && styles.chipActive]} testID={`sf-outcome-${k}`}><Text style={[styles.chipText, outcome === k && { color: '#FFF' }]}>{l}</Text></TouchableOpacity>
              ))}
            </View>
            {outcome === 'promised' && (
              <>
                <Text style={styles.label}>Promised date (YYYY-MM-DD)</Text>
                <TextInput style={styles.input} value={promised} onChangeText={setPromised} placeholder="2026-10-25" placeholderTextColor="#9CA3AF" testID="sf-promised" />
              </>
            )}
            <Text style={styles.label}>Note (optional)</Text>
            <TextInput style={[styles.input, { minHeight: 56 }]} multiline value={note} onChangeText={setNote} placeholder="e.g. will pay on salary day" placeholderTextColor="#9CA3AF" testID="sf-note" />
            <View style={{ flexDirection: 'row', gap: 8, marginTop: 12 }}>
              <TouchableOpacity onPress={() => setLogFor(null)} style={[styles.actBtn, { backgroundColor: '#E5E7EB', flex: 1 }]} testID="sf-log-cancel"><Text style={[styles.actText, { color: '#374151' }]}>Cancel</Text></TouchableOpacity>
              <TouchableOpacity onPress={saveLog} disabled={saving} style={[styles.actBtn, { flex: 1 }, saving && { opacity: 0.6 }]} testID="sf-log-save"><Text style={styles.actText}>{saving ? 'Saving…' : 'Save reminder'}</Text></TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 12, paddingVertical: 10, backgroundColor: '#FFF', borderBottomWidth: 1, borderBottomColor: '#F3F4F6' },
  title: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  summary: { backgroundColor: '#FDF2F8', borderRadius: 10, padding: 10, marginBottom: 10 },
  summaryText: { fontSize: 12, color: '#9D174D', fontWeight: '600' },
  hint: { fontSize: 11, color: '#6B7280', marginTop: 4 },
  errBox: { flexDirection: 'row', gap: 8, alignItems: 'center', backgroundColor: '#FEF2F2', borderRadius: 10, padding: 12, marginBottom: 10 },
  errText: { color: '#B91C1C', fontSize: 13, flex: 1 },
  searchRow: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#FFF', borderRadius: 10, paddingHorizontal: 10, height: 40, marginBottom: 8, borderWidth: 1, borderColor: '#E5E7EB' },
  search: { flex: 1, fontSize: 13, color: Colors.textPrimary },
  chip: { paddingHorizontal: 10, paddingVertical: 6, borderRadius: 14, backgroundColor: '#F3F4F6', flexDirection: 'row', alignItems: 'center' },
  chipActive: { backgroundColor: Colors.primary },
  chipText: { fontSize: 11, fontWeight: '700', color: Colors.textPrimary },
  row: { backgroundColor: '#FFF', borderRadius: 10, padding: 12, marginBottom: 8, borderLeftWidth: 4 },
  name: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  pill: { paddingHorizontal: 7, paddingVertical: 2, borderRadius: 8 },
  pillText: { fontSize: 10, fontWeight: '800' },
  meta: { fontSize: 12, color: '#374151', marginTop: 4 },
  sub: { fontSize: 11, color: '#6B7280', marginTop: 2 },
  actBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 5, backgroundColor: Colors.primary, paddingHorizontal: 12, paddingVertical: 8, borderRadius: 8 },
  actText: { color: '#FFF', fontSize: 12, fontWeight: '700' },
  empty: { textAlign: 'center', color: '#9CA3AF', fontSize: 12, marginTop: 20 },
  modalBg: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', alignItems: 'center', justifyContent: 'center', padding: 16 },
  modal: { backgroundColor: '#FFF', borderRadius: 14, padding: 16, width: '100%', maxWidth: 480 },
  modalTitle: { fontSize: 16, fontWeight: '800', color: Colors.textPrimary },
  label: { fontSize: 11, fontWeight: '700', color: '#6B7280', marginTop: 12, marginBottom: 6 },
  input: { borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, fontSize: 13, color: Colors.textPrimary },
});
