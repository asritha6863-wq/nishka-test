import React, { useMemo } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity } from 'react-native';

// pt.271 — Branch × Category overstock heatmap (weight GAP %), same buckets as
// the PDF page-1 heatmap. Tap a cell → parent drills into that branch/category.
export const gapBucket = (g: number | null): { bg: string; fg: string; label: string } => {
  if (g === null || g === undefined || Number.isNaN(g)) return { bg: '#F1F5F9', fg: '#94A3B8', label: 'no proposal' };
  if (g <= -25) return { bg: '#991B1B', fg: '#FFFFFF', label: 'heavily overstocked' };
  if (g < -5) return { bg: '#FCA5A5', fg: '#7F1D1D', label: 'overstocked' };
  if (g <= 5) return { bg: '#BBF7D0', fg: '#14532D', label: 'balanced' };
  if (g <= 25) return { bg: '#FDE68A', fg: '#78350F', label: 'short' };
  return { bg: '#FDBA74', fg: '#7C2D12', label: 'very short' };
};
const gapOf = (prop: number, avg: number) => (prop > 0 ? ((prop - avg) / prop) * 100 : null);
const txt = (g: number | null) => (g === null ? '—' : `${g >= 0 ? '+' : '-'}${Math.abs(Math.round(g))}%`);
const abbr = (c: string) => c.replace('JEWELLERY', 'JEW.').replace('PRECIOUS STONE', 'PREC. STONE').replace('GOLD COINS & BARS', 'COINS & BARS');

interface Props {
  branches: any[];
  onCell: (branch: string, category: string) => void;
}

export function GapHeatmap({ branches, onCell }: Props) {
  const m = useMemo(() => {
    const catSales: Record<string, number> = {};
    const cells: Record<string, number | null> = {};
    const catTot: Record<string, [number, number]> = {};
    const brTot: Record<string, [number, number]> = {};
    let all: [number, number] = [0, 0];
    (branches || []).forEach((b) => {
      brTot[b.branch] = brTot[b.branch] || [0, 0];
      (b.categories || []).forEach((c: any) => {
        const prop = Number(c.proposal_stock_wt || 0), avg = Number(c.avg_stock_wt || 0);
        cells[`${b.branch}|${c.category}`] = gapOf(prop, avg);
        catSales[c.category] = (catSales[c.category] || 0) + Number(c.sales_wt || 0);
        catTot[c.category] = catTot[c.category] || [0, 0];
        catTot[c.category][0] += prop; catTot[c.category][1] += avg;
        brTot[b.branch][0] += prop; brTot[b.branch][1] += avg;
        all = [all[0] + prop, all[1] + avg];
      });
    });
    const cats = Object.keys(catSales).sort((a, b) => catSales[b] - catSales[a]);
    return { cats, cells, catTot, brTot, all };
  }, [branches]);

  if (!branches?.length || !m.cats.length) return <Text style={styles.empty}>No data for a heatmap in this range.</Text>;
  const W = 78, F = 96;

  const Cell = ({ g, onPress, testID, bold }: { g: number | null; onPress?: () => void; testID: string; bold?: boolean }) => {
    const bk = gapBucket(g);
    const inner = <Text style={[styles.cellTxt, { color: bk.fg }, bold && { fontWeight: '900' }]}>{txt(g)}</Text>;
    return onPress
      ? <TouchableOpacity style={[styles.cell, { width: W, backgroundColor: bk.bg }]} onPress={onPress} testID={testID} accessibilityLabel={`${bk.label} ${txt(g)}`}>{inner}</TouchableOpacity>
      : <View style={[styles.cell, { width: W, backgroundColor: bk.bg }]} testID={testID}>{inner}</View>;
  };

  return (
    <View style={styles.wrap} testID="st-heatmap">
      <Text style={styles.title}>Overstock heatmap · Branch × Category</Text>
      <Text style={styles.sub}>GAP % = (Proposal − Avg Stock) ÷ Proposal, weight basis. Red = holding more than proposed. Tap a cell to open that branch's category.</Text>
      <ScrollView horizontal showsHorizontalScrollIndicator>
        <View>
          <View style={styles.row}>
            <View style={[styles.first, { width: F }]}><Text style={styles.headTxt}>BRANCH</Text></View>
            {m.cats.map((c) => <View key={c} style={[styles.head, { width: W }]}><Text style={styles.headTxt} numberOfLines={2}>{abbr(c)}</Text></View>)}
            <View style={[styles.head, { width: W }]}><Text style={styles.headTxt}>ALL</Text></View>
          </View>
          {branches.map((b) => (
            <View key={b.branch} style={styles.row} testID={`st-heatmap-row-${b.branch}`}>
              <View style={[styles.first, { width: F }]}><Text style={styles.branchTxt} numberOfLines={1}>{b.branch}</Text></View>
              {m.cats.map((c) => {
                const key = `${b.branch}|${c}`;
                const has = key in m.cells;
                return <Cell key={c} g={has ? m.cells[key] : null} onPress={has ? () => onCell(b.branch, c) : undefined} testID={`st-heatmap-cell-${b.branch}-${c}`} />;
              })}
              <Cell g={gapOf(m.brTot[b.branch][0], m.brTot[b.branch][1])} testID={`st-heatmap-all-${b.branch}`} bold />
            </View>
          ))}
          <View style={[styles.row, styles.totalRow]} testID="st-heatmap-total">
            <View style={[styles.first, { width: F }]}><Text style={[styles.branchTxt, { fontWeight: '900' }]}>TOTAL</Text></View>
            {m.cats.map((c) => <Cell key={c} g={gapOf(m.catTot[c][0], m.catTot[c][1])} testID={`st-heatmap-total-${c}`} bold />)}
            <Cell g={gapOf(m.all[0], m.all[1])} testID="st-heatmap-grand" bold />
          </View>
        </View>
      </ScrollView>
      <View style={styles.legend} testID="st-heatmap-legend">
        {[[-30, '≤ −25% heavily over'], [-10, '−25…−5% over'], [0, '−5…+5% balanced'], [10, '+5…+25% short'], [30, '> +25% very short'], [null, 'no proposal']].map(([g, l], i) => {
          const bk = gapBucket(g as number | null);
          return <View key={i} style={[styles.lg, { backgroundColor: bk.bg }]}><Text style={[styles.lgTxt, { color: bk.fg }]}>{l as string}</Text></View>;
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: '#E2E8F0', padding: 12, marginBottom: 12 },
  title: { fontSize: 13, fontWeight: '800', color: '#0F172A' },
  sub: { fontSize: 10, color: '#64748B', marginTop: 2, marginBottom: 10 },
  row: { flexDirection: 'row' },
  first: { paddingVertical: 10, paddingHorizontal: 6, justifyContent: 'center', backgroundColor: '#F8FAFC', borderRightWidth: 1, borderRightColor: '#E2E8F0' },
  head: { paddingVertical: 8, paddingHorizontal: 4, alignItems: 'center', justifyContent: 'center', backgroundColor: '#1A1A2E', marginLeft: 2 },
  headTxt: { fontSize: 8, fontWeight: '800', color: '#fff', letterSpacing: 0.3, textAlign: 'center' },
  branchTxt: { fontSize: 10, fontWeight: '700', color: '#0F172A' },
  cell: { height: 40, alignItems: 'center', justifyContent: 'center', marginLeft: 2, marginTop: 2, borderRadius: 4 },
  cellTxt: { fontSize: 11, fontWeight: '700' },
  totalRow: { borderTopWidth: 2, borderTopColor: '#1A1A2E', marginTop: 2 },
  legend: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 10 },
  lg: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999 },
  lgTxt: { fontSize: 9, fontWeight: '700' },
  empty: { fontSize: 12, color: '#64748B', padding: 12 },
});
