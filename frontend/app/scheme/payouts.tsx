/**
 * pt.381 — Scheme Payouts: Monday payout sheets (new enrolments at policy rate minus staged
 * clawbacks), mark-paid per store, and the editable incentive policy.
 * HR / head office: generate + policy. Store managers & directors: see and pay their own stores.
 */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, TextInput, Alert, Platform, Switch } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { api, openAuthedUrl } from '../../services/api';
import { BackButton } from '../../components/BackButton';
import { useAuthStore } from '../../store/authStore';
import { isoToDisplayDate } from '../../utils/dateFormat';
import { DownloadOnly } from '../../components/DownloadOnly';

import { TopBar, HeaderActions } from '../../components/ui/TopBar';
const fmt = (n: number) => Math.round(n || 0).toLocaleString();
const fmt2 = (n: number) => (n || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const notify = (title: string, msg: string) => { if (Platform.OS === 'web') window.alert(`${title}\n\n${msg}`); else Alert.alert(title, msg); };
const confirm = (title: string, msg: string, onYes: () => void) => {
  if (Platform.OS === 'web') { if (window.confirm(`${title}\n\n${msg}`)) onYes(); }
  else Alert.alert(title, msg, [{ text: 'Cancel', style: 'cancel' }, { text: 'Yes', onPress: onYes }]);
};

type Line = { employee_id: string; name: string; branch: string; unlinked: boolean; new: any[]; clawbacks: any[]; bonuses?: any[]; gross: number; bonus?: number; deductions: number; carry_in: number; net: number; payable: number; carry_out: number; paid: boolean; paid_at?: string; paid_by?: string };
type Run = { run_id: string; week_start: string; week_end: string; payout_date: string; status: string; generated_at: string; report_as_of?: string; totals: any; lines?: Line[]; lines_paid?: number };

export default function SchemePayoutsPage() {
  const user = useAuthStore(s => s.user);
  const router = useRouter();
  const [tab, setTab] = useState<'runs' | 'policy' | 'trend'>('runs');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [runs, setRuns] = useState<Run[]>([]);
  const [meta, setMeta] = useState<any>({});
  const [open, setOpen] = useState<Run | null>(null);
  const [openLines, setOpenLines] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState(false);
  const [policy, setPolicy] = useState<any>(null);
  const [pEdit, setPEdit] = useState<any>({});
  const [nudgePreview, setNudgePreview] = useState<any>(null);
  const [sheetPreview, setSheetPreview] = useState<any>(null);
  const [overdueNudgePreview, setOverdueNudgePreview] = useState<any>(null);
  const [trend, setTrend] = useState<any>(null);

  const load = useCallback(async () => {
    try {
      const [r, p] = await Promise.all([api.get('/scheme-payouts/runs'), api.get('/scheme-policy')]);
      setRuns(r.data?.runs || []);
      setMeta(r.data || {});
      setPolicy(p.data); setPEdit(p.data || {});
    } catch (e: any) {
      notify('Could not load', e?.response?.data?.detail || 'Scheme payouts are not available for your role.');
    } finally { setLoading(false); setRefreshing(false); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const openRun = async (run: Run) => {
    try { const r = await api.get(`/scheme-payouts/runs/${run.run_id}`); setOpen(r.data); setOpenLines({}); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not open the sheet'); }
  };

  const generate = () => confirm('Generate payout sheet', `Build the sheet for ${isoToDisplayDate(meta.suggested_week_start)} → ${isoToDisplayDate(meta.suggested_week_end)} from the latest uploaded report? An unpaid sheet for that week will be replaced.`, async () => {
    setBusy(true);
    try { const r = await api.post('/scheme-payouts/generate'); await load(); setOpen(r.data); notify('Sheet ready', `AED ${fmt2(r.data?.totals?.payable)} payable to ${r.data?.totals?.sellers} seller(s) · ${r.data?.totals?.new_schemes} new schemes · ${r.data?.totals?.clawbacks} deduction(s)`); }
    catch (e: any) { notify('Could not generate', e?.response?.data?.detail || 'Failed'); }
    finally { setBusy(false); }
  });

  const pay = (branch?: string) => {
    if (!open) return;
    const scope = branch ? `store ${branch}` : 'every store in your scope';
    const amt = (open.lines || []).filter(l => !l.paid && (!branch || l.branch === branch)).reduce((s, l) => s + l.payable, 0);
    confirm('Mark paid', `Mark ${scope} as paid — AED ${fmt2(amt)}? Sellers get a WhatsApp + in-app note.`, async () => {
      setBusy(true);
      try { const r = await api.post(`/scheme-payouts/runs/${open.run_id}/pay`, branch ? { branch } : {}); notify('Paid', `${r.data.paid_lines} seller line(s) · AED ${fmt2(r.data.amount)} · ${r.data.notified} notified`); await openRun(open); await load(); }
      catch (e: any) { notify('Could not mark paid', e?.response?.data?.detail || 'Failed'); }
      finally { setBusy(false); }
    });
  };

  const savePolicy = async () => {
    setBusy(true);
    try { const r = await api.put('/scheme-policy', pEdit); setPolicy(r.data); setPEdit(r.data); notify('Saved', 'Scheme incentive policy updated. It applies from the next payout sheet.'); }
    catch (e: any) { notify('Could not save', e?.response?.data?.detail || 'Failed'); }
    finally { setBusy(false); }
  };

  const previewNudges = async () => {
    setBusy(true);
    try { const r = await api.post('/scheme-customer-nudges/run?dry_run=true'); setNudgePreview(r.data); }
    catch (e: any) { notify('Could not preview', e?.response?.data?.detail || 'Failed'); }
    finally { setBusy(false); }
  };

  const previewOverdueNudges = async () => {
    setBusy(true);
    try { const r = await api.post('/scheme-overdue-nudges/run?dry_run=true', {}, { timeout: 120000 }); setOverdueNudgePreview(r.data); }
    catch (e: any) { notify('Could not preview', e?.response?.data?.detail || 'Failed'); }
    finally { setBusy(false); }
  };

  const loadTrend = async () => {
    try { const r = await api.get('/scheme-trend?weeks=12', { timeout: 120000 }); setTrend(r.data); }
    catch (e: any) { notify('Could not load the trend', e?.response?.data?.detail || 'Failed'); }
  };

  const overdueSheet = async (dryRun: boolean) => {
    setBusy(true);
    try {
      const r = await api.post(`/scheme-overdue-sheet/send?dry_run=${dryRun}`, {}, { timeout: 120000 });
      setSheetPreview(r.data);
      if (!dryRun) { notify('Sent', `${(r.data.stores || []).filter((s: any) => s.status === 'sent').length} store list(s) e-mailed · ${(r.data.stores || []).filter((s: any) => String(s.status).startsWith('no recipients')).length} without an address`); load(); }
    } catch (e: any) { notify('Could not build the list', e?.response?.data?.detail || 'Failed'); }
    finally { setBusy(false); }
  };

  const canGenerate = !!meta.can_generate;
  const canPay = !!meta.can_pay;
  const byBranch = (lines: Line[]) => {
    const m: Record<string, Line[]> = {};
    lines.forEach(l => { (m[l.branch || '—'] = m[l.branch || '—'] || []).push(l); });
    return Object.entries(m).sort((a, b) => a[0].localeCompare(b[0]));
  };

  return (
    <SafeAreaView style={styles.container} testID="scheme-payouts-page">
      <TopBar compact title="Scheme Payouts" right={<HeaderActions><TouchableOpacity onPress={() => router.push('/scheme/customers' as any)} style={styles.hdrBtn} testID="sp-customers-link">
          <Ionicons name="people-outline" size={16} color={Colors.primary} /><Text style={styles.hdrBtnText}>Customers</Text>
        </TouchableOpacity></HeaderActions>} />
      <View style={styles.tabs}>
        {(['runs', 'policy', 'trend'] as const).map(t => (
          <TouchableOpacity key={t} onPress={() => { setTab(t); if (t === 'trend' && !trend) loadTrend(); }} style={[styles.tab, tab === t && styles.tabActive]} testID={`sp-tab-${t}`}>
            <Text style={[styles.tabText, tab === t && styles.tabTextActive]}>{t === 'runs' ? 'Monday sheets' : t === 'policy' ? 'Policy' : 'Overdue trend'}</Text>
          </TouchableOpacity>
        ))}
      </View>
      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ padding: 12, paddingBottom: 80 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
        {loading ? <ActivityIndicator size="large" color={Colors.primary} style={{ marginTop: 40 }} /> : tab === 'runs' ? (
          <>
            {policy && (
              <View style={styles.policyStrip} testID="sp-policy-strip">
                <Ionicons name="shield-checkmark-outline" size={14} color="#9D174D" />
                <Text style={styles.policyStripText}>
                  {policy.rate_pct}% of the first instalment (min AED {fmt(policy.min_installment)}) · 100% back if &lt; {policy.full_clawback_below_installments} paid · {policy.half_clawback_pct}% back if &lt; {policy.half_clawback_below_installments} paid · locked at {policy.half_clawback_below_installments} · lapse after {policy.lapse_months} unpaid months · system pays from {isoToDisplayDate(policy.incentive_start_date)}
                </Text>
              </View>
            )}
            {canGenerate && (
              <TouchableOpacity onPress={generate} disabled={busy} style={[styles.primaryBtn, busy && { opacity: 0.6 }]} testID="sp-generate-btn">
                <Ionicons name="document-text-outline" size={16} color="#FFF" />
                <Text style={styles.primaryBtnText}>Generate sheet for {isoToDisplayDate(meta.suggested_week_start)} → {isoToDisplayDate(meta.suggested_week_end)}</Text>
              </TouchableOpacity>
            )}
            {!runs.length && <Text style={styles.empty}>No payout sheets yet. The first one is generated automatically on Monday morning{canGenerate ? ', or tap Generate above' : ''}.</Text>}
            {runs.map(r => {
              const isOpen = open?.run_id === r.run_id;
              const tone = r.status === 'paid' ? '#16A34A' : r.status === 'partial' ? '#D97706' : '#2563EB';
              return (
                <View key={r.run_id} style={styles.card} testID={`sp-run-${r.week_start}`}>
                  <TouchableOpacity onPress={() => isOpen ? setOpen(null) : openRun(r)} style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }} testID={`sp-run-toggle-${r.week_start}`}>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.runTitle}>Week {isoToDisplayDate(r.week_start)} → {isoToDisplayDate(r.week_end)}</Text>
                      <Text style={styles.runMeta}>Pay Monday {isoToDisplayDate(r.payout_date)} · {r.totals?.sellers} sellers · {r.totals?.new_schemes} new · {r.totals?.clawbacks} deductions{r.report_as_of ? ` · report ${isoToDisplayDate(r.report_as_of)}` : ''}</Text>
                    </View>
                    <View style={{ alignItems: 'flex-end' }}>
                      <Text style={[styles.runAmt, { color: tone }]}>AED {fmt2(r.totals?.payable)}</Text>
                      <View style={[styles.chip, { backgroundColor: tone + '22' }]}><Text style={[styles.chipText, { color: tone }]}>{r.status === 'ready' ? 'READY TO PAY' : r.status.toUpperCase()}</Text></View>
                    </View>
                    <Ionicons name={isOpen ? 'chevron-up' : 'chevron-down'} size={16} color="#6B7280" />
                  </TouchableOpacity>
                  {isOpen && open?.lines && (
                    <View style={{ marginTop: 10 }}>
                      <DownloadOnly><TouchableOpacity onPress={() => openAuthedUrl(`${api.defaults.baseURL}/scheme-payouts/runs/${open.run_id}/pdf`)} style={styles.pdfBtn} testID="sp-pdf-all">
                        <Ionicons name="print-outline" size={15} color="#9D174D" /><Text style={styles.pdfBtnText}>Print payout sheet (all stores, one page per store)</Text>
                      </TouchableOpacity></DownloadOnly>
                      {canPay && open.lines.some(l => !l.paid) && (
                        <TouchableOpacity onPress={() => pay()} disabled={busy} style={[styles.payAllBtn, busy && { opacity: 0.6 }]} testID="sp-pay-all-btn">
                          <Ionicons name="checkmark-done-outline" size={15} color="#FFF" /><Text style={styles.primaryBtnText}>Mark everything in my scope paid · AED {fmt2(open.lines.filter(l => !l.paid).reduce((s, l) => s + l.payable, 0))}</Text>
                        </TouchableOpacity>
                      )}
                      {byBranch(open.lines).map(([br, lines]) => (
                        <View key={br} style={styles.branchBlock} testID={`sp-branch-${br}`}>
                          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                            <Text style={styles.branchTitle}>{br}</Text>
                            <Text style={styles.branchSum}>AED {fmt2(lines.reduce((s, l) => s + l.payable, 0))} · {lines.length} seller{lines.length !== 1 ? 's' : ''}{lines.every(l => l.paid) ? ' · PAID' : ''}</Text>
                            <DownloadOnly><TouchableOpacity onPress={() => openAuthedUrl(`${api.defaults.baseURL}/scheme-payouts/runs/${open.run_id}/pdf?branch=${encodeURIComponent(br)}`)} style={styles.pdfIcon} testID={`sp-pdf-${br}`}>
                              <Ionicons name="print-outline" size={15} color="#9D174D" />
                            </TouchableOpacity></DownloadOnly>
                            {canPay && lines.some(l => !l.paid) && (
                              <TouchableOpacity onPress={() => pay(br)} disabled={busy} style={styles.payBranchBtn} testID={`sp-pay-branch-${br}`}>
                                <Text style={styles.payBranchText}>Mark {br} paid</Text>
                              </TouchableOpacity>
                            )}
                          </View>
                          {lines.map(l => {
                            const key = l.employee_id || l.name;
                            const exp = !!openLines[key];
                            return (
                              <View key={key} style={[styles.line, l.paid && styles.linePaid]} testID={`sp-line-${key}`}>
                                <TouchableOpacity onPress={() => setOpenLines(p => ({ ...p, [key]: !exp }))} style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                                  <View style={{ flex: 1 }}>
                                    <Text style={styles.lineName}>{l.name}{l.unlinked ? '  ⚠ not linked' : ''}</Text>
                                    <Text style={styles.lineMeta}>
                                      {l.new.length} new · AED {fmt2(l.gross)}{l.bonus ? `  +AED ${fmt2(l.bonus)} streak bonus (${(l.bonuses || []).length})` : ''}{l.deductions ? `  −AED ${fmt2(l.deductions)} (${l.clawbacks.length})` : ''}{l.carry_in ? `  carried ${fmt2(l.carry_in)}` : ''}{l.carry_out ? `  → next week ${fmt2(l.carry_out)}` : ''}
                                    </Text>
                                  </View>
                                  <Text style={[styles.lineAmt, l.payable <= 0 && { color: '#9CA3AF' }]}>AED {fmt2(l.payable)}</Text>
                                  {l.paid ? <Ionicons name="checkmark-circle" size={16} color="#16A34A" /> : <Ionicons name={exp ? 'chevron-up' : 'chevron-down'} size={14} color="#9CA3AF" />}
                                </TouchableOpacity>
                                {exp && (
                                  <View style={{ marginTop: 6, gap: 3 }}>
                                    {l.new.map(n => <Text key={n.invoice_number} style={styles.detail}>+ {n.customer} · {n.scheme_type} · inst AED {fmt(n.inst_amount)} → AED {fmt2(n.amount)}{n.late ? ' · late' : ''} · joined {isoToDisplayDate(n.joined)}</Text>)}
                                    {(l.bonuses || []).map((b: any) => <Text key={'b' + b.invoice_number} style={[styles.detail, { color: '#047857' }]}>★ {b.customer} · {b.scheme_type} · reached {b.paid_n} on-time payments → +AED {fmt2(b.amount)}</Text>)}
                                    {l.clawbacks.map(c => <Text key={c.invoice_number + c.pct} style={[styles.detail, { color: '#B91C1C' }]}>− {c.customer} · {c.pct}% (AED {fmt2(c.amount)}) · {c.reason}</Text>)}
                                    {l.paid && <Text style={styles.detail}>Paid {l.paid_at ? isoToDisplayDate(l.paid_at.slice(0, 10)) : ''} by {l.paid_by}</Text>}
                                  </View>
                                )}
                              </View>
                            );
                          })}
                        </View>
                      ))}
                    </View>
                  )}
                </View>
              );
            })}
          </>
        ) : tab === 'trend' ? (
          <View testID="sp-trend">
            {!trend ? <ActivityIndicator size="large" color={Colors.primary} style={{ marginTop: 40 }} /> : (
              <>
                <View style={styles.policyStrip} testID="sp-trend-totals">
                  <Ionicons name="trending-down-outline" size={14} color="#9D174D" />
                  <Text style={styles.policyStripText}>
                    Now: {trend.totals.overdue} customers overdue · AED {fmt(trend.totals.overdue_amount)} outstanding · recovered since the previous snapshot: {trend.totals.recovered} customers · AED {fmt(trend.totals.recovered_amount)}. A point is taken with every report upload and every Monday.
                  </Text>
                </View>
                {(trend.series || []).map((s: any) => {
                  const pts = s.points || [];
                  const max = Math.max(1, ...pts.map((p: any) => p.overdue));
                  const last = pts[pts.length - 1] || {};
                  const first = pts[0] || {};
                  const delta = (last.overdue || 0) - (first.overdue || 0);
                  return (
                    <View key={s.branch} style={styles.card} testID={`sp-trend-${s.branch}`}>
                      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                        <Text style={styles.branchTitle}>{s.branch}</Text>
                        <Text style={styles.branchSum}>{last.overdue} overdue ({last.lapsed} stopped 3+ mo) · AED {fmt(last.overdue_amount)}</Text>
                        {pts.length > 1 && <Text style={[styles.branchSum, { color: delta > 0 ? '#B91C1C' : '#047857', fontWeight: '800' }]}>{delta > 0 ? `▲ ${delta}` : delta < 0 ? `▼ ${-delta}` : '—'} vs {isoToDisplayDate(first.as_of)}</Text>}
                      </View>
                      <View style={styles.chart}>
                        {pts.map((p: any) => (
                          <View key={p.as_of} style={styles.barCol}>
                            <Text style={styles.barVal}>{p.overdue}</Text>
                            <View style={{ height: 70, justifyContent: 'flex-end', width: '100%' }}>
                              <View style={[styles.bar, { height: Math.max(3, Math.round((p.overdue / max) * 70)) }]}>
                                <View style={[styles.barLapsed, { height: `${max && p.overdue ? Math.round((p.lapsed / p.overdue) * 100) : 0}%` }]} />
                              </View>
                            </View>
                            <Text style={styles.barLbl}>{isoToDisplayDate(p.as_of).slice(0, 5)}</Text>
                            {p.recovered ? <Text style={styles.barRec}>+{p.recovered}</Text> : <Text style={styles.barRec}> </Text>}
                          </View>
                        ))}
                      </View>
                      <Text style={styles.detail}>Bars = customers overdue (dark part = stopped 3+ months) · green +N = customers who paid again since the previous point · recovered AED {fmt(last.recovered_amount)} at the latest point · {last.due_soon} due this week · {last.active} paying.</Text>
                    </View>
                  );
                })}
                <TouchableOpacity onPress={async () => { setBusy(true); try { await api.post('/scheme-trend/snapshot', {}, { timeout: 120000 }); await loadTrend(); } catch (e: any) { notify('Could not snapshot', e?.response?.data?.detail || 'Failed'); } finally { setBusy(false); } }} disabled={busy} style={styles.secondaryBtn} testID="sp-trend-snapshot">
                  <Text style={styles.secondaryBtnText}>Take a snapshot now</Text>
                </TouchableOpacity>
              </>
            )}
          </View>
        ) : (
          <View style={styles.card} testID="sp-policy-card">
            <Text style={styles.cardTitle}>Scheme incentive policy</Text>
            {[
              ['rate_pct', 'Incentive rate (% of first instalment)'], ['min_installment', 'Minimum instalment to qualify (AED)'],
              ['full_clawback_below_installments', '100% deduction if fewer than N instalments paid'], ['half_clawback_below_installments', 'Partial deduction if fewer than N paid (locked at N)'],
              ['half_clawback_pct', 'Partial deduction %'], ['lapse_months', 'Treat as stopped after N unpaid months'],
              ['incentive_start_date', 'System pays schemes joined from (YYYY-MM-DD)'], ['customer_nudge_days_before', 'Customer reminder: days before due date'],
              ['streak_bonus_aed', 'Streak bonus (AED) per customer reaching the locked payment count on time — 0 = off'],
            ].map(([k, label]) => (
              <View key={k} style={styles.field}>
                <Text style={styles.fieldLabel}>{label}</Text>
                <TextInput style={styles.input} value={String(pEdit?.[k] ?? '')} onChangeText={v => setPEdit((p: any) => ({ ...p, [k]: v }))} editable={canGenerate} keyboardType={k === 'incentive_start_date' ? 'default' : 'numeric'} testID={`sp-policy-${k}`} />
              </View>
            ))}
            {[['auto_generate', 'Generate the sheet automatically every Monday 08:00'], ['notify_sellers_on_pay', 'WhatsApp sellers when marked paid'], ['historic_clawbacks', 'Also deduct for schemes that had already stopped / closed before the system started'], ['customer_nudge_enabled', 'Send customers a WhatsApp reminder before each instalment'], ['overdue_sheet_enabled', 'E-mail each store its overdue follow-up list every Monday 08:15 (manager + director + addresses below)'], ['overdue_nudge_enabled', 'WhatsApp customers who are 1–2 months overdue (amount due + store contact, daily 10:00, oldest first)']].map(([k, label]) => (
              <View key={k} style={[styles.field, { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }]}>
                <Text style={[styles.fieldLabel, { flex: 1 }]}>{label}</Text>
                <Switch value={!!pEdit?.[k]} onValueChange={v => setPEdit((p: any) => ({ ...p, [k]: v }))} disabled={!canGenerate} testID={`sp-policy-${k}`} />
              </View>
            ))}
            <View style={styles.field}>
              <Text style={styles.fieldLabel}>Customer reminder text ({'{customer} {scheme} {amount} {due} {branch} {seller}'})</Text>
              <TextInput style={[styles.input, { minHeight: 70 }]} multiline value={String(pEdit?.customer_nudge_template ?? '')} onChangeText={v => setPEdit((p: any) => ({ ...p, customer_nudge_template: v }))} editable={canGenerate} testID="sp-policy-template" />
            </View>
            <View style={[styles.subCard, { backgroundColor: '#ECFDF5', borderColor: '#A7F3D0' }]} testID="sp-overdue-nudge-card">
              <Text style={[styles.subTitle, { color: '#065F46' }]}>Overdue customer WhatsApp (1–2 months)</Text>
              <Text style={styles.hint}>Polite nudge with the amount due and the store contact. Customers already reminded by a call / WhatsApp from the Follow-up desk in the last cycle are skipped.</Text>
              {[['overdue_nudge_from_days', 'Start after N days overdue'], ['overdue_nudge_max_months', 'Up to N months missed (stopped customers beyond this are not messaged)'], ['overdue_nudge_every_days', 'Repeat every N days'], ['overdue_nudge_daily_cap', 'Max messages per day (oldest first)']].map(([k, label]) => (
                <View key={k} style={styles.field}>
                  <Text style={styles.fieldLabel}>{label}</Text>
                  <TextInput style={styles.input} value={String(pEdit?.[k] ?? '')} onChangeText={v => setPEdit((p: any) => ({ ...p, [k]: v }))} editable={canGenerate} keyboardType="numeric" testID={`sp-policy-${k}`} />
                </View>
              ))}
              <View style={styles.field}>
                <Text style={styles.fieldLabel}>Message ({'{customer} {scheme} {amount} {due} {months} {amount_due} {branch} {seller} {store_phone}'})</Text>
                <TextInput style={[styles.input, { minHeight: 80 }]} multiline value={String(pEdit?.overdue_nudge_template ?? '')} onChangeText={v => setPEdit((p: any) => ({ ...p, overdue_nudge_template: v }))} editable={canGenerate} testID="sp-policy-overdue_nudge_template" />
              </View>
              <Text style={styles.fieldLabel}>Store contact numbers ({'{store_phone}'})</Text>
              {(policy?.known_branches || []).map((b: string) => (
                <View key={b} style={styles.field}>
                  <Text style={styles.fieldLabel}>{b}</Text>
                  <TextInput style={styles.input} placeholder="+971 4 000 0000" placeholderTextColor="#9CA3AF" value={String(pEdit?.store_contacts?.[b] ?? '')} keyboardType="phone-pad"
                    onChangeText={v => setPEdit((p: any) => ({ ...p, store_contacts: { ...(p?.store_contacts || {}), [b]: v } }))} editable={canGenerate} testID={`sp-store-phone-${b}`} />
                </View>
              ))}
              <TouchableOpacity onPress={previewOverdueNudges} disabled={busy} style={styles.secondaryBtn} testID="sp-overdue-nudge-preview"><Text style={styles.secondaryBtnText}>Preview who would be messaged today</Text></TouchableOpacity>
              {overdueNudgePreview && (
                <View style={styles.previewBox} testID="sp-overdue-nudge-preview-box">
                  <Text style={styles.fieldLabel}>{overdueNudgePreview.candidates} customer(s) 1–2 months overdue · {overdueNudgePreview.sent} would be messaged{overdueNudgePreview.left_for_next_days ? ` today (${overdueNudgePreview.left_for_next_days} on the following days)` : ''} · {overdueNudgePreview.skipped} skipped (recently reminded / no mobile) · AED {fmt(overdueNudgePreview.amount_due)} due</Text>
                  {overdueNudgePreview.sample_text ? <Text style={[styles.detail, { fontStyle: 'italic' }]}>"{overdueNudgePreview.sample_text}"</Text> : null}
                  {(overdueNudgePreview.rows || []).slice(0, 8).map((r: any) => <Text key={r.invoice_number} style={styles.detail}>{r.customer} · {r.branch} · {r.months_missed} mo · AED {fmt(r.amount_due)} · {r.mobile}</Text>)}
                </View>
              )}
            </View>
            <View style={styles.subCard} testID="sp-overdue-sheet-card">
              <Text style={styles.subTitle}>Monday overdue follow-up e-mail — extra addresses per store</Text>
              <Text style={styles.hint}>Each store's manager and director (official e-mail) always receive it. Add store mailboxes or accounts here, comma-separated.</Text>
              {(policy?.known_branches || []).map((b: string) => (
                <View key={b} style={styles.field}>
                  <Text style={styles.fieldLabel}>{b}</Text>
                  <TextInput style={styles.input} placeholder="store@nishkajewellery.com, manager@…" placeholderTextColor="#9CA3AF" value={String(pEdit?.overdue_sheet_emails?.[b] ?? '')} autoCapitalize="none" keyboardType="email-address"
                    onChangeText={v => setPEdit((p: any) => ({ ...p, overdue_sheet_emails: { ...(p?.overdue_sheet_emails || {}), [b]: v } }))} editable={canGenerate} testID={`sp-overdue-email-${b}`} />
                </View>
              ))}
              <View style={{ flexDirection: 'row', gap: 8, marginTop: 4 }}>
                <TouchableOpacity onPress={() => overdueSheet(true)} disabled={busy} style={[styles.secondaryBtn, { flex: 1 }]} testID="sp-overdue-preview"><Text style={styles.secondaryBtnText}>Preview Monday list</Text></TouchableOpacity>
                <TouchableOpacity onPress={() => confirm('Send overdue lists now', 'E-mail every store in your scope its overdue scheme customers (with PDF) right now?', () => overdueSheet(false))} disabled={busy} style={[styles.primaryBtn, { flex: 1, marginBottom: 0 }]} testID="sp-overdue-send"><Text style={styles.primaryBtnText}>Send now</Text></TouchableOpacity>
              </View>
              {policy?.overdue_sheet_last_run && <Text style={styles.hint}>Last sent {isoToDisplayDate(String(policy.overdue_sheet_last_run.at).slice(0, 10))} · {policy.overdue_sheet_last_run.stores?.length || 0} store(s) · {policy.overdue_sheet_last_run.customers} customers</Text>}
              {sheetPreview && (
                <View style={styles.previewBox} testID="sp-overdue-preview-box">
                  <Text style={styles.fieldLabel}>{sheetPreview.dry_run ? 'Preview' : 'Sent'} · {sheetPreview.stores?.length || 0} store(s) · {sheetPreview.customers} customers · AED {fmt(sheetPreview.amount_due)} due</Text>
                  {(sheetPreview.stores || []).map((s: any) => (
                    <View key={s.branch} style={{ marginTop: 6 }} testID={`sp-overdue-store-${s.branch}`}>
                      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                        <Text style={[styles.detail, { fontWeight: '800', flex: 1 }]}>{s.branch} · {s.customers} customers · {s.sellers} sellers · AED {fmt(s.amount_due)} · {s.three_months_plus} at 3+ months · {s.status}</Text>
                        <DownloadOnly><TouchableOpacity onPress={() => openAuthedUrl(`${api.defaults.baseURL}/scheme-overdue-sheet/pdf?branch=${encodeURIComponent(s.branch)}`)} style={styles.pdfIcon} testID={`sp-overdue-pdf-${s.branch}`}><Ionicons name="print-outline" size={15} color={Colors.primary} /></TouchableOpacity></DownloadOnly>
                      </View>
                      <Text style={styles.detail}>To: {(s.recipients || []).join(', ') || '— no manager / director e-mail on file — add one above'}</Text>
                      <Text style={styles.detail}>{(s.top_sellers || []).map((t: any) => `${t.seller} ${t.customers} (AED ${fmt(t.amount_due)})`).join(' · ')}</Text>
                    </View>
                  ))}
                </View>
              )}
            </View>
            {canGenerate && (
              <View style={{ flexDirection: 'row', gap: 8, marginTop: 6 }}>
                <TouchableOpacity onPress={savePolicy} disabled={busy} style={[styles.primaryBtn, { flex: 1, marginBottom: 0 }]} testID="sp-policy-save"><Text style={styles.primaryBtnText}>Save policy</Text></TouchableOpacity>
                <TouchableOpacity onPress={previewNudges} disabled={busy} style={[styles.secondaryBtn, { flex: 1 }]} testID="sp-nudge-preview"><Text style={styles.secondaryBtnText}>Preview tomorrow's customer reminders</Text></TouchableOpacity>
              </View>
            )}
            {policy?.updated_at && <Text style={styles.hint}>Last changed {isoToDisplayDate(String(policy.updated_at).slice(0, 10))} by {policy.updated_by}</Text>}
            {nudgePreview && (
              <View style={styles.previewBox} testID="sp-nudge-preview-box">
                <Text style={styles.fieldLabel}>Due {isoToDisplayDate(nudgePreview.due_date)} · {nudgePreview.candidates} customer(s){nudgePreview.skipped ? ` · ${nudgePreview.skipped} already reminded / no mobile` : ''}{policy?.customer_nudge_enabled ? '' : ' · reminders are OFF — nothing is sent until you switch them on'}</Text>
                {(nudgePreview.rows || []).slice(0, 10).map((r: any) => <Text key={r.invoice_number} style={styles.detail}>{r.customer} · AED {fmt(r.amount)} · {r.mobile} · {r.seller}</Text>)}
              </View>
            )}
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 12, paddingVertical: 10, backgroundColor: '#FFF', borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { flex: 1, fontSize: 17, fontWeight: '800', color: Colors.textPrimary, textAlign: 'center' },
  hdrBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 8, paddingVertical: 6, borderRadius: 8, backgroundColor: '#FDF2F8' },
  hdrBtnText: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  tabs: { flexDirection: 'row', backgroundColor: '#FFF', paddingHorizontal: 12, gap: 6, paddingBottom: 8 },
  tab: { paddingHorizontal: 14, paddingVertical: 7, borderRadius: 16, backgroundColor: '#F3F4F6' },
  tabActive: { backgroundColor: Colors.primary },
  tabText: { fontSize: 12, fontWeight: '700', color: Colors.textPrimary },
  tabTextActive: { color: '#FFF' },
  policyStrip: { flexDirection: 'row', alignItems: 'flex-start', gap: 6, padding: 10, borderRadius: 10, backgroundColor: '#FDF2F8', borderWidth: 1, borderColor: '#FBCFE8', marginBottom: 10 },
  policyStripText: { flex: 1, fontSize: 11, color: '#831843', fontWeight: '600', lineHeight: 16 },
  primaryBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: Colors.primary, paddingVertical: 11, borderRadius: 10, marginBottom: 10 },
  primaryBtnText: { color: '#FFF', fontWeight: '800', fontSize: 13 },
  secondaryBtn: { alignItems: 'center', justifyContent: 'center', paddingVertical: 11, borderRadius: 10, borderWidth: 1, borderColor: Colors.primary },
  secondaryBtnText: { color: Colors.primary, fontWeight: '800', fontSize: 12, textAlign: 'center' },
  pdfBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, borderWidth: 1, borderColor: '#FBCFE8', backgroundColor: '#FDF2F8', paddingVertical: 9, borderRadius: 10, marginBottom: 8 },
  pdfBtnText: { color: '#9D174D', fontWeight: '800', fontSize: 12 },
  pdfIcon: { padding: 5, borderRadius: 8, backgroundColor: '#FDF2F8' },
  payAllBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: '#16A34A', paddingVertical: 10, borderRadius: 10, marginBottom: 8 },
  empty: { textAlign: 'center', color: '#6B7280', padding: 24, fontSize: 13 },
  card: { backgroundColor: '#FFF', borderRadius: 12, padding: 12, marginBottom: 10 },
  cardTitle: { fontSize: 11, fontWeight: '700', color: '#6B7280', marginBottom: 8, textTransform: 'uppercase' },
  runTitle: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  runMeta: { fontSize: 11, color: '#6B7280', marginTop: 2 },
  runAmt: { fontSize: 15, fontWeight: '800' },
  chip: { paddingHorizontal: 8, paddingVertical: 2, borderRadius: 8, marginTop: 3 },
  chipText: { fontSize: 9, fontWeight: '800', letterSpacing: 0.5 },
  branchBlock: { marginTop: 10, paddingTop: 8, borderTopWidth: 1, borderTopColor: '#F3F4F6' },
  branchTitle: { fontSize: 12, fontWeight: '800', color: '#0F766E' },
  branchSum: { flex: 1, fontSize: 11, color: '#6B7280' },
  payBranchBtn: { paddingHorizontal: 10, paddingVertical: 5, borderRadius: 8, backgroundColor: '#DCFCE7' },
  payBranchText: { fontSize: 11, fontWeight: '800', color: '#15803D' },
  line: { marginTop: 6, padding: 8, borderRadius: 8, backgroundColor: '#F9FAFB' },
  linePaid: { backgroundColor: '#F0FDF4' },
  lineName: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  lineMeta: { fontSize: 11, color: '#6B7280', marginTop: 1 },
  lineAmt: { fontSize: 13, fontWeight: '800', color: '#15803D' },
  detail: { fontSize: 11, color: '#374151' },
  field: { marginBottom: 10 },
  fieldLabel: { fontSize: 11, fontWeight: '700', color: '#6B7280', marginBottom: 4 },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, fontSize: 13, color: Colors.textPrimary, backgroundColor: '#FFF' },
  hint: { fontSize: 11, color: '#9CA3AF', marginTop: 8, fontStyle: 'italic' },
  previewBox: { marginTop: 10, padding: 10, borderRadius: 8, backgroundColor: '#F9FAFB', gap: 3 },
  subCard: { marginTop: 12, padding: 10, borderRadius: 10, backgroundColor: '#FFF7ED', borderWidth: 1, borderColor: '#FED7AA' },
  subTitle: { fontSize: 13, fontWeight: '800', color: '#9A3412' },
  chart: { flexDirection: 'row', alignItems: 'flex-end', gap: 4, marginTop: 10, paddingVertical: 4 },
  barCol: { flex: 1, alignItems: 'center', minWidth: 28 },
  bar: { width: '100%', backgroundColor: '#F9A8D4', borderRadius: 3, overflow: 'hidden', justifyContent: 'flex-end' },
  barLapsed: { width: '100%', backgroundColor: '#9D174D' },
  barVal: { fontSize: 9, fontWeight: '800', color: '#374151' },
  barLbl: { fontSize: 8, color: '#6B7280', marginTop: 2 },
  barRec: { fontSize: 8, color: '#047857', fontWeight: '800' },
});
