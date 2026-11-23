import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { View, Text, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, Alert, Platform, Vibration } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useAuthStore } from '../store/authStore';
import { api } from '../services/api';
import { ViewMode, WColors, getRoleFlags, getUAEDate, getUAEYear, getUAEMonth } from '../components/walk-ins/constants';
import { styles } from '../components/walk-ins/styles';
import { EntryView } from '../components/walk-ins/EntryView';
import { DailyView, WeeklyView, MonthlyView, YearlyView, BranchView } from '../components/walk-ins/AnalyticsViews';
import { InsightsView } from '../components/walk-ins/InsightsView';
import { BillLinkView } from '../components/walk-ins/BillLinkView';
import { StaffConversionView } from '../components/walk-ins/StaffConversionView';
import { BulkEntryModal, BranchPickerModal, AssignLoggerModal, SetTargetModal } from '../components/walk-ins/Modals';
import { EscalationSettings } from '../components/walk-ins/EscalationSettings';
import { DailySummarySettings } from '../components/walk-ins/DailySummarySettings';
import { WalkOutsView } from '../components/walk-ins/WalkOutsView';
import { shallow } from 'zustand/shallow';
import { canViewFullProfiles } from '../utils/privacy';

import { BackButton } from '../components/BackButton';

export default function WalkInsScreen() {
  // Use stable selectors to prevent infinite re-renders
  const user = useAuthStore((state) => state.user, shallow);
  const router = useRouter();
  const [view, setView] = useState<ViewMode>('entry');
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [counterValue, setCounterValue] = useState('');
  const [liveFeed, setLiveFeed] = useState<any[]>([]);
  const [shiftSummary, setShiftSummary] = useState<any>(null);
  const [counterSaving, setCounterSaving] = useState(false);
  const [lastEntryFlash, setLastEntryFlash] = useState('');
  const [hasUndone, setHasUndone] = useState(false);
  const [showBulkEntry, setShowBulkEntry] = useState(false);
  const [entryBranch, setEntryBranch] = useState('');
  const [entryDate, setEntryDate] = useState(getUAEDate());
  const [hourEntries, setHourEntries] = useState<{hour: number; walkIns: string; conversions: string}[]>([]);
  const [branches, setBranches] = useState<string[]>([]);
  const [showBranchPicker, setShowBranchPicker] = useState(false);
  const [analyticsData, setAnalyticsData] = useState<any>(null);
  const [heatmapData, setHeatmapData] = useState<any>(null);
  const [aiInsights, setAiInsights] = useState<any>(null);
  const [insightsLoading, setInsightsLoading] = useState(false);
  const [billLinkData, setBillLinkData] = useState<any>(null);
  const [billLinkLoading, setBillLinkLoading] = useState(false);
  const [staffConvData, setStaffConvData] = useState<any>(null);
  const [staffConvLoading, setStaffConvLoading] = useState(false);
  const [attendedBy, setAttendedBy] = useState<string>('');
  const insightsKeyRef = useRef<string>('');
  const [rushStatus, setRushStatus] = useState<any>(null);
  const [isLogger, setIsLogger] = useState<boolean | null>(null);
  const [loggerLoading, setLoggerLoading] = useState(true);
  const [showAssignLogger, setShowAssignLogger] = useState(false);
  const [branchEmployees, setBranchEmployees] = useState<any[]>([]);
  const [selectedLoggers, setSelectedLoggers] = useState<string[]>([]);
  const [todayLoggers, setTodayLoggers] = useState<any[]>([]);
  const [showSetTarget, setShowSetTarget] = useState(false);
  const [targetInput, setTargetInput] = useState('');
  const [targetBranch, setTargetBranch] = useState<string | null>(null);
  const [selectedDate, setSelectedDate] = useState(getUAEDate());
  const [selectedYear, setSelectedYear] = useState(getUAEYear());
  const [selectedMonth, setSelectedMonth] = useState(getUAEMonth());
  const [filterBranch, setFilterBranch] = useState('');
  const [showFilterBranch, setShowFilterBranch] = useState(false);
  const [saving, setSaving] = useState(false);

  const { isOperational, isManager, isBranchMgmt, isDirector, isManagerLevel } = getRoleFlags(user?.role);
  const isBasicEmployee = !isManager && !isBranchMgmt && !isOperational && !isDirector && !isManagerLevel;
  
  // Zustand v5: the hook ignores a 2nd equality arg, so a selector must NOT
  // build a new array/object each call. Select the raw (stable) reference and
  // apply the `|| []` fallback OUTSIDE the selector to avoid an infinite
  // re-render loop ("getSnapshot should be cached" / "Maximum update depth").
  const walkInsPermsRaw = useAuthStore((state) => state.permissions?.walk_ins);
  const walkInsPerms = walkInsPermsRaw || [];
  const hasViewPermission = walkInsPerms.includes('view');
  const hasAddPermission = walkInsPerms.includes('add');
  const hasUpdatePermission = walkInsPerms.includes('update');
  const hasExportPermission = walkInsPerms.includes('export');

  // Set default view based on role: employees start on Entry, managers+ start on Daily
  useEffect(() => {
    if (!loggerLoading) {
      if (isBasicEmployee) setView('entry');
      else if (isManagerLevel && !isDirector && !isOperational) setView('entry');
      else setView('daily');
    }
  }, [loggerLoading, isBasicEmployee, isManagerLevel, isDirector, isOperational]);

  // Initial data load on mount
  useEffect(() => {
    if (user?.employee_id) {
      loadBranches();
      checkLoggerStatus();
      loadLiveFeed();
      loadShiftSummary();
      loadRushStatus();
      loadTodayLoggers();
    }
  }, [user?.employee_id]);

  // Web: auto-refresh when browser tab becomes visible (handles overnight/background)
  // This fixes the "new day" stale data issue for web users
  useEffect(() => {
    if (Platform.OS === 'web' && typeof document !== 'undefined') {
      const handler = () => {
        if (document.visibilityState === 'visible' && user?.employee_id) {
          const uaeToday = getUAEDate();
          const uaeYear = getUAEYear();
          const uaeMonth = getUAEMonth();
          // Only update if values changed to prevent infinite loops
          setSelectedDate(prev => prev !== uaeToday ? uaeToday : prev);
          setSelectedYear(prev => prev !== uaeYear ? uaeYear : prev);
          setSelectedMonth(prev => prev !== uaeMonth ? uaeMonth : prev);
          setEntryDate(prev => prev !== uaeToday ? uaeToday : prev);
          loadLiveFeed(); loadShiftSummary(); loadRushStatus();
        }
      };
      document.addEventListener('visibilitychange', handler);
      return () => document.removeEventListener('visibilitychange', handler);
    }
  }, [user?.employee_id]);

  useEffect(() => {
    if (view === 'entry') { loadLiveFeed(); loadShiftSummary(); loadRushStatus(); loadTodayLoggers(); }
    else if (view === 'billlink') { loadBillLinking(); }
    else if (view === 'walkouts') { /* WalkOutsView loads its own data */ }
    else loadAnalytics();
  }, [view, selectedDate, selectedYear, selectedMonth, filterBranch]);

  // Auto-refresh the current view so manager/director dashboards reflect new
  // walk-ins (and rush status) within seconds — no manual refresh needed.
  // Entry/live view polls faster; heavier analytics polls less often. On web we
  // skip polling while the tab is hidden to avoid wasted calls.
  useEffect(() => {
    if (!user?.employee_id) return;
    const ms = view === 'entry' ? 12000 : 30000;
    const tick = () => {
      if (Platform.OS === 'web' && typeof document !== 'undefined' && document.visibilityState !== 'visible') return;
      if (view === 'entry') { loadLiveFeed(); loadShiftSummary(); loadRushStatus(); }
      else if (view === 'billlink' || view === 'walkouts' || view === 'insights' || view === 'staffconv') { /* skip — user-driven / cached */ }
      else { loadAnalytics(); }
    };
    const id = setInterval(tick, ms);
    return () => clearInterval(id);
  }, [view, selectedDate, selectedYear, selectedMonth, filterBranch, user?.employee_id]);

  // ─── Data Loading ─────────────────────────────────────
  const loadBranches = async () => { try { const r = await api.get(`/walk-ins/branches?employee_id=${user?.employee_id}`); const all = r.data.all_branches || []; setBranches(all); /* Only auto-select when the user is scoped to a single store. Multi-branch users (HO/COO) must explicitly pick so bulk entries never silently default to one specific store. */ if (!entryBranch && all.length === 1) setEntryBranch(all[0]); } catch {} };
  const loadLiveFeed = async () => { if (!user?.employee_id) return; try { const r = await api.get(`/walk-ins/live-feed?employee_id=${user.employee_id}&limit=15`); setLiveFeed(r.data.entries || []); } catch {} };
  const loadShiftSummary = async () => { if (!user?.employee_id) return; try { const r = await api.get(`/walk-ins/shift-summary?employee_id=${user.employee_id}`); setShiftSummary(r.data); } catch {} };
  const loadBillLinking = async () => { if (!user?.employee_id) return; setBillLinkLoading(true); try { const bp = filterBranch ? `&branch=${filterBranch}` : ''; const r = await api.get(`/walk-ins/bill-linking/daily?employee_id=${user.employee_id}&date=${selectedDate}${bp}`); setBillLinkData(r.data); } catch { setBillLinkData(null); } setBillLinkLoading(false); };
  const loadRushStatus = async () => { if (!user?.employee_id) return; try { const r = await api.get(`/walk-ins/rush/status?employee_id=${user.employee_id}`); setRushStatus(r.data); } catch {} };
  const checkLoggerStatus = async () => { if (!user?.employee_id) return; setLoggerLoading(true); try { const r = await api.get(`/walk-ins/is-logger?employee_id=${user.employee_id}`); setIsLogger(r.data.is_logger); } catch { setIsLogger(false); } setLoggerLoading(false); };
  const loadTodayLoggers = async () => { if (!user?.employee_id) return; try { const br = await api.get(`/walk-ins/branch-employees?employee_id=${user.employee_id}`); const branch = br.data.branch; if (branch) { const lr = await api.get(`/walk-ins/logger-assignment?branch=${branch}`); setTodayLoggers(lr.data.assigned_employees || []); } setBranchEmployees(br.data.employees || []); } catch {} };

  const loadAnalytics = useCallback(async () => {
    if (!user?.employee_id) return;
    setLoading(true);
    try {
      const eid = user.employee_id;
      const bp = filterBranch ? `&branch=${filterBranch}` : '';
      let res;
      if (view === 'daily') res = await api.get(`/walk-ins/analytics/daily?employee_id=${eid}&date=${selectedDate}${bp}`);
      else if (view === 'weekly') res = await api.get(`/walk-ins/analytics/weekly?employee_id=${eid}&date=${selectedDate}${bp}`);
      else if (view === 'monthly') res = await api.get(`/walk-ins/analytics/monthly?employee_id=${eid}&year=${selectedYear}&month=${selectedMonth}${bp}`);
      else if (view === 'yearly') res = await api.get(`/walk-ins/analytics/yearly?employee_id=${eid}&year=${selectedYear}${bp}`);
      else if (view === 'branches') { const t = getUAEDate(); const f = `${selectedYear}-${String(selectedMonth).padStart(2,'0')}-01`; res = await api.get(`/walk-ins/analytics/branch-comparison?employee_id=${eid}&date_from=${f}&date_to=${t}`); }
      else if (view === 'insights') {
        const t = getUAEDate(); const f = `${selectedYear}-${String(selectedMonth).padStart(2,'0')}-01`;
        const key = `${f}|${t}|${filterBranch}`;
        // pt.107 — don't re-fetch / re-run the AI when nothing changed (this is
        // what made the insights appear to "refresh" every time you read them).
        if (insightsKeyRef.current === key) {
          res = { data: heatmapData };
        } else {
          insightsKeyRef.current = key;
          const hr = await api.get(`/walk-ins/analytics/heatmap?employee_id=${eid}&date_from=${f}&date_to=${t}${bp}`); setHeatmapData(hr.data); res = { data: hr.data };
          setInsightsLoading(true);
          api.get(`/walk-ins/analytics/ai-insights?employee_id=${eid}&date_from=${f}&date_to=${t}${bp}`).then(r => setAiInsights(r.data)).catch(() => setAiInsights(null)).finally(() => setInsightsLoading(false));
        }
      }
      else if (view === 'staffconv') {
        // Self-fetched inside StaffConversionView (has its own Week/Month toggle).
        res = { data: null };
      }
      setAnalyticsData(res?.data || null);
    } catch { setAnalyticsData(null); }
    setLoading(false);
  }, [user?.employee_id, view, selectedDate, selectedYear, selectedMonth, filterBranch]);

  // pt.107 — explicit AI re-analysis (bypasses the cache) for the Refresh button.
  const refreshInsights = useCallback(() => {
    if (!user?.employee_id) return;
    const t = getUAEDate(); const f = `${selectedYear}-${String(selectedMonth).padStart(2, '0')}-01`;
    const bp = filterBranch ? `&branch=${filterBranch}` : '';
    setInsightsLoading(true);
    api.get(`/walk-ins/analytics/ai-insights?employee_id=${user.employee_id}&date_from=${f}&date_to=${t}${bp}&force=true`)
      .then(r => setAiInsights(r.data)).catch(() => {}).finally(() => setInsightsLoading(false));
  }, [user?.employee_id, selectedYear, selectedMonth, filterBranch]);

  // ─── Actions ──────────────────────────────────────────
  const recordEntry = async (category: 'purchase' | 'scheme') => {
    const size = parseInt(counterValue) || 1; setCounterSaving(true);
    try {
      await api.post('/walk-ins/live-entry', { employee_id: user?.employee_id, group_size: size, category, attended_by: attendedBy || undefined });
      if (Platform.OS !== 'web') { try { Vibration.vibrate(50); } catch {} }
      setLastEntryFlash(`${size} ${category === 'purchase' ? 'Sales' : 'Scheme'}`);
      setTimeout(() => setLastEntryFlash(''), 1500);
      setCounterValue(''); setHasUndone(false); loadLiveFeed(); loadShiftSummary(); loadRushStatus();
    } catch (e: any) { Alert.alert('Error', e?.response?.data?.detail || 'Failed to record'); }
    setCounterSaving(false);
  };

  const undoLastEntry = async () => {
    if (!liveFeed.length || hasUndone) return;
    if (liveFeed[0].employee_id !== user?.employee_id) { Alert.alert('Cannot Undo', 'You can only undo your own entries'); return; }
    try {
      await api.delete(`/walk-ins/live-entry/${liveFeed[0].id}?employee_id=${user?.employee_id}`);
      if (Platform.OS !== 'web') { try { Vibration.vibrate(30); } catch {} }
      setHasUndone(true); loadLiveFeed(); loadShiftSummary();
    } catch (e: any) { Alert.alert('Error', e?.response?.data?.detail || 'Failed to undo'); }
  };

  const assignLoggers = async () => {
    if (!selectedLoggers.length) { Alert.alert('Error', 'Select at least 1 employee'); return; }
    if (selectedLoggers.length > 3) { Alert.alert('Error', 'Maximum 3 loggers allowed'); return; }
    try {
      const br = await api.get(`/walk-ins/branch-employees?employee_id=${user?.employee_id}`);
      await api.post(`/walk-ins/logger-assignment?assigned_by=${user?.employee_id}`, { branch: br.data.branch, employee_ids: selectedLoggers });
      Alert.alert('Assigned', `${selectedLoggers.length} logger(s) assigned for today`);
      setShowAssignLogger(false); setSelectedLoggers([]); loadTodayLoggers(); checkLoggerStatus();
    } catch (e: any) { Alert.alert('Error', e?.response?.data?.detail || 'Failed to assign'); }
  };

  const openStoreTarget = (branch: string, current: number) => {
    setTargetBranch(branch);
    setTargetInput(current > 0 ? String(current) : '');
    setShowSetTarget(true);
  };

  const saveTarget = async () => {
    const val = parseInt(targetInput); if (!val || val < 1) { Alert.alert('Error', 'Enter a valid target (min 1)'); return; }
    try {
      let branch = targetBranch;
      if (!branch) {
        const br = await api.get(`/walk-ins/branch-employees?employee_id=${user?.employee_id}`);
        branch = br.data.branch || user?.branch_id || 'HO';
      }
      await api.post(`/walk-ins/target?employee_id=${user?.employee_id}`, { branch, daily_target: val });
      Alert.alert('Target Set', `Daily target for ${branch}: ${val} groups`); setShowSetTarget(false); setTargetInput(''); setTargetBranch(null); loadShiftSummary(); loadAnalytics();
    } catch (e: any) { Alert.alert('Error', e?.response?.data?.detail || 'Failed to set target'); }
  };

  const initHourEntries = () => { const h: {hour: number; walkIns: string; conversions: string}[] = []; for (let i = 9; i <= 22; i++) h.push({ hour: i, walkIns: '', conversions: '' }); setHourEntries(h); };

  // pt.315 — Bulk Entry Guard: what already exists for this store/day (live keypad hours are protected)
  const [bulkPreview, setBulkPreview] = useState<any>(null);
  useEffect(() => {
    if (!showBulkEntry || !entryBranch || !entryDate) { setBulkPreview(null); return; }
    let on = true;
    api.get(`/walk-ins/bulk/preview?branch=${encodeURIComponent(entryBranch)}&date=${entryDate}&entered_by=${user?.employee_id}`).then((r) => { if (on) setBulkPreview(r.data); }).catch(() => { if (on) setBulkPreview(null); });
    return () => { on = false; };
  }, [showBulkEntry, entryBranch, entryDate, user?.employee_id]);

  const confirmAsync = (title: string, msg: string, okLabel = 'Overwrite') => new Promise<boolean>((res) => {
    if (Platform.OS === 'web') { res(window.confirm(`${title}\n\n${msg}`)); return; }
    Alert.alert(title, msg, [{ text: 'Cancel', style: 'cancel', onPress: () => res(false) }, { text: okLabel, style: 'destructive', onPress: () => res(true) }]);
  });

  const saveBulkEntries = async () => {
    if (!entryBranch) { Alert.alert('Error', 'Select a branch'); return; } setSaving(true);
    try {
      const entries = hourEntries.filter(e => e.walkIns && parseInt(e.walkIns) > 0).map(e => ({ hour_slot: e.hour, walk_in_count: parseInt(e.walkIns) || 0, conversion_count: parseInt(e.conversions) || 0 }));
      if (!entries.length) { Alert.alert('Error', 'Enter at least one walk-in count'); setSaving(false); return; }
      const post = (force: boolean) => api.post(`/walk-ins/bulk?entered_by=${user?.employee_id}`, { branch: entryBranch, date: entryDate, entries, force });
      let r;
      try { r = await post(false); }
      catch (e: any) {
        const d = e?.response?.data?.detail;
        if (e?.response?.status === 409 && d?.code === 'live_counts_exist') {
          const lines = (d.clashes || []).map((c: any) => `• ${c.label}: live ${c.live_customers} people in ${c.live_groups} group(s)${c.loggers?.length ? ` by ${c.loggers.join(', ')}` : ''} → will become ${c.new_count}`).join('\n');
          const ok = await confirmAsync('Live counts already logged', `${d.message}\n\n${lines}\n\nThe keypad entries stay in the log, but the hourly totals will be replaced by your bulk numbers.`);
          if (!ok) { setSaving(false); return; }
          r = await post(true);
        } else { throw e; }
      }
      const ow = r?.data?.overwritten_live_hours || [];
      Alert.alert('Saved', `${entries.length} entries recorded for ${entryBranch}${ow.length ? ` · ${ow.length} live hour(s) overwritten` : ''}`); initHourEntries(); setShowBulkEntry(false);
    } catch (e: any) { const d = e?.response?.data?.detail; Alert.alert('Error', (typeof d === 'string' ? d : d?.message) || e.message || 'Failed to save'); }
    setSaving(false);
  };

  // ─── Tab Definitions ──────────────────────────────────
  // Permission-aware: "add" = Entry tab | "view" = analytics tabs | "update"/"export" = Settings
  const canSeeAnalytics = hasViewPermission;
  // pt.312 — store / zonal directors log entries like managers (user choice; replaces the pt.287 analytics-only rule)
  const showEntry = hasAddPermission && (isLogger || isBasicEmployee || isManagerLevel || isOperational || isDirector);
  const showSettings = walkInsPerms.length > 0 && (isOperational || ((isDirector || isManagerLevel) && (hasUpdatePermission || hasExportPermission)));
  const showWalkouts = hasAddPermission || canSeeAnalytics;
  const tabs: {key: ViewMode; label: string; icon: string}[] = [
    ...(showEntry ? [{ key: 'entry' as ViewMode, label: 'Entry', icon: 'keypad-outline' }] : []),
    ...(showWalkouts ? [{ key: 'walkouts' as ViewMode, label: 'Walk-Outs', icon: 'exit-outline' }] : []),
    ...(canSeeAnalytics && (isManagerLevel || isDirector || isOperational) ? [{ key: 'daily' as ViewMode, label: 'Daily', icon: 'today-outline' }] : []),
    ...(canSeeAnalytics && (isDirector || isOperational) ? [{ key: 'weekly' as ViewMode, label: 'Weekly', icon: 'calendar-outline' }] : []),
    ...(canSeeAnalytics && (isDirector || isOperational) ? [{ key: 'monthly' as ViewMode, label: 'Monthly', icon: 'bar-chart-outline' }] : []),
    ...(canSeeAnalytics && (isDirector || isOperational) ? [{ key: 'yearly' as ViewMode, label: 'Yearly', icon: 'stats-chart-outline' }] : []),
    ...(canSeeAnalytics && isOperational ? [{ key: 'branches' as ViewMode, label: 'Branches', icon: 'business-outline' }] : []),
    ...(canSeeAnalytics && (isManagerLevel || isDirector || isOperational) ? [{ key: 'billlink' as ViewMode, label: 'Bill Link', icon: 'link-outline' }] : []),
    ...(canSeeAnalytics && (isManagerLevel || isDirector || isOperational) ? [{ key: 'staffconv' as ViewMode, label: 'Staff Conversion', icon: 'people-outline' }] : []),
    ...(canSeeAnalytics && (isDirector || isOperational) ? [{ key: 'insights' as ViewMode, label: 'AI Insights', icon: 'sparkles-outline' }] : []),
    ...(showSettings ? [{ key: 'settings' as ViewMode, label: 'Settings', icon: 'settings-outline' }] : []),
  ];
  const noAccess = tabs.length === 0;
  const tabKeys = tabs.map(t => t.key).join(',');
  useEffect(() => {
    if (!loggerLoading && tabs.length && !tabs.some(t => t.key === view)) setView(tabs[0].key);
  }, [loggerLoading, tabKeys, view]);

  // ─── Date Navigation ──────────────────────────────────
  const changeDate = (delta: number) => {
    if (view === 'daily' || view === 'weekly' || view === 'billlink') {
      const d = new Date(selectedDate); d.setDate(d.getDate() + (view === 'weekly' ? delta * 7 : delta)); setSelectedDate(d.toISOString().split('T')[0]);
    } else if (view === 'monthly' || view === 'branches' || view === 'insights' || view === 'staffconv') {
      let m = selectedMonth + delta, y = selectedYear; if (m > 12) { m = 1; y++; } else if (m < 1) { m = 12; y--; } setSelectedMonth(m); setSelectedYear(y);
    } else if (view === 'yearly') { setSelectedYear(selectedYear + delta); }
  };

  const doRefresh = () => {
    setRefreshing(true);
    if (view === 'entry') { loadLiveFeed(); loadShiftSummary(); loadRushStatus(); }
    else if (view === 'billlink') { loadBillLinking(); }
    else loadAnalytics();
    setTimeout(() => setRefreshing(false), 500);
  };

  return (
    <View style={styles.container} data-testid="walk-ins-screen">
      <View style={styles.header}>
        <BackButton testID="walk-ins-back" />
        <Text style={styles.headerTitle}>Walk-In Tracker</Text>
        <TouchableOpacity onPress={doRefresh} data-testid="walk-ins-refresh"><Ionicons name="refresh" size={22} color={WColors.primary} /></TouchableOpacity>
      </View>

      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.tabBar}>
        {tabs.map(t => (
          <TouchableOpacity key={t.key} style={[styles.tab, view === t.key && styles.tabActive]} onPress={() => setView(t.key)} testID={`tab-${t.key}`} data-testid={`tab-${t.key}`}>
            <Ionicons name={t.icon as any} size={14} color={view === t.key ? WColors.white : WColors.textLight} />
            <Text style={[styles.tabText, view === t.key && styles.tabTextActive]}>{t.label}</Text>
          </TouchableOpacity>
        ))}
      </ScrollView>

      {!noAccess && view !== 'entry' && view !== 'settings' && view !== 'walkouts' && (
        <View style={styles.dateNav}>
          <TouchableOpacity onPress={() => changeDate(-1)} style={styles.dateNavBtn} testID="date-prev" data-testid="date-prev"><Ionicons name="chevron-back" size={20} color={WColors.primary} /></TouchableOpacity>
          <Text style={styles.dateNavText} testID="date-display" data-testid="date-display">
            {(view === 'daily' || view === 'billlink') ? (() => { const p = selectedDate.split('-'); return `${p[2]}/${p[1]}/${p[0]}`; })() : view === 'weekly' ? (() => { const p = selectedDate.split('-'); return `Week of ${p[2]}/${p[1]}/${p[0]}`; })() : view === 'yearly' ? `${selectedYear}` : `${['','Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][selectedMonth]} ${selectedYear}`}
          </Text>
          <TouchableOpacity onPress={() => changeDate(1)} style={styles.dateNavBtn} testID="date-next" data-testid="date-next"><Ionicons name="chevron-forward" size={20} color={WColors.primary} /></TouchableOpacity>
          {view !== 'branches' && (
            <TouchableOpacity onPress={() => setShowFilterBranch(true)} style={styles.filterBtn} testID="branch-filter-btn" data-testid="branch-filter-btn">
              <Ionicons name="funnel-outline" size={16} color={filterBranch ? WColors.accent : WColors.textLight} />
              <Text style={[styles.filterText, filterBranch && { color: WColors.accent }]}>{filterBranch || 'All'}</Text>
            </TouchableOpacity>
          )}
        </View>
      )}

      {view === 'entry' && rushStatus?.is_rush && (
        <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'center', backgroundColor: '#FEF2F2', paddingVertical: 8, paddingHorizontal: 12, marginHorizontal: 16, marginBottom: 4, borderRadius: 8, borderWidth: 1.5, borderColor: '#FECACA' }} data-testid="rush-indicator-fixed">
          <Ionicons name="warning" size={14} color="#EF4444" />
          <Text style={{ fontSize: 13, fontWeight: '800', color: '#DC2626', marginLeft: 6 }}>
            {rushStatus.rush?.label} — {rushStatus.rush?.groups} groups in {rushStatus.rush?.window} min
            {(!isBasicEmployee && rushStatus.staff) ? ` | Staff: ${rushStatus.staff.checked_in}/${rushStatus.staff.total_assigned}` : ''}
            {(!isBasicEmployee && rushStatus.staff && rushStatus.staff.checked_in < 3) ? ' (Low!)' : ''}
          </Text>
        </View>
      )}

      <ScrollView style={styles.content} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={doRefresh} />}>
        {noAccess ? (
          <View style={{ alignItems: 'center', padding: 32 }} data-testid="walk-ins-no-access">
            <Ionicons name="footsteps-outline" size={40} color={WColors.textLight} />
            <Text style={{ fontSize: 15, fontWeight: '800', color: WColors.text, marginTop: 12, textAlign: 'center' }}>Walk-In Tracker is not available for you</Text>
            <Text style={{ fontSize: 12.5, color: WColors.textLight, marginTop: 6, textAlign: 'center', lineHeight: 18 }} data-testid="walk-ins-no-access-reason">
              {['HO', 'HEAD OFFICE'].includes(String(user?.branch_id || '').trim().toUpperCase())
                ? 'Walk-ins are tracked by retail store teams only. Head Office staff do not log or review footfall.'
                : 'Walk-ins is switched off for your account in Permission Center. Please ask your admin to turn on "Walk-Ins" for you.'}
            </Text>
          </View>
        ) : loading && view !== 'entry' && view !== 'billlink' ? (
          <View style={styles.loader}><ActivityIndicator size="large" color={WColors.primary} /></View>
        ) : (
          <>
            {view === 'entry' && <EntryView user={user} counterValue={counterValue} setCounterValue={setCounterValue} liveFeed={liveFeed} shiftSummary={shiftSummary} counterSaving={counterSaving} lastEntryFlash={lastEntryFlash} hasUndone={hasUndone} rushStatus={rushStatus} todayLoggers={todayLoggers} branchEmployees={branchEmployees} attendedBy={attendedBy} setAttendedBy={setAttendedBy} isManager={isManager} isBranchMgmt={isBranchMgmt} isOperational={isOperational} isDirector={isDirector} isManagerLevel={isManagerLevel} recordEntry={recordEntry} undoLastEntry={undoLastEntry} initHourEntries={initHourEntries} setShowBulkEntry={setShowBulkEntry} setShowAssignLogger={setShowAssignLogger} setShowSetTarget={setShowSetTarget} setTargetInput={setTargetInput} loadTodayLoggers={loadTodayLoggers} />}
            {view === 'walkouts' && <WalkOutsView user={user} isManagerLevel={isManagerLevel} isDirector={isDirector} isOperational={isOperational} branches={branches} canAdd={hasAddPermission} canExport={hasExportPermission} />}
            {view === 'daily' && <DailyView data={analyticsData} onSetStoreTarget={openStoreTarget} />}
            {view === 'weekly' && <WeeklyView data={analyticsData} />}
            {view === 'monthly' && <MonthlyView data={analyticsData} />}
            {view === 'yearly' && <YearlyView data={analyticsData} />}
            {view === 'branches' && <BranchView data={analyticsData} />}
            {view === 'billlink' && <BillLinkView data={billLinkData} loading={billLinkLoading} />}
            {view === 'staffconv' && <StaffConversionView employeeId={user?.employee_id} branch={filterBranch} canMap={canViewFullProfiles(user)} />}
            {view === 'insights' && <InsightsView heatmapData={heatmapData} aiInsights={aiInsights} insightsLoading={insightsLoading} onRefresh={refreshInsights} />}
            {view === 'settings' && <EscalationSettings user={user} />}
            {view === 'settings' && <DailySummarySettings user={user} />}
          </>
        )}
        <View style={{ height: 40 }} />
      </ScrollView>

      <BulkEntryModal visible={showBulkEntry} onClose={() => setShowBulkEntry(false)} entryBranch={entryBranch} entryDate={entryDate} setEntryDate={setEntryDate} hourEntries={hourEntries} setHourEntries={setHourEntries} onSave={saveBulkEntries} saving={saving} onBranchPick={() => setShowBranchPicker(true)} preview={bulkPreview} />
      <BranchPickerModal visible={showBranchPicker} onClose={() => setShowBranchPicker(false)} branches={branches} onSelect={(b) => { setEntryBranch(b); setShowBranchPicker(false); }} />
      <BranchPickerModal visible={showFilterBranch} onClose={() => setShowFilterBranch(false)} branches={branches} onSelect={(b) => { setFilterBranch(b); setShowFilterBranch(false); }} showAllOption />
      <AssignLoggerModal visible={showAssignLogger} onClose={() => setShowAssignLogger(false)} todayLoggers={todayLoggers} branchEmployees={branchEmployees} selectedLoggers={selectedLoggers} setSelectedLoggers={setSelectedLoggers} onAssign={assignLoggers} />
      <SetTargetModal visible={showSetTarget} onClose={() => { setShowSetTarget(false); setTargetBranch(null); }} targetInput={targetInput} setTargetInput={setTargetInput} onSave={saveTarget} branchLabel={targetBranch} />
    </View>
  );
}
