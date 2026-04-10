import React, { useState, useEffect, useCallback } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput,
  ActivityIndicator, RefreshControl, Modal, Alert, Platform
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useAuthStore } from '../store/authStore';
import { api } from '../services/api';
import { BarChart } from 'react-native-gifted-charts';

const Colors = { primary: '#1B2B5A', accent: '#C5A572', bg: '#F5F5F7', white: '#FFFFFF', text: '#1A1A2E', textLight: '#6B7280', success: '#10B981', danger: '#EF4444', warning: '#F59E0B', info: '#3B82F6' };

type ViewMode = 'entry' | 'daily' | 'weekly' | 'monthly' | 'yearly' | 'branches' | 'insights';

export default function WalkInsScreen() {
  const user = useAuthStore((state) => state.user);
  const router = useRouter();
  const [view, setView] = useState<ViewMode>('daily');
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  // Entry form state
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
  const [selectedDate, setSelectedDate] = useState(new Date().toISOString().split('T')[0]);
  const [selectedYear, setSelectedYear] = useState(new Date().getFullYear());
  const [selectedMonth, setSelectedMonth] = useState(new Date().getMonth() + 1);
  const [filterBranch, setFilterBranch] = useState('');
  const [showFilterBranch, setShowFilterBranch] = useState(false);
  const [saving, setSaving] = useState(false);

  const canEntry = ['manager', 'employee', 'hod', 'superadmin', 'coo', 'md', 'chairman', 'director', 'cluster_director', 'zonal_director', 'hr'].includes(user?.role || '');
  const isOperational = ['coo', 'md', 'chairman', 'superadmin', 'hr'].includes(user?.role || '');

  useEffect(() => { loadBranches(); }, []);
  useEffect(() => { if (view !== 'entry') loadAnalytics(); }, [view, selectedDate, selectedYear, selectedMonth, filterBranch]);

  const loadBranches = async () => {
    try {
      const res = await api.get(`/walk-ins/branches?employee_id=${user?.employee_id}`);
      setBranches(res.data.all_branches || []);
      if (!entryBranch && res.data.all_branches?.length) setEntryBranch(res.data.all_branches[0]);
    } catch {}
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
        // Load heatmap
        const heatRes = await api.get(`/walk-ins/analytics/heatmap?employee_id=${eid}&date_from=${from}&date_to=${today}${branchParam}`);
        setHeatmapData(heatRes.data);
        res = { data: heatRes.data };
        // Load AI insights in background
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
    for (let h = 9; h <= 22; h++) {
      storeHours.push({ hour: h, walkIns: '', conversions: '' });
    }
    setHourEntries(storeHours);
  };

  useEffect(() => { if (view === 'entry') initHourEntries(); }, [view]);

  const saveEntries = async () => {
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
    } catch (e: any) { Alert.alert('Error', e.message || 'Failed to save'); }
    setSaving(false);
  };

  const formatHour = (h: number) => {
    const suffix = h >= 12 ? 'PM' : 'AM';
    const hour12 = h > 12 ? h - 12 : h === 0 ? 12 : h;
    return `${hour12}:00 ${suffix}`;
  };

  const tabs: {key: ViewMode; label: string; icon: string}[] = [
    ...(canEntry ? [{ key: 'entry' as ViewMode, label: 'Entry', icon: 'add-circle-outline' }] : []),
    { key: 'daily', label: 'Daily', icon: 'today-outline' },
    { key: 'weekly', label: 'Weekly', icon: 'calendar-outline' },
    { key: 'monthly', label: 'Monthly', icon: 'bar-chart-outline' },
    { key: 'yearly', label: 'Yearly', icon: 'stats-chart-outline' },
    ...(isOperational ? [{ key: 'branches' as ViewMode, label: 'Branches', icon: 'business-outline' }] : []),
    { key: 'insights', label: 'AI Insights', icon: 'sparkles-outline' },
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

  const renderEntryView = () => (
    <View>
      <View style={styles.entryHeader}>
        <Text style={styles.sectionTitle}>Record Walk-Ins</Text>
        <Text style={styles.sectionSub}>Enter hourly foot traffic for your store</Text>
      </View>
      <View style={styles.fieldRow}>
        <View style={{ flex: 1 }}>
          <Text style={styles.fieldLabel}>Branch</Text>
          <TouchableOpacity style={styles.pickerBtn} onPress={() => setShowBranchPicker(true)} data-testid="entry-branch-picker">
            <Text style={styles.pickerText}>{entryBranch || 'Select Branch'}</Text>
            <Ionicons name="chevron-down" size={16} color={Colors.textLight} />
          </TouchableOpacity>
        </View>
        <View style={{ flex: 1, marginLeft: 10 }}>
          <Text style={styles.fieldLabel}>Date</Text>
          <TextInput style={styles.input} value={entryDate} onChangeText={setEntryDate} placeholder="YYYY-MM-DD" data-testid="entry-date" />
        </View>
      </View>
      <View style={styles.hourGrid}>
        <View style={styles.hourHeader}>
          <Text style={[styles.hourHeaderText, { flex: 1.2 }]}>Time</Text>
          <Text style={[styles.hourHeaderText, { flex: 1 }]}>Walk-Ins</Text>
          <Text style={[styles.hourHeaderText, { flex: 1 }]}>Purchases</Text>
        </View>
        {hourEntries.map((entry, idx) => (
          <View style={[styles.hourRow, idx % 2 === 0 && { backgroundColor: '#F9FAFB' }]} key={entry.hour}>
            <Text style={[styles.hourLabel, { flex: 1.2 }]}>{formatHour(entry.hour)}</Text>
            <TextInput
              style={[styles.hourInput, { flex: 1 }]}
              value={entry.walkIns}
              onChangeText={(v) => {
                const updated = [...hourEntries];
                updated[idx].walkIns = v.replace(/[^0-9]/g, '');
                setHourEntries(updated);
              }}
              keyboardType="numeric"
              placeholder="0"
              data-testid={`entry-walkins-${entry.hour}`}
            />
            <TextInput
              style={[styles.hourInput, { flex: 1 }]}
              value={entry.conversions}
              onChangeText={(v) => {
                const updated = [...hourEntries];
                updated[idx].conversions = v.replace(/[^0-9]/g, '');
                setHourEntries(updated);
              }}
              keyboardType="numeric"
              placeholder="0"
              data-testid={`entry-conversions-${entry.hour}`}
            />
          </View>
        ))}
      </View>
      <TouchableOpacity style={styles.saveBtn} onPress={saveEntries} disabled={saving} data-testid="save-walkins-btn">
        {saving ? <ActivityIndicator color="#FFF" /> : (
          <>
            <Ionicons name="checkmark-circle" size={18} color="#FFF" />
            <Text style={styles.saveBtnText}>Save Walk-In Data</Text>
          </>
        )}
      </TouchableOpacity>
    </View>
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
        {/* Heatmap Section */}
        <View style={styles.chartContainer}>
          <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 8 }}>
            <Ionicons name="grid-outline" size={16} color={Colors.primary} />
            <Text style={[styles.chartTitle, { marginLeft: 6, marginBottom: 0 }]}>Peak Hours Heatmap</Text>
          </View>
          <Text style={{ fontSize: 10, color: Colors.textLight, marginBottom: 10 }}>Average walk-ins by day & hour (darker = busier)</Text>
          
          {heatmapData?.grid ? (
            <ScrollView horizontal showsHorizontalScrollIndicator={false}>
              <View>
                {/* Hour headers */}
                <View style={{ flexDirection: 'row', marginLeft: 40 }}>
                  {STORE_HOURS.map(h => (
                    <Text key={h} style={{ width: 32, fontSize: 8, textAlign: 'center', color: Colors.textLight }}>
                      {h > 12 ? `${h-12}P` : h === 12 ? '12P' : `${h}A`}
                    </Text>
                  ))}
                </View>
                {/* Grid rows */}
                {heatmapData.grid.map((row: any) => (
                  <View key={row.day} style={{ flexDirection: 'row', alignItems: 'center', marginVertical: 1 }}>
                    <Text style={{ width: 38, fontSize: 10, fontWeight: '600', color: Colors.text }}>{row.day}</Text>
                    {STORE_HOURS.map((h: number) => {
                      const cell = row.hours[h];
                      const avg = cell?.avg_walk_ins || 0;
                      const intensity = heatmapData.max_avg > 0 ? avg / heatmapData.max_avg : 0;
                      const bg = intensity === 0 ? '#F3F4F6' : 
                        intensity < 0.25 ? '#DBEAFE' : 
                        intensity < 0.5 ? '#93C5FD' : 
                        intensity < 0.75 ? '#3B82F6' : '#1E3A8A';
                      const txtColor = intensity > 0.5 ? '#FFF' : Colors.text;
                      return (
                        <View key={h} style={{
                          width: 30, height: 24, margin: 1, borderRadius: 3,
                          backgroundColor: bg, justifyContent: 'center', alignItems: 'center',
                        }}>
                          <Text style={{ fontSize: 7, color: txtColor, fontWeight: intensity > 0.5 ? '700' : '400' }}>
                            {avg > 0 ? Math.round(avg) : ''}
                          </Text>
                        </View>
                      );
                    })}
                  </View>
                ))}
                {/* Legend */}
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

          {/* Top Peaks */}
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

        {/* AI Insights Section */}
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

  const renderDateNav = () => {
    if (view === 'entry') return null;
    const changeDate = (delta: number) => {
      if (view === 'daily' || view === 'weekly') {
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
          {view === 'daily' ? selectedDate : view === 'weekly' ? `Week of ${selectedDate}` :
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
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} data-testid="walk-ins-back">
          <Ionicons name="arrow-back" size={24} color={Colors.primary} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Walk-In Tracker</Text>
        <TouchableOpacity onPress={() => { setRefreshing(true); loadAnalytics().finally(() => setRefreshing(false)); }} data-testid="walk-ins-refresh">
          <Ionicons name="refresh" size={22} color={Colors.primary} />
        </TouchableOpacity>
      </View>

      {/* Tabs */}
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

      {/* Date Navigation */}
      {renderDateNav()}

      {/* Content */}
      <ScrollView style={styles.content} refreshControl={
        <RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); loadAnalytics().finally(() => setRefreshing(false)); }} />
      }>
        {loading ? (
          <View style={styles.loader}><ActivityIndicator size="large" color={Colors.primary} /></View>
        ) : (
          <>
            {view === 'entry' && renderEntryView()}
            {view === 'daily' && renderDailyView()}
            {view === 'weekly' && renderWeeklyView()}
            {view === 'monthly' && renderMonthlyView()}
            {view === 'yearly' && renderYearlyView()}
            {view === 'branches' && renderBranchView()}
            {view === 'insights' && renderInsightsView()}
          </>
        )}
        <View style={{ height: 40 }} />
      </ScrollView>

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
    </View>
  );
}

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
  // Entry view
  entryHeader: { marginBottom: 12 },
  sectionTitle: { fontSize: 16, fontWeight: '700', color: Colors.primary },
  sectionSub: { fontSize: 12, color: Colors.textLight, marginTop: 2 },
  fieldRow: { flexDirection: 'row', marginBottom: 12 },
  fieldLabel: { fontSize: 11, fontWeight: '600', color: Colors.text, marginBottom: 4 },
  pickerBtn: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', backgroundColor: Colors.white, borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 8, padding: 10 },
  pickerText: { fontSize: 13, color: Colors.text },
  input: { backgroundColor: Colors.white, borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 8, padding: 10, fontSize: 13 },
  hourGrid: { backgroundColor: Colors.white, borderRadius: 10, overflow: 'hidden', marginBottom: 12 },
  hourHeader: { flexDirection: 'row', backgroundColor: Colors.primary, padding: 10 },
  hourHeaderText: { fontSize: 11, fontWeight: '700', color: Colors.white, textAlign: 'center' },
  hourRow: { flexDirection: 'row', alignItems: 'center', padding: 8, borderBottomWidth: 0.5, borderBottomColor: '#E5E7EB' },
  hourLabel: { fontSize: 12, fontWeight: '600', color: Colors.text },
  hourInput: { backgroundColor: '#F9FAFB', borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 6, paddingVertical: 6, paddingHorizontal: 8, textAlign: 'center', fontSize: 13, marginHorizontal: 4 },
  saveBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', backgroundColor: Colors.success, padding: 14, borderRadius: 10 },
  saveBtnText: { color: Colors.white, fontSize: 14, fontWeight: '700', marginLeft: 6 },
  // Branch comparison
  branchCard: { backgroundColor: Colors.white, borderRadius: 10, padding: 14, marginBottom: 10, borderLeftWidth: 4, borderLeftColor: Colors.info },
  branchHeader: { flexDirection: 'row', justifyContent: 'space-between', marginBottom: 8 },
  branchName: { fontSize: 14, fontWeight: '700', color: Colors.primary },
  branchShare: { fontSize: 14, fontWeight: '700', color: Colors.accent },
  branchStats: { flexDirection: 'row', justifyContent: 'space-between' },
  branchStat: { alignItems: 'center', flex: 1 },
  branchStatVal: { fontSize: 14, fontWeight: '700', color: Colors.text },
  branchStatLabel: { fontSize: 9, color: Colors.textLight, marginTop: 2 },
  // Modal
  modalOverlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.5)', justifyContent: 'flex-end' },
  modalContent: { backgroundColor: Colors.white, borderTopLeftRadius: 16, borderTopRightRadius: 16, padding: 20, maxHeight: '60%' },
  modalTitle: { fontSize: 16, fontWeight: '700', color: Colors.primary, marginBottom: 12 },
  branchOption: { paddingVertical: 12, borderBottomWidth: 0.5, borderBottomColor: '#E5E7EB' },
  branchOptionText: { fontSize: 14, color: Colors.text },
  modalClose: { marginTop: 12, alignItems: 'center', paddingVertical: 12, backgroundColor: '#F3F4F6', borderRadius: 8 },
  modalCloseText: { fontSize: 14, fontWeight: '600', color: Colors.textLight },
});
