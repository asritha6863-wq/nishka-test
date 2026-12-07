/**
 * Target Reminder — surfaces staff with NO GP target for the month and WHY
 * (needs target / on annual leave / new joiner / resigned / other). Directors
 * can tag a reason per staffer and email themselves the reminder. HR/HQ see a
 * "resigned staff still in the sales roster" list to action removals.
 */
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useLocalSearchParams } from 'expo-router';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity,
  ActivityIndicator, RefreshControl, Modal, TextInput, Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { BackButton } from '../../components/BackButton';
import { useAuthStore } from '../../store/authStore';
import { MissingTargetAlertCard } from '../../components/sales/MissingTargetAlertCard';
import { MissingTargetList, GapData, GapPerson } from '../../components/sales/MissingTargetList';
import { SetGpTargetBox } from '../../components/sales/SetGpTargetBox';
import { TargetSaveReceipt, Receipt } from '../../components/sales/TargetSaveReceipt';

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const HQ_ROLES = ['superadmin', 'coo', 'md', 'chairman', 'hr', 'hod'];

const REASONS: { key: string; label: string; icon: any; color: string }[] = [
  { key: 'needs_target', label: 'Needs target', icon: 'alert-circle', color: '#B45309' },
  { key: 'on_annual_leave', label: 'On annual leave', icon: 'airplane', color: '#2563EB' },
  { key: 'sick_leave', label: 'Sick / medical leave', icon: 'medkit', color: '#DB2777' },
  { key: 'new_joiner', label: 'New joiner', icon: 'person-add', color: '#7C3AED' },
  { key: 'transferred', label: 'Transferred to another store', icon: 'swap-horizontal', color: '#0D9488' },
  { key: 'not_sales', label: 'Not in a sales role', icon: 'briefcase', color: '#475569' },
  { key: 'resigned', label: 'Resigned', icon: 'exit', color: '#B91C1C' },
  { key: 'other', label: 'Other', icon: 'ellipsis-horizontal-circle', color: '#6B7280' },
];
const reasonMeta = (k: string) => REASONS.find(r => r.key === k) || REASONS[0];

const fmtAED = (n: number) => {
  const v = Math.round(n || 0);
  if (Math.abs(v) >= 1000) return `${(v / 1000).toFixed(v % 1000 === 0 ? 0 : 1)}k`;
  return String(v);
};

const uaePeriod = () => {
  const d = new Date(new Date().toLocaleString('en-US', { timeZone: 'Asia/Dubai' }));
  return { year: d.getFullYear(), month: d.getMonth() + 1 };
};

const notify = (title: string, message?: string) => {
  if (Platform.OS === 'web') {
    if (typeof window !== 'undefined' && window.alert) window.alert(message ? `${title}\n\n${message}` : title);
    return;
  }
  const { Alert } = require('react-native');
  Alert.alert(title, message);
};

type NeedItem = {
  employee_id: string; name: string; branch: string; designation: string;
  net_sales: number; gp: number; reason: string; reason_label: string;
  reason_note: string; tagged_by_name: string; tagged_at: string;
};
type ResignedItem = {
  employee_id: string; name: string; branch: string; designation: string;
  director_id?: string; director_name?: string; still_assigned?: boolean; has_target?: boolean; still_has_target?: boolean;
};

export default function TargetReminderPage() {
  const user = useAuthStore(s => s.user);
  const eid = user?.employee_id || '';
  const isHQ = HQ_ROLES.includes(String(user?.role || '').toLowerCase());
  const period = useMemo(uaePeriod, []);

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [reminder, setReminder] = useState<any>(null);
  const [globalResigned, setGlobalResigned] = useState<ResignedItem[]>([]);
  const [emailBusy, setEmailBusy] = useState(false);

  // reason picker
  const [reasonFor, setReasonFor] = useState<NeedItem | null>(null);
  const [reasonNote, setReasonNote] = useState('');
  const [savingReason, setSavingReason] = useState(false);

  // pt.623 — the people of the daily note (HR: every store · a Store Director: own stores): tap a name → set the GP target
  const params = useLocalSearchParams<{ set?: string }>();
  const [gaps, setGaps] = useState<GapData | null>(null);
  const [setFor, setSetFor] = useState<GapPerson | null>(null);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const openedFromLink = useRef(false);

  const load = useCallback(async () => {
    try {
      const calls: Promise<any>[] = [
        api.get(`/sales-dashboard/targets/reminder?employee_id=${eid}&year=${period.year}&month=${period.month}`).catch(() => ({ data: null })),
      ];
      if (isHQ) {
        calls.push(api.get(`/sales-dashboard/targets/resigned-in-roster?employee_id=${eid}&year=${period.year}&month=${period.month}`).catch(() => ({ data: { items: [] } })));
      }
      const gapCall = api.get(`/sales-dashboard/targets/missing-alert/list?employee_id=${eid}&year=${period.year}&month=${period.month}`, { timeout: 120000 }).catch(() => ({ data: null }));
      const res = await Promise.all(calls);
      setGaps((await gapCall).data || null);
      setReminder(res[0]?.data || null);
      if (isHQ) setGlobalResigned(res[1]?.data?.items || []);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [eid, isHQ, period.year, period.month]);

  useEffect(() => { load(); }, [load]);

  // a name tapped in the e-mail (…/director/target-reminder?set=<id>) opens that person's box straight away
  useEffect(() => {
    if (!gaps || !params.set || openedFromLink.current) return;
    const p = gaps.stores.flatMap(st => [...st.missing, ...st.reasoned]).find(x => String(x.employee_id) === String(params.set));
    openedFromLink.current = true;
    if (p) setSetFor(p);
  }, [gaps, params.set]);

  const reasonForGap = (p: GapPerson) => {
    setReasonFor({ employee_id: p.employee_id, name: p.name, branch: p.branch, designation: p.designation, net_sales: 0, gp: 0,
      reason: p.reason || 'needs_target', reason_label: p.reason_label || '', reason_note: p.note || '', tagged_by_name: p.by || '', tagged_at: '' });
    setReasonNote(p.note || '');
  };

  const saveReason = async (reasonKey: string) => {
    if (!reasonFor) return;
    setSavingReason(true);
    try {
      await api.post(`/sales-dashboard/targets/reminder/tag-reason?tagged_by=${eid}`, {
        employee_id: reasonFor.employee_id,
        sales_person_name: reasonFor.name,
        year: period.year, month: period.month,
        reason: reasonKey, note: reasonNote,
      });
      setReasonFor(null); setReasonNote('');
      await load();
    } catch (e: any) {
      notify('Error', e?.response?.data?.detail || 'Could not save reason.');
    } finally {
      setSavingReason(false);
    }
  };

  const emailReminder = async () => {
    setEmailBusy(true);
    try {
      const r = await api.post(`/sales-dashboard/targets/reminder/email?employee_id=${eid}&year=${period.year}&month=${period.month}`, {});
      if (r.data?.suppressed) notify('Preview mode', r.data?.message || 'Email will deliver on the live app.');
      else notify('Sent', r.data?.message || 'Reminder emailed.');
    } catch (e: any) {
      notify('Error', e?.response?.data?.detail || 'Could not send email.');
    } finally {
      setEmailBusy(false);
    }
  };

  const summary = reminder?.summary || {};
  const needs: NeedItem[] = reminder?.needs || [];
  const myResigned: ResignedItem[] = reminder?.resigned || [];
  const periodLabel = `${MONTHS[period.month - 1]} ${period.year}`;
  const useGaps = !!gaps && gaps.scope !== 'none';
  const gapIds = new Set((gaps?.stores || []).flatMap(st => [...st.missing, ...st.reasoned]).map(x => String(x.employee_id)));
  const otherNeeds = useGaps ? needs.filter(n => !gapIds.has(String(n.employee_id))) : needs;

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>Target Reminder</Text>
          <Text style={styles.headerSub}>{periodLabel} · who still needs a GP target</Text>
        </View>
        <TouchableOpacity
          style={[styles.emailBtn, emailBusy && { opacity: 0.6 }]}
          onPress={emailReminder}
          disabled={emailBusy}
          testID="reminder-email-btn"
        >
          {emailBusy ? <ActivityIndicator size="small" color="#fff" /> : (
            <><Ionicons name="mail-outline" size={14} color="#fff" /><Text style={styles.emailBtnText}>Email me</Text></>
          )}
        </TouchableOpacity>
      </View>

      {loading ? (
        <View style={styles.centerFill}><ActivityIndicator size="large" color={Colors.primary} /></View>
      ) : (
        <ScrollView
          style={{ flex: 1 }}
          contentContainerStyle={{ padding: 14, paddingBottom: 80 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}
        >
          {/* pt.488 — HR / owner: the 3rd-of-month WhatsApp to Store Directors */}
          {(['hr', 'superadmin'].includes(String(user?.role || '').toLowerCase()) || eid === '007') && <MissingTargetAlertCard employeeId={eid} />}

          {useGaps && gaps && <MissingTargetList data={gaps} onSet={setSetFor} onReason={reasonForGap} />}

          {/* Summary */}
          {reminder && !useGaps && (
            <View style={styles.summaryCard} testID="reminder-summary">
              <View style={styles.summaryTop}>
                <Text style={styles.summaryBig}>{reminder.without_target}</Text>
                <Text style={styles.summaryBigLabel}>with no {MONTHS[period.month - 1]} target</Text>
                <View style={styles.summaryPillOk}>
                  <Text style={styles.summaryPillOkText}>{reminder.with_target} set</Text>
                </View>
              </View>
              <View style={styles.chipRow}>
                {REASONS.map(r => {
                  const n = r.key === 'resigned' ? (summary.resigned || 0) : (summary[r.key] || 0);
                  if (n <= 0) return null;
                  return (
                    <View key={r.key} style={[styles.chip, { borderColor: r.color }]}>
                      <Ionicons name={r.icon} size={12} color={r.color} />
                      <Text style={[styles.chipText, { color: r.color }]}>{r.label}: {n}</Text>
                    </View>
                  );
                })}
              </View>
            </View>
          )}

          {/* Needs-target list (directors tag reasons) */}
          {otherNeeds.length > 0 && (
            <>
              <Text style={[styles.sectionTitle, useGaps && { marginTop: 14 }]}>{useGaps ? 'Others in your team without a target' : 'Staff without a target'} ({otherNeeds.length})</Text>
              {otherNeeds.map(item => {
                const m = reasonMeta(item.reason);
                return (
                  <View key={item.employee_id || item.name} style={styles.row} testID={`reminder-row-${item.employee_id || item.name}`}>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.rowName}>{item.name}</Text>
                      <Text style={styles.rowSub}>{item.branch} · {item.designation || '—'} · Net {fmtAED(item.net_sales)}</Text>
                      {!!item.reason_note && <Text style={styles.rowNote}>“{item.reason_note}”{item.tagged_by_name ? ` — ${item.tagged_by_name}` : ''}</Text>}
                    </View>
                    <TouchableOpacity
                      style={[styles.reasonChip, { backgroundColor: m.color + '18', borderColor: m.color }]}
                      onPress={() => { setReasonFor(item); setReasonNote(item.reason_note || ''); }}
                      testID={`reminder-tag-${item.employee_id || item.name}`}
                    >
                      <Ionicons name={m.icon} size={12} color={m.color} />
                      <Text style={[styles.reasonChipText, { color: m.color }]}>{item.reason_label}</Text>
                      <Ionicons name="chevron-down" size={11} color={m.color} />
                    </TouchableOpacity>
                  </View>
                );
              })}
            </>
          )}

          {needs.length === 0 && reminder && !useGaps && (
            <View style={styles.emptyOk} testID="reminder-all-set">
              <Ionicons name="checkmark-circle" size={30} color="#16A34A" />
              <Text style={styles.emptyOkText}>Every sales-eligible staffer has a {MONTHS[period.month - 1]} target. 🎉</Text>
            </View>
          )}

          {/* Resigned still in roster */}
          {(myResigned.length > 0 || globalResigned.length > 0) && (
            <>
              <Text style={[styles.sectionTitle, { marginTop: 18 }]}>
                Resigned — ask HR to remove ({(isHQ ? globalResigned : myResigned).length})
              </Text>
              <View style={styles.resignedNote}>
                <Ionicons name="warning" size={13} color="#B91C1C" />
                <Text style={styles.resignedNoteText}>
                  These accounts have resigned but still sit in the sales roster.
                  {isHQ ? ' Remove them from Employee Management.' : ' Ask HR to remove them.'}
                </Text>
              </View>
              {(isHQ ? globalResigned : myResigned).map(r => (
                <View key={r.employee_id || r.name} style={styles.resignedRow} testID={`reminder-resigned-${r.employee_id || r.name}`}>
                  <Ionicons name="exit-outline" size={16} color="#B91C1C" />
                  <View style={{ flex: 1 }}>
                    <Text style={styles.rowName}>{r.name}</Text>
                    <Text style={styles.rowSub}>
                      {r.branch}{r.director_name ? ` · Dir: ${r.director_name}` : ''}
                      {(r.has_target || r.still_has_target) ? ' · still has a target' : ''}
                    </Text>
                  </View>
                </View>
              ))}
            </>
          )}
        </ScrollView>
      )}

      {/* Reason picker */}
      <Modal visible={!!reasonFor} transparent animationType="fade" onRequestClose={() => setReasonFor(null)}>
        <View style={styles.backdrop}>
          <View style={styles.sheet} testID="reminder-reason-modal">
            <View style={styles.sheetHead}>
              <Text style={styles.sheetTitle}>Reason — {reasonFor?.name}</Text>
              <TouchableOpacity onPress={() => setReasonFor(null)}><Ionicons name="close" size={22} color={Colors.textSecondary} /></TouchableOpacity>
            </View>
            <Text style={styles.sheetHelp}>Why is there no GP target for {periodLabel}?</Text>
            <ScrollView style={{ maxHeight: 330 }}>
            {REASONS.map(r => (
              <TouchableOpacity
                key={r.key}
                style={styles.reasonOpt}
                onPress={() => saveReason(r.key)}
                disabled={savingReason}
                testID={`reminder-reason-opt-${r.key}`}
              >
                <Ionicons name={r.icon} size={16} color={r.color} />
                <Text style={styles.reasonOptText}>{r.label}</Text>
                {reasonFor?.reason === r.key && <Ionicons name="checkmark" size={16} color={Colors.primary} />}
              </TouchableOpacity>
            ))}
            </ScrollView>
            <TextInput
              style={styles.noteInput}
              placeholder="Optional note (e.g. back on 15th)"
              placeholderTextColor={Colors.textDisabled}
              value={reasonNote}
              onChangeText={setReasonNote}
              testID="reminder-reason-note"
            />
            {savingReason && <ActivityIndicator size="small" color={Colors.primary} style={{ marginTop: 8 }} />}
          </View>
        </View>
      </Modal>

      <SetGpTargetBox person={setFor} monthLabel={periodLabel} year={period.year} month={period.month} assignedBy={eid}
        onClose={() => setSetFor(null)} onDone={(r) => { setSetFor(null); setReceipt(r); load(); }} />
      <TargetSaveReceipt receipt={receipt} onClose={() => setReceipt(null)} />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  centerFill: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 17, fontWeight: '800', color: Colors.text },
  headerSub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 1 },
  emailBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: Colors.primary, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 7 },
  emailBtnText: { color: '#fff', fontWeight: '800', fontSize: 12 },

  summaryCard: { backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 16, borderWidth: 1, borderColor: Colors.border, marginBottom: 14 },
  summaryTop: { flexDirection: 'row', alignItems: 'baseline', gap: 8 },
  summaryBig: { fontSize: 34, fontWeight: '900', color: '#B45309' },
  summaryBigLabel: { fontSize: 12.5, color: Colors.textSecondary, flex: 1 },
  summaryPillOk: { backgroundColor: '#DCFCE7', borderRadius: 20, paddingHorizontal: 10, paddingVertical: 4 },
  summaryPillOkText: { color: '#15803D', fontWeight: '800', fontSize: 12 },
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 12 },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 4, borderWidth: 1, borderRadius: 20, paddingHorizontal: 9, paddingVertical: 4 },
  chipText: { fontSize: 11, fontWeight: '700' },

  sectionTitle: { fontSize: 13, fontWeight: '800', color: Colors.text, marginBottom: 8 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 12, borderWidth: 1, borderColor: Colors.border, marginBottom: 8 },
  rowName: { fontSize: 14, fontWeight: '700', color: Colors.text },
  rowSub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
  rowNote: { fontSize: 11.5, color: '#2563EB', marginTop: 3, fontStyle: 'italic' },
  reasonChip: { flexDirection: 'row', alignItems: 'center', gap: 4, borderWidth: 1, borderRadius: 20, paddingHorizontal: 10, paddingVertical: 6 },
  reasonChipText: { fontSize: 11.5, fontWeight: '800' },

  emptyOk: { alignItems: 'center', gap: 8, padding: 30 },
  emptyOkText: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center' },

  resignedNote: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#FEF2F2', borderWidth: 1, borderColor: '#FECACA', borderRadius: 10, padding: 10, marginBottom: 8 },
  resignedNoteText: { flex: 1, fontSize: 11.5, color: '#B91C1C' },
  resignedRow: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 12, borderWidth: 1, borderColor: '#FECACA', marginBottom: 8 },

  backdrop: { flex: 1, backgroundColor: 'rgba(0,0,0,0.4)', justifyContent: 'center', alignItems: 'center', padding: 20 },
  sheet: { width: '100%', maxWidth: 420, backgroundColor: Colors.cardBackground, borderRadius: 16, padding: 18 },
  sheetHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 },
  sheetTitle: { fontSize: 15, fontWeight: '800', color: Colors.text, flex: 1 },
  sheetHelp: { fontSize: 12.5, color: Colors.textSecondary, marginBottom: 10 },
  reasonOpt: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 11, borderBottomWidth: 1, borderBottomColor: Colors.border },
  reasonOptText: { flex: 1, fontSize: 14, color: Colors.text },
  noteInput: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, padding: 10, marginTop: 12, fontSize: 13, color: Colors.text },
});
