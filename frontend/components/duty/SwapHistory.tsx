/** pt.635 — My Duty → Swap history: every past duty swap of this person and who decided it (approved / not approved by the store
 *  manager or Store Director, declined by the colleague, withdrawn by the requester). Open swaps stay in the list above. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { Swap } from './SwapList';

type Past = Swap & {
  decision?: { step: string; by?: string; by_name?: string; at?: string; reason?: string } | null;
  labels?: Record<string, Record<string, string>>; labels_before?: Record<string, Record<string, string>>; role?: string;
};

const two = (n: number) => String(n).padStart(2, '0');
const dd = (iso: string) => { const d = new Date(iso + 'T00:00:00'); return `${['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][d.getDay()]} ${two(d.getDate())}/${two(d.getMonth() + 1)}`; };
const on = (iso?: string) => { if (!iso) return ''; const d = new Date(iso); return isNaN(d.getTime()) ? '' : ` · ${two(d.getDate())}/${two(d.getMonth() + 1)}/${d.getFullYear()}`; };
const HOW: Record<string, [string, string]> = { approved: ['#047857', 'Approved by'], rejected: ['#B91C1C', 'Not approved by'], declined: ['#B45309', 'Declined by'], cancelled: ['#64748B', 'Withdrawn by'] };

export function SwapHistory({ employeeId, refresh }: { employeeId: string; refresh?: number }) {
  const [rows, setRows] = useState<Past[] | null>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    let live = true;
    api.get('/duty-roster/swaps', { params: { employee_id: employeeId, status: 'history', limit: 50 } })
      .then((r) => { if (live) setRows(r.data.swaps || []); })
      .catch(() => { if (live) setRows(null); });
    return () => { live = false; };
  }, [employeeId, refresh]);
  if (rows === null) return null;
  return (
    <View style={s.card} testID="swap-history">
      <TouchableOpacity style={s.head} onPress={() => setOpen(!open)} activeOpacity={0.7} testID="swap-history-toggle">
        <Ionicons name="time-outline" size={16} color="#334155" />
        <Text style={s.title}>Swap history</Text>
        <Text style={s.count} testID="swap-history-count">{rows.length}</Text>
        <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={18} color="#64748B" />
      </TouchableOpacity>
      {open && !rows.length && <Text style={s.empty} testID="swap-history-empty">No past swaps yet. A swap shows here once it is approved, not approved, declined or withdrawn.</Text>}
      {open && rows.map((sw) => {
        const me = sw.role === 'requester'; const same = sw.my_date === sw.their_date; const done = sw.status === 'approved';
        const key = same ? 'my_date' : (me ? 'their_date' : 'my_date');
        const took = sw.labels?.[key]?.[employeeId]; const was = sw.labels_before?.[key]?.[employeeId];
        const how = HOW[sw.status] || ['#64748B', sw.status];
        const d = sw.decision;
        return (
          <View key={sw.swap_id} style={s.row} testID={`swap-history-row-${sw.swap_id}`}>
            <Text style={s.who}>{me ? `You ↔ ${sw.colleague_name}` : `${sw.requester_name} ↔ you`} · {dd(sw.my_date)}{!same ? ` / ${dd(sw.their_date)}` : ''}</Text>
            <Text style={s.sub}>{done ? 'You took ' : 'Asked: you take '}<Text style={s.bold}>{took || '—'}</Text>{was && was !== took ? ` (was ${was})` : ''}{sw.reason ? ` · ${sw.reason}` : ''}</Text>
            <Text style={[s.how, { color: how[0] }]} testID={`swap-history-decision-${sw.swap_id}`}>
              {how[1]} {d?.by && d.by === employeeId ? 'you' : (d?.by_name || '—')}{on(d?.at)}{d?.reason ? ` — ${d.reason}` : ''}
            </Text>
          </View>
        );
      })}
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: '#E2E8F0', paddingHorizontal: 12, marginBottom: 14 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 12 },
  title: { flex: 1, fontSize: 13, fontWeight: '800', color: '#334155' },
  count: { fontSize: 11.5, fontWeight: '800', color: '#475569', backgroundColor: '#F1F5F9', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 2, overflow: 'hidden' },
  empty: { fontSize: 12.5, color: '#94A3B8', paddingBottom: 12, lineHeight: 18 },
  row: { paddingVertical: 9, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  who: { fontSize: 13.5, fontWeight: '700', color: '#1E293B' },
  sub: { fontSize: 12, color: '#475569', marginTop: 2, lineHeight: 17 },
  bold: { fontWeight: '700' },
  how: { fontSize: 11.5, fontWeight: '700', marginTop: 3 },
});
