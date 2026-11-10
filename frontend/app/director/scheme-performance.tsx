import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  TextInput,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api, branchAPI } from '../../services/api';
import { DirhamSymbol } from '../../components/DirhamSymbol';
import { DhText } from '../../components/Dirham';
import { PdfDownloadButton } from '../../components/PdfDownloadButton';

import { BackButton } from '../../components/BackButton';

const MONTHS = [
  { label: 'All Months', value: 0 },
  { label: 'January', value: 1 },
  { label: 'February', value: 2 },
  { label: 'March', value: 3 },
  { label: 'April', value: 4 },
  { label: 'May', value: 5 },
  { label: 'June', value: 6 },
  { label: 'July', value: 7 },
  { label: 'August', value: 8 },
  { label: 'September', value: 9 },
  { label: 'October', value: 10 },
  { label: 'November', value: 11 },
  { label: 'December', value: 12 },
];

// pt.488 — "All my stores": every store in the director's scope added together
const ALL_STORES = '__ALL__';
const SUM_KEYS = ['total_schemes', 'total_value', 'gross_incentive', 'eligible', 'pending', 'deducted', 'net_earned', 'total_sales', 'total_gp'];
const r2 = (n: number) => Math.round((n || 0) * 100) / 100;
const gpPct = (gp: number, sales: number) => (sales > 0 ? Math.round((gp / sales) * 10000) / 100 : 0);

function mergeBranchData(list: any[]) {
  const emp: Record<string, any> = {};
  list.forEach((d) => (d?.employees || []).forEach((e: any) => {
    const k = e.employee_id || String(e.employee_name || '').toUpperCase();
    const cur = emp[k] || { ...e, ...Object.fromEntries(SUM_KEYS.map((n) => [n, 0])) };
    SUM_KEYS.forEach((n) => { cur[n] = r2(cur[n] + (e[n] || 0)); });
    emp[k] = cur;
  }));
  const totals: any = {};
  SUM_KEYS.forEach((n) => { totals[n] = r2(list.reduce((sum, d) => sum + (d?.totals?.[n] || 0), 0)); });
  totals.gp_pct = gpPct(totals.total_gp, totals.total_sales);
  const employees = Object.values(emp).map((e: any) => ({ ...e, gp_pct: gpPct(e.total_gp, e.total_sales) }));
  return { branch_id: ALL_STORES, employees, totals };
}

export default function DirectorSchemePerformancePage() {
  const router = useRouter();
  const { user, isLoading: authLoading } = useAuthStore();

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [branchData, setBranchData] = useState<any>(null);
  const [employees, setEmployees] = useState<any[]>([]);
  const [sortBy, setSortBy] = useState<'sales' | 'gp' | 'incentive' | 'schemes' | 'name'>('gp');
  
  // Filter states
  const [branches, setBranches] = useState<any[]>([]);
  const [selectedBranch, setSelectedBranch] = useState<string>('');
  const [scoped, setScoped] = useState(false);
  const [selectedMonth, setSelectedMonth] = useState<number>(0);
  const [selectedYear, setSelectedYear] = useState<number>(new Date().getFullYear());
  const [fromDate, setFromDate] = useState<string>('');
  const [toDate, setToDate] = useState<string>('');
  const [useCustomDates, setUseCustomDates] = useState<boolean>(false);

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace('/login');
    }
  }, [authLoading, user]);

  useEffect(() => {
    if (!authLoading && user) {
      loadBranches();
    }
  }, [authLoading, user]);

  useEffect(() => {
    if (selectedBranch) {
      loadData();
    }
  }, [selectedBranch, selectedMonth, selectedYear, fromDate, toDate, useCustomDates]);

  const loadBranches = async () => {
    try {
      const [res, scopeRes] = await Promise.all([
        branchAPI.getAllBranches(),
        api.get(`/branches/my-scope?employee_id=${encodeURIComponent(user?.employee_id || '')}`).catch(() => ({ data: null })),
      ]);
      let allBranches = (res.data || []).filter((b: any) => {
        const id = String(b.branch_id || '').toUpperCase().replace(/[^A-Z]/g, '');
        return id !== 'HO' && id !== 'HEADOFFICE';
      });
      // pt.487 — every store the person is assigned to (Employee Management → Assigned Branches) or directs
      const scope: string[] | null = scopeRes.data && !scopeRes.data.global ? (scopeRes.data.branches || []) : null;
      if (scope) allBranches = allBranches.filter((b: any) => scope.includes(String(b.branch_id || '').toUpperCase()));
      setScoped(!!scope);
      setBranches(allBranches);
      const own = allBranches.find((b: any) => b.branch_id === user?.branch_id);
      if (own) setSelectedBranch(own.branch_id);
      else if (allBranches.length > 0) setSelectedBranch(allBranches[0].branch_id);
    } catch (error) {
      console.error('Error loading branches:', error);
    }
  };

  const loadData = async () => {
    if (!selectedBranch) return;
    
    setLoading(true);
    try {
      const params = new URLSearchParams();
      
      if (useCustomDates && fromDate && toDate) {
        params.append('start_date', fromDate);
        params.append('end_date', toDate);
      } else if (selectedMonth > 0 && selectedYear) {
        const startDate = new Date(selectedYear, selectedMonth - 1, 1);
        const endDate = new Date(selectedYear, selectedMonth, 0);
        params.append('start_date', startDate.toISOString().split('T')[0]);
        params.append('end_date', endDate.toISOString().split('T')[0]);
      } else if (selectedYear) {
        const startDate = new Date(selectedYear, 0, 1);
        const endDate = new Date(selectedYear, 11, 31);
        params.append('start_date', startDate.toISOString().split('T')[0]);
        params.append('end_date', endDate.toISOString().split('T')[0]);
      }

      const ids = selectedBranch === ALL_STORES ? branches.map((b) => b.branch_id) : [selectedBranch];
      const parts = await Promise.all(ids.map((id) => api.get(`/scheme-incentives/branch-performance/${encodeURIComponent(id)}?${params.toString()}`)));
      const data = selectedBranch === ALL_STORES ? mergeBranchData(parts.map((p) => p.data)) : parts[0].data;
      setBranchData(data);
      
      // Sort employees
      if (data?.employees) {
        const sorted = [...data.employees].sort((a, b) => {
          if (sortBy === 'sales') return (b.total_sales || 0) - (a.total_sales || 0);
          if (sortBy === 'gp') return (b.total_gp || 0) - (a.total_gp || 0);
          if (sortBy === 'incentive') return (b.gross_incentive || 0) - (a.gross_incentive || 0);
          if (sortBy === 'schemes') return (b.total_schemes || 0) - (a.total_schemes || 0);
          return (a.employee_name || '').localeCompare(b.employee_name || '');
        });
        setEmployees(sorted);
      }
    } catch (error) {
      console.error('Error loading branch performance:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  const onRefresh = useCallback(() => {
    setRefreshing(true);
    loadData();
  }, [selectedBranch, selectedMonth, selectedYear, fromDate, toDate, useCustomDates]);

  const getStatusColor = (status: string) => {
    switch (status?.toLowerCase()) {
      case 'eligible': return '#10B981';
      case 'active': return '#3B82F6';
      case 'pending': return '#F59E0B';
      case 'completed': return '#8B5CF6';
      case 'closed': return '#6B7280';
      default: return Colors.textSecondary;
    }
  };

  const canSwitchBranch = branches.length > 1;

  if (authLoading || (loading && !branchData)) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading branch performance...</Text>
        </View>
      </SafeAreaView>
    );
  }

  if (!user) return null;

  // Check if user has access
  if (!['director', 'coo', 'chairman', 'superadmin', 'hr'].includes(user.role || '')) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.accessDenied}>
          <Ionicons name="lock-closed" size={64} color={Colors.textDisabled} />
          <Text style={styles.accessDeniedText}>Access Denied</Text>
          <Text style={styles.accessDeniedSubtext}>This page is only available to Directors and above</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container} data-testid="director-scheme-performance">
      {/* Header */}
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle}>Branch Performance</Text>
        <PdfDownloadButton
          endpoint={`/scheme-incentives/branch-performance-pdf/${selectedBranch}`}
          params={{
            ...(selectedMonth > 0
              ? { start_date: `${selectedYear}-${String(selectedMonth).padStart(2,'0')}-01`,
                  end_date:   `${selectedYear}-${String(selectedMonth).padStart(2,'0')}-31` }
              : { start_date: `${selectedYear}-01-01`, end_date: `${selectedYear}-12-31` }),
          }}
          label="PDF"
          disabled={!selectedBranch || !branchData || selectedBranch === ALL_STORES}
          testID="bp-pdf-btn"
        />
      </View>

      <ScrollView
        style={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} colors={[Colors.primary]} />}
        showsVerticalScrollIndicator={false}
      >
        {/* Branch Filter — every store in the viewer's scope */}
        {canSwitchBranch && (
          <View style={styles.filterSection}>
            <Text style={styles.filterLabel}>Branch</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 8 }}>
              <TouchableOpacity
                style={[styles.chipBtn, selectedBranch === ALL_STORES && styles.chipBtnActive]}
                onPress={() => setSelectedBranch(ALL_STORES)}
                testID="bp-branch-all"
              >
                <Text style={[styles.chipBtnText, selectedBranch === ALL_STORES && styles.chipBtnTextActive]}>{scoped ? 'All my stores' : 'All stores'}</Text>
              </TouchableOpacity>
              {branches.map((b) => (
                <TouchableOpacity
                  key={b.branch_id}
                  style={[styles.chipBtn, selectedBranch === b.branch_id && styles.chipBtnActive]}
                  onPress={() => setSelectedBranch(b.branch_id)}
                  testID={`bp-branch-${String(b.branch_id).replace(/\s+/g, '-').toLowerCase()}`}
                >
                  <Text style={[styles.chipBtnText, selectedBranch === b.branch_id && styles.chipBtnTextActive]}>
                    {b.name}
                  </Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
          </View>
        )}

        {/* Year & Month Filter */}
        <View style={styles.filterSection}>
          <View style={styles.filterRow}>
            <View style={{ flex: 1 }}>
              <Text style={styles.filterLabel}>Year</Text>
              <View style={styles.yearSelector}>
                <TouchableOpacity onPress={() => setSelectedYear(y => y - 1)} style={styles.yearBtn}>
                  <Text style={{ fontSize: 18, color: Colors.textPrimary }}>‹</Text>
                </TouchableOpacity>
                <Text style={styles.yearValue}>{selectedYear}</Text>
                <TouchableOpacity onPress={() => setSelectedYear(y => y + 1)} style={styles.yearBtn}>
                  <Text style={{ fontSize: 18, color: Colors.textPrimary }}>›</Text>
                </TouchableOpacity>
              </View>
            </View>
            <View style={{ flex: 2, marginLeft: 12 }}>
              <Text style={styles.filterLabel}>Month</Text>
              <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                {MONTHS.map((m) => (
                  <TouchableOpacity
                    key={m.value}
                    style={[styles.monthChip, selectedMonth === m.value && styles.chipBtnActive]}
                    onPress={() => { setSelectedMonth(m.value); setUseCustomDates(false); }}
                  >
                    <Text style={[styles.monthChipText, selectedMonth === m.value && styles.chipBtnTextActive]}>
                      {m.value === 0 ? 'All' : m.label.slice(0, 3)}
                    </Text>
                  </TouchableOpacity>
                ))}
              </ScrollView>
            </View>
          </View>
        </View>

        {/* Custom Date Range */}
        <View style={styles.filterSection}>
          <TouchableOpacity 
            onPress={() => setUseCustomDates(!useCustomDates)} 
            style={styles.customDateToggle}
          >
            <Ionicons name={useCustomDates ? 'checkbox' : 'square-outline'} size={20} color={Colors.primary} />
            <Text style={styles.customDateLabel}>Custom Date Range</Text>
          </TouchableOpacity>
          
          {useCustomDates && (
            <View style={styles.dateInputRow}>
              <View style={{ flex: 1 }}>
                <Text style={styles.dateLabel}>From</Text>
                <TextInput
                  style={styles.dateInput}
                  placeholder="DD/MM/YYYY"
                  value={fromDate}
                  onChangeText={setFromDate}
                  placeholderTextColor={Colors.textDisabled}
                />
              </View>
              <View style={{ flex: 1, marginLeft: 12 }}>
                <Text style={styles.dateLabel}>To</Text>
                <TextInput
                  style={styles.dateInput}
                  placeholder="DD/MM/YYYY"
                  value={toDate}
                  onChangeText={setToDate}
                  placeholderTextColor={Colors.textDisabled}
                />
              </View>
            </View>
          )}
        </View>

        {/* Branch Info */}
        <View style={styles.branchCard}>
          <View style={styles.branchHeader}>
            <Ionicons name="business" size={24} color={Colors.primary} />
            <Text style={styles.branchName}>
              {selectedBranch === ALL_STORES ? (scoped ? 'All my stores' : 'All stores') : (branches.find(b => b.branch_id === selectedBranch)?.name || branchData?.branch_name || 'Branch')}
            </Text>
          </View>
          {selectedBranch === ALL_STORES && (
            <Text style={styles.branchSubtext} testID="bp-all-stores-list">{branches.map((b) => b.name).join(' · ')} added together</Text>
          )}
          <Text style={styles.branchSubtext}>
            {employees.length} employees • {selectedMonth > 0 ? MONTHS.find(m => m.value === selectedMonth)?.label : 'All Year'} {selectedYear}
          </Text>
        </View>

        {/* Branch Summary — Sales + GP FIRST, then Scheme */}
        {branchData?.totals && (
          <View style={styles.summaryGrid}>
            {/* Row 1 — Sales + GP */}
            <View style={[styles.summaryCard, { backgroundColor: '#CCFBF1' }]} testID="bp-tile-sales">
              <Text style={styles.summaryLabel}>Total Sales</Text>
              <View style={styles.amountRow}>
                <DirhamSymbol size={20} color="#0F766E" />
                <Text style={[styles.summaryValue, { color: '#0F766E' }]}>
                  {(branchData.totals.total_sales || 0).toLocaleString()}
                </Text>
              </View>
            </View>
            <View style={[styles.summaryCard, { backgroundColor: '#FCE7F3' }]} testID="bp-tile-gp">
              <Text style={styles.summaryLabel}>
                Total GP
                {branchData.totals.gp_pct ? (
                  <Text style={{ fontSize: 10, color: '#9D174D', fontWeight: '600' }}>
                    {`  · ${branchData.totals.gp_pct}%`}
                  </Text>
                ) : null}
              </Text>
              <View style={styles.amountRow}>
                <DirhamSymbol size={20} color="#9D174D" />
                <Text style={[styles.summaryValue, { color: '#9D174D' }]}>
                  {(branchData.totals.total_gp || 0).toLocaleString()}
                </Text>
              </View>
            </View>

            {/* Row 2 — Scheme block */}
            <View style={[styles.summaryCard, { backgroundColor: '#D1FAE5' }]}>
              <Text style={styles.summaryLabel}>Scheme Incentives</Text>
              <View style={styles.amountRow}>
                <DirhamSymbol size={20} color="#10B981" />
                <Text style={[styles.summaryValue, { color: '#10B981' }]}>
                  {(branchData.totals.gross_incentive || 0).toLocaleString()}
                </Text>
              </View>
            </View>
            <View style={[styles.summaryCard, { backgroundColor: '#DBEAFE' }]}>
              <Text style={styles.summaryLabel}>Total Schemes</Text>
              <Text style={[styles.summaryValue, { color: '#3B82F6' }]}>
                {branchData.totals.total_schemes || 0}
              </Text>
            </View>
            <View style={[styles.summaryCard, { backgroundColor: '#FEF3C7' }]}>
              <Text style={styles.summaryLabel}>Scheme Eligible</Text>
              <View style={styles.amountRow}>
                <DirhamSymbol size={20} color="#F59E0B" />
                <Text style={[styles.summaryValue, { color: '#F59E0B' }]}>
                  {(branchData.totals.eligible || 0).toLocaleString()}
                </Text>
              </View>
            </View>
            <View style={[styles.summaryCard, { backgroundColor: '#E0E7FF' }]}>
              <Text style={styles.summaryLabel}>Scheme Net Earned</Text>
              <View style={styles.amountRow}>
                <DirhamSymbol size={20} color="#6366F1" />
                <Text style={[styles.summaryValue, { color: '#6366F1' }]}>
                  {(branchData.totals.net_earned || 0).toLocaleString()}
                </Text>
              </View>
            </View>
          </View>
        )}

        {/* Sort Options */}
        <View style={styles.sortSection}>
          <Text style={styles.sectionTitle}>Employee Rankings</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false}>
            <View style={styles.sortButtons}>
              <TouchableOpacity 
                style={[styles.sortBtn, sortBy === 'sales' && styles.sortBtnActive]}
                onPress={() => setSortBy('sales')}
                testID="bp-sort-sales"
              >
                <Text style={[styles.sortBtnText, sortBy === 'sales' && styles.sortBtnTextActive]}>By Sales</Text>
              </TouchableOpacity>
              <TouchableOpacity 
                style={[styles.sortBtn, sortBy === 'gp' && styles.sortBtnActive]}
                onPress={() => setSortBy('gp')}
                testID="bp-sort-gp"
              >
                <Text style={[styles.sortBtnText, sortBy === 'gp' && styles.sortBtnTextActive]}>By GP</Text>
              </TouchableOpacity>
              <TouchableOpacity 
                style={[styles.sortBtn, sortBy === 'incentive' && styles.sortBtnActive]}
                onPress={() => setSortBy('incentive')}
              >
                <Text style={[styles.sortBtnText, sortBy === 'incentive' && styles.sortBtnTextActive]}>By Incentive</Text>
              </TouchableOpacity>
              <TouchableOpacity 
                style={[styles.sortBtn, sortBy === 'schemes' && styles.sortBtnActive]}
                onPress={() => setSortBy('schemes')}
              >
                <Text style={[styles.sortBtnText, sortBy === 'schemes' && styles.sortBtnTextActive]}>By Schemes</Text>
              </TouchableOpacity>
              <TouchableOpacity 
                style={[styles.sortBtn, sortBy === 'name' && styles.sortBtnActive]}
                onPress={() => setSortBy('name')}
              >
                <Text style={[styles.sortBtnText, sortBy === 'name' && styles.sortBtnTextActive]}>By Name</Text>
              </TouchableOpacity>
            </View>
          </ScrollView>
        </View>

        {/* Employee List */}
        {employees.length === 0 ? (
          <View style={styles.emptyState}>
            <Ionicons name="people-outline" size={48} color={Colors.textDisabled} />
            <Text style={styles.emptyText}>No employee data found</Text>
          </View>
        ) : (
          employees.map((emp, index) => (
            <View key={emp.employee_id || emp.employee_name} style={styles.employeeCard} testID={`bp-emp-${index}`}>
              <View style={styles.rankBadge}>
                <Text style={styles.rankText}>#{index + 1}</Text>
              </View>
              <View style={styles.employeeInfo}>
                <Text style={styles.employeeName}>{emp.employee_name}</Text>
                <Text style={styles.employeeId}>{emp.employee_id || '—'}</Text>
              </View>
              <View style={styles.employeeStats}>
                <View style={styles.statItem}>
                  <View style={styles.amountRow}>
                    <DirhamSymbol size={16} color="#0F766E" style={{ marginRight: 3 }} />
                    <Text style={[styles.statValue, { color: '#0F766E' }]}>
                      {(emp.total_sales || 0).toLocaleString()}
                    </Text>
                  </View>
                  <Text style={styles.statLabel}>Sales</Text>
                </View>
                <View style={styles.statItem}>
                  <View style={styles.amountRow}>
                    <DirhamSymbol size={16} color="#9D174D" style={{ marginRight: 3 }} />
                    <Text style={[styles.statValue, { color: '#9D174D' }]}>
                      {(emp.total_gp || 0).toLocaleString()}
                    </Text>
                  </View>
                  <Text style={styles.statLabel}>
                    GP{emp.gp_pct ? ` · ${emp.gp_pct}%` : ''}
                  </Text>
                </View>
                <View style={styles.statItem}>
                  <Text style={styles.statValue}>{emp.total_schemes || 0}</Text>
                  <Text style={styles.statLabel}>Schemes</Text>
                </View>
              </View>
              {/* Scheme detail row — incentive + status pills, only when this
                  employee actually has scheme activity. */}
              {emp.total_schemes > 0 ? (
                <>
                  <View style={[styles.employeeStats, { borderTopWidth: 1, borderTopColor: Colors.border, paddingTop: 8, marginTop: 8 }]}>
                    <View style={styles.statItem}>
                      <View style={styles.amountRow}>
                        <DirhamSymbol size={16} color="#10B981" style={{ marginRight: 3 }} />
                        <Text style={[styles.statValue, { color: '#10B981' }]}>
                          {(emp.gross_incentive || 0).toLocaleString()}
                        </Text>
                      </View>
                      <Text style={styles.statLabel}>Scheme Gross</Text>
                    </View>
                    <View style={styles.statItem}>
                      <View style={styles.amountRow}>
                        <DirhamSymbol size={16} color="#6366F1" style={{ marginRight: 3 }} />
                        <Text style={[styles.statValue, { color: '#6366F1' }]}>
                          {(emp.net_earned || 0).toLocaleString()}
                        </Text>
                      </View>
                      <Text style={styles.statLabel}>Scheme Net</Text>
                    </View>
                  </View>
                  <View style={styles.statusBreakdown}>
                    {emp.eligible > 0 && (
                      <View style={[styles.statusPill, { backgroundColor: getStatusColor('eligible') + '20' }]}>
                        <DhText style={[styles.statusPillText, { color: getStatusColor('eligible') }]} text={`Eligible: AED ${emp.eligible.toLocaleString()}`} />
                      </View>
                    )}
                    {emp.pending > 0 && (
                      <View style={[styles.statusPill, { backgroundColor: getStatusColor('pending') + '20' }]}>
                        <DhText style={[styles.statusPillText, { color: getStatusColor('pending') }]} text={`Pending: AED ${emp.pending.toLocaleString()}`} />
                      </View>
                    )}
                    {emp.deducted > 0 && (
                      <View style={[styles.statusPill, { backgroundColor: '#EF444420' }]}>
                        <DhText style={[styles.statusPillText, { color: '#EF4444' }]} text={`Deducted: AED ${emp.deducted.toLocaleString()}`} />
                      </View>
                    )}
                  </View>
                </>
              ) : null}
            </View>
          ))
        )}

        <View style={{ height: 40 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: Colors.background,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  loadingText: {
    marginTop: 12,
    color: Colors.textSecondary,
  },
  accessDenied: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    padding: 40,
  },
  accessDeniedText: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textSecondary,
    marginTop: 16,
  },
  accessDeniedSubtext: {
    fontSize: 14,
    color: Colors.textDisabled,
    marginTop: 8,
    textAlign: 'center',
  },
  content: {
    flex: 1,
    padding: 16,
  },
  branchCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  branchHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  branchName: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  branchSubtext: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 4,
    marginLeft: 34,
  },
  filterSection: {
    marginBottom: 16,
  },
  filterLabel: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textSecondary,
    marginBottom: 8,
  },
  pickerContainer: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: Colors.border,
    overflow: 'hidden',
  },
  picker: {
    height: 50,
    color: Colors.textPrimary,
  },
  summaryGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 10,
    marginBottom: 20,
  },
  summaryCard: {
    flex: 1,
    minWidth: '45%',
    padding: 14,
    borderRadius: 12,
    alignItems: 'center',
  },
  summaryLabel: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginBottom: 4,
  },
  summaryValue: {
    fontSize: 20,
    fontWeight: '700',
    marginLeft: 4,
  },
  amountRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
  },
  sortSection: {
    marginBottom: 16,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  sortButtons: {
    flexDirection: 'row',
    gap: 8,
  },
  sortBtn: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 20,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  sortBtnActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  sortBtnText: {
    fontSize: 12,
    fontWeight: '500',
    color: Colors.textSecondary,
  },
  sortBtnTextActive: {
    color: '#fff',
  },
  employeeCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  rankBadge: {
    position: 'absolute',
    top: 10,
    right: 10,
    backgroundColor: Colors.primary + '20',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 12,
  },
  rankText: {
    fontSize: 12,
    fontWeight: '700',
    color: Colors.primary,
  },
  employeeInfo: {
    marginBottom: 10,
  },
  employeeName: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  employeeId: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  employeeStats: {
    flexDirection: 'row',
    gap: 20,
    marginBottom: 10,
  },
  statItem: {
    alignItems: 'center',
  },
  statValue: {
    fontSize: 16,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  statLabel: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  statusBreakdown: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
  },
  statusPill: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 12,
  },
  statusPillText: {
    fontSize: 10,
    fontWeight: '600',
    textTransform: 'capitalize',
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: 40,
  },
  emptyText: {
    fontSize: 16,
    color: Colors.textSecondary,
    marginTop: 12,
  },
  chipBtn: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 20,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    marginRight: 8,
  },
  chipBtnActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  chipBtnText: {
    fontSize: 13,
    fontWeight: '500',
    color: Colors.textSecondary,
  },
  chipBtnTextActive: {
    color: '#fff',
  },
  filterRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
  },
  yearSelector: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: Colors.border,
    paddingVertical: 6,
    paddingHorizontal: 4,
  },
  yearBtn: {
    width: 32,
    height: 32,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 16,
    backgroundColor: Colors.background,
  },
  yearValue: {
    fontSize: 16,
    fontWeight: '700',
    color: Colors.textPrimary,
    paddingHorizontal: 12,
  },
  monthChip: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 16,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    marginRight: 6,
  },
  monthChipText: {
    fontSize: 12,
    fontWeight: '500',
    color: Colors.textSecondary,
  },
  customDateToggle: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginBottom: 12,
  },
  customDateLabel: {
    fontSize: 14,
    color: Colors.textPrimary,
    fontWeight: '500',
  },
  dateInputRow: {
    flexDirection: 'row',
    gap: 12,
  },
  dateLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 4,
  },
  dateInput: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: Colors.border,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 14,
    color: Colors.textPrimary,
  },
});
