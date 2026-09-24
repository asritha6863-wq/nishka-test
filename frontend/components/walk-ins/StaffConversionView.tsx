import React, { useState, useEffect, useCallback } from 'react';
import { View, Text, ActivityIndicator, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { WColors, getUAEDate } from './constants';
import { styles } from './styles';
import { UnmatchedSalespersons } from './UnmatchedSalespersons';

interface StaffConversionViewProps {
  employeeId?: string;
  branch?: string;
  canMap?: boolean;
}

const convColor = (rate: number | null) => {
  if (rate == null) return WColors.textLight;
  if (rate >= 60) return '#10B981';
  if (rate >= 30) return '#F59E0B';
  return '#EF4444';
};

const rangeFor = (period: 'week' | 'month') => {
  const to = getUAEDate(); // YYYY-MM-DD (UAE)
  if (period === 'month') return { from: `${to.slice(0, 7)}-01`, to };
  const d = new Date(`${to}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() - 6);
  return { from: d.toISOString().slice(0, 10), to };
};

export const StaffConversionView: React.FC<StaffConversionViewProps> = ({ employeeId, branch, canMap = false }) => {
  const [period, setPeriod] = useState<'week' | 'month'>('week');
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [mappedNote, setMappedNote] = useState<string | null>(null);

  const load = useCallback(() => {
    if (!employeeId) return;
    const { from, to } = rangeFor(period);
    const bp = branch ? `&branch=${branch}` : '';
    setLoading(true);
    api.get(`/walk-ins/analytics/staff-conversion?employee_id=${employeeId}&date_from=${from}&date_to=${to}${bp}`)
      .then((r) => setData(r.data)).catch(() => setData(null)).finally(() => setLoading(false));
  }, [employeeId, branch, period]);

  useEffect(() => { load(); }, [load]);

  if (loading && !data) return <View style={styles.loader}><ActivityIndicator size="large" color={WColors.primary} /></View>;

  const s = data?.summary || {};
  const staff: any[] = data?.staff || [];
  const overall = s.overall_conversion;
  const coverageLow = !!s.coverage_low;
  const showConv = (rate: number | null, low: boolean) => (low || rate == null ? '—' : `${rate}%`);
  const top = s.top_closer;
  const coaching = staff.filter((x) => x.needs_coaching);
  const ranked = [...staff].filter((x) => x.rank).sort((a, b) => a.rank - b.rank);

  return (
    <View testID="staff-conversion-view">
      {/* Period toggle */}
      <View style={{ flexDirection: 'row', gap: 6, marginBottom: 12 }}>
        {(['week', 'month'] as const).map((p) => (
          <TouchableOpacity
            key={p}
            onPress={() => setPeriod(p)}
            style={{ paddingHorizontal: 16, paddingVertical: 7, borderRadius: 999, borderWidth: 1, borderColor: period === p ? WColors.primary : '#E2E8F0', backgroundColor: period === p ? WColors.primary : '#fff' }}
            testID={`sc-period-${p}`}
          >
            <Text style={{ fontSize: 12, fontWeight: '700', color: period === p ? '#fff' : WColors.textLight }}>{p === 'week' ? 'This Week' : 'This Month'}</Text>
          </TouchableOpacity>
        ))}
      </View>

      {/* Top closer hero */}
      {top && (
        <View style={{ backgroundColor: '#FFFBEB', borderColor: '#FCD34D', borderWidth: 1, borderRadius: 14, padding: 14, marginBottom: 12, flexDirection: 'row', alignItems: 'center' }} testID="sc-top-closer">
          <View style={{ width: 40, height: 40, borderRadius: 20, backgroundColor: '#FDE68A', alignItems: 'center', justifyContent: 'center', marginRight: 12 }}>
            <Ionicons name="trophy" size={20} color="#B45309" />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={{ fontSize: 10, fontWeight: '800', color: '#B45309', letterSpacing: 0.5 }}>TOP CLOSER {period === 'week' ? 'THIS WEEK' : 'THIS MONTH'}</Text>
            <Text style={{ fontSize: 15, fontWeight: '800', color: '#78350F' }} numberOfLines={1}>{top.employee_name}</Text>
          </View>
          <View style={{ alignItems: 'flex-end' }}>
            <Text style={{ fontSize: 22, fontWeight: '800', color: '#B45309' }}>{top.conversion_rate}%</Text>
            <Text style={{ fontSize: 10, color: '#92400E' }}>{top.bills}/{top.attended_groups}</Text>
          </View>
        </View>
      )}

      {/* Low-conversion nudge (director coaching) */}
      {coaching.length > 0 && (
        <View style={{ backgroundColor: '#FEF2F2', borderColor: '#FCA5A5', borderWidth: 1, borderRadius: 12, padding: 12, marginBottom: 12 }} testID="sc-coaching-banner">
          <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 4 }}>
            <Ionicons name="alert-circle" size={16} color="#DC2626" />
            <Text style={{ fontSize: 12.5, fontWeight: '800', color: '#B91C1C', marginLeft: 6 }}>{coaching.length} to coach</Text>
          </View>
          <Text style={{ fontSize: 11.5, color: '#7F1D1D', lineHeight: 16 }}>
            {coaching.map((c) => c.employee_name.split(' ')[0]).join(', ')} attended many customers but billed few — worth a quick coaching chat.
          </Text>
        </View>
      )}

      {/* Summary card */}
      <View style={[styles.chartContainer, { borderLeftWidth: 3, borderLeftColor: convColor(overall) }]}>
        <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 10 }}>
          <Ionicons name="people" size={16} color={WColors.primary} />
          <Text style={[styles.chartTitle, { marginLeft: 6, marginBottom: 0 }]}>Attended → Billed</Text>
          <View style={{ flex: 1 }} />
          <TouchableOpacity onPress={load} testID="sc-refresh" style={{ padding: 4 }}>
            <Ionicons name="refresh" size={16} color={WColors.textLight} />
          </TouchableOpacity>
        </View>
        <View style={{ flexDirection: 'row', justifyContent: 'space-around', marginBottom: 4 }}>
          <View style={{ alignItems: 'center' }}>
            <Text style={{ fontSize: 26, fontWeight: '800', color: WColors.primary }} testID="sc-total-attended">{s.total_attended_groups || 0}</Text>
            <Text style={{ fontSize: 10, color: WColors.textLight }}>Attended</Text>
          </View>
          <View style={{ alignItems: 'center', justifyContent: 'center' }}>
            <Ionicons name="arrow-forward" size={20} color={WColors.textLight} />
          </View>
          <View style={{ alignItems: 'center' }}>
            <Text style={{ fontSize: 26, fontWeight: '800', color: '#10B981' }} testID="sc-total-bills">{s.total_bills_matched || 0}</Text>
            <Text style={{ fontSize: 10, color: WColors.textLight }}>Billed</Text>
          </View>
          <View style={{ alignItems: 'center' }}>
            <Text style={{ fontSize: 26, fontWeight: '800', color: coverageLow ? WColors.textLight : convColor(overall) }} testID="sc-overall-conversion">{showConv(overall, coverageLow)}</Text>
            <Text style={{ fontSize: 10, color: WColors.textLight }}>Conversion</Text>
          </View>
        </View>
        {coverageLow && (
          <Text style={{ fontSize: 10.5, color: WColors.textLight, textAlign: 'center', marginTop: 8, lineHeight: 15 }} testID="sc-coverage-note">
            {s.total_attended_groups > 0
              ? `Only ${s.total_attended_groups} walk-in${s.total_attended_groups === 1 ? '' : 's'} tagged vs ${s.total_bills_matched} bills — conversion % sharpens as staff tagging catches up with billing.`
              : 'No walk-ins tagged to staff yet. On the Entry tab, pick the attending staff before logging a group, and conversion % will appear here.'}
          </Text>
        )}
      </View>

      {/* Per-staff leaderboard table */}
      <View style={[styles.chartContainer, { paddingHorizontal: 0 }]}>
        <View style={{ flexDirection: 'row', paddingHorizontal: 12, paddingBottom: 8, borderBottomWidth: 1, borderBottomColor: '#F3F4F6' }}>
          <Text style={{ width: 26, fontSize: 10, fontWeight: '800', color: WColors.textLight }}>#</Text>
          <Text style={{ flex: 2, fontSize: 10, fontWeight: '800', color: WColors.textLight }}>STAFF</Text>
          <Text style={{ flex: 1, fontSize: 10, fontWeight: '800', color: WColors.textLight, textAlign: 'center' }}>ATT</Text>
          <Text style={{ flex: 1, fontSize: 10, fontWeight: '800', color: WColors.textLight, textAlign: 'center' }}>BILL</Text>
          <Text style={{ flex: 1, fontSize: 10, fontWeight: '800', color: WColors.textLight, textAlign: 'center' }}>CONV%</Text>
        </View>
        {staff.length === 0 ? (
          <Text style={[styles.noData, { paddingVertical: 20 }]}>
            No staff tagged on walk-ins yet. On the Entry tab, pick the attending staff before logging a group.
          </Text>
        ) : (
          staff.map((r, i) => (
            <View key={r.employee_id || i} style={{ flexDirection: 'row', alignItems: 'center', paddingHorizontal: 12, paddingVertical: 10, borderBottomWidth: i < staff.length - 1 ? 1 : 0, borderBottomColor: '#F9FAFB', backgroundColor: r.rank === 1 ? '#FFFBEB' : (r.needs_coaching ? '#FEF7F7' : 'transparent') }} testID={`sc-row-${r.employee_id}`}>
              <View style={{ width: 26 }}>
                {r.rank ? <Text style={{ fontSize: 12, fontWeight: '800', color: r.rank === 1 ? '#B45309' : WColors.textLight }}>{r.rank}</Text> : <Text style={{ fontSize: 12, color: '#E2E8F0' }}>—</Text>}
              </View>
              <View style={{ flex: 2 }}>
                <Text style={{ fontSize: 12.5, fontWeight: '700', color: WColors.text }} numberOfLines={1}>{r.employee_name}{r.needs_coaching ? ' ⚠️' : ''}</Text>
                <Text style={{ fontSize: 10, color: WColors.textLight }}>{r.attended_customers} customers</Text>
              </View>
              <Text style={{ flex: 1, fontSize: 14, fontWeight: '700', color: WColors.primary, textAlign: 'center' }}>{r.attended_groups}</Text>
              <Text style={{ flex: 1, fontSize: 14, fontWeight: '700', color: '#10B981', textAlign: 'center' }}>{r.bills}</Text>
              <View style={{ flex: 1, alignItems: 'center' }}>
                <View style={{ backgroundColor: r.coverage_low ? '#F1F5F9' : `${convColor(r.conversion_rate)}22`, borderRadius: 8, paddingHorizontal: 6, paddingVertical: 2 }}>
                  <Text style={{ fontSize: 12.5, fontWeight: '800', color: r.coverage_low ? WColors.textLight : convColor(r.conversion_rate) }}>
                    {showConv(r.conversion_rate, r.coverage_low)}
                  </Text>
                </View>
              </View>
            </View>
          ))
        )}
        {s.unmatched_bills > 0 && (
          <Text style={{ fontSize: 10, color: WColors.textLight, textAlign: 'center', paddingVertical: 8 }} testID="sc-unmatched-count">
            {s.unmatched_bills} bill{s.unmatched_bills === 1 ? '' : 's'} under salesperson names not linked to any staff (see below)
          </Text>
        )}
      </View>

      {mappedNote ? (
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#ECFDF5', borderColor: '#A7F3D0', borderWidth: 1, borderRadius: 10, padding: 10, marginBottom: 12 }} testID="sc-mapped-note" data-testid="sc-mapped-note">
          <Ionicons name="checkmark-circle" size={16} color="#059669" />
          <Text style={{ flex: 1, fontSize: 11.5, color: '#065F46' }}>{mappedNote}</Text>
        </View>
      ) : null}
      <UnmatchedSalespersons
        rows={data?.unmatched_names || []}
        canMap={canMap}
        requesterId={employeeId}
        onMapped={(salesName, empName) => { setMappedNote(`“${salesName}” is now mapped to ${empName}. Bills re-counted.`); load(); }}
      />
    </View>
  );
};

export default StaffConversionView;
