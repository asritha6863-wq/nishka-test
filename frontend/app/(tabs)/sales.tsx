import React, { useState, useEffect, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, Modal, TextInput, Platform } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';

const MONTH_NAMES = ['', 'January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const MONTH_SHORT = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

type PeriodType = 'year' | 'month' | 'custom';

export default function SalesTab() {
  const user = useAuthStore((s) => s.user);
  const [period, setPeriod] = useState<PeriodType>('year');
  const [year, setYear] = useState(new Date().getFullYear());
  const [month, setMonth] = useState(new Date().getMonth() + 1);
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const [selectedBranch, setSelectedBranch] = useState('');
  const [selectedArticle, setSelectedArticle] = useState('');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState('');
  const [expandedSection, setExpandedSection] = useState<string | null>(null);
  const [showBranchPicker, setShowBranchPicker] = useState(false);
  const [showArticlePicker, setShowArticlePicker] = useState(false);

  const loadData = useCallback(async () => {
    try {
      setError('');
      let url = `/sales-dashboard/v2/dashboard?employee_id=${user?.employee_id}&period=${period}&year=${year}`;
      if (period === 'month') url += `&month=${month}`;
      if (period === 'custom' && fromDate && toDate) url += `&from_date=${fromDate}&to_date=${toDate}`;
      if (selectedBranch) url += `&branch=${encodeURIComponent(selectedBranch)}`;
      if (selectedArticle) url += `&article_type=${encodeURIComponent(selectedArticle)}`;
      const res = await api.get(url);
      setData(res.data);
    } catch (e: any) {
      setError(e?.message || 'Failed to load data');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [period, year, month, fromDate, toDate, selectedBranch, selectedArticle, user]);

  useEffect(() => { setLoading(true); loadData(); }, [loadData]);
  const onRefresh = () => { setRefreshing(true); loadData(); };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View>
      </SafeAreaView>
    );
  }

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

  const kpi = data?.kpi || {};
  const lastDate = data?.last_data_date;
  const lastDateFmt = lastDate ? lastDate.split('-').reverse().join('/') : null;
  const access = data?.access || 'employee';
  const canDrillDown = access !== 'employee';

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}>
        {/* Header */}
        <View style={styles.header} data-testid="sales-header">
          <View style={styles.headerRow}>
            <View>
              <Text style={styles.headerTitle}>Sales Dashboard</Text>
              <Text style={styles.headerSub}>{user?.name || 'Performance'}</Text>
            </View>
            {lastDateFmt && (
              <View style={styles.lastDateBadge}>
                <Text style={styles.lastDateText}>Data till {lastDateFmt}</Text>
              </View>
            )}
          </View>
        </View>

        {/* Period Selector */}
        <View style={styles.periodRow} data-testid="period-selector">
          {(['year', 'month', 'custom'] as PeriodType[]).map(p => (
            <TouchableOpacity key={p} onPress={() => setPeriod(p)} style={[styles.periodBtn, period === p && styles.periodBtnActive]}>
              <Text style={[styles.periodBtnText, period === p && styles.periodBtnTextActive]}>
                {p === 'year' ? 'Year' : p === 'month' ? 'Month' : 'Custom'}
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        {/* Date Navigator */}
        {period === 'year' && (
          <View style={styles.dateNav} data-testid="year-nav">
            <TouchableOpacity onPress={() => setYear(y => y - 1)} style={styles.navBtn}>
              <Text style={styles.navBtnText}>{'<'}</Text>
            </TouchableOpacity>
            <Text style={styles.navLabel}>{year}</Text>
            <TouchableOpacity onPress={() => setYear(y => y + 1)} style={styles.navBtn}>
              <Text style={styles.navBtnText}>{'>'}</Text>
            </TouchableOpacity>
          </View>
        )}
        {period === 'month' && (
          <View style={styles.dateNav} data-testid="month-nav">
            <TouchableOpacity onPress={() => { if (month === 1) { setMonth(12); setYear(y => y - 1); } else setMonth(m => m - 1); }} style={styles.navBtn}>
              <Text style={styles.navBtnText}>{'<'}</Text>
            </TouchableOpacity>
            <Text style={styles.navLabel}>{MONTH_NAMES[month]} {year}</Text>
            <TouchableOpacity onPress={() => { if (month === 12) { setMonth(1); setYear(y => y + 1); } else setMonth(m => m + 1); }} style={styles.navBtn}>
              <Text style={styles.navBtnText}>{'>'}</Text>
            </TouchableOpacity>
          </View>
        )}
        {period === 'custom' && (
          <View style={styles.customDateRow} data-testid="custom-date">
            <View style={styles.dateInputWrap}>
              <Text style={styles.dateInputLabel}>From</Text>
              <TextInput
                style={styles.dateInput}
                placeholder="DD/MM/YYYY"
                placeholderTextColor="#999"
                value={fromDate ? fromDate.split('-').reverse().join('/') : ''}
                onChangeText={(t) => {
                  const clean = t.replace(/[^0-9/]/g, '');
                  if (clean.length === 10) {
                    const parts = clean.split('/');
                    if (parts.length === 3) setFromDate(`${parts[2]}-${parts[1]}-${parts[0]}`);
                  }
                }}
              />
            </View>
            <View style={styles.dateInputWrap}>
              <Text style={styles.dateInputLabel}>To</Text>
              <TextInput
                style={styles.dateInput}
                placeholder="DD/MM/YYYY"
                placeholderTextColor="#999"
                value={toDate ? toDate.split('-').reverse().join('/') : ''}
                onChangeText={(t) => {
                  const clean = t.replace(/[^0-9/]/g, '');
                  if (clean.length === 10) {
                    const parts = clean.split('/');
                    if (parts.length === 3) setToDate(`${parts[2]}-${parts[1]}-${parts[0]}`);
                  }
                }}
              />
            </View>
          </View>
        )}

        {/* Filters Row */}
        <View style={styles.filtersRow} data-testid="filters-row">
          <TouchableOpacity onPress={() => setShowBranchPicker(true)} style={styles.filterChip}>
            <Text style={styles.filterChipText} numberOfLines={1}>
              {selectedBranch || 'All Branches'}
            </Text>
            <Text style={styles.filterChipArrow}>{'\u25BC'}</Text>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setShowArticlePicker(true)} style={styles.filterChip}>
            <Text style={styles.filterChipText} numberOfLines={1}>
              {selectedArticle ? (data?.available_articles?.find((a: any) => a.key === selectedArticle)?.label || selectedArticle) : 'All Articles'}
            </Text>
            <Text style={styles.filterChipArrow}>{'\u25BC'}</Text>
          </TouchableOpacity>
          {(selectedBranch || selectedArticle) && (
            <TouchableOpacity onPress={() => { setSelectedBranch(''); setSelectedArticle(''); }} style={styles.clearBtn}>
              <Text style={styles.clearBtnText}>Clear</Text>
            </TouchableOpacity>
          )}
        </View>

        {error ? <Text style={styles.errorText}>{error}</Text> : null}

        {/* KPI Cards */}
        <View style={styles.kpiGrid} data-testid="kpi-grid">
          <KpiCard label="Turnover" value={`AED ${formatNum(kpi.total_turnover)}`} color="#C04365" icon="T" />
          <KpiCard label="Avg Sale" value={`AED ${formatNum(kpi.average_sale)}`} color="#4361ee" icon="A" />
          <KpiCard label="Gold Weight" value={`${kpi.total_gold_weight?.toFixed(3) || '0.000'} gm`} color="#D4A017" icon="G" />
          <KpiCard label="Gross Profit" value={`AED ${formatNum(kpi.gross_profit)}`} color={kpi.gross_profit >= 0 ? '#2d6a4f' : '#DC2626'} icon="P" />
        </View>

        {/* Quick Stats Row */}
        <View style={styles.quickStats} data-testid="quick-stats">
          <View style={styles.quickStatItem}>
            <Text style={styles.quickStatValue}>{kpi.total_bills || 0}</Text>
            <Text style={styles.quickStatLabel}>Bills</Text>
          </View>
          <View style={styles.quickStatDivider} />
          <View style={styles.quickStatItem}>
            <Text style={styles.quickStatValue}>{kpi.total_weight?.toFixed(1) || '0.0'} gm</Text>
            <Text style={styles.quickStatLabel}>Total Weight</Text>
          </View>
          <View style={styles.quickStatDivider} />
          <View style={styles.quickStatItem}>
            <Text style={styles.quickStatValue}>{kpi.branches_count || 0}</Text>
            <Text style={styles.quickStatLabel}>Branches</Text>
          </View>
        </View>

        {/* My Performance */}
        {data?.my_data && (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>My Performance</Text>
            <View style={styles.myCard} data-testid="my-performance">
              <View style={styles.myCardHeader}>
                <Text style={styles.myCardName}>{data.my_data.sales_person}</Text>
                <View style={styles.rankBadge}>
                  <Text style={styles.rankNum}>#{data.my_data.rank}</Text>
                  <Text style={styles.rankOf}>of {data.total_salespeople}</Text>
                </View>
              </View>
              <View style={styles.myMetrics}>
                <View style={styles.myMetricItem}>
                  <Text style={styles.myMetricLabel}>Sales</Text>
                  <Text style={[styles.myMetricValue, {color: Colors.primary}]}>AED {formatNum(data.my_data.total_sales)}</Text>
                </View>
                <View style={styles.myMetricItem}>
                  <Text style={styles.myMetricLabel}>Profit</Text>
                  <Text style={[styles.myMetricValue, {color: '#2d6a4f'}]}>AED {formatNum(data.my_data.total_profit)}</Text>
                </View>
                <View style={styles.myMetricItem}>
                  <Text style={styles.myMetricLabel}>Weight</Text>
                  <Text style={[styles.myMetricValue, {color: '#D4A017'}]}>{data.my_data.total_gross_wt?.toFixed(1)} gm</Text>
                </View>
                <View style={styles.myMetricItem}>
                  <Text style={styles.myMetricLabel}>Bills</Text>
                  <Text style={styles.myMetricValue}>{data.my_data.total_bills}</Text>
                </View>
              </View>
            </View>
          </View>
        )}

        {/* Article Breakdown */}
        {data?.article_breakdown?.length > 0 && (
          <View style={styles.section}>
            <TouchableOpacity onPress={() => setExpandedSection(expandedSection === 'articles' ? null : 'articles')}>
              <View style={styles.sectionHeader}>
                <Text style={styles.sectionTitle}>By Article Type</Text>
                <Text style={styles.expandArrow}>{expandedSection === 'articles' ? '\u25B2' : '\u25BC'}</Text>
              </View>
            </TouchableOpacity>
            {expandedSection === 'articles' && data.article_breakdown.map((a: any) => (
              <View key={a.article_type} style={[styles.breakdownRow, a.is_gold && styles.breakdownRowGold]}>
                <View style={{flex:1}}>
                  <Text style={styles.breakdownLabel}>{a.label}</Text>
                  <Text style={styles.breakdownSub}>{a.bills} bills | {a.gross_wt.toFixed(1)} gm</Text>
                </View>
                <View style={{alignItems:'flex-end'}}>
                  <Text style={styles.breakdownValue}>AED {formatNum(a.sales_amount)}</Text>
                  <Text style={[styles.breakdownProfit, {color: a.profit >= 0 ? '#2d6a4f' : '#DC2626'}]}>GP: {formatNum(a.profit)}</Text>
                </View>
              </View>
            ))}
            {expandedSection !== 'articles' && (
              <Text style={styles.tapHint}>{data.article_breakdown.length} article types - Tap to expand</Text>
            )}
          </View>
        )}

        {/* Branch Breakdown (Drill-Down) */}
        {canDrillDown && data?.branch_breakdown?.length > 0 && (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>
              {access === 'full' ? 'All Branches' : access === 'director' ? 'Your Stores' : 'Your Branch'}
            </Text>
            {data.branch_breakdown.map((b: any) => (
              <BranchCard key={b.branch} data={b} />
            ))}
          </View>
        )}

        {/* Salesperson Rankings */}
        {canDrillDown && data?.salespeople?.length > 0 && (
          <View style={styles.section}>
            <TouchableOpacity onPress={() => setExpandedSection(expandedSection === 'rankings' ? null : 'rankings')}>
              <View style={styles.sectionHeader}>
                <Text style={styles.sectionTitle}>Top Performers</Text>
                <Text style={styles.expandArrow}>{expandedSection === 'rankings' ? '\u25B2' : '\u25BC'}</Text>
              </View>
            </TouchableOpacity>
            {expandedSection === 'rankings' ? (
              data.salespeople.slice(0, 25).map((sp: any) => (
                <RankRow key={sp.sales_person} data={sp} isMe={sp.sales_person === data?.my_data?.sales_person} />
              ))
            ) : (
              <>
                {data.salespeople.slice(0, 5).map((sp: any) => (
                  <RankRow key={sp.sales_person} data={sp} isMe={sp.sales_person === data?.my_data?.sales_person} />
                ))}
                {data.salespeople.length > 5 && (
                  <Text style={styles.tapHint}>+{data.salespeople.length - 5} more - Tap to see all</Text>
                )}
              </>
            )}
          </View>
        )}

        {/* Empty State */}
        {!data?.article_breakdown?.length && !data?.my_data && !error && (
          <View style={styles.emptyCard} data-testid="no-data">
            <Text style={styles.emptyTitle}>No Sales Data</Text>
            <Text style={styles.emptyText}>
              No sales data available for the selected period. Data is uploaded via the Admin Portal.
            </Text>
          </View>
        )}

        <View style={{ height: 40 }} />
      </ScrollView>

      {/* Branch Picker Modal */}
      <PickerModal
        visible={showBranchPicker}
        onClose={() => setShowBranchPicker(false)}
        title="Select Branch"
        options={[{key:'', label:'All Branches'}, ...(data?.available_branches || []).map((b: string) => ({key: b, label: b}))]}
        selected={selectedBranch}
        onSelect={(v) => { setSelectedBranch(v); setShowBranchPicker(false); }}
      />

      {/* Article Picker Modal */}
      <PickerModal
        visible={showArticlePicker}
        onClose={() => setShowArticlePicker(false)}
        title="Select Article Type"
        options={[{key:'', label:'All Articles'}, ...(data?.available_articles || [])]}
        selected={selectedArticle}
        onSelect={(v) => { setSelectedArticle(v); setShowArticlePicker(false); }}
      />
    </SafeAreaView>
  );
}

// ===== HELPERS =====
function formatNum(n: number) {
  if (!n && n !== 0) return '0';
  if (Math.abs(n) >= 1000000) return (n / 1000000).toFixed(2) + 'M';
  if (Math.abs(n) >= 1000) return (n / 1000).toFixed(1) + 'K';
  return n.toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 2 });
}

// ===== SUB-COMPONENTS =====
function KpiCard({ label, value, color, icon }: { label: string; value: string; color: string; icon: string }) {
  return (
    <View style={styles.kpiCard}>
      <View style={[styles.kpiIcon, { backgroundColor: color + '15' }]}>
        <Text style={[styles.kpiIconText, { color }]}>{icon}</Text>
      </View>
      <Text style={styles.kpiLabel}>{label}</Text>
      <Text style={[styles.kpiValue, { color }]} numberOfLines={1}>{value}</Text>
    </View>
  );
}

function BranchCard({ data }: { data: any }) {
  return (
    <View style={styles.branchCard}>
      <View style={styles.branchHeader}>
        <Text style={styles.branchName}>{data.branch}</Text>
        <Text style={styles.branchTeam}>{data.salespeople_count} staff</Text>
      </View>
      <View style={styles.branchMetrics}>
        <Text style={styles.branchMetric}>Sales: AED {formatNum(data.sales_amount)}</Text>
        <Text style={styles.branchMetric}>GP: AED {formatNum(data.profit)} | Bills: {data.bills}</Text>
        <Text style={[styles.branchMetric, { color: '#D4A017' }]}>Weight: {data.gross_wt.toFixed(1)} gm</Text>
      </View>
    </View>
  );
}

function RankRow({ data, isMe }: { data: any; isMe: boolean }) {
  const trophy = data.rank === 1 ? '1st' : data.rank === 2 ? '2nd' : data.rank === 3 ? '3rd' : `#${data.rank}`;
  return (
    <View style={[styles.rankRow, isMe && styles.rankRowMe]}>
      <View style={styles.rankLeft}>
        <Text style={[styles.rankPos, data.rank <= 3 && { color: '#D4A017', fontWeight: '800' as any }]}>{trophy}</Text>
        <View style={{ flex: 1 }}>
          <Text style={[styles.rankName, isMe && { color: Colors.primary }]}>{data.sales_person}</Text>
          <Text style={styles.rankBranch}>{data.branch} | {data.total_bills} bills</Text>
        </View>
      </View>
      <View style={{ alignItems: 'flex-end' }}>
        <Text style={styles.rankSales}>AED {formatNum(data.total_sales)}</Text>
        <Text style={styles.rankProfit}>GP: {formatNum(data.total_profit)}</Text>
      </View>
    </View>
  );
}

function PickerModal({ visible, onClose, title, options, selected, onSelect }: any) {
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <TouchableOpacity style={styles.modalOverlay} activeOpacity={1} onPress={onClose}>
        <View style={styles.modalContent}>
          <Text style={styles.modalTitle}>{title}</Text>
          <ScrollView style={{ maxHeight: 400 }}>
            {options.map((opt: any) => (
              <TouchableOpacity
                key={opt.key}
                onPress={() => onSelect(opt.key)}
                style={[styles.modalOption, selected === opt.key && styles.modalOptionActive]}
              >
                <Text style={[styles.modalOptionText, selected === opt.key && styles.modalOptionTextActive]}>
                  {opt.label}
                </Text>
                {selected === opt.key && <Text style={styles.modalCheck}>{'✓'}</Text>}
              </TouchableOpacity>
            ))}
          </ScrollView>
        </View>
      </TouchableOpacity>
    </Modal>
  );
}

// ===== STYLES =====
const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 30 },
  header: { paddingHorizontal: 20, paddingTop: 16, paddingBottom: 8 },
  headerRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start' },
  headerTitle: { fontSize: 22, fontWeight: '700', color: Colors.textPrimary },
  headerSub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  lastDateBadge: { backgroundColor: '#FDF2F4', paddingHorizontal: 10, paddingVertical: 4, borderRadius: 10 },
  lastDateText: { fontSize: 10, color: '#C04365', fontWeight: '700' },
  errorText: { color: Colors.error, fontSize: 13, textAlign: 'center', marginVertical: 10 },

  // Period Selector
  periodRow: { flexDirection: 'row', marginHorizontal: 20, marginVertical: 8, backgroundColor: Colors.cardBackground, borderRadius: 10, borderWidth: 1, borderColor: Colors.border, overflow: 'hidden' },
  periodBtn: { flex: 1, paddingVertical: 10, alignItems: 'center' },
  periodBtnActive: { backgroundColor: '#C04365' },
  periodBtnText: { fontSize: 13, fontWeight: '600', color: Colors.textSecondary },
  periodBtnTextActive: { color: '#fff' },

  // Date Nav
  dateNav: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', paddingVertical: 8, marginHorizontal: 20 },
  navBtn: { paddingHorizontal: 18, paddingVertical: 6 },
  navBtnText: { fontSize: 20, fontWeight: '700', color: Colors.primary },
  navLabel: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, minWidth: 160, textAlign: 'center' },

  // Custom Date
  customDateRow: { flexDirection: 'row', gap: 10, marginHorizontal: 20, marginVertical: 6 },
  dateInputWrap: { flex: 1 },
  dateInputLabel: { fontSize: 10, fontWeight: '600', color: Colors.textSecondary, marginBottom: 2 },
  dateInput: { borderWidth: 1, borderColor: Colors.border, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, fontSize: 13, color: Colors.textPrimary, backgroundColor: Colors.cardBackground },

  // Filters
  filtersRow: { flexDirection: 'row', gap: 8, marginHorizontal: 20, marginVertical: 6, alignItems: 'center' },
  filterChip: { flexDirection: 'row', alignItems: 'center', backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, borderRadius: 8, paddingHorizontal: 12, paddingVertical: 8, flex: 1, maxWidth: 180 },
  filterChipText: { fontSize: 12, color: Colors.textPrimary, flex: 1 },
  filterChipArrow: { fontSize: 8, color: '#999', marginLeft: 4 },
  clearBtn: { paddingHorizontal: 10, paddingVertical: 6 },
  clearBtnText: { fontSize: 12, color: '#DC2626', fontWeight: '600' },

  // KPI Grid
  kpiGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginHorizontal: 20, marginTop: 10 },
  kpiCard: { width: '48%', backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 14, borderWidth: 1, borderColor: Colors.border },
  kpiIcon: { width: 28, height: 28, borderRadius: 8, alignItems: 'center', justifyContent: 'center', marginBottom: 6 },
  kpiIconText: { fontSize: 14, fontWeight: '800' },
  kpiLabel: { fontSize: 10, fontWeight: '600', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.3 },
  kpiValue: { fontSize: 16, fontWeight: '800', marginTop: 2 },

  // Quick Stats
  quickStats: { flexDirection: 'row', marginHorizontal: 20, marginTop: 8, backgroundColor: Colors.cardBackground, borderRadius: 10, paddingVertical: 10, borderWidth: 1, borderColor: Colors.border },
  quickStatItem: { flex: 1, alignItems: 'center' },
  quickStatValue: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  quickStatLabel: { fontSize: 10, color: Colors.textSecondary, marginTop: 1 },
  quickStatDivider: { width: 1, backgroundColor: Colors.border },

  // Section
  section: { marginHorizontal: 16, marginTop: 16 },
  sectionTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  sectionHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 },
  expandArrow: { fontSize: 12, color: Colors.textSecondary },
  tapHint: { textAlign: 'center', color: Colors.textSecondary, fontSize: 11, paddingVertical: 8, fontStyle: 'italic' },

  // My Performance Card
  myCard: { backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 16, borderWidth: 1, borderColor: Colors.border, borderLeftWidth: 4, borderLeftColor: '#C04365' },
  myCardHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 },
  myCardName: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary },
  rankBadge: { alignItems: 'center', backgroundColor: '#FDF2F4', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 4 },
  rankNum: { fontSize: 18, fontWeight: '800', color: '#C04365' },
  rankOf: { fontSize: 9, color: Colors.textSecondary },
  myMetrics: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  myMetricItem: { width: '48%', backgroundColor: Colors.background, borderRadius: 8, padding: 8, borderWidth: 1, borderColor: Colors.border },
  myMetricLabel: { fontSize: 10, color: Colors.textSecondary, fontWeight: '600' },
  myMetricValue: { fontSize: 14, fontWeight: '700', marginTop: 1 },

  // Article Breakdown
  breakdownRow: { flexDirection: 'row', justifyContent: 'space-between', backgroundColor: Colors.cardBackground, borderRadius: 10, padding: 12, marginBottom: 6, borderWidth: 1, borderColor: Colors.border },
  breakdownRowGold: { borderLeftWidth: 3, borderLeftColor: '#D4A017' },
  breakdownLabel: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  breakdownSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  breakdownValue: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  breakdownProfit: { fontSize: 11, fontWeight: '600', marginTop: 1 },

  // Branch Card
  branchCard: { backgroundColor: Colors.cardBackground, borderRadius: 12, marginBottom: 8, borderWidth: 1, borderColor: Colors.border, borderLeftWidth: 4, borderLeftColor: Colors.primary, padding: 14 },
  branchHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 },
  branchName: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  branchTeam: { fontSize: 11, color: Colors.textSecondary, backgroundColor: '#F3F4F6', paddingHorizontal: 8, paddingVertical: 2, borderRadius: 8 },
  branchMetrics: { gap: 2 },
  branchMetric: { fontSize: 12, color: Colors.textSecondary },

  // Ranking
  rankRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', backgroundColor: Colors.cardBackground, borderRadius: 10, padding: 10, marginBottom: 5, borderWidth: 1, borderColor: Colors.border },
  rankRowMe: { borderColor: '#C04365', borderWidth: 2, backgroundColor: '#FDF2F5' },
  rankLeft: { flexDirection: 'row', alignItems: 'center', gap: 8, flex: 1 },
  rankPos: { fontSize: 13, fontWeight: '700', color: Colors.textSecondary, minWidth: 30 },
  rankName: { fontSize: 12, fontWeight: '600', color: Colors.textPrimary },
  rankBranch: { fontSize: 10, color: Colors.textSecondary },
  rankSales: { fontSize: 12, fontWeight: '700', color: Colors.textPrimary },
  rankProfit: { fontSize: 10, color: '#2d6a4f', fontWeight: '600' },

  // Empty
  emptyCard: { margin: 16, backgroundColor: Colors.cardBackground, borderRadius: 16, padding: 30, alignItems: 'center', borderWidth: 1, borderColor: Colors.border },
  emptyTitle: { fontSize: 18, fontWeight: '600', color: Colors.textPrimary, marginTop: 8 },
  emptyText: { fontSize: 13, color: Colors.textSecondary, marginTop: 8, textAlign: 'center' },

  // Modal
  modalOverlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.4)', justifyContent: 'flex-end' },
  modalContent: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 20, maxHeight: '60%' },
  modalTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, marginBottom: 12 },
  modalOption: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 12, paddingHorizontal: 4, borderBottomWidth: 1, borderBottomColor: '#F3F4F6' },
  modalOptionActive: { backgroundColor: '#FDF2F4' },
  modalOptionText: { fontSize: 14, color: Colors.textPrimary },
  modalOptionTextActive: { color: '#C04365', fontWeight: '600' },
  modalCheck: { color: '#C04365', fontSize: 16, fontWeight: '700' },
});
