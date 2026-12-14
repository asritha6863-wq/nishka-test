import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity,
  ActivityIndicator, RefreshControl, Platform, Alert, Modal, TextInput,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { Aed } from '../../components/Aed';
import { DirhamSymbol } from '../../components/DirhamSymbol';
import { PdfDownloadButton } from '../../components/PdfDownloadButton';
import { ReconcilePanel } from '../../components/sales/ReconcilePanel';
import { useReconcile, reconcileWarning } from '../../components/sales/useReconcile';
import { confirmDialog, showAlert } from '../../utils/dialog';
import { useConfirmSheet } from '../../components/ConfirmSheet';
import { ClosedMonthLedger } from '../../components/sales/ClosedMonthLedger';
import { DownloadOnly } from '../../components/DownloadOnly';

const MONTHS = [
  'January','February','March','April','May','June',
  'July','August','September','October','November','December',
];

const fmt2 = (n: number) => Number(n || 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

// DD/MM/YYYY HH:mm in UAE time (Asia/Dubai) for the pool audit trail.
const fmtDubai = (iso?: string | null): string => {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '';
  try {
    const parts = new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Dubai', day: '2-digit', month: '2-digit', year: 'numeric',
      hour: '2-digit', minute: '2-digit', hour12: false,
    }).formatToParts(d).reduce((a: any, p) => { a[p.type] = p.value; return a; }, {});
    return `${parts.day}/${parts.month}/${parts.year} ${parts.hour}:${parts.minute}`;
  } catch {
    return d.toLocaleString('en-GB');
  }
};

type AuditRow = {
  employee_id: string | null;
  name: string;
  branch: string;
  total_sales: number;
  total_gp: number;
  achievement_pct: number;
  total_pieces: number;
  total_bills: number;
  pieces_incentive: number;
  direct_now: number;
  direct_before_fix: number;
  topup_owed: number;
  pool_topup_owed: number;
  target_amount?: number;
  target_metric?: string;
  full_pool_share?: number;
};

/**
 * Incentive Audit — surfaces retroactive top-ups owed because the
 * `pcs` field was being read as `pieces` until the 12/05/2026 fix, so
 * `pieces_incentive` silently returned AED 0 for every salesperson
 * since the 08/05 policy launched.
 *
 * Director/Admin only. Sorts by largest top-up owed so HR can prioritise
 * the biggest gaps first.
 */
export default function IncentiveAuditPage() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const rc = useReconcile(year, month, user?.employee_id);
  const sheet = useConfirmSheet();
  const [branch, setBranch] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [data, setData] = useState<{
    year?: number;
    month?: number;
    books_closed?: { through_label: string; message: string; note?: string | null } | null;
    ledger?: boolean;
    ledger_rows?: any[];
    ledger_totals?: any;
    summary: any;
    salespeople: AuditRow[];
    hidden?: { name: string; employee_id?: string | null; branch: string; achievement_pct: number; total_pieces: number; total_sales: number; eligible: boolean; min_eligibility_pct: number; reason: string }[];
    pool_pct: number;
    direct_share_pct: number;
  } | null>(null);

  // Client-side branch view (filter + grouping). 'ALL' shows every branch
  // grouped under headers; pick a branch to focus one store.
  const [branchFilter, setBranchFilter] = useState<string>('ALL');

  // Notification state — companion feature to the audit table. Lets the
  // director / HR ping every underpaid salesperson via Expo Push + the
  // in-app Notification Center so payroll top-ups don't feel silent.
  const [notifStatus, setNotifStatus] = useState<{
    already_notified_count: number;
    last_sent_at: string | null;
    last_sent_by: string | null;
  } | null>(null);
  const [notifyOpen, setNotifyOpen] = useState(false);
  const [notifying, setNotifying] = useState(false);

  // ── Settlement ("Mark as PAID") state ──────────────────────────────────
  // Tracks which salespeople's top-up has already been paid so it stops
  // showing as owed. Backed by /api/incentive-settlements (kind=audit_topup).
  const SETTLE_KIND = 'audit_topup';
  const [settled, setSettled] = useState<Record<string, any>>({});
  const [settledSummary, setSettledSummary] = useState<{ settled_count: number; settled_amount: number }>({ settled_count: 0, settled_amount: 0 });
  const [canSettle, setCanSettle] = useState(false);
  const [showSettled, setShowSettled] = useState(false);
  const [settling, setSettling] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [history, setHistory] = useState<any[]>([]);

  // Pool recipients (who gets a pool share + their % / AED this month), scoped
  // to the viewer's branches. Powers the "Pool recipients" panel and the
  // per-person payout breakdown modal.
  const [poolRecips, setPoolRecips] = useState<any | null>(null);
  const [poolPanelOpen, setPoolPanelOpen] = useState(false);
  const [breakdownRow, setBreakdownRow] = useState<AuditRow | null>(null);

  const settleKey = (employee_id?: string | null, name?: string) =>
    employee_id ? `emp:${String(employee_id).trim()}` : 'name:' + (name || '').trim().toUpperCase().split(/\s+/).join(' ');

  const loadSettled = useCallback(async () => {
    try {
      const r = await api.get('/incentive-settlements/status', {
        params: { kind: SETTLE_KIND, year, month, employee_id: user?.employee_id },
      });
      setSettled(r.data?.settled || {});
      setSettledSummary(r.data?.summary || { settled_count: 0, settled_amount: 0 });
      setCanSettle(!!r.data?.can_settle);
    } catch (e) {
      setSettled({}); setSettledSummary({ settled_count: 0, settled_amount: 0 }); setCanSettle(false);
    }
  }, [year, month, user?.employee_id]);

  const doSettle = useCallback(async (rows: AuditRow[], scope: 'company' | 'branch' | 'employee', branchName?: string) => {
    if (settling || !rows.length) return;
    setSettling(true);
    try {
      const entries = rows.map(p => ({
        settle_key: settleKey(p.employee_id, p.name),
        employee_id: p.employee_id, name: p.name, branch: p.branch, amount: p.topup_owed,
      }));
      const r = await api.post('/incentive-settlements/settle', {
        kind: SETTLE_KIND, year, month, actor_employee_id: user?.employee_id,
        scope, branch: branchName || null, entries,
      });
      await loadSettled();
      showAlert('Marked as paid', `${r.data?.settled_count} person(s) settled · Dh ${fmt2(r.data?.total_amount || 0)}.`);
    } catch (e: any) {
      showAlert('Could not settle', String(e?.response?.data?.detail || e?.message || 'Unknown error'));
    } finally {
      setSettling(false);
    }
  }, [settling, year, month, user?.employee_id, loadSettled]);

  const doUnsettle = useCallback(async (keys: string[]) => {
    if (settling || !keys.length) return;
    setSettling(true);
    try {
      await api.post('/incentive-settlements/unsettle', {
        kind: SETTLE_KIND, year, month, actor_employee_id: user?.employee_id, settle_keys: keys,
      });
      await loadSettled();
    } catch (e: any) {
      showAlert('Could not undo', String(e?.response?.data?.detail || e?.message || 'Unknown error'));
    } finally {
      setSettling(false);
    }
  }, [settling, year, month, user?.employee_id, loadSettled]);

  const confirmSettle = async (rows: AuditRow[], scope: 'company' | 'branch' | 'employee', branchName?: string) => {
    // Only the DIRECT retroactive top-up is settled here (kind=audit_topup);
    // pool-only recipient rows (topup 0) are excluded — their pool share is
    // released via the Payout Sheet, not the audit top-up.
    const payable = rows.filter(r => (r.topup_owed || 0) > 0);
    if (!payable.length || settleLocked) return;
    const total = payable.reduce((a, r) => a + (r.topup_owed || 0), 0);
    const who = scope === 'company' ? 'the WHOLE company' : scope === 'branch' ? branchName : payable[0]?.name;
    // pt.359 — "Reconcile before pay": the 3-way check runs first for month / store payouts (warn-only, result shows inline above)
    const note = scope !== 'employee' ? reconcileWarning(await rc.run()) : null;
    const ok = await sheet.confirm({
      title: 'Mark as PAID?',
      lead: `Confirm you've paid ${payable.length} person(s) in ${who} for ${MONTHS[month - 1]} ${year}:`,
      amount: total,
      tail: 'This clears them from "owed".',
      note,
      confirmLabel: note && !note.ok ? 'Mark PAID anyway' : 'Mark PAID',
    });
    if (ok) doSettle(payable, scope, branchName);
  };

  const openHistory = useCallback(async () => {
    setHistoryOpen(true);
    try {
      const r = await api.get('/incentive-settlements/history', { params: { kind: SETTLE_KIND, year, month } });
      setHistory(r.data?.events || []);
    } catch { setHistory([]); }
  }, [year, month]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params: any = { year, month, min_topup_aed: 0.5, employee_id: user?.employee_id, ledger: true };
      if (branch) params.branch = branch;
      const r = await api.get('/sales-dashboard/incentive-audit', { params });
      setData(r.data);
    } catch (e) {
      console.error('Audit load failed', e);
      setData(null);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [year, month, branch]);

  const loadNotifStatus = useCallback(async () => {
    try {
      const r = await api.get('/sales-dashboard/incentive-audit/notification-status', {
        params: { year, month },
      });
      setNotifStatus(r.data);
    } catch (e) {
      setNotifStatus(null);
    }
  }, [year, month]);

  const loadPoolRecips = useCallback(async () => {
    try {
      const r = await api.get('/incentive-pool/pool-recipients', {
        params: { year, month, employee_id: user?.employee_id },
      });
      setPoolRecips(r.data);
    } catch (e) {
      setPoolRecips(null);
    }
  }, [year, month, user?.employee_id]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { loadNotifStatus(); }, [loadNotifStatus]);
  useEffect(() => { loadSettled(); }, [loadSettled]);
  useEffect(() => { loadPoolRecips(); }, [loadPoolRecips]);

  // employee_id -> { pct, amount, branch, pool_total } for quick lookup in the
  // per-person payout breakdown modal.
  const recipMap = useMemo(() => {
    const m: Record<string, { pct: number; amount: number; branch: string; pool_total: number }> = {};
    for (const st of poolRecips?.stores || []) {
      for (const r of st.recipients || []) {
        m[String(r.employee_id)] = { pct: r.pct || 0, amount: r.amount || 0, branch: st.branch, pool_total: st.pool_total || 0 };
      }
    }
    for (const r of poolRecips?.ho?.recipients || []) {
      const k = String(r.employee_id);
      m[k] = { ...(m[k] || { pct: 0, amount: 0, branch: '', pool_total: 0 }) };
    }
    return m;
  }, [poolRecips]);

  // Pool % editing (HQ only) + full-store payout modal.
  const [editStore, setEditStore] = useState<string | null>(null);
  const [editPcts, setEditPcts] = useState<Record<string, string>>({});
  const [savingPool, setSavingPool] = useState(false);
  const [storePayout, setStorePayout] = useState<string | null>(null);

  // Pool audit trail (HQ only) — full edit history for one store's pool %s.
  const [poolHistBranch, setPoolHistBranch] = useState<string | null>(null);
  const [poolHist, setPoolHist] = useState<any[]>([]);
  const [poolHistLoading, setPoolHistLoading] = useState(false);

  const openPoolHistory = useCallback(async (branch: string) => {
    setPoolHistBranch(branch);
    setPoolHist([]);
    setPoolHistLoading(true);
    try {
      const r = await api.get('/incentive-pool/store-recipients/history', {
        params: { branch, employee_id: user?.employee_id },
      });
      setPoolHist(r.data?.events || []);
    } catch (e: any) {
      setPoolHist([]);
    } finally {
      setPoolHistLoading(false);
    }
  }, [user?.employee_id]);

  const canEditPool = !poolRecips?.scoped && (
    ['superadmin', 'hr'].includes(String(user?.role || '').toLowerCase()) || !!(user as any)?.is_admin
  );

  // pt.647 — Guest Relations staff HR is adding to the pool of the store being edited (saved with the %s, not before)
  const [addedRecips, setAddedRecips] = useState<any[]>([]);
  const poolRows = (st: any) => [...(st.recipients || []), ...(editStore === st.branch ? addedRecips : [])];

  const startEditStore = (st: any) => {
    const pcts: Record<string, string> = {};
    for (const r of st.recipients || []) pcts[String(r.employee_id)] = String(r.pct ?? '');
    setEditPcts(pcts);
    setAddedRecips([]);
    setEditStore(st.branch);
  };

  const addGuestRelations = (st: any, p: any) => {
    const row = { employee_id: p.employee_id, name: p.name, pct: null, amount: 0, added: true };
    if (editStore !== st.branch) {
      startEditStore(st);
      setAddedRecips([row]);
    } else {
      setAddedRecips((a) => (a.some((x) => String(x.employee_id) === String(p.employee_id)) ? a : [...a, row]));
    }
    setEditPcts((prev) => ({ ...prev, [String(p.employee_id)]: '' }));
  };

  const savePoolPcts = async (st: any) => {
    const recipients = poolRows(st).map((r: any) => {
      const raw = editPcts[String(r.employee_id)];
      const num = raw === '' || raw == null ? null : Number(raw);
      return {
        employee_id: String(r.employee_id),
        name: r.name,
        old_pct: r.pct == null ? null : Number(r.pct),
        pct: num == null || isNaN(num) ? null : num,
      };
    });
    setSavingPool(true);
    try {
      const res = await api.put('/incentive-pool/store-recipients', { branch: st.branch, recipients }, {
        params: { employee_id: user?.employee_id },
      });
      setEditStore(null);
      setAddedRecips([]);
      await loadPoolRecips();
      await load();
      const w = res.data?.warning;
      Alert.alert('Saved', w ? w : `${st.branch} pool %s updated.`);
    } catch (e: any) {
      Alert.alert('Could not save', e?.response?.data?.detail || 'Please check the values and try again.');
    } finally {
      setSavingPool(false);
    }
  };

  const editTotal = useMemo(() => {
    return Object.values(editPcts).reduce((s, v) => s + (v === '' || v == null ? 0 : (Number(v) || 0)), 0);
  }, [editPcts]);

  const adjustMonth = (delta: number) => {
    let m = month + delta;
    let y = year;
    if (m < 1) { m = 12; y -= 1; }
    if (m > 12) { m = 1; y += 1; }
    setMonth(m); setYear(y);
  };

  const exportCSV = () => {
    if (!data?.salespeople?.length) return;
    const header = [
      'Employee ID','Name','Branch','Target (AED)','Sales (AED)','GP (AED)','Achievement %',
      'Pieces','Bills','Pieces Incentive (AED)',
      'Direct (corrected)','Direct (buggy)','Direct Top-up Owed (AED)',
      'Pool Top-up (AED)','FULL Monthly Pool Share (AED)','Grand Total Owed (AED)',
    ];
    // One document for Accounts — include everyone the audit surfaces (sellers
    // with a direct top-up AND pool recipients, incl. those with no direct sales).
    const rows = data.salespeople
      .map(p => {
        const topup = p.topup_owed || 0;
        const poolTopup = p.pool_topup_owed || 0;
        return [
          p.employee_id || '',
          `"${p.name.replace(/"/g, '""')}"`,
          p.branch || '',
          p.target_amount || 0,
          p.total_sales, p.total_gp, p.achievement_pct,
          p.total_pieces, p.total_bills, p.pieces_incentive,
          p.direct_now, p.direct_before_fix, topup,
          poolTopup, p.full_pool_share || 0,
          Number((topup + poolTopup).toFixed(2)),
        ];
      });
    const csv = [header, ...rows].map(r => r.join(',')).join('\n');
    if (Platform.OS === 'web') {
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `incentive-audit-${year}-${String(month).padStart(2,'0')}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    }
  };

  // Subset of salespeople we can actually notify — must have an
  // employee_id and not already have been notified for this period.
  const notifiableCount = (() => {
    if (!data?.salespeople) return 0;
    const alreadyDone = notifStatus?.already_notified_count || 0;
    const withId = data.salespeople.filter(p => p.employee_id && (p.topup_owed || 0) > 0).length;
    return Math.max(0, withId - alreadyDone);
  })();
  const notifiableTopup = (() => {
    if (!data?.salespeople) return 0;
    return data.salespeople
      .filter(p => p.employee_id && (p.topup_owed || 0) > 0)
      .reduce((sum, p) => sum + (p.topup_owed || 0), 0);
  })();

  const runNotify = async () => {
    if (notifying) return;
    setNotifying(true);
    try {
      const params: any = {
        year, month, min_topup_aed: 0.5,
        notified_by: user?.employee_id,
      };
      if (branch) params.branch = branch;
      const r = await api.post('/sales-dashboard/incentive-audit/notify', null, { params });
      const body = r.data || {};
      const msg = [
        `${body.notified_count} salesperson(s) notified in-app`,
        body.push_sent_count > 0 ? `${body.push_sent_count} push delivered` : null,
        body.skipped_already_notified > 0 ? `${body.skipped_already_notified} already notified` : null,
        body.skipped_no_employee_id > 0 ? `${body.skipped_no_employee_id} skipped (no employee_id)` : null,
        `Dh ${fmt2(body.total_topup_aed || 0)} of top-up communicated`,
      ].filter(Boolean).join(' · ');
      showAlert('Notifications sent', msg);
      setNotifyOpen(false);
      await loadNotifStatus();
    } catch (e: any) {
      const detail = e?.response?.data?.detail || e?.message || 'Unknown error';
      showAlert('Notify failed', String(detail));
    } finally {
      setNotifying(false);
    }
  };

  const isSuperAdmin = user?.role === 'superadmin';

  // Branch options derived from the actual loaded data (canonical names),
  // and rows grouped by branch, each branch ranked by total top-up owed.
  const branchOptions = useMemo(() => {
    const set = new Set<string>();
    (data?.salespeople || []).forEach(p => p.branch && set.add(p.branch));
    return ['ALL', ...Array.from(set).sort()];
  }, [data]);

  const groupedAudit = useMemo(() => {
    let rows = (data?.salespeople || []).filter(p => branchFilter === 'ALL' || p.branch === branchFilter);
    if (!showSettled) rows = rows.filter(p => !settled[settleKey(p.employee_id, p.name)]);
    const map: Record<string, AuditRow[]> = {};
    rows.forEach(p => { (map[p.branch] = map[p.branch] || []).push(p); });
    return Object.entries(map)
      .map(([br, rs]) => ({
        branch: br,
        rows: rs,
        topup: rs.reduce((a, r) => a + (r.topup_owed || 0), 0),
        now: rs.reduce((a, r) => a + (r.direct_now || 0), 0),
        count: rs.length,
        unsettled: rs.filter(p => !settled[settleKey(p.employee_id, p.name)] && (p.topup_owed || 0) > 0),
        hidden: (data?.hidden || []).filter(h => h.branch === br),  // pt.450 — sellers with sales but no top-up this month
      }))
      .sort((a, b) => b.topup - a.topup);
  }, [data, branchFilter, showSettled, settled]);

  // All rows currently in scope (respecting branch filter) — for company/branch settle.
  const scopedRows = useMemo(
    () => (data?.salespeople || []).filter(p => branchFilter === 'ALL' || p.branch === branchFilter),
    [data, branchFilter],
  );
  const unsettledScoped = useMemo(
    () => scopedRows.filter(p => !settled[settleKey(p.employee_id, p.name)] && (p.topup_owed || 0) > 0),
    [scopedRows, settled],
  );
  const totalOwed = data?.summary?.total_topup_owed || 0;
  const remainingOwed = Math.max(0, totalOwed - (settledSummary.settled_amount || 0));
  // Guard: between a month change and the reload there is one render where `data` still belongs to the previous month
  const dataStale = !!data && (Number(data.year) !== year || Number(data.month) !== month);
  const settleLocked = settling || loading || dataStale;

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <View style={styles.header}>
        <BackButton onPress={() => router.back()} />
        <View style={{ flex: 1 }}>
          <Text style={styles.title} testID="audit-title">Incentive Audit</Text>
          <Text style={styles.subtitle}>Retroactive top-up identifier (pieces incentive fix) · {MONTHS[month - 1]} {year} only · lists people owed a top-up; same incentive as Performance Review for the same month</Text>
        </View>
        <TouchableOpacity
          style={[
            styles.notifyBtn,
            (!notifiableCount || !data?.salespeople?.length) && { opacity: 0.4 },
          ]}
          onPress={() => setNotifyOpen(true)}
          disabled={!notifiableCount || !data?.salespeople?.length}
          testID="audit-notify-btn"
        >
          <Ionicons name="notifications" size={14} color="#FFF" />
          <Text style={styles.exportBtnText}>
            Notify {notifiableCount > 0 ? notifiableCount : ''}
          </Text>
        </TouchableOpacity>
        <DownloadOnly><TouchableOpacity
          style={[styles.exportBtn, !data?.salespeople?.length && { opacity: 0.4 }]}
          onPress={exportCSV}
          disabled={!data?.salespeople?.length}
          testID="audit-export-csv"
        >
          <Ionicons name="download-outline" size={16} color="#FFF" />
          <Text style={styles.exportBtnText}>CSV</Text>
        </TouchableOpacity></DownloadOnly>
        <PdfDownloadButton
          endpoint="/sales-dashboard/incentive-audit-pdf"
          params={{ year, month, ...(branch ? { branch } : {}), min_topup_aed: 0.5, employee_id: user?.employee_id }}
          label="PDF"
          disabled={!data?.salespeople?.length}
          testID="audit-pdf-btn"
        />
      </View>

      <View style={styles.filterRow}>
        <TouchableOpacity onPress={() => adjustMonth(-1)} style={styles.navBtn} testID="audit-prev-month">
          <Ionicons name="chevron-back" size={18} color={Colors.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.monthLabel}>{MONTHS[month - 1]} {year}</Text>
        <TouchableOpacity onPress={() => adjustMonth(1)} style={styles.navBtn} testID="audit-next-month">
          <Ionicons name="chevron-forward" size={18} color={Colors.textPrimary} />
        </TouchableOpacity>
      </View>

      {branchOptions.length > 2 && (
        <View style={styles.branchChipRow}>
          {branchOptions.map(b => (
            <TouchableOpacity
              key={b}
              onPress={() => setBranchFilter(b)}
              style={[styles.branchChip, branchFilter === b && styles.branchChipActive]}
              testID={`audit-branch-${b === 'ALL' ? 'all' : b}`}
            >
              <Text style={[styles.branchChipText, branchFilter === b && styles.branchChipTextActive]}>
                {b === 'ALL' ? 'All branches' : b}
              </Text>
            </TouchableOpacity>
          ))}
        </View>
      )}

      <ScrollView
        style={{ flex: 1 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}
      >
        <ReconcilePanel year={year} month={month} rc={rc} />
        {!loading && data?.books_closed ? (
          <View style={styles.closedBanner} testID="audit-closed-banner">
            <Ionicons name="lock-closed" size={18} color="#065F46" />
            <View style={{ flex: 1 }}>
              <Text style={styles.closedTitle}>{MONTHS[month - 1]} {year} is closed — paid via payroll</Text>
              <Text style={styles.closedText}>{data.books_closed.message}{data.books_closed.note ? ` ${data.books_closed.note}.` : ''}</Text>
            </View>
          </View>
        ) : null}
        {loading ? (
          <View style={styles.centerStatus}>
            <ActivityIndicator size="large" color={Colors.primary} />
            <Text style={styles.loadingText}>Recomputing incentives…</Text>
          </View>
        ) : !data || !data.salespeople?.length ? (
          data?.ledger ? (
            <ClosedMonthLedger rows={data.ledger_rows || []} totals={data.ledger_totals} monthLabel={`${MONTHS[month - 1]} ${year}`} />
          ) : (
          <View style={styles.centerStatus}>
            <Ionicons name="checkmark-circle" size={48} color="#10B981" />
            <Text style={styles.emptyText}>{data?.books_closed ? `Nothing to be paid for ${MONTHS[month - 1]} ${year}` : `No top-up owed for ${MONTHS[month - 1]} ${year}`}</Text>
            <Text style={styles.emptySubtext}>{data?.books_closed ? `Incentives through ${data.books_closed.through_label} were settled in full with payroll.` : 'All salespeople already credited correctly'}</Text>
            {/* pt.647 — the pool list stays reachable in a month with nothing owed (HR adds Guest Relations staff there) */}
            {(poolRecips?.stores || []).length > 0 || poolRecips?.ho ? (
              <TouchableOpacity onPress={() => setPoolPanelOpen(true)} style={[styles.settleGhostBtn, { marginTop: 14 }]} testID="audit-pool-recipients-btn">
                <Ionicons name="people-outline" size={14} color={Colors.textPrimary} />
                <Text style={styles.settleGhostText}>Pool recipients</Text>
              </TouchableOpacity>
            ) : null}
          </View>
          )
        ) : (
          <>
            <View style={styles.summaryRow}>
              <View style={[styles.summaryCard, { backgroundColor: '#FEF3C7', borderColor: '#FDE68A' }]}>
                <Text style={styles.summaryLabel}>Total top-up owed</Text>
                <Aed amount={data.summary.total_topup_owed} size={22} bold color="#92400E" />
                <Text style={styles.summaryHint}>{data.direct_share_pct}% direct share applied</Text>
              </View>
              <View style={[styles.summaryCard, { backgroundColor: '#DBEAFE', borderColor: '#BFDBFE' }]}>
                <Text style={styles.summaryLabel}>Salespeople affected</Text>
                <Text style={[styles.summaryValue, { color: '#1E40AF' }]}>{data.summary.salespeople_count}</Text>
                <Text style={styles.summaryHint}>need retroactive credit</Text>
              </View>
              <View style={[styles.summaryCard, { backgroundColor: '#D1FAE5', borderColor: '#A7F3D0' }]}>
                <Text style={styles.summaryLabel}>Pieces uncredited</Text>
                <Text style={[styles.summaryValue, { color: '#065F46' }]}>{data.summary.total_pieces_credited}</Text>
                <Text style={styles.summaryHint}>× <DirhamSymbol size={9} />1/pc slab rate</Text>
              </View>
            </View>

            {(data.summary.total_pool_topup_owed || 0) > 0 && (
              <View style={styles.poolNote} testID="audit-pool-note">
                <Ionicons name="pie-chart-outline" size={14} color="#6D28D9" />
                <View style={{ flex: 1 }}>
                  <Text style={styles.poolNoteText}>
                    Pool {(100 - (data.direct_share_pct || 75)).toFixed(0)}%: <Text style={{ fontWeight: '800' }}><DirhamSymbol size={11.5} /> {fmt2(data.summary.total_pool_topup_owed || 0)}</Text> — the retroactive <Text style={{ fontWeight: '700' }}>top-up</Text> portion of this pieces-fix correction, distributed to your configured pool recipients. This is only the back-pay correction — each recipient row below now shows their <Text style={{ fontWeight: '700' }}>FULL monthly pool share</Text> (Pool <DirhamSymbol size={11.5} /> …), with this top-up <Text style={{ fontWeight: '700' }}>already included</Text> (don&apos;t pay it on top). Full shares also live on Admin Pool Distribution → Payout Sheet. Sellers who aren&apos;t recipients show <DirhamSymbol size={11.5} />0.
                  </Text>
                  <Text style={styles.grandTotalText} testID="audit-grand-total">
                    = Grand total this month (Direct top-up + Pool top-up): <Text style={{ fontWeight: '900' }}><DirhamSymbol size={12} /> {fmt2(totalOwed + (data.summary.total_pool_topup_owed || 0))}</Text>
                  </Text>
                </View>
              </View>
            )}

            <View style={styles.bannerCard} testID="audit-banner">
              <Ionicons name="information-circle" size={18} color="#1E3A8A" />
              <Text style={styles.bannerText}>
                The pieces incentive field was reading the wrong Mongo column (`pieces` instead of `pcs`)
                from 08/05 onwards. <Text style={{ fontWeight: '700' }}>&quot;Now&quot; = the corrected incentive each
                person actually earns (75% direct take-home)</Text>; &quot;was&quot; is the old buggy figure and
                &quot;Top-up&quot; is only the one-time back-pay gap. The CSV includes a clear
                &quot;Total Incentive&quot; column. Pass this CSV to HR for payroll top-up.
              </Text>
            </View>

            {/* Settlement bar — mark paid + show/hide settled + history */}
            <View style={styles.settleBar} testID="audit-settle-bar">
              <View style={{ flex: 1 }}>
                <Text style={styles.settleBarTitle}>
                  <Ionicons name="cash-outline" size={13} color="#065F46" /> Settled: <DirhamSymbol size={12} color="#065F46" /> {fmt2(settledSummary.settled_amount)}
                  <Text style={styles.settleBarSub}>  ({settledSummary.settled_count} paid)</Text>
                </Text>
                <Text style={styles.settleBarSub}>Remaining owed: <DirhamSymbol size={10} color="#6B7280" /> {fmt2(remainingOwed)}</Text>
              </View>
              <TouchableOpacity onPress={() => setShowSettled(s => !s)} style={styles.settleGhostBtn} testID="audit-toggle-settled">
                <Ionicons name={showSettled ? 'eye-off-outline' : 'eye-outline'} size={14} color={Colors.textPrimary} />
                <Text style={styles.settleGhostText}>{showSettled ? 'Hide settled' : 'Show settled'}</Text>
              </TouchableOpacity>
              <TouchableOpacity onPress={openHistory} style={styles.settleGhostBtn} testID="audit-history-btn">
                <Ionicons name="time-outline" size={14} color={Colors.textPrimary} />
                <Text style={styles.settleGhostText}>History</Text>
              </TouchableOpacity>
              <TouchableOpacity onPress={() => setPoolPanelOpen(true)} style={styles.settleGhostBtn} testID="audit-pool-recipients-btn">
                <Ionicons name="people-outline" size={14} color={Colors.textPrimary} />
                <Text style={styles.settleGhostText}>Pool recipients</Text>
              </TouchableOpacity>
              {canSettle && (
                <TouchableOpacity
                  onPress={() => confirmSettle(unsettledScoped, 'company')}
                  disabled={settleLocked || !unsettledScoped.length}
                  style={[styles.settlePayBtn, (settleLocked || !unsettledScoped.length) && { opacity: 0.4 }]}
                  testID="audit-settle-all"
                >
                  <Ionicons name="checkmark-done" size={14} color="#FFF" />
                  <Text style={styles.settlePayText}>{branchFilter === 'ALL' ? 'Mark month PAID' : `Mark ${branchFilter} PAID`}</Text>
                </TouchableOpacity>
              )}
            </View>

            {notifStatus && notifStatus.already_notified_count > 0 ? (
              <View style={styles.notifStatusCard} testID="audit-notif-status">
                <Ionicons name="checkmark-done" size={18} color="#065F46" />
                <Text style={styles.notifStatusText}>
                  {notifStatus.already_notified_count} salesperson(s) already notified for
                  {' '}{MONTHS[month - 1]} {year}
                  {notifStatus.last_sent_by ? ` (by ${notifStatus.last_sent_by})` : ''}.
                  Re-running Notify will skip them.
                </Text>
              </View>
            ) : null}

            <View style={styles.tableHeader}>
              <Text style={[styles.th, { flex: 1.6 }]}>Salesperson</Text>
              <Text style={[styles.th, { width: 50, textAlign: 'right' }]}>Pcs</Text>
              <Text style={[styles.th, { flex: 1, textAlign: 'right' }]}>Incentive</Text>
              <Text style={[styles.th, { flex: 1, textAlign: 'right', color: '#B91C1C' }]}>Top-up</Text>
            </View>

            {groupedAudit.map((g) => (
              <View key={g.branch}>
                <View style={styles.branchGroupHeader} testID={`audit-branch-section-${g.branch}`}>
                  <Text style={styles.branchGroupTitle}>{g.branch} · {g.count} staff</Text>
                  <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                    {canSettle && g.unsettled.length > 0 && (
                      <TouchableOpacity onPress={() => confirmSettle(g.unsettled, 'branch', g.branch)} disabled={settleLocked} style={styles.branchPayBtn} testID={`audit-settle-branch-${g.branch}`}>
                        <Ionicons name="checkmark" size={12} color="#065F46" />
                        <Text style={styles.branchPayText}>Mark PAID</Text>
                      </TouchableOpacity>
                    )}
                    <View style={{ flexDirection: 'row', alignItems: 'center' }}>
                      <Text style={styles.branchGroupSub}>Top-up </Text>
                      <Aed amount={g.topup} size={12} color="#B91C1C" bold />
                    </View>
                  </View>
                </View>
                {g.rows.map((p, idx) => {
                  const sk = settleKey(p.employee_id, p.name);
                  const st = settled[sk];
                  return (
                  <View key={`${p.name}-${idx}`} style={[styles.row, st && styles.rowSettled]} testID={`audit-row-${idx}`}>
                    <TouchableOpacity style={{ flex: 1.6 }} activeOpacity={0.6} onPress={() => setBreakdownRow(p)} testID={`audit-breakdown-open-${idx}`}>
                      <Text style={styles.rowName} numberOfLines={1}>{p.name} <Ionicons name="chevron-forward-circle-outline" size={11} color={Colors.primary} /></Text>
                      <Text style={styles.rowMeta}>
                        {p.employee_id || '—'} · {p.branch} · {p.achievement_pct}%
                      </Text>
                    </TouchableOpacity>
                    <Text style={[styles.cell, { width: 50, textAlign: 'right' }]}>{p.total_pieces}</Text>
                    <View style={{ flex: 1, alignItems: 'flex-end' }}>
                      <Aed amount={p.direct_now} size={11} color={Colors.textPrimary} bold />
                      <View style={{ flexDirection: 'row', alignItems: 'center' }}>
                        <Text style={styles.beforeLbl}>was </Text>
                        <Aed amount={p.direct_before_fix} size={9} color={Colors.textSecondary} />
                      </View>
                    </View>
                    <View style={{ flex: 1.15, alignItems: 'flex-end' }}>
                      {st ? (
                        <TouchableOpacity
                          onPress={canSettle ? async () => { const ok = await confirmDialog('Undo settlement?', `Mark ${p.name} as NOT paid again?`, 'Undo'); if (ok) doUnsettle([sk]); } : undefined}
                          disabled={!canSettle}
                          style={styles.paidBadge}
                          testID={`audit-paid-badge-${idx}`}
                        >
                          <Ionicons name="checkmark-circle" size={12} color="#065F46" />
                          <Text style={styles.paidBadgeText}>PAID{st.settled_at ? ` ${new Date(st.settled_at).toLocaleDateString('en-GB')}` : ''}</Text>
                        </TouchableOpacity>
                      ) : (
                        <>
                          {p.topup_owed > 0 ? (
                            <Aed amount={p.topup_owed} size={13} color="#B91C1C" bold />
                          ) : null}
                          {(p.full_pool_share || 0) > 0 ? (
                            <>
                              <Text style={styles.poolShareVal} testID={`audit-pool-share-${idx}`}>Pool <DirhamSymbol size={12.5} /> {(p.full_pool_share || 0).toFixed(2)}</Text>
                              {(p.pool_topup_owed || 0) > 0 ? (
                                <Text style={styles.poolInclNote}>incl. <DirhamSymbol size={8.5} /> {Math.round(p.pool_topup_owed)} pieces-fix · already in pool</Text>
                              ) : null}
                            </>
                          ) : ((p.pool_topup_owed || 0) > 0 ? (
                            <Text style={styles.poolHint}>+ pool top-up <DirhamSymbol size={9.5} /> {Math.round(p.pool_topup_owed)}</Text>
                          ) : null)}
                          {p.topup_owed > 0 ? (
                            canSettle ? (
                              <TouchableOpacity onPress={() => confirmSettle([p], 'employee')} disabled={settleLocked} style={styles.rowPayBtn} testID={`audit-settle-row-${idx}`}>
                                <Text style={styles.rowPayText}>Mark paid</Text>
                              </TouchableOpacity>
                            ) : (
                              <Text style={styles.beforeLbl}>+{p.total_pieces} pcs uncredited</Text>
                            )
                          ) : (
                            <Text style={styles.poolRecipientLbl}>pool recipient</Text>
                          )}
                        </>
                      )}
                    </View>
                  </View>
                  );
                })}
                {g.hidden.length > 0 && (
                  <View style={styles.hiddenBox} testID={`audit-hidden-${g.branch}`}>
                    <Text style={styles.hiddenTitle}>Not listed — had sales in {MONTHS[month - 1]} but no top-up is owed:</Text>
                    {g.hidden.map((h) => (
                      <Text key={h.name} style={styles.hiddenLine} testID={`audit-hidden-row-${(h.employee_id || h.name).toString().replace(/\s+/g, '-')}`}>
                        <Text style={{ fontWeight: '800', color: Colors.textPrimary }}>{h.name}</Text>{h.employee_id ? ` (${h.employee_id})` : ''} · {h.reason}
                      </Text>
                    ))}
                  </View>
                )}
              </View>
            ))}

            <View style={styles.footerSpacer} />
          </>
        )}
      </ScrollView>

      {/* Notify confirmation modal */}
      <Modal
        visible={notifyOpen}
        transparent
        animationType="fade"
        onRequestClose={() => { if (!notifying) setNotifyOpen(false); }}
      >
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard} testID="audit-notify-modal">
            <View style={styles.modalHeader}>
              <Ionicons name="notifications" size={20} color="#92400E" />
              <Text style={styles.modalTitle}>Notify underpaid salespeople?</Text>
            </View>
            <Text style={styles.modalBody}>
              About to push an in-app + Expo push notification to{' '}
              <Text style={{ fontWeight: '800', color: '#1E40AF' }}>{notifiableCount}</Text>
              {' '}salesperson(s) with a total of{' '}
              <Text style={{ fontWeight: '800', color: '#92400E' }}>
                <DirhamSymbol size={13} color="#92400E" /> {fmt2(notifiableTopup)}
              </Text>{' '}top-up owed for {MONTHS[month - 1]} {year}.
              {'\n\n'}
              Each person receives a private notification with their own
              amount and a hint that payroll will top it up. People
              already notified for this period will be skipped automatically.
            </Text>
            <View style={styles.modalActions}>
              <TouchableOpacity
                style={[styles.modalBtn, styles.modalBtnGhost]}
                onPress={() => !notifying && setNotifyOpen(false)}
                disabled={notifying}
                testID="audit-notify-cancel"
              >
                <Text style={styles.modalBtnGhostText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.modalBtn, styles.modalBtnPrimary, notifying && { opacity: 0.6 }]}
                onPress={runNotify}
                disabled={notifying}
                testID="audit-notify-confirm"
              >
                {notifying ? (
                  <ActivityIndicator size="small" color="#FFF" />
                ) : (
                  <Text style={styles.modalBtnPrimaryText}>Send notifications</Text>
                )}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      {/* Settlements history modal */}
      <Modal visible={historyOpen} transparent animationType="fade" onRequestClose={() => setHistoryOpen(false)}>
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard} testID="audit-history-modal">
            <View style={styles.modalHeader}>
              <Ionicons name="time" size={20} color="#065F46" />
              <Text style={styles.modalTitle}>Settlements history — {MONTHS[month - 1]} {year}</Text>
            </View>
            <ScrollView style={{ maxHeight: 320 }}>
              {history.length === 0 ? (
                <Text style={styles.modalBody}>No settlements recorded yet for this month.</Text>
              ) : history.map((ev, i) => (
                <View key={i} style={styles.histRow} testID={`audit-history-row-${i}`}>
                  <Ionicons
                    name={ev.action === 'settle' ? 'checkmark-circle' : 'arrow-undo-circle'}
                    size={16}
                    color={ev.action === 'settle' ? '#059669' : '#B45309'}
                  />
                  <View style={{ flex: 1 }}>
                    <Text style={styles.histText}>
                      <Text style={{ fontWeight: '800' }}>{ev.action === 'settle' ? 'Marked PAID' : 'Undone'}</Text>
                      {' '}· {ev.count} person(s) · <DirhamSymbol size={12} /> {fmt2(ev.total_amount || 0)}
                      {ev.branch ? ` · ${ev.branch}` : ''}
                    </Text>
                    <Text style={styles.histMeta}>
                      {ev.actor_name || ev.actor} · {ev.at ? new Date(ev.at).toLocaleString('en-GB') : ''}
                      {ev.note ? ` · "${ev.note}"` : ''}
                    </Text>
                  </View>
                </View>
              ))}
            </ScrollView>
            <View style={styles.modalActions}>
              <TouchableOpacity style={[styles.modalBtn, styles.modalBtnGhost]} onPress={() => setHistoryOpen(false)} testID="audit-history-close">
                <Text style={styles.modalBtnGhostText}>Close</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      {/* Per-person PAYOUT BREAKDOWN modal (tap a row) */}
      <Modal visible={!!breakdownRow} transparent animationType="fade" onRequestClose={() => setBreakdownRow(null)}>
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard} testID="audit-breakdown-modal">
            {breakdownRow ? (() => {
              const bd = breakdownRow;
              const rec = recipMap[String(bd.employee_id)];
              const pool = bd.full_pool_share || 0;
              const direct = bd.direct_now || 0;
              const total = direct + pool;
              return (
                <>
                  <View style={styles.modalHeader}>
                    <Ionicons name="receipt-outline" size={20} color={Colors.primary} />
                    <Text style={styles.modalTitle} numberOfLines={1}>{bd.name} · payout</Text>
                  </View>
                  <Text style={styles.bdMeta}>{bd.branch} · {MONTHS[month - 1]} {year} · achieved {bd.achievement_pct}% of target</Text>
                  <ScrollView style={{ maxHeight: 340 }}>
                    <View style={styles.bdRow}>
                      <Text style={styles.bdLabel}>Direct incentive (75% take-home)</Text>
                      <Text style={styles.bdVal}><DirhamSymbol size={14} /> {fmt2(direct)}</Text>
                    </View>
                    {direct <= 0 ? (
                      <Text style={styles.bdNote}>Not eligible for a direct incentive — achieved {bd.achievement_pct}% (below the target threshold), so earns nothing from own sales.</Text>
                    ) : null}
                    <View style={styles.bdRow}>
                      <Text style={styles.bdLabel}>Pool share</Text>
                      <Text style={styles.bdVal}><DirhamSymbol size={14} /> {fmt2(pool)}</Text>
                    </View>
                    {pool > 0 ? (
                      <Text style={styles.bdNote}>
                        {rec ? <>= {rec.pct}% of the {rec.branch || bd.branch} store pool (≈ <DirhamSymbol size={11} /> {fmt2(rec.pool_total || 0)})</> : 'from the store pool'}
                        {(bd.pool_topup_owed || 0) > 0 ? <> · incl. <DirhamSymbol size={11} /> {Math.round(bd.pool_topup_owed).toLocaleString('en-US')} pieces-fix back-pay (already counted)</> : null}
                      </Text>
                    ) : (
                      <Text style={styles.bdNote}>Not a configured pool recipient this month.</Text>
                    )}
                    <View style={[styles.bdRow, styles.bdTotalRow]}>
                      <Text style={styles.bdTotalLabel}>Total payable</Text>
                      <Text style={styles.bdTotalVal} testID="audit-breakdown-total"><DirhamSymbol size={18} /> {fmt2(total)}</Text>
                    </View>
                    <Text style={styles.bdFoot}>Bills: {bd.total_bills} · pieces: {bd.total_pieces} · GP: <DirhamSymbol size={10.5} /> {Math.round(bd.total_gp || 0).toLocaleString('en-US')}. The full company Payout Sheet lives in Admin → Pool Distribution.</Text>
                  </ScrollView>
                  <View style={styles.modalActions}>
                    <TouchableOpacity style={[styles.modalBtn, styles.modalBtnGhost]} onPress={() => { const b = bd.branch; setBreakdownRow(null); setStorePayout(b || null); }} testID="audit-breakdown-store">
                      <Text style={styles.modalBtnGhostText}>Full store payout</Text>
                    </TouchableOpacity>
                    <TouchableOpacity style={[styles.modalBtn, styles.modalBtnGhost]} onPress={() => setBreakdownRow(null)} testID="audit-breakdown-close">
                      <Text style={styles.modalBtnGhostText}>Close</Text>
                    </TouchableOpacity>
                  </View>
                </>
              );
            })() : null}
          </View>
        </View>
      </Modal>

      {/* POOL RECIPIENTS panel — who gets a pool share + their % / AED */}
      <Modal visible={poolPanelOpen} transparent animationType="fade" onRequestClose={() => setPoolPanelOpen(false)}>
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard} testID="audit-pool-panel">
            <View style={styles.modalHeader}>
              <Ionicons name="people" size={20} color={Colors.primary} />
              <Text style={styles.modalTitle}>Pool recipients — {poolRecips?.period_label || `${MONTHS[month - 1]} ${year}`}</Text>
            </View>
            <Text style={styles.bdMeta}>
              Who receives a share of the store/HO pool this month and their %.
              {poolRecips?.scoped ? ' Showing your branch(es) only.' : ''} Edit these in Admin → Pool Distribution.
            </Text>
            <ScrollView style={{ maxHeight: 360 }}>
              {(poolRecips?.stores || []).length === 0 && !poolRecips?.ho ? (
                <Text style={styles.modalBody}>No pool recipients configured for your branch(es).</Text>
              ) : null}
              {(poolRecips?.stores || []).map((st: any) => {
                const editing = editStore === st.branch;
                return (
                  <View key={st.branch} style={styles.poolStoreCard} testID={`audit-pool-store-${st.branch}`}>
                    <View style={styles.poolStoreHead}>
                      <Text style={styles.poolStoreTitle} numberOfLines={1}>{st.branch} · pool <DirhamSymbol size={12.5} /> {fmt2(st.pool_total || 0)}</Text>
                      {canEditPool && !editing ? (
                        <TouchableOpacity onPress={() => startEditStore(st)} testID={`audit-pool-edit-${st.branch}`} style={styles.poolEditBtn}>
                          <Ionicons name="create-outline" size={13} color={Colors.primary} />
                          <Text style={styles.poolEditText}>Edit %</Text>
                        </TouchableOpacity>
                      ) : null}
                    </View>
                    {poolRows(st).map((r: any) => (
                      <View key={r.employee_id} style={styles.poolRecipRow} testID={`audit-pool-recip-${st.branch}-${r.employee_id}`}>
                        <Text style={styles.poolRecipName} numberOfLines={1}>{r.name}{r.added ? ' · new' : ''}</Text>
                        {editing ? (
                          <View style={styles.poolPctEditWrap}>
                            <TextInput
                              style={styles.poolPctInput}
                              keyboardType="numeric"
                              value={editPcts[String(r.employee_id)] ?? ''}
                              onChangeText={(t) => setEditPcts(p => ({ ...p, [String(r.employee_id)]: t.replace(/[^0-9.]/g, '') }))}
                              testID={`audit-pool-pct-input-${st.branch}-${r.employee_id}`}
                              placeholder="—"
                            />
                            <Text style={styles.poolPctPct}>%</Text>
                          </View>
                        ) : (
                          <Text style={styles.poolRecipPct}>{r.pct}%</Text>
                        )}
                        <Text style={styles.poolRecipAmt}><DirhamSymbol size={12} /> {fmt2(r.amount || 0)}</Text>
                      </View>
                    ))}
                    {editing ? (
                      <View style={styles.poolEditFoot}>
                        <Text style={[styles.poolEditTotal, editTotal > 100.001 ? styles.poolEditTotalBad : (Math.abs(editTotal - 100) < 0.01 ? styles.poolEditTotalOk : styles.poolEditTotalWarn)]} testID="audit-pool-edit-total">
                          Total {editTotal.toFixed(2)}%{editTotal > 100.001 ? ' — over 100%!' : (Math.abs(editTotal - 100) < 0.01 ? '' : ' (leftover unallocated)')}
                        </Text>
                        <View style={{ flexDirection: 'row', gap: 8 }}>
                          <TouchableOpacity onPress={() => { setEditStore(null); setAddedRecips([]); }} style={[styles.modalBtn, styles.modalBtnGhost]} disabled={savingPool} testID={`audit-pool-cancel-${st.branch}`}>
                            <Text style={styles.modalBtnGhostText}>Cancel</Text>
                          </TouchableOpacity>
                          <TouchableOpacity onPress={() => savePoolPcts(st)} style={[styles.modalBtn, styles.modalBtnPrimary, (savingPool || editTotal > 100.001) && { opacity: 0.5 }]} disabled={savingPool || editTotal > 100.001} testID={`audit-pool-save-${st.branch}`}>
                            <Text style={styles.modalBtnPrimaryText}>{savingPool ? 'Saving…' : 'Save'}</Text>
                          </TouchableOpacity>
                        </View>
                      </View>
                    ) : null}
                    {/* pt.647 — Guest Relations of this store who are not in its pool: HR adds them and types the % */}
                    {(st.missing_guest_relations || []).filter((p: any) => !(editing && addedRecips.some((x) => String(x.employee_id) === String(p.employee_id)))).map((p: any) => (
                      <View key={p.employee_id} style={styles.poolMissingRow} testID={`audit-pool-missing-${st.branch}-${p.employee_id}`}>
                        <Ionicons name="alert-circle-outline" size={13} color="#B45309" />
                        <Text style={styles.poolMissingText} numberOfLines={2}>{p.name} · Guest Relations — earns on own target, not in this pool</Text>
                        {canEditPool ? (
                          <TouchableOpacity onPress={() => addGuestRelations(st, p)} style={styles.poolEditBtn} testID={`audit-pool-add-${st.branch}-${p.employee_id}`}>
                            <Ionicons name="add" size={13} color={Colors.primary} />
                            <Text style={styles.poolEditText}>Add</Text>
                          </TouchableOpacity>
                        ) : null}
                      </View>
                    ))}
                    {canEditPool && !editing ? (
                      <View style={styles.poolAuditRow} testID={`audit-pool-lastedit-${st.branch}`}>
                        <Ionicons name="time-outline" size={11} color="#94A3B8" />
                        <Text style={styles.poolAuditText} numberOfLines={1}>
                          {st.last_edited?.at
                            ? `Last edited by ${st.last_edited.by_name || '—'} on ${fmtDubai(st.last_edited.at)}`
                            : 'No edits recorded yet'}
                        </Text>
                        <TouchableOpacity onPress={() => openPoolHistory(st.branch)} testID={`audit-pool-history-btn-${st.branch}`} hitSlop={{ top: 6, bottom: 6, left: 6, right: 6 }}>
                          <Text style={styles.poolAuditLink}>View history ›</Text>
                        </TouchableOpacity>
                      </View>
                    ) : null}
                  </View>
                );
              })}
              {poolRecips?.ho ? (
                <View style={styles.poolStoreCard} testID="audit-pool-store-HO">
                  <Text style={styles.poolStoreTitle}>Head Office pool · <DirhamSymbol size={12.5} /> {fmt2(poolRecips.ho.pool_total || 0)}</Text>
                  {(poolRecips.ho.recipients || []).map((r: any) => (
                    <View key={r.employee_id} style={styles.poolRecipRow}>
                      <Text style={styles.poolRecipName} numberOfLines={1}>{r.name}</Text>
                      <Text style={styles.poolRecipPct}>{r.pct}%</Text>
                      <Text style={styles.poolRecipAmt}><DirhamSymbol size={12} /> {fmt2(r.amount || 0)}</Text>
                    </View>
                  ))}
                </View>
              ) : null}
            </ScrollView>
            <View style={styles.modalActions}>
              <TouchableOpacity style={[styles.modalBtn, styles.modalBtnGhost]} onPress={() => setPoolPanelOpen(false)} testID="audit-pool-panel-close">
                <Text style={styles.modalBtnGhostText}>Close</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      {/* POOL AUDIT TRAIL modal — full edit history (who/when + before→after) */}
      <Modal visible={!!poolHistBranch} transparent animationType="fade" onRequestClose={() => setPoolHistBranch(null)}>
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard} testID="audit-pool-history-modal">
            <View style={styles.modalHeader}>
              <Ionicons name="time" size={20} color={Colors.primary} />
              <Text style={styles.modalTitle}>Pool edit history — {poolHistBranch}</Text>
            </View>
            <Text style={styles.bdMeta}>Every change to this store&apos;s pool %s, newest first — who, when and what moved.</Text>
            {poolHistLoading ? (
              <ActivityIndicator color={Colors.primary} style={{ marginVertical: 20 }} />
            ) : (
              <ScrollView style={{ maxHeight: 380 }}>
                {poolHist.length === 0 ? (
                  <Text style={styles.modalBody} testID="audit-pool-history-empty">No edits recorded yet for {poolHistBranch}. Changes will appear here after the next save.</Text>
                ) : poolHist.map((ev: any, i: number) => (
                  <View key={i} style={styles.poolHistCard} testID={`audit-pool-history-row-${i}`}>
                    <View style={styles.poolHistHead}>
                      <Ionicons name="person-circle-outline" size={14} color={Colors.primary} />
                      <Text style={styles.poolHistWho} numberOfLines={1}>{ev.changed_by_name || ev.changed_by}</Text>
                      <Text style={styles.poolHistWhen}>{fmtDubai(ev.changed_at)}</Text>
                    </View>
                    {(ev.changes || []).length === 0 ? (
                      <Text style={styles.poolHistNoChange}>Saved with no % changes (total {Number(ev.total_pct || 0).toFixed(2)}%)</Text>
                    ) : (ev.changes || []).map((c: any, j: number) => (
                      <View key={j} style={styles.poolHistDiffRow}>
                        <Text style={styles.poolHistName} numberOfLines={1}>{c.name || c.employee_id}</Text>
                        <Text style={styles.poolHistDiff}>
                          <Text style={styles.poolHistOld}>{c.old_pct == null ? 'auto' : `${c.old_pct}%`}</Text>
                          <Text style={styles.poolHistArrow}>  →  </Text>
                          <Text style={styles.poolHistNew}>{c.new_pct == null ? 'auto' : `${c.new_pct}%`}</Text>
                        </Text>
                      </View>
                    ))}
                  </View>
                ))}
              </ScrollView>
            )}
            <View style={styles.modalActions}>
              <TouchableOpacity style={[styles.modalBtn, styles.modalBtnGhost]} onPress={() => setPoolHistBranch(null)} testID="audit-pool-history-close">
                <Text style={styles.modalBtnGhostText}>Close</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      {/* FULL STORE PAYOUT modal — everyone in the branch: Direct + Pool + Total */}
      <Modal visible={!!storePayout} transparent animationType="fade" onRequestClose={() => setStorePayout(null)}>
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard} testID="audit-store-payout-modal">
            {storePayout ? (() => {
              const rowsSp = (data?.salespeople || []).filter((p: any) => (p.branch || '') === storePayout);
              const withPay = rowsSp
                .map((p: any) => ({ name: p.name, eid: p.employee_id, direct: p.direct_now || 0, pool: p.full_pool_share || 0, total: (p.direct_now || 0) + (p.full_pool_share || 0) }))
                .filter((x: any) => x.total > 0.001)
                .sort((a: any, b: any) => b.total - a.total);
              const tDirect = withPay.reduce((s: number, x: any) => s + x.direct, 0);
              const tPool = withPay.reduce((s: number, x: any) => s + x.pool, 0);
              return (
                <>
                  <View style={styles.modalHeader}>
                    <Ionicons name="storefront-outline" size={20} color={Colors.primary} />
                    <Text style={styles.modalTitle} numberOfLines={1}>{storePayout} · payout</Text>
                  </View>
                  <Text style={styles.bdMeta}>{MONTHS[month - 1]} {year} · {withPay.length} people paid</Text>
                  <View style={styles.spHeadRow}>
                    <Text style={[styles.spName, styles.spHeadTxt]}>Name</Text>
                    <Text style={[styles.spCol, styles.spHeadTxt]}>Direct</Text>
                    <Text style={[styles.spCol, styles.spHeadTxt]}>Pool</Text>
                    <Text style={[styles.spCol, styles.spHeadTxt]}>Total</Text>
                  </View>
                  <ScrollView style={{ maxHeight: 320 }}>
                    {withPay.map((x: any) => (
                      <View key={x.eid || x.name} style={styles.spRow}>
                        <Text style={styles.spName} numberOfLines={1}>{x.name}</Text>
                        <Text style={styles.spCol}>{x.direct.toFixed(0)}</Text>
                        <Text style={styles.spCol}>{x.pool.toFixed(0)}</Text>
                        <Text style={[styles.spCol, styles.spTotalCol]}>{x.total.toFixed(0)}</Text>
                      </View>
                    ))}
                  </ScrollView>
                  <View style={[styles.spRow, styles.spTotalRow]}>
                    <Text style={[styles.spName, { fontWeight: '900' }]}>Branch total</Text>
                    <Text style={[styles.spCol, { fontWeight: '900' }]}>{tDirect.toFixed(0)}</Text>
                    <Text style={[styles.spCol, { fontWeight: '900' }]}>{tPool.toFixed(0)}</Text>
                    <Text style={[styles.spCol, styles.spTotalCol, { fontSize: 14 }]} testID="audit-store-payout-total">{(tDirect + tPool).toFixed(0)}</Text>
                  </View>
                  <Text style={styles.bdFoot}>Direct = 75% take-home from own sales · Pool = share of the store pool. Amounts in Dirhams.</Text>
                  <View style={styles.modalActions}>
                    <TouchableOpacity style={[styles.modalBtn, styles.modalBtnGhost]} onPress={() => setStorePayout(null)} testID="audit-store-payout-close">
                      <Text style={styles.modalBtnGhostText}>Close</Text>
                    </TouchableOpacity>
                  </View>
                </>
              );
            })() : null}
          </View>
        </View>
      </Modal>
      {sheet.element}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    flexDirection: 'row', alignItems: 'center', gap: 8,
    paddingHorizontal: 16, paddingVertical: 12, backgroundColor: '#FFF',
    borderBottomWidth: 1, borderBottomColor: '#E5E7EB',
  },
  title: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  subtitle: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  exportBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 4,
    backgroundColor: Colors.primary, paddingHorizontal: 12, paddingVertical: 7,
    borderRadius: 8,
  },
  exportBtnText: { color: '#FFF', fontSize: 12, fontWeight: '700' },
  notifyBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 4,
    backgroundColor: '#92400E', paddingHorizontal: 12, paddingVertical: 7,
    borderRadius: 8,
  },
  notifStatusCard: {
    flexDirection: 'row', alignItems: 'flex-start', gap: 8,
    backgroundColor: '#ECFDF5', borderColor: '#A7F3D0', borderWidth: 1,
    marginHorizontal: 12, marginBottom: 8, padding: 10, borderRadius: 10,
  },
  notifStatusText: { flex: 1, fontSize: 11, color: '#065F46', lineHeight: 16 },
  modalBackdrop: {
    flex: 1, backgroundColor: 'rgba(0,0,0,0.45)',
    alignItems: 'center', justifyContent: 'center', padding: 20,
  },
  modalCard: {
    width: '100%', maxWidth: 440, backgroundColor: '#FFF',
    borderRadius: 14, padding: 20, gap: 12,
  },
  modalHeader: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  modalTitle: { fontSize: 16, fontWeight: '800', color: Colors.textPrimary },
  modalBody: { fontSize: 13, color: Colors.textPrimary, lineHeight: 19 },
  modalActions: { flexDirection: 'row', justifyContent: 'flex-end', gap: 10, marginTop: 4 },
  modalBtn: { paddingHorizontal: 16, paddingVertical: 10, borderRadius: 8, minWidth: 100, alignItems: 'center' },
  modalBtnGhost: { backgroundColor: '#F3F4F6' },
  modalBtnGhostText: { color: Colors.textPrimary, fontWeight: '600', fontSize: 13 },
  modalBtnPrimary: { backgroundColor: '#92400E' },
  modalBtnPrimaryText: { color: '#FFF', fontWeight: '700', fontSize: 13 },
  filterRow: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'center',
    gap: 16, paddingVertical: 12, backgroundColor: '#FFF',
    borderBottomWidth: 1, borderBottomColor: '#E5E7EB',
  },
  navBtn: { padding: 6, borderRadius: 6, backgroundColor: '#F3F4F6' },
  monthLabel: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, minWidth: 130, textAlign: 'center' },
  branchChipRow: {
    flexDirection: 'row', flexWrap: 'wrap', gap: 6, paddingHorizontal: 16,
    paddingVertical: 8, backgroundColor: '#FFF',
    borderBottomWidth: 1, borderBottomColor: '#E5E7EB',
  },
  branchChip: {
    paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999,
    backgroundColor: '#F3F4F6',
  },
  branchChipActive: { backgroundColor: Colors.primary },
  branchChipText: { fontSize: 11, fontWeight: '600', color: Colors.textSecondary },
  branchChipTextActive: { color: '#FFF' },
  branchGroupHeader: {
    flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center',
    backgroundColor: '#FEF2F2', borderRadius: 8, paddingVertical: 7, paddingHorizontal: 12,
    marginTop: 12, marginBottom: 4, borderLeftWidth: 3, borderLeftColor: '#B91C1C',
  },
  branchGroupTitle: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary },
  branchGroupSub: { fontSize: 11, fontWeight: '600', color: Colors.textSecondary },
  centerStatus: { alignItems: 'center', justifyContent: 'center', padding: 48, gap: 8 },
  closedBanner: { flexDirection: 'row', alignItems: 'center', gap: 10, marginHorizontal: 16, marginTop: 10, padding: 12, borderRadius: 10, borderWidth: 1, backgroundColor: '#ECFDF5', borderColor: '#A7F3D0' },
  closedTitle: { fontSize: 13, fontWeight: '800', color: '#065F46' },
  closedText: { fontSize: 11, color: '#047857', marginTop: 2, lineHeight: 16 },
  loadingText: { fontSize: 12, color: Colors.textSecondary, marginTop: 8 },
  emptyText: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary, marginTop: 8 },
  emptySubtext: { fontSize: 11, color: Colors.textSecondary },
  summaryRow: {
    flexDirection: 'row', gap: 8, paddingHorizontal: 12, paddingTop: 12,
  },
  summaryCard: {
    flex: 1, padding: 10, borderRadius: 10, borderWidth: 1,
  },
  summaryLabel: { fontSize: 10, fontWeight: '700', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.3 },
  summaryValue: { fontSize: 22, fontWeight: '800', marginTop: 2 },
  summaryHint: { fontSize: 9, color: Colors.textSecondary, marginTop: 2 },
  bannerCard: {
    flexDirection: 'row', alignItems: 'flex-start', gap: 8,
    backgroundColor: '#EFF6FF', borderColor: '#BFDBFE', borderWidth: 1,
    margin: 12, padding: 10, borderRadius: 10,
  },
  bannerText: { flex: 1, fontSize: 11, color: '#1E3A8A', lineHeight: 16 },
  tableHeader: {
    flexDirection: 'row', alignItems: 'center', gap: 6,
    paddingHorizontal: 12, paddingVertical: 8,
    backgroundColor: '#F9FAFB',
    borderTopWidth: 1, borderBottomWidth: 1, borderColor: '#E5E7EB',
  },
  th: { fontSize: 10, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.3 },
  row: {
    flexDirection: 'row', alignItems: 'center', gap: 6,
    paddingHorizontal: 12, paddingVertical: 10, backgroundColor: '#FFF',
    borderBottomWidth: 1, borderBottomColor: '#F3F4F6',
  },
  rowName: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  rowMeta: { fontSize: 10, color: Colors.textSecondary, marginTop: 1 },
  cell: { fontSize: 12, color: Colors.textPrimary, fontWeight: '600' },
  beforeLbl: { fontSize: 9, color: Colors.textSecondary, fontWeight: '500' },
  footerSpacer: { height: 40 },
  hiddenBox: { marginHorizontal: 12, marginTop: 6, marginBottom: 10, padding: 10, backgroundColor: '#FFFBEB', borderRadius: 10, borderWidth: 1, borderColor: '#FDE68A', gap: 3 },
  hiddenTitle: { fontSize: 11.5, fontWeight: '800', color: '#92400E' },
  hiddenLine: { fontSize: 12, color: '#78350F', lineHeight: 17 },
  // Settlement UI
  settleBar: {
    flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap',
    backgroundColor: '#ECFDF5', borderColor: '#A7F3D0', borderWidth: 1,
    marginHorizontal: 12, marginTop: 4, marginBottom: 4, padding: 10, borderRadius: 10,
  },
  settleBarTitle: { fontSize: 12, fontWeight: '800', color: '#065F46' },
  settleBarSub: { fontSize: 10, color: '#047857', fontWeight: '600', marginTop: 1 },
  settleGhostBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 4,
    backgroundColor: '#FFF', borderWidth: 1, borderColor: '#D1D5DB',
    borderRadius: 999, paddingHorizontal: 10, paddingVertical: 6,
  },
  settleGhostText: { fontSize: 11, fontWeight: '700', color: Colors.textPrimary },
  settlePayBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 4,
    backgroundColor: '#059669', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 7,
  },
  settlePayText: { color: '#FFF', fontSize: 12, fontWeight: '800' },
  branchPayBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 3,
    backgroundColor: '#D1FAE5', borderWidth: 1, borderColor: '#6EE7B7',
    borderRadius: 999, paddingHorizontal: 9, paddingVertical: 4,
  },
  branchPayText: { fontSize: 10, fontWeight: '800', color: '#065F46' },
  rowSettled: { backgroundColor: '#F0FDF4' },
  paidBadge: {
    flexDirection: 'row', alignItems: 'center', gap: 3,
    backgroundColor: '#D1FAE5', borderWidth: 1, borderColor: '#6EE7B7',
    borderRadius: 999, paddingHorizontal: 8, paddingVertical: 4,
  },
  paidBadgeText: { fontSize: 10, fontWeight: '800', color: '#065F46' },
  rowPayBtn: {
    marginTop: 3, backgroundColor: '#FEF2F2', borderWidth: 1, borderColor: '#FECACA',
    borderRadius: 999, paddingHorizontal: 8, paddingVertical: 3,
  },
  rowPayText: { fontSize: 9.5, fontWeight: '800', color: '#B91C1C' },
  histRow: {
    flexDirection: 'row', alignItems: 'flex-start', gap: 8,
    paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: '#F3F4F6',
  },
  histText: { fontSize: 12, color: Colors.textPrimary },
  histMeta: { fontSize: 10, color: Colors.textSecondary, marginTop: 1 },
  poolNote: {
    flexDirection: 'row', alignItems: 'flex-start', gap: 6,
    backgroundColor: '#F5F3FF', borderWidth: 1, borderColor: '#DDD6FE',
    marginHorizontal: 12, marginTop: 8, padding: 10, borderRadius: 10,
  },
  poolNoteText: { flex: 1, fontSize: 11.5, color: '#5B21B6', lineHeight: 16 },
  grandTotalText: { fontSize: 12, color: '#4C1D95', marginTop: 6, paddingTop: 6, borderTopWidth: 1, borderTopColor: '#DDD6FE' },
  poolHint: { fontSize: 9.5, color: '#7C3AED', fontWeight: '700', marginTop: 1 },
  poolShareVal: { fontSize: 12.5, color: '#0F766E', fontWeight: '800', marginTop: 1 },
  poolInclNote: { fontSize: 8.5, color: Colors.textSecondary, fontWeight: '500', fontStyle: 'italic', marginTop: 1 },
  bdMeta: { fontSize: 11, color: Colors.textSecondary, marginBottom: 8, marginTop: 2 },
  bdRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 7, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  bdLabel: { fontSize: 13, color: Colors.textPrimary, flex: 1 },
  bdVal: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  bdNote: { fontSize: 11, color: Colors.textSecondary, fontStyle: 'italic', paddingVertical: 4 },
  bdTotalRow: { borderBottomWidth: 0, borderTopWidth: 2, borderTopColor: '#0F766E', marginTop: 6, paddingTop: 10 },
  bdTotalLabel: { fontSize: 14, fontWeight: '800', color: '#0F766E' },
  bdTotalVal: { fontSize: 18, fontWeight: '900', color: '#0F766E' },
  bdFoot: { fontSize: 10.5, color: Colors.textSecondary, marginTop: 10, lineHeight: 15 },
  poolStoreCard: { backgroundColor: '#F8FAFC', borderRadius: 10, padding: 10, marginBottom: 8, borderWidth: 1, borderColor: '#E2E8F0' },
  poolStoreTitle: { fontSize: 12.5, fontWeight: '800', color: '#0F766E', marginBottom: 6 },
  poolRecipRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 3 },
  poolRecipName: { flex: 1, fontSize: 12, color: Colors.textPrimary },
  poolRecipPct: { width: 52, textAlign: 'right', fontSize: 12, fontWeight: '700', color: Colors.textSecondary },
  poolRecipAmt: { width: 96, textAlign: 'right', fontSize: 12, fontWeight: '800', color: Colors.textPrimary },
  poolStoreHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 },
  poolEditBtn: { flexDirection: 'row', alignItems: 'center', gap: 3, paddingHorizontal: 8, paddingVertical: 3, borderRadius: 6, borderWidth: 1, borderColor: Colors.primary },
  poolEditText: { fontSize: 11, fontWeight: '700', color: Colors.primary },
  poolMissingRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 6, paddingTop: 6, borderTopWidth: 1, borderTopColor: '#FDE68A' },
  poolMissingText: { flex: 1, fontSize: 11, color: '#92400E' },
  poolPctEditWrap: { width: 56, flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end' },
  poolPctInput: { width: 40, borderWidth: 1, borderColor: '#CBD5E1', borderRadius: 6, paddingVertical: 3, paddingHorizontal: 5, fontSize: 12, textAlign: 'right', color: Colors.textPrimary, backgroundColor: '#FFF' },
  poolPctPct: { fontSize: 12, color: Colors.textSecondary, marginLeft: 2 },
  poolEditFoot: { marginTop: 8, borderTopWidth: 1, borderTopColor: '#E2E8F0', paddingTop: 8, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 6 },
  poolEditTotal: { fontSize: 11.5, fontWeight: '800' },
  poolEditTotalOk: { color: '#0F766E' },
  poolEditTotalWarn: { color: '#B45309' },
  poolEditTotalBad: { color: '#B91C1C' },
  poolAuditRow: { flexDirection: 'row', alignItems: 'center', gap: 5, marginTop: 8, borderTopWidth: 1, borderTopColor: '#EEF2F6', paddingTop: 7 },
  poolAuditText: { flex: 1, fontSize: 10.5, color: '#94A3B8', fontStyle: 'italic' },
  poolAuditLink: { fontSize: 11, fontWeight: '800', color: Colors.primary },
  poolHistCard: { backgroundColor: '#F8FAFC', borderRadius: 10, padding: 10, marginBottom: 8, borderWidth: 1, borderColor: '#E2E8F0' },
  poolHistHead: { flexDirection: 'row', alignItems: 'center', gap: 5, marginBottom: 6 },
  poolHistWho: { flex: 1, fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  poolHistWhen: { fontSize: 10.5, color: Colors.textSecondary },
  poolHistNoChange: { fontSize: 11.5, color: Colors.textSecondary, fontStyle: 'italic' },
  poolHistDiffRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingVertical: 3 },
  poolHistName: { flex: 1, fontSize: 12, color: Colors.textPrimary },
  poolHistDiff: { fontSize: 12, fontWeight: '700' },
  poolHistOld: { color: '#B91C1C', textDecorationLine: 'line-through' },
  poolHistArrow: { color: '#94A3B8' },
  poolHistNew: { color: '#0F766E' },
  spHeadRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 5, borderBottomWidth: 2, borderBottomColor: '#0F766E' },
  spHeadTxt: { fontWeight: '800', color: Colors.textSecondary, fontSize: 11 },
  spRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  spName: { flex: 1, fontSize: 12.5, color: Colors.textPrimary },
  spCol: { width: 62, textAlign: 'right', fontSize: 12.5, color: Colors.textPrimary },
  spTotalCol: { fontWeight: '900', color: '#0F766E' },
  spTotalRow: { borderBottomWidth: 0, borderTopWidth: 2, borderTopColor: '#0F766E', marginTop: 2 },
  poolRecipientLbl: { fontSize: 9, color: '#7C3AED', fontWeight: '600', marginTop: 2, fontStyle: 'italic' },
});
