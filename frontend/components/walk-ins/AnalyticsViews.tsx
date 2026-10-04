import React from 'react';
import { View, Text, ScrollView, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { BarChart } from 'react-native-gifted-charts';
import { WColors } from './constants';
import { styles, liveStyles } from './styles';
import { BillsPendingBanner, BillRows, convText, convColor, fmtDMY } from './BillConversion';

const renderKPI = (label: string, value: string | number, icon: string, color: string, sub?: string, testID?: string) => (
  <View style={[styles.kpiCard, { borderLeftColor: color }]} key={label} testID={testID} data-testid={testID}>
    <Ionicons name={icon as any} size={18} color={color} />
    <Text style={styles.kpiValue}>{value}</Text>
    <Text style={styles.kpiLabel}>{label}</Text>
    {sub ? <Text style={liveStyles2.kpiSub}>{sub}</Text> : null}
  </View>
);

// The two bill-backed KPIs shared by every period tab.
const billKPIs = (data: any, pending: boolean, prefix: string) => [
  renderKPI('Bills', pending && !data.total_bills ? '—' : (data.total_bills || 0), 'receipt-outline', WColors.success,
    (data.untracked_bills || 0) > 0 ? `+${data.untracked_bills} untracked` : 'actual invoices', `${prefix}-kpi-bills`),
  renderKPI('Conv. Rate', convText(data.bill_conv_rate, pending && data.bill_conv_rate == null), 'trending-up-outline', WColors.accent, 'Bills ÷ Walk-ins', `${prefix}-kpi-conv`),
];

const pendingLabel = (n: number, unit: string) => (n > 0 ? `${n} ${unit}${n === 1 ? '' : 's'} not yet uploaded` : undefined);

const renderChart = (data: any[], valueKey: string, labelKey: string, color: string, title: string) => {
  if (!data?.length) return <Text style={styles.noData}>No data available</Text>;
  const barData = data.map(d => ({
    value: d[valueKey] || 0, label: d[labelKey] || '', frontColor: color,
    topLabelComponent: () => <Text style={{ fontSize: 9, color: WColors.text, marginBottom: 2 }}>{d[valueKey] || 0}</Text>,
  }));
  const maxVal = Math.max(...data.map(d => d[valueKey] || 0), 10);
  return (
    <View style={styles.chartContainer}>
      <Text style={styles.chartTitle}>{title}</Text>
      <ScrollView horizontal showsHorizontalScrollIndicator={false}>
        <BarChart
          data={barData} barWidth={data.length > 12 ? 18 : 28} spacing={data.length > 12 ? 10 : 16}
          noOfSections={4} maxValue={Math.ceil(maxVal * 1.2)}
          yAxisThickness={1} xAxisThickness={1}
          xAxisLabelTextStyle={{ fontSize: 8, color: WColors.textLight, transform: [{ rotate: '-45deg' }] }}
          yAxisTextStyle={{ fontSize: 9, color: WColors.textLight }}
          isAnimated barBorderRadius={3} height={160}
        />
      </ScrollView>
    </View>
  );
};

export const DailyView: React.FC<{ data: any; onSetStoreTarget?: (branch: string, current: number) => void }> = ({ data, onSetStoreTarget }) => {
  if (!data) return <Text style={styles.noData}>No data for this date</Text>;
  const employees = data.employees || [];
  const hourlyGroups = data.hourly_groups || [];
  const pending = !!data.bills_pending;
  // v213.164 — "Store of the Day": the store with the most walk-ins on this date.
  const storeOfDay = Array.isArray(data.store_breakdown)
    ? data.store_breakdown.filter((s: any) => (s.walk_ins || 0) > 0)
        .sort((a: any, b: any) => (b.walk_ins || 0) - (a.walk_ins || 0))[0]
    : null;
  return (
    <View>
      <BillsPendingBanner show={pending} latestBillDate={data.latest_bill_date} testID="daily-bills-pending" />
      {storeOfDay && (
        <View style={liveStyles2.sotdBanner} data-testid="daily-store-of-day" testID="daily-store-of-day">
          <Ionicons name="trophy" size={16} color="#B45309" />
          <Text style={liveStyles2.sotdText} numberOfLines={1}>
            <Text style={liveStyles2.sotdLabel}>Store of the Day: </Text>
            <Text style={liveStyles2.sotdBranch}>{storeOfDay.branch}</Text>
            <Text> · {storeOfDay.walk_ins} footfall · {convText(storeOfDay.bill_conv_rate, storeOfDay.bills_pending)} conv.</Text>
          </Text>
          {(() => {
            const t = storeOfDay.trend_pct;
            if (t === null || t === undefined) {
              return ((storeOfDay.walk_ins || 0) > 0 && (storeOfDay.prev_walk_ins || 0) === 0)
                ? <Text style={[liveStyles2.sotdTrend, { color: '#10B981' }]}>▲ new</Text> : null;
            }
            const col = t > 0 ? '#10B981' : t < 0 ? '#DC2626' : '#64748B';
            const arrow = t > 0 ? '▲' : t < 0 ? '▼' : '–';
            return <Text style={[liveStyles2.sotdTrend, { color: col }]}>{arrow} {Math.abs(t)}% vs yest.</Text>;
          })()}
        </View>
      )}
      <View style={styles.kpiRow}>
        {renderKPI('Total Footfall (People)', data.total_walk_ins, 'people-outline', WColors.info, `${data.total_groups || 0} walk-in groups`, 'daily-kpi-footfall')}
        {billKPIs(data, pending, 'daily')}
        {renderKPI('Peak Hour', data.peak_hour, 'time-outline', WColors.warning)}
      </View>

      {Array.isArray(data.store_breakdown) && data.store_breakdown.length > 0 && (
        <View style={liveStyles.leaderboard} data-testid="daily-store-breakdown" testID="daily-store-breakdown">
          <Text style={liveStyles.feedTitle}>Footfall by Store</Text>
          {data.store_breakdown.map((st: any) => {
            const pct = Math.min(st.percentage, 100);
            const col = st.percentage >= 100 ? '#10B981' : st.percentage >= 70 ? WColors.accent : WColors.primary;
            const hasBills = (st.groups || 0) > 0 || (st.bills || 0) > 0 || (st.bills_untracked || 0) > 0;
            return (
              <View key={st.branch} style={{ marginBottom: 10 }} data-testid={`store-row-${st.branch}`} testID={`store-row-${st.branch}`}>
                <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 3 }}>
                  <Text style={{ fontSize: 13, fontWeight: '700', color: WColors.text }}>{st.branch}</Text>
                  <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                    <Text style={{ fontSize: 12, fontWeight: '700', color: WColors.info }}>{st.walk_ins} footfall</Text>
                    {(() => {
                      const t = st.trend_pct;
                      if (t === null || t === undefined) {
                        return (st.walk_ins > 0 && (st.prev_walk_ins || 0) === 0)
                          ? <Text style={{ fontSize: 11, fontWeight: '700', color: '#10B981' }}>▲ new</Text>
                          : null;
                      }
                      const col = t > 0 ? '#10B981' : t < 0 ? '#DC2626' : WColors.textLight;
                      const arrow = t > 0 ? '▲' : t < 0 ? '▼' : '–';
                      return <Text style={{ fontSize: 11, fontWeight: '700', color: col }} data-testid={`store-trend-${st.branch}`}>{arrow} {Math.abs(t)}% vs yest.</Text>;
                    })()}
                  </View>
                </View>
                {hasBills ? (
                  <Text style={{ fontSize: 11.5, color: WColors.textLight, marginBottom: 3 }} testID={`store-conv-${st.branch}`} data-testid={`store-conv-${st.branch}`}>
                    <Text style={{ fontWeight: '700', color: WColors.primary }}>{st.groups || 0} groups</Text>
                    {' → '}
                    <Text style={{ fontWeight: '700', color: '#10B981' }}>{st.bills_pending ? '—' : (st.bills || 0)} bills</Text>
                    {' · '}
                    <Text style={{ fontWeight: '800', color: convColor(st.bill_conv_rate, st.bills_pending) }}>{convText(st.bill_conv_rate, st.bills_pending)}</Text>
                    {(st.bills_untracked || 0) > 0 ? <Text style={{ color: '#3B82F6', fontWeight: '700' }}> · +{st.bills_untracked} untracked</Text> : null}
                  </Text>
                ) : null}
                {Array.isArray(st.loggers) && st.loggers.length > 0 ? (
                  <Text style={{ fontSize: 11, color: WColors.textLight, marginBottom: 3 }} numberOfLines={2} testID={`store-loggers-${st.branch}`} data-testid={`store-loggers-${st.branch}`}>
                    <Text style={{ fontWeight: '700' }}>Logged by </Text>
                    {st.loggers.map((l: any, i: number) => (
                      <Text key={`${l.employee_id}-${l.source}`}>
                        {i > 0 ? ', ' : ''}
                        <Text style={{ fontWeight: '600', color: WColors.text }}>{String(l.name || l.employee_id).split(' ').slice(0, 2).join(' ')}</Text>
                        <Text style={{ color: l.source === 'bulk' ? '#B45309' : '#2563EB' }}>{l.source === 'bulk' ? ` (bulk · ${l.hours} hr${l.hours === 1 ? '' : 's'} · ${l.customers}${l.overwrote_live ? ' · overwrote live' : ''})` : ` (keypad · ${l.groups} grp · ${l.customers})`}</Text>
                      </Text>
                    ))}
                  </Text>
                ) : (st.walk_ins || 0) > 0 ? (
                  <Text style={{ fontSize: 11, color: WColors.textLight, marginBottom: 3 }} testID={`store-loggers-${st.branch}`} data-testid={`store-loggers-${st.branch}`}>Logged by — (no logger recorded)</Text>
                ) : null}
                {data.is_today ? (
                  <>
                    <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 2 }}>
                      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                        <Text style={{ fontSize: 11, color: WColors.textLight }}>Walk-in target</Text>
                        {st.can_set_target && onSetStoreTarget ? (
                          <TouchableOpacity onPress={() => onSetStoreTarget(st.branch, st.daily_target || 0)} data-testid={`store-set-target-${st.branch}`} testID={`store-set-target-${st.branch}`}>
                            <Text style={{ fontSize: 11, fontWeight: '700', color: WColors.primary }}>{st.target_set ? 'Edit' : '+ Set target'}</Text>
                          </TouchableOpacity>
                        ) : null}
                      </View>
                      {st.target_set ? (
                        <Text style={{ fontSize: 11, fontWeight: '600', color: col }}>{st.current}/{st.daily_target} · {pct.toFixed(0)}%</Text>
                      ) : (
                        <Text style={{ fontSize: 11, color: WColors.textLight }}>— no target set</Text>
                      )}
                    </View>
                    {st.target_set ? (
                      <View style={liveStyles.progressTrack}>
                        <View style={[liveStyles.progressFill, { width: `${pct}%`, backgroundColor: col }]} />
                      </View>
                    ) : null}
                  </>
                ) : null}
              </View>
            );
          })}
        </View>
      )}

      {employees.length > 0 && (
        <View style={liveStyles.leaderboard} data-testid="daily-employee-leaderboard">
          <Text style={liveStyles.feedTitle}>Logger Stats</Text>
          {employees.map((emp: any, i: number) => (
            <View style={liveStyles.leaderRow} key={emp.employee_id}>
              <View style={liveStyles.leaderRank}>
                <Text style={liveStyles.leaderRankText}>{i + 1}</Text>
              </View>
              <View style={{ flex: 1 }}>
                <Text style={liveStyles.leaderName}>
                  {emp.employee_name}{emp.branch ? <Text style={{ fontWeight: '400', color: WColors.textMuted }}> ({emp.branch})</Text> : null}
                </Text>
                <Text style={liveStyles.leaderDetail}>
                  {emp.groups} groups, {emp.customers} people
                  {emp.purchase_groups > 0 && <Text style={{ color: '#10B981' }}>{' | '}{emp.purchase_groups} tagged purchase</Text>}
                  {emp.scheme_customers > 0 && <Text style={{ color: '#3B82F6' }}>{' | '}{emp.scheme_customers} scheme</Text>}
                </Text>
              </View>
            </View>
          ))}
        </View>
      )}

      {hourlyGroups.some((h: any) => h.groups > 0) && (
        <View style={[liveStyles.feedSection, { marginBottom: 12 }]} data-testid="daily-hourly-groups">
          <Text style={liveStyles.feedTitle}>Hourly Groups</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false}>
            <BarChart
              data={hourlyGroups.filter((h: any) => h.groups > 0).map((h: any) => ({
                value: h.groups, label: h.label, frontColor: '#3B82F6',
                topLabelComponent: () => <Text style={{ fontSize: 10, color: WColors.text, marginBottom: 2, fontWeight: '700' }}>{h.groups}</Text>,
              }))}
              barWidth={32} spacing={14} noOfSections={4}
              maxValue={Math.ceil(Math.max(...hourlyGroups.map((h: any) => h.groups), 1) * 1.3)}
              yAxisThickness={1} xAxisThickness={1}
              xAxisLabelTextStyle={{ fontSize: 10, color: WColors.textLight }}
              yAxisTextStyle={{ fontSize: 10, color: WColors.textLight }}
              isAnimated barBorderRadius={4} height={140}
            />
          </ScrollView>
        </View>
      )}

      {renderChart(data.hourly?.filter((h: any) => h.walk_ins > 0), 'walk_ins', 'label', '#3B82F6', 'Hourly Footfall')}
    </View>
  );
};

export const WeeklyView: React.FC<{ data: any }> = ({ data }) => {
  if (!data) return <Text style={styles.noData}>No data for this week</Text>;
  const pendingN = data.pending_periods || 0;
  return (
    <View>
      <Text style={styles.dateRange}>{fmtDMY(data.week_start)} to {fmtDMY(data.week_end)}</Text>
      <BillsPendingBanner show={pendingN > 0} latestBillDate={data.latest_bill_date} label={pendingLabel(pendingN, 'day')} testID="weekly-bills-pending" />
      <View style={styles.kpiRow}>
        {renderKPI('Total Footfall', data.total_walk_ins, 'people-outline', WColors.info, `avg ${data.avg_daily}/day · ${data.total_groups || 0} groups`, 'weekly-kpi-footfall')}
        {billKPIs(data, pendingN > 0, 'weekly')}
        {renderKPI('Peak Day', data.peak_day || '-', 'star-outline', WColors.warning)}
      </View>
      <BillRows rows={data.daily} labelKey="day" title="Walk-ins → Bills by day" testID="weekly-bill-rows" />
      {renderChart(data.daily, 'walk_ins', 'day', '#10B981', 'Day-wise Footfall')}
    </View>
  );
};

export const MonthlyView: React.FC<{ data: any }> = ({ data }) => {
  if (!data) return <Text style={styles.noData}>No data for this month</Text>;
  const months = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const pendingN = data.pending_periods || 0;
  return (
    <View>
      <Text style={styles.dateRange}>{months[data.month]} {data.year}</Text>
      <BillsPendingBanner show={pendingN > 0} latestBillDate={data.latest_bill_date} label={pendingLabel(pendingN, 'day')} testID="monthly-bills-pending" />
      <View style={styles.kpiRow}>
        {renderKPI('Total Footfall', data.total_walk_ins, 'people-outline', WColors.info, `avg ${data.avg_daily}/day · ${data.total_groups || 0} groups`, 'monthly-kpi-footfall')}
        {billKPIs(data, pendingN > 0, 'monthly')}
        {renderKPI('Peak Date', data.peak_date ? fmtDMY(data.peak_date).slice(0, 5) : '-', 'star-outline', WColors.warning, `${data.active_days} active days`)}
      </View>
      <BillRows rows={data.weekly_summary} labelKey="label" title="Walk-ins → Bills by week" testID="monthly-bill-rows" />
      {renderChart(data.weekly_summary, 'walk_ins', 'label', '#F59E0B', 'Weekly Summary')}
      {renderChart(data.daily?.slice(0, 15), 'walk_ins', 'date', '#8B5CF6', 'Daily Breakdown (1-15)')}
      {data.daily?.length > 15 && renderChart(data.daily?.slice(15), 'walk_ins', 'date', '#8B5CF6', 'Daily Breakdown (16+)')}
    </View>
  );
};

export const YearlyView: React.FC<{ data: any }> = ({ data }) => {
  if (!data) return <Text style={styles.noData}>No data for this year</Text>;
  const pendingN = data.pending_periods || 0;
  return (
    <View>
      <Text style={styles.dateRange}>Year {data.year}</Text>
      <BillsPendingBanner show={pendingN > 0} latestBillDate={data.latest_bill_date} label={pendingLabel(pendingN, 'month')} testID="yearly-bills-pending" />
      <View style={styles.kpiRow}>
        {renderKPI('Total Footfall', data.total_walk_ins, 'people-outline', WColors.info, `avg ${data.avg_monthly}/month · ${data.total_groups || 0} groups`, 'yearly-kpi-footfall')}
        {billKPIs(data, pendingN > 0, 'yearly')}
        {renderKPI('Peak Month', data.peak_month || '-', 'star-outline', WColors.warning)}
      </View>
      <BillRows rows={data.monthly} labelKey="label" title="Walk-ins → Bills by month" testID="yearly-bill-rows" />
      {renderChart(data.monthly, 'walk_ins', 'label', '#EC4899', 'Monthly Footfall')}
    </View>
  );
};

export const BranchView: React.FC<{ data: any }> = ({ data }) => {
  if (!data) return <Text style={styles.noData}>No branch data</Text>;
  const pendingN = data.pending_periods || 0;
  return (
    <View>
      <Text style={styles.dateRange} testID="branch-grand-total" data-testid="branch-grand-total">
        Grand Total: {data.grand_total} walk-ins · {data.total_bills || 0} bills · {convText(data.bill_conv_rate)} conv.
        {(data.untracked_bills || 0) > 0 ? ` · +${data.untracked_bills} untracked` : ''}
      </Text>
      <BillsPendingBanner show={pendingN > 0} latestBillDate={data.latest_bill_date} label={pendingLabel(pendingN, 'store')} testID="branch-bills-pending" />
      {data.branches?.map((b: any, i: number) => (
        <View style={[styles.branchCard, i === 0 && { borderLeftColor: WColors.success }]} key={b.branch} testID={`branch-card-${b.branch}`} data-testid={`branch-card-${b.branch}`}>
          <View style={styles.branchHeader}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, flexShrink: 1 }}>
              <Text style={styles.branchName}>{b.branch}</Text>
              {(() => {
                const t = b.trend_pct;
                if (t === null || t === undefined) {
                  return ((b.today_walk_ins || 0) > 0 && (b.prev_walk_ins || 0) === 0)
                    ? <Text style={[liveStyles2.branchTrend, { color: '#10B981' }]} testID={`branch-trend-${b.branch}`} data-testid={`branch-trend-${b.branch}`}>▲ new</Text>
                    : null;
                }
                const col = t > 0 ? '#10B981' : t < 0 ? '#DC2626' : '#64748B';
                const arrow = t > 0 ? '▲' : t < 0 ? '▼' : '–';
                return <Text style={[liveStyles2.branchTrend, { color: col }]} testID={`branch-trend-${b.branch}`} data-testid={`branch-trend-${b.branch}`}>{arrow} {Math.abs(t)}% vs yest.</Text>;
              })()}
            </View>
            <Text style={styles.branchShare}>{b.share_pct}%</Text>
          </View>
          <View style={styles.branchStats}>
            <View style={styles.branchStat}><Text style={styles.branchStatVal}>{b.walk_ins}</Text><Text style={styles.branchStatLabel}>Footfall</Text></View>
            <View style={styles.branchStat}>
              <Text style={styles.branchStatVal} testID={`branch-bills-${b.branch}`} data-testid={`branch-bills-${b.branch}`}>
                {b.groups || 0} → <Text style={{ color: '#10B981' }}>{b.bills_pending ? '—' : (b.bills || 0)}</Text>
              </Text>
              <Text style={styles.branchStatLabel}>Groups → Bills</Text>
            </View>
            <View style={styles.branchStat}>
              <Text style={[styles.branchStatVal, { color: convColor(b.bill_conv_rate, b.bills_pending) }]} testID={`branch-conv-${b.branch}`} data-testid={`branch-conv-${b.branch}`}>{convText(b.bill_conv_rate, b.bills_pending)}</Text>
              <Text style={styles.branchStatLabel}>Conv. Rate</Text>
            </View>
            <View style={styles.branchStat}><Text style={styles.branchStatVal}>{b.avg_daily}</Text><Text style={styles.branchStatLabel}>Avg/Day</Text></View>
          </View>
          {(b.bills_untracked || 0) > 0 ? (
            <Text style={liveStyles2.untracked}>+{b.bills_untracked} bills on days nobody logged walk-ins (not counted in conversion)</Text>
          ) : null}
        </View>
      ))}
    </View>
  );
};


// v213.164 — Store-of-the-Day banner (Daily tab) + per-branch trend (Branches tab).
const liveStyles2 = StyleSheet.create({
  sotdBanner: {
    flexDirection: 'row', alignItems: 'center', gap: 8,
    backgroundColor: '#FEF9C3', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 9,
    marginBottom: 12, borderWidth: 1, borderColor: '#FDE68A',
  },
  sotdText: { flex: 1, fontSize: 12.5, color: '#3F3F46' },
  sotdLabel: { fontWeight: '800', color: '#92400E' },
  sotdBranch: { fontWeight: '800', color: '#111827' },
  sotdTrend: { fontSize: 11.5, fontWeight: '800' },
  branchTrend: { fontSize: 11, fontWeight: '800' },
  kpiSub: { fontSize: 9, color: WColors.accent, marginTop: 2, fontWeight: '700' },
  untracked: { fontSize: 10, color: '#3B82F6', fontWeight: '600', marginTop: 8 },
});
