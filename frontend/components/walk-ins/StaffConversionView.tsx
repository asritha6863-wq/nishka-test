import React from 'react';
import { View, Text, ActivityIndicator, ScrollView } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { WColors } from './constants';
import { styles } from './styles';

interface StaffConversionViewProps {
  data: any;
  loading: boolean;
}

const convColor = (rate: number | null) => {
  if (rate == null) return WColors.textLight;
  if (rate >= 60) return '#10B981';
  if (rate >= 30) return '#F59E0B';
  return '#EF4444';
};

export const StaffConversionView: React.FC<StaffConversionViewProps> = ({ data, loading }) => {
  if (loading && !data) return <View style={styles.loader}><ActivityIndicator size="large" color={WColors.primary} /></View>;
  if (!data) return <Text style={styles.noData}>No conversion data available</Text>;

  const s = data.summary || {};
  const staff: any[] = data.staff || [];
  const overall = s.overall_conversion;

  return (
    <View testID="staff-conversion-view">
      {/* Summary card */}
      <View style={[styles.chartContainer, { borderLeftWidth: 3, borderLeftColor: convColor(overall) }]}>
        <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 10 }}>
          <Ionicons name="people" size={16} color={WColors.primary} />
          <Text style={[styles.chartTitle, { marginLeft: 6, marginBottom: 0 }]}>Attended → Billed</Text>
        </View>
        <View style={{ flexDirection: 'row', justifyContent: 'space-around', marginBottom: 8 }}>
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
            <Text style={{ fontSize: 26, fontWeight: '800', color: convColor(overall) }} testID="sc-overall-conversion">{overall == null ? '—' : `${overall}%`}</Text>
            <Text style={{ fontSize: 10, color: WColors.textLight }}>Conversion</Text>
          </View>
        </View>
        {s.unmatched_bills > 0 && (
          <Text style={{ fontSize: 10, color: WColors.textLight, textAlign: 'center', marginTop: 4 }}>
            {s.unmatched_bills} bill{s.unmatched_bills === 1 ? '' : 's'} couldn't be matched to a staff member
          </Text>
        )}
      </View>

      {/* Per-staff table */}
      <View style={[styles.chartContainer, { paddingHorizontal: 0 }]}>
        <View style={{ flexDirection: 'row', paddingHorizontal: 12, paddingBottom: 8, borderBottomWidth: 1, borderBottomColor: '#F3F4F6' }}>
          <Text style={{ flex: 2.2, fontSize: 10, fontWeight: '800', color: WColors.textLight }}>STAFF</Text>
          <Text style={{ flex: 1, fontSize: 10, fontWeight: '800', color: WColors.textLight, textAlign: 'center' }}>ATTENDED</Text>
          <Text style={{ flex: 1, fontSize: 10, fontWeight: '800', color: WColors.textLight, textAlign: 'center' }}>BILLED</Text>
          <Text style={{ flex: 1, fontSize: 10, fontWeight: '800', color: WColors.textLight, textAlign: 'center' }}>CONV%</Text>
        </View>
        {staff.length === 0 ? (
          <Text style={[styles.noData, { paddingVertical: 20 }]}>
            No staff have been tagged on walk-ins yet. On the Entry tab, pick the attending staff before logging a group.
          </Text>
        ) : (
          staff.map((r, i) => (
            <View key={r.employee_id || i} style={{ flexDirection: 'row', alignItems: 'center', paddingHorizontal: 12, paddingVertical: 10, borderBottomWidth: i < staff.length - 1 ? 1 : 0, borderBottomColor: '#F9FAFB' }} testID={`sc-row-${r.employee_id}`}>
              <View style={{ flex: 2.2 }}>
                <Text style={{ fontSize: 12.5, fontWeight: '700', color: WColors.text }} numberOfLines={1}>{r.employee_name}</Text>
                <Text style={{ fontSize: 10, color: WColors.textLight }}>{r.attended_customers} customers · {r.employee_id}</Text>
              </View>
              <Text style={{ flex: 1, fontSize: 14, fontWeight: '700', color: WColors.primary, textAlign: 'center' }}>{r.attended_groups}</Text>
              <Text style={{ flex: 1, fontSize: 14, fontWeight: '700', color: '#10B981', textAlign: 'center' }}>{r.bills}</Text>
              <View style={{ flex: 1, alignItems: 'center' }}>
                <View style={{ backgroundColor: `${convColor(r.conversion_rate)}22`, borderRadius: 8, paddingHorizontal: 6, paddingVertical: 2 }}>
                  <Text style={{ fontSize: 12.5, fontWeight: '800', color: convColor(r.conversion_rate) }}>
                    {r.conversion_rate == null ? '—' : `${r.conversion_rate}%`}
                  </Text>
                </View>
              </View>
            </View>
          ))
        )}
      </View>
    </View>
  );
};

export default StaffConversionView;
