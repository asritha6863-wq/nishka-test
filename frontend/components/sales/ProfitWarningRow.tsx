import React, { useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { Aed } from '../Aed';

export type FlagRow = {
  row_fingerprint: string; branch: string; date_ddmm: string; invoice_no: string; barcode: string; sales_person: string; product: string;
  article_label?: string; is_gold: boolean; net_amount: number; gp_used: number; gp_pct: number; counted_now: number; excluded_profit: number;
  status: 'capped' | 'accepted' | 'reclaimed'; gp_trusted_by_name?: string; gp_trusted_at?: string; can_accept: boolean;
  nudge?: { at: string; by: string; at_ddmm: string } | null;
};

const money = (v: number) => Number(v || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const STATUS: Record<string, [string, string, string]> = {
  capped: ['#B91C1C', '#FEE2E2', 'Capped — not counted'], accepted: ['#065F46', '#D1FAE5', 'Accepted — full profit'], reclaimed: ['#1D4ED8', '#DBEAFE', 'Reclaimed barcode'],
};

/* pt.359 — one capped bill with its one-tap actions. */
export function ProfitWarningRow({ r, busy, highlight, onAccept, onUndo, onNudge }: {
  r: FlagRow; busy: boolean; highlight?: boolean;
  onAccept: (r: FlagRow) => void; onUndo: (r: FlagRow) => void; onNudge: (r: FlagRow) => void;
}) {
  const [open, setOpen] = useState(!!highlight);
  const [c, bg, label] = STATUS[r.status] || ['#374151', '#F3F4F6', r.status];
  const fp = r.row_fingerprint;
  return (
    <View style={[s.card, highlight && s.cardHi]} testID={`pw-row-${fp}`}>
      <TouchableOpacity onPress={() => setOpen(o => !o)} activeOpacity={0.8} style={s.head}>
        <View style={{ flex: 1 }}>
          <Text style={s.inv} numberOfLines={1}>{r.invoice_no} <Text style={s.meta}>· {r.date_ddmm} · {r.branch}</Text></Text>
          <Text style={s.meta} numberOfLines={1}>{r.sales_person}{r.product ? ` · ${r.product}` : ''}</Text>
        </View>
        <View style={{ alignItems: 'flex-end', gap: 2 }}>
          <Aed amount={r.excluded_profit} size={12} bold color={r.status === 'capped' ? '#B91C1C' : '#065F46'} format={money} testID={`pw-excluded-${fp}`} />
          <Text style={[s.pill, { color: c, backgroundColor: bg }]} testID={`pw-status-${fp}`}>{label}</Text>
        </View>
      </TouchableOpacity>
      {open && (
        <View style={s.body}>
          <Text style={s.meta}>Sale <Text style={s.b}>{money(r.net_amount)}</Text> · GP in file <Text style={s.b}>{money(r.gp_used)} ({Number(r.gp_pct || 0).toFixed(1)}%)</Text> · counted now <Text style={s.b}>{money(r.counted_now)}</Text>{r.is_gold ? ' · gold (making + stone margin)' : ' · Profit column'}{r.barcode ? ` · ${r.barcode}` : ''}</Text>
          {r.status === 'accepted' && !!r.gp_trusted_by_name && <Text style={s.meta}>Accepted by {r.gp_trusted_by_name}</Text>}
          {!!r.nudge && <Text style={s.nudged} testID={`pw-nudged-${fp}`}>Finance asked by {r.nudge.by} on {r.nudge.at_ddmm}</Text>}
          <View style={s.actions}>
            {r.status === 'capped' && r.can_accept && (
              <TouchableOpacity onPress={() => onAccept(r)} disabled={busy} style={[s.btn, s.btnOk, busy && { opacity: 0.5 }]} testID={`pw-accept-${fp}`}>
                {busy ? <ActivityIndicator size="small" color="#FFF" /> : <Ionicons name="checkmark-circle" size={14} color="#FFF" />}
                <Text style={s.btnText}>Count full profit</Text>
              </TouchableOpacity>
            )}
            {r.status === 'capped' && !r.can_accept && (
              <TouchableOpacity onPress={() => onNudge(r)} disabled={busy || !!r.nudge} style={[s.btn, s.btnAsk, (busy || !!r.nudge) && { opacity: 0.5 }]} testID={`pw-nudge-${fp}`}>
                <Ionicons name="send-outline" size={13} color="#1E3A8A" />
                <Text style={[s.btnText, { color: '#1E3A8A' }]}>{r.nudge ? 'Finance asked' : 'Ask Finance to count'}</Text>
              </TouchableOpacity>
            )}
            {r.status === 'accepted' && r.can_accept && (
              <TouchableOpacity onPress={() => onUndo(r)} disabled={busy} style={[s.btn, s.btnUndo]} testID={`pw-undo-${fp}`}>
                <Ionicons name="arrow-undo-outline" size={13} color="#B91C1C" />
                <Text style={[s.btnText, { color: '#B91C1C' }]}>Undo</Text>
              </TouchableOpacity>
            )}
            {r.status === 'capped' && <Text style={s.hint}>Leave it capped if the price in the file is wrong — fix it in JewelStep and re-upload.</Text>}
          </View>
        </View>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: '#FFF', borderRadius: 12, borderWidth: 1, borderColor: '#E5E7EB', marginHorizontal: 12, marginTop: 8, overflow: 'hidden' },
  cardHi: { borderColor: '#F59E0B', borderWidth: 2 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 12 },
  inv: { fontSize: 13, fontWeight: '800', color: '#111827' },
  meta: { fontSize: 11, color: '#6B7280', marginTop: 2 },
  b: { fontWeight: '700', color: '#1F2937' },
  pill: { fontSize: 9, fontWeight: '800', borderRadius: 999, paddingHorizontal: 7, paddingVertical: 2, overflow: 'hidden' },
  body: { paddingHorizontal: 12, paddingBottom: 12, gap: 6, borderTopWidth: 1, borderTopColor: '#F3F4F6', paddingTop: 8 },
  nudged: { fontSize: 11, color: '#1E3A8A', fontWeight: '600' },
  actions: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8, marginTop: 2 },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 5, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 7 },
  btnOk: { backgroundColor: '#059669' },
  btnAsk: { backgroundColor: '#EFF6FF', borderWidth: 1, borderColor: '#BFDBFE' },
  btnUndo: { backgroundColor: '#FFF', borderWidth: 1, borderColor: '#FCA5A5' },
  btnText: { color: '#FFF', fontSize: 11, fontWeight: '800' },
  hint: { flexBasis: '100%', fontSize: 10, color: '#9CA3AF' },
});

export default ProfitWarningRow;
