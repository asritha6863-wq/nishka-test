import React from 'react';
import { View, Text, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { WColors } from './constants';
import { styles } from './styles';

interface BillLinkViewProps {
  data: any;
  loading: boolean;
}

export const BillLinkView: React.FC<BillLinkViewProps> = ({ data, loading }) => {
  if (loading) return <View style={styles.loader}><ActivityIndicator size="large" color={WColors.primary} /></View>;
  if (!data) return <Text style={styles.noData}>No data available for this date</Text>;
  const s = data.summary;
  const matchColor = s.match_rate >= 80 ? '#10B981' : s.match_rate >= 50 ? '#F59E0B' : '#EF4444';
  const gapColor = s.gap > 0 ? '#EF4444' : s.gap < 0 ? '#3B82F6' : '#10B981';

  return (
    <View data-testid="bill-link-view">
      <View style={[styles.chartContainer, { borderLeftWidth: 3, borderLeftColor: matchColor }]}>
        <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 10 }}>
          <Ionicons name="link" size={16} color={WColors.primary} />
          <Text style={[styles.chartTitle, { marginLeft: 6, marginBottom: 0 }]}>Walk-In vs Bills</Text>
        </View>
        <View style={{ flexDirection: 'row', justifyContent: 'space-around', marginBottom: 8 }}>
          <View style={{ alignItems: 'center' }}>
            <Text style={{ fontSize: 28, fontWeight: '800', color: WColors.primary }}>{s.walk_in_groups}</Text>
            <Text style={{ fontSize: 10, color: WColors.textLight }}>Purchase Groups</Text>
          </View>
          <View style={{ alignItems: 'center', justifyContent: 'center' }}>
            <Ionicons name="arrow-forward" size={20} color={WColors.textLight} />
          </View>
          <View style={{ alignItems: 'center' }}>
            <Text style={{ fontSize: 28, fontWeight: '800', color: '#10B981' }}>{s.total_bills}</Text>
            <Text style={{ fontSize: 10, color: WColors.textLight }}>Actual Bills</Text>
          </View>
        </View>
        <View style={{ flexDirection: 'row', justifyContent: 'space-around', paddingTop: 8, borderTopWidth: 1, borderTopColor: '#F3F4F6' }}>
          <View style={{ alignItems: 'center' }}>
            <Text style={{ fontSize: 18, fontWeight: '700', color: matchColor }}>{s.match_rate}%</Text>
            <Text style={{ fontSize: 10, color: WColors.textLight }}>Match Rate</Text>
          </View>
          <View style={{ alignItems: 'center' }}>
            <Text style={{ fontSize: 18, fontWeight: '700', color: gapColor }}>{s.gap > 0 ? `+${s.gap}` : s.gap}</Text>
            <Text style={{ fontSize: 10, color: WColors.textLight }}>{s.gap > 0 ? 'Unmatched' : s.gap < 0 ? 'Extra Bills' : 'Perfect'}</Text>
          </View>
          <View style={{ alignItems: 'center' }}>
            <Text style={{ fontSize: 18, fontWeight: '700', color: WColors.accent }}>
              {s.total_bill_amount > 1000 ? `${(s.total_bill_amount / 1000).toFixed(0)}K` : s.total_bill_amount}
            </Text>
            <Text style={{ fontSize: 10, color: WColors.textLight }}>Bill Amount</Text>
          </View>
        </View>
        {s.walk_in_groups === 0 && s.total_bills > 0 && (
          <View style={{ marginTop: 10, padding: 8, backgroundColor: '#EEF2FF', borderRadius: 6 }}>
            <Text style={{ fontSize: 11, color: WColors.primary, textAlign: 'center' }}>No walk-in entries for this date. Bills exist from uploaded sales data.</Text>
          </View>
        )}
      </View>

      {data.branches?.length > 0 && (
        <View style={styles.chartContainer}>
          <Text style={styles.chartTitle}>Branch Breakdown</Text>
          {data.branches.map((b: any) => {
            const bMatchColor = b.match_rate >= 80 ? '#10B981' : b.match_rate >= 50 ? '#F59E0B' : '#EF4444';
            return (
              <View key={b.branch} style={{ flexDirection: 'row', alignItems: 'center', paddingVertical: 10, borderBottomWidth: 0.5, borderBottomColor: '#F3F4F6' }}>
                <View style={{ flex: 1.5 }}><Text style={{ fontSize: 13, fontWeight: '700', color: WColors.primary }}>{b.branch}</Text></View>
                <View style={{ flex: 1, alignItems: 'center' }}><Text style={{ fontSize: 14, fontWeight: '600', color: WColors.text }}>{b.walk_in_groups}</Text><Text style={{ fontSize: 9, color: WColors.textLight }}>Groups</Text></View>
                <View style={{ flex: 1, alignItems: 'center' }}><Text style={{ fontSize: 14, fontWeight: '600', color: '#10B981' }}>{b.bills}</Text><Text style={{ fontSize: 9, color: WColors.textLight }}>Bills</Text></View>
                <View style={{ flex: 1, alignItems: 'center' }}><Text style={{ fontSize: 14, fontWeight: '700', color: bMatchColor }}>{b.match_rate}%</Text><Text style={{ fontSize: 9, color: WColors.textLight }}>Match</Text></View>
              </View>
            );
          })}
        </View>
      )}

      {data.employees?.length > 0 && (
        <View style={styles.chartContainer}>
          <Text style={styles.chartTitle}>Employee Walk-In vs Bills</Text>
          {data.employees.map((e: any) => {
            const eGapColor = e.gap > 0 ? '#EF4444' : e.gap < 0 ? '#3B82F6' : '#10B981';
            return (
              <View key={e.employee_id} style={{ paddingVertical: 10, borderBottomWidth: 0.5, borderBottomColor: '#F3F4F6' }}>
                <Text style={{ fontSize: 13, fontWeight: '600', color: WColors.text, marginBottom: 4 }}>{e.employee_name}</Text>
                <View style={{ flexDirection: 'row' }}>
                  <View style={{ flex: 1, alignItems: 'center' }}><Text style={{ fontSize: 14, fontWeight: '700', color: WColors.primary }}>{e.walk_in_groups}</Text><Text style={{ fontSize: 9, color: WColors.textLight }}>Groups</Text></View>
                  <View style={{ flex: 1, alignItems: 'center' }}><Text style={{ fontSize: 14, fontWeight: '700', color: WColors.info }}>{e.walk_in_customers}</Text><Text style={{ fontSize: 9, color: WColors.textLight }}>People</Text></View>
                  <View style={{ flex: 1, alignItems: 'center' }}><Text style={{ fontSize: 14, fontWeight: '700', color: '#10B981' }}>{e.bills}</Text><Text style={{ fontSize: 9, color: WColors.textLight }}>Bills</Text></View>
                  <View style={{ flex: 1, alignItems: 'center' }}>
                    <Text style={{ fontSize: 14, fontWeight: '700', color: eGapColor }}>{e.gap > 0 ? `+${e.gap}` : e.gap}</Text>
                    <Text style={{ fontSize: 9, color: WColors.textLight }}>{e.gap > 0 ? 'Gap' : e.gap < 0 ? 'Extra' : 'Match'}</Text>
                  </View>
                </View>
                {e.bill_amount > 0 && <Text style={{ fontSize: 10, color: WColors.accent, marginTop: 2 }}>Bill amount: AED {e.bill_amount.toLocaleString()}</Text>}
              </View>
            );
          })}
        </View>
      )}

      <View style={{ padding: 12, backgroundColor: '#F0FDF4', borderRadius: 8, marginTop: 4 }}>
        <Text style={{ fontSize: 11, color: '#166534', lineHeight: 16 }}>
          Bill Linking matches walk-in purchase groups logged by employees against actual sales invoices from uploaded Excel data. A positive gap means more walk-ins were logged than bills generated.
        </Text>
      </View>
    </View>
  );
};
