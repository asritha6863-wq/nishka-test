import React from 'react';
import { View, Text, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { WColors } from './constants';
import { styles } from './styles';
import { BillsPendingBanner, convText, convColor } from './BillConversion';

interface BillLinkViewProps {
  data: any;
  loading: boolean;
}

const fmtAmt = (v: number) => (v >= 1000 ? `${(v / 1000).toFixed(v >= 100000 ? 0 : 1)}K` : `${Math.round(v || 0)}`);

const SplitCard: React.FC<{ n: number; label: string; hint: string; color: string; bg: string; icon: string; testID: string }> = ({ n, label, hint, color, bg, icon, testID }) => (
  <View style={{ flex: 1, backgroundColor: bg, borderRadius: 10, padding: 12, borderLeftWidth: 3, borderLeftColor: color }} testID={testID} data-testid={testID}>
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
      <Ionicons name={icon as any} size={14} color={color} />
      <Text style={{ fontSize: 22, fontWeight: '800', color }}>{n}</Text>
    </View>
    <Text style={{ fontSize: 11, fontWeight: '700', color: WColors.text, marginTop: 2 }}>{label}</Text>
    <Text style={{ fontSize: 9.5, color: WColors.textLight, marginTop: 2 }}>{hint}</Text>
  </View>
);

const Cell: React.FC<{ v: string | number; label: string; color?: string; flex?: number }> = ({ v, label, color, flex = 1 }) => (
  <View style={{ flex, alignItems: 'center' }}>
    <Text style={{ fontSize: 13, fontWeight: '700', color: color || WColors.text }}>{v}</Text>
    <Text style={{ fontSize: 8.5, color: WColors.textLight }}>{label}</Text>
  </View>
);

export const BillLinkView: React.FC<BillLinkViewProps> = ({ data, loading }) => {
  if (loading) return <View style={styles.loader}><ActivityIndicator size="large" color={WColors.primary} /></View>;
  if (!data) return <Text style={styles.noData}>No data available for this date</Text>;
  const s = data.summary;
  const pending = !!s.bills_pending;
  const conv = s.conversion_rate;
  const convCol = convColor(conv, pending);
  const unmatched: any[] = data.unmatched_names || [];

  return (
    <View data-testid="bill-link-view" testID="bill-link-view">
      <BillsPendingBanner show={pending} latestBillDate={s.latest_bill_date} testID="bl-bills-pending" />

      <View style={[styles.chartContainer, { borderLeftWidth: 3, borderLeftColor: convCol }]}>
        <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 10 }}>
          <Ionicons name="link" size={16} color={WColors.primary} />
          <Text style={[styles.chartTitle, { marginLeft: 6, marginBottom: 0 }]}>Walk-ins vs Bills</Text>
        </View>
        <View style={{ flexDirection: 'row', justifyContent: 'space-around', marginBottom: 8 }}>
          <View style={{ alignItems: 'center' }}>
            <Text style={{ fontSize: 28, fontWeight: '800', color: WColors.primary }} testID="bl-groups" data-testid="bl-groups">{s.walk_in_groups}</Text>
            <Text style={{ fontSize: 10, color: WColors.textLight }}>Walk-in groups</Text>
            <Text style={{ fontSize: 9, color: WColors.textLight }}>{s.walk_in_customers} people</Text>
          </View>
          <View style={{ alignItems: 'center', justifyContent: 'center' }}>
            <Ionicons name="arrow-forward" size={20} color={WColors.textLight} />
          </View>
          <View style={{ alignItems: 'center' }}>
            <Text style={{ fontSize: 28, fontWeight: '800', color: '#10B981' }} testID="bl-bills" data-testid="bl-bills">{pending ? '—' : s.total_bills}</Text>
            <Text style={{ fontSize: 10, color: WColors.textLight }}>Actual bills</Text>
            <Text style={{ fontSize: 9, color: WColors.textLight }}>from uploaded sales</Text>
          </View>
        </View>
        <View style={{ flexDirection: 'row', justifyContent: 'space-around', paddingTop: 8, borderTopWidth: 1, borderTopColor: '#F3F4F6' }}>
          <View style={{ alignItems: 'center' }}>
            <Text style={{ fontSize: 18, fontWeight: '700', color: convCol }} testID="bl-conversion" data-testid="bl-conversion">{convText(conv, pending)}</Text>
            <Text style={{ fontSize: 10, color: WColors.textLight }}>Conversion</Text>
            <Text style={{ fontSize: 8.5, color: WColors.accent, fontWeight: '700' }}>Bills ÷ Walk-ins</Text>
          </View>
          <View style={{ alignItems: 'center' }}>
            <Text style={{ fontSize: 18, fontWeight: '700', color: WColors.accent }}>{pending ? '—' : fmtAmt(s.total_bill_amount)}</Text>
            <Text style={{ fontSize: 10, color: WColors.textLight }}>Bill amount (AED)</Text>
          </View>
        </View>
        {s.walk_in_groups === 0 && s.total_bills > 0 && (
          <View style={{ marginTop: 10, padding: 8, backgroundColor: '#EEF2FF', borderRadius: 6 }}>
            <Text style={{ fontSize: 11, color: WColors.primary, textAlign: 'center' }}>No walk-in entries for this date. Bills exist from uploaded sales data.</Text>
          </View>
        )}
      </View>

      {!pending && (
        <View style={{ flexDirection: 'row', gap: 8, marginBottom: 12 }}>
          <SplitCard n={s.no_bill_walk_ins || 0} label="Walk-ins without a bill" hint="groups that left without buying" color="#EF4444" bg="#FEF2F2" icon="walk-outline" testID="bl-no-bill" />
          <SplitCard n={s.bills_without_walk_in || 0} label="Bills without a walk-in" hint="bills beyond the groups logged" color="#3B82F6" bg="#EFF6FF" icon="receipt-outline" testID="bl-no-walkin" />
        </View>
      )}

      {data.branches?.length > 0 && (
        <View style={styles.chartContainer} testID="bl-branches" data-testid="bl-branches">
          <Text style={styles.chartTitle}>By Store</Text>
          {data.branches.map((b: any) => (
            <View key={b.branch} style={{ paddingVertical: 10, borderBottomWidth: 0.5, borderBottomColor: '#F3F4F6' }} testID={`bl-branch-${b.branch}`} data-testid={`bl-branch-${b.branch}`}>
              <Text style={{ fontSize: 13, fontWeight: '700', color: WColors.primary, marginBottom: 4 }}>{b.branch}</Text>
              <View style={{ flexDirection: 'row' }}>
                <Cell v={b.walk_in_groups} label="Groups" color={WColors.primary} />
                <Cell v={pending ? '—' : b.bills} label="Bills" color="#10B981" />
                <Cell v={convText(b.conversion_rate, pending)} label="Conv%" color={convColor(b.conversion_rate, pending)} />
                <Cell v={pending ? '—' : b.no_bill_walk_ins} label="No bill" color="#EF4444" />
                <Cell v={pending ? '—' : b.bills_without_walk_in} label="No walk-in" color="#3B82F6" />
              </View>
            </View>
          ))}
        </View>
      )}

      {data.employees?.length > 0 && (
        <View style={styles.chartContainer} testID="bl-staff" data-testid="bl-staff">
          <Text style={styles.chartTitle}>By Staff — attended vs billed</Text>
          {data.employees.map((e: any) => {
            const noBill = Math.max(e.walk_in_groups - e.bills, 0);
            const noWalkIn = Math.max(e.bills - e.walk_in_groups, 0);
            return (
              <View key={e.employee_id || 'untagged'} style={{ paddingVertical: 10, borderBottomWidth: 0.5, borderBottomColor: '#F3F4F6' }} testID={`bl-staff-${e.employee_id || 'untagged'}`}>
                <Text style={{ fontSize: 13, fontWeight: '600', color: e.employee_id ? WColors.text : WColors.textLight, marginBottom: 4 }}>{e.employee_name}</Text>
                <View style={{ flexDirection: 'row' }}>
                  <Cell v={e.walk_in_groups} label="Groups" color={WColors.primary} />
                  <Cell v={e.walk_in_customers} label="People" color={WColors.info} />
                  <Cell v={pending ? '—' : e.bills} label="Bills" color="#10B981" />
                  <Cell v={convText(e.conversion_rate, pending)} label="Conv%" color={convColor(e.conversion_rate, pending)} />
                  <Cell v={pending ? '—' : noBill} label="No bill" color="#EF4444" />
                  <Cell v={pending ? '—' : noWalkIn} label="No walk-in" color="#3B82F6" />
                </View>
                {e.bill_amount > 0 && <Text style={{ fontSize: 10, color: WColors.accent, marginTop: 2 }}>Bill amount: AED {e.bill_amount.toLocaleString()}</Text>}
              </View>
            );
          })}
        </View>
      )}

      {unmatched.length > 0 && (
        <View style={[styles.chartContainer, { backgroundColor: '#FFF7ED' }]} testID="bl-unmatched" data-testid="bl-unmatched">
          <Text style={[styles.chartTitle, { color: '#9A3412' }]}>{s.unmatched_bills} bill{s.unmatched_bills === 1 ? '' : 's'} under names not linked to any staff</Text>
          <Text style={{ fontSize: 11, color: '#7C2D12', lineHeight: 16 }}>
            {unmatched.map((u) => `${u.sales_name} (${u.bills})`).join(' · ')}
          </Text>
          <Text style={{ fontSize: 10, color: '#9A3412', marginTop: 6 }}>Map them to employees on the Staff Conversion tab.</Text>
        </View>
      )}

      <View style={{ padding: 12, backgroundColor: '#F0FDF4', borderRadius: 8, marginTop: 4 }}>
        <Text style={{ fontSize: 11, color: '#166534', lineHeight: 16 }}>
          Conversion = actual sales invoices ÷ walk-in groups logged by the store. "Walk-ins without a bill" are groups that didn't buy; "Bills without a walk-in" are invoices beyond the groups logged (walk-ins missed at the door).
        </Text>
      </View>
    </View>
  );
};
