import React, { useEffect, useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, Modal, TextInput, RefreshControl } from 'react-native';
import { showAlert } from '../../utils/dialog';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { WeeklyOffBoard } from '../../components/duty/WeeklyOffBoard';

// pt.420 — fixed weekly off per employee: store manager / Store Director set it once, only HR changes it (with a reason)
type Staff = { employee_id: string; name: string; designation?: string; weekly_off?: string | null; weekly_off_set_by?: string | null; weekly_off_set_at?: string | null; weekly_off_history?: { dow?: string; previous?: string; name?: string; at: string; reason?: string }[] };
type Data = { branch: string; staff: Staff[]; allowed_days: string[]; can: { set: boolean; change: boolean; view: boolean }; unset: number; min_headcount?: number; thin_share?: number };
type Ledger = { owed_date: string; status: 'open' | 'given' | 'closed'; given_date?: string; same_week?: boolean; weeks_since?: number; overdue?: boolean; escalate?: boolean; closed?: { name?: string; reason?: string; at?: string } };
type RepRow = { employee_id: string; name: string; weekly_off?: string | null; weeks: number; worked_on_weekly_off: number; comp_off_given: number; missed: number; no_off_weeks: number; dates: string[]; owed_open: number; owed_open_dates: string[]; given_later: number; closed_by_hr: number; ledger: Ledger[] };
type Report = { month: string; rosters: number; rows: RepRow[]; totals: { worked_on_weekly_off: number; missed: number; unset: number; owed_open: number; given_later: number; closed_by_hr: number } };

const cap = (s?: string | null) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : '');
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const monthOf = (offset: number) => { const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() + offset); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`; };
const niceMonth = (m: string) => `${MON[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;
const dd = (iso: string) => { const d = new Date(iso + 'T00:00:00'); return `${['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][d.getDay()]} ${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`; };

export default function WeeklyOffScreen() {
  const { branch } = useLocalSearchParams<{ branch: string }>();
  const user = useAuthStore((s) => s.user);
  const eid = user?.employee_id || '';
  const [data, setData] = useState<Data | null>(null);
  const [err, setErr] = useState('');
  const [tab, setTab] = useState<'board' | 'set' | 'report'>('board');
  const [instant, setInstant] = useState(true);
  const [staged, setStaged] = useState<Record<string, string>>({});
  const [month, setMonth] = useState(monthOf(0));
  const [report, setReport] = useState<Report | null>(null);
  const [busy, setBusy] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [change, setChange] = useState<{ s: Staff; dow: string } | null>(null);
  const [reason, setReason] = useState('');
  const [closeFor, setCloseFor] = useState<{ row: RepRow; date: string } | null>(null); // pt.422 — HR closes an owed off by hand
  const [closeReason, setCloseReason] = useState('');

  const loadReport = useCallback(async () => {
    if (!eid || !branch) return;
    try { setReport((await api.get('/duty-roster/weekly-off/report', { params: { employee_id: eid, branch, month } })).data); } catch { setReport(null); }
  }, [eid, branch, month]);
  const closeOwed = async () => {
    if (!closeFor || !closeReason.trim()) return;
    setBusy('close');
    try { await api.post('/duty-roster/weekly-off/comp-off/close', { employee_id: eid, staff_id: closeFor.row.employee_id, owed_date: closeFor.date, reason: closeReason.trim() }); setCloseFor(null); setCloseReason(''); await loadReport(); }
    catch (e: any) { const d = e?.response?.data?.detail; showAlert('Not closed', typeof d === 'string' ? d : 'Please try again'); }
    finally { setBusy(''); }
  };
  const reopenOwed = async (row: RepRow, date: string) => {
    setBusy('reopen');
    try { await api.post('/duty-roster/weekly-off/comp-off/reopen', { employee_id: eid, staff_id: row.employee_id, owed_date: date }); await loadReport(); }
    catch (e: any) { const d = e?.response?.data?.detail; showAlert('Not reopened', typeof d === 'string' ? d : 'Please try again'); }
    finally { setBusy(''); }
  };

  const load = useCallback(async () => {
    if (!eid || !branch) return;
    try { setData((await api.get('/duty-roster/weekly-off', { params: { employee_id: eid, branch } })).data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load'); }
  }, [eid, branch]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => { if (tab === 'report') loadReport(); }, [tab, loadReport]);
  const onRefresh = useCallback(async () => { setRefreshing(true); await load(); setRefreshing(false); }, [load]);

  const save = async (s: Staff, dow: string, why?: string) => {
    setBusy(s.employee_id);
    try {
      const d = (await api.post('/duty-roster/weekly-off', { employee_id: eid, staff_id: s.employee_id, dow: dow || null, reason: why })).data;
      setChange(null); setReason('');
      if (d.drafts_updated) showAlert('Saved', `${s.name}: weekly off ${dow ? cap(dow) : 'cleared'} — ${d.drafts_updated} draft roster(s) updated.`);
      await load();
    } catch (e: any) { const d = e?.response?.data?.detail; showAlert('Not saved', typeof d === 'string' ? d : 'Please try again'); }
    finally { setBusy(''); }
  };
  const tap = (s: Staff, dow: string) => {
    if (!data) return;
    if (s.weekly_off === dow) return;
    if (s.weekly_off) { if (!data.can.change) { showAlert('Locked', `${s.name}'s weekly off was set to ${cap(s.weekly_off)} by ${s.weekly_off_set_by || 'the store'}. Only HR / owner can change it.`); return; } setChange({ s, dow }); setReason(''); return; }
    if (!data.can.set) { showAlert('Not allowed', 'Only the store manager, Store Director or HR can set weekly offs.'); return; }
    save(s, dow);
  };
  // board drop: unset → set (instant or staged); set → HR change with reason; drop on "Not set" → HR clears with reason
  const boardAssign = (s: Staff, dow: string | null) => {
    if (!data) return;
    if (!dow) { if (!s.weekly_off && staged[s.employee_id]) { setStaged((st) => { const n = { ...st }; delete n[s.employee_id]; return n; }); return; } if (!s.weekly_off) return; if (!data.can.change) { showAlert('Locked', 'Only HR / owner can clear a weekly off.'); return; } setChange({ s, dow: '' }); setReason(''); return; }
    if (s.weekly_off) { tap(s, dow); return; }
    if (!data.can.set) { showAlert('Not allowed', 'Only the store manager, Store Director or HR can set weekly offs.'); return; }
    if (instant) save(s, dow); else setStaged((st) => ({ ...st, [s.employee_id]: dow }));
  };
  const saveStaged = async () => {
    const items = Object.entries(staged); const failed: string[] = []; setBusy('staged');
    try { for (const [sid, dow] of items) { try { await api.post('/duty-roster/weekly-off', { employee_id: eid, staff_id: sid, dow }); } catch (e: any) { const d = e?.response?.data?.detail; failed.push(`${data?.staff.find((x) => x.employee_id === sid)?.name || sid}: ${typeof d === 'string' ? d : 'not saved'}`); } } }
    finally { setBusy(''); setStaged({}); await load(); if (failed.length) showAlert('Some were not saved', failed.join('\n')); }
  };

  if (err) return <SafeAreaView style={styles.container}><View style={styles.header}><BackButton testID="dr-wo-back" /><Text style={styles.headerTitle}>Weekly offs</Text><View style={{ width: 26 }} /></View><View style={styles.center} testID="dr-wo-denied"><Ionicons name="lock-closed-outline" size={44} color="#CBD5E1" /><Text style={styles.emptyTitle}>{err}</Text></View></SafeAreaView>;
  if (!data) return <SafeAreaView style={styles.container}><View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View></SafeAreaView>;

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton testID="dr-wo-back" />
        <View style={{ flex: 1, alignItems: 'center' }}><Text style={styles.headerTitle}>Weekly offs · {data.branch}</Text><Text style={styles.headerSub} testID="dr-wo-unset">{data.unset ? `${data.unset} without a weekly off` : 'everyone has one'}</Text></View>
        <View style={{ width: 26 }} />
      </View>
      <View style={styles.tabs}>
        {(['board', 'set', 'report'] as const).map((t) => <TouchableOpacity key={t} onPress={() => setTab(t)} style={[styles.tab, tab === t && styles.tabOn]} testID={`dr-wo-tab-${t}`}><Text style={[styles.tabText, tab === t && { color: '#fff' }]}>{t === 'board' ? 'Board' : t === 'set' ? 'By person' : 'Report'}</Text></TouchableOpacity>)}
      </View>
      <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 40 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}>
        {tab === 'board' && <WeeklyOffBoard staff={data.staff} days={data.allowed_days} canSet={data.can.set} canChange={data.can.change} staged={staged} instant={instant} onInstant={(v) => { setInstant(v); if (v && Object.keys(staged).length) saveStaged(); }} onAssign={boardAssign} onSaveStaged={saveStaged} busy={!!busy} minHeadcount={data.min_headcount || 0} thinShare={data.thin_share || 0.6} />}
        {tab === 'set' && (
          <>
            <Text style={styles.info}>{data.can.change ? 'As HR / owner you can set or change any weekly off — a short reason is kept in the history.' : data.can.set ? 'Tap a day to set it once. After that only HR / owner can change it.' : 'View only.'} New rosters start with the OFF already placed; the manager may still roster the person that day — it is flagged and counted in the report.</Text>
            {data.staff.map((s) => {
              const locked = !!s.weekly_off && !data.can.change;
              return (
                <View key={s.employee_id} style={styles.card} testID={`dr-wo-row-${s.employee_id}`}>
                  <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                    <View style={{ flex: 1 }}><Text style={styles.name}>{s.name}</Text><Text style={styles.sub}>{s.designation || ''}{s.weekly_off ? ` · set by ${s.weekly_off_set_by || 'store'}` : ''}</Text></View>
                    {locked && <Ionicons name="lock-closed" size={14} color="#94A3B8" />}
                    {busy === s.employee_id && <ActivityIndicator size="small" color={Colors.primary} />}
                  </View>
                  <View style={styles.chips}>
                    {data.allowed_days.map((d) => { const on = s.weekly_off === d; return <TouchableOpacity key={d} disabled={!!busy} onPress={() => tap(s, d)} style={[styles.chip, on && styles.chipOn, locked && !on && { opacity: 0.45 }]} testID={`dr-wo-${s.employee_id}-${d}`}><Text style={[styles.chipText, on && { color: '#fff' }]}>{cap(d)}</Text></TouchableOpacity>; })}
                    {!s.weekly_off && <Text style={[styles.sub, { alignSelf: 'center', color: '#B45309' }]}>not set</Text>}
                  </View>
                  {!!s.weekly_off_history?.length && data.can.change && <Text style={styles.hist}>{s.weekly_off_history.slice().reverse().slice(0, 2).map((x) => `${x.previous ? cap(x.previous) + ' → ' : ''}${cap(x.dow) || 'cleared'} · ${x.name} · ${new Date(x.at).toLocaleDateString('en-GB')}${x.reason ? ` — ${x.reason}` : ''}`).join('\n')}</Text>}
                </View>
              );
            })}
          </>
        )}
        {tab === 'report' && (
          <>
            <View style={styles.chips}>{[monthOf(-2), monthOf(-1), monthOf(0)].map((m) => <TouchableOpacity key={m} onPress={() => setMonth(m)} style={[styles.chip, month === m && styles.chipOn]} testID={`dr-wo-month-${m}`}><Text style={[styles.chipText, month === m && { color: '#fff' }]}>{niceMonth(m)}</Text></TouchableOpacity>)}</View>
            {!report ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 20 }} /> : (
              <>
                <Text style={styles.info} testID="dr-wo-report-summary">{report.rosters} published roster(s) in {niceMonth(report.month)} · <Text style={{ fontWeight: '800', color: report.totals.worked_on_weekly_off ? '#B45309' : '#047857' }}>{report.totals.worked_on_weekly_off} weekly off(s) worked</Text>, {report.totals.missed} without another off that week.</Text>
                <View style={[styles.card, { flexDirection: 'row', gap: 8 }]} testID="dr-wo-owed-summary">
                  <View style={{ flex: 1, alignItems: 'center' }}><Text style={[styles.big, { color: report.totals.owed_open ? '#B91C1C' : '#047857' }]} testID="dr-wo-owed-open">{report.totals.owed_open}</Text><Text style={styles.sub}>still owed</Text></View>
                  <View style={{ flex: 1, alignItems: 'center' }}><Text style={[styles.big, { color: '#047857' }]} testID="dr-wo-owed-given">{report.totals.given_later}</Text><Text style={styles.sub}>given in a later week</Text></View>
                  <View style={{ flex: 1, alignItems: 'center' }}><Text style={[styles.big, { color: '#64748B' }]} testID="dr-wo-owed-closed">{report.totals.closed_by_hr}</Text><Text style={styles.sub}>closed by HR</Text></View>
                </View>
                <Text style={styles.sub}>An owed off is settled by any extra OFF in a later published week (oldest first) — the balance carries across months. Reopening a closed item re-runs that oldest-first settlement.</Text>
                {report.rows.map((x) => (
                  <View key={x.employee_id} style={[styles.card, (x.missed > 0 || x.owed_open > 0) && { backgroundColor: '#FFFBEB', borderColor: '#FDE68A' }]} testID={`dr-wo-rep-${x.employee_id}`}>
                    <View style={{ flexDirection: 'row', alignItems: 'center' }}>
                      <View style={{ flex: 1 }}><Text style={styles.name}>{x.name}</Text><Text style={styles.sub}>WO {cap(x.weekly_off) || 'not set'} · {x.weeks} week(s) rostered{x.no_off_weeks ? ` · ${x.no_off_weeks} with no off at all` : ''}</Text></View>
                      <View style={{ alignItems: 'flex-end' }}><Text style={[styles.big, { color: x.owed_open ? '#B91C1C' : '#047857' }]} testID={`dr-wo-owed-${x.employee_id}`}>{x.owed_open}</Text><Text style={styles.sub}>owed</Text></View>
                    </View>
                    {x.worked_on_weekly_off > 0 && <Text style={styles.sub}>{x.worked_on_weekly_off} worked on WO this month · {x.comp_off_given} with another off the same week · <Text style={{ color: x.missed ? '#B91C1C' : '#047857', fontWeight: '800' }}>{x.missed} without one that week</Text> · {x.dates.map(dd).join(', ')}</Text>}
                    {x.ledger.map((l) => (
                      <View key={l.owed_date} style={styles.ledgerRow} testID={`dr-wo-ledger-${x.employee_id}-${l.owed_date}`}>
                        <Ionicons name={l.status === 'open' ? 'alert-circle' : l.status === 'given' ? 'checkmark-circle' : 'remove-circle'} size={14} color={l.status === 'open' ? '#B91C1C' : l.status === 'given' ? '#047857' : '#64748B'} />
                        <Text style={[styles.sub, { flex: 1, marginTop: 0 }]}>Worked {dd(l.owed_date)} → {l.status === 'open' ? `replacement off still owed${l.weeks_since ? ` · ${l.weeks_since} week${l.weeks_since === 1 ? '' : 's'}` : ''}` : l.status === 'given' ? `off given ${dd(l.given_date || '')}${l.same_week ? ' (same week)' : ''}` : `closed by ${l.closed?.name || 'HR'}${l.closed?.reason ? ` — ${l.closed.reason}` : ''}`}{l.overdue && <Text style={{ color: '#B91C1C', fontWeight: '800' }} testID={`dr-wo-overdue-${x.employee_id}-${l.owed_date}`}> · overdue{l.escalate ? ' · director copied' : ''}</Text>}</Text>
                        {data.can.change && l.status === 'open' && <TouchableOpacity disabled={!!busy} onPress={() => { setCloseFor({ row: x, date: l.owed_date }); setCloseReason(''); }} style={styles.miniBtn} testID={`dr-wo-close-${x.employee_id}-${l.owed_date}`}><Text style={styles.miniBtnText}>Close</Text></TouchableOpacity>}
                        {data.can.change && l.status === 'closed' && <TouchableOpacity disabled={!!busy} onPress={() => reopenOwed(x, l.owed_date)} style={[styles.miniBtn, { borderColor: '#E2E8F0' }]} testID={`dr-wo-reopen-${x.employee_id}-${l.owed_date}`}><Text style={[styles.miniBtnText, { color: '#64748B' }]}>Reopen</Text></TouchableOpacity>}
                      </View>
                    ))}
                  </View>
                ))}
              </>
            )}
          </>
        )}
      </ScrollView>
      <Modal visible={!!change} transparent animationType="fade" onRequestClose={() => setChange(null)}>
        <View style={styles.centerModal}><View style={styles.dialog} testID="dr-wo-reason-dialog">
          <Text style={styles.dialogTitle}>{change?.dow ? 'Change weekly off' : 'Clear weekly off'}</Text>
          <Text style={styles.sub}>{change?.s.name}: {cap(change?.s.weekly_off)} → {change?.dow ? cap(change?.dow) : 'not set'}</Text>
          <TextInput value={reason} onChangeText={setReason} autoFocus placeholder="Why is it changing? (required, kept in history)" style={styles.input} testID="dr-wo-reason-input" multiline />
          <View style={styles.actions}><TouchableOpacity onPress={() => setChange(null)} style={[styles.btn, styles.btnOutline]}><Text style={[styles.btnText, { color: '#64748B' }]}>Back</Text></TouchableOpacity><TouchableOpacity disabled={!reason.trim() || !!busy} onPress={() => change && save(change.s, change.dow, reason.trim())} style={[styles.btn, { opacity: reason.trim() ? 1 : 0.5 }]} testID="dr-wo-reason-ok"><Text style={styles.btnText}>{change?.dow ? 'Change' : 'Clear'}</Text></TouchableOpacity></View>
        </View></View>
      </Modal>
      <Modal visible={!!closeFor} transparent animationType="fade" onRequestClose={() => setCloseFor(null)}>
        <View style={styles.centerModal}><View style={styles.dialog} testID="dr-wo-close-dialog">
          <Text style={styles.dialogTitle}>Close this owed off</Text>
          <Text style={styles.sub}>{closeFor?.row.name} worked their weekly off on {closeFor ? dd(closeFor.date) : ''}. Closing it by hand means no replacement day will be expected (paid out, waived…).</Text>
          <TextInput value={closeReason} onChangeText={setCloseReason} autoFocus placeholder="Reason (required, shown in the report)" style={styles.input} testID="dr-wo-close-input" multiline />
          <View style={styles.actions}><TouchableOpacity onPress={() => setCloseFor(null)} style={[styles.btn, styles.btnOutline]}><Text style={[styles.btnText, { color: '#64748B' }]}>Back</Text></TouchableOpacity><TouchableOpacity disabled={!closeReason.trim() || !!busy} onPress={closeOwed} style={[styles.btn, { opacity: closeReason.trim() ? 1 : 0.5 }]} testID="dr-wo-close-ok"><Text style={styles.btnText}>Close owed off</Text></TouchableOpacity></View>
        </View></View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 12, paddingVertical: 10, backgroundColor: Colors.white, borderBottomWidth: 1, borderBottomColor: Colors.border },
  headerTitle: { fontSize: 16, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 11.5, color: '#64748B', marginTop: 1 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 30 },
  emptyTitle: { fontSize: 15, fontWeight: '700', color: '#334155', marginTop: 10, textAlign: 'center' },
  tabs: { flexDirection: 'row', gap: 8, padding: 12, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: '#E2E8F0' },
  tab: { flex: 1, borderRadius: 999, paddingVertical: 8, alignItems: 'center', backgroundColor: '#F1F5F9' },
  tabOn: { backgroundColor: Colors.primary },
  tabText: { fontSize: 13, fontWeight: '800', color: '#475569' },
  info: { fontSize: 12.5, color: '#475569', lineHeight: 18, marginBottom: 12 },
  card: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#E2E8F0', padding: 12, marginBottom: 8 },
  name: { fontSize: 14, fontWeight: '700', color: '#1E293B' },
  sub: { fontSize: 11.5, color: '#64748B', marginTop: 2 },
  big: { fontSize: 20, fontWeight: '800' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 8 },
  chip: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 6, backgroundColor: '#fff' },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipText: { fontSize: 12.5, fontWeight: '700', color: '#475569' },
  hist: { fontSize: 11, color: '#64748B', marginTop: 8, lineHeight: 15 },
  ledgerRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 6, paddingTop: 6, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  miniBtn: { borderWidth: 1, borderColor: '#FCA5A5', borderRadius: 999, paddingHorizontal: 9, paddingVertical: 3 },
  miniBtnText: { fontSize: 11, fontWeight: '800', color: '#B91C1C' },
  centerModal: { flex: 1, backgroundColor: 'rgba(15,23,42,0.45)', alignItems: 'center', justifyContent: 'center', padding: 20 },
  dialog: { backgroundColor: '#fff', borderRadius: 16, padding: 18, width: '100%', maxWidth: 420 },
  dialogTitle: { fontSize: 16, fontWeight: '800', color: '#1E293B', marginBottom: 4 },
  input: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 10, padding: 10, fontSize: 14, color: '#1E293B', marginTop: 10, minHeight: 60 },
  actions: { flexDirection: 'row', gap: 8, marginTop: 12, justifyContent: 'flex-end' },
  btn: { borderRadius: 999, paddingHorizontal: 14, paddingVertical: 9, backgroundColor: Colors.primary },
  btnOutline: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#E2E8F0' },
  btnText: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
});
