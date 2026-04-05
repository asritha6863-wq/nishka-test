import React, { useState, useEffect, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';

const MONTH_NAMES = ['', 'January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const MONTH_SHORT = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export default function SalesTab() {
  const user = useAuthStore((s) => s.user);
  const [month, setMonth] = useState(new Date().getMonth() + 1);
  const [year, setYear] = useState(new Date().getFullYear());
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState('');
  const [expandedBranch, setExpandedBranch] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      setError('');
      const res = await api.get(`/sales-dashboard/my-dashboard?employee_id=${user?.employee_id}&month=${month}&year=${year}`);
      setData(res.data);
    } catch (e: any) {
      setError(e?.message || 'Failed to load data');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [month, year, user]);

  useEffect(() => { setLoading(true); loadData(); }, [loadData]);

  const onRefresh = () => { setRefreshing(true); loadData(); };
  const prevMonth = () => { if (month === 1) { setMonth(12); setYear(y => y - 1); } else { setMonth(m => m - 1); } };
  const nextMonth = () => { if (month === 12) { setMonth(1); setYear(y => y + 1); } else { setMonth(m => m + 1); } };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View>
      </SafeAreaView>
    );
  }

  // HO employees: no dashboard
  if (data?.access === 'none') {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.center}>
          <Text style={styles.emptyTitle}>Sales Dashboard</Text>
          <Text style={styles.emptyText}>{data.reason || 'Not available for your role.'}</Text>
        </View>
      </SafeAreaView>
    );
  }

  const access = data?.access || 'employee';
  const myData = data?.my_data;
  const totalPeople = data?.total_salespeople || 0;
  const canDrillDown = access !== 'employee';

  // Format last data date
  const lastDate = data?.last_data_date;
  const lastDateFormatted = lastDate ? lastDate.split('-').reverse().join('/') : null;

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}>
        {/* Header */}
        <View style={styles.header}>
          <Text style={styles.headerTitle}>Sales Dashboard</Text>
          <Text style={styles.headerSub}>{user?.name || 'Sales Performance'}</Text>
          {lastDateFormatted && (
            <Text style={styles.lastDateBadge}>Data till {lastDateFormatted}</Text>
          )}
        </View>

        {/* Month Selector */}
        <View style={styles.monthSelector}>
          <TouchableOpacity onPress={prevMonth} style={styles.monthBtn}>
            <Text style={styles.monthBtnText}>{'<'}</Text>
          </TouchableOpacity>
          <Text style={styles.monthLabel}>{MONTH_NAMES[month]} {year}</Text>
          <TouchableOpacity onPress={nextMonth} style={styles.monthBtn}>
            <Text style={styles.monthBtnText}>{'>'}</Text>
          </TouchableOpacity>
        </View>

        {error ? <Text style={styles.errorText}>{error}</Text> : null}

        {/* Access level badge */}
        {access !== 'employee' && (
          <View style={styles.accessBadge}>
            <Text style={styles.accessText}>
              {access === 'full' ? 'All Branches' : access === 'director' ? 'Your Stores' : 'Your Branch'}
            </Text>
          </View>
        )}

        {/* My Performance Card */}
        {myData ? <MyPerformanceCard data={myData} totalPeople={totalPeople} /> : null}

        {/* Branch Summary with Drill-Down */}
        {canDrillDown && data?.branch_summary?.length > 0 ? (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>
              {access === 'full' ? 'All Branches' : 'Your Stores'}
            </Text>
            {data.branch_summary.map((bs: any) => (
              <BranchDrillDown
                key={bs.branch}
                data={bs}
                expanded={expandedBranch === bs.branch}
                onToggle={() => setExpandedBranch(expandedBranch === bs.branch ? null : bs.branch)}
                myName={myData?.sales_person}
              />
            ))}
          </View>
        ) : null}

        {/* Rankings (for roles with team view, show outside drill-down too) */}
        {canDrillDown && data?.salespeople?.length > 0 ? (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Overall Rankings</Text>
            {data.salespeople.slice(0, 20).map((sp: any) => (
              <RankingRow key={sp.sales_person} data={sp} isMe={sp.sales_person === myData?.sales_person} />
            ))}
            {data.salespeople.length > 20 && (
              <Text style={styles.moreText}>+ {data.salespeople.length - 20} more salespeople</Text>
            )}
          </View>
        ) : null}

        {/* Employee-only: own ranking among peers */}
        {access === 'employee' && myData ? (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Your Ranking</Text>
            <View style={styles.rankHighlight}>
              <Text style={styles.rankHighlightNum}>#{myData.rank}</Text>
              <Text style={styles.rankHighlightLabel}>out of {totalPeople} salespeople</Text>
            </View>
            {myData.incentive ? <IncentiveBreakdown data={myData} /> : null}
          </View>
        ) : null}

        {/* No data */}
        {!data?.branch_summary?.length && !myData && !error ? (
          <View style={styles.emptyCard}>
            <Text style={styles.emptyTitle}>No Sales Data</Text>
            <Text style={styles.emptyText}>No sales data available for {MONTH_SHORT[month]} {year}. Data is uploaded via the Admin Portal.</Text>
          </View>
        ) : null}

        <View style={{ height: 40 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

// ===== SUB-COMPONENTS =====

function MyPerformanceCard({ data, totalPeople }: { data: any; totalPeople: number }) {
  const achColor = data.achievement_pct >= 100 ? '#2d6a4f' : data.achievement_pct >= 80 ? '#e9c46a' : data.achievement_pct >= 60 ? '#f4a261' : Colors.error;
  const barWidth = Math.min(data.achievement_pct, 100);

  return (
    <View style={styles.myCard}>
      <View style={styles.myCardHeader}>
        <View>
          <Text style={styles.myCardTitle}>My Performance</Text>
          <Text style={styles.myCardBranch}>{data.branch}</Text>
        </View>
        <View style={styles.rankBadge}>
          <Text style={styles.rankNumber}>#{data.rank}</Text>
          <Text style={styles.rankOf}>of {totalPeople}</Text>
        </View>
      </View>

      {/* Achievement */}
      {data.target_amount > 0 ? (
        <View style={styles.achSection}>
          <View style={styles.achRow}>
            <Text style={styles.achLabel}>Target Achievement</Text>
            <Text style={[styles.achPct, { color: achColor }]}>{data.achievement_pct}%</Text>
          </View>
          <View style={styles.progressBar}>
            <View style={[styles.progressFill, { width: `${barWidth}%`, backgroundColor: achColor }]} />
          </View>
        </View>
      ) : null}

      {/* Key Metrics */}
      <View style={styles.metricsGrid}>
        <MetricBox label="Total Sales" value={`AED ${data.total_sales.toLocaleString(undefined, { minimumFractionDigits: 2 })}`} color={Colors.primary} />
        <MetricBox label="Target" value={data.target_amount > 0 ? `AED ${data.target_amount.toLocaleString()}` : 'Not Set'} color="#555" />
        <MetricBox label="Profit" value={`AED ${data.total_profit.toLocaleString(undefined, { minimumFractionDigits: 2 })}`} color={data.total_profit >= 0 ? '#2d6a4f' : Colors.error} />
        <MetricBox label="Incentive" value={`AED ${data.incentive.total_incentive.toLocaleString(undefined, { minimumFractionDigits: 2 })}`} color="#4361ee" />
        <MetricBox label="Gross Weight" value={`${data.total_gross_wt.toFixed(3)} gm`} color="#e9c46a" />
        <MetricBox label="Bills" value={`${data.total_bills}`} color="#555" />
      </View>
    </View>
  );
}

function MetricBox({ label, value, color }: { label: string; value: string; color: string }) {
  return (
    <View style={styles.metricBox}>
      <Text style={styles.metricLabel}>{label}</Text>
      <Text style={[styles.metricValue, { color }]} numberOfLines={1}>{value}</Text>
    </View>
  );
}

function BranchDrillDown({ data, expanded, onToggle, myName }: { data: any; expanded: boolean; onToggle: () => void; myName?: string }) {
  const achColor = data.achievement_pct >= 100 ? '#2d6a4f' : data.achievement_pct >= 80 ? '#e9c46a' : '#e76f51';
  const spList = data.salespeople || [];

  return (
    <View style={styles.branchCard}>
      <TouchableOpacity onPress={onToggle} activeOpacity={0.7}>
        <View style={styles.branchHeader}>
          <Text style={styles.branchName}>{data.branch}</Text>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
            {data.target_amount > 0 ? (
              <Text style={[styles.branchAch, { color: achColor }]}>{data.achievement_pct}%</Text>
            ) : null}
            <Text style={{ color: '#888', fontSize: 12 }}>{expanded ? '\u25B2' : '\u25BC'}</Text>
          </View>
        </View>
        {data.target_amount > 0 ? (
          <View style={styles.progressBarSmall}>
            <View style={[styles.progressFillSmall, { width: `${Math.min(data.achievement_pct, 100)}%`, backgroundColor: achColor }]} />
          </View>
        ) : null}
        <View style={styles.branchMetrics}>
          <Text style={styles.branchMetric}>Sales: AED {data.total_sales.toLocaleString(undefined, { minimumFractionDigits: 0 })}</Text>
          <Text style={styles.branchMetric}>Profit: AED {data.total_profit.toLocaleString(undefined, { minimumFractionDigits: 0 })} | Bills: {data.total_bills} | Team: {data.salespeople_count}</Text>
          <Text style={[styles.branchMetric, { color: '#4361ee' }]}>Incentive: AED {data.total_incentive.toLocaleString(undefined, { minimumFractionDigits: 0 })}</Text>
        </View>
      </TouchableOpacity>

      {/* Drill-down: show salespeople */}
      {expanded && spList.length > 0 ? (
        <View style={styles.drillDown}>
          <Text style={styles.drillDownTitle}>Team ({spList.length})</Text>
          {spList.map((sp: any) => (
            <RankingRow key={sp.sales_person} data={sp} isMe={sp.sales_person === myName} />
          ))}
        </View>
      ) : null}
    </View>
  );
}

function RankingRow({ data, isMe }: { data: any; isMe: boolean }) {
  const achColor = data.achievement_pct >= 100 ? '#2d6a4f' : data.achievement_pct >= 80 ? '#e9c46a' : '#e76f51';
  const trophy = data.rank === 1 ? '1st' : data.rank === 2 ? '2nd' : data.rank === 3 ? '3rd' : `#${data.rank}`;

  return (
    <View style={[styles.rankRow, isMe && styles.rankRowMe]}>
      <View style={styles.rankLeft}>
        <Text style={[styles.rankPos, data.rank <= 3 && { color: '#D4A017', fontWeight: '800' }]}>{trophy}</Text>
        <View style={{ flex: 1 }}>
          <Text style={[styles.rankName, isMe && { color: Colors.primary }]}>{data.sales_person}</Text>
          <Text style={styles.rankBranch}>{data.branch} | {data.total_bills} bills | {data.total_gross_wt.toFixed(1)}gm</Text>
        </View>
      </View>
      <View style={styles.rankRight}>
        <Text style={styles.rankSales}>AED {(data.total_sales / 1000).toFixed(0)}K</Text>
        {data.target_amount > 0 ? (
          <Text style={[styles.rankAch, { color: achColor }]}>{data.achievement_pct}%</Text>
        ) : null}
        <Text style={{ fontSize: 10, color: '#4361ee', fontWeight: '600' }}>Inc: {data.incentive?.total_incentive?.toLocaleString(undefined, { minimumFractionDigits: 0 }) || '0'}</Text>
      </View>
    </View>
  );
}

function IncentiveBreakdown({ data }: { data: any }) {
  const inc = data.incentive;
  if (!inc) return null;
  const items = [
    { label: 'Gold (per gm)', value: inc.gold_incentive },
    { label: 'Diamond (% making)', value: inc.diamond_incentive },
    { label: 'Precious (% making)', value: inc.precious_incentive },
    { label: 'Uncut (% making)', value: inc.uncut_incentive },
    { label: 'Bills Bonus', value: inc.bills_incentive },
  ].filter(i => i.value > 0);

  return (
    <View style={styles.incentiveCard}>
      {items.map((item, i) => (
        <View key={i} style={styles.incentiveRow}>
          <Text style={styles.incentiveLabel}>{item.label}</Text>
          <Text style={styles.incentiveValue}>AED {item.value.toLocaleString(undefined, { minimumFractionDigits: 2 })}</Text>
        </View>
      ))}
      <View style={[styles.incentiveRow, styles.incentiveTotal]}>
        <Text style={styles.incentiveTotalLabel}>Total Incentive</Text>
        <Text style={styles.incentiveTotalValue}>AED {inc.total_incentive.toLocaleString(undefined, { minimumFractionDigits: 2 })}</Text>
      </View>
      {inc.slab_applied ? (
        <Text style={styles.slabNote}>
          Slab: {inc.slab_applied.min_achievement}% - {inc.slab_applied.max_achievement || '100+'}% achievement
        </Text>
      ) : null}
    </View>
  );
}

// ===== STYLES =====
const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 30 },
  header: { padding: 20, paddingBottom: 8 },
  headerTitle: { fontSize: 24, fontWeight: '700', color: Colors.textPrimary },
  headerSub: { fontSize: 13, color: Colors.textSecondary, marginTop: 2 },
  lastDateBadge: { fontSize: 11, color: '#C04365', fontWeight: '700', marginTop: 6, backgroundColor: '#FDF2F4', alignSelf: 'flex-start', paddingHorizontal: 10, paddingVertical: 3, borderRadius: 10, overflow: 'hidden' },
  errorText: { color: Colors.error, fontSize: 13, textAlign: 'center', marginVertical: 10 },

  accessBadge: { marginHorizontal: 20, marginBottom: 4, alignSelf: 'flex-start' },
  accessText: { fontSize: 11, color: '#4361ee', fontWeight: '600', backgroundColor: '#EBF0FF', paddingHorizontal: 10, paddingVertical: 3, borderRadius: 10, overflow: 'hidden' },

  // Month Selector
  monthSelector: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', paddingVertical: 12, marginHorizontal: 20, backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border },
  monthBtn: { paddingHorizontal: 20, paddingVertical: 6 },
  monthBtnText: { fontSize: 20, fontWeight: '700', color: Colors.primary },
  monthLabel: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, minWidth: 160, textAlign: 'center' },

  // My Performance Card
  myCard: { margin: 16, backgroundColor: Colors.cardBackground, borderRadius: 16, padding: 18, borderWidth: 1, borderColor: Colors.border, shadowColor: '#000', shadowOffset: { width: 0, height: 2 }, shadowOpacity: 0.05, shadowRadius: 8 },
  myCardHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 14 },
  myCardTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  myCardBranch: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  rankBadge: { alignItems: 'center', backgroundColor: Colors.primaryLighter, borderRadius: 12, paddingHorizontal: 14, paddingVertical: 6 },
  rankNumber: { fontSize: 22, fontWeight: '800', color: Colors.primary },
  rankOf: { fontSize: 10, color: Colors.textSecondary },

  // Achievement
  achSection: { marginBottom: 14 },
  achRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 },
  achLabel: { fontSize: 12, color: Colors.textSecondary, fontWeight: '600' },
  achPct: { fontSize: 22, fontWeight: '800' },
  progressBar: { height: 10, backgroundColor: '#f0f0f0', borderRadius: 5, overflow: 'hidden' },
  progressFill: { height: '100%', borderRadius: 5 },

  // Metrics Grid
  metricsGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  metricBox: { width: '48%', backgroundColor: Colors.background, borderRadius: 10, padding: 10, borderWidth: 1, borderColor: Colors.border },
  metricLabel: { fontSize: 10, color: Colors.textSecondary, fontWeight: '600', textTransform: 'uppercase', letterSpacing: 0.3 },
  metricValue: { fontSize: 14, fontWeight: '700', marginTop: 2 },

  // Section
  section: { marginHorizontal: 16, marginTop: 16 },
  sectionTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, marginBottom: 10 },

  // Branch Card with Drill-Down
  branchCard: { backgroundColor: Colors.cardBackground, borderRadius: 12, marginBottom: 10, borderWidth: 1, borderColor: Colors.border, borderLeftWidth: 4, borderLeftColor: Colors.primary, overflow: 'hidden' },
  branchHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingHorizontal: 14, paddingTop: 14, paddingBottom: 6 },
  branchName: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary },
  branchAch: { fontSize: 20, fontWeight: '800' },
  progressBarSmall: { height: 6, backgroundColor: '#f0f0f0', borderRadius: 3, overflow: 'hidden', marginHorizontal: 14, marginBottom: 8 },
  progressFillSmall: { height: '100%', borderRadius: 3 },
  branchMetrics: { gap: 2, paddingHorizontal: 14, paddingBottom: 14 },
  branchMetric: { fontSize: 12, color: Colors.textSecondary },
  drillDown: { borderTopWidth: 1, borderTopColor: Colors.border, padding: 12, backgroundColor: '#FAFBFC' },
  drillDownTitle: { fontSize: 11, fontWeight: '600', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.5, marginBottom: 8 },

  // Ranking Row
  rankRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', backgroundColor: Colors.cardBackground, borderRadius: 10, padding: 12, marginBottom: 6, borderWidth: 1, borderColor: Colors.border },
  rankRowMe: { borderColor: Colors.primary, borderWidth: 2, backgroundColor: '#FDF2F5' },
  rankLeft: { flexDirection: 'row', alignItems: 'center', gap: 10, flex: 1 },
  rankPos: { fontSize: 14, fontWeight: '700', color: Colors.textSecondary, minWidth: 32 },
  rankName: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  rankBranch: { fontSize: 11, color: Colors.textSecondary },
  rankRight: { alignItems: 'flex-end' },
  rankSales: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  rankAch: { fontSize: 12, fontWeight: '700', marginTop: 2 },

  // Rank highlight for employees
  rankHighlight: { alignItems: 'center', paddingVertical: 16, backgroundColor: Colors.primaryLighter, borderRadius: 12, marginBottom: 12 },
  rankHighlightNum: { fontSize: 36, fontWeight: '800', color: Colors.primary },
  rankHighlightLabel: { fontSize: 13, color: Colors.textSecondary, marginTop: 2 },
  moreText: { textAlign: 'center', color: Colors.textSecondary, fontSize: 12, paddingVertical: 8 },

  // Incentive
  incentiveCard: { backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 14, borderWidth: 1, borderColor: Colors.border },
  incentiveRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: '#f0f0f0' },
  incentiveLabel: { fontSize: 13, color: Colors.textSecondary },
  incentiveValue: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  incentiveTotal: { borderBottomWidth: 0, borderTopWidth: 2, borderTopColor: Colors.primary, marginTop: 4, paddingTop: 10 },
  incentiveTotalLabel: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  incentiveTotalValue: { fontSize: 16, fontWeight: '800', color: '#4361ee' },
  slabNote: { fontSize: 11, color: Colors.textSecondary, marginTop: 8, textAlign: 'center', fontStyle: 'italic' },

  // Empty
  emptyCard: { margin: 16, backgroundColor: Colors.cardBackground, borderRadius: 16, padding: 30, alignItems: 'center', borderWidth: 1, borderColor: Colors.border },
  emptyTitle: { fontSize: 18, fontWeight: '600', color: Colors.textPrimary, marginTop: 8 },
  emptyText: { fontSize: 13, color: Colors.textSecondary, marginTop: 8, textAlign: 'center' },
});
