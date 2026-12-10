import React, { useEffect, useState, useCallback, useMemo } from 'react';
import { DEFAULT_BLOCKED, blockedNames, dayName } from '../../components/duty/blocked';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, TextInput, Modal } from 'react-native';
import { confirmDialog, showAlert } from '../../utils/dialog';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, router } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { CodePicker, Shift, codeStyle, slotText } from '../../components/duty/CodePicker';
import { CoverageBar, computeCoverage, HourLine } from '../../components/duty/CoverageBar';
import { DutyMixTable } from '../../components/duty/DutyMixTable';
import { ReasonTypeModal, ReasonType } from '../../components/duty/ReasonTypeModal';
import { CoverModal } from '../../components/duty/CoverModal';
import { CoverList, Cover } from '../../components/duty/CoverList';

// pt.418 — the planner: one day at a time, tap a staff member to set the duty; save / submit / approve / request changes
type Staff = { employee_id: string; name: string; designation?: string; weekly_off?: string | null; weekly_off_set_by?: string | null };
type Roster = { roster_id: string; branch: string; date_from: string; date_to: string; days: string[]; status: string; version?: number; entries: Record<string, Record<string, string>>; staff: Staff[]; shifts: Shift[]; min_headcount?: number; off_blocked_days?: string[]; comp_offs?: { employee_id: string; date: string; owed_dates?: string[] }[];
  validation: { errors: { msg: string }[]; warnings: { msg: string }[]; leave_days?: Record<string, string[]> }; changes: any[]; can: Record<string, any> & { edit_days?: string[] }; rejected_reason?: string; notes?: string; today?: string; reason_types?: ReasonType[];
  // pt.444 — published week edited by the manager → re-sent to the store head only; edit_count = how many edits were approved
  entries_live?: Record<string, Record<string, string>>; edit_count?: number; revision?: { status: 'editing' | 'pending_director'; by_name?: string; submitted_by_name?: string; submitted_at?: string; rejected_reason?: string; diff?: { employee_id: string; date: string; from_code?: string | null; to_code?: string | null }[] } | null };
type Pending = { employee_id: string; date: string; to_code: string; reason: string; from_code: string };

const STATUS: Record<string, [string, string, string]> = { draft: ['#F1F5F9', '#475569', 'Draft'], pending_director: ['#FEF3C7', '#92400E', 'Awaiting Store Director'], published: ['#DCFCE7', '#047857', 'Published'], rejected: ['#FEE2E2', '#B91C1C', 'Rejected'] };
const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const dow = (iso: string) => DOW[new Date(iso + 'T00:00:00').getDay()];
const dowKey = (iso: string) => dow(iso).toLowerCase();
const cap = (s?: string | null) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : '');
const dnum = (iso: string) => { const d = new Date(iso + 'T00:00:00'); return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`; };
const CH_STATUS: Record<string, [string, string]> = { pending_director: ['#92400E', 'Awaiting Store Director'], pending_hr: ['#6D28D9', 'Awaiting HR / owner'], approved: ['#047857', 'Applied'], rejected: ['#B91C1C', 'Rejected'] };

export default function RosterPlanner() {
  const { id, focus, date: focusDate, created, already, owed, none } = useLocalSearchParams<{ id: string; focus?: string; date?: string; created?: string; already?: string; owed?: string; none?: string }>();
  const user = useAuthStore((s) => s.user);
  const eid = user?.employee_id || '';
  const [r, setR] = useState<Roster | null>(null);
  const [entries, setEntries] = useState<Record<string, Record<string, string>>>({});
  const [day, setDay] = useState(focusDate || '');
  const [owedBanner, setOwedBanner] = useState(!!focus); // pt.422 — arrived from the digest link: the replacement OFF is already placed
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState('');
  const [pick, setPick] = useState<Staff | null>(null);
  const [changeMode, setChangeMode] = useState(false);
  const [pending, setPending] = useState<Pending[]>([]);
  const [reasonFor, setReasonFor] = useState<Pending | null>(null);
  const [reasonText, setReasonText] = useState('');
  const [rejectText, setRejectText] = useState('');
  const [showReject, setShowReject] = useState<'roster' | string | null>(null);
  const [suggested, setSuggested] = useState<Set<string>>(new Set());
  const [compOff, setCompOff] = useState<{ s: Staff; from: string; options: { date: string; on_duty: number }[] } | null>(null);
  const [showReason, setShowReason] = useState(false);
  const [showCover, setShowCover] = useState(false);
  const [covers, setCovers] = useState<Cover[]>([]);

  const load = useCallback(async () => {
    if (!eid || !id) return;
    try { const d = (await api.get(`/duty-roster/rosters/${id}`, { params: { employee_id: eid } })).data as Roster; setR(d); setEntries(d.entries || {}); setDay((cur) => cur && d.days.includes(cur) ? cur : (d.days.find((x) => x >= new Date().toISOString().slice(0, 10)) || d.days[0])); setDirty(false); setSuggested(new Set()); }
    catch (e: any) { showAlert('Roster', e?.response?.data?.detail || 'Could not load'); router.back(); }
  }, [eid, id]);
  useEffect(() => { load(); }, [load]);
  const loadCovers = useCallback(async () => {
    if (!eid || !id) return;
    try { setCovers((await api.get('/duty-roster/covers', { params: { employee_id: eid, scope: 'manage', roster_id: id, limit: 30 } })).data.covers || []); } catch { setCovers([]); }
  }, [eid, id]);
  useEffect(() => { if (r?.can.cover) loadCovers(); }, [r?.can.cover, loadCovers]);

  const shiftIdx = useMemo(() => Object.fromEntries((r?.shifts || []).map((s) => [s.shift_id, s])), [r]);
  const coverage = useMemo(() => computeCoverage(r?.days || [], entries, (r?.staff || []).map((s) => s.employee_id), r?.min_headcount || 0), [r, entries]);
  const blockedDays = r?.off_blocked_days ?? DEFAULT_BLOCKED;   // pt.634 — Duty Roster → Settings (Saturday + Sunday unless HR changed it)
  const blockedOff = (iso: string) => blockedDays.includes(dowKey(iso));
  const offCount = (sid: string) => Object.values(entries[sid] || {}).filter((c) => c === 'OFF').length;
  const blanks = useMemo(() => (r ? r.staff.reduce((n, s) => n + r.days.filter((d) => !(entries[s.employee_id] || {})[d]).length, 0) : 0), [r, entries]);
  const unsetWo = r ? r.staff.filter((s) => !s.weekly_off).length : 0;
  const woWorked = (s: Staff, d: string) => { const c = (entries[s.employee_id] || {})[d]; return !!s.weekly_off && dowKey(d) === s.weekly_off && !!c && c !== 'OFF' && c !== 'LEAVE'; };
  const compOffCell = (sid: string, d: string) => (entries[sid] || {})[d] === 'OFF' && !!(r?.comp_offs || []).some((c) => c.employee_id === sid && c.date === d);
  const focusStaff = focus ? r?.staff.find((s) => s.employee_id === focus) : undefined;

  const suggest = async () => {
    if (!(await confirmDialog('Suggest a plan?', `Fills the ${blanks} blank dut${blanks === 1 ? 'y' : 'ies'} — 1 weekly off per person on an allowed day, then thin days first; each person gets the shift they are most under on (this week + the last 4 published weeks). Nothing is saved until you tap Save draft.`, 'Suggest'))) return;
    setBusy('suggest');
    try {
      const d = (await api.post(`/duty-roster/rosters/${id}/suggest`, { employee_id: eid })).data;
      setEntries(d.entries || {}); setSuggested(new Set((d.cells || []).map((c: any) => `${c.employee_id}|${c.date}`))); setDirty(true);
      showAlert('Suggested', `${d.filled} duties filled${d.offs_suggested ? ` incl. ${d.offs_suggested} weekly off${d.offs_suggested === 1 ? '' : 's'}${blockedDays.length ? ` (never on ${blockedNames(blockedDays)})` : ''}` : ''} (fairness over ${d.weeks_considered} earlier week${d.weeks_considered === 1 ? '' : 's'}).${(d.steered || []).length ? ` ${(d.steered as any[]).map((x) => x.name.split(' ')[0]).join(', ')} ${(d.steered as any[]).length === 1 ? 'is' : 'are'} carrying too many evenings, so no evening shift was suggested for ${(d.steered as any[]).length === 1 ? 'them' : 'them'}.` : ''} Review the dashed cells, then Save draft.`);
    } catch (e: any) { const d = e?.response?.data?.detail; showAlert('Not suggested', typeof d === 'string' ? d : 'Please try again'); }
    finally { setBusy(''); }
  };

  const setCode = (sid: string, code: string) => {
    if (changeMode) {
      const from = (r?.entries[sid] || {})[day] || '';
      if (from === code) return;
      setReasonFor({ employee_id: sid, date: day, to_code: code, from_code: from, reason: '' }); setReasonText('');
      return;
    }
    const prev = (entries[sid] || {})[day] || '';
    setEntries((e) => { const row = { ...(e[sid] || {}) }; if (code) row[day] = code; else delete row[day]; return { ...e, [sid]: row }; });
    setSuggested((p) => { if (!p.has(`${sid}|${day}`)) return p; const n = new Set(p); n.delete(`${sid}|${day}`); return n; });
    setDirty(true);
    // pt.421 — rostered on their fixed weekly off → offer a replacement off day (strongest-covered days first)
    const s = r?.staff.find((x) => x.employee_id === sid);
    if (r && s?.weekly_off && dowKey(day) === s.weekly_off && code && code !== 'OFF' && code !== 'LEAVE' && (prev === 'OFF' || !prev)) {
      const row = entries[sid] || {};
      const hasOtherOff = r.days.some((d) => d !== day && row[d] === 'OFF');
      if (!hasOtherOff) {
        const options = r.days.filter((d) => d !== day && !blockedOff(d) && row[d] !== 'OFF' && row[d] !== 'LEAVE').map((d) => ({ date: d, on_duty: coverage.days[d]?.on_duty || 0 })).sort((a, b) => b.on_duty - a.on_duty).slice(0, 3);
        if (options.length) setCompOff({ s, from: day, options });
      }
    }
  };
  const giveCompOff = (d: string) => {
    if (!compOff) return;
    setEntries((e) => ({ ...e, [compOff.s.employee_id]: { ...(e[compOff.s.employee_id] || {}), [d]: 'OFF' } }));
    setSuggested((p) => { const n = new Set(p); n.delete(`${compOff.s.employee_id}|${d}`); return n; });
    setDirty(true); setCompOff(null);
  };
  const confirmReason = () => {
    if (!reasonFor || !reasonText.trim()) return;
    setPending((p) => [...p.filter((x) => !(x.employee_id === reasonFor.employee_id && x.date === reasonFor.date)), { ...reasonFor, reason: reasonText.trim() }]);
    setReasonFor(null);
  };
  const isPub = r?.status === 'published';
  const act = async (what: string, body: any = {}) => {
    setBusy(what);
    try {
      if (what === 'save') await api.put(`/duty-roster/rosters/${id}`, { employee_id: eid, entries });
      else if (what === 'submit') { if (dirty) await api.put(`/duty-roster/rosters/${id}`, { employee_id: eid, entries }); await api.post(`/duty-roster/rosters/${id}/submit`, { employee_id: eid, ...body }); setShowReason(false); showAlert(isPub ? 'Sent for approval' : 'Sent for approval', isPub ? "The Store Director and HR were asked — whoever approves first decides. Staff keep today's current duty until then." : 'The Store Director has been notified.'); }
      else if (what === 'approve') { await api.post(`/duty-roster/rosters/${id}/approve`, { employee_id: eid }); showAlert(isPub ? 'Edit approved' : 'Published', isPub ? 'Only the staff whose days changed are notified.' : 'Every staff member on the roster gets a WhatsApp + app notification.'); }
      else if (what === 'discard') { await api.post(`/duty-roster/rosters/${id}/revision/discard`, { employee_id: eid }); }
      else if (what === 'delete') { await api.delete(`/duty-roster/rosters/${id}`, { params: { employee_id: eid } }); showAlert('Deleted', 'The roster was removed.'); router.back(); return; }
      else if (what === 'reject') { await api.post(`/duty-roster/rosters/${id}/reject`, { employee_id: eid, reason: body.reason }); setShowReject(null); setRejectText(''); }
      else if (what === 'changes') { await api.post(`/duty-roster/rosters/${id}/changes`, { employee_id: eid, items: pending.map((p) => ({ employee_id: p.employee_id, date: p.date, to_code: p.to_code, reason: p.reason })) }); setPending([]); setChangeMode(false); showAlert('Change requested', 'The Store Director, then HR / owner, must approve before staff see it.'); }
      else if (what.startsWith('ch-approve:')) await api.post(`/duty-roster/changes/${what.split(':')[1]}/approve`, { employee_id: eid });
      else if (what.startsWith('ch-reject:')) { await api.post(`/duty-roster/changes/${what.split(':')[1]}/reject`, { employee_id: eid, reason: body.reason }); setShowReject(null); setRejectText(''); }
      await load();
    } catch (e: any) {
      const d = e?.response?.data?.detail; const msg = typeof d === 'string' ? d : (d?.validation?.errors?.map((x: any) => x.msg).join('\n') || d?.detail || 'Please try again');
      showAlert('Not saved', msg);
      if (isPub) load();
    } finally { setBusy(''); }
  };

  if (!r) return <SafeAreaView style={styles.container}><View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View></SafeAreaView>;
  const st = STATUS[r.status] || ['#F1F5F9', '#475569', r.status];
  const warns = r.validation.warnings.filter((w: any) => w.kind !== 'thin' && w.kind !== 'wo_override'); // thin days + weekly-off overrides are drawn live in the bars / rows
  const dayEditable = !isPub || (r.can.edit_days || []).includes(day);
  const editable = r.can.plan && !changeMode && dayEditable;
  const canCoverDay = !!r.can.cover && day >= (r.today || '');
  const openChanges = (r.changes || []).filter((c) => c.status === 'pending_director' || c.status === 'pending_hr');
  const pendingCell = (sid: string) => pending.find((p) => p.employee_id === sid && p.date === day);
  const changeWaiting = (sid: string) => openChanges.some((c) => (c.items || []).some((it: any) => it.employee_id === sid && it.date === day));

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton testID="dr-plan-back" />
        <View style={{ flex: 1, alignItems: 'center' }}><Text style={styles.headerTitle}>{r.branch}</Text><Text style={styles.headerSub}>{dow(r.date_from)} {dnum(r.date_from)} → {dow(r.date_to)} {dnum(r.date_to)}{r.version ? ` · v${r.version}` : ''}</Text></View>
        <View style={{ alignItems: 'flex-end', gap: 4 }}>
          <View style={[styles.badge, { backgroundColor: st[0] }]}><Text style={[styles.badgeText, { color: st[1] }]} testID="dr-plan-status">{st[2]}</Text></View>
          {isPub && <Text style={styles.editCount} testID="dr-plan-edit-count">{r.edit_count ? `Edited ${r.edit_count}×` : 'Not edited'}</Text>}
        </View>
      </View>
      {!!r.rejected_reason && r.status === 'rejected' && <View style={styles.rejectedBar} testID="dr-plan-rejected"><Text style={styles.rejectedText}>Rejected: {r.rejected_reason}</Text></View>}
      {isPub && !!r.revision && (
        <View style={[styles.revBar, r.revision.status === 'pending_director' && { backgroundColor: '#FEF3C7' }]} testID="dr-plan-revision">
          <Ionicons name={r.revision.status === 'pending_director' ? 'hourglass-outline' : 'create-outline'} size={16} color="#92400E" />
          <Text style={styles.revText}>
            {r.revision.status === 'pending_director'
              ? `Edit by ${r.revision.submitted_by_name || r.revision.by_name || 'the manager'} (${(r.revision.diff || []).length} day(s)) is waiting for the Store Director. Staff still see the current week.`
              : `Editing today's duties (${(r.revision.diff || []).length} change(s) so far). Send it for approval — the Store Director or HR approves.`}
            {!!r.revision.rejected_reason && ` Last edit sent back: ${r.revision.rejected_reason}`}
          </Text>
        </View>
      )}
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.dayBar} contentContainerStyle={{ paddingHorizontal: 12 }}>
        {r.days.map((d) => {
          const planned = r.staff.filter((s) => (entries[s.employee_id] || {})[d]).length;
          return (
            <TouchableOpacity key={d} onPress={() => setDay(d)} style={[styles.dayChip, day === d && styles.dayChipOn, blockedOff(d) && day !== d && { borderColor: '#FCA5A5' }, coverage.days[d]?.thin && day !== d && { backgroundColor: '#FFFBEB', borderColor: '#F59E0B' }]} testID={`dr-day-${d}`}>
              <Text style={[styles.dayDow, day === d && { color: '#EDE9FE' }]}>{dow(d)}</Text>
              <Text style={[styles.dayNum, day === d && { color: '#fff' }]}>{dnum(d)}</Text>
              <Text style={[styles.dayCount, day === d && { color: '#DDD6FE' }]}>{planned}/{r.staff.length}</Text>
            </TouchableOpacity>
          );
        })}
      </ScrollView>
      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ padding: 16, paddingBottom: 120 }}>
        {blockedOff(day) && <Text style={styles.blockedNote} testID="dr-plan-blocked">No weekly off on {dayName(dowKey(day))}s.</Text>}
        <CoverageBar days={r.days} coverage={coverage} shifts={r.shifts} staffCount={r.staff.length} selected={day} onSelect={setDay} />
        {(r.can.plan || r.can.approve || r.status === 'published') && <DutyMixTable days={r.days} coverage={coverage} shifts={r.shifts} staffCount={r.staff.length} />}
        <HourLine day={day} entries={entries} staffIds={r.staff.map((s) => s.employee_id)} shifts={r.shifts} />
        {owedBanner && !!focusStaff && (
          <View style={styles.owedBanner} testID="dr-plan-owed-banner">
            <Ionicons name="gift-outline" size={18} color="#065F46" />
            <Text style={styles.owedText}>{created === '1' ? 'New draft created from the last published week. ' : ''}{none === '1' ? `${focusStaff.name.split(' ')[0]} no longer owes a replacement off — it was given or closed after the digest went out. Nothing was added.` : already === '1' ? `${focusStaff.name.split(' ')[0]} already has an extra OFF on ${focusDate ? `${dow(focusDate)} ${dnum(focusDate)}` : 'this week'}.` : `Replacement OFF placed for ${focusStaff.name.split(' ')[0]} on ${focusDate ? `${dow(focusDate)} ${dnum(focusDate)}` : 'the best-covered day'} — move it if needed, then submit.`}{owed && owed !== '0' ? ` Still owed: ${owed}.` : ''}</Text>
            <TouchableOpacity onPress={() => setOwedBanner(false)} testID="dr-plan-owed-close"><Ionicons name="close" size={18} color="#065F46" /></TouchableOpacity>
          </View>
        )}
        {r.can.plan && unsetWo > 0 && (
          <TouchableOpacity style={styles.woBanner} onPress={() => router.push(`/duty-roster/weekly-off?branch=${encodeURIComponent(r.branch)}` as any)} testID="dr-plan-wo-banner">
            <Ionicons name="calendar-clear-outline" size={18} color="#9A3412" />
            <Text style={styles.woBannerText}>{unsetWo} staff have no fixed weekly off yet — set them once and every new roster starts with the OFF in place.</Text>
            <Text style={[styles.woBannerText, { fontWeight: '800' }]}>Set</Text>
          </TouchableOpacity>
        )}
        {editable && blanks > 0 && (
          <TouchableOpacity disabled={!!busy} style={[styles.suggestBtn, !!busy && { opacity: 0.5 }]} onPress={suggest} testID="dr-plan-suggest">
            <Ionicons name="sparkles-outline" size={18} color="#0E7490" />
            <Text style={styles.suggestText}>{busy === 'suggest' ? 'Working out a fair plan…' : `Suggest a plan · ${blanks} blank dut${blanks === 1 ? 'y' : 'ies'}`}</Text>
          </TouchableOpacity>
        )}
        {r.can.plan && (
          <TouchableOpacity style={styles.fairLink} onPress={() => router.push(`/duty-roster/fairness?branch=${encodeURIComponent(r.branch)}` as any)} testID="dr-plan-fairness">
            <Ionicons name="podium-outline" size={15} color="#1D4ED8" />
            <Text style={styles.fairLinkText}>Who is carrying the evenings? Open the fairness board</Text>
            <Ionicons name="chevron-forward" size={14} color="#1D4ED8" />
          </TouchableOpacity>
        )}
        {isPub && (r.can.plan || r.can.approve) && (
          <View style={styles.lockBar} testID="dr-plan-locked-hint">
            <Ionicons name="lock-closed-outline" size={16} color="#1E3A8A" />
            <Text style={styles.lockText}>{(r.can.edit_days || []).length > 1 ? 'Approved week — every change needs a reason type and goes to the Store Director or HR.' : "Approved week — only today's duties can be changed here (the Store Director or HR approves). Other days: Emergency cover below, or staff swap shifts in My Duty."}</Text>
          </View>
        )}
        {canCoverDay && (
          <TouchableOpacity style={styles.coverBtn} onPress={() => setShowCover(true)} testID="dr-plan-cover">
            <Ionicons name="medkit-outline" size={18} color="#B45309" />
            <Text style={styles.coverText}>Emergency cover · {dow(day)} {dnum(day)}</Text>
            <Ionicons name="chevron-forward" size={16} color="#B45309" />
          </TouchableOpacity>
        )}
        <CoverList covers={covers.filter((c) => ['open', 'asked', 'declined'].includes(c.status) || c.date === day)} employeeId={eid} onChanged={() => { load(); loadCovers(); }} manage title="Emergency cover" />
        {r.validation.errors.length > 0 && <View style={styles.errBox} testID="dr-plan-errors">{r.validation.errors.map((e, i) => <Text key={i} style={styles.errText}>• {e.msg}</Text>)}</View>}
        {warns.length > 0 && <View style={styles.warnBox} testID="dr-plan-warnings">{warns.slice(0, 6).map((w, i) => <Text key={i} style={styles.warnText}>• {w.msg}</Text>)}{warns.length > 6 && <Text style={styles.warnText}>… {warns.length - 6} more</Text>}</View>}
        {changeMode && <View style={styles.changeBar} testID="dr-plan-changemode"><Text style={styles.changeText}>Change mode — tap a staff member, pick the new duty and give the reason (purchase duty, health, prayer, staffing…). {pending.length} change(s) ready.</Text></View>}
        {r.staff.map((s) => {
          const code = (entries[s.employee_id] || {})[day];
          const pc = pendingCell(s.employee_id);
          const cs = codeStyle(pc ? pc.to_code : code, r.shifts);
          const sh = shiftIdx[code || ''];
          const canTap = editable || (changeMode && r.can.request_change);
          const isSug = suggested.has(`${s.employee_id}|${day}`);
          const over = woWorked(s, day);
          const isFocus = focus === s.employee_id;
          const isComp = compOffCell(s.employee_id, day);
          return (
            <TouchableOpacity key={s.employee_id} disabled={!canTap} onPress={() => setPick(s)} style={[styles.row, pc && { borderColor: '#7C3AED' }, isSug && styles.rowSuggested, over && { borderColor: '#F59E0B' }, isFocus && styles.rowFocus]} testID={`dr-cell-${s.employee_id}`}>
              <View style={{ flex: 1 }}>
                <Text style={styles.name}>{s.name}</Text>
                <Text style={styles.desig}>{s.designation || ''}{s.weekly_off ? ` · WO ${cap(s.weekly_off)}` : ' · no fixed weekly off'}{offCount(s.employee_id) ? ` · ${offCount(s.employee_id)} off` : ''}{changeWaiting(s.employee_id) ? ' · change pending' : ''}</Text>
                {over && <Text style={styles.overText} testID={`dr-wo-worked-${s.employee_id}`}>On duty on their weekly off — counted in HR's weekly-off report</Text>}
              </View>
              <View style={[styles.codePill, { backgroundColor: cs.bg }]}><Text style={[styles.codeText, { color: cs.fg }]}>{cs.label}</Text>{!!sh && !pc && <Text style={styles.codeSub}>{slotText(sh)}</Text>}{!!pc && <Text style={[styles.codeSub, { color: '#6D28D9' }]}>was {codeStyle(pc.from_code, r.shifts).label}</Text>}{isSug && <Text style={[styles.codeSub, { color: '#0E7490', fontWeight: '800' }]}>suggested</Text>}{code === 'OFF' && s.weekly_off === dowKey(day) && <Text style={styles.codeSub}>fixed weekly off</Text>}{isComp && <Text style={[styles.codeSub, { color: '#065F46', fontWeight: '800' }]} testID={`dr-compoff-cell-${s.employee_id}`}>replacement off</Text>}</View>
              {canTap && <Ionicons name="chevron-forward" size={16} color="#94A3B8" />}
            </TouchableOpacity>
          );
        })}
        {openChanges.length > 0 && (
          <View style={{ marginTop: 18 }} testID="dr-plan-changes">
            <Text style={styles.section}>Pending changes</Text>
            {openChanges.map((c) => {
              const cst = CH_STATUS[c.status] || ['#64748B', c.status];
              const canAct = (c.status === 'pending_director' && r.can.approve_change_director) || (c.status === 'pending_hr' && r.can.approve_change_hr);
              return (
                <View key={c.change_id} style={styles.changeCard} testID={`dr-change-${c.change_id}`}>
                  <Text style={styles.name}>{c.requested_by_name} · <Text style={{ color: cst[0] }}>{cst[1]}</Text></Text>
                  {(c.items || []).map((it: any, i: number) => <Text key={i} style={styles.desig}>{it.name} · {dow(it.date)} {dnum(it.date)}: {codeStyle(it.from_code, r.shifts).label} → <Text style={{ fontWeight: '800', color: '#1E293B' }}>{codeStyle(it.to_code, r.shifts).label}</Text> — {it.reason}</Text>)}
                  {canAct && (
                    <View style={styles.actions}>
                      <TouchableOpacity style={[styles.btn, { backgroundColor: c.status === 'pending_hr' ? '#6D28D9' : '#047857' }]} onPress={() => act(`ch-approve:${c.change_id}`)} testID={`dr-ch-approve-${c.change_id}`}><Text style={styles.btnText}>{c.status === 'pending_hr' ? 'Final approve' : 'Approve'}</Text></TouchableOpacity>
                      <TouchableOpacity style={[styles.btn, styles.btnOutline]} onPress={() => { setShowReject(c.change_id); setRejectText(''); }} testID={`dr-ch-reject-${c.change_id}`}><Text style={[styles.btnText, { color: '#B91C1C' }]}>Reject</Text></TouchableOpacity>
                    </View>
                  )}
                </View>
              );
            })}
          </View>
        )}
      </ScrollView>
      <View style={styles.footer}>
        {r.can.plan && !changeMode && <TouchableOpacity disabled={!dirty || !!busy} onPress={() => act('save')} style={[styles.fbtn, styles.fbtnOutline, (!dirty || !!busy) && { opacity: 0.5 }]} testID="dr-plan-save"><Text style={[styles.fbtnText, { color: Colors.primary }]}>{busy === 'save' ? 'Saving…' : isPub ? 'Save edit' : 'Save draft'}</Text></TouchableOpacity>}
        {r.can.submit && !changeMode && <TouchableOpacity disabled={!!busy} onPress={async () => { if (isPub) { setShowReason(true); return; } if (await confirmDialog('Send for approval?', 'The Store Director will be asked to approve this roster.', 'Send')) act('submit'); }} style={[styles.fbtn, !!busy && { opacity: 0.5 }]} testID="dr-plan-submit"><Text style={styles.fbtnText}>{busy === 'submit' ? 'Sending…' : isPub ? 'Send change for approval' : 'Submit for approval'}</Text></TouchableOpacity>}
        {r.can.discard_revision && !changeMode && <TouchableOpacity disabled={!!busy} onPress={async () => { if (await confirmDialog('Discard this edit?', 'The published week stays as it is.', 'Discard')) act('discard'); }} style={[styles.fbtn, styles.fbtnOutline, !!busy && { opacity: 0.5 }]} testID="dr-plan-discard"><Text style={[styles.fbtnText, { color: '#64748B' }]}>Discard edit</Text></TouchableOpacity>}
        {r.can.approve && <TouchableOpacity disabled={!!busy} onPress={async () => { if (await confirmDialog(isPub ? 'Approve the edit?' : 'Approve & publish?', isPub ? 'Staff whose days changed get a WhatsApp.' : 'Staff will see it in My Duty and get a WhatsApp.', 'Approve')) act('approve'); }} style={[styles.fbtn, { backgroundColor: '#047857' }, !!busy && { opacity: 0.5 }]} testID="dr-plan-approve"><Text style={styles.fbtnText}>{isPub ? 'Approve edit' : 'Approve & publish'}</Text></TouchableOpacity>}
        {r.can.approve && <TouchableOpacity disabled={!!busy} onPress={() => { setShowReject('roster'); setRejectText(''); }} style={[styles.fbtn, styles.fbtnOutline, { borderColor: '#FCA5A5' }]} testID="dr-plan-reject"><Text style={[styles.fbtnText, { color: '#B91C1C' }]}>{isPub ? 'Send edit back' : 'Reject'}</Text></TouchableOpacity>}
        {r.can.delete && !changeMode && <TouchableOpacity disabled={!!busy} onPress={async () => { if (await confirmDialog('Delete this roster?', isPub ? 'Staff already have this week — it disappears from My Duty.' : 'The draft is removed (a copy is kept in the trash).', 'Delete')) act('delete'); }} style={[styles.fbtn, styles.fbtnOutline, { borderColor: '#FCA5A5', flex: 0, paddingHorizontal: 12 }, !!busy && { opacity: 0.5 }]} testID="dr-plan-delete"><Ionicons name="trash-outline" size={16} color="#B91C1C" /></TouchableOpacity>}
        {r.can.request_change && !changeMode && <TouchableOpacity onPress={() => setChangeMode(true)} style={[styles.fbtn, { backgroundColor: '#6D28D9' }]} testID="dr-plan-change-mode"><Text style={styles.fbtnText}>Request a change</Text></TouchableOpacity>}
        {changeMode && <TouchableOpacity disabled={!pending.length || !!busy} onPress={() => act('changes')} style={[styles.fbtn, { backgroundColor: '#6D28D9' }, (!pending.length || !!busy) && { opacity: 0.5 }]} testID="dr-plan-change-send"><Text style={styles.fbtnText}>Send {pending.length} change(s)</Text></TouchableOpacity>}
        {changeMode && <TouchableOpacity onPress={() => { setChangeMode(false); setPending([]); }} style={[styles.fbtn, styles.fbtnOutline]} testID="dr-plan-change-cancel"><Text style={[styles.fbtnText, { color: '#64748B' }]}>Cancel</Text></TouchableOpacity>}
      </View>
      <ReasonTypeModal visible={showReason} types={r.reason_types || []} title="Why is today's duty changing?" subtitle="The Store Director or HR approves — whoever acts first decides. Staff keep the current duty until then." sendLabel="Send for approval" busy={busy === 'submit'} onSend={(t, n) => act('submit', { reason_type: t, reason: n })} onClose={() => setShowReason(false)} />
      <CoverModal visible={showCover} day={day} dayLabel={`${dow(day)} ${dnum(day)}`} staff={r.staff} entries={r.entries_live || r.entries} shifts={r.shifts} employeeId={eid} onClose={() => setShowCover(false)} onDone={() => { setShowCover(false); load(); loadCovers(); }} />
      <CodePicker visible={!!pick} title={pick?.name || ''} subtitle={`${dow(day)} ${dnum(day)}${pick && (r.validation.leave_days || {})[pick.employee_id]?.includes(day) ? ' · approved leave' : ''}`} current={pick ? (entries[pick.employee_id] || {})[day] : undefined} shifts={r.shifts} blockedOff={blockedOff(day)} onPick={(code) => { if (pick) setCode(pick.employee_id, code); setPick(null); }} onClose={() => setPick(null)} />
      <Modal visible={!!compOff} transparent animationType="fade" onRequestClose={() => setCompOff(null)}>
        <View style={styles.centerModal}><View style={styles.dialog} testID="dr-compoff-dialog">
          <Text style={styles.dialogTitle}>Replacement off for {compOff?.s.name.split(' ')[0]}?</Text>
          <Text style={styles.desig}>{compOff?.s.name}'s weekly off is {compOff ? dow(compOff.from) : ''} and they are now on duty that day. Pick another off this week — best-covered days first:</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 12 }}>
            {compOff?.options.map((o) => <TouchableOpacity key={o.date} onPress={() => giveCompOff(o.date)} style={[styles.btn, { backgroundColor: '#047857' }]} testID={`dr-compoff-${o.date}`}><Text style={styles.btnText}>{dow(o.date)} {dnum(o.date)} · {o.on_duty} on duty</Text></TouchableOpacity>)}
          </View>
          <View style={styles.actions}><TouchableOpacity onPress={() => setCompOff(null)} style={[styles.btn, styles.btnOutline]} testID="dr-compoff-skip"><Text style={[styles.btnText, { color: '#64748B' }]}>No replacement off</Text></TouchableOpacity></View>
        </View></View>
      </Modal>
      <Modal visible={!!reasonFor} transparent animationType="fade" onRequestClose={() => setReasonFor(null)}>
        <View style={styles.centerModal}><View style={styles.dialog} testID="dr-plan-reason">
          <Text style={styles.dialogTitle}>Reason for this change</Text>
          <Text style={styles.desig}>{reasonFor && r.staff.find((s) => s.employee_id === reasonFor.employee_id)?.name} · {reasonFor && `${dow(reasonFor.date)} ${dnum(reasonFor.date)}`}: {reasonFor && codeStyle(reasonFor.from_code, r.shifts).label} → {reasonFor && codeStyle(reasonFor.to_code, r.shifts).label}</Text>
          <TextInput value={reasonText} onChangeText={setReasonText} autoFocus placeholder="e.g. purchase duty, health issue, prayer / morning duty, staffing shortage" style={styles.input} testID="dr-plan-reason-input" multiline />
          <View style={styles.actions}><TouchableOpacity onPress={() => setReasonFor(null)} style={[styles.btn, styles.btnOutline]}><Text style={[styles.btnText, { color: '#64748B' }]}>Back</Text></TouchableOpacity><TouchableOpacity disabled={!reasonText.trim()} onPress={confirmReason} style={[styles.btn, { backgroundColor: '#6D28D9', opacity: reasonText.trim() ? 1 : 0.5 }]} testID="dr-plan-reason-ok"><Text style={styles.btnText}>Add change</Text></TouchableOpacity></View>
        </View></View>
      </Modal>
      <Modal visible={!!showReject} transparent animationType="fade" onRequestClose={() => setShowReject(null)}>
        <View style={styles.centerModal}><View style={styles.dialog} testID="dr-plan-reject-dialog">
          <Text style={styles.dialogTitle}>{showReject === 'roster' ? 'Reject this roster' : 'Reject this change'}</Text>
          <TextInput value={rejectText} onChangeText={setRejectText} autoFocus placeholder="Tell the planner what to fix (required)" style={styles.input} testID="dr-plan-reject-input" multiline />
          <View style={styles.actions}><TouchableOpacity onPress={() => setShowReject(null)} style={[styles.btn, styles.btnOutline]}><Text style={[styles.btnText, { color: '#64748B' }]}>Back</Text></TouchableOpacity><TouchableOpacity disabled={!rejectText.trim() || !!busy} onPress={() => act(showReject === 'roster' ? 'reject' : `ch-reject:${showReject}`, { reason: rejectText.trim() })} style={[styles.btn, { backgroundColor: '#B91C1C', opacity: rejectText.trim() ? 1 : 0.5 }]} testID="dr-plan-reject-send"><Text style={styles.btnText}>Reject</Text></TouchableOpacity></View>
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
  badge: { borderRadius: 999, paddingHorizontal: 9, paddingVertical: 4, maxWidth: 110 },
  badgeText: { fontSize: 10.5, fontWeight: '800', textAlign: 'center' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  rejectedBar: { backgroundColor: '#FEE2E2', padding: 8 },
  rejectedText: { color: '#B91C1C', fontSize: 12.5, fontWeight: '700', textAlign: 'center' },
  editCount: { fontSize: 10.5, color: '#64748B', fontWeight: '700' },
  revBar: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#FFFBEB', paddingHorizontal: 12, paddingVertical: 8 },
  revText: { flex: 1, color: '#92400E', fontSize: 12, fontWeight: '600' },
  lockBar: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#EFF6FF', borderWidth: 1, borderColor: '#BFDBFE', borderRadius: 12, padding: 10, marginBottom: 10 },
  lockText: { flex: 1, fontSize: 12, color: '#1E3A8A', lineHeight: 17, fontWeight: '600' },
  coverBtn: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#FFFBEB', borderWidth: 1.5, borderColor: '#F59E0B', borderRadius: 12, paddingVertical: 11, paddingHorizontal: 12, marginBottom: 10 },
  coverText: { flex: 1, fontSize: 13.5, fontWeight: '800', color: '#B45309' },
  dayBar: { backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: '#E2E8F0', paddingVertical: 10, maxHeight: 84 },
  dayChip: { width: 64, alignItems: 'center', borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 12, paddingVertical: 7, marginRight: 8, backgroundColor: '#fff' },
  dayChipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  dayDow: { fontSize: 11, fontWeight: '800', color: '#64748B' },
  dayNum: { fontSize: 13, fontWeight: '800', color: '#1E293B', marginTop: 1 },
  dayCount: { fontSize: 10, color: '#94A3B8', marginTop: 2 },
  blockedNote: { fontSize: 12, color: '#B91C1C', fontWeight: '700', marginBottom: 8 },
  errBox: { backgroundColor: '#FEE2E2', borderRadius: 10, padding: 10, marginBottom: 10 },
  errText: { color: '#B91C1C', fontSize: 12.5, lineHeight: 18 },
  warnBox: { backgroundColor: '#FEF3C7', borderRadius: 10, padding: 10, marginBottom: 10 },
  warnText: { color: '#92400E', fontSize: 12, lineHeight: 17 },
  changeBar: { backgroundColor: '#EDE9FE', borderRadius: 10, padding: 10, marginBottom: 10 },
  changeText: { color: '#5B21B6', fontSize: 12.5, lineHeight: 18, fontWeight: '600' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#E2E8F0', padding: 12, marginBottom: 8 },
  rowSuggested: { borderStyle: 'dashed', borderColor: '#0E7490', borderWidth: 1.5 },
  rowFocus: { borderColor: '#059669', borderWidth: 2, backgroundColor: '#ECFDF5' },
  owedBanner: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#ECFDF5', borderWidth: 1, borderColor: '#6EE7B7', borderRadius: 12, padding: 10, marginBottom: 10 },
  owedText: { flex: 1, fontSize: 12, color: '#065F46', lineHeight: 17, fontWeight: '600' },
  fairLink: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingVertical: 6, paddingHorizontal: 4, marginBottom: 8 },
  fairLinkText: { flex: 1, fontSize: 12, color: '#1D4ED8', fontWeight: '700' },
  overText: { fontSize: 11, color: '#B45309', fontWeight: '700', marginTop: 3 },
  woBanner: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#FFF7ED', borderWidth: 1, borderColor: '#FDBA74', borderRadius: 12, padding: 10, marginBottom: 10 },
  woBannerText: { flex: 1, fontSize: 12, color: '#9A3412', lineHeight: 17 },
  suggestBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, borderWidth: 1.5, borderColor: '#0E7490', borderStyle: 'dashed', borderRadius: 12, paddingVertical: 11, marginBottom: 10, backgroundColor: '#ECFEFF' },
  suggestText: { fontSize: 13, fontWeight: '800', color: '#0E7490' },
  name: { fontSize: 14, fontWeight: '700', color: '#1E293B' },
  desig: { fontSize: 11.5, color: '#64748B', marginTop: 2 },
  codePill: { borderRadius: 10, paddingHorizontal: 10, paddingVertical: 6, minWidth: 92, alignItems: 'center' },
  codeText: { fontSize: 12.5, fontWeight: '800' },
  codeSub: { fontSize: 10, color: '#475569', marginTop: 1 },
  section: { fontSize: 12, fontWeight: '800', color: '#64748B', letterSpacing: 0.6, marginBottom: 8, textTransform: 'uppercase' },
  changeCard: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#DDD6FE', padding: 12, marginBottom: 8 },
  actions: { flexDirection: 'row', gap: 8, marginTop: 10, justifyContent: 'flex-end' },
  btn: { borderRadius: 999, paddingHorizontal: 14, paddingVertical: 8, backgroundColor: Colors.primary },
  btnOutline: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#E2E8F0' },
  btnText: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
  footer: { position: 'absolute', left: 0, right: 0, bottom: 0, flexDirection: 'row', flexWrap: 'wrap', gap: 8, padding: 12, backgroundColor: '#fff', borderTopWidth: 1, borderTopColor: '#E2E8F0' },
  fbtn: { flexGrow: 1, flexBasis: '45%', backgroundColor: Colors.primary, borderRadius: 12, paddingVertical: 12, alignItems: 'center' },
  fbtnOutline: { backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.primary },
  fbtnText: { color: '#fff', fontWeight: '800', fontSize: 13.5 },
  centerModal: { flex: 1, backgroundColor: 'rgba(15,23,42,0.45)', alignItems: 'center', justifyContent: 'center', padding: 20 },
  dialog: { backgroundColor: '#fff', borderRadius: 16, padding: 18, width: '100%', maxWidth: 420 },
  dialogTitle: { fontSize: 16, fontWeight: '800', color: '#1E293B', marginBottom: 6 },
  input: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 10, padding: 10, fontSize: 14, color: '#1E293B', marginTop: 10, minHeight: 60 },
});
