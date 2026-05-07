import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { useRouter, useFocusEffect } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { LinearGradient } from 'expo-linear-gradient';
import { api } from '../services/api';
import { useAuthStore } from '../store/authStore';
import Colors from '../constants/Colors';
import { Chip } from './Chip';

interface GPAlert {
  id: string;
  branch: string;
  year: number;
  purity: string;
  gp_percent: number;
  threshold: number;
  mom_note: string;
  problem: 'below_floor' | 'above_ceiling';
}

/**
 * Leadership Alerts — compact at-a-glance card shown on the Home screen for
 * superadmin / chairman / coo / md / director roles. Surfaces the top 3
 * unresolved GP anomalies (worst GP% first) with MoM trend context and deep
 * links into the full GP Alerts Center.
 */
export function LeadershipAlertsCard() {
  const router = useRouter();
  const employeeId = useAuthStore(s => s.user?.employee_id);
  const [alerts, setAlerts] = useState<GPAlert[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const { data } = await api.get('/gp-alerts', {
        params: { resolved: false, limit: 100, employee_id: employeeId },
      });
      const all: GPAlert[] = data?.alerts || [];
      setTotal(all.length);
      // Pick the 3 worst — lowest GP% for below_floor, highest GP% for above_ceiling
      const sorted = [...all].sort((a, b) => {
        const aSev = a.problem === 'below_floor' ? a.threshold - a.gp_percent : a.gp_percent - a.threshold;
        const bSev = b.problem === 'below_floor' ? b.threshold - b.gp_percent : b.gp_percent - b.threshold;
        return bSev - aSev;
      });
      setAlerts(sorted.slice(0, 3));
    } catch (e) {
      setAlerts([]);
      setTotal(0);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load])
  );

  if (loading) {
    return (
      <View style={styles.loadingCard}>
        <ActivityIndicator size="small" color={Colors.primary} />
      </View>
    );
  }

  // All clear
  if (total === 0) {
    return (
      <TouchableOpacity
        style={styles.clearCard}
        onPress={() => router.push('/leadership/gold-analysis')}
        data-testid="leadership-alerts-clear"
      >
        <View style={styles.clearIconWrap}>
          <Ionicons name="shield-checkmark" size={22} color={Colors.success} />
        </View>
        <View style={{ flex: 1 }}>
          <Text style={styles.clearTitle}>All Clear — No GP Anomalies</Text>
          <Text style={styles.clearSub}>Tap to view Gold Sales Analysis</Text>
        </View>
        <Ionicons name="chevron-forward" size={18} color={Colors.textSecondary} />
      </TouchableOpacity>
    );
  }

  return (
    <View style={styles.card} data-testid="leadership-alerts-card">
      <LinearGradient
        colors={[Colors.primaryDark, Colors.primary]}
        start={{ x: 0, y: 0 }}
        end={{ x: 1, y: 1 }}
        style={styles.headerBar}
      >
        <View style={styles.headerLeft}>
          <View style={styles.iconBadge}>
            <Ionicons name="alert-circle" size={18} color="#fff" />
          </View>
          <View>
            <Text style={styles.title}>Leadership Alerts</Text>
            <Text style={styles.sub}>
              {total} unresolved GP anomal{total === 1 ? 'y' : 'ies'}
            </Text>
          </View>
        </View>
        <TouchableOpacity
          style={styles.viewAllBtn}
          onPress={() => router.push('/leadership/gp-alerts')}
          data-testid="leadership-alerts-view-all"
        >
          <Text style={styles.viewAllText}>VIEW ALL</Text>
          <Ionicons name="arrow-forward" size={14} color="#fff" />
        </TouchableOpacity>
      </LinearGradient>

      <View style={styles.body}>
        {alerts.map(a => {
          const isBelow = a.problem === 'below_floor';
          const trendDown = a.mom_note?.startsWith('↓');
          return (
            <TouchableOpacity
              key={a.id}
              style={styles.row}
              onPress={() => router.push('/leadership/gp-alerts')}
              data-testid={`leadership-alert-row-${a.id}`}
            >
              <View style={styles.rowLeft}>
                <Text style={styles.branch}>{a.branch}</Text>
                <View style={styles.metaRow}>
                  <Chip tone={isBelow ? 'error' : 'warning'} label={a.purity} size="sm" />
                  <Text style={styles.metaYear}>· {a.year}</Text>
                </View>
              </View>

              <View style={styles.rowRight}>
                <Text
                  style={[
                    styles.gpVal,
                    { color: isBelow ? Colors.error : Colors.warning },
                  ]}
                >
                  {a.gp_percent.toFixed(2)}%
                </Text>
                {a.mom_note ? (
                  <View style={styles.momWrap}>
                    <Ionicons
                      name={trendDown ? 'trending-down' : 'trending-up'}
                      size={10}
                      color={trendDown ? Colors.error : Colors.success}
                    />
                    <Text
                      style={[
                        styles.momText,
                        { color: trendDown ? Colors.error : Colors.success },
                      ]}
                      numberOfLines={1}
                    >
                      {a.mom_note.replace(/^[↓↑→]\s*/, '')}
                    </Text>
                  </View>
                ) : (
                  <Text style={styles.floor}>floor {a.threshold}%</Text>
                )}
              </View>
            </TouchableOpacity>
          );
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  loadingCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 20,
    marginBottom: 12,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
  },
  clearCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    backgroundColor: '#F0FDF4',
    borderWidth: 1,
    borderColor: '#BBF7D0',
    borderRadius: 12,
    padding: 14,
    marginBottom: 12,
  },
  clearIconWrap: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: '#DCFCE7',
    alignItems: 'center',
    justifyContent: 'center',
  },
  clearTitle: { fontSize: 14, fontWeight: '700', color: '#065F46' },
  clearSub: { fontSize: 11, color: '#047857', marginTop: 2 },
  card: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 14,
    marginBottom: 12,
    overflow: 'hidden',
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: Colors.primaryDark,
    shadowOpacity: 0.08,
    shadowOffset: { width: 0, height: 3 },
    shadowRadius: 6,
    elevation: 2,
  },
  headerBar: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 14,
    paddingVertical: 12,
  },
  headerLeft: { flexDirection: 'row', alignItems: 'center', gap: 10, flex: 1 },
  iconBadge: {
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: 'rgba(255,255,255,0.2)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  title: { color: '#fff', fontSize: 14, fontWeight: '700', letterSpacing: 0.3 },
  sub: { color: 'rgba(255,255,255,0.85)', fontSize: 11, marginTop: 2 },
  viewAllBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: 'rgba(255,255,255,0.18)',
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 14,
  },
  viewAllText: { color: '#fff', fontSize: 10, fontWeight: '700', letterSpacing: 0.5 },
  body: { padding: 4 },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 12,
    borderBottomWidth: 1,
    borderBottomColor: '#F3F4F6',
  },
  rowLeft: { flex: 1 },
  branch: {
    fontSize: 13,
    fontWeight: '700',
    color: Colors.textPrimary,
    letterSpacing: 0.3,
  },
  metaRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 4 },
  metaYear: { fontSize: 11, color: Colors.textSecondary },
  rowRight: { alignItems: 'flex-end', minWidth: 110 },
  gpVal: { fontSize: 15, fontWeight: '700' },
  momWrap: { flexDirection: 'row', alignItems: 'center', gap: 2, marginTop: 2 },
  momText: { fontSize: 10, fontWeight: '600', maxWidth: 120 },
  floor: { fontSize: 10, color: Colors.textDisabled, marginTop: 2 },
});

export default LeadershipAlertsCard;
