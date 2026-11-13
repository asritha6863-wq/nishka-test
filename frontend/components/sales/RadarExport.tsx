// pt.515 — Stock Velocity Radar: sort chips (units sold / trend) + PDF / Excel download of the whole
// Supplier › Product › Category › Sub-category › Collection › Make tree (one supplier from the drill).
import React from 'react';
import { View, Text, TouchableOpacity } from 'react-native';

export const RADAR_SORTS: Array<[string, string]> = [['pcs', 'Units sold'], ['trend', 'Trend (fast → slow)']];

export function RadarSortChips({ sort, setSort, testPrefix }: any) {
  return (
    <View style={{ flexDirection: 'row', gap: 6, alignItems: 'center' }}>
      <Text style={{ fontSize: 10, fontWeight: '700', color: '#64748B' }}>SORT</Text>
      {RADAR_SORTS.map(([k, label]) => {
        const on = sort === k;
        return (
          <TouchableOpacity key={k} onPress={() => setSort(k)} testID={`${testPrefix}-sort-${k}`}
            style={{ paddingHorizontal: 10, paddingVertical: 5, borderRadius: 14, borderWidth: 1, borderColor: on ? '#7E1B27' : '#E5E7EB', backgroundColor: on ? '#7E1B27' : '#FFFFFF' }}>
            <Text style={{ fontSize: 11, fontWeight: '700', color: on ? '#FFFFFF' : '#475569' }}>{label}</Text>
          </TouchableOpacity>
        );
      })}
    </View>
  );
}

export function RadarExportBar({ sort, setSort, onDownload, testPrefix, note }: any) {
  return (
    <View style={{ marginTop: 10, gap: 6 }} testID={`${testPrefix}-export-bar`}>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 6 }}>
        <RadarSortChips sort={sort} setSort={setSort} testPrefix={testPrefix} />
        {onDownload && (
          <View style={{ flexDirection: 'row', gap: 6 }}>
            {([['xlsx', 'Excel'], ['pdf', 'PDF']] as const).map(([f, label]) => (
              <TouchableOpacity key={f} onPress={() => onDownload(f)} testID={`${testPrefix}-download-${f}`}
                style={{ paddingHorizontal: 10, paddingVertical: 5, borderRadius: 14, backgroundColor: '#F4E5A1', borderWidth: 1, borderColor: '#C9A227' }}>
                <Text style={{ fontSize: 11, fontWeight: '700', color: '#7E1B27' }}>⬇ {label}</Text>
              </TouchableOpacity>
            ))}
          </View>
        )}
      </View>
      {!!note && <Text style={{ fontSize: 10, color: '#94A3B8' }}>{note}</Text>}
    </View>
  );
}

const MOVE_COLOR: Record<string, string> = { Fast: '#15803D', New: '#1565C0', Steady: '#475569', Slowing: '#B45309', Stopped: '#B91C1C' };

export function TrendPill({ g, testID }: any) {
  const move = g?.movement || '—';
  const txt = move === 'New' ? 'New' : g?.trend_pct == null ? '—' : `${g.trend_pct >= 0 ? '▲ +' : '▼ '}${g.trend_pct.toFixed(0)}%`;
  return (
    <Text testID={testID} style={{ fontSize: 10, fontWeight: '700', color: MOVE_COLOR[move] || '#94A3B8', marginTop: 2 }}>
      {txt}{move !== 'New' && move !== '—' ? ` · ${move}` : ''}
    </Text>
  );
}

export const DRILL_LEVELS = ['Supplier', 'Product', 'Category', 'Sub-category', 'Collection', 'Make'];

export function DrillLevelPath({ depth }: any) {
  return (
    <Text style={{ fontSize: 10, color: '#94A3B8', marginTop: 6, marginLeft: 30 }} testID="velocity-drill-level-path">
      {DRILL_LEVELS.map((l, i) => (
        <Text key={l} style={{ fontWeight: i === depth ? '800' : '500', color: i === depth ? '#7E1B27' : '#94A3B8' }}>{i ? ' › ' : ''}{l}</Text>
      ))}
    </Text>
  );
}
