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
import { rosterAPI, shiftAPI } from '../../services/api';
import Colors from '../../constants/Colors';

const DAY_LABELS: Record<string, string> = {
  sunday: 'Sunday',
  monday: 'Monday',
  tuesday: 'Tuesday',
  wednesday: 'Wednesday',
  thursday: 'Thursday',
  friday: 'Friday',
  saturday: 'Saturday',
};

export default function MyRoster() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [roster, setRoster] = useState<any>(null);
  const [shift, setShift] = useState<any>(null);
  const [month, setMonth] = useState(new Date().getMonth() + 1);
  const [year, setYear] = useState(new Date().getFullYear());

  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

  const loadData = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const res = await rosterAPI.getMyRoster(user.employee_id, year, month);
      const data = res.data;
      if (data && data.length > 0) {
        setRoster(data[0]);
        // Load shift details
        try {
          const shiftRes = await shiftAPI.getShift(data[0].shift_id);
          setShift(shiftRes.data);
        } catch {}
      } else {
        setRoster(null);
        setShift(null);
      }
    } catch {
      setRoster(null);
      setShift(null);
    } finally {
      setLoading(false);
    }
  }, [user?.employee_id, month, year]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    await loadData();
    setRefreshing(false);
  }, [loadData]);

  const changeMonth = (delta: number) => {
    let m = month + delta;
    let y = year;
    if (m > 12) { m = 1; y++; }
    if (m < 1) { m = 12; y--; }
    setMonth(m);
    setYear(y);
    setLoading(true);
  };

  const formatSlot = (slot: { start: string; end: string }) => {
    const fmt = (t: string) => {
      const [h, min] = t.split(':').map(Number);
      const period = h >= 12 ? 'PM' : 'AM';
      const hour = h > 12 ? h - 12 : h === 0 ? 12 : h;
      return `${hour}:${min.toString().padStart(2, '0')} ${period}`;
    };
    return `${fmt(slot.start)} - ${fmt(slot.end)}`;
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
        <TouchableOpacity onPress={() => router.back()} data-testid="roster-back-btn">
          <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>My Roster</Text>
        <View style={{ width: 24 }} />
      </View>

      {/* Month Navigation */}
      <View style={styles.monthNav}>
        <TouchableOpacity onPress={() => changeMonth(-1)} data-testid="roster-prev-month">
          <Ionicons name="chevron-back" size={24} color={Colors.primary} />
        </TouchableOpacity>
        <Text style={styles.monthLabel}>{MONTHS[month - 1]} {year}</Text>
        <TouchableOpacity onPress={() => changeMonth(1)} data-testid="roster-next-month">
          <Ionicons name="chevron-forward" size={24} color={Colors.primary} />
        </TouchableOpacity>
      </View>

      <ScrollView
        style={styles.scrollView}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}
      >
        {!roster ? (
          <View style={styles.emptyState} data-testid="no-roster">
            <Ionicons name="calendar-outline" size={48} color="#CBD5E1" />
            <Text style={styles.emptyTitle}>No Roster Assigned</Text>
            <Text style={styles.emptySubtitle}>Your roster for {MONTHS[month - 1]} {year} has not been assigned yet.</Text>
          </View>
        ) : (
          <>
            {/* Shift Card */}
            <View style={styles.shiftCard} data-testid="shift-card">
              <View style={styles.shiftHeader}>
                <Ionicons name="time" size={24} color={Colors.primary} />
                <Text style={styles.shiftTitle}>{shift?.name || roster.shift_id}</Text>
              </View>
              {shift && (
                <>
                  <View style={styles.shiftTypeBadge}>
                    <Text style={styles.shiftTypeText}>{shift.shift_type?.toUpperCase()}</Text>
                  </View>
                  {shift.slots?.map((slot: any, i: number) => (
                    <View key={i} style={styles.slotRow}>
                      <Ionicons name="time-outline" size={18} color="#64748B" />
                      <Text style={styles.slotText}>Slot {i + 1}: {formatSlot(slot)}</Text>
                    </View>
                  ))}
                  {shift.break_minutes > 0 && (
                    <View style={styles.slotRow}>
                      <Ionicons name="cafe-outline" size={18} color="#64748B" />
                      <Text style={styles.slotText}>Break: {shift.break_minutes} minutes</Text>
                    </View>
                  )}
                  {shift.description && (
                    <Text style={styles.shiftDesc}>{shift.description}</Text>
                  )}
                </>
              )}
            </View>

            {/* Weekly Off */}
            <View style={styles.weeklyOffCard} data-testid="weekly-off-card">
              <View style={styles.weeklyOffHeader}>
                <Ionicons name="sunny-outline" size={24} color="#F59E0B" />
                <Text style={styles.weeklyOffTitle}>Weekly Off</Text>
              </View>
              <Text style={styles.weeklyOffDay}>
                {roster.weekly_off_day ? DAY_LABELS[roster.weekly_off_day] || roster.weekly_off_day : 'Not Assigned'}
              </Text>
              <Text style={styles.weeklyOffNote}>Your weekly day off for this month</Text>
            </View>

            {/* Assignment Info */}
            <View style={styles.infoCard}>
              <Text style={styles.infoLabel}>Assigned By</Text>
              <Text style={styles.infoValue}>{roster.assigned_by || '-'}</Text>
              {roster.notes && (
                <>
                  <Text style={[styles.infoLabel, { marginTop: 8 }]}>Notes</Text>
                  <Text style={styles.infoValue}>{roster.notes}</Text>
                </>
              )}
            </View>
          </>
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
  monthNav: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', paddingVertical: 12, gap: 20 },
  monthLabel: { fontSize: 16, fontWeight: '600', color: Colors.textPrimary },
  scrollView: { flex: 1, padding: 16 },
  emptyState: { alignItems: 'center', justifyContent: 'center', padding: 40 },
  emptyTitle: { fontSize: 16, fontWeight: '600', color: '#64748B', marginTop: 12 },
  emptySubtitle: { fontSize: 13, color: '#94A3B8', marginTop: 4, textAlign: 'center' },
  shiftCard: { backgroundColor: '#FFF', borderRadius: 12, padding: 16, marginBottom: 12, borderWidth: 1, borderColor: '#E2E8F0' },
  shiftHeader: { flexDirection: 'row', alignItems: 'center', gap: 10, marginBottom: 8 },
  shiftTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  shiftTypeBadge: { alignSelf: 'flex-start', backgroundColor: '#EEF2FF', paddingHorizontal: 10, paddingVertical: 3, borderRadius: 12, marginBottom: 10 },
  shiftTypeText: { fontSize: 11, fontWeight: '700', color: '#4F46E5' },
  slotRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 4 },
  slotText: { fontSize: 14, color: '#334155' },
  shiftDesc: { fontSize: 12, color: '#94A3B8', marginTop: 8, fontStyle: 'italic' },
  weeklyOffCard: { backgroundColor: '#FFF', borderRadius: 12, padding: 16, marginBottom: 12, borderWidth: 1, borderColor: '#E2E8F0' },
  weeklyOffHeader: { flexDirection: 'row', alignItems: 'center', gap: 10, marginBottom: 8 },
  weeklyOffTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  weeklyOffDay: { fontSize: 22, fontWeight: '800', color: '#F59E0B', marginBottom: 4 },
  weeklyOffNote: { fontSize: 12, color: '#94A3B8' },
  infoCard: { backgroundColor: '#FFF', borderRadius: 12, padding: 16, marginBottom: 12, borderWidth: 1, borderColor: '#E2E8F0' },
  infoLabel: { fontSize: 12, color: '#94A3B8', fontWeight: '600' },
  infoValue: { fontSize: 14, color: '#334155', marginTop: 2 },
});
