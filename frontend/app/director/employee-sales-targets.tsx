import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  RefreshControl,
  Alert,
  Platform,
  Modal,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect, useRouter, useLocalSearchParams } from 'expo-router';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import { NameMismatchCard } from '../../components/sales/NameMismatchCard';
import { TargetSaveReceipt, Receipt, ReceiptRow } from '../../components/sales/TargetSaveReceipt';
import { Colors } from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { OpeningPackCard, PackStaff } from '../../components/sales/OpeningPackCard';
import { SalesSplitModal } from '../../components/sales/SalesSplitModal';
import { formatDateDDMMYYYY, formatDateTimeDDMMYYYY } from '../../utils/dateFormat';

// Human-friendly role label for the "Set by X (Role)" audit caption.
const roleLabel = (r?: string): string => {
  if (!r) return '';
  const map: Record<string, string> = {
    director: 'Director', manager: 'Manager', hr: 'HR', coo: 'COO', md: 'MD',
    chairman: 'Chairman', superadmin: 'SuperAdmin', hod: 'HOD',
    cluster_director: 'Cluster Director', zonal_director: 'Zonal Director',
    employee: 'Employee',
  };
  return map[r.toLowerCase()] || r.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
};

interface Salesperson {
  sales_person: string;
  branch: string;
  hr_branch?: string;
  branch_mismatch?: boolean;
  total_sales: number;
  total_profit: number;
  gp_target_amount?: number;
  sales_target_amount?: number;
  promo_adjustment?: number;
  true_gp?: number;
  invoice_count?: number;
  bills?: number;
  total_gross_wt?: number;
}

interface BranchSummary {
  branch: string;
  mtd: { sales: { actual: number; target: number; achievement_pct: number };
         gp: { actual: number; target: number; achievement_pct: number } };
}

// pt.380 — one row of GET /scheme-targets/month
interface SchemeRow {
  name: string; employee_id: string; branch: string;
  target: number; actual: number; count: number; pending_count: number; withdrawn_count: number; closed_count?: number;
  by_type: Record<string, { count: number; amount: number }>;
  pct: number | null; status: string; suggested: number;
}

const MONTHS_FULL = [
  'January','February','March','April','May','June',
  'July','August','September','October','November','December'
];

const MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];

// Web-aware notification. Alert.alert silently no-ops on react-native-web, so
// users got NO confirmation/error on the web app (they thought saves failed).
// On web we fall back to window.alert; native keeps the RN dialog.
const notify = (title: string, message?: string) => {
  if (Platform.OS === 'web') {
    // eslint-disable-next-line no-alert
    if (typeof window !== 'undefined' && window.alert) {
      window.alert(message ? `${title}\n\n${message}` : title);
    }
    return;
  }
  Alert.alert(title, message);
};

interface Suggestion {
  suggested_target: number;
  avg_sales: number;
  avg_gp_pct: number;
  gp_health: 'good' | 'watch' | 'low' | 'loss';
  gp_note: string;
  trend_arrow: 'up' | 'down' | 'flat';
  trend_label: string;
  history: Array<{
    year: number;
    month: number;
    sales: number;
    gp: number;
    gp_pct: number;
    target: number;
    achievement_pct: number | null;
  }>;
}

// v213.52 — Role gate replaced with PERMISSION gate. We now trust the
// Permission Center / per-user RBAC overrides as the source of truth so
// admins can grant Set-Targets access to HR, Cluster Directors, or any
// other role from the portal without touching code.
//
// Hardcoded roles kept as a SAFETY fallback for users who land on the
// page before their RBAC settings load.
const FALLBACK_ALLOWED_ROLES = ['director', 'cluster_director', 'zonal_director', 'manager', 'coo', 'chairman', 'superadmin', 'md', 'hr'];

const timeAgo = (iso?: string): string => {
  if (!iso) return '';
  const t = new Date(iso).getTime();
  if (isNaN(t)) return '';
  const diff = Math.max(0, Date.now() - t);
  const m = Math.floor(diff / 60000);
  if (m < 1) return 'just now';
  if (m < 60) return `${m}m ago`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}h ago`;
  const d = Math.floor(h / 24);
  if (d < 7) return `${d}d ago`;
  const w = Math.floor(d / 7);
  if (w < 5) return `${w}w ago`;
  return new Date(iso).toLocaleDateString('en-GB'); // DD/MM/YYYY fallback
};

export default function EmployeeSalesTargets() {
  const router = useRouter();
  const user = useAuthStore(s => s.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [receipt, setReceipt] = useState<Receipt | null>(null);   // pt.622 — on-screen save receipt

  const today = new Date();
  const [year, setYear] = useState(today.getFullYear());
  const [month, setMonth] = useState(today.getMonth() + 1);

  const [salespeople, setSalespeople] = useState<Salesperson[]>([]);
  const [existingTargets, setExistingTargets] = useState<Record<string, number>>({});
  const [existingGpTargets, setExistingGpTargets] = useState<Record<string, number>>({});
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [gpEdits, setGpEdits] = useState<Record<string, string>>({});
  const focusParams = useLocalSearchParams<{ focus?: string }>();
  const [search, setSearch] = useState(focusParams.focus ? String(focusParams.focus) : '');
  const [branchFilter, setBranchFilter] = useState<string>('ALL');
  // v213.163 — tappable "N pending" → show only staff missing a GP target.
  // Snapshot the pending names when enabled so rows don't vanish mid-edit as
  // the director fills each one in; they stay visible until the filter is
  // toggled off (or the screen reloads).
  const [pendingOnly, setPendingOnly] = useState(false);
  const [pendingSnapshot, setPendingSnapshot] = useState<Set<string>>(new Set());
  const [suggestions, setSuggestions] = useState<Record<string, Suggestion>>({});
  const [growthPct, setGrowthPct] = useState(10);
  const [copyingPrev, setCopyingPrev] = useState(false);
  const [copyOverwrite, setCopyOverwrite] = useState(false);
  const [scopeMode, setScopeMode] = useState<string>('global');
  const [branchSummary, setBranchSummary] = useState<BranchSummary[]>([]);
  const [auditModalFor, setAuditModalFor] = useState<string | null>(null);
  const [auditEntries, setAuditEntries] = useState<any[]>([]);
  const [unassigned, setUnassigned] = useState<{ name: string; branch: string; designation: string; employee_id: string }[]>([]);
  const [unassignedExpanded, setUnassignedExpanded] = useState(false);
  const [canSelfAssign, setCanSelfAssign] = useState(false);
  const [assignBusy, setAssignBusy] = useState<string | null>(null);
  const [selectedClaim, setSelectedClaim] = useState<Set<string>>(new Set());
  const [unassignedBranchFilter, setUnassignedBranchFilter] = useState<string>('all');
  // pt.176 — sales names not tied to any employee (phantom rows).
  const [unlinked, setUnlinked] = useState<{ sales_name: string; branch: string; invoices: number }[]>([]);
  // pt.279 — people on this roster ONLY because of the HR "Always include in Sales Targets" override
  const [rosterWarnings, setRosterWarnings] = useState<{ sales_person: string; branch: string; employee_id: string; reason: string; designation?: string; department?: string }[]>([]);
  const [lastEdited, setLastEdited] = useState<Record<string, { by_name?: string; by_role?: string; at?: string }>>({});
  // pt.380 — scheme targets (AED of new monthly instalment value) + actuals from the POS Installment Report, keyed by UPPER name.
  const [schemeRows, setSchemeRows] = useState<Record<string, SchemeRow>>({});
  const [schemeMeta, setSchemeMeta] = useState<{ last_upload?: any; totals?: any; basis?: string }>({});
  const [schemeEdits, setSchemeEdits] = useState<Record<string, string>>({});
  // 2026-06 — canonical branch keys the current user may EDIT (their roster's
  // branches). Editing is branch-based: any branch the director/manager heads,
  // not just their stationed primary branch.
  const [editableBranchKeys, setEditableBranchKeys] = useState<Set<string>>(new Set());
  // v-2026-06 — recent-months target coverage for the "no targets set yet" banner.
  const [coverageSummary, setCoverageSummary] = useState<{ recent_with_targets?: Array<{ year: number; month: number; count: number }> }>({});
  // v213.56 — Branch-curve modal state (HR / SuperAdmin / COO / MD / Chairman).
  // Lets HQ users project the per-rank GP-target curve from one branch
  // onto another in a single click.
  const [bcModalOpen, setBcModalOpen] = useState(false);
  const [bcSourceBranch, setBcSourceBranch] = useState('KARAMA');
  const [bcDestBranch, setBcDestBranch] = useState('MUSAFFAH');
  // pt.446 — branch chips come from Branch Management (active stores, no HO), not a fixed list
  const [bcBranches, setBcBranches] = useState<string[]>(['KARAMA', 'BARSHA', 'HAMDAN', 'MUSAFFAH', 'SAFARI MALL']);
  useEffect(() => {
    api.get('/branches').then((r) => {
      const names = (Array.isArray(r.data) ? r.data : []).filter((b: any) => b.is_active !== false).map((b: any) => String(b.name || b.branch_id || '').toUpperCase()).filter((n: string) => n && n !== 'HO');
      if (names.length) setBcBranches(names);
    }).catch(() => {});
  }, []);
  const [bcSourceYear, setBcSourceYear] = useState(today.getFullYear());
  const [bcSourceMonth, setBcSourceMonth] = useState(Math.max(today.getMonth(), 1));
  const [bcLoading, setBcLoading] = useState(false);
  const [bcResult, setBcResult] = useState<any>(null);
  // v213.57 — Growth-projection modal state. Project a flat MoM growth %
  // onto every salesperson's actual GP from the reference month.
  const [gpModalOpen, setGpModalOpen] = useState(false);
  const [gpGrowthPct, setGpGrowthPct] = useState(15);
  const [gpRefYear, setGpRefYear] = useState(today.getFullYear());
  const [gpRefMonth, setGpRefMonth] = useState(Math.max(today.getMonth(), 1));
  const [gpLoading, setGpLoading] = useState(false);
  const [gpResult, setGpResult] = useState<any>(null);
  // pt.576 — one-tap split of a store's sales target across its sellers
  const [splitBranch, setSplitBranch] = useState<string | null>(null);


  // Refs/state for the floating "Jump to next missing target" button.
  const scrollRef = useRef<React.ComponentRef<typeof ScrollView>>(null);
  const rowOffsets = useRef<Record<string, number>>({}).current;
  const scrollerYRef = useRef<number>(0);
  const [jumpCursor, setJumpCursor] = useState<number>(0);

  const userRole = (user?.role || '').toLowerCase();
  // v213.52 — Permission-first check. The Permission Center can now grant
  // Set-Targets access to ANY role (HR was the original gap). The auth
  // store's `hasPermission` flips true the moment the override loads, so
  // the page renders immediately instead of showing "Access Restricted".
  // Falls back to role-list when the permission map hasn't loaded yet.
  const permissions = useAuthStore(s => s.permissions);
  const hasPermission = useAuthStore(s => s.hasPermission);
  const hasSalesTargetsPerm = hasPermission('sales_targets', 'view') || hasPermission('sales_dashboard', 'view');
  const allowed = hasSalesTargetsPerm || FALLBACK_ALLOWED_ROLES.includes(userRole);

  const load = useCallback(async () => {
    try {
      const [perfRes, sugRes, compRes, unassignedRes, lastEditedRes, coverageRes, unlinkedRes, schemeRes] = await Promise.all([
        api.get(`/sales-dashboard/performance?year=${year}&month=${month}&employee_id=${user?.employee_id || ''}`),
        api.get(`/sales-dashboard/targets/suggestions?year=${year}&month=${month}&growth_pct=${growthPct}&employee_id=${user?.employee_id || ''}`),
        api.get(`/branch-targets/comprehensive?year=${year}&month=${month}&employee_id=${user?.employee_id || ''}`).catch(() => ({ data: { branches: [] } })),
        api.get(`/sales-dashboard/targets/unassigned-salespeople?employee_id=${user?.employee_id || ''}`).catch(() => ({ data: { count: 0, can_assign: false, salespeople: [] } })),
        api.get(`/sales-dashboard/targets/last-edited?year=${year}&month=${month}`).catch(() => ({ data: { rows: {} } })),
        api.get(`/sales-dashboard/targets/coverage-summary?year=${year}&month=${month}&employee_id=${user?.employee_id || ''}`).catch(() => ({ data: {} })),
        api.get(`/sales-dashboard/targets/unlinked-salespeople?employee_id=${user?.employee_id || ''}`).catch(() => ({ data: { count: 0, unlinked: [] } })),
        api.get(`/scheme-targets/month?year=${year}&month=${month}&employee_id=${user?.employee_id || ''}`).catch(() => ({ data: { rows: [] } })),
      ]);
      setSalespeople(perfRes.data?.salespeople || []);
      setRosterWarnings(perfRes.data?.roster_warnings || []);
      const schemeMap: Record<string, SchemeRow> = {};
      (schemeRes.data?.rows || []).forEach((r: SchemeRow) => { schemeMap[(r.name || '').toUpperCase()] = r; });
      setSchemeRows(schemeMap);
      setSchemeMeta({ last_upload: schemeRes.data?.last_upload, totals: schemeRes.data?.totals, basis: schemeRes.data?.basis });
      // pt.621 — the saved targets come with the roster row itself (attached by employee code). They used to be read from
      // /v2/targets by NAME, which lists a seller under the spelling on the bills ('RAHUL MADHUSOODANAN') — so everyone
      // whose bill spelling differs from the HR name got an empty GP box although the target was saved.
      const targetMap: Record<string, number> = {};
      const gpTargetMap: Record<string, number> = {};
      (perfRes.data?.salespeople || []).forEach((s: Salesperson) => {
        targetMap[s.sales_person] = s.sales_target_amount || 0;
        gpTargetMap[s.sales_person] = s.gp_target_amount || 0;
      });
      setExistingTargets(targetMap);
      setExistingGpTargets(gpTargetMap);
      const sugMap: Record<string, Suggestion> = {};
      (sugRes.data?.suggestions || []).forEach((s: any) => {
        sugMap[s.salesperson] = {
          suggested_target: s.suggested_target || 0,
          avg_sales: s.avg_sales || 0,
          avg_gp_pct: s.avg_gp_pct || 0,
          gp_health: s.gp_health || 'good',
          gp_note: s.gp_note || '',
          trend_arrow: s.trend_arrow || 'flat',
          trend_label: s.trend_label || '',
          history: s.history || [],
        };
      });
      setSuggestions(sugMap);
      setScopeMode(sugRes.data?.scope_mode || 'global');
      // Filter branch summary to user-scoped branches
      const allBranches = (compRes.data?.branches || []) as BranchSummary[];
      let scopedBranches = allBranches;
      const allowedBranchSet = new Set((perfRes.data?.salespeople || []).map((s: Salesperson) => s.branch.toUpperCase()));
      if (allowedBranchSet.size > 0) {
        scopedBranches = allBranches.filter(b => allowedBranchSet.has(b.branch.toUpperCase()));
      }
      setBranchSummary(scopedBranches);
      // Branch-scope for editing = the branches present in the user's roster.
      setEditableBranchKeys(new Set(Array.from(allowedBranchSet).map((b) => canonBranch(String(b)))));
      const unsList = unassignedRes.data?.salespeople || [];
      setUnassigned(unsList);
      // Default: select every unassigned salesperson — director can uncheck the few they don't want
      setSelectedClaim(new Set(unsList.map((s: any) => s.employee_id || s.name)));
      setCanSelfAssign(!!unassignedRes.data?.can_assign);
      setLastEdited(lastEditedRes.data?.rows || {});
      setCoverageSummary(coverageRes.data || {});
      setUnlinked(unlinkedRes.data?.unlinked || []);
      // v213.62 — Do NOT wipe `edits`/`gpEdits` here. `load()` re-fires on
      // Zustand auth refreshes and growth-slider ticks, which used to
      // silently discard the user's Auto-fill input before they could save.
      // We now reset edits only on explicit month/year change via the
      // useEffect below.
    } catch (e) {
      console.log('employee-sales-targets load error', e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [year, month, user?.employee_id, growthPct]);

  // v213.62 — Clear staged edits ONLY when the active month/year flips.
  // Decoupled from `load()` so Auto-fill / Apply-Curve / Growth-Projection
  // edits survive any incidental reload (Zustand store mutation, slider
  // tick, focus refresh).
  useEffect(() => {
    setEdits({});
    setGpEdits({});
    setSchemeEdits({});
    // v213.163 — drop the "pending only" snapshot when the period changes.
    setPendingOnly(false);
    setPendingSnapshot(new Set());
  }, [year, month]);

  useEffect(() => { setLoading(true); load(); }, [load]);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  const handleSave = async () => {
    // GP target + (pt.380) scheme target are editable — Sales target input was removed.
    const dirtyMap: Record<string, { name: string; gp?: number; scheme?: number; branch: string }> = {};
    Object.entries(gpEdits).forEach(([name, raw]) => {
      const gp = parseFloat(raw);
      if (!isNaN(gp) && gp >= 0) {
        const sp = salespeople.find(s => s.sales_person === name);
        dirtyMap[name] = { name, gp, branch: sp?.branch || '' };
      }
    });
    Object.entries(schemeEdits).forEach(([name, raw]) => {
      const sc = raw === '' ? 0 : parseFloat(raw);
      if (!isNaN(sc) && sc >= 0) {
        const sp = salespeople.find(s => s.sales_person === name);
        dirtyMap[name] = { ...(dirtyMap[name] || { name, branch: sp?.branch || '' }), scheme: sc };
      }
    });
    const dirty = Object.values(dirtyMap);

    // Strip rows the user isn't allowed to edit (defense in depth — the UI hides
    // these inputs but a stale state could still slip through).
    const blocked = dirty.filter(d => !canEditBranch(d.branch));
    const editableDirty = dirty.filter(d => canEditBranch(d.branch));

    if (editableDirty.length === 0) {
      setReceipt({ kind: 'info', title: 'Nothing to save', notes: [blocked.length > 0
        ? `All ${blocked.length} edited row(s) are in a branch you don't own. Open the app as the director of that store to edit.`
        : 'Edit at least one GP or Scheme target before saving.'] });
      return;
    }

    const payload = editableDirty.map(x => ({
      employee_name: x.name,
      branch: x.branch,
      month, year,
      target_amount: existingTargets[x.name] || 0,  // keep existing sales (no UI to edit it)
      ...(x.gp !== undefined ? { gp_target_amount: x.gp } : {}),
      ...(x.scheme !== undefined ? { scheme_target_amount: x.scheme } : {}),
    }));

    setSaving(true);
    try {
      const assignedBy = user?.employee_id || 'unknown';
      const res = await api.post(
        `/sales-dashboard/targets/employee/bulk?assigned_by=${encodeURIComponent(assignedBy)}`,
        payload,
      );
      const serverSkipped: string[] = res.data?.skipped_locked || [];
      const closedSkipped: string[] = res.data?.skipped_closed || [];   // pt.484
      // pt.406 — name check from the server: bill spelling differs (auto-mapped by code) / not linked to anyone
      const warns: Array<{ kind: string; name: string; pos_name?: string; code?: string }> = res.data?.warnings || [];
      const unmatched = warns.filter(w => w.kind === 'unmatched');
      // pt.622 — an on-screen receipt with what the server now holds for each person (was: a browser pop-up with counts only)
      type SavedRow = { employee_name: string; branch: string; gp_target_amount: number; gp_was: number; gp_sent: boolean; scheme_target_amount: number; scheme_was: number; scheme_sent: boolean };
      const rows: ReceiptRow[] = ((res.data?.saved || []) as SavedRow[]).map(r => ({
        name: r.employee_name, branch: r.branch,
        ...(r.gp_sent ? { gp: r.gp_target_amount, gpWas: r.gp_was } : {}),
        ...(r.scheme_sent ? { scheme: r.scheme_target_amount, schemeWas: r.scheme_was } : {}),
      }));
      const notes = [
        blocked.length > 0 ? `${blocked.length} row(s) not sent — they are in a branch you don't own.` : '',
        serverSkipped.length > 0 ? `${serverSkipped.length} row(s) not saved — outside your branch scope: ${serverSkipped.slice(0, 4).join(', ')}` : '',
        closedSkipped.length > 0 ? `${closedSkipped.length} row(s) not saved — ${closedSkipped[0].split(': ').slice(1).join(': ')}` : '',
        unmatched.length > 0 ? `${unmatched.length} name(s) not found in Employee Management (saved by name only, will not link to bills): ${unmatched.slice(0, 4).map(w => w.name).join(', ')}` : '',
      ].filter(Boolean);
      const when = formatDateTimeDDMMYYYY(res.data?.saved_at || new Date().toISOString());
      setReceipt(rows.length
        ? { kind: 'saved', title: `Saved — ${rows.length} ${rows.length === 1 ? 'person' : 'people'}`, sub: `${MONTHS_FULL[month-1]} ${year} · ${when}`, rows, notes }
        : { kind: 'info', title: 'Nothing was saved', sub: `${MONTHS_FULL[month-1]} ${year}`, notes });
      // the boxes show the saved amounts at once (the reload below takes a few seconds — the old amount must not flash back)
      setExistingGpTargets(prev => {
        const next = { ...prev };
        rows.forEach(r => { if (r.gp !== undefined) next[r.name] = r.gp; });
        return next;
      });
      setSchemeRows(prev => {
        const next = { ...prev };
        rows.forEach(r => { const k = r.name.toUpperCase(); if (r.scheme !== undefined && next[k]) next[k] = { ...next[k], target: r.scheme }; });
        return next;
      });
      // Clear the just-saved rows so the "edited" badge resets and the saved
      // values flow back from existingGpTargets on reload (load() keeps other staged edits).
      setGpEdits(prev => {
        const next = { ...prev };
        editableDirty.forEach(d => { delete next[d.name]; });
        return next;
      });
      setSchemeEdits(prev => {
        const next = { ...prev };
        editableDirty.forEach(d => { delete next[d.name]; });
        return next;
      });
      await load();
    } catch (e: any) {
      const msg = e?.response?.data?.detail || e?.message || 'Save failed';
      setReceipt({ kind: 'error', title: 'Not saved', sub: 'Nothing was changed — your typed amounts are still on the page.', notes: [String(msg)] });
    } finally {
      setSaving(false);
    }
  };

  const openAudit = async (name: string) => {
    setAuditModalFor(name);
    setAuditEntries([]);
    try {
      const res = await api.get(
        `/sales-dashboard/targets/audit?employee_name=${encodeURIComponent(name)}&limit=50`
      );
      setAuditEntries(res.data?.entries || []);
    } catch (e) {
      console.log('audit fetch error', e);
    }
  };

  const assignToMe = async (entries: Array<{ name: string; employee_id: string }>, confirmLabel: string) => {
    if (!user?.employee_id || !canSelfAssign || entries.length === 0) return;
    if (Platform.OS === 'web') {
      // eslint-disable-next-line no-alert
      const ok = (typeof window !== 'undefined' && window.confirm)
        ? window.confirm(`${confirmLabel}\n\nThis sets you as the primary director for ${entries.length} salesperson(s).`)
        : true;
      if (!ok) return;
    }
    setAssignBusy(entries.length === 1 ? entries[0].name : '__all__');
    try {
      const res = await api.post(
        `/sales-dashboard/targets/assign-director?assigned_by=${encodeURIComponent(user.employee_id)}`,
        {
          employee_ids: entries.map(e => e.employee_id).filter(Boolean),
          employee_names: entries.map(e => e.name),  // fallback if employee_id missing
          director_employee_id: user.employee_id,
        },
      );
      notify('Assigned', `${res.data?.modified || 0} salesperson(s) now report to you.`);
      await load();
    } catch (e: any) {
      const msg = e?.response?.data?.detail || e?.message || 'Assign failed';
      notify('Error', String(msg));
    } finally {
      setAssignBusy(null);
    }
  };

  // Effective GP target for a salesperson (pending edit, else saved). Used by
  // both the coverage chip and the "pending only" filter.
  const effectiveGp = useCallback((spName: string) => {
    const edit = gpEdits[spName];
    const eff = (edit !== undefined && edit !== '') ? parseFloat(edit) : (existingGpTargets[spName] ?? 0);
    return Number.isFinite(eff) ? eff : 0;
  }, [gpEdits, existingGpTargets]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return salespeople
      .filter(s => !q || s.sales_person.toLowerCase().includes(q) || s.branch.toLowerCase().includes(q))
      // v213.237 — branch chip filter (Set-Targets had no way to narrow to one
      // store; users couldn't easily find e.g. all SAFARI MALL staff).
      .filter(s => branchFilter === 'ALL' || (s.branch || '') === branchFilter)
      // v213.163 — when the "N pending" chip is tapped, narrow to the snapshot
      // of staff who had no GP target at toggle-time.
      .filter(s => !pendingOnly || pendingSnapshot.has(s.sales_person))
      // Order by GP (total_profit) desc — Director wants to see the most
      // profitable salespeople at the top when assigning targets. Falls back
      // to sales as tiebreaker.
      .sort((a, b) => ((b.total_profit || 0) - (a.total_profit || 0)) || ((b.total_sales || 0) - (a.total_sales || 0)));
  }, [salespeople, search, branchFilter, pendingOnly, pendingSnapshot]);

  // Distinct branches present in the current roster (for the branch chips).
  const branchOptions = useMemo(() => {
    const set = new Set<string>();
    for (const s of salespeople) { if (s.branch) set.add(s.branch); }
    return Array.from(set).sort();
  }, [salespeople]);

  // Toggle the "show only pending targets" filter. Snapshots the currently
  // missing names on enable so the list stays stable while editing.
  const togglePendingOnly = useCallback(() => {
    setPendingOnly(prev => {
      if (!prev) {
        const snap = new Set<string>();
        for (const sp of salespeople) {
          if (effectiveGp(sp.sales_person) <= 0) snap.add(sp.sales_person);
        }
        setPendingSnapshot(snap);
        return true;
      }
      setPendingSnapshot(new Set());
      return false;
    });
  }, [salespeople, effectiveGp]);

  // v213.161 — "Targets set: X of Y staff" coverage for the selected month.
  // A salesperson counts as "set" when their effective GP target (pending edit,
  // else the saved value) is > 0. Computed over the FULL roster (not the search
  // filter) so the chip always reflects the whole team.
  const targetsCoverage = useMemo(() => {
    let set = 0;
    for (const sp of salespeople) {
      const edit = gpEdits[sp.sales_person];
      const eff = (edit !== undefined && edit !== '') ? parseFloat(edit) : (existingGpTargets[sp.sales_person] ?? 0);
      if (Number.isFinite(eff) && eff > 0) set += 1;
    }
    return { set, total: salespeople.length };
  }, [salespeople, gpEdits, existingGpTargets]);

  // Normalize a branch label so 'Al Barsha', 'AL BARSHA', 'al-barsha' all match.
  // Mirrors backend's `_canon_branch` so the UI editability matches the
  // server-side lock decision exactly. WARNING: keep this in sync with
  // /app/backend/routes/sales_dashboard.py::_canon_branch.
  const BRANCH_ALIASES: Record<string, string[]> = {
    KARAMA: ['ALKARAMA', 'KARAMA'],
    BARSHA: ['ALBARSHA', 'BARSHA'],
    HAMDAN: ['HAMDAN'],
    MUSAFFAH: ['MUSAFFAH', 'MUSSAFAH', 'MUSSAFFAH'],
    MEENABAZAR: ['MEENABAZAR', 'MEENABAZAAR'],
    HO: ['HO', 'HEADOFFICE'],
  };
  const canonBranch = (s?: string) => {
    const key = String(s || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
    if (!key) return '';
    for (const canon of Object.keys(BRANCH_ALIASES)) {
      if (BRANCH_ALIASES[canon].includes(key)) return canon;
    }
    return key;
  };
  // Director's *primary* branch — editing is allowed only for this branch.
  // Other rows are shown read-only with a clear badge so multiple directors
  // sharing a branch don't accidentally overwrite each other.
  const primaryBranchKey = useMemo(() => canonBranch(user?.branch_id), [user?.branch_id]);
  // Roles that bypass the primary-branch lock entirely (HQ-wide editors).
  // v213.55 — HR added per user request: "jiji should be able fix all sales
  // targets of all branches". HR is a head-office role (branch=HO has no
  // sales). Without bypass, HR could only edit HO salespeople — which is
  // an empty set, so the page was unusable.
  const ROLES_BYPASS_LOCK = new Set(['superadmin', 'coo', 'chairman', 'md', 'hr']);
  const bypassLock = ROLES_BYPASS_LOCK.has(userRole);
  // Editing is BRANCH-based (2026-06): a director/manager may edit any staff
  // whose branch is within their scope (the branches in their roster), not just
  // their stationed primary branch. HQ roles bypass entirely.
  const canSaveTargets = FALLBACK_ALLOWED_ROLES.includes(userRole);
  // pt.484 — month rule (mirrors backend `month_edit_block`): current & future months open to every target
  // setter; LAST month only HR / the owner (007) / superadmin; older months closed for everyone.
  const monthRule = useMemo(() => {
    const uae = new Date(Date.now() + (4 * 60 + new Date().getTimezoneOffset()) * 60000);
    const cur = uae.getFullYear() * 12 + (uae.getMonth() + 1);
    const sel = year * 12 + month;
    const prevEditor = userRole === 'hr' || userRole === 'superadmin' || String(user?.employee_id) === '007';
    if (sel >= cur) return { editable: true, kind: 'open' as const, prevEditor };
    if (sel === cur - 1) return { editable: prevEditor, kind: 'previous' as const, prevEditor };
    return { editable: false, kind: 'closed' as const, prevEditor };
  }, [year, month, userRole, user?.employee_id]);
  const canEditBranch = useCallback((branch?: string) => {
    if (!canSaveTargets) return false; // view-only role
    if (!monthRule.editable) return false; // pt.484 — past month
    if (bypassLock) return true;
    if (editableBranchKeys.size === 0) return true; // roster not loaded / no scope yet
    return editableBranchKeys.has(canonBranch(branch));
  }, [canSaveTargets, bypassLock, editableBranchKeys, monthRule.editable]);

  // One-tap copy of the PREVIOUS month's targets into the selected month, grown
  // by the currently-selected Smart-Suggest growth %. Non-destructive (skips
  // staff who already have a target). Persists server-side then reloads.
  const copyPreviousMonth = useCallback(async () => {
    const pm = month > 1 ? month - 1 : 12;
    const py = month > 1 ? year : year - 1;
    const ok = (typeof window !== 'undefined' && window.confirm)
      ? window.confirm(`Copy ${String(pm).padStart(2, '0')}/${py} targets into ${String(month).padStart(2, '0')}/${year}` +
          (growthPct ? ` with +${growthPct}% growth` : '') +
          (copyOverwrite
            ? `?\n\n⚠️ OVERWRITE is ON — every staff member's ${MONTHS_FULL[month - 1]} target will be REPLACED with last month's value.`
            : `?\n\nOnly staff who don't have a ${MONTHS_FULL[month - 1]} target yet will be filled — existing targets are left untouched.`))
      : true;
    if (!ok) return;
    setCopyingPrev(true);
    try {
      const r = await api.post(
        `/sales-dashboard/targets/copy-previous?employee_id=${user?.employee_id || ''}&year=${year}&month=${month}&growth_pct=${growthPct}&overwrite=${copyOverwrite}`
      );
      await load();
      notify('Copied', r.data?.message || `Copied ${r.data?.copied || 0} target(s).`);
    } catch (e: any) {
      notify('Error', e?.response?.data?.detail || e?.message || 'Could not copy targets.');
    } finally {
      setCopyingPrev(false);
    }
  }, [month, year, growthPct, copyOverwrite, user?.employee_id, load]);

  const fmt = (n: number) =>
    new Intl.NumberFormat('en-AE', { maximumFractionDigits: 0 }).format(n || 0);

  if (!user) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.centerFill}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      </SafeAreaView>
    );
  }

  if (!allowed) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.header}>
          <BackButton />
          <Text style={styles.headerTitle}>Set Sales Targets</Text>
        </View>
        <View style={styles.centerFill}>
          <Ionicons name="lock-closed" size={42} color={Colors.textDisabled} />
          <Text style={styles.deniedTitle}>Access Restricted</Text>
          <Text style={styles.deniedSub}>
            Your role is "{userRole || 'unknown'}". Only Directors, COO, MD, Chairman, or SuperAdmin can set targets.
          </Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>Set Salesperson Targets</Text>
          <Text style={styles.headerSub}>Sales & GP visible · Tap input → enter AED → Save</Text>
        </View>
        <TouchableOpacity
          style={styles.auditLogBtn}
          onPress={() => router.push('/director/target-reminder')}
          testID="open-target-reminder-btn"
          data-testid="open-target-reminder-btn"
        >
          <Ionicons name="notifications-outline" size={16} color={Colors.primary} />
          <Text style={styles.auditLogBtnText}>Reminder</Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={styles.auditLogBtn}
          onPress={() => router.push('/director/target-audit-log')}
          testID="open-target-audit-log-btn"
          data-testid="open-target-audit-log-btn"
        >
          <Ionicons name="time-outline" size={16} color={Colors.primary} />
          <Text style={styles.auditLogBtnText}>Audit Log</Text>
        </TouchableOpacity>
      </View>

      {loading ? (
        <View style={styles.centerFill}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      ) : (
        <>
          <ScrollView
            ref={scrollRef}
            onLayout={(e) => { scrollerYRef.current = e.nativeEvent.layout.y; }}
            style={{ flex: 1 }}
            contentContainerStyle={{ padding: 14, paddingBottom: 260 }}
            refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}
            keyboardShouldPersistTaps="handled"
          >
            {/* Eligibility note — explains who appears in this grid */}
            <View style={styles.eligibilityNote} testID="sales-target-eligibility-note">
              <Ionicons name="information-circle-outline" size={16} color="#92400E" style={{ marginTop: 1 }} />
              <Text style={styles.eligibilityNoteText}>
                Only in-store <Text style={styles.eligibilityNoteStrong}>SALES</Text> department/section staff appear here.
                Head-Office staff (IT, Barcoding, Marketing) and Store Directors are excluded.
              </Text>
            </View>

            {/* v213.161 — Targets-set coverage chip */}
            {targetsCoverage.total > 0 && (
              <View style={styles.coverageChip} data-testid="targets-coverage-chip">
                <View style={styles.coverageTextRow}>
                  <Ionicons
                    name={targetsCoverage.set >= targetsCoverage.total ? 'checkmark-circle' : 'ellipse-outline'}
                    size={16}
                    color={targetsCoverage.set >= targetsCoverage.total ? (Colors.success || '#16A34A') : Colors.primary}
                  />
                  <Text style={styles.coverageText} data-testid="targets-coverage-text">
                    Targets set: <Text style={styles.coverageStrong}>{targetsCoverage.set}</Text> of{' '}
                    <Text style={styles.coverageStrong}>{targetsCoverage.total}</Text> staff
                  </Text>
                  {targetsCoverage.set < targetsCoverage.total && (
                    <TouchableOpacity
                      onPress={togglePendingOnly}
                      style={[styles.pendingFilterBtn, pendingOnly && styles.pendingFilterBtnActive]}
                      data-testid="targets-pending-filter"
                      testID="targets-pending-filter"
                    >
                      <Text style={[styles.coverageRemaining, pendingOnly && styles.pendingFilterTextActive]}>
                        {targetsCoverage.total - targetsCoverage.set} pending
                      </Text>
                      <Ionicons
                        name={pendingOnly ? 'close-circle' : 'filter'}
                        size={12}
                        color={pendingOnly ? '#fff' : '#B45309'}
                      />
                    </TouchableOpacity>
                  )}
                </View>
                <View style={styles.coverageBarTrack}>
                  <View
                    style={[
                      styles.coverageBarFill,
                      { width: `${Math.round((targetsCoverage.set / targetsCoverage.total) * 100)}%` },
                      targetsCoverage.set >= targetsCoverage.total && styles.coverageBarFull,
                    ]}
                  />
                </View>
              </View>
            )}

            {/* No-targets-yet banner — directly answers "who set targets & when"
                confusion by showing that the SELECTED month has none, plus the
                most recent months that DO have targets (e.g. "July 2026 — 15"). */}
            {targetsCoverage.total > 0 && targetsCoverage.set === 0 && (
              <View style={styles.noTargetsBanner} data-testid="est-no-targets-banner">
                <Ionicons name="alert-circle" size={17} color="#B45309" style={{ marginTop: 1 }} />
                <View style={{ flex: 1 }}>
                  <Text style={styles.noTargetsTitle}>
                    No GP targets set for {MONTHS_FULL[month - 1]} {year} yet
                  </Text>
                  {coverageSummary.recent_with_targets && coverageSummary.recent_with_targets.length > 0 ? (
                    <Text style={styles.noTargetsSub} data-testid="est-no-targets-recent">
                      Most recent:{' '}
                      {coverageSummary.recent_with_targets
                        .map(r => `${MONTHS_FULL[r.month - 1]} ${r.year} (${r.count} staff)`)
                        .join('  ·  ')}
                    </Text>
                  ) : (
                    <Text style={styles.noTargetsSub}>
                      Enter a GP target on any row below, or use Smart Suggest to auto-fill.
                    </Text>
                  )}
                </View>
              </View>
            )}

            {/* Period picker */}
            <View style={styles.periodBlock}>
              <Text style={styles.sectionLabel}>PERIOD</Text>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.pillRow}>
                {[year-1, year, year+1].map(y => (
                  <TouchableOpacity
                    key={y}
                    style={[styles.pill, year === y && styles.pillActive]}
                    onPress={() => setYear(y)}
                    data-testid={`est-year-${y}`}
                  >
                    <Text style={[styles.pillText, year === y && styles.pillTextActive]}>{y}</Text>
                  </TouchableOpacity>
                ))}
              </ScrollView>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.pillRow}>
                {MONTHS.map((m, i) => (
                  <TouchableOpacity
                    key={m}
                    style={[styles.pill, month === i+1 && styles.pillActive]}
                    onPress={() => setMonth(i+1)}
                    data-testid={`est-month-${i+1}`}
                  >
                    <Text style={[styles.pillText, month === i+1 && styles.pillTextActive]}>{m}</Text>
                  </TouchableOpacity>
                ))}
              </ScrollView>
              {/* pt.484 — past-month notice */}
              {monthRule.kind !== 'open' && canSaveTargets && (
                <View style={[styles.monthRuleBanner, monthRule.editable ? styles.monthRuleOk : styles.monthRuleLocked]} testID="est-month-rule">
                  <Ionicons name={monthRule.editable ? 'shield-checkmark-outline' : 'lock-closed-outline'} size={16} color={monthRule.editable ? '#92400E' : '#991B1B'} />
                  <Text style={[styles.monthRuleText, { color: monthRule.editable ? '#92400E' : '#991B1B' }]}>
                    {monthRule.kind === 'previous'
                      ? (monthRule.editable
                        ? `Last month (${MONTHS[month - 1]} ${year}) — you may correct these targets as HR / owner. Every change is audited.`
                        : `Last month (${MONTHS[month - 1]} ${year}) is locked — only HR or the owner (007) can change it. Ask HR if a correction is needed.`)
                      : `${MONTHS[month - 1]} ${year} is closed — targets older than last month cannot be changed by anyone.`}
                  </Text>
                </View>
              )}
            </View>

            {/* Suggestion bar — auto-fill all empty targets from last 3 months × growth */}
            <View style={styles.sugBar}>
              <View style={styles.sugHeaderRow}>
                <Ionicons name="sparkles" size={14} color={Colors.primary} />
                <View style={{ flex: 1 }}>
                  <Text style={styles.sugLabel}>SMART SUGGEST</Text>
                  <Text style={styles.sugHelper}>Avg of last 3 months × {growthPct}% growth</Text>
                </View>
                <TouchableOpacity
                  style={styles.copyLastBtn}
                  onPress={copyPreviousMonth}
                  disabled={copyingPrev}
                  testID="est-copy-last-month-btn"
                  data-testid="est-copy-last-month-btn"
                >
                  {copyingPrev
                    ? <ActivityIndicator size="small" color={Colors.primary} />
                    : <><Ionicons name="copy-outline" size={13} color={Colors.primary} /><Text style={styles.copyLastText}>Copy last mo.</Text></>}
                </TouchableOpacity>
                <TouchableOpacity
                  style={styles.applyAllBtn}
                  onPress={() => {
                    const next: Record<string, string> = { ...edits };
                    let count = 0;
                    Object.entries(suggestions).forEach(([name, sug]) => {
                      if (!sug?.suggested_target || sug.suggested_target <= 0) return;
                      // Skip rows the user can't edit (other-branch / view-only)
                      const sp = salespeople.find(s => s.sales_person === name);
                      if (!canEditBranch(sp?.branch)) return;
                      const cur = next[name] !== undefined ? next[name] : (existingTargets[name] || '');
                      if (!cur || parseFloat(String(cur)) === 0) {
                        next[name] = String(Math.round(sug.suggested_target));
                        count++;
                      }
                    });
                    setEdits(next);
                    if (count > 0) {
                      const lossCount = Object.values(suggestions).filter(s => s.gp_health === 'loss').length;
                      const lowCount = Object.values(suggestions).filter(s => s.gp_health === 'low').length;
                      const warning = lossCount + lowCount > 0
                        ? `\n\n⚠️ ${lossCount} loss-making + ${lowCount} low-GP salespeople flagged.`
                        : '';
                      notify('Auto-Filled', `Applied to ${count} salespeople. Review and Save.${warning}`);
                    } else {
                      notify('Already Filled', 'All targets already set. Use ✨ on rows to override.');
                    }
                  }}
                  data-testid="est-apply-all-btn"
                >
                  <Text style={styles.applyAllText}>Apply All</Text>
                </TouchableOpacity>
              </View>
              <View style={styles.growthPills}>
                {[0, 5, 10, 15, 20].map(g => (
                  <TouchableOpacity
                    key={g}
                    style={[styles.growthPill, growthPct === g && styles.growthPillActive]}
                    onPress={() => setGrowthPct(g)}
                    data-testid={`est-growth-${g}`}
                  >
                    <Text style={[styles.growthText, growthPct === g && styles.growthTextActive]}>+{g}%</Text>
                  </TouchableOpacity>
                ))}
                <TouchableOpacity
                  style={[styles.overwritePill, copyOverwrite && styles.overwritePillActive]}
                  onPress={() => setCopyOverwrite(v => !v)}
                  testID="est-copy-overwrite-toggle"
                  data-testid="est-copy-overwrite-toggle"
                >
                  <Ionicons
                    name={copyOverwrite ? 'checkbox' : 'square-outline'}
                    size={12}
                    color={copyOverwrite ? '#B91C1C' : Colors.textSecondary}
                  />
                  <Text style={[styles.overwriteText, copyOverwrite && styles.overwriteTextActive]}>Overwrite existing</Text>
                </TouchableOpacity>
              </View>
            </View>

            {/* View-only roles (e.g. branch managers) — clear they cannot edit. */}
            {!canSaveTargets && (
              <View style={styles.primaryBranchBanner} data-testid="view-only-banner">
                <Ionicons name="eye-outline" size={14} color="#1E40AF" />
                <Text style={styles.primaryBranchText}>
                  <Text style={styles.primaryBranchStrong}>View only.</Text> You can view your branch's
                  salesperson targets. Targets are set by your branch <Text style={styles.primaryBranchStrong}>Director</Text>.
                </Text>
              </View>
            )}

            {/* Branch-scope banner — clarifies which branch(es) this
                director/manager can set targets for. */}
            {canSaveTargets && !bypassLock && editableBranchKeys.size > 0 && (
              <View style={styles.primaryBranchBanner} data-testid="primary-branch-banner">
                <Ionicons name="business-outline" size={14} color="#1E40AF" />
                <Text style={styles.primaryBranchText}>
                  You can set targets for staff in your branch{editableBranchKeys.size > 1 ? 'es' : ''}: <Text style={styles.primaryBranchStrong}>{branchSummary.map(b => b.branch.toUpperCase()).join(', ') || Array.from(editableBranchKeys).join(', ')}</Text>.
                </Text>
              </View>
            )}

            {/* pt.488 — Opening pack: store Target-sheet GP shared by role when no staff GP target exists yet */}
            {canSaveTargets && monthRule.editable && (
              <OpeningPackCard
                employeeId={user?.employee_id || ''}
                year={year}
                month={month}
                canEdit={(b) => canEditBranch(b)}
                onPrefill={(b: string, staff: PackStaff[]) => {
                  setGpEdits(prev => {
                    const next = { ...prev };
                    staff.forEach(st => { next[st.sales_person] = String(st.proposed_gp); });
                    return next;
                  });
                  const hit = salespeople.find(sp => canonBranch(sp.branch) === canonBranch(b));
                  if (hit) setBranchFilter(hit.branch);
                }}
              />
            )}

            {/* Branch summary chips — scoped to user's branches */}
            {branchSummary.length > 0 && (
              <View style={styles.branchChips}>
                <Text style={styles.branchChipsTitle}>YOUR BRANCH MTD GOALS</Text>
                {branchSummary.map(b => (
                  <View key={b.branch} style={styles.branchChip} data-testid={`est-branch-${b.branch}`}>
                    <View style={styles.bcHead}>
                      <Text style={[styles.bcBranch, { flex: 1 }]}>{b.branch.toUpperCase()}</Text>
                      {canEditBranch(b.branch) && (
                        <TouchableOpacity onPress={() => setSplitBranch(b.branch.toUpperCase())} style={styles.bcSplitBtn}
                          testID={`est-split-${b.branch.replace(/\s+/g, '-')}`} data-testid={`est-split-${b.branch.replace(/\s+/g, '-')}`}>
                          <Ionicons name="sparkles" size={11} color="#fff" />
                          <Text style={styles.bcSplitTxt}>Split sales target</Text>
                        </TouchableOpacity>
                      )}
                    </View>
                    <View style={styles.bcMetrics}>
                      <View style={styles.bcMetric}>
                        <Text style={styles.bcLabel}>Sales</Text>
                        <Text style={styles.bcVal}>AED {fmt(b.mtd.sales.actual)} / {fmt(b.mtd.sales.target)}</Text>
                        <Text style={[styles.bcPct, { color: b.mtd.sales.achievement_pct >= 95 ? '#16A34A' : b.mtd.sales.achievement_pct >= 70 ? '#F59E0B' : '#DC2626' }]}>
                          {b.mtd.sales.achievement_pct}%
                        </Text>
                      </View>
                      <View style={styles.bcMetric}>
                        <Text style={styles.bcLabel}>GP</Text>
                        <Text style={styles.bcVal}>AED {fmt(b.mtd.gp.actual)} / {fmt(b.mtd.gp.target)}</Text>
                        <Text style={[styles.bcPct, { color: b.mtd.gp.achievement_pct >= 95 ? '#16A34A' : b.mtd.gp.achievement_pct >= 70 ? '#F59E0B' : '#DC2626' }]}>
                          {b.mtd.gp.achievement_pct}%
                        </Text>
                      </View>
                    </View>
                  </View>
                ))}
              </View>
            )}

            {/* pt.279 — Roster sanity: HO / non-sales people forced onto this roster by the HR override */}
            {rosterWarnings.length > 0 && (
              <View testID="est-roster-warning-banner" style={{ backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FCD34D', borderRadius: 12, padding: 12, marginBottom: 12 }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                  <Ionicons name="alert-circle-outline" size={16} color="#B45309" />
                  <Text style={{ flex: 1, fontWeight: '800', color: '#92400E', fontSize: 13 }}>
                    {rosterWarnings.length} non-sales {rosterWarnings.length === 1 ? 'person is' : 'people are'} on this roster via “Always include in Sales Targets”
                  </Text>
                </View>
                <Text style={{ color: '#78350F', fontSize: 11, marginTop: 4, lineHeight: 16 }}>
                  They only appear because HR ticked the override. If that is a mistake, untick it in Employee Management → Edit Employee → Sales Target.
                </Text>
                <View style={{ marginTop: 8, gap: 4 }}>
                  {rosterWarnings.slice(0, 6).map((w, i) => (
                    <Text key={i} testID={`est-roster-warning-${w.employee_id || i}`} style={{ fontSize: 12, color: '#92400E' }}>
                      • {w.sales_person}{w.employee_id ? ` (${w.employee_id})` : ''} <Text style={{ color: '#B45309' }}>· {w.branch} · {w.reason}</Text>
                    </Text>
                  ))}
                  {rosterWarnings.length > 6 && <Text style={{ fontSize: 11, color: '#B45309' }}>+{rosterWarnings.length - 6} more…</Text>}
                </View>
              </View>
            )}

            {/* pt.176 — Unlinked salesperson warning (phantom rows not tied to an employee) */}
            {unlinked.length > 0 && (
              <View testID="est-unlinked-banner" style={{ backgroundColor: '#FEF2F2', borderWidth: 1, borderColor: '#FCA5A5', borderRadius: 12, padding: 12, marginBottom: 12 }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                  <Ionicons name="warning-outline" size={16} color="#B91C1C" />
                  <Text style={{ flex: 1, fontWeight: '800', color: '#B91C1C', fontSize: 13 }}>
                    {unlinked.length} sales name{unlinked.length === 1 ? '' : 's'} not linked to an employee
                  </Text>
                </View>
                <Text style={{ color: '#7F1D1D', fontSize: 11, marginTop: 4, lineHeight: 16 }}>
                  Their sales show as a separate row instead of under the right person. Ask an admin to link {unlinked.length === 1 ? 'it' : 'them'} in Salesperson-Linking.
                </Text>
                <View style={{ marginTop: 8, gap: 4 }}>
                  {unlinked.slice(0, 6).map((u, i) => (
                    <Text key={i} testID={`est-unlinked-row-${i}`} style={{ fontSize: 12, color: '#991B1B' }}>
                      • {u.sales_name} <Text style={{ color: '#B91C1C' }}>({u.branch} · {u.invoices} bill{u.invoices === 1 ? '' : 's'})</Text>
                    </Text>
                  ))}
                  {unlinked.length > 6 && (
                    <Text style={{ fontSize: 11, color: '#B91C1C' }}>+{unlinked.length - 6} more…</Text>
                  )}
                </View>
              </View>
            )}

            {/* pt.622 — bill names matched only by a guess: one tap saves the link (007 / Jiji / SuperAdmin) */}
            <NameMismatchCard onLinked={load} />

            {/* Unassigned salespeople banner */}
            {unassigned.length > 0 && (
              <View style={styles.unassignedBanner} testID="est-unassigned-banner">
                <TouchableOpacity
                  onPress={() => setUnassignedExpanded(v => !v)}
                  style={styles.unassignedHeader}
                  activeOpacity={0.7}
                  data-testid="est-unassigned-toggle"
                  testID="est-unassigned-toggle"
                >
                  <Ionicons name="person-add-outline" size={16} color="#92400E" />
                  <View style={{ flex: 1 }}>
                    <Text style={styles.unassignedTitle}>
                      {unassigned.length} unassigned salesperson{unassigned.length === 1 ? '' : 's'}
                    </Text>
                    <Text style={styles.unassignedHelper}>
                      {canSelfAssign
                        ? unassignedExpanded
                          ? `Tap rows to uncheck, then claim only the ones you want.`
                          : 'No primary director set — tap to review & claim selectively.'
                        : 'Assign each salesperson to a director in Employee Management for clean ownership.'}
                    </Text>
                  </View>
                  {canSelfAssign && (() => {
                    const count = selectedClaim.size;
                    const label = count === unassigned.length
                      ? 'Claim All'
                      : count === 0
                      ? 'Pick rows'
                      : `Claim ${count}`;
                    const disabled = count === 0 || assignBusy === '__all__';
                    return (
                      <TouchableOpacity
                        onPress={() => {
                          const picks = unassigned.filter(s => selectedClaim.has(s.employee_id || s.name));
                          if (picks.length === 0) return;
                          assignToMe(
                            picks.map(s => ({ name: s.name, employee_id: s.employee_id })),
                            picks.length === unassigned.length
                              ? `Claim all ${picks.length} salesperson(s)?`
                              : `Claim ${picks.length} selected salesperson(s)?`
                          );
                        }}
                        style={[styles.claimAllBtn, disabled && styles.claimAllBtnDisabled]}
                        disabled={disabled}
                        data-testid="est-claim-all-btn"
                        testID="est-claim-all-btn"
                      >
                        {assignBusy === '__all__' ? (
                          <ActivityIndicator size="small" color="#fff" />
                        ) : (
                          <Text style={styles.claimAllText}>{label}</Text>
                        )}
                      </TouchableOpacity>
                    );
                  })()}
                  <Ionicons
                    name={unassignedExpanded ? 'chevron-up' : 'chevron-down'}
                    size={16}
                    color="#92400E"
                  />
                </TouchableOpacity>

                {unassignedExpanded && (() => {
                  const branches = Array.from(new Set(unassigned.map(s => (s.branch || '').toUpperCase()))).filter(Boolean).sort();
                  const visible = unassignedBranchFilter === 'all'
                    ? unassigned
                    : unassigned.filter(s => (s.branch || '').toUpperCase() === unassignedBranchFilter);
                  const visibleKeys = visible.map(s => s.employee_id || s.name);
                  const allVisibleSelected = visibleKeys.length > 0 && visibleKeys.every(k => selectedClaim.has(k));
                  return (
                    <View style={styles.unassignedList}>
                      {/* Branch filter chips */}
                      {branches.length > 1 && (
                        <ScrollView
                          horizontal
                          showsHorizontalScrollIndicator={false}
                          contentContainerStyle={styles.branchFilterRow}
                        >
                          <TouchableOpacity
                            onPress={() => setUnassignedBranchFilter('all')}
                            style={[styles.branchFilterChip, unassignedBranchFilter === 'all' && styles.branchFilterChipActive]}
                            data-testid="est-branch-filter-all"
                            testID="est-branch-filter-all"
                          >
                            <Text style={[styles.branchFilterText, unassignedBranchFilter === 'all' && styles.branchFilterTextActive]}>
                              All · {unassigned.length}
                            </Text>
                          </TouchableOpacity>
                          {branches.map(b => {
                            const count = unassigned.filter(s => (s.branch || '').toUpperCase() === b).length;
                            const active = unassignedBranchFilter === b;
                            return (
                              <TouchableOpacity
                                key={b}
                                onPress={() => setUnassignedBranchFilter(b)}
                                style={[styles.branchFilterChip, active && styles.branchFilterChipActive]}
                                data-testid={`est-branch-filter-${b}`}
                                testID={`est-branch-filter-${b}`}
                              >
                                <Text style={[styles.branchFilterText, active && styles.branchFilterTextActive]}>
                                  {b} · {count}
                                </Text>
                              </TouchableOpacity>
                            );
                          })}
                        </ScrollView>
                      )}

                      {canSelfAssign && (
                        <View style={styles.selectAllRow}>
                          <TouchableOpacity
                            onPress={() => {
                              setSelectedClaim(prev => {
                                const next = new Set(prev);
                                if (allVisibleSelected) {
                                  // Uncheck only the currently visible ones
                                  visibleKeys.forEach(k => next.delete(k));
                                } else {
                                  visibleKeys.forEach(k => next.add(k));
                                }
                                return next;
                              });
                            }}
                            style={styles.selectAllBtn}
                            data-testid="est-select-toggle-all"
                            testID="est-select-toggle-all"
                          >
                            <Ionicons
                              name={allVisibleSelected ? 'checkbox' : visibleKeys.some(k => selectedClaim.has(k)) ? 'remove-circle' : 'square-outline'}
                              size={16}
                              color="#92400E"
                            />
                            <Text style={styles.selectAllText}>
                              {allVisibleSelected ? 'Deselect visible' : 'Select visible'}
                            </Text>
                          </TouchableOpacity>
                          <Text style={styles.selectCountText}>
                            {selectedClaim.size} / {unassigned.length} selected
                          </Text>
                        </View>
                      )}
                      {visible.length === 0 ? (
                        <View style={{ padding: 16, alignItems: 'center' }}>
                          <Text style={styles.unassignedMeta}>No salespeople in {unassignedBranchFilter}.</Text>
                        </View>
                      ) : visible.map(sp => {
                        const key = sp.employee_id || sp.name;
                        const checked = selectedClaim.has(key);
                        return (
                          <TouchableOpacity
                            key={sp.name}
                            activeOpacity={canSelfAssign ? 0.6 : 1}
                            onPress={() => {
                              if (!canSelfAssign) return;
                              setSelectedClaim(prev => {
                                const next = new Set(prev);
                                if (next.has(key)) next.delete(key); else next.add(key);
                                return next;
                              });
                            }}
                            style={styles.unassignedRow}
                            data-testid={`est-unassigned-row-${sp.name}`}
                            testID={`est-unassigned-row-${sp.name}`}
                          >
                            {canSelfAssign && (
                              <Ionicons
                                name={checked ? 'checkbox' : 'square-outline'}
                                size={18}
                                color={checked ? '#92400E' : '#A8A29E'}
                              />
                            )}
                            <View style={{ flex: 1 }}>
                              <Text style={styles.unassignedName} numberOfLines={1}>{sp.name}</Text>
                              <Text style={styles.unassignedMeta}>
                                {(sp.branch || '').toUpperCase()} · {sp.designation || '—'}
                              </Text>
                            </View>
                            {canSelfAssign && (
                              <TouchableOpacity
                                onPress={() => assignToMe([{ name: sp.name, employee_id: sp.employee_id }], `Claim ${sp.name}?`)}
                                style={styles.claimRowBtn}
                                disabled={assignBusy === sp.name}
                                data-testid={`est-claim-${sp.name}`}
                                testID={`est-claim-${sp.name}`}
                              >
                                {assignBusy === sp.name ? (
                                  <ActivityIndicator size="small" color="#92400E" />
                                ) : (
                                  <Text style={styles.claimRowText}>Just this</Text>
                                )}
                              </TouchableOpacity>
                            )}
                          </TouchableOpacity>
                        );
                      })}
                    </View>
                  );
                })()}
              </View>
            )}

            {/* Scope mode banner */}
            <View style={[styles.scopeBanner, scopeMode !== 'global' ? styles.scopeOk : styles.scopeWarn]}>
              <Ionicons
                name={scopeMode !== 'global' ? 'shield-checkmark' : 'information-circle'}
                size={13}
                color={scopeMode !== 'global' ? '#16A34A' : '#F59E0B'}
              />
              <Text style={[styles.scopeText, { color: scopeMode !== 'global' ? '#16A34A' : '#92400E' }]} testID="est-scope-text">
                {scopeMode !== 'global'
                  ? `Your stores: everyone posted at ${branchSummary.map(b => b.branch.toUpperCase()).join(', ') || 'your branches'} — plus anyone who reports to you.`
                  : `Global access (admin role).`}
              </Text>
            </View>

            {/* Search */}
            <View style={styles.searchBox}>
              <Ionicons name="search" size={16} color={Colors.textSecondary} />
              <TextInput
                style={styles.searchInput}
                placeholder="Search salesperson or branch…"
                placeholderTextColor={Colors.textDisabled}
                value={search}
                onChangeText={setSearch}
                testID="est-search"
              />
              {!!search && (
                <TouchableOpacity onPress={() => setSearch('')}>
                  <Ionicons name="close-circle" size={18} color={Colors.textDisabled} />
                </TouchableOpacity>
              )}
            </View>

            {/* v213.237 — branch filter chips */}
            {branchOptions.length > 1 && (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                style={{ marginBottom: 10 }}
                contentContainerStyle={{ paddingRight: 8 }}
              >
                {['ALL', ...branchOptions].map(b => {
                  const active = branchFilter === b;
                  return (
                    <TouchableOpacity
                      key={b}
                      onPress={() => setBranchFilter(b)}
                      testID={`est-branch-chip-${b.replace(/\s+/g, '-').toLowerCase()}`}
                      style={{
                        paddingVertical: 6, paddingHorizontal: 14, borderRadius: 999,
                        borderWidth: 1, marginRight: 8,
                        borderColor: active ? Colors.primary : (Colors.border || '#E5E7EB'),
                        backgroundColor: active ? Colors.primary : 'transparent',
                      }}
                    >
                      <Text style={{ fontSize: 13, fontWeight: '600', color: active ? '#fff' : Colors.textSecondary }}>
                        {b === 'ALL' ? 'All branches' : b}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </ScrollView>
            )}

            {/* Header strip — now reflects the stacked row layout
                (name on its own line, metrics below). */}
            <View style={styles.tableHead}>
              <Text style={[styles.thMetric]}>Sales</Text>
              <Text style={[styles.thMetric]}>GP</Text>
              <Text style={[styles.thMetric, { textAlign: 'right' }]}>GP Target</Text>
            </View>
            {schemeMeta.last_upload ? (
              <View style={styles.schemeMetaRow} testID="est-scheme-meta" data-testid="est-scheme-meta">
                <Ionicons name="wallet-outline" size={11} color="#9D174D" />
                <Text style={styles.schemeMetaText} numberOfLines={2}>
                  Schemes: AED {fmt(schemeMeta.totals?.actual || 0)} · {schemeMeta.totals?.count || 0} joined
                  {schemeMeta.totals?.pending_count ? ` · ${schemeMeta.totals.pending_count} pending` : ''}
                  {schemeMeta.totals?.withdrawn_count ? ` · ${schemeMeta.totals.withdrawn_count} withdrawn` : ''}
                  {schemeMeta.totals?.closed_count ? ` · ${schemeMeta.totals.closed_count} closed (fund transfer)` : ''}
                  {' '}· report {schemeMeta.last_upload.report_as_of ? formatDateDDMMYYYY(schemeMeta.last_upload.report_as_of) : ''}
                </Text>
              </View>
            ) : null}

            {filtered.length === 0 && (
              <View style={styles.emptyBox}>
                <Text style={styles.emptyText}>No salespeople found for {MONTHS_FULL[month-1]} {year}.</Text>
              </View>
            )}

            {filtered.map(sp => {
              const existingGp = existingGpTargets[sp.sales_person] ?? 0;
              const editGpVal = gpEdits[sp.sales_person];
              const gpTarget = editGpVal !== undefined ? parseFloat(editGpVal) || 0 : existingGp;
              // Achievement % is GP-actual vs GP-target (the user's target metric)
              const pct = gpTarget > 0 ? Math.round((sp.total_profit / gpTarget) * 100) : 0;
              const tone = pct >= 95 ? '#16A34A' : pct >= 70 ? '#F59E0B' : '#DC2626';
              const isGpDirty = editGpVal !== undefined && editGpVal !== String(existingGp);
              const isDirty = isGpDirty;
              const sug = suggestions[sp.sales_person];
              const isLoss = sug?.gp_health === 'loss';
              const isLow = sug?.gp_health === 'low';
              const isWatch = sug?.gp_health === 'watch';
              const healthColor = isLoss ? '#DC2626' : isLow ? '#F59E0B' : isWatch ? '#FBBF24' : '#16A34A';
              const editable = canEditBranch(sp.branch);

              return (
                <View
                  key={sp.sales_person}
                  onLayout={(e) => { rowOffsets[sp.sales_person] = e.nativeEvent.layout.y; }}
                  style={[
                    styles.row,
                    isDirty && styles.rowDirty,
                    isLoss && styles.rowLoss,
                    (isLow || isWatch) && !isLoss && !isDirty && styles.rowWatch,
                    !editable && styles.rowReadOnly,
                  ]}
                  data-testid={`est-row-${sp.sales_person}`}
                >
                  {sug?.gp_note ? (
                    <View style={[styles.healthBanner, { backgroundColor: isLoss ? '#FEE2E2' : '#FEF3C7' }]}>
                      <Ionicons
                        name={isLoss ? 'alert-circle' : 'warning'}
                        size={12}
                        color={healthColor}
                      />
                      <Text style={[styles.healthBannerText, { color: healthColor }]} numberOfLines={1}>
                        {sug.gp_note}
                      </Text>
                    </View>
                  ) : null}
                  <View style={styles.rowMain}>
                    {/* Top: name + history + view-only on its own line so long
                        names like "SHIBIN MOYIN NELLIKUNNUMMAL" wrap cleanly. */}
                    <View style={styles.rowTop}>
                      <Text style={styles.rowName} numberOfLines={2}>{sp.sales_person}</Text>
                      {!editable && (
                        <View style={styles.viewOnlyPill} data-testid={`est-viewonly-${sp.sales_person}`}>
                          <Ionicons name="eye-outline" size={9} color="#6B7280" />
                          <Text style={styles.viewOnlyPillText}>VIEW ONLY</Text>
                        </View>
                      )}
                      <TouchableOpacity
                        onPress={() => openAudit(sp.sales_person)}
                        style={styles.histBtn}
                        hitSlop={10}
                        data-testid={`est-history-${sp.sales_person}`}
                      >
                        <Ionicons name="time-outline" size={13} color={Colors.textSecondary} />
                      </TouchableOpacity>
                    </View>
                    <View style={styles.estBranchLine}>
                      <Text style={styles.rowBranch} numberOfLines={1}>{sp.branch}</Text>
                      {sp.branch_mismatch && !!sp.hr_branch && (
                        <View style={styles.estMismatchBadge} testID={`est-mismatch-${sp.sales_person}`} data-testid={`est-mismatch-${sp.sales_person}`}>
                          <Ionicons name="swap-horizontal" size={9} color="#92400E" />
                          <Text style={styles.estMismatchText} numberOfLines={1}>HR: {sp.hr_branch}</Text>
                        </View>
                      )}
                    </View>
                    {(sp.promo_adjustment || 0) > 0 && (
                      <View style={styles.estPromoBadge} testID={`est-promo-${sp.sales_person}`} data-testid={`est-promo-${sp.sales_person}`}>
                        <Ionicons name="pricetag" size={9} color="#0F766E" />
                        <Text style={styles.estPromoText} numberOfLines={1}>+AED {fmt(sp.promo_adjustment || 0)} promo added back · true GP {fmt(sp.true_gp || 0)}</Text>
                      </View>
                    )}

                    {/* Bottom: 3-column metric strip — full width, no name competing. */}
                    <View style={styles.rowMetrics}>
                      <View style={styles.numCol}>
                        <Text style={styles.numActual}>{fmt(sp.total_sales)}</Text>
                        <Text style={styles.numLabel}>SALES</Text>
                        {(existingTargets[sp.sales_person] || 0) > 0 && (
                          <Text style={styles.numLabel} numberOfLines={1} testID={`est-sales-target-${sp.sales_person}`}>of {fmt(existingTargets[sp.sales_person])}</Text>
                        )}
                      </View>
                      <View style={styles.numCol}>
                        <Text style={[styles.numActual, { color: sp.total_profit < 0 ? '#DC2626' : '#16A34A' }]}>
                          {fmt(sp.total_profit)}
                        </Text>
                        <Text style={styles.numLabel}>GP</Text>
                      </View>
                      <View style={styles.gpInputCol}>
                        {editable ? (
                          <TextInput
                            style={[styles.targetInputSm, styles.gpInputBg, isGpDirty && styles.targetInputDirty]}
                            keyboardType="numeric"
                            inputMode="numeric"
                            placeholder={existingGp > 0 ? String(Math.round(existingGp)) : 'GP Target'}
                            placeholderTextColor={Colors.textDisabled}
                            value={editGpVal !== undefined ? editGpVal : (existingGp > 0 ? String(Math.round(existingGp)) : '')}
                            onChangeText={(v) => {
                              // Strip non-digits — web keyboardType doesn't enforce it.
                              const clean = String(v).replace(/[^0-9]/g, '');
                              setGpEdits(prev => ({ ...prev, [sp.sales_person]: clean }));
                            }}
                            testID={`est-gp-input-${sp.sales_person}`} data-testid={`est-gp-input-${sp.sales_person}`}
                          />
                        ) : (
                          <View style={styles.targetReadOnly} data-testid={`est-gp-readonly-${sp.sales_person}`}>
                            <Text style={styles.targetReadOnlyText}>
                              {existingGp > 0 ? fmt(Math.round(existingGp)) : '—'}
                            </Text>
                          </View>
                        )}
                        {editable && !!sug?.suggested_target && (
                          <TouchableOpacity
                            onPress={() => {
                              // Suggest GP target = avg sales × historical GP% (approx)
                              const suggGp = Math.round(sug.suggested_target * (sug.avg_gp_pct / 100));
                              setGpEdits(prev => ({ ...prev, [sp.sales_person]: String(suggGp) }));
                            }}
                            style={styles.suggestBtn}
                            data-testid={`est-suggest-${sp.sales_person}`}
                          >
                            <Ionicons name="sparkles" size={10} color={Colors.primary} />
                            <Text style={styles.suggestBtnText}>
                              {fmt(Math.round(sug.suggested_target * (sug.avg_gp_pct / 100)))}
                            </Text>
                            <View style={[styles.gpDot, { backgroundColor: healthColor }]} />
                          </TouchableOpacity>
                        )}
                      </View>
                    </View>
                    {/* pt.380 — Scheme line: actual instalment value joined this month vs the scheme target (AED). */}
                    {(() => {
                      const sr = schemeRows[sp.sales_person.toUpperCase()];
                      const existingSc = sr?.target ?? 0;
                      const editScVal = schemeEdits[sp.sales_person];
                      const scTarget = editScVal !== undefined ? (parseFloat(editScVal) || 0) : existingSc;
                      const scActual = sr?.actual ?? 0;
                      const scPct = scTarget > 0 ? Math.round((scActual / scTarget) * 100) : 0;
                      const scTone = scPct >= 95 ? '#16A34A' : scPct >= 70 ? '#F59E0B' : '#DC2626';
                      const isScDirty = editScVal !== undefined && editScVal !== String(existingSc > 0 ? Math.round(existingSc) : '');
                      if (!editable && !sr && existingSc <= 0) return null;
                      return (
                        <View style={[styles.schemeRow, isScDirty && styles.schemeRowDirty]} testID={`est-scheme-row-${sp.sales_person}`} data-testid={`est-scheme-row-${sp.sales_person}`}>
                          <View style={{ flex: 1 }}>
                            <Text style={styles.schemeLabel}>SCHEMES</Text>
                            <Text style={styles.schemeActual} testID={`est-scheme-actual-${sp.sales_person}`} data-testid={`est-scheme-actual-${sp.sales_person}`}>
                              AED {fmt(scActual)}
                              <Text style={styles.schemeSub}> · {sr?.count ?? 0} joined{sr?.pending_count ? ` · ${sr.pending_count} pending` : ''}{sr?.withdrawn_count ? ` · ${sr.withdrawn_count} withdrawn` : ''}{sr?.closed_count ? ` · ${sr.closed_count} closed` : ''}</Text>
                            </Text>
                            {scTarget > 0 && (
                              <View style={styles.schemeProgRow}>
                                <View style={styles.progBarBg}>
                                  <View style={[styles.progBarFill, { width: `${Math.min(scPct, 100)}%`, backgroundColor: scTone }]} />
                                </View>
                                <Text style={[styles.progBarPct, { color: scTone }]} testID={`est-scheme-pct-${sp.sales_person}`} data-testid={`est-scheme-pct-${sp.sales_person}`}>{scPct}%</Text>
                              </View>
                            )}
                          </View>
                          <View style={styles.gpInputCol}>
                            {editable ? (
                              <TextInput
                                style={[styles.targetInputSm, styles.schemeInputBg, isScDirty && styles.targetInputDirty]}
                                keyboardType="numeric"
                                inputMode="numeric"
                                placeholder="Scheme Tgt"
                                placeholderTextColor={Colors.textDisabled}
                                value={editScVal !== undefined ? editScVal : (existingSc > 0 ? String(Math.round(existingSc)) : '')}
                                onChangeText={(v) => {
                                  const clean = String(v).replace(/[^0-9]/g, '');
                                  setSchemeEdits(prev => ({ ...prev, [sp.sales_person]: clean }));
                                }}
                                testID={`est-scheme-input-${sp.sales_person}`} data-testid={`est-scheme-input-${sp.sales_person}`}
                              />
                            ) : (
                              <View style={styles.targetReadOnly} testID={`est-scheme-readonly-${sp.sales_person}`} data-testid={`est-scheme-readonly-${sp.sales_person}`}>
                                <Text style={styles.targetReadOnlyText}>{existingSc > 0 ? fmt(Math.round(existingSc)) : '—'}</Text>
                              </View>
                            )}
                            {editable && (sr?.suggested || 0) > 0 && existingSc <= 0 && editScVal === undefined && (
                              <TouchableOpacity
                                onPress={() => setSchemeEdits(prev => ({ ...prev, [sp.sales_person]: String(Math.round(sr!.suggested)) }))}
                                style={styles.suggestBtn}
                                testID={`est-scheme-suggest-${sp.sales_person}`} data-testid={`est-scheme-suggest-${sp.sales_person}`}
                              >
                                <Ionicons name="sparkles" size={10} color="#9D174D" />
                                <Text style={[styles.suggestBtnText, { color: '#9D174D' }]}>{fmt(Math.round(sr!.suggested))}</Text>
                              </TouchableOpacity>
                            )}
                          </View>
                        </View>
                      );
                    })()}
                  </View>
                  {(sug?.history && sug.history.length > 0) || gpTarget > 0 ? (
                    <View style={styles.trendRow}>
                      {sug?.history && sug.history.length > 0 && (
                        <View style={styles.sparkBox}>
                          <Text style={styles.sparkLabel}>Trend</Text>
                          {sug.history.map((h, i) => {
                            const ach = h.achievement_pct;
                            const hasTarget = h.target > 0 && ach !== null;
                            // Bar height: 4-22px scaled by achievement (cap at 150%)
                            const heightPct = hasTarget ? Math.min(Math.max(ach || 0, 5), 150) : 0;
                            const barH = hasTarget ? Math.max(3, Math.round((heightPct / 150) * 22)) : 3;
                            const barColor = !hasTarget ? '#E5E7EB' :
                              (ach || 0) >= 95 ? '#16A34A' :
                              (ach || 0) >= 70 ? '#F59E0B' : '#DC2626';
                            return (
                              <View key={i} style={styles.sparkBarCol}>
                                <View style={[styles.sparkBar, { height: barH, backgroundColor: barColor }]} />
                                <Text style={styles.sparkMonth}>{MONTHS[h.month - 1]}</Text>
                              </View>
                            );
                          })}
                          {sug.trend_arrow && (
                            <View style={styles.trendArrowBox}>
                              <Ionicons
                                name={sug.trend_arrow === 'up' ? 'trending-up'
                                    : sug.trend_arrow === 'down' ? 'trending-down'
                                    : 'remove'}
                                size={13}
                                color={sug.trend_arrow === 'up' ? '#16A34A'
                                    : sug.trend_arrow === 'down' ? '#DC2626'
                                    : '#6B7280'}
                              />
                              <Text style={[
                                styles.trendArrowText,
                                {
                                  color: sug.trend_arrow === 'up' ? '#16A34A'
                                       : sug.trend_arrow === 'down' ? '#DC2626'
                                       : '#6B7280'
                                }
                              ]}>{sug.trend_label}</Text>
                            </View>
                          )}
                        </View>
                      )}
                      {gpTarget > 0 && (
                        <View style={styles.progBarInline}>
                          <Text style={styles.progBarLabel}>This Month</Text>
                          <View style={styles.progBarBg}>
                            <View style={[styles.progBarFill, { width: `${Math.min(pct, 100)}%`, backgroundColor: tone }]} />
                          </View>
                          <Text style={[styles.progBarPct, { color: tone }]}>{pct}%</Text>
                        </View>
                      )}
                      {/* Last-edited caption — most recent audit entry. Shows
                          the FULL setter name + role + exact UAE date/time so
                          directors can trace exactly who set a target and when. */}
                      {lastEdited[sp.sales_person]?.by_name && (
                        <View style={styles.lastEditedRow} testID={`est-lastedit-${sp.sales_person}`} data-testid={`est-lastedit-${sp.sales_person}`}>
                          <Ionicons name="person-circle-outline" size={12} color="#6B7280" style={{ marginTop: 1 }} />
                          <Text style={styles.lastEditedText} numberOfLines={2}>
                            Set by{' '}
                            <Text style={styles.lastEditedStrong}>
                              {lastEdited[sp.sales_person]!.by_name}
                            </Text>
                            {lastEdited[sp.sales_person]!.by_role
                              ? ` (${roleLabel(lastEdited[sp.sales_person]!.by_role)})`
                              : ''}
                            {lastEdited[sp.sales_person]!.at
                              ? ` on ${formatDateTimeDDMMYYYY(lastEdited[sp.sales_person]!.at)}`
                              : ''}
                          </Text>
                        </View>
                      )}
                    </View>
                  ) : null}
                </View>
              );
            })}
          </ScrollView>

          {/* pt.381 — one-tap scheme target fill from each seller's trailing average (like GP Smart Suggest). */}
          {(() => {
            const schemeSuggestable = filtered.filter(sp => {
              if (!canEditBranch(sp.branch)) return false;
              const sr = schemeRows[sp.sales_person.toUpperCase()];
              if (!sr || !(sr.suggested > 0)) return false;
              const pending = schemeEdits[sp.sales_person];
              const current = pending !== undefined ? (parseFloat(pending) || 0) : (sr.target || 0);
              return current <= 0;
            });
            if (schemeSuggestable.length === 0) return null;
            const fill = () => {
              const next: Record<string, string> = { ...schemeEdits };
              schemeSuggestable.forEach(sp => { next[sp.sales_person] = String(Math.round(schemeRows[sp.sales_person.toUpperCase()].suggested)); });
              setSchemeEdits(next);
              notify('Scheme targets suggested', `Filled ${schemeSuggestable.length} scheme target${schemeSuggestable.length > 1 ? 's' : ''} from each seller's trailing monthly average (a part-month is projected to a full month).\n\nReview, then tap Save Targets.`);
            };
            return (
              <TouchableOpacity style={styles.schemeSuggestFab} activeOpacity={0.85} onPress={fill} testID="scheme-bulk-suggest-fab" data-testid="scheme-bulk-suggest-fab">
                <Ionicons name="wallet" size={16} color="#fff" />
                <Text style={styles.bulkSuggestFabText}>Schemes {schemeSuggestable.length}</Text>
                <Text style={styles.bulkSuggestFabHint}>Auto-fill from average</Text>
              </TouchableOpacity>
            );
          })()}

          {/* Floating FABs — jump-to-next + bulk auto-fill.
              Visible only when at least 1 editable row needs a target. */}
          {(() => {
            const missing = filtered.filter(sp => {
              if (!canEditBranch(sp.branch)) return false;
              const ex = existingGpTargets[sp.sales_person] ?? 0;
              const pending = gpEdits[sp.sales_person];
              const pendingNum = pending !== undefined ? parseFloat(pending) || 0 : null;
              return (pendingNum ?? ex) <= 0;
            });
            if (missing.length === 0) return null;

            // How many of the missing rows actually have a usable suggestion?
            // Avoids showing a stale count on the bulk-fill button.
            const suggestable = missing.filter(sp => {
              const sug = suggestions[sp.sales_person];
              if (!sug || !sug.suggested_target || sug.suggested_target <= 0) return false;
              if (!sug.avg_gp_pct || sug.avg_gp_pct <= 0) return false;
              return Math.round(sug.suggested_target * (sug.avg_gp_pct / 100)) > 0;
            });

            const bulkSuggestMissing = () => {
              if (suggestable.length === 0) {
                notify(
                  'Nothing to Auto-fill',
                  'No missing salespeople have a usable suggestion (need positive average GP% from history). Use the ✨ button on individual rows to set them manually.'
                );
                return;
              }
              const nextEdits: Record<string, string> = { ...gpEdits };
              let count = 0;
              let lossFlagged = 0;
              let lowFlagged = 0;
              suggestable.forEach(sp => {
                const sug = suggestions[sp.sales_person];
                const suggGp = Math.round(sug.suggested_target * (sug.avg_gp_pct / 100));
                nextEdits[sp.sales_person] = String(suggGp);
                count++;
                if (sug.gp_health === 'loss') lossFlagged++;
                else if (sug.gp_health === 'low') lowFlagged++;
              });
              setGpEdits(nextEdits);
              const skipped = missing.length - suggestable.length;
              const parts = [`Filled ${count} GP target${count > 1 ? 's' : ''} from smart suggestions.`];
              if (skipped > 0) parts.push(`${skipped} row(s) skipped (no historical data).`);
              if (lossFlagged + lowFlagged > 0) {
                parts.push(`⚠️ Review ${lossFlagged} loss + ${lowFlagged} low-GP row(s) before saving.`);
              }
              parts.push('Tap Save Targets to commit.');
              notify('Auto-filled Suggestions', parts.join('\n\n'));
            };

            return (
              <>
                {suggestable.length > 0 && (
                  <TouchableOpacity
                    style={styles.bulkSuggestFab}
                    activeOpacity={0.85}
                    testID="bulk-suggest-fab"
                    data-testid="bulk-suggest-fab"
                    onPress={bulkSuggestMissing}
                  >
                    <Ionicons name="flash" size={18} color="#fff" />
                    <Text style={styles.bulkSuggestFabText}>
                      Auto-fill {suggestable.length}
                    </Text>
                    <Text style={styles.bulkSuggestFabHint}>Smart suggestions</Text>
                  </TouchableOpacity>
                )}
                <TouchableOpacity
                  style={styles.findMissingFab}
                  activeOpacity={0.85}
                  data-testid="find-missing-fab"
                  onPress={() => {
                    // Cycle through the missing list each time the button is tapped.
                    const next = missing[jumpCursor % missing.length];
                    setJumpCursor(c => c + 1);
                    const y = rowOffsets[next.sales_person];
                    if (typeof y === 'number') {
                      scrollRef.current?.scrollTo({ y: Math.max(0, y - 24), animated: true });
                    }
                  }}
                  onLongPress={bulkSuggestMissing}
                  delayLongPress={450}
                >
                  <Ionicons name="navigate-circle" size={20} color="#fff" />
                  <Text style={styles.findMissingFabText}>
                    {missing.length} missing
                  </Text>
                  <Text style={styles.findMissingFabHint}>Tap to jump · Hold for ⚡</Text>
                </TouchableOpacity>
              </>
            );
          })()}

          {/* v213.56 — Apply Branch Curve.
              v213.57 — Now visible to ALL roles (Directors included). The
              Apply step still respects `canEditBranch`, so Directors can
              only stage the projection onto their OWN branch's salespeople.
              HQ users (HR/SuperAdmin/COO/MD/Chairman) get the full
              cross-branch experience. */}
          <View style={{ flexDirection: 'row', gap: 8, marginHorizontal: 12, marginBottom: 8 }}>
            <TouchableOpacity
              data-testid="apply-branch-curve-btn"
              onPress={() => { setBcResult(null); setBcModalOpen(true); }}
              style={{
                flex: 1,
                paddingVertical: 10, paddingHorizontal: 14,
                borderRadius: 10, backgroundColor: '#FDF4FF',
                borderWidth: 1, borderColor: '#E879F9',
                flexDirection: 'row', alignItems: 'center', gap: 8,
              }}
            >
              <Ionicons name="git-branch-outline" size={16} color="#A21CAF" />
              <View style={{ flex: 1 }}>
                <Text style={{ color: '#86198F', fontWeight: '600', fontSize: 13 }}>
                  Apply Branch Curve
                </Text>
                <Text style={{ color: '#86198F', fontSize: 10 }}>
                  Lift another branch's per-rank GP target
                </Text>
              </View>
            </TouchableOpacity>
            <TouchableOpacity
              data-testid="growth-projection-btn"
              onPress={() => { setGpResult(null); setGpModalOpen(true); }}
              style={{
                flex: 1,
                paddingVertical: 10, paddingHorizontal: 14,
                borderRadius: 10, backgroundColor: '#ECFDF5',
                borderWidth: 1, borderColor: '#34D399',
                flexDirection: 'row', alignItems: 'center', gap: 8,
              }}
            >
              <Ionicons name="trending-up-outline" size={16} color="#065F46" />
              <View style={{ flex: 1 }}>
                <Text style={{ color: '#065F46', fontWeight: '600', fontSize: 13 }}>
                  Growth Projection
                </Text>
                <Text style={{ color: '#065F46', fontSize: 10 }}>
                  Apply +X% to last-month actuals
                </Text>
              </View>
            </TouchableOpacity>
          </View>

          {/* Sticky save bar */}
          <View style={styles.saveBar}>
            <View style={{ flex: 1 }}>
              <Text style={styles.saveBarLabel}>{new Set([...Object.keys(gpEdits), ...Object.keys(schemeEdits)]).size} edited</Text>
              <Text style={styles.saveBarSub}>{MONTHS_FULL[month-1]} {year}</Text>
            </View>
            <TouchableOpacity
              style={[styles.saveBtn, (saving || (Object.keys(gpEdits).length + Object.keys(schemeEdits).length) === 0) && styles.saveBtnDisabled]}
              onPress={handleSave}
              disabled={saving || (Object.keys(gpEdits).length + Object.keys(schemeEdits).length) === 0}
              testID="est-save-btn"
              data-testid="est-save-btn"
            >
              {saving ? (
                <ActivityIndicator color="#fff" size="small" />
              ) : (
                <>
                  <Ionicons name="checkmark-circle" size={18} color="#fff" />
                  <Text style={styles.saveBtnText}>Save Targets</Text>
                </>
              )}
            </TouchableOpacity>
          </View>

          <TargetSaveReceipt receipt={receipt} onClose={() => setReceipt(null)} />

          {/* Audit history modal */}
          <Modal
            visible={!!auditModalFor}
            transparent
            animationType="fade"
            onRequestClose={() => setAuditModalFor(null)}
          >
            <View style={styles.modalBackdrop}>
              <View style={styles.modalCard}>
                <View style={styles.modalHead}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.modalTitle}>Change History</Text>
                    <Text style={styles.modalSub}>{auditModalFor}</Text>
                  </View>
                  <TouchableOpacity onPress={() => setAuditModalFor(null)} data-testid="audit-close-btn">
                    <Ionicons name="close" size={22} color={Colors.textSecondary} />
                  </TouchableOpacity>
                </View>
                <ScrollView style={{ maxHeight: 380 }} contentContainerStyle={{ padding: 12 }}>
                  {auditEntries.length === 0 ? (
                    <Text style={styles.modalEmpty}>No changes recorded yet.</Text>
                  ) : auditEntries.map((e, i) => (
                    <View key={i} style={styles.auditEntry}>
                      <View style={styles.auditHead}>
                        <Text style={styles.auditField}>
                          {e.field === 'gp_target_amount' ? 'GP Target' : e.field === 'scheme_target_amount' ? 'Scheme Target' : 'Sales Target'} · {MONTHS[e.month-1]} {e.year}
                        </Text>
                        <Text style={styles.auditDate}>
                          {formatDateDDMMYYYY(e.changed_at)}
                        </Text>
                      </View>
                      <View style={styles.auditChange}>
                        <Text style={styles.auditOld}>AED {fmt(e.old_value)}</Text>
                        <Ionicons name="arrow-forward" size={11} color={Colors.textSecondary} />
                        <Text style={styles.auditNew}>AED {fmt(e.new_value)}</Text>
                      </View>
                      <Text style={styles.auditMeta}>
                        by {e.changed_by_name || e.changed_by} ({e.changed_by_role || 'unknown'})
                      </Text>
                    </View>
                  ))}
                </ScrollView>
              </View>
            </View>
          </Modal>

          {/* v213.56 — Apply Branch Curve modal. HQ users pick a source
              branch + month, preview the per-rank GP-target curve, then
              one-click apply it to the destination branch's edits. */}
          <Modal
            visible={bcModalOpen}
            transparent
            animationType="fade"
            onRequestClose={() => setBcModalOpen(false)}
          >
            <View style={styles.modalBackdrop}>
              <View style={[styles.modalCard, { maxHeight: '90%' }]} data-testid="branch-curve-modal">
                <View style={styles.modalHead}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.modalTitle}>Apply Branch Curve</Text>
                    <Text style={styles.modalSub}>
                      Lift the per-rank GP target curve from a source branch onto another branch's salespeople.
                    </Text>
                  </View>
                  <TouchableOpacity onPress={() => setBcModalOpen(false)} data-testid="branch-curve-close-btn">
                    <Ionicons name="close" size={22} color={Colors.textSecondary} />
                  </TouchableOpacity>
                </View>
                <ScrollView style={{ paddingHorizontal: 16, paddingVertical: 8 }}>
                  <Text style={{ fontSize: 12, color: Colors.textSecondary, marginTop: 4 }}>Source branch (lift FROM)</Text>
                  <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 4 }}>
                    {bcBranches.map(b => (
                      <TouchableOpacity
                        key={`bc-src-${b}`}
                        onPress={() => setBcSourceBranch(b)}
                        style={{
                          paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8,
                          backgroundColor: bcSourceBranch === b ? '#86198F' : '#F1F5F9',
                        }}
                        data-testid={`bc-src-${b.replace(/\s/g, '-')}`}
                      >
                        <Text style={{ color: bcSourceBranch === b ? '#fff' : '#334155', fontSize: 12, fontWeight: '600' }}>{b}</Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                  <Text style={{ fontSize: 12, color: Colors.textSecondary, marginTop: 14 }}>Source month</Text>
                  <View style={{ flexDirection: 'row', gap: 8, marginTop: 4 }}>
                    <TextInput
                      keyboardType="numeric"
                      value={String(bcSourceYear)}
                      onChangeText={(t) => setBcSourceYear(parseInt(t) || today.getFullYear())}
                      style={{ flex: 1, borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 8, padding: 8, fontSize: 13 }}
                      data-testid="bc-src-year"
                    />
                    <TextInput
                      keyboardType="numeric"
                      value={String(bcSourceMonth)}
                      onChangeText={(t) => setBcSourceMonth(Math.min(12, Math.max(1, parseInt(t) || 1)))}
                      style={{ flex: 1, borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 8, padding: 8, fontSize: 13 }}
                      data-testid="bc-src-month"
                    />
                  </View>

                  <Text style={{ fontSize: 12, color: Colors.textSecondary, marginTop: 14 }}>Destination branch (apply TO)</Text>
                  <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 4 }}>
                    {bcBranches.map(b => (
                      <TouchableOpacity
                        key={`bc-dst-${b}`}
                        onPress={() => setBcDestBranch(b)}
                        style={{
                          paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8,
                          backgroundColor: bcDestBranch === b ? '#15803D' : '#F1F5F9',
                        }}
                        data-testid={`bc-dst-${b.replace(/\s/g, '-')}`}
                      >
                        <Text style={{ color: bcDestBranch === b ? '#fff' : '#334155', fontSize: 12, fontWeight: '600' }}>{b}</Text>
                      </TouchableOpacity>
                    ))}
                  </View>

                  <TouchableOpacity
                    data-testid="bc-preview-btn"
                    style={{
                      marginTop: 14, paddingVertical: 10, borderRadius: 8,
                      backgroundColor: '#0EA5E9', alignItems: 'center', flexDirection: 'row', justifyContent: 'center', gap: 6,
                    }}
                    onPress={async () => {
                      if (bcSourceBranch === bcDestBranch) {
                        notify('Pick different branches', 'Source and destination must differ.');
                        return;
                      }
                      setBcLoading(true);
                      try {
                        const r = await api.get(`/sales-dashboard/targets/branch-curve`, {
                          params: {
                            source_branch: bcSourceBranch,
                            dest_branch: bcDestBranch,
                            year, month,
                            source_year: bcSourceYear,
                            source_month: bcSourceMonth,
                          },
                        });
                        setBcResult(r.data);
                      } catch (e: any) {
                        notify('Preview failed', e?.response?.data?.detail || e?.message || 'Unknown error');
                      } finally {
                        setBcLoading(false);
                      }
                    }}
                  >
                    {bcLoading ? (
                      <ActivityIndicator color="#fff" size="small" />
                    ) : (
                      <>
                        <Ionicons name="eye-outline" size={16} color="#fff" />
                        <Text style={{ color: '#fff', fontWeight: '700' }}>Preview projection</Text>
                      </>
                    )}
                  </TouchableOpacity>

                  {bcResult && (
                    <View style={{ marginTop: 14, padding: 10, backgroundColor: '#F8FAFC', borderRadius: 8 }}>
                      <Text style={{ fontSize: 12, color: '#475569' }}>
                        Source: {bcResult.source_branch} {bcResult.source_year}/{String(bcResult.source_month).padStart(2,'0')} ({bcResult.source_curve_size} ranks)
                      </Text>
                      <Text style={{ fontSize: 12, color: '#475569' }}>
                        Dest: {bcResult.dest_branch} {bcResult.dest_year}/{String(bcResult.dest_month).padStart(2,'0')} ({bcResult.dest_size} salespeople)
                      </Text>
                      <View style={{ marginTop: 10, gap: 4 }}>
                        {bcResult.projections.slice(0, 10).map((p: any, i: number) => (
                          <View key={`bc-row-${i}`} style={{ flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 4, borderBottomWidth: 1, borderBottomColor: '#E2E8F0' }}>
                            <Text style={{ fontSize: 11, color: '#334155', flex: 2 }} numberOfLines={1}>
                              {p.employee_name.split(/\s+/).slice(0, 2).join(' ')}
                            </Text>
                            <Text style={{ fontSize: 11, color: '#64748B', flex: 1, textAlign: 'right' }}>
                              {p.current_gp_target_amount > 0 ? p.current_gp_target_amount.toLocaleString() : '—'}
                            </Text>
                            <Ionicons name="arrow-forward" size={12} color="#64748B" style={{ marginHorizontal: 4 }} />
                            <Text style={{ fontSize: 11, color: '#15803D', flex: 1, fontWeight: '700', textAlign: 'right' }}>
                              {p.suggested_gp_target_amount.toLocaleString()}
                            </Text>
                          </View>
                        ))}
                        {bcResult.projections.length > 10 && (
                          <Text style={{ fontSize: 10, color: '#94A3B8', marginTop: 4, textAlign: 'center' }}>
                            +{bcResult.projections.length - 10} more rows
                          </Text>
                        )}
                      </View>

                      <TouchableOpacity
                        data-testid="bc-apply-btn"
                        onPress={() => {
                          if (!bcResult) return;
                          const newGp = { ...gpEdits };
                          const newSales = { ...edits };
                          let applied = 0;
                          for (const p of bcResult.projections) {
                            const name = p.employee_name;
                            // Only apply if the salesperson appears in the
                            // currently-loaded destination list.
                            const sp = salespeople.find(s => s.sales_person === name);
                            if (!sp) continue;
                            if (!canEditBranch(sp.branch)) continue;
                            newGp[name] = String(Math.round(p.suggested_gp_target_amount));
                            newSales[name] = String(Math.round(p.suggested_target_amount));
                            applied += 1;
                          }
                          setGpEdits(newGp);
                          setEdits(newSales);
                          setBcModalOpen(false);
                          notify(
                            'Curve applied',
                            `Projected targets staged for ${applied} salespeople. Review and tap "Save Targets" to persist.`
                          );
                        }}
                        style={{
                          marginTop: 12, paddingVertical: 10, borderRadius: 8,
                          backgroundColor: '#15803D', alignItems: 'center',
                          flexDirection: 'row', justifyContent: 'center', gap: 6,
                        }}
                      >
                        <Ionicons name="checkmark-circle" size={16} color="#fff" />
                        <Text style={{ color: '#fff', fontWeight: '700' }}>
                          Apply projection ({bcResult.projections.length})
                        </Text>
                      </TouchableOpacity>
                    </View>
                  )}
                </ScrollView>
              </View>
            </View>
          </Modal>

          {/* v213.57 — Growth Projection modal. Apply a flat MoM growth %
              to last-month actuals across selected branches. */}
          <Modal
            visible={gpModalOpen}
            transparent
            animationType="fade"
            onRequestClose={() => setGpModalOpen(false)}
          >
            <View style={styles.modalBackdrop}>
              <View style={[styles.modalCard, { maxHeight: '90%' }]} data-testid="growth-projection-modal">
                <View style={styles.modalHead}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.modalTitle}>Growth Projection</Text>
                    <Text style={styles.modalSub}>
                      Multiply last-month actuals by a flat growth % to draft next month's targets in one click.
                    </Text>
                  </View>
                  <TouchableOpacity onPress={() => setGpModalOpen(false)} data-testid="gp-close-btn">
                    <Ionicons name="close" size={22} color={Colors.textSecondary} />
                  </TouchableOpacity>
                </View>
                <ScrollView style={{ paddingHorizontal: 16, paddingVertical: 8 }}>
                  <Text style={{ fontSize: 12, color: Colors.textSecondary, marginTop: 4 }}>Target growth %</Text>
                  <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 4 }}>
                    {[5, 10, 15, 20, 25, 30].map(p => (
                      <TouchableOpacity
                        key={`gp-pct-${p}`}
                        onPress={() => setGpGrowthPct(p)}
                        style={{
                          paddingHorizontal: 12, paddingVertical: 6, borderRadius: 8,
                          backgroundColor: gpGrowthPct === p ? '#065F46' : '#F1F5F9',
                        }}
                        data-testid={`gp-pct-${p}`}
                      >
                        <Text style={{ color: gpGrowthPct === p ? '#fff' : '#334155', fontSize: 13, fontWeight: '600' }}>
                          +{p}%
                        </Text>
                      </TouchableOpacity>
                    ))}
                    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}>
                      <TextInput
                        keyboardType="numeric"
                        value={String(gpGrowthPct)}
                        onChangeText={(t) => setGpGrowthPct(parseFloat(t) || 0)}
                        style={{ borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 8, padding: 6, fontSize: 13, width: 60, textAlign: 'center' }}
                        data-testid="gp-pct-custom"
                      />
                      <Text style={{ color: '#64748B', fontSize: 13 }}>%</Text>
                    </View>
                  </View>

                  <Text style={{ fontSize: 12, color: Colors.textSecondary, marginTop: 14 }}>
                    Reference month (read actuals FROM)
                  </Text>
                  <View style={{ flexDirection: 'row', gap: 8, marginTop: 4 }}>
                    <TextInput
                      keyboardType="numeric"
                      value={String(gpRefYear)}
                      onChangeText={(t) => setGpRefYear(parseInt(t) || today.getFullYear())}
                      style={{ flex: 1, borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 8, padding: 8, fontSize: 13 }}
                      data-testid="gp-ref-year"
                    />
                    <TextInput
                      keyboardType="numeric"
                      value={String(gpRefMonth)}
                      onChangeText={(t) => setGpRefMonth(Math.min(12, Math.max(1, parseInt(t) || 1)))}
                      style={{ flex: 1, borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 8, padding: 8, fontSize: 13 }}
                      data-testid="gp-ref-month"
                    />
                  </View>

                  <TouchableOpacity
                    data-testid="gp-preview-btn"
                    style={{
                      marginTop: 14, paddingVertical: 10, borderRadius: 8,
                      backgroundColor: '#0EA5E9', alignItems: 'center', flexDirection: 'row', justifyContent: 'center', gap: 6,
                    }}
                    onPress={async () => {
                      setGpLoading(true);
                      try {
                        // Directors auto-scope to their branch; HQ users see all.
                        const params: any = {
                          growth_pct: gpGrowthPct,
                          year, month,
                          ref_year: gpRefYear,
                          ref_month: gpRefMonth,
                        };
                        if (!ROLES_BYPASS_LOCK.has(userRole) && user?.branch_id) {
                          params.branch = user.branch_id;
                        }
                        const r = await api.get(`/sales-dashboard/targets/growth-projection`, { params });
                        setGpResult(r.data);
                      } catch (e: any) {
                        notify('Preview failed', e?.response?.data?.detail || e?.message || 'Unknown error');
                      } finally {
                        setGpLoading(false);
                      }
                    }}
                  >
                    {gpLoading ? (
                      <ActivityIndicator color="#fff" size="small" />
                    ) : (
                      <>
                        <Ionicons name="eye-outline" size={16} color="#fff" />
                        <Text style={{ color: '#fff', fontWeight: '700' }}>Preview projection</Text>
                      </>
                    )}
                  </TouchableOpacity>

                  {gpResult && (
                    <View style={{ marginTop: 14, padding: 10, backgroundColor: '#F8FAFC', borderRadius: 8 }}>
                      <Text style={{ fontSize: 12, color: '#475569' }}>
                        +{gpResult.growth_pct}% applied to {gpResult.ref_year}/{String(gpResult.ref_month).padStart(2,'0')} actuals.
                      </Text>
                      <View style={{ marginTop: 8, gap: 4 }}>
                        {(gpResult.summary_by_branch || []).map((s: any) => (
                          <View key={`gp-sum-${s.branch}`} style={{ flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 4 }}>
                            <Text style={{ fontSize: 11, color: '#334155', flex: 1 }}>{s.branch} ({s.count})</Text>
                            <Text style={{ fontSize: 11, color: '#64748B', flex: 1, textAlign: 'right' }}>
                              {s.ref_total_gp.toLocaleString()}
                            </Text>
                            <Ionicons name="arrow-forward" size={11} color="#64748B" style={{ marginHorizontal: 4 }} />
                            <Text style={{ fontSize: 11, color: '#065F46', flex: 1, fontWeight: '700', textAlign: 'right' }}>
                              {s.suggested_total_gp.toLocaleString()}
                            </Text>
                          </View>
                        ))}
                      </View>

                      <TouchableOpacity
                        data-testid="gp-apply-btn"
                        onPress={() => {
                          if (!gpResult) return;
                          const newGp = { ...gpEdits };
                          const newSales = { ...edits };
                          let applied = 0;
                          for (const p of gpResult.projections) {
                            const sp = salespeople.find(s => s.sales_person === p.sales_person);
                            if (!sp) continue;
                            if (!canEditBranch(sp.branch)) continue;
                            newGp[p.sales_person] = String(Math.round(p.suggested_gp_target_amount));
                            newSales[p.sales_person] = String(Math.round(p.suggested_target_amount));
                            applied += 1;
                          }
                          setGpEdits(newGp);
                          setEdits(newSales);
                          setGpModalOpen(false);
                          notify(
                            'Projection applied',
                            `Staged ${applied} salespeople at +${gpResult.growth_pct}%. Review and tap "Save Targets".`
                          );
                        }}
                        style={{
                          marginTop: 12, paddingVertical: 10, borderRadius: 8,
                          backgroundColor: '#065F46', alignItems: 'center',
                          flexDirection: 'row', justifyContent: 'center', gap: 6,
                        }}
                      >
                        <Ionicons name="checkmark-circle" size={16} color="#fff" />
                        <Text style={{ color: '#fff', fontWeight: '700' }}>
                          Apply +{gpResult.growth_pct}% projection ({gpResult.projections.length})
                        </Text>
                      </TouchableOpacity>
                    </View>
                  )}
                </ScrollView>
              </View>
            </View>
          </Modal>
          <SalesSplitModal
            visible={!!splitBranch}
            branch={splitBranch || ''}
            year={year}
            month={month}
            monthLabel={`${MONTHS_FULL[month - 1]} ${year}`}
            sellers={salespeople.filter(sp => splitBranch && canonBranch(sp.branch) === canonBranch(splitBranch)).map(sp => sp.sales_person)}
            assignedBy={user?.employee_id || ''}
            onClose={() => setSplitBranch(null)}
            onSaved={() => { setSplitBranch(null); load(); }}
          />
        </>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    flexDirection: 'row', alignItems: 'center', gap: 12,
    paddingHorizontal: 14, paddingVertical: 12,
    backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border,
  },
  headerTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  headerSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
  auditLogBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 4,
    paddingHorizontal: 10, paddingVertical: 7, borderRadius: 18,
    backgroundColor: Colors.primaryLighter, borderWidth: 1, borderColor: Colors.primaryLight,
  },
  auditLogBtnText: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  centerFill: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 32, gap: 8 },
  deniedTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, marginTop: 10 },
  deniedSub: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center' },

  periodBlock: { marginBottom: 12 },
  monthRuleBanner: { flexDirection: 'row', alignItems: 'flex-start', gap: 8, borderRadius: 10, padding: 10, marginTop: 8, borderWidth: 1 },
  monthRuleOk: { backgroundColor: '#FFFBEB', borderColor: '#FCD34D' },
  monthRuleLocked: { backgroundColor: '#FEF2F2', borderColor: '#FECACA' },
  monthRuleText: { flex: 1, fontSize: 12, lineHeight: 17, fontWeight: '600' },
  sectionLabel: { fontSize: 10, fontWeight: '700', color: Colors.textSecondary, letterSpacing: 1, marginBottom: 4 },
  pillRow: { gap: 6, paddingRight: 10, marginBottom: 6 },
  pill: { paddingHorizontal: 12, paddingVertical: 5, borderRadius: 14, backgroundColor: '#F3F4F6' },
  pillActive: { backgroundColor: Colors.primary },
  pillText: { fontSize: 12, fontWeight: '600', color: Colors.textSecondary },
  pillTextActive: { color: '#fff' },

  searchBox: {
    flexDirection: 'row', alignItems: 'center', gap: 8,
    backgroundColor: Colors.cardBackground, borderRadius: 10, paddingHorizontal: 10, paddingVertical: 6,
    borderWidth: 1, borderColor: Colors.border, marginBottom: 10,
  },
  searchInput: { flex: 1, fontSize: 13, color: Colors.textPrimary, paddingVertical: 4 },

  branchChips: { marginBottom: 10, gap: 6 },
  branchChipsTitle: { fontSize: 9, fontWeight: '700', color: Colors.textSecondary, letterSpacing: 1 },
  branchChip: {
    backgroundColor: '#FDF2F4', borderRadius: 8, padding: 10,
    borderWidth: 1, borderColor: '#F0D4DB',
  },
  bcBranch: { fontSize: 12, fontWeight: '800', color: '#8B1A3A', letterSpacing: 0.5 },
  bcMetrics: { flexDirection: 'row', gap: 12, marginTop: 6 },
  bcHead: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  bcSplitBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: Colors.primary, paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999 },
  bcSplitTxt: { color: '#fff', fontSize: 11, fontWeight: '800' },
  bcMetric: { flex: 1 },
  bcLabel: { fontSize: 9, fontWeight: '700', color: Colors.textSecondary, letterSpacing: 0.5 },
  bcVal: { fontSize: 11, fontWeight: '600', color: Colors.textPrimary, marginTop: 1 },
  bcPct: { fontSize: 12, fontWeight: '800', marginTop: 2 },

  scopeBanner: {
    flexDirection: 'row', alignItems: 'center', gap: 6,
    paddingHorizontal: 10, paddingVertical: 6, borderRadius: 6, marginBottom: 8,
  },
  scopeOk: { backgroundColor: '#DCFCE7' },
  scopeWarn: { backgroundColor: '#FEF3C7' },
  scopeText: { fontSize: 10, fontWeight: '600', flex: 1 },

  rowNameRow: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  rowBranchRow: { flexDirection: 'row', alignItems: 'center', gap: 4, marginTop: 1, flexWrap: 'wrap' },
  primaryBranchBanner: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 8,
    padding: 10,
    marginHorizontal: 12,
    marginTop: 8,
    marginBottom: 4,
    backgroundColor: '#DBEAFE',
    borderWidth: 1,
    borderColor: '#93C5FD',
    borderRadius: 8,
  },
  primaryBranchText: { flex: 1, fontSize: 11, color: '#1E40AF', lineHeight: 15 },
  primaryBranchStrong: { fontWeight: '800' },
  eligibilityNote: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 6,
    padding: 10,
    marginBottom: 12,
    backgroundColor: '#FEF3C7',
    borderWidth: 1,
    borderColor: '#FDE68A',
    borderRadius: 8,
  },
  eligibilityNoteText: { flex: 1, fontSize: 11, color: '#92400E', lineHeight: 15 },
  eligibilityNoteStrong: { fontWeight: '800' },
  coverageChip: {
    backgroundColor: Colors.cardBackground || '#FFFFFF',
    borderWidth: 1,
    borderColor: Colors.border || '#E5E7EB',
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 10,
    marginBottom: 12,
    gap: 8,
  },
  coverageTextRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  coverageText: { flex: 1, fontSize: 13, color: Colors.textPrimary },
  coverageStrong: { fontWeight: '800', color: Colors.primary },
  coverageRemaining: { fontSize: 11, fontWeight: '700', color: '#B45309' },
  pendingFilterBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#FEF3C7', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 3, borderWidth: 1, borderColor: '#FCD34D' },
  pendingFilterBtnActive: { backgroundColor: '#B45309', borderColor: '#B45309' },
  pendingFilterTextActive: { color: '#fff' },
  coverageBarTrack: { height: 6, borderRadius: 3, backgroundColor: '#F1F5F9', overflow: 'hidden' },
  coverageBarFill: { height: 6, borderRadius: 3, backgroundColor: Colors.primary },
  coverageBarFull: { backgroundColor: Colors.success || '#16A34A' },
  noTargetsBanner: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 8,
    padding: 12,
    marginBottom: 12,
    backgroundColor: '#FFFBEB',
    borderWidth: 1,
    borderColor: '#FCD34D',
    borderRadius: 10,
  },
  noTargetsTitle: { fontSize: 13, fontWeight: '800', color: '#92400E' },
  noTargetsSub: { fontSize: 11.5, color: '#B45309', marginTop: 3, lineHeight: 16 },
  rowReadOnly: { backgroundColor: '#F9FAFB', borderColor: '#E5E7EB' },
  viewOnlyPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 2,
    backgroundColor: '#E5E7EB',
    paddingHorizontal: 5,
    paddingVertical: 1,
    borderRadius: 3,
  },
  viewOnlyPillText: { fontSize: 8, fontWeight: '700', color: '#4B5563', letterSpacing: 0.3 },
  targetReadOnly: {
    height: 30,
    borderRadius: 6,
    backgroundColor: '#F3F4F6',
    borderWidth: 1,
    borderColor: '#E5E7EB',
    paddingHorizontal: 8,
    alignItems: 'center',
    justifyContent: 'center',
  },
  targetReadOnlyText: { fontSize: 12, color: '#6B7280', fontWeight: '600' },
  lastEditedRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    marginTop: 4,
    paddingTop: 4,
    borderTopWidth: 1,
    borderTopColor: '#F3F4F6',
  },
  lastEditedText: { flex: 1, fontSize: 10, color: '#6B7280' },
  lastEditedStrong: { fontWeight: '700', color: Colors.primary },

  findMissingFab: {
    position: 'absolute',
    bottom: 90,           // sits above the sticky Save bar (~80px tall)
    right: 16,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: '#1E40AF',
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: 24,
    shadowColor: '#000',
    shadowOpacity: 0.25,
    shadowOffset: { width: 0, height: 4 },
    shadowRadius: 8,
    elevation: 8,
    zIndex: 1000,
  },
  findMissingFabText: { color: '#fff', fontWeight: '800', fontSize: 13 },
  findMissingFabHint: { color: '#BFDBFE', fontWeight: '600', fontSize: 10 },
  bulkSuggestFab: {
    position: 'absolute',
    bottom: 144,          // sits above the jump-to-missing FAB (which sits at 90)
    right: 16,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: '#7C3AED', // violet — distinct from blue "jump" FAB
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: 24,
    shadowColor: '#000',
    shadowOpacity: 0.25,
    shadowOffset: { width: 0, height: 4 },
    shadowRadius: 8,
    elevation: 8,
    zIndex: 1000,
  },
  schemeSuggestFab: {
    position: 'absolute', bottom: 198, right: 16, flexDirection: 'row', alignItems: 'center', gap: 8,
    backgroundColor: '#9D174D', paddingHorizontal: 14, paddingVertical: 10, borderRadius: 24,
    shadowColor: '#000', shadowOpacity: 0.25, shadowOffset: { width: 0, height: 4 }, shadowRadius: 8, elevation: 8, zIndex: 1000,
  },
  bulkSuggestFabText: { color: '#fff', fontWeight: '800', fontSize: 13 },
  bulkSuggestFabHint: { color: '#DDD6FE', fontWeight: '600', fontSize: 10 },
  histBtn: {
    padding: 3, borderRadius: 4, backgroundColor: '#F3F4F6',
  },

  dualInputCol: { width: 90, gap: 3 },
  gpInputCol: { flex: 1.1, minWidth: 84, gap: 3, alignItems: 'stretch' },
  numCol: { flex: 0.85, minWidth: 48, alignItems: 'flex-end' },
  targetInputSm: {
    width: '100%', borderWidth: 1, borderColor: Colors.border, borderRadius: 5,
    paddingHorizontal: 6, paddingVertical: Platform.OS === 'web' ? 5 : 3,
    fontSize: 11, fontWeight: '700', color: Colors.textPrimary, textAlign: 'right',
    backgroundColor: '#fff',
  },
  gpInputBg: { backgroundColor: '#F0FDF4' },
  schemeInputBg: { backgroundColor: '#FDF2F8' },
  schemeRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 8, paddingTop: 8, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: '#F3E8EE' },
  schemeRowDirty: { backgroundColor: '#FFF7FB', borderRadius: 8 },
  schemeLabel: { fontSize: 9, fontWeight: '800', color: '#9D174D', letterSpacing: 0.6 },
  schemeActual: { fontSize: 13, fontWeight: '800', color: '#831843', marginTop: 1 },
  schemeSub: { fontSize: 11, fontWeight: '600', color: '#9F7A8C' },
  schemeProgRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 4, paddingRight: 8 },
  schemeMetaRow: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 12, paddingVertical: 6, backgroundColor: '#FDF2F8', borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: '#F3E8EE' },
  schemeMetaText: { flex: 1, fontSize: 11, fontWeight: '600', color: '#9D174D' },

  modalBackdrop: {
    position: 'absolute', top: 0, left: 0, right: 0, bottom: 0,
    backgroundColor: 'rgba(0,0,0,0.5)', justifyContent: 'center', alignItems: 'center',
    padding: 20,
  },
  modalCard: {
    backgroundColor: '#fff', borderRadius: 12, width: '100%', maxWidth: 460,
    overflow: 'hidden',
  },
  modalHead: {
    flexDirection: 'row', alignItems: 'center', gap: 10,
    padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border,
  },
  modalTitle: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  modalSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  modalEmpty: { fontSize: 13, color: Colors.textSecondary, fontStyle: 'italic', textAlign: 'center', padding: 20 },
  auditEntry: {
    backgroundColor: '#F9FAFB', borderRadius: 6, padding: 8, marginBottom: 6,
    borderLeftWidth: 3, borderLeftColor: Colors.primary,
  },
  auditHead: { flexDirection: 'row', justifyContent: 'space-between', marginBottom: 4 },
  auditField: { fontSize: 11, fontWeight: '700', color: Colors.textPrimary },
  auditDate: { fontSize: 10, color: Colors.textSecondary },
  auditChange: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 3 },
  auditOld: { fontSize: 11, color: '#DC2626', textDecorationLine: 'line-through' },
  auditNew: { fontSize: 12, fontWeight: '700', color: '#16A34A' },
  auditMeta: { fontSize: 10, color: Colors.textSecondary, fontStyle: 'italic' },

  sugBar: {
    backgroundColor: '#FEF7F8', borderRadius: 10, padding: 10, marginBottom: 10,
    borderWidth: 1, borderColor: '#FCE7E9',
  },
  sugHeaderRow: {
    flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 8,
  },
  sugLabel: { fontSize: 11, fontWeight: '700', color: Colors.primary, letterSpacing: 1 },
  sugHelper: { fontSize: 10, color: Colors.textSecondary, marginTop: 1 },
  growthPills: { flexDirection: 'row', gap: 4, flexWrap: 'wrap' },
  growthPill: {
    paddingHorizontal: 10, paddingVertical: 4, borderRadius: 12,
    backgroundColor: '#fff', borderWidth: 1, borderColor: '#FCE7E9',
  },
  growthPillActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  growthText: { fontSize: 10, fontWeight: '700', color: Colors.textSecondary },
  overwritePill: {
    flexDirection: 'row', alignItems: 'center', gap: 4,
    paddingVertical: 4, paddingHorizontal: 8, borderRadius: 999,
    borderWidth: 1, borderColor: '#E5E7EB', backgroundColor: '#fff', marginLeft: 4,
  },
  overwritePillActive: { backgroundColor: '#FEE2E2', borderColor: '#FCA5A5' },
  overwriteText: { fontSize: 10, fontWeight: '700', color: Colors.textSecondary },
  overwriteTextActive: { color: '#B91C1C' },
  growthTextActive: { color: '#fff' },
  applyAllBtn: {
    backgroundColor: Colors.primary, paddingHorizontal: 12, paddingVertical: 6, borderRadius: 8,
  },
  applyAllText: { fontSize: 11, fontWeight: '700', color: '#fff' },
  copyLastBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 4, borderWidth: 1, borderColor: Colors.primary,
    backgroundColor: Colors.primary + '12', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8,
  },
  copyLastText: { fontSize: 11, fontWeight: '700', color: Colors.primary },

  inputRow: { flexDirection: 'column', alignItems: 'stretch', gap: 3 },
  suggestBtn: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end',
    gap: 3, paddingVertical: 2, paddingHorizontal: 4,
  },
  suggestBtnText: { fontSize: 10, fontWeight: '700', color: Colors.primary },

  tableHead: {
    flexDirection: 'row', alignItems: 'center', paddingHorizontal: 10, paddingVertical: 6,
    backgroundColor: '#FDF2F4', borderRadius: 6, marginBottom: 6, gap: 8,
  },
  thMetric: { flex: 1, fontSize: 10, fontWeight: '700', color: '#8B1A3A', textTransform: 'uppercase', textAlign: 'center' },
  thName: { flex: 1.6, fontSize: 10, fontWeight: '700', color: '#8B1A3A', textTransform: 'uppercase' },
  thNum: { flex: 1, fontSize: 10, fontWeight: '700', color: '#8B1A3A', textAlign: 'right', textTransform: 'uppercase' },
  thInput: { flex: 1.2, fontSize: 10, fontWeight: '700', color: '#8B1A3A', textAlign: 'right', textTransform: 'uppercase' },

  emptyBox: { padding: 30, alignItems: 'center' },
  emptyText: { color: Colors.textSecondary, fontStyle: 'italic' },

  row: {
    backgroundColor: Colors.cardBackground, borderRadius: 8, padding: 10, marginBottom: 6,
    borderWidth: 1, borderColor: Colors.border,
  },
  rowDirty: { borderColor: Colors.primary, borderWidth: 2, backgroundColor: '#FEF7F8' },
  rowLoss: { borderColor: '#DC2626', borderLeftWidth: 4, backgroundColor: '#FEF2F2' },
  rowWatch: { borderLeftColor: '#F59E0B', borderLeftWidth: 4 },
  healthBanner: {
    flexDirection: 'row', alignItems: 'center', gap: 4,
    paddingHorizontal: 6, paddingVertical: 3, borderRadius: 4,
    marginBottom: 6,
  },
  healthBannerText: { fontSize: 10, fontWeight: '600', flex: 1 },
  gpDot: { width: 5, height: 5, borderRadius: 3, marginLeft: 3 },
  gpPctText: { fontSize: 9, fontWeight: '700' },
  rowMain: { gap: 4 },
  rowTop: { flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' },
  rowMetrics: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 6 },
  rowName: { flex: 1, fontSize: 13, fontWeight: '700', color: Colors.textPrimary, minWidth: 120 },
  rowBranch: { fontSize: 10, color: Colors.textSecondary, marginTop: 0, textTransform: 'uppercase' },
  estBranchLine: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 4 },
  estMismatchBadge: { flexDirection: 'row', alignItems: 'center', gap: 2, backgroundColor: '#FEF3C7', borderRadius: 4, paddingHorizontal: 4, paddingVertical: 1 },
  estMismatchText: { fontSize: 9, fontWeight: '700', color: '#92400E', textTransform: 'uppercase' },
  estPromoBadge: { flexDirection: 'row', alignItems: 'center', gap: 3, backgroundColor: '#CCFBF1', borderRadius: 4, paddingHorizontal: 5, paddingVertical: 1, marginTop: 3, alignSelf: 'flex-start' },
  estPromoText: { fontSize: 9.5, fontWeight: '700', color: '#0F766E' },
  numActual: { fontSize: 12, fontWeight: '700', color: Colors.textPrimary, textAlign: 'center' },
  numLabel: { fontSize: 9, color: Colors.textDisabled, textTransform: 'uppercase', textAlign: 'center' },
  inputCol: { flex: 1.2, alignItems: 'flex-end' },
  targetInput: {
    width: '100%', borderWidth: 1, borderColor: Colors.border, borderRadius: 6,
    paddingHorizontal: 8, paddingVertical: Platform.OS === 'web' ? 6 : 4,
    fontSize: 12, fontWeight: '700', color: Colors.textPrimary, textAlign: 'right',
    backgroundColor: '#fff',
  },
  targetInputDirty: { borderColor: Colors.primary, backgroundColor: '#FEF3F4' },

  progBar: {
    flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 6,
    height: 14, paddingLeft: 4,
  },
  progFill: { position: 'absolute', left: 0, top: 4, height: 4, borderRadius: 2 },
  progPct: { fontSize: 10, fontWeight: '700', position: 'absolute', right: 4, top: 0 },

  trendRow: {
    flexDirection: 'row', alignItems: 'flex-end', gap: 8, flexWrap: 'wrap',
    marginTop: 8, paddingTop: 6, borderTopWidth: 1, borderTopColor: '#F3F4F6',
  },
  sparkBox: { flexDirection: 'row', alignItems: 'flex-end', gap: 3 },
  sparkLabel: { fontSize: 9, fontWeight: '700', color: Colors.textSecondary, alignSelf: 'center', marginRight: 4 },
  sparkBarCol: { alignItems: 'center', width: 20 },
  sparkBar: { width: 14, borderRadius: 2 },
  sparkMonth: { fontSize: 8, color: Colors.textDisabled, marginTop: 2, textTransform: 'uppercase' },
  trendArrowBox: { flexDirection: 'row', alignItems: 'center', gap: 2, marginLeft: 4, alignSelf: 'center' },
  trendArrowText: { fontSize: 9, fontWeight: '700', textTransform: 'uppercase' },
  progBarInline: {
    flex: 1, flexDirection: 'row', alignItems: 'center', gap: 6,
  },
  progBarLabel: { fontSize: 9, fontWeight: '700', color: Colors.textSecondary, textTransform: 'uppercase' },
  progBarBg: { flex: 1, height: 5, backgroundColor: '#F3F4F6', borderRadius: 2, overflow: 'hidden' },
  progBarFill: { height: 5 },
  progBarPct: { fontSize: 10, fontWeight: '800', minWidth: 36, textAlign: 'right' },

  saveBar: {
    flexDirection: 'row', alignItems: 'center', gap: 12,
    position: 'absolute', bottom: 0, left: 0, right: 0,
    backgroundColor: Colors.cardBackground, borderTopWidth: 1, borderTopColor: Colors.border,
    padding: 14,
  },
  saveBarLabel: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  saveBarSub: { fontSize: 11, color: Colors.textSecondary },
  saveBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 6,
    backgroundColor: Colors.primary, paddingHorizontal: 18, paddingVertical: 10,
    borderRadius: 8,
  },
  saveBtnDisabled: { backgroundColor: Colors.textDisabled },
  saveBtnText: { color: '#fff', fontWeight: '700', fontSize: 13 },

  unassignedBanner: {
    backgroundColor: '#FEF3C7', borderRadius: 8, marginBottom: 8,
    borderWidth: 1, borderColor: '#FCD34D', overflow: 'hidden',
  },
  unassignedHeader: { flexDirection: 'row', alignItems: 'center', gap: 8, padding: 10 },
  unassignedTitle: { fontSize: 13, fontWeight: '700', color: '#92400E' },
  unassignedHelper: { fontSize: 10, color: '#92400E', marginTop: 2, opacity: 0.85 },
  claimAllBtn: {
    backgroundColor: '#92400E', paddingHorizontal: 10, paddingVertical: 6,
    borderRadius: 6, minWidth: 70, alignItems: 'center',
  },
  claimAllBtnDisabled: { backgroundColor: '#D6CFC4' },
  claimAllText: { color: '#fff', fontWeight: '700', fontSize: 11 },
  unassignedList: { borderTopWidth: 1, borderTopColor: '#FCD34D', backgroundColor: '#FFFBEB' },
  selectAllRow: {
    flexDirection: 'row', alignItems: 'center', gap: 10,
    paddingHorizontal: 10, paddingVertical: 6,
    backgroundColor: '#FEF3C7', borderBottomWidth: 1, borderBottomColor: '#FCD34D',
  },
  selectAllBtn: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  selectAllText: { fontSize: 11, fontWeight: '700', color: '#92400E' },
  selectCountText: { flex: 1, fontSize: 10, color: '#92400E', textAlign: 'right', opacity: 0.85 },
  branchFilterRow: {
    flexDirection: 'row', gap: 6,
    paddingHorizontal: 10, paddingVertical: 8,
    backgroundColor: '#FFFBEB',
    borderBottomWidth: 1, borderBottomColor: '#FCD34D',
  },
  branchFilterChip: {
    paddingHorizontal: 10, paddingVertical: 5, borderRadius: 12,
    backgroundColor: '#FEF3C7', borderWidth: 1, borderColor: '#FCD34D',
  },
  branchFilterChipActive: { backgroundColor: '#92400E', borderColor: '#92400E' },
  branchFilterText: { fontSize: 10, fontWeight: '700', color: '#92400E', letterSpacing: 0.3 },
  branchFilterTextActive: { color: '#fff' },
  unassignedRow: {
    flexDirection: 'row', alignItems: 'center', gap: 8,
    paddingHorizontal: 10, paddingVertical: 8,
    borderBottomWidth: 1, borderBottomColor: '#FEF3C7',
  },
  unassignedName: { fontSize: 12, fontWeight: '700', color: Colors.textPrimary },
  unassignedMeta: { fontSize: 10, color: Colors.textSecondary, marginTop: 1 },
  claimRowBtn: {
    backgroundColor: '#fff', borderWidth: 1, borderColor: '#92400E',
    paddingHorizontal: 8, paddingVertical: 4, borderRadius: 5, minWidth: 80, alignItems: 'center',
  },
  claimRowText: { color: '#92400E', fontWeight: '700', fontSize: 10 },
});
