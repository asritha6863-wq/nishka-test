import React, { useState, useEffect, useCallback, useRef } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput,
  ActivityIndicator, RefreshControl, Modal, Alert, Platform, Vibration
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useAuthStore } from '../store/authStore';
import { api } from '../services/api';
import { BarChart } from 'react-native-gifted-charts';

const Colors = { primary: '#1B2B5A', accent: '#C5A572', bg: '#F5F5F7', white: '#FFFFFF', text: '#1A1A2E', textLight: '#6B7280', success: '#10B981', danger: '#EF4444', warning: '#F59E0B', info: '#3B82F6' };

type ViewMode = 'entry' | 'daily' | 'weekly' | 'monthly' | 'yearly' | 'branches' | 'insights' | 'billlink';

export default function WalkInsScreen() {
  const user = useAuthStore((state) => state.user);
  const router = useRouter();
  const [view, setView] = useState<ViewMode>('daily');
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  // Live counter state
  const [counterValue, setCounterValue] = useState('');
  const [liveFeed, setLiveFeed] = useState<any[]>([]);
  const [shiftSummary, setShiftSummary] = useState<any>(null);
  const [counterSaving, setCounterSaving] = useState(false);
  const [lastEntryFlash, setLastEntryFlash] = useState('');
  const [hasUndone, setHasUndone] = useState(false);
  // Bulk entry state (manager only)
  const [showBulkEntry, setShowBulkEntry] = useState(false);
  const [entryBranch, setEntryBranch] = useState('');
  const [entryDate, setEntryDate] = useState(new Date().toISOString().split('T')[0]);
  const [hourEntries, setHourEntries] = useState<{hour: number; walkIns: string; conversions: string}[]>([]);
  const [branches, setBranches] = useState<string[]>([]);
  const [showBranchPicker, setShowBranchPicker] = useState(false);
  // Analytics state
  const [analyticsData, setAnalyticsData] = useState<any>(null);
  const [heatmapData, setHeatmapData] = useState<any>(null);
  const [aiInsights, setAiInsights] = useState<any>(null);
  const [insightsLoading, setInsightsLoading] = useState(false);
  // Bill linking state
  const [billLinkData, setBillLinkData] = useState<any>(null);
  const [billLinkLoading, setBillLinkLoading] = useState(false);
  // Rush hour state
  const [rushStatus, setRushStatus] = useState<any>(null);
  // Logger assignment state
  const [isLogger, setIsLogger] = useState<boolean | null>(null);
  const [loggerLoading, setLoggerLoading] = useState(true);
  const [showAssignLogger, setShowAssignLogger] = useState(false);

  // Set default view after logger check - must be after state declarations
  useEffect(() => {
    if (!loggerLoading && isLogger) setView('entry');
  }, [loggerLoading, isLogger]);
  const [branchEmployees, setBranchEmployees] = useState<any[]>([]);
  const [selectedLoggers, setSelectedLoggers] = useState<string[]>([]);
  const [todayLoggers, setTodayLoggers] = useState<any[]>([]);
  const [showSetTarget, setShowSetTarget] = useState(false);
  const [targetInput, setTargetInput] = useState('');
  const [selectedDate, setSelectedDate] = useState(new Date().toISOString().split('T')[0]);
  const [selectedYear, setSelectedYear] = useState(new Date().getFullYear());
  const [selectedMonth, setSelectedMonth] = useState(new Date().getMonth() + 1);
  const [filterBranch, setFilterBranch] = useState('');
  const [showFilterBranch, setShowFilterBranch] = useState(false);
  const [saving, setSaving] = useState(false);

  const canEntry = ['manager', 'employee', 'hod', 'superadmin', 'coo', 'md', 'chairman', 'director', 'cluster_director', 'zonal_director', 'hr'].includes(user?.role || '');
  const isOperational = ['coo', 'md', 'chairman', 'superadmin', 'hr'].includes(user?.role || '');
  const isManager = ['manager', 'hod', 'superadmin', 'hr', 'coo', 'md', 'chairman', 'director', 'cluster_director', 'zonal_director'].includes(user?.role || '');
  const isBranchMgmt = ['manager', 'hod', 'director', 'cluster_director', 'zonal_director'].includes(user?.role || '');
  const isDirector = ['director', 'cluster_director', 'zonal_director'].includes(user?.role || '');
  const isManagerLevel = ['manager', 'hod'].includes(user?.role || '');

  useEffect(() => { loadBranches(); checkLoggerStatus(); }, []);
  useEffect(() => {
    if (view === 'entry') { loadLiveFeed(); loadShiftSummary(); loadRushStatus(); loadTodayLoggers(); }
    else if (view === 'billlink') { loadBillLinking(); }
    else loadAnalytics();
  }, [view, selectedDate, selectedYear, selectedMonth, filterBranch]);

  const loadBranches = async () => {
    try {
      const res = await api.get(`/walk-ins/branches?employee_id=${user?.employee_id}`);
      setBranches(res.data.all_branches || []);
      if (!entryBranch && res.data.all_branches?.length) setEntryBranch(res.data.all_branches[0]);
    } catch {}
  };

  const loadLiveFeed = async () => {
    if (!user?.employee_id) return;
    try {
      const res = await api.get(`/walk-ins/live-feed?employee_id=${user.employee_id}&limit=15`);
      setLiveFeed(res.data.entries || []);
    } catch {}
  };

  const loadShiftSummary = async () => {
    if (!user?.employee_id) return;
    try {
      const res = await api.get(`/walk-ins/shift-summary?employee_id=${user.employee_id}`);
      setShiftSummary(res.data);
    } catch {}
  };

  const loadBillLinking = async () => {
    if (!user?.employee_id) return;
    setBillLinkLoading(true);
    try {
      const branchParam = filterBranch ? `&branch=${filterBranch}` : '';
      const res = await api.get(`/walk-ins/bill-linking/daily?employee_id=${user.employee_id}&date=${selectedDate}${branchParam}`);
      setBillLinkData(res.data);
    } catch { setBillLinkData(null); }
    setBillLinkLoading(false);
  };

  const loadRushStatus = async () => {
    if (!user?.employee_id) return;
    try {
      const res = await api.get(`/walk-ins/rush/status?employee_id=${user.employee_id}`);
      setRushStatus(res.data);
    } catch {}
  };

  const checkLoggerStatus = async () => {
    if (!user?.employee_id) return;
    setLoggerLoading(true);
    try {
      const res = await api.get(`/walk-ins/is-logger?employee_id=${user.employee_id}`);
      setIsLogger(res.data.is_logger);
    } catch { setIsLogger(false); }
    setLoggerLoading(false);
  };

  const loadTodayLoggers = async () => {
    if (!user?.employee_id) return;
    try {
      const branchRes = await api.get(`/walk-ins/branch-employees?employee_id=${user.employee_id}`);
      const branch = branchRes.data.branch;
      if (branch) {
        const logRes = await api.get(`/walk-ins/logger-assignment?branch=${branch}`);
        setTodayLoggers(logRes.data.assigned_employees || []);
      }
      setBranchEmployees(branchRes.data.employees || []);
    } catch {}
  };

  const assignLoggers = async () => {
    if (!selectedLoggers.length) { Alert.alert('Error', 'Select at least 1 employee'); return; }
    if (selectedLoggers.length > 3) { Alert.alert('Error', 'Maximum 3 loggers allowed'); return; }
    try {
      const branchRes = await api.get(`/walk-ins/branch-employees?employee_id=${user?.employee_id}`);
      const branch = branchRes.data.branch;
      await api.post(`/walk-ins/logger-assignment?assigned_by=${user?.employee_id}`, {
        branch,
        employee_ids: selectedLoggers,
      });
      Alert.alert('Assigned', `${selectedLoggers.length} logger(s) assigned for today`);
      setShowAssignLogger(false);
      setSelectedLoggers([]);
      loadTodayLoggers();
      checkLoggerStatus();
    } catch (e: any) {
      Alert.alert('Error', e?.response?.data?.detail || 'Failed to assign');
    }
  };

  const saveTarget = async () => {
    const val = parseInt(targetInput);
    if (!val || val < 1) { Alert.alert('Error', 'Enter a valid target (min 1)'); return; }
    try {
      const branchRes = await api.get(`/walk-ins/branch-employees?employee_id=${user?.employee_id}`);
      const branch = branchRes.data.branch || user?.branch_id || 'HO';
      await api.post(`/walk-ins/target?employee_id=${user?.employee_id}`, {
        branch,
        daily_target: val,
      });
      Alert.alert('Target Set', `Daily target: ${val} groups for ${branch}`);
      setShowSetTarget(false);
      setTargetInput('');
      loadShiftSummary();
    } catch (e: any) {
      Alert.alert('Error', e?.response?.data?.detail || 'Failed to set target');
    }
  };

  const recordEntry = async (category: 'purchase' | 'scheme') => {
    const size = parseInt(counterValue) || 1;
    setCounterSaving(true);
    try {
      const res = await api.post('/walk-ins/live-entry', {
        employee_id: user?.employee_id,
        group_size: size,
        category,
      });
      // Vibration feedback
      if (Platform.OS !== 'web') { try { Vibration.vibrate(50); } catch {} }
      // Flash confirmation
      setLastEntryFlash(`${size} ${category === 'purchase' ? 'Sales' : 'Scheme'}`);
      setTimeout(() => setLastEntryFlash(''), 1500);
      setCounterValue('');
      setHasUndone(false);
      loadLiveFeed();
      loadShiftSummary();
      loadRushStatus();
    } catch (e: any) {
      Alert.alert('Error', e?.response?.data?.detail || 'Failed to record');
    }
    setCounterSaving(false);
  };

  const undoLastEntry = async () => {
    if (!liveFeed.length || hasUndone) return;
    const last = liveFeed[0];
    if (last.employee_id !== user?.employee_id) {
      Alert.alert('Cannot Undo', 'You can only undo your own entries');
      return;
    }
    try {
      await api.delete(`/walk-ins/live-entry/${last.id}?employee_id=${user?.employee_id}`);
      if (Platform.OS !== 'web') { try { Vibration.vibrate(30); } catch {} }
      setHasUndone(true);
      loadLiveFeed();
      loadShiftSummary();
    } catch (e: any) {
      Alert.alert('Error', e?.response?.data?.detail || 'Failed to undo');
    }
  };

  const loadAnalytics = useCallback(async () => {
    if (!user?.employee_id) return;
    setLoading(true);
    try {
      const eid = user.employee_id;
      const branchParam = filterBranch ? `&branch=${filterBranch}` : '';
      let res;
      if (view === 'daily') {
        res = await api.get(`/walk-ins/analytics/daily?employee_id=${eid}&date=${selectedDate}${branchParam}`);
      } else if (view === 'weekly') {
        res = await api.get(`/walk-ins/analytics/weekly?employee_id=${eid}&date=${selectedDate}${branchParam}`);
      } else if (view === 'monthly') {
        res = await api.get(`/walk-ins/analytics/monthly?employee_id=${eid}&year=${selectedYear}&month=${selectedMonth}${branchParam}`);
      } else if (view === 'yearly') {
        res = await api.get(`/walk-ins/analytics/yearly?employee_id=${eid}&year=${selectedYear}${branchParam}`);
      } else if (view === 'branches') {
        const today = new Date().toISOString().split('T')[0];
        const from = `${selectedYear}-${String(selectedMonth).padStart(2,'0')}-01`;
        res = await api.get(`/walk-ins/analytics/branch-comparison?employee_id=${eid}&date_from=${from}&date_to=${today}`);
      } else if (view === 'insights') {
        const today = new Date().toISOString().split('T')[0];
        const from = `${selectedYear}-${String(selectedMonth).padStart(2,'0')}-01`;
        const heatRes = await api.get(`/walk-ins/analytics/heatmap?employee_id=${eid}&date_from=${from}&date_to=${today}${branchParam}`);
        setHeatmapData(heatRes.data);
        res = { data: heatRes.data };
        setInsightsLoading(true);
        api.get(`/walk-ins/analytics/ai-insights?employee_id=${eid}&date_from=${from}&date_to=${today}${branchParam}`)
          .then(r => setAiInsights(r.data))
          .catch(() => setAiInsights(null))
          .finally(() => setInsightsLoading(false));
      }
      setAnalyticsData(res?.data || null);
    } catch { setAnalyticsData(null); }
    setLoading(false);
  }, [user?.employee_id, view, selectedDate, selectedYear, selectedMonth, filterBranch]);

  const initHourEntries = () => {
    const storeHours: {hour: number; walkIns: string; conversions: string}[] = [];
    for (let h = 9; h <= 22; h++) storeHours.push({ hour: h, walkIns: '', conversions: '' });
    setHourEntries(storeHours);
  };

  const saveBulkEntries = async () => {
    if (!entryBranch) { Alert.alert('Error', 'Select a branch'); return; }
    setSaving(true);
    try {
      const entries = hourEntries
        .filter(e => e.walkIns && parseInt(e.walkIns) > 0)
        .map(e => ({
          hour_slot: e.hour,
          walk_in_count: parseInt(e.walkIns) || 0,
          conversion_count: parseInt(e.conversions) || 0,
        }));
      if (!entries.length) { Alert.alert('Error', 'Enter at least one walk-in count'); setSaving(false); return; }
      await api.post(`/walk-ins/bulk?entered_by=${user?.employee_id}`, {
        branch: entryBranch, date: entryDate, entries
      });
      Alert.alert('Saved', `${entries.length} entries recorded for ${entryBranch}`);
      initHourEntries();
      setShowBulkEntry(false);
    } catch (e: any) { Alert.alert('Error', e.message || 'Failed to save'); }
    setSaving(false);
  };

  const formatHour = (h: number) => {
    const suffix = h >= 12 ? 'PM' : 'AM';
    const hour12 = h > 12 ? h - 12 : h === 0 ? 12 : h;
    return `${hour12}:00 ${suffix}`;
  };

  const formatTimestamp = (ts: string) => {
    try {
      const d = new Date(ts);
      return d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', hour12: true, timeZone: 'Asia/Dubai' });
    } catch { return ts; }
  };

  const tabs: {key: ViewMode; label: string; icon: string}[] = [
    ...((isLogger && !loggerLoading) ? [{ key: 'entry' as ViewMode, label: 'Entry', icon: 'keypad-outline' }] : []),
    ...((isManagerLevel || isDirector || isOperational) ? [{ key: 'daily' as ViewMode, label: 'Daily', icon: 'today-outline' }] : []),
    ...((isDirector || isOperational) ? [{ key: 'weekly' as ViewMode, label: 'Weekly', icon: 'calendar-outline' }] : []),
    ...((isDirector || isOperational) ? [{ key: 'monthly' as ViewMode, label: 'Monthly', icon: 'bar-chart-outline' }] : []),
    ...((isDirector || isOperational) ? [{ key: 'yearly' as ViewMode, label: 'Yearly', icon: 'stats-chart-outline' }] : []),
    ...(isOperational ? [{ key: 'branches' as ViewMode, label: 'Branches', icon: 'business-outline' }] : []),
    ...((isManagerLevel || isDirector || isOperational) ? [{ key: 'billlink' as ViewMode, label: 'Bill Link', icon: 'link-outline' }] : []),
    ...((isDirector || isOperational) ? [{ key: 'insights' as ViewMode, label: 'AI Insights', icon: 'sparkles-outline' }] : []),
  ];

  const renderKPI = (label: string, value: string | number, icon: string, color: string) => (
    <View style={[styles.kpiCard, { borderLeftColor: color }]} key={label}>
      <Ionicons name={icon as any} size={18} color={color} />
      <Text style={styles.kpiValue}>{value}</Text>
      <Text style={styles.kpiLabel}>{label}</Text>
    </View>
  );

  const renderChart = (data: any[], valueKey: string, labelKey: string, color: string, title: string) => {
    if (!data?.length) return <Text style={styles.noData}>No data available</Text>;
    const barData = data.map(d => ({
      value: d[valueKey] || 0,
      label: d[labelKey] || '',
      frontColor: color,
      topLabelComponent: () => (
        <Text style={{ fontSize: 9, color: Colors.text, marginBottom: 2 }}>{d[valueKey] || 0}</Text>
      ),
    }));
    const maxVal = Math.max(...data.map(d => d[valueKey] || 0), 10);
    return (
      <View style={styles.chartContainer}>
        <Text style={styles.chartTitle}>{title}</Text>
        <ScrollView horizontal showsHorizontalScrollIndicator={false}>
          <BarChart
            data={barData}
            barWidth={data.length > 12 ? 18 : 28}
            spacing={data.length > 12 ? 10 : 16}
            noOfSections={4}
            maxValue={Math.ceil(maxVal * 1.2)}
            yAxisThickness={1}
            xAxisThickness={1}
            xAxisLabelTextStyle={{ fontSize: 8, color: Colors.textLight, transform: [{ rotate: '-45deg' }] }}
            yAxisTextStyle={{ fontSize: 9, color: Colors.textLight }}
            isAnimated
            barBorderRadius={3}
            height={160}
          />
        </ScrollView>
      </View>
    );
  };

  // ═══════════════════════════════════════════════════════
  //  LIVE COUNTER ENTRY VIEW
  // ═══════════════════════════════════════════════════════
  const renderEntryView = () => {
    const s = shiftSummary;
    const numpadKeys = ['1','2','3','4','5','6','7','8','9','C','0','<'];
    const isRush = rushStatus?.is_rush;
    const staff = rushStatus?.staff;

    return (
      <View style={{ flex: 1 }} data-testid="live-counter-view">
        {/* Rush Hour Indicator */}
        {isRush && (
          <View style={liveStyles.rushBanner} data-testid="rush-indicator">
            <Ionicons name="warning" size={18} color="#FFF" />
            <Text style={liveStyles.rushText}>
              {rushStatus.rush.label} — {rushStatus.rush.groups} groups in {rushStatus.rush.window} min
            </Text>
          </View>
        )}

        {/* Staff Status Bar */}
        {staff && (
          <View style={liveStyles.staffBar} data-testid="staff-bar">
            <Ionicons name="people" size={14} color={Colors.primary} />
            <Text style={liveStyles.staffText}>
              Staff: <Text style={{ fontWeight: '800' }}>{staff.checked_in}</Text>/{staff.total_assigned} present
            </Text>
            {isRush && staff.checked_in < 3 && (
              <View style={liveStyles.staffAlert}>
                <Text style={liveStyles.staffAlertText}>Low staff!</Text>
              </View>
            )}
          </View>
        )}

        {/* Flash Confirmation */}
        {lastEntryFlash ? (
          <View style={liveStyles.flashBanner} data-testid="entry-flash">
            <Ionicons name="checkmark-circle" size={18} color="#FFF" />
            <Text style={liveStyles.flashText}>{lastEntryFlash} recorded</Text>
          </View>
        ) : null}

        {/* Today Summary Banner */}
        <View style={liveStyles.summaryBanner} data-testid="shift-summary-banner">
          <Text style={liveStyles.summaryTitle}>Today</Text>
          <View style={liveStyles.summaryRow}>
            <View style={liveStyles.summaryItem}>
              <Text style={liveStyles.summaryVal}>{s?.total_groups || 0}</Text>
              <Text style={liveStyles.summaryLabel}>Groups</Text>
            </View>
            <View style={liveStyles.summaryDivider} />
            <View style={liveStyles.summaryItem}>
              <Text style={liveStyles.summaryVal}>{s?.total_customers || 0}</Text>
              <Text style={liveStyles.summaryLabel}>People</Text>
            </View>
            <View style={liveStyles.summaryDivider} />
            <View style={liveStyles.summaryItem}>
              <Text style={[liveStyles.summaryVal, { color: '#10B981' }]}>{s?.purchase?.groups || 0}/{s?.purchase?.customers || 0}</Text>
              <Text style={liveStyles.summaryLabel}>Sales</Text>
            </View>
            <View style={liveStyles.summaryDivider} />
            <View style={liveStyles.summaryItem}>
              <Text style={[liveStyles.summaryVal, { color: '#3B82F6' }]}>{s?.scheme?.groups || 0}/{s?.scheme?.customers || 0}</Text>
              <Text style={liveStyles.summaryLabel}>Scheme</Text>
            </View>
          </View>
        </View>

        {/* Target Progress Bar */}
        {s?.target ? (
          <View style={liveStyles.targetBar} data-testid="target-progress">
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
              <Text style={{ fontSize: 13, fontWeight: '700', color: Colors.text }}>
                Daily Target: {s.target.current}/{s.target.daily_target} groups
              </Text>
              <Text style={{ fontSize: 22, fontWeight: '800', color: s.target.percentage >= 100 ? '#10B981' : s.target.percentage >= 70 ? Colors.accent : Colors.primary }}>
                {Math.min(s.target.percentage, 100).toFixed(0)}%
              </Text>
            </View>
            <View style={liveStyles.progressTrack}>
              <View style={[liveStyles.progressFill, {
                width: `${Math.min(s.target.percentage, 100)}%`,
                backgroundColor: s.target.percentage >= 100 ? '#10B981' : s.target.percentage >= 70 ? Colors.accent : Colors.primary,
              }]} />
            </View>
            {(isBranchMgmt || isOperational) && (
              <TouchableOpacity onPress={() => { setTargetInput(String(s.target.daily_target)); setShowSetTarget(true); }} style={{ marginTop: 4 }} data-testid="btn-edit-target">
                <Text style={{ fontSize: 11, color: Colors.info, fontWeight: '600' }}>Edit Target</Text>
              </TouchableOpacity>
            )}
          </View>
        ) : (isBranchMgmt || isOperational) ? (
          <TouchableOpacity style={liveStyles.setTargetBtn} onPress={() => setShowSetTarget(true)} data-testid="btn-set-target">
            <Ionicons name="flag-outline" size={16} color={Colors.primary} />
            <Text style={{ fontSize: 13, fontWeight: '600', color: Colors.primary, marginLeft: 6 }}>Set Daily Target</Text>
          </TouchableOpacity>
        ) : null}

        {/* Number Display */}
        <View style={liveStyles.displayArea} data-testid="counter-display">
          <Text style={liveStyles.displayHint}>
            {counterValue ? `${counterValue} ${parseInt(counterValue) === 1 ? 'person' : 'people'}` : 'Tap number or tap category for 1'}
          </Text>
          <Text style={liveStyles.displayNumber} data-testid="counter-value">
            {counterValue || '0'}
          </Text>
        </View>

        {/* Category Buttons */}
        <View style={liveStyles.categoryRow}>
          <TouchableOpacity
            style={[liveStyles.categoryBtn, { backgroundColor: '#10B981' }]}
            onPress={() => recordEntry('purchase')}
            disabled={counterSaving}
            activeOpacity={0.7}
            data-testid="btn-purchase"
          >
            {counterSaving ? <ActivityIndicator color="#FFF" size="small" /> : (
              <>
                <Ionicons name="cart" size={26} color="#FFF" />
                <Text style={liveStyles.categoryBtnText}>SALES</Text>
                <Text style={liveStyles.categoryBtnSub}>{counterValue || '1'} {parseInt(counterValue || '1') === 1 ? 'person' : 'people'}</Text>
              </>
            )}
          </TouchableOpacity>
          <TouchableOpacity
            style={[liveStyles.categoryBtn, { backgroundColor: '#3B82F6' }]}
            onPress={() => recordEntry('scheme')}
            disabled={counterSaving}
            activeOpacity={0.7}
            data-testid="btn-scheme"
          >
            {counterSaving ? <ActivityIndicator color="#FFF" size="small" /> : (
              <>
                <Ionicons name="wallet" size={26} color="#FFF" />
                <Text style={liveStyles.categoryBtnText}>SCHEME</Text>
                <Text style={liveStyles.categoryBtnSub}>{counterValue || '1'} {parseInt(counterValue || '1') === 1 ? 'person' : 'people'}</Text>
              </>
            )}
          </TouchableOpacity>
        </View>

        {/* Number Pad */}
        <View style={liveStyles.numpad} data-testid="numpad">
          {numpadKeys.map((key) => (
            <TouchableOpacity
              key={key}
              style={[
                liveStyles.numKey,
                key === 'C' && { backgroundColor: '#FEE2E2' },
                key === '<' && { backgroundColor: '#FEF3C7' },
              ]}
              activeOpacity={0.6}
              onPress={() => {
                if (key === 'C') setCounterValue('');
                else if (key === '<') setCounterValue(prev => prev.slice(0, -1));
                else {
                  const newVal = counterValue + key;
                  if (parseInt(newVal) <= 99) setCounterValue(newVal);
                }
              }}
              data-testid={`numkey-${key === '<' ? 'back' : key}`}
            >
              <Text style={[
                liveStyles.numKeyText,
                key === 'C' && { color: Colors.danger },
                key === '<' && { color: Colors.warning },
              ]}>
                {key === '<' ? '\u232B' : key}
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        {/* Undo + Bulk Entry Row */}
        <View style={liveStyles.actionRow}>
          <TouchableOpacity
            style={[liveStyles.undoBtn, (hasUndone || !liveFeed.length) && { opacity: 0.4 }]}
            onPress={undoLastEntry}
            disabled={!liveFeed.length || hasUndone}
            data-testid="btn-undo"
          >
            <Ionicons name="arrow-undo" size={16} color={(!liveFeed.length || hasUndone) ? '#D1D5DB' : Colors.danger} />
            <Text style={[liveStyles.undoBtnText, { color: (!liveFeed.length || hasUndone) ? '#D1D5DB' : Colors.danger }]}>
              {hasUndone ? 'Undo Used' : 'Undo Last'}
            </Text>
          </TouchableOpacity>
          {isBranchMgmt && (
            <TouchableOpacity
              style={liveStyles.bulkBtn}
              onPress={() => { initHourEntries(); setShowBulkEntry(true); }}
              data-testid="btn-bulk-entry"
            >
              <Ionicons name="grid-outline" size={16} color={Colors.primary} />
              <Text style={liveStyles.bulkBtnText}>Bulk Entry</Text>
            </TouchableOpacity>
          )}
          {isBranchMgmt && (
            <TouchableOpacity
              style={[liveStyles.bulkBtn, { backgroundColor: '#FEF3C7' }]}
              onPress={() => { loadTodayLoggers(); setShowAssignLogger(true); }}
              data-testid="btn-assign-logger"
            >
              <Ionicons name="person-add-outline" size={16} color="#B45309" />
              <Text style={[liveStyles.bulkBtnText, { color: '#B45309' }]}>Assign Logger</Text>
            </TouchableOpacity>
          )}
        </View>

        {/* Today's Assigned Loggers */}
        {todayLoggers.length > 0 && (
          <View style={liveStyles.loggerBar} data-testid="today-loggers">
            <Ionicons name="person-circle-outline" size={14} color={Colors.accent} />
            <Text style={liveStyles.loggerBarText}>
              Today's loggers: {todayLoggers.map(l => l.name?.split(' ')[0]).join(', ')}
            </Text>
          </View>
        )}

        {/* Live Feed */}
        <View style={liveStyles.feedSection}>
          <Text style={liveStyles.feedTitle}>Recent Entries</Text>
          {liveFeed.length === 0 ? (
            <Text style={liveStyles.feedEmpty}>No entries yet today. Tap a category to start.</Text>
          ) : (
            liveFeed.map((entry, i) => (
              <View style={[liveStyles.feedItem, i === 0 && liveStyles.feedItemLatest]} key={entry.id} data-testid={`feed-item-${i}`}>
                <View style={[liveStyles.feedDot, { backgroundColor: entry.category === 'purchase' ? '#10B981' : '#3B82F6' }]} />
                <View style={{ flex: 1 }}>
                  <Text style={liveStyles.feedItemText}>
                    <Text style={{ fontWeight: '700' }}>{entry.group_size}</Text>
                    {' '}{entry.category === 'purchase' ? 'Sales' : 'Scheme'}
                    {entry.employee_id !== user?.employee_id && (
                      <Text style={{ color: Colors.textLight }}>{' - '}{entry.employee_name?.split(' ')[0]}</Text>
                    )}
                  </Text>
                </View>
                <Text style={liveStyles.feedTime}>{formatTimestamp(entry.timestamp)}</Text>
              </View>
            ))
          )}
        </View>

        {/* Employee Leaderboard (managers only) */}
        {isManager && s?.employees?.length > 0 && (
          <View style={liveStyles.leaderboard} data-testid="employee-leaderboard">
            <Text style={liveStyles.feedTitle}>Employee Stats Today</Text>
            {s.employees.map((emp: any, i: number) => (
              <View style={liveStyles.leaderRow} key={emp.employee_id}>
                <View style={liveStyles.leaderRank}>
                  <Text style={liveStyles.leaderRankText}>{i + 1}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={liveStyles.leaderName}>{emp.employee_name}</Text>
                  <Text style={liveStyles.leaderDetail}>
                    {emp.groups} groups, {emp.customers} people
                    {emp.purchase_customers > 0 && <Text style={{ color: '#10B981' }}>{' | '}{emp.purchase_customers} sales</Text>}
                    {emp.scheme_customers > 0 && <Text style={{ color: '#3B82F6' }}>{' | '}{emp.scheme_customers} scheme</Text>}
                  </Text>
                </View>
              </View>
            ))}
          </View>
        )}

        {/* Hourly Groups Bar Chart */}
        {s?.hourly && s.hourly.some((h: any) => h.groups > 0) && (
          <View style={[liveStyles.feedSection, { marginBottom: 12 }]} data-testid="hourly-chart">
            <Text style={liveStyles.feedTitle}>Hourly Groups</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false}>
              <BarChart
                data={s.hourly.filter((h: any) => h.groups > 0).map((h: any) => ({
                  value: h.groups,
                  label: h.label,
                  frontColor: '#3B82F6',
                  topLabelComponent: () => (
                    <Text style={{ fontSize: 10, color: Colors.text, marginBottom: 2, fontWeight: '700' }}>{h.groups}</Text>
                  ),
                }))}
                barWidth={32}
                spacing={14}
                noOfSections={4}
                maxValue={Math.ceil(Math.max(...s.hourly.map((h: any) => h.groups), 1) * 1.3)}
                yAxisThickness={1}
                xAxisThickness={1}
                xAxisLabelTextStyle={{ fontSize: 10, color: Colors.textLight }}
                yAxisTextStyle={{ fontSize: 10, color: Colors.textLight }}
                isAnimated
                barBorderRadius={4}
                height={140}
              />
            </ScrollView>
          </View>
        )}
      </View>
    );
  };

  // ═══════════════════════════════════════════════════════
  //  BULK ENTRY MODAL (for managers to backfill data)
  // ═══════════════════════════════════════════════════════
  const renderBulkEntryModal = () => (
    <Modal visible={showBulkEntry} transparent animationType="slide">
      <View style={styles.modalOverlay}>
        <View style={[styles.modalContent, { maxHeight: '85%' }]}>
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
            <Text style={styles.modalTitle}>Bulk Entry (Historical)</Text>
            <TouchableOpacity onPress={() => setShowBulkEntry(false)} data-testid="close-bulk">
              <Ionicons name="close" size={24} color={Colors.textLight} />
            </TouchableOpacity>
          </View>
          <View style={{ flexDirection: 'row', marginBottom: 12 }}>
            <View style={{ flex: 1 }}>
              <Text style={{ fontSize: 11, fontWeight: '600', color: Colors.text, marginBottom: 4 }}>Branch</Text>
              <TouchableOpacity style={styles.pickerBtn} onPress={() => setShowBranchPicker(true)}>
                <Text style={{ fontSize: 13, color: Colors.text }}>{entryBranch || 'Select'}</Text>
                <Ionicons name="chevron-down" size={16} color={Colors.textLight} />
              </TouchableOpacity>
            </View>
            <View style={{ flex: 1, marginLeft: 10 }}>
              <Text style={{ fontSize: 11, fontWeight: '600', color: Colors.text, marginBottom: 4 }}>Date</Text>
              <TextInput style={styles.input} value={entryDate} onChangeText={setEntryDate} placeholder="YYYY-MM-DD" />
            </View>
          </View>
          <ScrollView style={{ flex: 1 }}>
            <View style={{ backgroundColor: Colors.primary, flexDirection: 'row', padding: 10, borderRadius: 8 }}>
              <Text style={{ flex: 1.2, fontSize: 11, fontWeight: '700', color: '#FFF', textAlign: 'center' }}>Time</Text>
              <Text style={{ flex: 1, fontSize: 11, fontWeight: '700', color: '#FFF', textAlign: 'center' }}>Walk-Ins</Text>
              <Text style={{ flex: 1, fontSize: 11, fontWeight: '700', color: '#FFF', textAlign: 'center' }}>Purchases</Text>
            </View>
            {hourEntries.map((entry, idx) => (
              <View style={{ flexDirection: 'row', alignItems: 'center', padding: 8, borderBottomWidth: 0.5, borderBottomColor: '#E5E7EB', backgroundColor: idx % 2 === 0 ? '#F9FAFB' : '#FFF' }} key={entry.hour}>
                <Text style={{ flex: 1.2, fontSize: 12, fontWeight: '600', color: Colors.text }}>{formatHour(entry.hour)}</Text>
                <TextInput
                  style={{ flex: 1, backgroundColor: '#F9FAFB', borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 6, paddingVertical: 6, paddingHorizontal: 8, textAlign: 'center', fontSize: 13, marginHorizontal: 4 }}
                  value={entry.walkIns}
                  onChangeText={(v) => {
                    const updated = [...hourEntries];
                    updated[idx].walkIns = v.replace(/[^0-9]/g, '');
                    setHourEntries(updated);
                  }}
                  keyboardType="numeric"
                  placeholder="0"
                />
                <TextInput
                  style={{ flex: 1, backgroundColor: '#F9FAFB', borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 6, paddingVertical: 6, paddingHorizontal: 8, textAlign: 'center', fontSize: 13, marginHorizontal: 4 }}
                  value={entry.conversions}
                  onChangeText={(v) => {
                    const updated = [...hourEntries];
                    updated[idx].conversions = v.replace(/[^0-9]/g, '');
                    setHourEntries(updated);
                  }}
                  keyboardType="numeric"
                  placeholder="0"
                />
              </View>
            ))}
          </ScrollView>
          <TouchableOpacity
            style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'center', backgroundColor: Colors.success, padding: 14, borderRadius: 10, marginTop: 12 }}
            onPress={saveBulkEntries}
            disabled={saving}
          >
            {saving ? <ActivityIndicator color="#FFF" /> : (
              <>
                <Ionicons name="checkmark-circle" size={18} color="#FFF" />
                <Text style={{ color: '#FFF', fontSize: 14, fontWeight: '700', marginLeft: 6 }}>Save Bulk Data</Text>
              </>
            )}
          </TouchableOpacity>
        </View>
      </View>
    </Modal>
  );

  const renderDailyView = () => {
    if (!analyticsData) return <Text style={styles.noData}>No data for this date</Text>;
    const d = analyticsData;
    return (
      <View>
        <View style={styles.kpiRow}>
          {renderKPI('Total Walk-Ins', d.total_walk_ins, 'people-outline', Colors.info)}
          {renderKPI('Conversions', d.total_conversions, 'cart-outline', Colors.success)}
          {renderKPI('Conv. Rate', `${d.conversion_rate}%`, 'trending-up-outline', Colors.accent)}
          {renderKPI('Peak Hour', d.peak_hour, 'time-outline', Colors.warning)}
        </View>
        {renderChart(d.hourly?.filter((h: any) => h.walk_ins > 0), 'walk_ins', 'label', '#3B82F6', 'Hourly Walk-Ins')}
      </View>
    );
  };

  const renderWeeklyView = () => {
    if (!analyticsData) return <Text style={styles.noData}>No data for this week</Text>;
    const d = analyticsData;
    return (
      <View>
        <Text style={styles.dateRange}>{d.week_start} to {d.week_end}</Text>
        <View style={styles.kpiRow}>
          {renderKPI('Total', d.total_walk_ins, 'people-outline', Colors.info)}
          {renderKPI('Avg/Day', d.avg_daily, 'analytics-outline', Colors.accent)}
          {renderKPI('Peak Day', d.peak_day, 'star-outline', Colors.warning)}
          {renderKPI('Conv. Rate', `${d.conversion_rate}%`, 'trending-up-outline', Colors.success)}
        </View>
        {renderChart(d.daily, 'walk_ins', 'day', '#10B981', 'Day-wise Walk-Ins')}
      </View>
    );
  };

  const renderMonthlyView = () => {
    if (!analyticsData) return <Text style={styles.noData}>No data for this month</Text>;
    const d = analyticsData;
    const months = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    return (
      <View>
        <Text style={styles.dateRange}>{months[d.month]} {d.year}</Text>
        <View style={styles.kpiRow}>
          {renderKPI('Total', d.total_walk_ins, 'people-outline', Colors.info)}
          {renderKPI('Avg/Day', d.avg_daily, 'analytics-outline', Colors.accent)}
          {renderKPI('Peak Date', d.peak_date?.split('-')[2] || '-', 'star-outline', Colors.warning)}
          {renderKPI('Active Days', d.active_days, 'calendar-outline', Colors.success)}
        </View>
        {renderChart(d.weekly_summary, 'walk_ins', 'label', '#F59E0B', 'Weekly Summary')}
        {renderChart(d.daily?.slice(0, 15), 'walk_ins', 'date', '#8B5CF6', 'Daily Breakdown (1-15)')}
        {d.daily?.length > 15 && renderChart(d.daily?.slice(15), 'walk_ins', 'date', '#8B5CF6', 'Daily Breakdown (16+)')}
      </View>
    );
  };

  const renderYearlyView = () => {
    if (!analyticsData) return <Text style={styles.noData}>No data for this year</Text>;
    const d = analyticsData;
    return (
      <View>
        <Text style={styles.dateRange}>Year {d.year}</Text>
        <View style={styles.kpiRow}>
          {renderKPI('Total', d.total_walk_ins, 'people-outline', Colors.info)}
          {renderKPI('Avg/Month', d.avg_monthly, 'analytics-outline', Colors.accent)}
          {renderKPI('Peak Month', d.peak_month, 'star-outline', Colors.warning)}
          {renderKPI('Conv. Rate', `${d.conversion_rate}%`, 'trending-up-outline', Colors.success)}
        </View>
        {renderChart(d.monthly, 'walk_ins', 'label', '#EC4899', 'Monthly Walk-Ins')}
      </View>
    );
  };

  const renderBranchView = () => {
    if (!analyticsData) return <Text style={styles.noData}>No branch data</Text>;
    const d = analyticsData;
    return (
      <View>
        <Text style={styles.dateRange}>Grand Total: {d.grand_total} walk-ins</Text>
        {d.branches?.map((b: any, i: number) => (
          <View style={[styles.branchCard, i === 0 && { borderLeftColor: Colors.success }]} key={b.branch}>
            <View style={styles.branchHeader}>
              <Text style={styles.branchName}>{b.branch}</Text>
              <Text style={styles.branchShare}>{b.share_pct}%</Text>
            </View>
            <View style={styles.branchStats}>
              <View style={styles.branchStat}>
                <Text style={styles.branchStatVal}>{b.walk_ins}</Text>
                <Text style={styles.branchStatLabel}>Walk-Ins</Text>
              </View>
              <View style={styles.branchStat}>
                <Text style={styles.branchStatVal}>{b.conversions}</Text>
                <Text style={styles.branchStatLabel}>Conversions</Text>
              </View>
              <View style={styles.branchStat}>
                <Text style={styles.branchStatVal}>{b.conversion_rate}%</Text>
                <Text style={styles.branchStatLabel}>Conv. Rate</Text>
              </View>
              <View style={styles.branchStat}>
                <Text style={styles.branchStatVal}>{b.avg_daily}</Text>
                <Text style={styles.branchStatLabel}>Avg/Day</Text>
              </View>
            </View>
          </View>
        ))}
      </View>
    );
  };

  const renderInsightsView = () => {
    const categoryColors: Record<string, string> = {
      STAFFING: '#3B82F6', BREAKS: '#10B981', CONVERSION: '#F59E0B',
      PATTERN: '#8B5CF6', ACTION: '#EF4444', ANALYSIS: '#6B7280',
    };
    const priorityColors: Record<string, string> = { HIGH: '#EF4444', MEDIUM: '#F59E0B', LOW: '#10B981' };
    const STORE_HOURS = [9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21];

    return (
      <View>
        <View style={styles.chartContainer}>
          <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 8 }}>
            <Ionicons name="grid-outline" size={16} color={Colors.primary} />
            <Text style={[styles.chartTitle, { marginLeft: 6, marginBottom: 0 }]}>Peak Hours Heatmap</Text>
          </View>
          <Text style={{ fontSize: 10, color: Colors.textLight, marginBottom: 10 }}>Average walk-ins by day & hour (darker = busier)</Text>
          {heatmapData?.grid ? (
            <ScrollView horizontal showsHorizontalScrollIndicator={false}>
              <View>
                <View style={{ flexDirection: 'row', marginLeft: 40 }}>
                  {STORE_HOURS.map(h => (
                    <Text key={h} style={{ width: 32, fontSize: 8, textAlign: 'center', color: Colors.textLight }}>
                      {h > 12 ? `${h-12}P` : h === 12 ? '12P' : `${h}A`}
                    </Text>
                  ))}
                </View>
                {heatmapData.grid.map((row: any) => (
                  <View key={row.day} style={{ flexDirection: 'row', alignItems: 'center', marginVertical: 1 }}>
                    <Text style={{ width: 38, fontSize: 10, fontWeight: '600', color: Colors.text }}>{row.day}</Text>
                    {STORE_HOURS.map((h: number) => {
                      const cell = row.hours[h];
                      const avg = cell?.avg_walk_ins || 0;
                      const intensity = heatmapData.max_avg > 0 ? avg / heatmapData.max_avg : 0;
                      const bg = intensity === 0 ? '#F3F4F6' : intensity < 0.25 ? '#DBEAFE' : intensity < 0.5 ? '#93C5FD' : intensity < 0.75 ? '#3B82F6' : '#1E3A8A';
                      const txtColor = intensity > 0.5 ? '#FFF' : Colors.text;
                      return (
                        <View key={h} style={{ width: 30, height: 24, margin: 1, borderRadius: 3, backgroundColor: bg, justifyContent: 'center', alignItems: 'center' }}>
                          <Text style={{ fontSize: 7, color: txtColor, fontWeight: intensity > 0.5 ? '700' : '400' }}>{avg > 0 ? Math.round(avg) : ''}</Text>
                        </View>
                      );
                    })}
                  </View>
                ))}
                <View style={{ flexDirection: 'row', marginTop: 8, marginLeft: 40, alignItems: 'center' }}>
                  <Text style={{ fontSize: 9, color: Colors.textLight, marginRight: 6 }}>Low</Text>
                  {['#F3F4F6', '#DBEAFE', '#93C5FD', '#3B82F6', '#1E3A8A'].map((c, i) => (
                    <View key={i} style={{ width: 20, height: 10, backgroundColor: c, borderRadius: 2, marginRight: 2 }} />
                  ))}
                  <Text style={{ fontSize: 9, color: Colors.textLight, marginLeft: 4 }}>High</Text>
                </View>
              </View>
            </ScrollView>
          ) : (
            <ActivityIndicator size="small" color={Colors.primary} />
          )}
          {heatmapData?.top_peaks?.length > 0 && (
            <View style={{ marginTop: 12 }}>
              <Text style={{ fontSize: 11, fontWeight: '700', color: Colors.text, marginBottom: 4 }}>Top Peak Slots</Text>
              {heatmapData.top_peaks.map((p: any, i: number) => (
                <View key={i} style={{ flexDirection: 'row', alignItems: 'center', paddingVertical: 3 }}>
                  <View style={{ width: 18, height: 18, borderRadius: 9, backgroundColor: i === 0 ? '#EF4444' : i === 1 ? '#F59E0B' : '#3B82F6', justifyContent: 'center', alignItems: 'center' }}>
                    <Text style={{ color: '#FFF', fontSize: 9, fontWeight: '700' }}>{i + 1}</Text>
                  </View>
                  <Text style={{ fontSize: 12, marginLeft: 8, color: Colors.text }}>
                    <Text style={{ fontWeight: '700' }}>{p.day} {p.hour}</Text> — avg {p.avg} walk-ins
                  </Text>
                </View>
              ))}
            </View>
          )}
        </View>
        <View style={[styles.chartContainer, { borderLeftWidth: 3, borderLeftColor: '#8B5CF6' }]}>
          <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 8 }}>
            <Ionicons name="sparkles" size={16} color="#8B5CF6" />
            <Text style={[styles.chartTitle, { marginLeft: 6, marginBottom: 0, color: '#8B5CF6' }]}>AI Staffing Insights</Text>
          </View>
          {insightsLoading ? (
            <View style={{ padding: 20, alignItems: 'center' }}>
              <ActivityIndicator size="small" color="#8B5CF6" />
              <Text style={{ fontSize: 11, color: Colors.textLight, marginTop: 6 }}>Analyzing patterns with AI...</Text>
            </View>
          ) : aiInsights?.insights?.length > 0 ? (
            aiInsights.insights.map((ins: any, i: number) => (
              <View key={i} style={{ paddingVertical: 8, borderBottomWidth: i < aiInsights.insights.length - 1 ? 0.5 : 0, borderBottomColor: '#E5E7EB' }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 4 }}>
                  <View style={{ paddingHorizontal: 6, paddingVertical: 2, borderRadius: 4, backgroundColor: (categoryColors[ins.category] || '#6B7280') + '20', marginRight: 6 }}>
                    <Text style={{ fontSize: 9, fontWeight: '700', color: categoryColors[ins.category] || '#6B7280' }}>{ins.category}</Text>
                  </View>
                  <View style={{ paddingHorizontal: 5, paddingVertical: 1, borderRadius: 3, backgroundColor: (priorityColors[ins.priority] || '#6B7280') + '20' }}>
                    <Text style={{ fontSize: 8, fontWeight: '700', color: priorityColors[ins.priority] || '#6B7280' }}>{ins.priority}</Text>
                  </View>
                </View>
                <Text style={{ fontSize: 12, color: Colors.text, lineHeight: 18 }}>{ins.recommendation}</Text>
                {ins.time_context && (
                  <View style={{ flexDirection: 'row', alignItems: 'center', marginTop: 3 }}>
                    <Ionicons name="time-outline" size={11} color={Colors.textLight} />
                    <Text style={{ fontSize: 10, color: Colors.textLight, marginLeft: 4 }}>{ins.time_context}</Text>
                  </View>
                )}
              </View>
            ))
          ) : (
            <Text style={styles.noData}>No insights available. Add more walk-in data for AI analysis.</Text>
          )}
        </View>
      </View>
    );
  };

  // ═══════════════════════════════════════════════════════
  //  BILL LINKING VIEW
  // ═══════════════════════════════════════════════════════
  const renderBillLinkView = () => {
    if (billLinkLoading) return <View style={styles.loader}><ActivityIndicator size="large" color={Colors.primary} /></View>;
    const d = billLinkData;
    if (!d) return <Text style={styles.noData}>No data available for this date</Text>;
    const s = d.summary;
    const matchColor = s.match_rate >= 80 ? '#10B981' : s.match_rate >= 50 ? '#F59E0B' : '#EF4444';
    const gapColor = s.gap > 0 ? '#EF4444' : s.gap < 0 ? '#3B82F6' : '#10B981';

    return (
      <View data-testid="bill-link-view">
        {/* Overall Summary */}
        <View style={[styles.chartContainer, { borderLeftWidth: 3, borderLeftColor: matchColor }]}>
          <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 10 }}>
            <Ionicons name="link" size={16} color={Colors.primary} />
            <Text style={[styles.chartTitle, { marginLeft: 6, marginBottom: 0 }]}>Walk-In vs Bills</Text>
          </View>
          <View style={{ flexDirection: 'row', justifyContent: 'space-around', marginBottom: 8 }}>
            <View style={{ alignItems: 'center' }}>
              <Text style={{ fontSize: 28, fontWeight: '800', color: Colors.primary }}>{s.walk_in_groups}</Text>
              <Text style={{ fontSize: 10, color: Colors.textLight }}>Purchase Groups</Text>
            </View>
            <View style={{ alignItems: 'center', justifyContent: 'center' }}>
              <Ionicons name="arrow-forward" size={20} color={Colors.textLight} />
            </View>
            <View style={{ alignItems: 'center' }}>
              <Text style={{ fontSize: 28, fontWeight: '800', color: '#10B981' }}>{s.total_bills}</Text>
              <Text style={{ fontSize: 10, color: Colors.textLight }}>Actual Bills</Text>
            </View>
          </View>
          <View style={{ flexDirection: 'row', justifyContent: 'space-around', paddingTop: 8, borderTopWidth: 1, borderTopColor: '#F3F4F6' }}>
            <View style={{ alignItems: 'center' }}>
              <Text style={{ fontSize: 18, fontWeight: '700', color: matchColor }}>{s.match_rate}%</Text>
              <Text style={{ fontSize: 10, color: Colors.textLight }}>Match Rate</Text>
            </View>
            <View style={{ alignItems: 'center' }}>
              <Text style={{ fontSize: 18, fontWeight: '700', color: gapColor }}>
                {s.gap > 0 ? `+${s.gap}` : s.gap}
              </Text>
              <Text style={{ fontSize: 10, color: Colors.textLight }}>
                {s.gap > 0 ? 'Unmatched' : s.gap < 0 ? 'Extra Bills' : 'Perfect'}
              </Text>
            </View>
            <View style={{ alignItems: 'center' }}>
              <Text style={{ fontSize: 18, fontWeight: '700', color: Colors.accent }}>
                {s.total_bill_amount > 1000 ? `${(s.total_bill_amount / 1000).toFixed(0)}K` : s.total_bill_amount}
              </Text>
              <Text style={{ fontSize: 10, color: Colors.textLight }}>Bill Amount</Text>
            </View>
          </View>
          {s.walk_in_groups === 0 && s.total_bills > 0 && (
            <View style={{ marginTop: 10, padding: 8, backgroundColor: '#EEF2FF', borderRadius: 6 }}>
              <Text style={{ fontSize: 11, color: Colors.primary, textAlign: 'center' }}>
                No walk-in entries for this date. Bills exist from uploaded sales data.
              </Text>
            </View>
          )}
        </View>

        {/* Branch Breakdown */}
        {d.branches?.length > 0 && (
          <View style={styles.chartContainer}>
            <Text style={styles.chartTitle}>Branch Breakdown</Text>
            {d.branches.map((b: any) => {
              const bMatchColor = b.match_rate >= 80 ? '#10B981' : b.match_rate >= 50 ? '#F59E0B' : '#EF4444';
              return (
                <View key={b.branch} style={{ flexDirection: 'row', alignItems: 'center', paddingVertical: 10, borderBottomWidth: 0.5, borderBottomColor: '#F3F4F6' }}>
                  <View style={{ flex: 1.5 }}>
                    <Text style={{ fontSize: 13, fontWeight: '700', color: Colors.primary }}>{b.branch}</Text>
                  </View>
                  <View style={{ flex: 1, alignItems: 'center' }}>
                    <Text style={{ fontSize: 14, fontWeight: '600', color: Colors.text }}>{b.walk_in_groups}</Text>
                    <Text style={{ fontSize: 9, color: Colors.textLight }}>Groups</Text>
                  </View>
                  <View style={{ flex: 1, alignItems: 'center' }}>
                    <Text style={{ fontSize: 14, fontWeight: '600', color: '#10B981' }}>{b.bills}</Text>
                    <Text style={{ fontSize: 9, color: Colors.textLight }}>Bills</Text>
                  </View>
                  <View style={{ flex: 1, alignItems: 'center' }}>
                    <Text style={{ fontSize: 14, fontWeight: '700', color: bMatchColor }}>{b.match_rate}%</Text>
                    <Text style={{ fontSize: 9, color: Colors.textLight }}>Match</Text>
                  </View>
                </View>
              );
            })}
          </View>
        )}

        {/* Employee Breakdown */}
        {d.employees?.length > 0 && (
          <View style={styles.chartContainer}>
            <Text style={styles.chartTitle}>Employee Walk-In vs Bills</Text>
            {d.employees.map((e: any, i: number) => {
              const eGap = e.gap;
              const eGapColor = eGap > 0 ? '#EF4444' : eGap < 0 ? '#3B82F6' : '#10B981';
              return (
                <View key={e.employee_id} style={{ paddingVertical: 10, borderBottomWidth: 0.5, borderBottomColor: '#F3F4F6' }}>
                  <Text style={{ fontSize: 13, fontWeight: '600', color: Colors.text, marginBottom: 4 }}>{e.employee_name}</Text>
                  <View style={{ flexDirection: 'row' }}>
                    <View style={{ flex: 1, alignItems: 'center' }}>
                      <Text style={{ fontSize: 14, fontWeight: '700', color: Colors.primary }}>{e.walk_in_groups}</Text>
                      <Text style={{ fontSize: 9, color: Colors.textLight }}>Groups</Text>
                    </View>
                    <View style={{ flex: 1, alignItems: 'center' }}>
                      <Text style={{ fontSize: 14, fontWeight: '700', color: Colors.info }}>{e.walk_in_customers}</Text>
                      <Text style={{ fontSize: 9, color: Colors.textLight }}>People</Text>
                    </View>
                    <View style={{ flex: 1, alignItems: 'center' }}>
                      <Text style={{ fontSize: 14, fontWeight: '700', color: '#10B981' }}>{e.bills}</Text>
                      <Text style={{ fontSize: 9, color: Colors.textLight }}>Bills</Text>
                    </View>
                    <View style={{ flex: 1, alignItems: 'center' }}>
                      <Text style={{ fontSize: 14, fontWeight: '700', color: eGapColor }}>
                        {eGap > 0 ? `+${eGap}` : eGap}
                      </Text>
                      <Text style={{ fontSize: 9, color: Colors.textLight }}>
                        {eGap > 0 ? 'Gap' : eGap < 0 ? 'Extra' : 'Match'}
                      </Text>
                    </View>
                  </View>
                  {e.bill_amount > 0 && (
                    <Text style={{ fontSize: 10, color: Colors.accent, marginTop: 2 }}>
                      Bill amount: AED {e.bill_amount.toLocaleString()}
                    </Text>
                  )}
                </View>
              );
            })}
          </View>
        )}

        {/* Info note */}
        <View style={{ padding: 12, backgroundColor: '#F0FDF4', borderRadius: 8, marginTop: 4 }}>
          <Text style={{ fontSize: 11, color: '#166534', lineHeight: 16 }}>
            Bill Linking matches walk-in purchase groups logged by employees against actual sales invoices from uploaded Excel data. A positive gap means more walk-ins were logged than bills generated.
          </Text>
        </View>
      </View>
    );
  };

  const renderDateNav = () => {
    if (view === 'entry') return null;
    const changeDate = (delta: number) => {
      if (view === 'daily' || view === 'weekly' || view === 'billlink') {
        const d = new Date(selectedDate);
        d.setDate(d.getDate() + (view === 'weekly' ? delta * 7 : delta));
        setSelectedDate(d.toISOString().split('T')[0]);
      } else if (view === 'monthly' || view === 'branches' || view === 'insights') {
        let m = selectedMonth + delta;
        let y = selectedYear;
        if (m > 12) { m = 1; y++; } else if (m < 1) { m = 12; y--; }
        setSelectedMonth(m); setSelectedYear(y);
      } else if (view === 'yearly') {
        setSelectedYear(selectedYear + delta);
      }
    };
    return (
      <View style={styles.dateNav}>
        <TouchableOpacity onPress={() => changeDate(-1)} style={styles.dateNavBtn} data-testid="date-prev">
          <Ionicons name="chevron-back" size={20} color={Colors.primary} />
        </TouchableOpacity>
        <Text style={styles.dateNavText} data-testid="date-display">
          {(view === 'daily' || view === 'billlink') ? selectedDate : view === 'weekly' ? `Week of ${selectedDate}` :
           view === 'yearly' ? `${selectedYear}` : 
           `${['','Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][selectedMonth]} ${selectedYear}`}
        </Text>
        <TouchableOpacity onPress={() => changeDate(1)} style={styles.dateNavBtn} data-testid="date-next">
          <Ionicons name="chevron-forward" size={20} color={Colors.primary} />
        </TouchableOpacity>
        {view !== 'branches' && (
          <TouchableOpacity onPress={() => setShowFilterBranch(true)} style={styles.filterBtn} data-testid="branch-filter-btn">
            <Ionicons name="funnel-outline" size={16} color={filterBranch ? Colors.accent : Colors.textLight} />
            <Text style={[styles.filterText, filterBranch && { color: Colors.accent }]}>
              {filterBranch || 'All'}
            </Text>
          </TouchableOpacity>
        )}
      </View>
    );
  };

  return (
    <View style={styles.container} data-testid="walk-ins-screen">
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} data-testid="walk-ins-back">
          <Ionicons name="arrow-back" size={24} color={Colors.primary} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Walk-In Tracker</Text>
        <TouchableOpacity onPress={() => {
          setRefreshing(true);
          if (view === 'entry') { loadLiveFeed(); loadShiftSummary(); loadRushStatus(); }
          else if (view === 'billlink') { loadBillLinking(); }
          else loadAnalytics();
          setTimeout(() => setRefreshing(false), 500);
        }} data-testid="walk-ins-refresh">
          <Ionicons name="refresh" size={22} color={Colors.primary} />
        </TouchableOpacity>
      </View>

      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.tabBar}>
        {tabs.map(t => (
          <TouchableOpacity
            key={t.key} style={[styles.tab, view === t.key && styles.tabActive]}
            onPress={() => setView(t.key)} data-testid={`tab-${t.key}`}>
            <Ionicons name={t.icon as any} size={14} color={view === t.key ? Colors.white : Colors.textLight} />
            <Text style={[styles.tabText, view === t.key && styles.tabTextActive]}>{t.label}</Text>
          </TouchableOpacity>
        ))}
      </ScrollView>

      {renderDateNav()}

      <ScrollView style={styles.content} refreshControl={
        <RefreshControl refreshing={refreshing} onRefresh={() => {
          setRefreshing(true);
          if (view === 'entry') { loadLiveFeed(); loadShiftSummary(); loadRushStatus(); }
          else if (view === 'billlink') { loadBillLinking(); }
          else loadAnalytics();
          setTimeout(() => setRefreshing(false), 500);
        }} />
      }>
        {loading && view !== 'entry' && view !== 'billlink' ? (
          <View style={styles.loader}><ActivityIndicator size="large" color={Colors.primary} /></View>
        ) : (
          <>
            {view === 'entry' && renderEntryView()}
            {view === 'daily' && renderDailyView()}
            {view === 'weekly' && renderWeeklyView()}
            {view === 'monthly' && renderMonthlyView()}
            {view === 'yearly' && renderYearlyView()}
            {view === 'branches' && renderBranchView()}
            {view === 'billlink' && renderBillLinkView()}
            {view === 'insights' && renderInsightsView()}
          </>
        )}
        <View style={{ height: 40 }} />
      </ScrollView>

      {/* Bulk Entry Modal */}
      {renderBulkEntryModal()}

      {/* Branch Picker Modal */}
      <Modal visible={showBranchPicker || showFilterBranch} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>Select Branch</Text>
            {showFilterBranch && (
              <TouchableOpacity style={styles.branchOption} onPress={() => { setFilterBranch(''); setShowFilterBranch(false); }}>
                <Text style={[styles.branchOptionText, { color: Colors.info }]}>All Branches</Text>
              </TouchableOpacity>
            )}
            <ScrollView style={{ maxHeight: 400 }}>
              {branches.map(b => (
                <TouchableOpacity key={b} style={styles.branchOption}
                  onPress={() => {
                    if (showFilterBranch) { setFilterBranch(b); setShowFilterBranch(false); }
                    else { setEntryBranch(b); setShowBranchPicker(false); }
                  }}>
                  <Text style={styles.branchOptionText}>{b}</Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
            <TouchableOpacity style={styles.modalClose} onPress={() => { setShowBranchPicker(false); setShowFilterBranch(false); }}>
              <Text style={styles.modalCloseText}>Cancel</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* Assign Logger Modal */}
      <Modal visible={showAssignLogger} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={[styles.modalContent, { maxHeight: '70%' }]}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
              <Text style={styles.modalTitle}>Assign Walk-In Loggers</Text>
              <TouchableOpacity onPress={() => setShowAssignLogger(false)} data-testid="close-assign">
                <Ionicons name="close" size={24} color={Colors.textLight} />
              </TouchableOpacity>
            </View>
            <Text style={{ fontSize: 11, color: Colors.textLight, marginBottom: 10 }}>
              Select 1-3 employees to log walk-ins today. Only assigned loggers can enter data.
            </Text>
            {todayLoggers.length > 0 && (
              <View style={{ backgroundColor: '#F0FDF4', padding: 8, borderRadius: 6, marginBottom: 10 }}>
                <Text style={{ fontSize: 11, fontWeight: '600', color: '#166534' }}>
                  Current: {todayLoggers.map(l => l.name).join(', ')}
                </Text>
              </View>
            )}
            <ScrollView style={{ flex: 1, marginBottom: 12 }}>
              {branchEmployees
                .filter(e => !['chairman', 'md', 'coo', 'superadmin', 'hr'].includes(e.role))
                .map(emp => {
                  const isSelected = selectedLoggers.includes(emp.employee_id);
                  return (
                    <TouchableOpacity
                      key={emp.employee_id}
                      style={{
                        flexDirection: 'row', alignItems: 'center', paddingVertical: 10,
                        borderBottomWidth: 0.5, borderBottomColor: '#F3F4F6',
                        backgroundColor: isSelected ? '#EEF2FF' : 'transparent',
                        paddingHorizontal: 8, borderRadius: 6, marginBottom: 2,
                      }}
                      onPress={() => {
                        if (isSelected) {
                          setSelectedLoggers(prev => prev.filter(id => id !== emp.employee_id));
                        } else if (selectedLoggers.length < 3) {
                          setSelectedLoggers(prev => [...prev, emp.employee_id]);
                        } else {
                          Alert.alert('Limit', 'Maximum 3 loggers per day');
                        }
                      }}
                    >
                      <View style={{
                        width: 22, height: 22, borderRadius: 11, marginRight: 10,
                        backgroundColor: isSelected ? Colors.primary : '#E5E7EB',
                        alignItems: 'center', justifyContent: 'center',
                      }}>
                        {isSelected && <Ionicons name="checkmark" size={14} color="#FFF" />}
                      </View>
                      <View style={{ flex: 1 }}>
                        <Text style={{ fontSize: 13, fontWeight: '600', color: Colors.text }}>{emp.name}</Text>
                        <Text style={{ fontSize: 10, color: Colors.textLight }}>{emp.employee_id} - {emp.role}</Text>
                      </View>
                    </TouchableOpacity>
                  );
                })}
            </ScrollView>
            <Text style={{ fontSize: 10, color: Colors.textLight, textAlign: 'center', marginBottom: 8 }}>
              {selectedLoggers.length}/3 selected
            </Text>
            <TouchableOpacity
              style={{
                flexDirection: 'row', alignItems: 'center', justifyContent: 'center',
                backgroundColor: selectedLoggers.length > 0 ? Colors.primary : '#D1D5DB',
                padding: 14, borderRadius: 10,
              }}
              onPress={assignLoggers}
              disabled={!selectedLoggers.length}
            >
              <Ionicons name="checkmark-circle" size={18} color="#FFF" />
              <Text style={{ color: '#FFF', fontSize: 14, fontWeight: '700', marginLeft: 6 }}>
                Assign {selectedLoggers.length} Logger{selectedLoggers.length !== 1 ? 's' : ''}
              </Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* Set Target Modal */}
      <Modal visible={showSetTarget} transparent animationType="fade">
        <View style={styles.modalOverlay}>
          <View style={[styles.modalContent, { maxHeight: 280 }]}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
              <Text style={styles.modalTitle}>Set Daily Target</Text>
              <TouchableOpacity onPress={() => setShowSetTarget(false)} data-testid="close-target">
                <Ionicons name="close" size={24} color={Colors.textLight} />
              </TouchableOpacity>
            </View>
            <Text style={{ fontSize: 12, color: Colors.textLight, marginBottom: 12 }}>
              Set the daily walk-in groups target for your branch. Progress resets each day.
            </Text>
            <TextInput
              style={{
                borderWidth: 1.5, borderColor: '#E5E7EB', borderRadius: 10, fontSize: 28,
                fontWeight: '700', textAlign: 'center', paddingVertical: 14, marginBottom: 16,
                color: Colors.primary,
              }}
              value={targetInput}
              onChangeText={(v) => setTargetInput(v.replace(/[^0-9]/g, ''))}
              keyboardType="numeric"
              placeholder="50"
              placeholderTextColor="#D1D5DB"
              data-testid="target-input"
            />
            <TouchableOpacity
              style={{
                flexDirection: 'row', alignItems: 'center', justifyContent: 'center',
                backgroundColor: targetInput ? Colors.primary : '#D1D5DB',
                padding: 14, borderRadius: 10,
              }}
              onPress={saveTarget}
              disabled={!targetInput}
              data-testid="btn-save-target"
            >
              <Ionicons name="flag" size={18} color="#FFF" />
              <Text style={{ color: '#FFF', fontSize: 14, fontWeight: '700', marginLeft: 6 }}>Save Target</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>
    </View>
  );
}

// ═══════════════════════════════════════════════════════
//  LIVE COUNTER STYLES
// ═══════════════════════════════════════════════════════
const liveStyles = StyleSheet.create({
  rushBanner: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', backgroundColor: '#EF4444', paddingVertical: 10, borderRadius: 8, marginBottom: 8 },
  rushText: { color: '#FFF', fontWeight: '800', fontSize: 13, marginLeft: 6, letterSpacing: 0.5 },
  staffBar: { flexDirection: 'row', alignItems: 'center', backgroundColor: '#EEF2FF', paddingVertical: 8, paddingHorizontal: 12, borderRadius: 8, marginBottom: 8 },
  staffText: { fontSize: 12, color: Colors.primary, marginLeft: 6, flex: 1 },
  staffAlert: { backgroundColor: '#FEE2E2', paddingHorizontal: 8, paddingVertical: 3, borderRadius: 6 },
  staffAlertText: { fontSize: 10, fontWeight: '700', color: '#EF4444' },
  loggerBar: { flexDirection: 'row', alignItems: 'center', backgroundColor: '#FFFBEB', paddingVertical: 6, paddingHorizontal: 12, borderRadius: 8, marginBottom: 8 },
  loggerBarText: { fontSize: 11, color: '#92400E', marginLeft: 6 },
  flashBanner: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', backgroundColor: '#10B981', paddingVertical: 8, borderRadius: 8, marginBottom: 8 },
  flashText: { color: '#FFF', fontWeight: '700', fontSize: 14, marginLeft: 6 },
  summaryBanner: { backgroundColor: Colors.white, borderRadius: 12, padding: 14, marginBottom: 10, borderWidth: 1, borderColor: '#E5E7EB' },
  summaryTitle: { fontSize: 11, fontWeight: '700', color: Colors.textLight, textTransform: 'uppercase', letterSpacing: 1, marginBottom: 8 },
  summaryRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-around' },
  summaryItem: { alignItems: 'center', flex: 1 },
  summaryVal: { fontSize: 22, fontWeight: '800', color: Colors.text },
  summaryLabel: { fontSize: 10, color: Colors.textLight, marginTop: 2 },
  summaryDivider: { width: 1, height: 30, backgroundColor: '#E5E7EB' },
  displayArea: { alignItems: 'center', paddingVertical: 16, backgroundColor: Colors.white, borderRadius: 12, marginBottom: 10, borderWidth: 1, borderColor: '#E5E7EB' },
  displayHint: { fontSize: 12, color: Colors.textLight, marginBottom: 4 },
  displayNumber: { fontSize: 72, fontWeight: '800', color: Colors.primary, fontVariant: ['tabular-nums'] },
  categoryRow: { flexDirection: 'row', gap: 10, marginBottom: 10 },
  categoryBtn: { flex: 1, alignItems: 'center', justifyContent: 'center', paddingVertical: 20, borderRadius: 14, elevation: 2, shadowColor: '#000', shadowOffset: { width: 0, height: 2 }, shadowOpacity: 0.1, shadowRadius: 4 },
  categoryBtnText: { color: '#FFF', fontSize: 17, fontWeight: '800', marginTop: 4, letterSpacing: 1 },
  categoryBtnSub: { color: 'rgba(255,255,255,0.8)', fontSize: 11, marginTop: 2 },
  numpad: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, marginBottom: 10, justifyContent: 'center' },
  numKey: { width: '30%', height: 72, backgroundColor: Colors.white, borderRadius: 14, alignItems: 'center', justifyContent: 'center', borderWidth: 1.5, borderColor: '#E5E7EB' },
  numKeyText: { fontSize: 36, fontWeight: '700', color: Colors.text },
  actionRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 },
  undoBtn: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 14, paddingVertical: 8, borderRadius: 8, backgroundColor: '#FEE2E2' },
  undoBtnText: { fontSize: 12, fontWeight: '600', marginLeft: 4 },
  bulkBtn: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 14, paddingVertical: 8, borderRadius: 8, backgroundColor: '#EEF2FF' },
  bulkBtnText: { fontSize: 12, fontWeight: '600', marginLeft: 4, color: Colors.primary },
  feedSection: { backgroundColor: Colors.white, borderRadius: 12, padding: 14, marginBottom: 12, borderWidth: 1, borderColor: '#E5E7EB' },
  feedTitle: { fontSize: 13, fontWeight: '700', color: Colors.text, marginBottom: 10 },
  feedEmpty: { textAlign: 'center', color: Colors.textLight, fontSize: 12, padding: 20 },
  feedItem: { flexDirection: 'row', alignItems: 'center', paddingVertical: 8, borderBottomWidth: 0.5, borderBottomColor: '#F3F4F6' },
  feedItemLatest: { backgroundColor: '#F0FDF4', marginHorizontal: -14, paddingHorizontal: 14, borderRadius: 6 },
  feedDot: { width: 8, height: 8, borderRadius: 4, marginRight: 10 },
  feedItemText: { fontSize: 13, color: Colors.text },
  feedTime: { fontSize: 11, color: Colors.textLight, marginLeft: 8 },
  leaderboard: { backgroundColor: Colors.white, borderRadius: 12, padding: 14, marginBottom: 12, borderWidth: 1, borderColor: '#E5E7EB' },
  leaderRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 8, borderBottomWidth: 0.5, borderBottomColor: '#F3F4F6' },
  leaderRank: { width: 24, height: 24, borderRadius: 12, backgroundColor: Colors.primary, alignItems: 'center', justifyContent: 'center', marginRight: 10 },
  leaderRankText: { color: '#FFF', fontSize: 11, fontWeight: '700' },
  leaderName: { fontSize: 13, fontWeight: '600', color: Colors.text },
  leaderDetail: { fontSize: 11, color: Colors.textLight, marginTop: 2 },
  targetBar: { backgroundColor: Colors.white, borderRadius: 12, padding: 14, marginBottom: 10, borderWidth: 1.5, borderColor: '#C5A572' },
  progressTrack: { height: 10, backgroundColor: '#F3F4F6', borderRadius: 5, overflow: 'hidden' as const },
  progressFill: { height: 10, borderRadius: 5 },
  setTargetBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', backgroundColor: '#EEF2FF', paddingVertical: 10, borderRadius: 10, marginBottom: 10, borderWidth: 1, borderColor: '#E5E7EB', borderStyle: 'dashed' as const },
});

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.bg },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', padding: 16, paddingTop: 50, backgroundColor: Colors.white },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.primary },
  tabBar: { backgroundColor: Colors.white, paddingHorizontal: 12, paddingVertical: 8, maxHeight: 48 },
  tab: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 12, paddingVertical: 6, borderRadius: 16, marginRight: 8, backgroundColor: '#F3F4F6' },
  tabActive: { backgroundColor: Colors.primary },
  tabText: { fontSize: 12, color: Colors.textLight, marginLeft: 4 },
  tabTextActive: { color: Colors.white, fontWeight: '600' },
  dateNav: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', padding: 10, backgroundColor: Colors.white, borderBottomWidth: 1, borderBottomColor: '#E5E7EB' },
  dateNavBtn: { padding: 6 },
  dateNavText: { fontSize: 14, fontWeight: '600', color: Colors.primary, marginHorizontal: 16 },
  filterBtn: { flexDirection: 'row', alignItems: 'center', marginLeft: 12, paddingHorizontal: 10, paddingVertical: 4, borderRadius: 12, backgroundColor: '#F3F4F6' },
  filterText: { fontSize: 11, color: Colors.textLight, marginLeft: 4 },
  content: { flex: 1, padding: 12 },
  loader: { padding: 60, alignItems: 'center' },
  noData: { textAlign: 'center', color: Colors.textLight, padding: 40, fontSize: 14 },
  kpiRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 12 },
  kpiCard: { flex: 1, minWidth: '45%', backgroundColor: Colors.white, padding: 12, borderRadius: 10, borderLeftWidth: 3, alignItems: 'center' },
  kpiValue: { fontSize: 20, fontWeight: '800', color: Colors.text, marginTop: 4 },
  kpiLabel: { fontSize: 10, color: Colors.textLight, marginTop: 2 },
  chartContainer: { backgroundColor: Colors.white, borderRadius: 10, padding: 12, marginBottom: 12 },
  chartTitle: { fontSize: 13, fontWeight: '700', color: Colors.text, marginBottom: 8 },
  dateRange: { textAlign: 'center', color: Colors.textLight, fontSize: 12, marginBottom: 8 },
  pickerBtn: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', backgroundColor: Colors.white, borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 8, padding: 10 },
  input: { backgroundColor: Colors.white, borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 8, padding: 10, fontSize: 13 },
  branchCard: { backgroundColor: Colors.white, borderRadius: 10, padding: 14, marginBottom: 10, borderLeftWidth: 4, borderLeftColor: Colors.info },
  branchHeader: { flexDirection: 'row', justifyContent: 'space-between', marginBottom: 8 },
  branchName: { fontSize: 14, fontWeight: '700', color: Colors.primary },
  branchShare: { fontSize: 14, fontWeight: '700', color: Colors.accent },
  branchStats: { flexDirection: 'row', justifyContent: 'space-between' },
  branchStat: { alignItems: 'center', flex: 1 },
  branchStatVal: { fontSize: 14, fontWeight: '700', color: Colors.text },
  branchStatLabel: { fontSize: 9, color: Colors.textLight, marginTop: 2 },
  modalOverlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.5)', justifyContent: 'flex-end' },
  modalContent: { backgroundColor: Colors.white, borderTopLeftRadius: 16, borderTopRightRadius: 16, padding: 20, maxHeight: '60%' },
  modalTitle: { fontSize: 16, fontWeight: '700', color: Colors.primary, marginBottom: 12 },
  branchOption: { paddingVertical: 12, borderBottomWidth: 0.5, borderBottomColor: '#E5E7EB' },
  branchOptionText: { fontSize: 14, color: Colors.text },
  modalClose: { marginTop: 12, alignItems: 'center', paddingVertical: 12, backgroundColor: '#F3F4F6', borderRadius: 8 },
  modalCloseText: { fontSize: 14, fontWeight: '600', color: Colors.textLight },
});
