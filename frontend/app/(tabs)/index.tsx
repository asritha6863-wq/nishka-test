import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  Dimensions,
  Image,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAuthStore } from '../../store/authStore';
import { api, notificationsAPI } from '../../services/api';
import { useRouter } from 'expo-router';
import { BarChart, PieChart } from 'react-native-gifted-charts';
import { DirhamSymbol } from '../../components/DirhamSymbol';
import Colors from '../../constants/Colors';

const screenWidth = Dimensions.get('window').width;

// Currency display component with Dirham symbol (always black numbers)
const CurrencyValue: React.FC<{ value: number; size?: number; style?: any }> = ({ 
  value, 
  size = 14, 
  style 
}) => (
  <View style={[{ flexDirection: 'row', alignItems: 'center' }, style]}>
    <DirhamSymbol size={size} />
    <Text style={{ fontSize: size, color: '#000000', marginLeft: 6, fontWeight: 'bold' }}>
      {value.toLocaleString()}
    </Text>
  </View>
);

export default function Home() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [salesData, setSalesData] = useState<any>(null);
  const [ranking, setRanking] = useState<any>(null);
  const [storeSales, setStoreSales] = useState<any>(null);
  const [totalRetailSales, setTotalRetailSales] = useState<any>(null);
  const [hrDashboard, setHrDashboard] = useState<any>(null);
  const [categoryBreakdown, setCategoryBreakdown] = useState<any>(null);
  const [storeRanking, setStoreRanking] = useState<any[]>([]);
  const [employeePositions, setEmployeePositions] = useState<any[]>([]);
  const [period, setPeriod] = useState<'day' | 'month' | 'year'>('month');
  const [unreadNotifications, setUnreadNotifications] = useState(0);

  const loadNotificationCount = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const response = await notificationsAPI.getNotifications(user.employee_id, true);
      setUnreadNotifications(response.data.unread_count || 0);
    } catch (error) {
      console.error('Failed to load notification count:', error);
    }
  }, [user?.employee_id]);

  useEffect(() => {
    loadNotificationCount();
  }, [loadNotificationCount]);

  const loadDashboard = async () => {
    if (!user) {
      setLoading(false);
      return;
    }

    try {
      const role = user.role;
      console.log('Loading dashboard for role:', role);
      
      // Employee Dashboard - Own sales & ranking only
      if (role === 'employee') {
        const salesRes = await api.get(`/sales/employee/${user.employee_id}?period=${period}`);
        setSalesData(salesRes.data);
        
        const rankingRes = await api.get(`/sales/team-ranking/${user.employee_id}`);
        setRanking(rankingRes.data);
        
        // Category breakdown for employee
        const catRes = await api.get(`/sales/by-category?employee_id=${user.employee_id}&period=${period}`);
        setCategoryBreakdown(catRes.data);
      }
      
      // Manager Dashboard - Can see team details
      if (role === 'manager') {
        const salesRes = await api.get(`/sales/employee/${user.employee_id}?period=${period}`);
        setSalesData(salesRes.data);
        
        const rankingRes = await api.get(`/sales/team-ranking/${user.employee_id}`);
        setRanking(rankingRes.data);
        
        // Category breakdown for manager
        const catRes = await api.get(`/sales/by-category?employee_id=${user.employee_id}&period=${period}`);
        setCategoryBreakdown(catRes.data);
      }
      
      // Director Dashboard - Store Sales
      if (role === 'director' && user.branch_id) {
        const storeRes = await api.get(`/sales/store/${user.branch_id}?period=${period}`);
        setStoreSales(storeRes.data);
        
        // Category breakdown for store
        const catRes = await api.get(`/sales/by-category?branch_id=${user.branch_id}&period=${period}`);
        setCategoryBreakdown(catRes.data);

        // Store ranking for director view
        try {
          const rankRes = await api.get('/reports/store-ranking');
          setStoreRanking(rankRes.data);
        } catch(e) {}
        
        // Employee positions in director's store
        try {
          const posRes = await api.get(`/reports/employee-positions/${user.branch_id}`);
          setEmployeePositions(posRes.data);
        } catch(e) {}
      }
      
      // COO/HOD/Chairman - Total Retail Sales (NOT HR)
      if (['coo', 'hod', 'chairman'].includes(role)) {
        const totalRes = await api.get(`/sales/total-retail?period=${period}`);
        setTotalRetailSales(totalRes.data);
        
        // Category breakdown for all stores
        const catRes = await api.get(`/sales/by-category?period=${period}`);
        setCategoryBreakdown(catRes.data);

        // Store ranking for COO/Chairman
        try {
          const rankRes = await api.get('/reports/store-ranking');
          setStoreRanking(rankRes.data);
        } catch(e) {}
      }
      
      // HR Dashboard - Organization stats (no sales)
      if (role === 'hr') {
        console.log('Fetching HR dashboard data...');
        const hrRes = await api.get('/dashboard/hr');
        console.log('HR dashboard response:', hrRes.data);
        setHrDashboard(hrRes.data);
      }
      
      // Super Admin Dashboard - Full organization stats + sales
      if (role === 'superadmin') {
        console.log('Fetching Super Admin dashboard data...');
        const hrRes = await api.get('/dashboard/hr');
        setHrDashboard(hrRes.data);
        
        // Also load total retail sales
        const totalRes = await api.get(`/sales/total-retail?period=${period}`);
        setTotalRetailSales(totalRes.data);
        
        // Category breakdown for all stores
        const catRes = await api.get(`/sales/by-category?period=${period}`);
        setCategoryBreakdown(catRes.data);
      }
      
    } catch (error) {
      console.error('Error loading dashboard:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadDashboard();
  }, [user, period]);

  const onRefresh = () => {
    setRefreshing(true);
    loadDashboard();
  };

  const getGreeting = () => {
    const hour = new Date().getHours();
    if (hour < 12) return 'Good Morning';
    if (hour < 17) return 'Good Afternoon';
    return 'Good Evening';
  };

  // Check if user can see period filters (Director, COO, HOD, Chairman)
  const canSeePeriodFilters = ['director', 'coo', 'hod', 'chairman'].includes(user?.role || '');

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" textColor="#D4AF37" />
          <Text style={styles.loadingText}>Loading Dashboard...</Text>
        </View>
      </SafeAreaView>
    );
  }

  // Prepare chart data
  const prepareSalesChartData = () => {
    if (!salesData?.daily_breakdown) return [];
    return salesData.daily_breakdown.slice(-7).map((d: any) => ({
      value: d.sales / 1000, // In thousands
      label: d.date.slice(-2), // Just day number
      frontColor: '#D4AF37',
    }));
  };

  const prepareStoreSalesChartData = () => {
    if (!storeSales?.employee_breakdown) return [];
    return storeSales.employee_breakdown.slice(0, 5).map((e: any, i: number) => ({
      value: e.sales / 1000,
      label: e.name?.split(' ')[0] || `E${i+1}`,
      frontColor: i === 0 ? '#D4AF37' : i === 1 ? '#C0C0C0' : '#CD7F32',
    }));
  };

  const prepareTotalRetailChartData = () => {
    if (!totalRetailSales?.store_breakdown) return [];
    return totalRetailSales.store_breakdown.slice(0, 6).map((s: any, i: number) => ({
      value: s.sales / 1000,
      label: s.branch_name?.substring(0, 6) || `Store${i+1}`,
      frontColor: '#D4AF37',
    }));
  };

  const getRoleColor = (role: string) => {
    switch (role) {
      case 'chairman': return '#FFD700';
      case 'coo': return '#FF6B6B';
      case 'director': return '#4ECDC4';
      case 'hod': return '#9B59B6';
      case 'manager': return '#3498DB';
      case 'hr': return '#E74C3C';
      case 'employee': return '#95A5A6';
      default: return '#666';
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView
        style={styles.scrollView}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor="#D4AF37" />}
      >
        {/* Header */}
        <View style={styles.header}>
          <View>
            <Text style={styles.greeting}>{getGreeting()},</Text>
            <Text style={styles.userName}>{user?.name}</Text>
          </View>
          <View style={styles.headerRight}>
            <TouchableOpacity 
              style={styles.notificationBtn} 
              onPress={() => router.push('/notifications')}
              data-testid="notification-btn"
            >
              <Text style={{ fontSize: 22 }}>🔔</Text>
              {unreadNotifications > 0 && (
                <View style={styles.notificationBadge}>
                  <Text style={styles.notificationBadgeText}>
                    {unreadNotifications > 99 ? '99+' : unreadNotifications}
                  </Text>
                </View>
              )}
            </TouchableOpacity>
            <View style={styles.roleContainer}>
              <Text style={styles.roleText}>{user?.role?.toUpperCase()}</Text>
            </View>
          </View>
        </View>

        {/* Period Filter - Only for Director, COO, HOD, Chairman */}
        {canSeePeriodFilters && (
          <View style={styles.periodFilter}>
            {(['day', 'month', 'year'] as const).map((p) => (
              <TouchableOpacity
                key={p}
                style={[styles.periodBtn, period === p && styles.periodBtnActive]}
                onPress={() => setPeriod(p)}
              >
                <Text style={[styles.periodBtnText, period === p && styles.periodBtnTextActive]}>
                  {p.charAt(0).toUpperCase() + p.slice(1)}
                </Text>
              </TouchableOpacity>
            ))}
          </View>
        )}

        {/* ============ EMPLOYEE DASHBOARD ============ */}
        {['employee', 'manager'].includes(user?.role || '') && salesData && (
          <>
            {/* Achievement Overview */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>📊 Your Performance</Text>
              <View style={styles.achievementCard}>
                <View style={styles.achievementRow}>
                  <View style={styles.achievementItem}>
                    <Text style={styles.achievementLabel}>Total Sales</Text>
                    <CurrencyValue value={salesData.total_sales || 0} size={28} />
                  </View>
                  <View style={styles.achievementItem}>
                    <Text style={styles.achievementLabel}>Target</Text>
                    <CurrencyValue value={salesData.total_target || 0} size={18} />
                  </View>
                </View>
                
                {/* Progress Bar */}
                <View style={styles.progressContainer}>
                  <View style={styles.progressBar}>
                    <View 
                      style={[
                        styles.progressFill, 
                        { width: `${Math.min(salesData.achievement_percentage || 0, 100)}%` }
                      ]} 
                    />
                  </View>
                  <Text style={styles.progressText}>{salesData.achievement_percentage || 0}% Achieved</Text>
                </View>
              </View>
            </View>

            {/* Earnings Card */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>💰 Your Earnings</Text>
              <View style={styles.earningsCard}>
                <Text style={{ fontSize: 28 }}>💰</Text>
                <View style={styles.earningsInfo}>
                  <Text style={styles.earningsLabel}>Incentive Earned This Month</Text>
                  <CurrencyValue value={salesData.total_incentive || 0} size={28} />
                </View>
              </View>
            </View>

            {/* Category Breakdown */}
            {categoryBreakdown && categoryBreakdown.breakdown?.length > 0 && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>💎 Sales by Category</Text>
                <View style={styles.categoryContainer}>
                  {categoryBreakdown.breakdown.map((cat: any, i: number) => (
                    <View key={cat.category || i} style={styles.categoryItem}>
                      <View style={[styles.categoryColor, { backgroundColor: cat.color || '#888' }]} />
                      <View style={styles.categoryInfo}>
                        <Text style={styles.categoryName}>{cat.display_name}</Text>
                        <Text style={styles.categoryPercentage}>{cat.percentage}%</Text>
                      </View>
                      <CurrencyValue value={cat.sales || 0} size={14} />
                    </View>
                  ))}
                </View>
              </View>
            )}

            {/* Sales Chart */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>📈 Daily Sales (Last 7 Days)</Text>
              <View style={styles.chartCard}>
                {salesData.daily_breakdown?.length > 0 ? (
                  <BarChart
                    data={prepareSalesChartData()}
                    barWidth={28}
                    spacing={16}
                    roundedTop
                    hideRules
                    xAxisThickness={0}
                    yAxisThickness={0}
                    yAxisTextStyle={{ color: Colors.textSecondary, fontSize: 10 }}
                    xAxisLabelTextStyle={{ color: Colors.textSecondary, fontSize: 10 }}
                    noOfSections={4}
                    maxValue={Math.max(...prepareSalesChartData().map((d: any) => d.value)) * 1.2}
                    isAnimated
                  />
                ) : (
                  <Text style={styles.noDataText}>No sales data available</Text>
                )}
                <View style={styles.chartNoteContainer}>
                  <Text style={styles.chartNoteText}>Values in </Text>
                  <DirhamSymbol size={10} />
                  <Text style={styles.chartNoteText}> thousands</Text>
                </View>
              </View>
            </View>

            {/* Team Ranking - Employee sees only their rank, Manager sees team list */}
            {ranking && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>🏆 Your Ranking</Text>
                <View style={styles.rankingCard}>
                  <View style={styles.yourRank}>
                    <Text style={styles.yourRankLabel}>Your Rank in Team</Text>
                    <Text style={styles.yourRankValue}>#{ranking.rank}</Text>
                    <Text style={styles.yourRankTotal}>of {ranking.total_team_members} team members</Text>
                  </View>
                  
                  {/* Only Managers can see team rankings list */}
                  {user?.role === 'manager' && (
                    <View style={styles.rankingList}>
                      <Text style={styles.rankingListTitle}>Team Performance</Text>
                      {ranking.team_rankings?.slice(0, 5).map((r: any, i: number) => (
                          <View 
                            key={r.employee_id} 
                            style={[
                              styles.rankItem,
                              r.employee_id === user?.employee_id && styles.rankItemHighlight
                            ]}
                          >
                            <Text style={styles.rankNumber}>#{i + 1}</Text>
                            <Text style={styles.rankName}>{r.name}</Text>
                            <CurrencyValue value={r.total_sales || 0} size={14} />
                          </View>
                      ))}
                    </View>
                  )}
                </View>
              </View>
            )}
          </>
        )}

        {/* ============ DIRECTOR DASHBOARD ============ */}
        {user?.role === 'director' && storeSales && (
          <>
            {/* Store Overview */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>🏪 Store Performance - {storeSales.branch_name}</Text>
              <View style={styles.achievementCard}>
                <View style={styles.achievementRow}>
                  <View style={styles.achievementItem}>
                    <Text style={styles.achievementLabel}>Total Store Sales</Text>
                    <CurrencyValue value={storeSales.total_sales || 0} size={28} />
                  </View>
                  <View style={styles.achievementItem}>
                    <Text style={styles.achievementLabel}>Store Target</Text>
                    <CurrencyValue value={storeSales.store_target || 0} size={18} />
                  </View>
                </View>
                
                <View style={styles.progressContainer}>
                  <View style={styles.progressBar}>
                    <View 
                      style={[
                        styles.progressFill, 
                        { width: `${Math.min(storeSales.achievement_percentage || 0, 100)}%` }
                      ]} 
                    />
                  </View>
                  <Text style={styles.progressText}>{storeSales.achievement_percentage || 0}% Achieved</Text>
                </View>
              </View>
            </View>

            {/* Category Breakdown for Store */}
            {categoryBreakdown && categoryBreakdown.breakdown?.length > 0 && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>💎 Store Sales by Category</Text>
                <View style={styles.categoryContainer}>
                  {categoryBreakdown.breakdown.map((cat: any, i: number) => (
                    <View key={cat.category || i} style={styles.categoryItem}>
                      <View style={[styles.categoryColor, { backgroundColor: cat.color || '#888' }]} />
                      <View style={styles.categoryInfo}>
                        <Text style={styles.categoryName}>{cat.display_name}</Text>
                        <Text style={styles.categoryPercentage}>{cat.percentage}%</Text>
                      </View>
                      <CurrencyValue value={cat.sales || 0} size={14} />
                    </View>
                  ))}
                </View>
              </View>
            )}

            {/* Employee Performance Chart */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>👥 Employee Sales (Top 5)</Text>
              <View style={styles.chartCard}>
                {storeSales.employee_breakdown?.length > 0 ? (
                  <BarChart
                    data={prepareStoreSalesChartData()}
                    barWidth={35}
                    spacing={20}
                    roundedTop
                    hideRules
                    xAxisThickness={0}
                    yAxisThickness={0}
                    yAxisTextStyle={{ color: Colors.textSecondary, fontSize: 10 }}
                    xAxisLabelTextStyle={{ color: Colors.textSecondary, fontSize: 10 }}
                    noOfSections={4}
                    isAnimated
                  />
                ) : (
                  <Text style={styles.noDataText}>No employee data</Text>
                )}
                <View style={styles.chartNoteContainer}>
                  <Text style={styles.chartNoteText}>Values in </Text>
                  <DirhamSymbol size={10} />
                  <Text style={styles.chartNoteText}> thousands</Text>
                </View>
              </View>
            </View>

            {/* Employee Breakdown List */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>📋 All Employee Sales</Text>
              <View style={styles.employeeList}>
                {storeSales.employee_breakdown?.map((emp: any, i: number) => (
                  <View key={emp.employee_id} style={styles.employeeItem}>
                    {/* Profile Picture or Rank */}
                    {emp.profile_picture ? (
                      <Image 
                        source={{ uri: emp.profile_picture }} 
                        style={styles.employeeAvatar}
                      />
                    ) : (
                      <View style={styles.employeeRank}>
                        <Text style={styles.employeeRankText}>#{i + 1}</Text>
                      </View>
                    )}
                    <View style={styles.employeeInfo}>
                      <Text style={styles.employeeName}>{emp.name}</Text>
                      <Text style={styles.employeeId}>{emp.employee_id}</Text>
                    </View>
                    <View style={styles.employeeSales}>
                      <CurrencyValue value={emp.sales || 0} size={14} />
                      <View style={styles.incentiveContainer}>
                        <Text style={styles.employeeIncentivePlus}>+</Text>
                        <CurrencyValue value={emp.incentive || 0} size={11} />
                      </View>
                    </View>
                  </View>
                ))}
              </View>
            </View>

            {/* Store Ranking - All Stores Comparison */}
            {storeRanking.length > 0 && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>📊 All Stores Ranking</Text>
                <View style={styles.card}>
                  {storeRanking.map((store, i) => (
                    <View key={store.branch_id} style={[styles.storeRankRow, store.branch_id === user?.branch_id && { backgroundColor: Colors.primaryLight }]}>
                      <Text style={[styles.storeRankNum, { color: i === 0 ? '#4CAF50' : i === 1 ? '#FF9800' : i === 2 ? '#F44336' : Colors.textSecondary }]}>#{store.rank}</Text>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.storeRankName}>{store.branch_name}</Text>
                        <Text style={{ fontSize: 10, color: Colors.textSecondary }}>{store.director_name}</Text>
                      </View>
                      <Text style={styles.storeRankScore}>{store.avg_score}</Text>
                    </View>
                  ))}
                </View>
              </View>
            )}

            {/* Employee Positions in My Store */}
            {employeePositions.length > 0 && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>👥 My Employees Ranking</Text>
                <View style={styles.card}>
                  {employeePositions.map((emp) => (
                    <View key={emp.employee_id} style={styles.storeRankRow}>
                      <Text style={[styles.storeRankNum, { color: emp.rank <= 3 ? '#4CAF50' : Colors.textSecondary }]}>#{emp.rank}</Text>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.storeRankName}>{emp.name}</Text>
                        <Text style={{ fontSize: 10, color: Colors.textSecondary }}>{emp.role.toUpperCase()}</Text>
                      </View>
                      <Text style={styles.storeRankScore}>{emp.avg_score}</Text>
                    </View>
                  ))}
                </View>
              </View>
            )}
          </>
        )}

        {/* ============ COO/HOD/CHAIRMAN DASHBOARD ============ */}
        {['coo', 'hod', 'chairman'].includes(user?.role || '') && totalRetailSales && (
          <>
            {/* COO Form Approval Quick Action */}
            {user?.role === 'coo' && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>Form Approvals</Text>
                <TouchableOpacity 
                  style={styles.approvalCard}
                  onPress={() => router.push('/coo/form-approvals')}
                >
                  <View style={styles.approvalIconContainer}>
                    <Text style={{ fontSize: 24 }}>📝</Text>
                  </View>
                  <View style={styles.approvalContent}>
                    <Text style={styles.approvalTitle}>Review & Approve Forms</Text>
                    <Text style={styles.approvalSubtext}>Approve, reject or recall performance review forms</Text>
                  </View>
                  <Text style={{ fontSize: 20, color: Colors.textSecondary }}>›</Text>
                </TouchableOpacity>
              </View>
            )}

            {/* Total Retail Overview */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>🏢 Total Retail Sales</Text>
              <View style={styles.totalRetailCard}>
                <CurrencyValue value={totalRetailSales.total_sales || 0} size={36} />
                <View style={styles.totalIncentiveRow}>
                  <Text style={styles.totalRetailLabel}>Total Incentives: </Text>
                  <CurrencyValue value={totalRetailSales.total_incentive || 0} size={14} />
                </View>
              </View>
            </View>

            {/* Store Performance Chart */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>📊 Store-wise Sales</Text>
              <View style={styles.chartCard}>
                {totalRetailSales.store_breakdown?.length > 0 ? (
                  <BarChart
                    data={prepareTotalRetailChartData()}
                    barWidth={30}
                    spacing={15}
                    roundedTop
                    hideRules
                    xAxisThickness={0}
                    yAxisThickness={0}
                    yAxisTextStyle={{ color: Colors.textSecondary, fontSize: 10 }}
                    xAxisLabelTextStyle={{ color: Colors.textSecondary, fontSize: 9 }}
                    noOfSections={4}
                    isAnimated
                  />
                ) : (
                  <Text style={styles.noDataText}>No store data</Text>
                )}
                <View style={styles.chartNoteContainer}>
                  <Text style={styles.chartNoteText}>Values in </Text>
                  <DirhamSymbol size={10} />
                  <Text style={styles.chartNoteText}> thousands</Text>
                </View>
              </View>
            </View>

            {/* Store Breakdown List */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>🏪 All Stores Performance</Text>
              <View style={styles.storeList}>
                {totalRetailSales.store_breakdown?.map((store: any, i: number) => (
                  <View key={store.branch_id} style={styles.storeItem}>
                    <View style={[styles.storeRank, i === 0 && styles.storeRankGold]}>
                      <Text style={styles.storeRankText}>#{i + 1}</Text>
                    </View>
                    <View style={styles.storeInfo}>
                      <Text style={styles.storeName}>{store.branch_name}</Text>
                      <Text style={styles.storeId}>{store.branch_id}</Text>
                    </View>
                    <View style={styles.storeSales}>
                      <CurrencyValue value={store.sales || 0} size={16} />
                    </View>
                  </View>
                ))}
              </View>
            </View>

            {/* Category Breakdown for Total Sales */}
            {categoryBreakdown && categoryBreakdown.breakdown?.length > 0 && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>💎 Total Sales by Category</Text>
                <View style={styles.categoryContainer}>
                  {categoryBreakdown.breakdown.map((cat: any, i: number) => (
                    <View key={cat.category || i} style={styles.categoryItem}>
                      <View style={[styles.categoryColor, { backgroundColor: cat.color || '#888' }]} />
                      <View style={styles.categoryInfo}>
                        <Text style={styles.categoryName}>{cat.display_name}</Text>
                        <Text style={styles.categoryPercentage}>{cat.percentage}%</Text>
                      </View>
                      <CurrencyValue value={cat.sales || 0} size={14} />
                    </View>
                  ))}
                </View>
              </View>
            )}

            {/* Store Performance Ranking for COO/Chairman */}
            {storeRanking.length > 0 && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>🏆 Store Performance Ranking</Text>
                <View style={styles.card}>
                  {storeRanking.map((store: any, i: number) => (
                    <View key={store.branch_id} style={styles.storeRankRow}>
                      <Text style={[styles.storeRankNum, { color: i === 0 ? '#4CAF50' : i === 1 ? '#FF9800' : i === 2 ? '#F44336' : Colors.textSecondary }]}>#{store.rank}</Text>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.storeRankName}>{store.branch_name}</Text>
                        <Text style={{ fontSize: 10, color: Colors.textSecondary }}>{store.director_name} | {store.total_employees} emp</Text>
                      </View>
                      <View style={{ alignItems: 'flex-end' }}>
                        <Text style={styles.storeRankScore}>{store.avg_score}</Text>
                        <Text style={{ fontSize: 9, color: Colors.textSecondary }}>{store.submissions} reviews</Text>
                      </View>
                    </View>
                  ))}
                </View>
              </View>
            )}
          </>
        )}

        {/* ============ HR / SUPER ADMIN DASHBOARD ============ */}
        {['hr', 'superadmin'].includes(user?.role || '') && hrDashboard && (
          <>
            {/* Organization Overview */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>👥 Organization Overview</Text>
              <View style={styles.hrStatsGrid}>
                <View style={styles.hrStatCard} data-testid="stat-total-employees">
                  <Text style={{ fontSize: 28 }}>👥</Text>
                  <Text style={styles.hrStatValue}>{hrDashboard.employee_stats?.total || 0}</Text>
                  <Text style={styles.hrStatLabel}>Total Employees</Text>
                </View>
                <View style={styles.hrStatCard} data-testid="stat-branches">
                  <Text style={{ fontSize: 28 }}>🏢</Text>
                  <Text style={styles.hrStatValue}>{hrDashboard.organization?.branches || 0}</Text>
                  <Text style={styles.hrStatLabel}>Branches</Text>
                </View>
                <View style={styles.hrStatCard} data-testid="stat-departments">
                  <Text style={{ fontSize: 28 }}>📊</Text>
                  <Text style={styles.hrStatValue}>{hrDashboard.organization?.departments || 0}</Text>
                  <Text style={styles.hrStatLabel}>Departments</Text>
                </View>
                <View style={styles.hrStatCard} data-testid="stat-active-forms">
                  <Text style={{ fontSize: 28 }}>📄</Text>
                  <Text style={styles.hrStatValue}>{hrDashboard.assessment_stats?.published_forms || 0}</Text>
                  <Text style={styles.hrStatLabel}>Active Forms</Text>
                </View>
              </View>
            </View>

            {/* Assessment Stats */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>📋 Assessment Status</Text>
              <View style={styles.hrAssessmentStats}>
                <View style={styles.hrAssessmentItem}>
                  <View style={[styles.hrAssessmentDot, { backgroundColor: '#F39C12' }]} />
                  <Text style={styles.hrAssessmentLabel}>Pending Assessments</Text>
                  <Text style={styles.hrAssessmentValue}>{hrDashboard.assessment_stats?.pending_assessments || 0}</Text>
                </View>
                <View style={styles.hrAssessmentItem}>
                  <View style={[styles.hrAssessmentDot, { backgroundColor: '#E74C3C' }]} />
                  <Text style={styles.hrAssessmentLabel}>Awaiting Review</Text>
                  <Text style={styles.hrAssessmentValue}>{hrDashboard.assessment_stats?.pending_reviews || 0}</Text>
                </View>
                <View style={styles.hrAssessmentItem}>
                  <View style={[styles.hrAssessmentDot, { backgroundColor: '#2ECC71' }]} />
                  <Text style={styles.hrAssessmentLabel}>Total Forms</Text>
                  <Text style={styles.hrAssessmentValue}>{hrDashboard.assessment_stats?.total_forms || 0}</Text>
                </View>
              </View>
            </View>

            {/* Employee Distribution by Role */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>📊 Employees by Role</Text>
              <View style={styles.hrRoleList}>
                {hrDashboard.employee_stats?.by_role && Object.entries(hrDashboard.employee_stats.by_role).map(([role, count]) => (
                  <View key={role} style={styles.hrRoleItem}>
                    <View style={[styles.hrRoleBadge, { backgroundColor: getRoleColor(role) }]}>
                      <Text style={styles.hrRoleBadgeText}>{role.toUpperCase()}</Text>
                    </View>
                    <View style={styles.hrRoleBar}>
                      <View 
                        style={[
                          styles.hrRoleBarFill, 
                          { 
                            width: `${Math.min((Number(count) / (hrDashboard.employee_stats?.total || 1)) * 100, 100)}%`,
                            backgroundColor: getRoleColor(role)
                          }
                        ]} 
                      />
                    </View>
                    <Text style={styles.hrRoleCount}>{String(count)}</Text>
                  </View>
                ))}
              </View>
            </View>

            {/* Quick Actions */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>Quick Actions</Text>
              <View style={styles.hrQuickActions}>
                <TouchableOpacity style={styles.hrActionBtn} onPress={() => router.push('/hr/create-user')}>
                  <Text style={{ fontSize: 22 }}>➕</Text>
                  <Text style={styles.hrActionText}>Add Employee</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.hrActionBtn} onPress={() => router.push('/hr/users')}>
                  <Text style={{ fontSize: 22 }}>👥</Text>
                  <Text style={styles.hrActionText}>Manage Users</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.hrActionBtn} onPress={() => router.push('/hr/forms')}>
                  <Text style={{ fontSize: 22 }}>📋</Text>
                  <Text style={styles.hrActionText}>View Forms</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.hrActionBtn} onPress={() => router.push('/hr/departments')}>
                  <Text style={{ fontSize: 22 }}>📊</Text>
                  <Text style={styles.hrActionText}>Departments</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.hrActionBtn} onPress={() => router.push('/hr/metrics')}>
                  <Text style={{ fontSize: 22 }}>📈</Text>
                  <Text style={styles.hrActionText}>Add Metrics</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.hrActionBtn} onPress={() => router.push('/hr/publish-form')}>
                  <Text style={{ fontSize: 22 }}>📤</Text>
                  <Text style={styles.hrActionText}>Publish Form</Text>
                </TouchableOpacity>
              </View>
            </View>
          </>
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
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  loadingText: {
    color: Colors.textSecondary,
    marginTop: 12,
  },
  scrollView: {
    flex: 1,
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: 20,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  headerRight: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  greeting: {
    fontSize: 14,
    color: Colors.textSecondary,
  },
  userName: {
    fontSize: 22,
    fontWeight: 'bold',
    color: Colors.textPrimary,
  },
  notificationBtn: {
    width: 42,
    height: 42,
    borderRadius: 21,
    backgroundColor: Colors.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
    borderWidth: 1,
    borderColor: Colors.border,
  },
  notificationBadge: {
    position: 'absolute',
    top: 0,
    right: 0,
    backgroundColor: Colors.primary,
    borderRadius: 10,
    minWidth: 18,
    height: 18,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 4,
  },
  notificationBadgeText: {
    color: Colors.white,
    fontSize: 10,
    fontWeight: 'bold',
  },
  roleContainer: {
    backgroundColor: Colors.primary,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 8,
  },
  roleText: {
    color: Colors.white,
    fontWeight: 'bold',
    fontSize: 12,
  },
  periodFilter: {
    flexDirection: 'row',
    paddingHorizontal: 20,
    marginBottom: 16,
    marginTop: 16,
    gap: 10,
  },
  periodBtn: {
    flex: 1,
    paddingVertical: 10,
    borderRadius: 8,
    backgroundColor: Colors.cardBackground,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
  },
  periodBtnActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  periodBtnText: {
    color: Colors.textSecondary,
    fontWeight: '600',
  },
  periodBtnTextActive: {
    color: Colors.white,
  },
  section: {
    paddingHorizontal: 20,
    marginBottom: 20,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  achievementCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 20,
    borderWidth: 1,
    borderColor: Colors.primary,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  achievementRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginBottom: 16,
  },
  achievementItem: {
    alignItems: 'center',
  },
  achievementLabel: {
    color: Colors.textSecondary,
    fontSize: 12,
    marginBottom: 4,
  },
  achievementValue: {
    color: Colors.primary,
    fontSize: 28,
    fontWeight: 'bold',
  },
  achievementValueSmall: {
    color: Colors.textPrimary,
    fontSize: 18,
    fontWeight: '600',
  },
  progressContainer: {
    marginTop: 8,
  },
  progressBar: {
    height: 12,
    backgroundColor: Colors.border,
    borderRadius: 6,
    overflow: 'hidden',
  },
  progressFill: {
    height: '100%',
    backgroundColor: Colors.primary,
    borderRadius: 6,
  },
  progressText: {
    color: Colors.primary,
    fontSize: 14,
    fontWeight: 'bold',
    textAlign: 'center',
    marginTop: 8,
  },
  earningsCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 20,
    gap: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  earningsInfo: {
    flex: 1,
  },
  earningsLabel: {
    color: Colors.textSecondary,
    fontSize: 12,
  },
  earningsValue: {
    color: Colors.success,
    fontSize: 28,
    fontWeight: 'bold',
  },
  chartCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  chartNote: {
    color: Colors.textSecondary,
    fontSize: 10,
    textAlign: 'center',
    marginTop: 8,
  },
  chartNoteContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 8,
  },
  chartNoteText: {
    color: Colors.textSecondary,
    fontSize: 10,
  },
  card: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  storeRankRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  storeRankNum: {
    width: 30,
    fontSize: 16,
    fontWeight: '800',
    textAlign: 'center',
  },
  storeRankName: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  storeRankScore: {
    fontSize: 16,
    fontWeight: '800',
    color: Colors.primary,
  },
  noDataText: {
    color: Colors.textSecondary,
    textAlign: 'center',
    padding: 40,
  },
  rankingCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  yourRank: {
    alignItems: 'center',
    paddingBottom: 16,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    marginBottom: 16,
  },
  yourRankLabel: {
    color: Colors.textSecondary,
    fontSize: 12,
  },
  yourRankValue: {
    color: Colors.primary,
    fontSize: 48,
    fontWeight: 'bold',
  },
  yourRankTotal: {
    color: Colors.textSecondary,
    fontSize: 12,
  },
  rankingList: {
    gap: 8,
  },
  rankItem: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 12,
    backgroundColor: Colors.background,
    borderRadius: 8,
  },
  rankItemHighlight: {
    backgroundColor: Colors.primaryLight,
    borderWidth: 1,
    borderColor: Colors.primary,
  },
  rankNumber: {
    width: 40,
    color: Colors.primary,
    fontWeight: 'bold',
  },
  rankName: {
    flex: 1,
    color: Colors.textPrimary,
  },
  rankSales: {
    color: Colors.success,
    fontWeight: 'bold',
  },
  totalRetailCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 24,
    alignItems: 'center',
    borderWidth: 2,
    borderColor: Colors.primary,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  totalRetailValue: {
    color: Colors.primary,
    fontSize: 36,
    fontWeight: 'bold',
  },
  totalRetailLabel: {
    color: Colors.textSecondary,
    fontSize: 14,
    marginTop: 8,
  },
  totalIncentiveRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 8,
  },
  employeeList: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    overflow: 'hidden',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  employeeItem: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  employeeRank: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  employeeRankText: {
    color: Colors.white,
    fontWeight: 'bold',
    fontSize: 12,
  },
  employeeAvatar: {
    width: 36,
    height: 36,
    borderRadius: 18,
    borderWidth: 2,
    borderColor: Colors.primary,
  },
  employeeInfo: {
    flex: 1,
    marginLeft: 12,
  },
  employeeName: {
    color: Colors.textPrimary,
    fontWeight: '600',
  },
  employeeId: {
    color: Colors.textSecondary,
    fontSize: 11,
  },
  employeeSales: {
    alignItems: 'flex-end',
  },
  employeeSalesValue: {
    color: Colors.primary,
    fontWeight: 'bold',
  },
  employeeIncentive: {
    color: Colors.success,
    fontSize: 11,
  },
  incentiveContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 2,
  },
  employeeIncentivePlus: {
    color: Colors.success,
    fontSize: 11,
    marginRight: 1,
  },
  storeList: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    overflow: 'hidden',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  storeItem: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 14,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  storeRank: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: Colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  storeRankGold: {
    backgroundColor: Colors.primary,
  },
  storeRankText: {
    color: Colors.white,
    fontWeight: 'bold',
    fontSize: 12,
  },
  storeInfo: {
    flex: 1,
    marginLeft: 12,
  },
  storeName: {
    color: Colors.textPrimary,
    fontWeight: '600',
  },
  storeId: {
    color: Colors.textSecondary,
    fontSize: 11,
  },
  storeSales: {
    alignItems: 'flex-end',
  },
  storeSalesValue: {
    color: Colors.primary,
    fontWeight: 'bold',
    fontSize: 16,
  },
  // HR Dashboard Styles
  hrStatsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
    gap: 12,
  },
  hrStatCard: {
    width: '48%',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  hrStatValue: {
    color: Colors.textPrimary,
    fontSize: 28,
    fontWeight: 'bold',
    marginTop: 8,
  },
  hrStatLabel: {
    color: Colors.textSecondary,
    fontSize: 12,
    marginTop: 4,
  },
  hrAssessmentStats: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  hrAssessmentItem: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  hrAssessmentDot: {
    width: 10,
    height: 10,
    borderRadius: 5,
    marginRight: 12,
  },
  hrAssessmentLabel: {
    flex: 1,
    color: Colors.textSecondary,
    fontSize: 14,
  },
  hrAssessmentValue: {
    color: Colors.textPrimary,
    fontSize: 18,
    fontWeight: 'bold',
  },
  hrRoleList: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  hrRoleItem: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 12,
  },
  hrRoleBadge: {
    width: 80,
    paddingVertical: 4,
    borderRadius: 4,
    alignItems: 'center',
  },
  hrRoleBadgeText: {
    color: Colors.white,
    fontSize: 10,
    fontWeight: 'bold',
  },
  hrRoleBar: {
    flex: 1,
    height: 8,
    backgroundColor: Colors.border,
    borderRadius: 4,
    marginHorizontal: 12,
    overflow: 'hidden',
  },
  hrRoleBarFill: {
    height: '100%',
    borderRadius: 4,
  },
  hrRoleCount: {
    color: Colors.textPrimary,
    fontSize: 14,
    fontWeight: 'bold',
    width: 30,
    textAlign: 'right',
  },
  hrQuickActions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'flex-start',
    gap: 12,
  },
  hrActionBtn: {
    width: '31%',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  hrActionText: {
    color: Colors.textPrimary,
    fontSize: 12,
    marginTop: 8,
    fontWeight: '600',
  },
  // Category Breakdown Styles
  categoryContainer: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  categoryItem: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  categoryColor: {
    width: 16,
    height: 16,
    borderRadius: 8,
    marginRight: 12,
  },
  categoryInfo: {
    flex: 1,
  },
  categoryName: {
    color: Colors.textPrimary,
    fontSize: 14,
    fontWeight: '600',
  },
  categoryPercentage: {
    color: Colors.textSecondary,
    fontSize: 11,
    marginTop: 2,
  },
  categoryValue: {
    color: Colors.primary,
    fontSize: 14,
    fontWeight: 'bold',
  },
  // COO Form Approval Styles
  approvalCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  approvalIconContainer: {
    width: 50,
    height: 50,
    borderRadius: 25,
    backgroundColor: Colors.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 14,
  },
  approvalContent: {
    flex: 1,
  },
  approvalTitle: {
    color: Colors.textPrimary,
    fontSize: 16,
    fontWeight: 'bold',
    marginBottom: 4,
  },
  approvalSubtext: {
    color: Colors.textSecondary,
    fontSize: 13,
  },
  rankingListTitle: {
    color: Colors.textSecondary,
    fontSize: 14,
    fontWeight: '600',
    marginBottom: 8,
  },
});
