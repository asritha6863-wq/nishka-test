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
import { holidayAPI } from '../../services/api';
import Colors from '../../constants/Colors';

const TYPE_COLORS: Record<string, { bg: string; text: string }> = {
  national: { bg: '#FEE2E2', text: '#DC2626' },
  public: { bg: '#DBEAFE', text: '#2563EB' },
  religious: { bg: '#E0E7FF', text: '#4F46E5' },
  company: { bg: '#D1FAE5', text: '#059669' },
};

export default function HolidayList() {
  const router = useRouter();
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [holidays, setHolidays] = useState<any[]>([]);
  const [year, setYear] = useState(new Date().getFullYear());

  const loadData = useCallback(async () => {
    try {
      const res = await holidayAPI.listHolidays(year);
      setHolidays(res.data || []);
    } catch {
      setHolidays([]);
    } finally {
      setLoading(false);
    }
  }, [year]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    await loadData();
    setRefreshing(false);
  }, [loadData]);

  const formatDate = (dateStr: string) => {
    if (!dateStr) return '';
    const parts = dateStr.substring(0, 10).split('-');
    if (parts.length === 3) return `${parts[2]}/${parts[1]}/${parts[0]}`;
    return dateStr;
  };

  const isPast = (dateStr: string) => {
    const today = new Date().toISOString().slice(0, 10);
    return dateStr < today;
  };

  if (loading) {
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
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} data-testid="holidays-back-btn">
          <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Public Holidays</Text>
        <View style={{ width: 24 }} />
      </View>

      {/* Year Navigation */}
      <View style={styles.yearNav}>
        <TouchableOpacity onPress={() => { setYear(y => y - 1); setLoading(true); }} data-testid="holidays-prev-year">
          <Ionicons name="chevron-back" size={24} color={Colors.primary} />
        </TouchableOpacity>
        <Text style={styles.yearLabel}>{year}</Text>
        <TouchableOpacity onPress={() => { setYear(y => y + 1); setLoading(true); }} data-testid="holidays-next-year">
          <Ionicons name="chevron-forward" size={24} color={Colors.primary} />
        </TouchableOpacity>
      </View>

      <ScrollView
        style={styles.scrollView}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}
      >
        {holidays.length === 0 ? (
          <View style={styles.emptyState} data-testid="no-holidays">
            <Ionicons name="flag-outline" size={48} color="#CBD5E1" />
            <Text style={styles.emptyTitle}>No Holidays Found</Text>
            <Text style={styles.emptySubtitle}>No holidays have been added for {year}.</Text>
          </View>
        ) : (
          holidays.map((h) => {
            const past = isPast(h.date);
            const colors = TYPE_COLORS[h.holiday_type] || TYPE_COLORS.company;
            return (
              <View key={h.holiday_id} style={[styles.holidayCard, past && styles.pastCard]} data-testid={`holiday-${h.holiday_id}`}>
                <View style={styles.holidayLeft}>
                  <View style={[styles.typeBadge, { backgroundColor: colors.bg }]}>
                    <Text style={[styles.typeBadgeText, { color: colors.text }]}>{h.holiday_type?.toUpperCase()}</Text>
                  </View>
                  <Text style={[styles.holidayName, past && styles.pastText]}>{h.name}</Text>
                  <Text style={styles.holidayDate}>{formatDate(h.date)}</Text>
                  {h.description && <Text style={styles.holidayDesc}>{h.description}</Text>}
                </View>
                <View style={styles.holidayRight}>
                  <View style={[styles.compBadge, h.compensation === 'leave' ? styles.compLeave : styles.compPay]}>
                    <Ionicons
                      name={h.compensation === 'leave' ? 'calendar-outline' : 'cash-outline'}
                      size={14}
                      color={h.compensation === 'leave' ? '#2563EB' : '#EA580C'}
                    />
                    <Text style={[styles.compText, { color: h.compensation === 'leave' ? '#2563EB' : '#EA580C' }]}>
                      {h.compensation === 'leave' ? 'Leave' : 'Pay'}
                    </Text>
                  </View>
                </View>
              </View>
            );
          })
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#F8FAFC' },
  loadingContainer: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: '#E2E8F0' },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  yearNav: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', paddingVertical: 12, gap: 20 },
  yearLabel: { fontSize: 16, fontWeight: '600', color: Colors.textPrimary },
  scrollView: { flex: 1, padding: 16 },
  emptyState: { alignItems: 'center', justifyContent: 'center', padding: 40 },
  emptyTitle: { fontSize: 16, fontWeight: '600', color: '#64748B', marginTop: 12 },
  emptySubtitle: { fontSize: 13, color: '#94A3B8', marginTop: 4, textAlign: 'center' },
  holidayCard: { backgroundColor: '#FFF', borderRadius: 12, padding: 14, marginBottom: 10, borderWidth: 1, borderColor: '#E2E8F0', flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start' },
  pastCard: { opacity: 0.5 },
  holidayLeft: { flex: 1 },
  typeBadge: { alignSelf: 'flex-start', paddingHorizontal: 8, paddingVertical: 2, borderRadius: 8, marginBottom: 6 },
  typeBadgeText: { fontSize: 10, fontWeight: '700' },
  holidayName: { fontSize: 15, fontWeight: '700', color: '#1E293B', marginBottom: 2 },
  pastText: { color: '#94A3B8' },
  holidayDate: { fontSize: 13, color: '#64748B' },
  holidayDesc: { fontSize: 12, color: '#94A3B8', marginTop: 4, fontStyle: 'italic' },
  holidayRight: { marginLeft: 12 },
  compBadge: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 8, paddingVertical: 4, borderRadius: 8 },
  compLeave: { backgroundColor: '#EFF6FF' },
  compPay: { backgroundColor: '#FFF7ED' },
  compText: { fontSize: 11, fontWeight: '600' },
});
