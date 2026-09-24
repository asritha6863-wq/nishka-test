import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { WColors } from './constants';

// pt.290 — shared bits for the real conversion (bills ÷ walk-in groups).

export const fmtDMY = (iso?: string | null) => {
  if (!iso) return '—';
  const p = iso.slice(0, 10).split('-');
  return p.length === 3 ? `${p[2]}/${p[1]}/${p[0]}` : iso;
};

export const convText = (rate: number | null | undefined, pending?: boolean) =>
  pending || rate == null ? '—' : `${rate}%`;

export const convColor = (rate: number | null | undefined, pending?: boolean) => {
  if (pending || rate == null) return WColors.textLight;
  if (rate >= 60) return '#10B981';
  if (rate >= 30) return '#F59E0B';
  return '#EF4444';
};

export const BillsPendingBanner: React.FC<{ show: boolean; latestBillDate?: string | null; label?: string; testID?: string }> = ({ show, latestBillDate, label, testID = 'bills-pending-banner' }) => {
  if (!show) return null;
  return (
    <View style={bc.banner} testID={testID} data-testid={testID}>
      <Ionicons name="cloud-upload-outline" size={16} color="#B45309" />
      <Text style={bc.bannerText}>
        <Text style={{ fontWeight: '800' }}>Bills pending upload</Text>
        {label ? ` (${label})` : ''} — last sales file: {fmtDMY(latestBillDate)}. Conversion shows “—” until the sales Excel is uploaded.
      </Text>
    </View>
  );
};

type RowsProps = { rows: any[]; labelKey: string; title: string; testID: string; labelFmt?: (v: string) => string };

// Compact "Walk-in groups → Bills · Conv%" table for a period breakdown.
export const BillRows: React.FC<RowsProps> = ({ rows, labelKey, title, testID, labelFmt }) => {
  const list = (rows || []).filter((r) => (r.groups || 0) > 0 || (r.bills || 0) > 0 || (r.bills_untracked || 0) > 0);
  if (!list.length) return null;
  return (
    <View style={bc.card} testID={testID} data-testid={testID}>
      <Text style={bc.title}>{title}</Text>
      <Text style={bc.caption}>Conversion = actual bills ÷ walk-in groups logged that period</Text>
      <View style={bc.head}>
        <Text style={[bc.hcell, { flex: 1.4, textAlign: 'left' }]}>PERIOD</Text>
        <Text style={bc.hcell}>WALK-INS</Text>
        <Text style={bc.hcell}>BILLS</Text>
        <Text style={bc.hcell}>CONV%</Text>
      </View>
      {list.map((r, i) => {
        const lab = String(r[labelKey] ?? '');
        return (
          <View key={`${lab}-${i}`} style={bc.row} testID={`${testID}-row-${lab}`} data-testid={`${testID}-row-${lab}`}>
            <Text style={[bc.cell, { flex: 1.4, textAlign: 'left', fontWeight: '700' }]}>{labelFmt ? labelFmt(lab) : lab}</Text>
            <Text style={[bc.cell, { color: WColors.primary }]}>{r.groups || 0}</Text>
            <View style={{ flex: 1, alignItems: 'center' }}>
              <Text style={[bc.cell, { color: '#10B981', flex: undefined }]}>{r.bills_pending ? '—' : (r.bills || 0)}</Text>
              {(r.bills_untracked || 0) > 0 && <Text style={bc.untracked}>+{r.bills_untracked} untracked</Text>}
            </View>
            <Text style={[bc.cell, { color: convColor(r.bill_conv_rate, r.bills_pending), fontWeight: '800' }]}>{convText(r.bill_conv_rate, r.bills_pending)}</Text>
          </View>
        );
      })}
    </View>
  );
};

const bc = StyleSheet.create({
  banner: {
    flexDirection: 'row', alignItems: 'center', gap: 8,
    backgroundColor: '#FFFBEB', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 9,
    marginBottom: 12, borderWidth: 1, borderColor: '#FCD34D',
  },
  bannerText: { flex: 1, fontSize: 12, color: '#78350F', lineHeight: 17 },
  card: { backgroundColor: WColors.white, borderRadius: 10, padding: 12, marginBottom: 12 },
  title: { fontSize: 13, fontWeight: '700', color: WColors.text },
  caption: { fontSize: 10, color: WColors.textLight, marginBottom: 8, marginTop: 2 },
  head: { flexDirection: 'row', paddingBottom: 6, borderBottomWidth: 1, borderBottomColor: '#F3F4F6' },
  hcell: { flex: 1, fontSize: 9.5, fontWeight: '800', color: WColors.textLight, textAlign: 'center', letterSpacing: 0.3 },
  row: { flexDirection: 'row', alignItems: 'center', paddingVertical: 8, borderBottomWidth: 0.5, borderBottomColor: '#F3F4F6' },
  cell: { flex: 1, fontSize: 13, fontWeight: '600', color: WColors.text, textAlign: 'center' },
  untracked: { fontSize: 9, color: '#3B82F6', fontWeight: '700' },
});
