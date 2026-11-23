import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  Linking,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { payrollAPI, authedUrl } from '../../services/api';
import Colors from '../../constants/Colors';

import { BackButton } from '../../components/BackButton';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export default function MyPayslips() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [payslips, setPayslips] = useState<any[]>([]);
  const [selectedPayslip, setSelectedPayslip] = useState<any>(null);
  const [year, setYear] = useState(new Date().getFullYear());

  const loadData = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const res = await payrollAPI.getMyPayslips(user.employee_id, year);
      setPayslips(res.data || []);
    } catch {
      setPayslips([]);
    } finally {
      setLoading(false);
    }
  }, [user?.employee_id, year]);

  useEffect(() => { loadData(); }, [loadData]);

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    await loadData();
    setRefreshing(false);
  }, [loadData]);

  const openPdf = (payslipId: string) => {
    const url = authedUrl(payrollAPI.getPayslipPdfUrl(payslipId));
    if (Platform.OS === 'web') {
      window.open(url, '_blank');
    } else {
      Linking.openURL(url);
    }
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
        <BackButton onPress={() => selectedPayslip ? setSelectedPayslip(null) : router.canGoBack() ? router.back() : router.replace('/')} testID="payslips-back-btn" />
        <Text style={styles.headerTitle}>{selectedPayslip ? 'Payslip Details' : 'My Payslips'}</Text>
        <View style={{ width: 24 }} />
      </View>

      {!selectedPayslip ? (
        <>
          {/* Year Navigation */}
          <View style={styles.yearNav}>
            <TouchableOpacity onPress={() => { setYear(y => y - 1); setLoading(true); }} data-testid="payslips-prev-year">
              <Ionicons name="chevron-back" size={24} color={Colors.primary} />
            </TouchableOpacity>
            <Text style={styles.yearLabel}>{year}</Text>
            <TouchableOpacity onPress={() => { setYear(y => y + 1); setLoading(true); }} data-testid="payslips-next-year">
              <Ionicons name="chevron-forward" size={24} color={Colors.primary} />
            </TouchableOpacity>
          </View>

          <ScrollView
            style={styles.scrollView}
            refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}
          >
            {payslips.length === 0 ? (
              <View style={styles.emptyState} data-testid="no-payslips">
                <Ionicons name="document-text-outline" size={48} color="#CBD5E1" />
                <Text style={styles.emptyTitle}>No Payslips</Text>
                <Text style={styles.emptySubtitle}>No approved payslips found for {year}.</Text>
              </View>
            ) : (
              payslips.map((ps) => (
                <TouchableOpacity
                  key={ps.payslip_id}
                  style={styles.payslipCard}
                  onPress={() => setSelectedPayslip(ps)}
                  data-testid={`payslip-${ps.payslip_id}`}
                >
                  <View style={styles.payslipLeft}>
                    <View style={styles.monthBadge}>
                      <Text style={styles.monthBadgeText}>{MONTHS[ps.month - 1]}</Text>
                    </View>
                    <View>
                      <Text style={styles.payslipMonth}>{MONTHS[ps.month - 1]} {ps.year}</Text>
                      <Text style={styles.payslipDays}>
                        {ps.present_days} days present | {ps.overtime_hours}h OT
                      </Text>
                    </View>
                  </View>
                  <View style={styles.payslipRight}>
                    <Text style={styles.netPayLabel}>Net Pay</Text>
                    <Text style={styles.netPayAmount}>{ps.currency} {Number(ps.net_pay).toLocaleString()}</Text>
                  </View>
                </TouchableOpacity>
              ))
            )}
          </ScrollView>
        </>
      ) : (
        <ScrollView style={styles.scrollView}>
          {/* Net Pay Summary */}
          <View style={styles.netPayCard} data-testid="payslip-detail">
            <Text style={styles.netPayCardLabel}>Net Pay - {MONTHS[selectedPayslip.month - 1]} {selectedPayslip.year}</Text>
            <Text style={styles.netPayCardAmount}>{selectedPayslip.currency} {Number(selectedPayslip.net_pay).toLocaleString()}</Text>
          </View>

          {/* Attendance Summary */}
          <View style={styles.detailCard}>
            <Text style={styles.sectionTitle}>Attendance</Text>
            <View style={styles.statRow}>
              <View style={styles.stat}><Text style={styles.statLabel}>Present</Text><Text style={styles.statValue}>{selectedPayslip.present_days} days</Text></View>
              <View style={styles.stat}><Text style={styles.statLabel}>Leave</Text><Text style={styles.statValue}>{selectedPayslip.leave_days} days</Text></View>
              <View style={styles.stat}><Text style={styles.statLabel}>Overtime</Text><Text style={styles.statValue}>{selectedPayslip.overtime_hours}h</Text></View>
              <View style={styles.stat}><Text style={styles.statLabel}>Holiday Work</Text><Text style={styles.statValue}>{selectedPayslip.holidays_worked || 0}</Text></View>
            </View>
          </View>

          {/* Earnings */}
          <View style={styles.detailCard}>
            <Text style={styles.sectionTitle}>Earnings</Text>
            {(selectedPayslip.earnings || []).map((e: any, i: number) => (
              <View key={i} style={styles.lineItem}>
                <Text style={styles.lineLabel}>{e.name}</Text>
                <Text style={styles.lineAmount}>{Number(e.amount).toLocaleString()}</Text>
              </View>
            ))}
            <View style={[styles.lineItem, styles.totalLine]}>
              <Text style={styles.totalLabel}>Total Earnings</Text>
              <Text style={styles.totalAmount}>{Number(selectedPayslip.total_earnings).toLocaleString()}</Text>
            </View>
          </View>

          {/* Deductions */}
          {(selectedPayslip.deductions || []).length > 0 && (
            <View style={styles.detailCard}>
              <Text style={styles.sectionTitle}>Deductions</Text>
              {(selectedPayslip.deductions || []).map((d: any, i: number) => (
                <View key={i} style={styles.lineItem}>
                  <Text style={styles.lineLabel}>{d.name}{d.days ? ` (${d.days} days)` : ''}</Text>
                  <Text style={[styles.lineAmount, { color: '#DC2626' }]}>-{Number(d.amount).toLocaleString()}</Text>
                </View>
              ))}
              <View style={[styles.lineItem, styles.totalLine]}>
                <Text style={styles.totalLabel}>Total Deductions</Text>
                <Text style={[styles.totalAmount, { color: '#DC2626' }]}>-{Number(selectedPayslip.total_deductions).toLocaleString()}</Text>
              </View>
            </View>
          )}

          {/* Download */}
          <TouchableOpacity
            style={styles.downloadBtn}
            onPress={() => openPdf(selectedPayslip.payslip_id)}
            data-testid="download-payslip-btn"
          >
            <Ionicons name="download-outline" size={20} color="#FFF" />
            <Text style={styles.downloadBtnText}>Download Payslip</Text>
          </TouchableOpacity>
        </ScrollView>
      )}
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
  payslipCard: { backgroundColor: '#FFF', borderRadius: 12, padding: 14, marginBottom: 10, borderWidth: 1, borderColor: '#E2E8F0', flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  payslipLeft: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  monthBadge: { width: 42, height: 42, borderRadius: 10, backgroundColor: '#EEF2FF', alignItems: 'center', justifyContent: 'center' },
  monthBadgeText: { fontSize: 12, fontWeight: '800', color: '#4F46E5' },
  payslipMonth: { fontSize: 15, fontWeight: '600', color: '#1E293B' },
  payslipDays: { fontSize: 12, color: '#94A3B8', marginTop: 2 },
  payslipRight: { alignItems: 'flex-end' },
  netPayLabel: { fontSize: 10, color: '#94A3B8' },
  netPayAmount: { fontSize: 16, fontWeight: '800', color: '#059669' },
  netPayCard: { backgroundColor: '#059669', borderRadius: 16, padding: 20, alignItems: 'center', marginBottom: 16 },
  netPayCardLabel: { color: 'rgba(255,255,255,0.8)', fontSize: 13 },
  netPayCardAmount: { color: '#FFF', fontSize: 28, fontWeight: '800', marginTop: 4 },
  detailCard: { backgroundColor: '#FFF', borderRadius: 12, padding: 16, marginBottom: 12, borderWidth: 1, borderColor: '#E2E8F0' },
  sectionTitle: { fontSize: 14, fontWeight: '700', color: '#1E293B', marginBottom: 10 },
  statRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  stat: { flex: 1, minWidth: 70, backgroundColor: '#F8FAFC', padding: 8, borderRadius: 8, alignItems: 'center' },
  statLabel: { fontSize: 10, color: '#94A3B8' },
  statValue: { fontSize: 14, fontWeight: '700', color: '#1E293B', marginTop: 2 },
  lineItem: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  lineLabel: { fontSize: 13, color: '#475569' },
  lineAmount: { fontSize: 13, fontWeight: '600', color: '#1E293B' },
  totalLine: { borderTopWidth: 2, borderTopColor: '#E2E8F0', marginTop: 4, paddingTop: 8, borderBottomWidth: 0 },
  totalLabel: { fontSize: 14, fontWeight: '700', color: '#1E293B' },
  totalAmount: { fontSize: 14, fontWeight: '800', color: '#059669' },
  downloadBtn: { backgroundColor: '#1a365d', borderRadius: 12, padding: 14, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, marginBottom: 20 },
  downloadBtnText: { color: '#FFF', fontSize: 15, fontWeight: '700' },
});
