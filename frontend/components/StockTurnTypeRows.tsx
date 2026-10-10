/** pt.348 — Stock Turn (app) drill-down: product-type rows under a category, karat rows under a type,
 *  each with its turn pill and a "Target 1.10× · −85% trailing" note. Read-only mirror of the portal. */
import React, { useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

const HEALTH: Record<string, { bg: string; fg: string }> = {
  green: { bg: '#DCFCE7', fg: '#15803D' },
  amber: { bg: '#FEF9C3', fg: '#A16207' },
  red: { bg: '#FEE2E2', fg: '#B91C1C' },
};

export function TargetNote({ row, annF, annSfx, testID, small }: { row: any; annF: number; annSfx: string; testID: string; small?: boolean }) {
  if (row.target === null || row.target === undefined) return null;
  const noTurn = row.turn === null || row.turn === undefined;
  const gap = row.gap_pct === null || row.gap_pct === undefined ? null : Number(row.gap_pct);
  const trailing = !noTurn && gap !== null && gap < 0;
  const color = noTurn ? '#94A3B8' : trailing ? '#B91C1C' : '#15803D';
  const tgt = Number(row.target * annF).toFixed(2) + annSfx;
  const gapTxt = noTurn ? ' · no turn yet' : gap === null ? '' : ` · ${gap > 0 ? '+' : gap < 0 ? '−' : ''}${Math.abs(gap)}%${trailing ? ' trailing' : ' ✓'}`;
  return (
    <Text style={[s.note, small && { fontSize: 9 }, { color }]} numberOfLines={1} testID={testID}>
      ◎ Target {tgt}{gapTxt}
    </Text>
  );
}

function TurnPill({ row, annF, annSfx, testID, small }: { row: any; annF: number; annSfx: string; testID: string; small?: boolean }) {
  if (row.turn === null || row.turn === undefined) return <Text style={[s.dash, small && { fontSize: 11 }]} testID={testID}>—</Text>;
  const hc = HEALTH[row.health] || { bg: '#F1F5F9', fg: '#4338CA' };
  return (
    <Text style={[s.pill, small && s.pillSmall, { backgroundColor: hc.bg, color: hc.fg }]} testID={testID}>
      {Number(row.turn * annF).toFixed(2)}{annSfx}
    </Text>
  );
}

export function StvTypeRows({ branch, cat, annF, annSfx, fmt }: { branch: string; cat: any; annF: number; annSfx: string; fmt: (n: number) => string }) {
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const types = cat.types || [];
  if (!types.length) return <Text style={s.emptyTxt}>No product-type split for this line.</Text>;
  return (
    <View testID={`st-value-types-${branch}-${cat.code}`}>
      {types.map((t: any) => {
        const empty = !t.has_stock && !t.has_sales;
        const karats = t.karats || [];
        const isOpen = !!open[t.type];
        return (
          <View key={t.type}>
            <TouchableOpacity
              style={[s.row, empty && { opacity: 0.6 }]}
              onPress={() => karats.length && setOpen((o) => ({ ...o, [t.type]: !o[t.type] }))}
              activeOpacity={0.7}
              testID={`st-value-type-row-${branch}-${cat.code}-${t.type}`}
            >
              <View style={{ flex: 2, flexDirection: 'row', alignItems: 'flex-start' }}>
                <Ionicons name={karats.length ? (isOpen ? 'chevron-down' : 'chevron-forward') : 'remove-outline'} size={12} color="#A78BFA" style={{ marginTop: 2, marginRight: 4 }} />
                <View style={{ flex: 1 }}>
                  <Text style={[s.label, empty && { color: '#94A3B8' }]} numberOfLines={1}>
                    {t.label}{!t.has_stock ? <Text style={s.noStock}>  no stock</Text> : null}
                  </Text>
                  <TargetNote row={t} annF={annF} annSfx={annSfx} testID={`st-value-type-target-${branch}-${cat.code}-${t.type}`} />
                </View>
              </View>
              <Text style={[s.num, { flex: 1.3 }]} numberOfLines={1}>{t.has_sales ? fmt(t.sale_metric) : '—'}</Text>
              <Text style={[s.num, { flex: 1.3 }]} numberOfLines={1}>{t.has_stock ? fmt(t.avg_stock) : '—'}</Text>
              <View style={{ flex: 1.2, alignItems: 'flex-end' }}>
                <TurnPill row={t} annF={annF} annSfx={annSfx} testID={`st-value-type-turn-${branch}-${cat.code}-${t.type}`} small />
              </View>
            </TouchableOpacity>
            {isOpen && karats.map((k: any) => {
              const kEmpty = !k.has_stock && !k.has_sales;
              return (
                <View key={k.karat} style={[s.row, s.karatRow, kEmpty && { opacity: 0.6 }]} testID={`st-value-karat-row-${branch}-${cat.code}-${t.type}-${k.karat}`}>
                  <View style={{ flex: 2 }}>
                    <Text style={[s.karatLabel, kEmpty && { color: '#94A3B8' }]} numberOfLines={1}>
                      ◆ {k.karat}{!k.has_stock ? <Text style={s.noStock}>  no stock</Text> : null}
                    </Text>
                    <TargetNote row={k} annF={annF} annSfx={annSfx} testID={`st-value-karat-target-${branch}-${cat.code}-${t.type}-${k.karat}`} small />
                  </View>
                  <Text style={[s.num, s.numSmall, { flex: 1.3 }]} numberOfLines={1}>{k.has_sales ? fmt(k.sale_metric) : '—'}</Text>
                  <Text style={[s.num, s.numSmall, { flex: 1.3 }]} numberOfLines={1}>{k.has_stock ? fmt(k.avg_stock) : '—'}</Text>
                  <View style={{ flex: 1.2, alignItems: 'flex-end' }}>
                    <TurnPill row={k} annF={annF} annSfx={annSfx} testID={`st-value-karat-turn-${branch}-${cat.code}-${t.type}-${k.karat}`} small />
                  </View>
                </View>
              );
            })}
          </View>
        );
      })}
    </View>
  );
}

const s = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', paddingVertical: 6, paddingLeft: 18, paddingRight: 12, borderTopWidth: 1, borderTopColor: '#F1F5F9', backgroundColor: '#FBFAFF' },
  karatRow: { paddingLeft: 40, backgroundColor: '#FCFCFF' },
  label: { fontSize: 12, fontWeight: '600', color: '#475569' },
  karatLabel: { fontSize: 11, fontWeight: '700', color: '#64748B' },
  noStock: { fontSize: 9, fontWeight: '700', color: '#B45309' },
  note: { fontSize: 10, fontWeight: '800', marginTop: 1 },
  num: { fontSize: 12, color: '#475569', textAlign: 'right' },
  numSmall: { fontSize: 11, color: '#64748B' },
  dash: { fontSize: 12, color: '#9CA3AF', fontWeight: '700' },
  pill: { fontSize: 12, fontWeight: '800', paddingHorizontal: 8, paddingVertical: 2, borderRadius: 999, overflow: 'hidden' },
  pillSmall: { fontSize: 11, paddingHorizontal: 7 },
  emptyTxt: { fontSize: 11, color: '#94A3B8', paddingVertical: 6, paddingLeft: 18 },
});
