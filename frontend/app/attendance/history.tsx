import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { attendanceAPI } from '../../services/api';
import Colors from '../../constants/Colors';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

const STATUS_STYLES: Record<string, { bg: string; text: string; icon: string }> = {
  present: { bg: '#D1FAE5', text: '#059669', icon: 'checkmark-circle' },
  on_leave: { bg: '#FEF3C7', text: '#D97706', icon: 'calendar' },
  absent: { bg: '#FEE2E2', text: '#DC2626', icon: 'close-circle' },
};

export default function AttendanceHistory() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [records, setRecords] = useState<any[]>([]);
  const [summary, setSummary] = useState<any>(null);
  
  // Month/Year selection
  const now = new Date();
  const [selectedMonth, setSelectedMonth] = useState(now.getMonth() + 1);
  const [selectedYear, setSelectedYear] = useState(now.getFullYear());

  const loadData = useCallback(async () => {
    if (!user?.employee_id) return;
    
    try {
      const res = await attendanceAPI.getHistory(user.employee_id, selectedMonth, selectedYear);
      setRecords(res.data.records || []);
      setSummary(res.data.summary);
    } catch (error) {
      console.error('Failed to load history:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [user?.employee_id, selectedMonth, selectedYear]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const onRefresh = () => {
    setRefreshing(true);
    loadData();
  };

  const formatTime = (isoString: string | null) => {
    if (!isoString) return '--:--';
    const date = new Date(isoString);
    return date.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Dubai' });
  };

  const formatDay = (dateStr: string) => {
    const date = new Date(dateStr);
    return {
      day: date.getDate(),
      weekday: date.toLocaleDateString('en-US', { weekday: 'short', timeZone: 'Asia/Dubai' }),
    };
  };

  const goToPrevMonth = () => {
    if (selectedMonth === 1) {
      setSelectedMonth(12);
      setSelectedYear(selectedYear - 1);
    } else {
      setSelectedMonth(selectedMonth - 1);
    }
    setLoading(true);
  };

  const goToNextMonth = () => {
    const canGoNext = selectedYear < now.getFullYear() || (selectedYear === now.getFullYear() && selectedMonth < now.getMonth() + 1);
    if (!canGoNext) return;
    
    if (selectedMonth === 12) {
      setSelectedMonth(1);
      setSelectedYear(selectedYear + 1);
    } else {
      setSelectedMonth(selectedMonth + 1);
    }
    setLoading(true);
  };

  const canGoNext = selectedYear < now.getFullYear() || (selectedYear === now.getFullYear() && selectedMonth < now.getMonth() + 1);

  if (loading && records.length === 0) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity style={styles.backButton} onPress={() => router.back()}>
          <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Attendance History</Text>
        <View style={{ width: 40 }} />
      </View>

      {/* Month Selector */}
      <View style={styles.monthSelector}>
        <TouchableOpacity style={styles.monthArrow} onPress={goToPrevMonth}>
          <Ionicons name="chevron-back" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.monthText}>
          {MONTHS[selectedMonth - 1]} {selectedYear}
        </Text>
        <TouchableOpacity 
          style={[styles.monthArrow, !canGoNext && styles.monthArrowDisabled]} 
          onPress={goToNextMonth}
          disabled={!canGoNext}
        >
          <Ionicons name="chevron-forward" size={24} color={canGoNext ? Colors.textPrimary : Colors.textSecondary} />
        </TouchableOpacity>
      </View>

      <ScrollView
        style={styles.scrollView}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}
        showsVerticalScrollIndicator={false}
      >
        {/* Summary Card */}
        {summary && (
          <View style={styles.summaryCard} data-testid="summary-card">
            <View style={styles.summaryItem}>
              <Text style={styles.summaryValue}>{summary.total_days_present}</Text>
              <Text style={styles.summaryLabel}>Days Present</Text>
            </View>
            <View style={styles.summaryDivider} />
            <View style={styles.summaryItem}>
              <Text style={styles.summaryValue}>{summary.total_working_hours}h</Text>
              <Text style={styles.summaryLabel}>Total Hours</Text>
            </View>
            <View style={styles.summaryDivider} />
            <View style={styles.summaryItem}>
              <Text style={styles.summaryValue}>{summary.average_hours_per_day}h</Text>
              <Text style={styles.summaryLabel}>Avg/Day</Text>
            </View>
          </View>
        )}

        {/* Records List */}
        {records.length === 0 ? (
          <View style={styles.emptyState}>
            <Ionicons name="calendar-outline" size={48} color={Colors.textSecondary} />
            <Text style={styles.emptyText}>No attendance records for this month</Text>
          </View>
        ) : (
          <View style={styles.recordsList} data-testid="records-list">
            {records.map((record) => {
              const { day, weekday } = formatDay(record.date);
              const statusStyle = STATUS_STYLES[record.status] || STATUS_STYLES.present;
              
              return (
                <View key={record.date} style={styles.recordCard} data-testid={`record-${record.date}`}>
                  <View style={styles.dateColumn}>
                    <Text style={styles.dateDay}>{day}</Text>
                    <Text style={styles.dateWeekday}>{weekday}</Text>
                  </View>
                  
                  <View style={styles.recordContent}>
                    {record.status === 'on_leave' ? (
                      <View style={[styles.statusBadge, { backgroundColor: statusStyle.bg }]}>
                        <Ionicons name={statusStyle.icon as any} size={14} color={statusStyle.text} />
                        <Text style={[styles.statusText, { color: statusStyle.text }]}>
                          {record.leave_type ? record.leave_type.charAt(0).toUpperCase() + record.leave_type.slice(1) + ' Leave' : 'On Leave'}
                        </Text>
                      </View>
                    ) : (
                      <>
                        <View style={styles.timeRow}>
                          <View style={styles.timeItem}>
                            <Ionicons name="log-in-outline" size={14} color="#059669" />
                            <Text style={styles.timeText}>{formatTime(record.check_in_time)}</Text>
                          </View>
                          <Ionicons name="arrow-forward" size={12} color={Colors.textSecondary} />
                          <View style={styles.timeItem}>
                            <Ionicons name="log-out-outline" size={14} color="#DC2626" />
                            <Text style={styles.timeText}>{formatTime(record.check_out_time)}</Text>
                          </View>
                        </View>
                        {record.working_hours && (
                          <Text style={styles.hoursText}>{record.working_hours}h worked</Text>
                        )}
                      </>
                    )}
                  </View>
                  
                  <View style={[styles.statusDot, { backgroundColor: statusStyle.text }]} />
                </View>
              );
            })}
          </View>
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
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    backgroundColor: Colors.white,
  },
  backButton: {
    padding: 8,
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  monthSelector: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 16,
    backgroundColor: Colors.white,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  monthArrow: {
    padding: 8,
  },
  monthArrowDisabled: {
    opacity: 0.3,
  },
  monthText: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginHorizontal: 24,
    minWidth: 100,
    textAlign: 'center',
  },
  scrollView: {
    flex: 1,
    padding: 16,
  },
  summaryCard: {
    flexDirection: 'row',
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
  },
  summaryItem: {
    flex: 1,
    alignItems: 'center',
  },
  summaryDivider: {
    width: 1,
    backgroundColor: Colors.border,
  },
  summaryValue: {
    fontSize: 22,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  summaryLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: 60,
  },
  emptyText: {
    fontSize: 15,
    color: Colors.textSecondary,
    marginTop: 12,
  },
  recordsList: {
    gap: 10,
  },
  recordCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 14,
  },
  dateColumn: {
    width: 50,
    alignItems: 'center',
    marginRight: 14,
  },
  dateDay: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  dateWeekday: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  recordContent: {
    flex: 1,
  },
  timeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  timeItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  timeText: {
    fontSize: 14,
    fontWeight: '500',
    color: Colors.textPrimary,
  },
  hoursText: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  statusBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 6,
    alignSelf: 'flex-start',
  },
  statusText: {
    fontSize: 13,
    fontWeight: '500',
  },
  statusDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    marginLeft: 8,
  },
});
