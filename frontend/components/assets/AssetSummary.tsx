/** pt.308 — dashboard blocks: totals, per type (tap to filter), per person (sortable) */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { fmtAED, TYPE_ICONS, ASSET_TEAL } from './shared';

export interface Summary {
  total: number; retired: number; in_stock: number; assigned: number; pending_receipt: number; in_repair: number; total_cost: number; total_book_value: number;
  warranty_expiring: number; warranty_expired: number; renewals_due?: number;
  valuation?: Array<{ year: number; value: number; assets: number; projected: boolean }>; depreciation?: { method: string; rates: Record<string, number> };
  by_type: Array<{ type: string; label: string; count: number; in_stock: number; assigned: number; pending_receipt: number; in_repair: number; retired: number; cost: number; book_value: number }>;
  by_branch: Array<{ branch: string; count: number }>;
  by_person: Array<{ employee_id: string; name: string; department: string; count: number; cost: number; book_value: number; by_type: Record<string, number>; pending: number }>;
}

/** pt.309 — value of the whole register at each year-end (per Settings depreciation) and today */
export function ValuationCard({ s, onSettings }: { s: Summary; onSettings?: () => void }) {
  const rows = s.valuation || [];
  if (!rows.length || !s.total_cost) return null;
  const max = Math.max(...rows.map((r) => r.value), 1);
  return (
    <View style={styles.card} testID="asset-valuation">
      <View style={styles.cardHead}>
        <Text style={styles.cardTitle}>Asset value by year-end</Text>
        {onSettings && <TouchableOpacity onPress={onSettings} testID="asset-valuation-settings"><Text style={{ color: ASSET_TEAL, fontWeight: '700', fontSize: 12 }}>{s.depreciation?.method === 'reducing_balance' ? 'Reducing balance' : 'Straight-line'} · edit %</Text></TouchableOpacity>}
      </View>
      <View style={{ paddingHorizontal: 12, paddingBottom: 12, gap: 6 }}>
        <Text style={styles.valNow} testID="asset-valuation-now">Today: {fmtAED(s.total_book_value)} <Text style={styles.valSub}>of {fmtAED(s.total_cost)} purchased</Text></Text>
        {rows.map((r) => (
          <View key={r.year} style={styles.valRow} testID={`asset-valuation-${r.year}`}>
            <Text style={styles.valYear}>31/12/{r.year}{r.projected ? '*' : ''}</Text>
            <View style={styles.valBarBg}><View style={[styles.valBar, { width: `${Math.max(2, (r.value / max) * 100)}%` as any }]} /></View>
            <Text style={styles.valAmt}>{fmtAED(r.value)}</Text>
          </View>
        ))}
        <Text style={styles.valSub}>* projected at the current depreciation settings</Text>
      </View>
    </View>
  );
}

export function Totals({ s }: { s: Summary }) {
  const tiles = [
    { k: 'total', label: 'Assets in use / stock', v: String(s.total), sub: `${s.retired} retired` },
    { k: 'stock', label: 'Available in stock', v: String(s.in_stock), sub: `${s.pending_receipt} awaiting receipt` },
    { k: 'cost', label: 'Purchase value', v: fmtAED(s.total_cost), sub: `book value ${fmtAED(s.total_book_value)}` },
    { k: 'warranty', label: 'Warranty ending ≤ 60 days', v: String(s.warranty_expiring), sub: `${s.warranty_expired} already expired${s.renewals_due ? ` · ${s.renewals_due} renewal${s.renewals_due === 1 ? '' : 's'} due` : ''}` },
  ];
  return (
    <View style={styles.tiles} testID="asset-totals">
      {tiles.map((t) => (
        <View key={t.k} style={styles.tile} testID={`asset-total-${t.k}`}>
          <Text style={styles.tileV} numberOfLines={1}>{t.v}</Text>
          <Text style={styles.tileL}>{t.label}</Text>
          <Text style={styles.tileS}>{t.sub}</Text>
        </View>
      ))}
    </View>
  );
}

export function TypeGrid({ s, active, onPick }: { s: Summary; active: string | null; onPick: (t: string | null) => void }) {
  return (
    <View style={styles.grid} testID="asset-type-grid">
      {s.by_type.map((t) => (
        <TouchableOpacity key={t.type} style={[styles.typeCard, active === t.type && styles.typeCardOn]} onPress={() => onPick(active === t.type ? null : t.type)} testID={`asset-type-${t.type}`}>
          <Ionicons name={TYPE_ICONS[t.type] || 'cube-outline'} size={18} color={active === t.type ? '#fff' : ASSET_TEAL} />
          <Text style={[styles.typeCount, active === t.type && { color: '#fff' }]}>{t.count - t.retired}</Text>
          <Text style={[styles.typeLabel, active === t.type && { color: '#fff' }]} numberOfLines={1}>{t.label}</Text>
          <Text style={[styles.typeSub, active === t.type && { color: '#E6FFFA' }]} numberOfLines={1}>{t.in_stock} free · {t.assigned} in use</Text>
          <Text style={[styles.typeSub, active === t.type && { color: '#E6FFFA' }]} numberOfLines={1}>{fmtAED(t.book_value)}</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
}

type SortKey = 'count' | 'name' | 'cost';

export function PeopleList({ s }: { s: Summary }) {
  const router = useRouter();
  const [sort, setSort] = useState<SortKey>('count');
  const [all, setAll] = useState(false);
  const rows = [...s.by_person].sort((a, b) => sort === 'name' ? a.name.localeCompare(b.name) : sort === 'cost' ? b.cost - a.cost : b.count - a.count || a.name.localeCompare(b.name));
  const shown = all ? rows : rows.slice(0, 8);
  if (!rows.length) return null;
  return (
    <View style={styles.card} testID="asset-people">
      <View style={styles.cardHead}>
        <Text style={styles.cardTitle}>By employee ({rows.length})</Text>
        <View style={{ flexDirection: 'row', gap: 6 }}>
          {(['count', 'name', 'cost'] as SortKey[]).map((k) => (
            <TouchableOpacity key={k} style={[styles.sortChip, sort === k && styles.sortChipOn]} onPress={() => setSort(k)} testID={`asset-people-sort-${k}`}>
              <Text style={[styles.sortTxt, sort === k && { color: '#fff' }]}>{k === 'count' ? 'Most assets' : k === 'name' ? 'A–Z' : 'Value'}</Text>
            </TouchableOpacity>
          ))}
        </View>
      </View>
      {shown.map((p) => (
        <TouchableOpacity key={p.employee_id} style={styles.person} onPress={() => router.push(`/it-assets?holder=${p.employee_id}` as any)} testID={`asset-person-${p.employee_id}`}>
          <View style={{ flex: 1 }}>
            <Text style={styles.personName}>{p.name} <Text style={styles.personId}>· {p.employee_id}</Text></Text>
            <Text style={styles.personMeta} numberOfLines={1}>{Object.entries(p.by_type).map(([k, v]) => `${v} ${k}`).join(', ')}{p.pending ? ` · ${p.pending} awaiting receipt` : ''}</Text>
          </View>
          <Text style={styles.personCount}>{p.count}</Text>
          <Text style={styles.personCost}>{fmtAED(p.cost)}</Text>
        </TouchableOpacity>
      ))}
      {rows.length > 8 && (
        <TouchableOpacity onPress={() => setAll(!all)} style={{ paddingVertical: 8, alignItems: 'center' }} testID="asset-people-toggle">
          <Text style={{ color: ASSET_TEAL, fontWeight: '700', fontSize: 12.5 }}>{all ? 'Show less' : `Show all ${rows.length}`}</Text>
        </TouchableOpacity>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  tiles: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  tile: { flexBasis: '48%', flexGrow: 1, backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 12, borderWidth: 1, borderColor: Colors.border },
  tileV: { fontSize: 20, fontWeight: '800', color: Colors.textPrimary },
  tileL: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
  tileS: { fontSize: 10.5, color: Colors.textDisabled, marginTop: 2 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  typeCard: { flexBasis: '31%', flexGrow: 1, backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 10, borderWidth: 1, borderColor: Colors.border, gap: 2 },
  typeCardOn: { backgroundColor: ASSET_TEAL, borderColor: ASSET_TEAL },
  typeCount: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  typeLabel: { fontSize: 12, fontWeight: '700', color: Colors.textPrimary },
  typeSub: { fontSize: 10.5, color: Colors.textSecondary },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, overflow: 'hidden' },
  cardHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', padding: 12, gap: 8, flexWrap: 'wrap' },
  cardTitle: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  sortChip: { paddingHorizontal: 9, paddingVertical: 4, borderRadius: 999, borderWidth: 1, borderColor: Colors.border },
  sortChipOn: { backgroundColor: ASSET_TEAL, borderColor: ASSET_TEAL },
  sortTxt: { fontSize: 11, fontWeight: '700', color: Colors.textSecondary },
  person: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 9, paddingHorizontal: 12, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: Colors.border },
  personName: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  personId: { fontSize: 11, fontWeight: '500', color: Colors.textSecondary },
  personMeta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 1 },
  personCount: { fontSize: 16, fontWeight: '800', color: ASSET_TEAL, minWidth: 24, textAlign: 'right' },
  personCost: { fontSize: 11, color: Colors.textSecondary, minWidth: 70, textAlign: 'right' },
  valNow: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  valSub: { fontSize: 11, fontWeight: '500', color: Colors.textSecondary },
  valRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  valYear: { width: 86, fontSize: 12, color: Colors.textSecondary, fontWeight: '600' },
  valBarBg: { flex: 1, height: 8, borderRadius: 4, backgroundColor: ASSET_TEAL + '15', overflow: 'hidden' },
  valBar: { height: 8, borderRadius: 4, backgroundColor: ASSET_TEAL },
  valAmt: { width: 96, fontSize: 12, fontWeight: '700', color: Colors.textPrimary, textAlign: 'right' },
});
