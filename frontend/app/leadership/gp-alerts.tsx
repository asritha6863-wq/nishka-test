import React, { useCallback, useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  Alert,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useFocusEffect } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { Chip } from '../../components/Chip';

interface GPAlert {
  id: string;
  branch: string;
  year: number;
  purity: string;
  gp_percent: number;
  net_amount: number;
  gold_gp: number;
  threshold: number;
  problem: 'below_floor' | 'above_ceiling';
  mom_delta_pts: number | null;
  mom_note: string;
  trigger: string;
  created_at: string;
  resolved: boolean;
}

type FilterTab = 'unresolved' | 'resolved';

export default function GPAlertsCenter() {
  const router = useRouter();
  const [tab, setTab] = useState<FilterTab>('unresolved');
  const [alerts, setAlerts] = useState<GPAlert[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [evaluating, setEvaluating] = useState(false);
  const [resolvingId, setResolvingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const { data } = await api.get('/gp-alerts', {
        params: { resolved: tab === 'resolved', limit: 200 },
      });
      setAlerts(data?.alerts || []);
    } catch (e) {
      console.log('gp-alerts load error', e);
      setAlerts([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [tab]);

  useEffect(() => {
    setLoading(true);
    load();
  }, [load]);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load])
  );

  const onRefresh = () => {
    setRefreshing(true);
    load();
  };

  const runEvaluate = async () => {
    try {
      setEvaluating(true);
      const { data } = await api.post('/gp-alerts/evaluate');
      Alert.alert('Evaluation Complete', `${data?.count ?? 0} alert(s) detected.`);
      setTab('unresolved');
      await load();
    } catch (e: any) {
      Alert.alert('Error', e?.response?.data?.detail || 'Failed to evaluate alerts.');
    } finally {
      setEvaluating(false);
    }
  };

  const resolve = async (a: GPAlert) => {
    try {
      setResolvingId(a.id);
      await api.post(`/gp-alerts/${a.id}/resolve`);
      setAlerts(prev => prev.filter(x => x.id !== a.id));
    } catch (e: any) {
      Alert.alert('Error', e?.response?.data?.detail || 'Failed to resolve alert.');
    } finally {
      setResolvingId(null);
    }
  };

  // Group by branch for display
  const grouped: Record<string, GPAlert[]> = {};
  alerts.forEach(a => {
    if (!grouped[a.branch]) grouped[a.branch] = [];
    grouped[a.branch].push(a);
  });
  const branches = Object.keys(grouped).sort();

  const fmtCurrency = (n: number) =>
    new Intl.NumberFormat('en-AE', { maximumFractionDigits: 0 }).format(n || 0);

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>GP Alerts Center</Text>
          <Text style={styles.headerSub}>Gold gross-profit anomalies</Text>
        </View>
        <TouchableOpacity
          style={[styles.evalBtn, evaluating && { opacity: 0.6 }]}
          onPress={runEvaluate}
          disabled={evaluating}
          data-testid="gp-alerts-evaluate-btn"
        >
          {evaluating ? (
            <ActivityIndicator size="small" color="#fff" />
          ) : (
            <>
              <Ionicons name="refresh" size={16} color="#fff" />
              <Text style={styles.evalBtnText}>Re-evaluate</Text>
            </>
          )}
        </TouchableOpacity>
      </View>

      <View style={styles.tabs}>
        {(['unresolved', 'resolved'] as FilterTab[]).map(k => (
          <TouchableOpacity
            key={k}
            style={[styles.tabBtn, tab === k && styles.tabBtnActive]}
            onPress={() => setTab(k)}
            data-testid={`gp-tab-${k}`}
          >
            <Text style={[styles.tabBtnText, tab === k && styles.tabBtnTextActive]}>
              {k === 'unresolved' ? 'Open' : 'Resolved'}
            </Text>
          </TouchableOpacity>
        ))}
        <View style={styles.countPill}>
          <Text style={styles.countPillText}>{alerts.length}</Text>
        </View>
      </View>

      {loading ? (
        <View style={styles.centerFill}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      ) : alerts.length === 0 ? (
        <View style={styles.centerFill}>
          <Ionicons name="shield-checkmark" size={48} color={Colors.success} />
          <Text style={styles.emptyTitle}>
            {tab === 'unresolved' ? 'No open alerts' : 'No resolved alerts yet'}
          </Text>
          <Text style={styles.emptySub}>
            {tab === 'unresolved'
              ? 'Gold GP% is within configured thresholds across all branches.'
              : 'Resolve an alert from the Open tab to see it here.'}
          </Text>
        </View>
      ) : (
        <ScrollView
          contentContainerStyle={{ padding: 16, paddingBottom: 40 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
        >
          {branches.map(b => (
            <View key={b} style={styles.branchBlock} data-testid={`gp-alert-branch-${b}`}>
              <View style={styles.branchHeader}>
                <Ionicons name="storefront-outline" size={18} color={Colors.primary} />
                <Text style={styles.branchName}>{b}</Text>
                <Chip
                  tone={grouped[b].length > 2 ? 'error' : 'warning'}
                  label={`${grouped[b].length} alert${grouped[b].length > 1 ? 's' : ''}`}
                  size="sm"
                />
              </View>

              {grouped[b]
                .sort((a, c) => a.gp_percent - c.gp_percent)
                .map(a => {
                  const isBelow = a.problem === 'below_floor';
                  const trendDown = (a.mom_delta_pts ?? 0) < 0;
                  return (
                    <View key={a.id} style={styles.alertCard} data-testid={`gp-alert-${a.id}`}>
                      <View style={styles.alertRow}>
                        <Chip
                          tone={isBelow ? 'error' : 'warning'}
                          label={`${a.purity} · ${a.year}`}
                          size="sm"
                          icon={isBelow ? 'trending-down' : 'trending-up'}
                        />
                        <Chip
                          tone={isBelow ? 'error' : 'warning'}
                          label={isBelow ? 'BELOW FLOOR' : 'ABOVE CEILING'}
                          size="sm"
                        />
                      </View>

                      <View style={styles.metricsRow}>
                        <View style={styles.metric}>
                          <Text style={styles.metricLabel}>GP %</Text>
                          <Text
                            style={[
                              styles.metricVal,
                              { color: isBelow ? Colors.error : Colors.warning },
                            ]}
                          >
                            {a.gp_percent.toFixed(2)}%
                          </Text>
                        </View>
                        <View style={styles.metric}>
                          <Text style={styles.metricLabel}>Threshold</Text>
                          <Text style={styles.metricVal}>{a.threshold.toFixed(2)}%</Text>
                        </View>
                        <View style={styles.metric}>
                          <Text style={styles.metricLabel}>Net Amount</Text>
                          <Text style={styles.metricVal}>AED {fmtCurrency(a.net_amount)}</Text>
                        </View>
                        <View style={styles.metric}>
                          <Text style={styles.metricLabel}>Gold GP</Text>
                          <Text style={styles.metricVal}>AED {fmtCurrency(a.gold_gp)}</Text>
                        </View>
                      </View>

                      {a.mom_note ? (
                        <View
                          style={[
                            styles.momRow,
                            {
                              backgroundColor: trendDown ? '#FEE2E2' : '#D1FAE5',
                              borderColor: trendDown ? '#FCA5A5' : '#6EE7B7',
                            },
                          ]}
                        >
                          <Ionicons
                            name={trendDown ? 'trending-down' : 'trending-up'}
                            size={14}
                            color={trendDown ? Colors.error : Colors.success}
                          />
                          <Text
                            style={[
                              styles.momText,
                              { color: trendDown ? '#991B1B' : '#065F46' },
                            ]}
                          >
                            {a.mom_note}
                          </Text>
                        </View>
                      ) : (
                        <Text style={styles.noMom}>
                          Upload latest Excel for Month-over-Month trend.
                        </Text>
                      )}

                      {!a.resolved && (
                        <TouchableOpacity
                          style={[
                            styles.resolveBtn,
                            resolvingId === a.id && { opacity: 0.5 },
                          ]}
                          disabled={resolvingId === a.id}
                          onPress={() => resolve(a)}
                          data-testid={`gp-alert-resolve-${a.id}`}
                        >
                          {resolvingId === a.id ? (
                            <ActivityIndicator size="small" color="#fff" />
                          ) : (
                            <>
                              <Ionicons name="checkmark-circle" size={16} color="#fff" />
                              <Text style={styles.resolveBtnText}>Mark Resolved</Text>
                            </>
                          )}
                        </TouchableOpacity>
                      )}
                    </View>
                  );
                })}
            </View>
          ))}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    paddingHorizontal: 16,
    paddingVertical: 14,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  headerSub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  evalBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: Colors.primary,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 18,
  },
  evalBtnText: { color: '#fff', fontWeight: '700', fontSize: 12 },
  tabs: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  tabBtn: {
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 16,
    backgroundColor: '#F3F4F6',
  },
  tabBtnActive: { backgroundColor: Colors.primary },
  tabBtnText: { fontSize: 13, color: Colors.textSecondary, fontWeight: '600' },
  tabBtnTextActive: { color: '#fff' },
  countPill: {
    marginLeft: 'auto',
    backgroundColor: Colors.primaryLighter,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 12,
  },
  countPillText: { color: Colors.primaryDark, fontWeight: '700', fontSize: 12 },
  centerFill: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 32, gap: 10 },
  emptyTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  emptySub: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center' },
  branchBlock: { marginBottom: 20 },
  branchHeader: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 10 },
  branchName: {
    flex: 1,
    fontSize: 16,
    fontWeight: '700',
    color: Colors.textPrimary,
    letterSpacing: 0.5,
  },
  alertCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: Colors.primaryDark,
    shadowOpacity: 0.04,
    shadowOffset: { width: 0, height: 2 },
    shadowRadius: 4,
    elevation: 1,
  },
  alertRow: { flexDirection: 'row', gap: 8, marginBottom: 12, flexWrap: 'wrap' },
  metricsRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 12, marginBottom: 10 },
  metric: { minWidth: 84, flexBasis: '22%' },
  metricLabel: { fontSize: 10, color: Colors.textSecondary, textTransform: 'uppercase' },
  metricVal: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary, marginTop: 2 },
  momRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 8,
    borderWidth: 1,
    marginBottom: 10,
  },
  momText: { fontSize: 12, fontWeight: '600' },
  noMom: { fontSize: 11, color: Colors.textDisabled, fontStyle: 'italic', marginBottom: 10 },
  resolveBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    backgroundColor: Colors.success,
    paddingVertical: 10,
    borderRadius: 8,
  },
  resolveBtnText: { color: '#fff', fontWeight: '700', fontSize: 13 },
});
