import React, { useEffect, useState } from 'react';
import { View, Text, TouchableOpacity, ActivityIndicator, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { api } from '../../services/api';
import { WColors, getUAEDate } from './constants';

interface WalkInWidgetProps {
  employeeId: string;
  role: string;
}

export const WalkInWidget: React.FC<WalkInWidgetProps> = ({ employeeId, role }) => {
  const router = useRouter();
  const [loading, setLoading] = useState(true);
  const [daily, setDaily] = useState<any>(null);
  const [weekly, setWeekly] = useState<any>(null);
  const [monthly, setMonthly] = useState<any>(null);
  const [yearly, setYearly] = useState<any>(null);

  const isDirectorPlus = ['director', 'cluster_director', 'zonal_director', 'coo', 'md', 'chairman', 'superadmin', 'hr'].includes(role);
  const isManager = ['manager', 'hod'].includes(role);

  useEffect(() => {
    loadData();
    // Web: refresh data when tab/window becomes visible again
    if (Platform.OS === 'web' && typeof document !== 'undefined') {
      const handler = () => { if (document.visibilityState === 'visible') loadData(); };
      document.addEventListener('visibilitychange', handler);
      return () => document.removeEventListener('visibilitychange', handler);
    }
  }, [employeeId]);

  const loadData = async () => {
    setLoading(true);
    const today = getUAEDate();
    const uaeNow = new Date(Date.now() + 4 * 60 * 60 * 1000);
    const year = uaeNow.getUTCFullYear();
    const month = uaeNow.getUTCMonth() + 1;

    try {
      const [dRes] = await Promise.all([
        api.get(`/walk-ins/shift-summary?employee_id=${employeeId}`),
      ]);
      setDaily(dRes.data);

      if (isDirectorPlus) {
        const [wRes, mRes, yRes] = await Promise.all([
          api.get(`/walk-ins/analytics/weekly?employee_id=${employeeId}&date=${today}`).catch(() => ({ data: null })),
          api.get(`/walk-ins/analytics/monthly?employee_id=${employeeId}&year=${year}&month=${month}`).catch(() => ({ data: null })),
          api.get(`/walk-ins/analytics/yearly?employee_id=${employeeId}&year=${year}`).catch(() => ({ data: null })),
        ]);
        setWeekly(wRes.data);
        setMonthly(mRes.data);
        setYearly(yRes.data);
      }
    } catch {}
    setLoading(false);
  };

  if (loading) {
    return (
      <View style={widgetStyles.container}>
        <View style={widgetStyles.header}>
          <Ionicons name="footsteps" size={18} color="#FF6F00" />
          <Text style={widgetStyles.title}>Walk-In Tracker</Text>
        </View>
        <ActivityIndicator size="small" color={WColors.primary} style={{ padding: 20 }} />
      </View>
    );
  }

  const d = daily;
  const myGroups = d?.total_groups || 0;
  const myPeople = d?.total_customers || 0;
  const target = d?.target;

  return (
    <TouchableOpacity
      style={widgetStyles.container}
      activeOpacity={0.85}
      onPress={() => router.push('/walk-ins')}
      data-testid="walkin-widget"
    >
      <View style={widgetStyles.header}>
        <View style={widgetStyles.iconWrap}>
          <Ionicons name="footsteps" size={18} color="#FFF" />
        </View>
        <Text style={widgetStyles.title}>Walk-In Tracker</Text>
        <View style={{ flex: 1 }} />
        <Text style={widgetStyles.todayLabel}>Today</Text>
        <Ionicons name="chevron-forward" size={16} color={WColors.textLight} />
      </View>

      {/* Daily Summary Row */}
      <View style={widgetStyles.statsRow}>
        <View style={widgetStyles.statItem}>
          <Text style={[widgetStyles.statVal, { color: WColors.primary }]}>{myGroups}</Text>
          <Text style={widgetStyles.statLabel}>Groups</Text>
        </View>
        <View style={widgetStyles.divider} />
        <View style={widgetStyles.statItem}>
          <Text style={[widgetStyles.statVal, { color: WColors.text }]}>{myPeople}</Text>
          <Text style={widgetStyles.statLabel}>People</Text>
        </View>
        <View style={widgetStyles.divider} />
        <View style={widgetStyles.statItem}>
          <Text style={[widgetStyles.statVal, { color: '#10B981' }]}>{d?.purchase?.groups || 0}</Text>
          <Text style={widgetStyles.statLabel}>Sales</Text>
        </View>
        <View style={widgetStyles.divider} />
        <View style={widgetStyles.statItem}>
          <Text style={[widgetStyles.statVal, { color: '#3B82F6' }]}>{d?.scheme?.groups || 0}</Text>
          <Text style={widgetStyles.statLabel}>Scheme</Text>
        </View>
      </View>

      {/* Target Progress - managers+ */}
      {(isManager || isDirectorPlus) && target && (
        <View style={widgetStyles.targetSection}>
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
            <Text style={widgetStyles.targetText}>Target: {target.current}/{target.daily_target}</Text>
            <Text style={[widgetStyles.targetPct, {
              color: target.percentage >= 100 ? '#10B981' : target.percentage >= 70 ? '#F59E0B' : WColors.primary,
            }]}>{Math.min(target.percentage, 100).toFixed(0)}%</Text>
          </View>
          <View style={widgetStyles.progressTrack}>
            <View style={[widgetStyles.progressFill, {
              width: `${Math.min(target.percentage, 100)}%`,
              backgroundColor: target.percentage >= 100 ? '#10B981' : target.percentage >= 70 ? '#F59E0B' : WColors.primary,
            }]} />
          </View>
        </View>
      )}

      {/* Director+ Extended Stats */}
      {isDirectorPlus && (weekly || monthly || yearly) && (
        <View style={widgetStyles.extendedRow}>
          {weekly && (
            <View style={widgetStyles.extItem}>
              <Text style={widgetStyles.extVal}>{weekly.total_walk_ins || 0}</Text>
              <Text style={widgetStyles.extLabel}>This Week</Text>
            </View>
          )}
          {monthly && (
            <View style={widgetStyles.extItem}>
              <Text style={widgetStyles.extVal}>{monthly.total_walk_ins || 0}</Text>
              <Text style={widgetStyles.extLabel}>This Month</Text>
            </View>
          )}
          {yearly && (
            <View style={widgetStyles.extItem}>
              <Text style={widgetStyles.extVal}>{yearly.total_walk_ins || 0}</Text>
              <Text style={widgetStyles.extLabel}>This Year</Text>
            </View>
          )}
          {weekly && (
            <View style={widgetStyles.extItem}>
              <Text style={[widgetStyles.extVal, { color: '#10B981' }]}>{weekly.conversion_rate || 0}%</Text>
              <Text style={widgetStyles.extLabel}>Conv. Rate</Text>
            </View>
          )}
        </View>
      )}
    </TouchableOpacity>
  );
};

const widgetStyles = {
  container: {
    backgroundColor: '#FFFFFF',
    marginHorizontal: 16,
    marginTop: 16,
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: '#E5E7EB',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.06,
    shadowRadius: 8,
    elevation: 3,
  } as any,
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 12,
    gap: 8,
  } as any,
  iconWrap: {
    width: 32,
    height: 32,
    borderRadius: 8,
    backgroundColor: '#FF6F00',
    alignItems: 'center',
    justifyContent: 'center',
  } as any,
  title: {
    fontSize: 15,
    fontWeight: '700',
    color: WColors.text,
  } as any,
  todayLabel: {
    fontSize: 11,
    fontWeight: '600',
    color: WColors.textLight,
    marginRight: 2,
  } as any,
  statsRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-around',
    paddingVertical: 10,
    backgroundColor: '#F9FAFB',
    borderRadius: 10,
    marginBottom: 8,
  } as any,
  statItem: {
    alignItems: 'center',
    flex: 1,
  } as any,
  statVal: {
    fontSize: 20,
    fontWeight: '800',
  } as any,
  statLabel: {
    fontSize: 9,
    color: WColors.textLight,
    marginTop: 2,
  } as any,
  divider: {
    width: 1,
    height: 28,
    backgroundColor: '#E5E7EB',
  } as any,
  targetSection: {
    paddingTop: 8,
    paddingBottom: 4,
  } as any,
  targetText: {
    fontSize: 12,
    fontWeight: '600',
    color: WColors.text,
  } as any,
  targetPct: {
    fontSize: 16,
    fontWeight: '800',
  } as any,
  progressTrack: {
    height: 6,
    backgroundColor: '#F3F4F6',
    borderRadius: 3,
    overflow: 'hidden',
  } as any,
  progressFill: {
    height: 6,
    borderRadius: 3,
  } as any,
  extendedRow: {
    flexDirection: 'row',
    justifyContent: 'space-around',
    paddingTop: 10,
    marginTop: 6,
    borderTopWidth: 1,
    borderTopColor: '#F3F4F6',
  } as any,
  extItem: {
    alignItems: 'center',
    flex: 1,
  } as any,
  extVal: {
    fontSize: 16,
    fontWeight: '700',
    color: WColors.primary,
  } as any,
  extLabel: {
    fontSize: 9,
    color: WColors.textLight,
    marginTop: 2,
  } as any,
};
