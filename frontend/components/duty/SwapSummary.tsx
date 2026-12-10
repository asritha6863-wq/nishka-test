/** pt.636 — Duty Roster → Swap summary: how many duty swaps each person had in a month, with the frequent swappers on top.
 *  Store managers / Store Directors see their store(s); HR and the owner every store. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';

type Person = { employee_id: string; name: string; branch: string; swaps: number; asked: number; not_approved: number; withdrawn: number; waiting: number; last_day: string; frequent: boolean };
type Summary = { month: string; frequent_from: number; totals: { requests: number; approved: number; people: number; frequent: number }; people: Person[] };

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const thisMonth = () => { const d = new Date(Date.now() + 4 * 3600 * 1000); return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}`; };
const shift = (m: string, by: number) => { const [y, mo] = m.split('-').map(Number); const d = new Date(Date.UTC(y, mo - 1 + by, 1)); return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}`; };
const label = (m: string) => `${MONTHS[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;
const dmy = (iso: string) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}` : '');

export function SwapSummary({ employeeId, branch, month: start }: { employeeId: string; branch?: string; month?: string }) {
  const [month, setMonth] = useState(start || thisMonth());
  const [data, setData] = useState<Summary | null>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    let live = true;
    api.get('/duty-roster/swap-summary', { params: { employee_id: employeeId, month, ...(branch ? { branch } : {}) } })
      .then((r) => { if (live) setData(r.data); })
      .catch(() => { if (live) setData(null); });
    return () => { live = false; };
  }, [employeeId, branch, month]);
  if (!data) return null;
  const t = data.totals;
  return (
    <View style={s.card} testID="swap-summary">
      <TouchableOpacity style={s.head} onPress={() => setOpen(!open)} activeOpacity={0.7} testID="swap-summary-toggle">
        <Ionicons name="swap-horizontal" size={16} color="#334155" />
        <Text style={s.title}>Swap summary · {label(month)}</Text>
        {t.frequent > 0 && <Text style={s.freqCount} testID="swap-summary-frequent-count">{t.frequent} frequent</Text>}
        <Text style={s.count} testID="swap-summary-count">{t.approved}</Text>
        <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={18} color="#64748B" />
      </TouchableOpacity>
      {open && (
        <View>
          <View style={s.nav}>
            <TouchableOpacity onPress={() => setMonth(shift(month, -1))} style={s.navBtn} testID="swap-summary-prev"><Ionicons name="chevron-back" size={16} color="#475569" /></TouchableOpacity>
            <Text style={s.navTxt} testID="swap-summary-month">{label(month)}</Text>
            <TouchableOpacity onPress={() => setMonth(shift(month, 1))} style={s.navBtn} testID="swap-summary-next"><Ionicons name="chevron-forward" size={16} color="#475569" /></TouchableOpacity>
          </View>
          <Text style={s.note} testID="swap-summary-totals">
            {t.approved} approved swap{t.approved === 1 ? '' : 's'} of {t.requests} asked · {t.people} {t.people === 1 ? 'person' : 'people'} · “Frequent” = {data.frequent_from} or more swaps in the month
          </Text>
          {!data.people.length && <Text style={s.empty} testID="swap-summary-empty">No duty swap was asked for in {label(month)}.</Text>}
          {data.people.map((p) => (
            <View key={p.employee_id} style={s.row} testID={`swap-summary-row-${p.employee_id}`}>
              <View style={{ flex: 1 }}>
                <Text style={s.who}>{p.name}{!branch ? <Text style={s.store}>  {p.branch}</Text> : null}</Text>
                <Text style={s.sub}>
                  asked {p.asked}{p.not_approved ? ` · ${p.not_approved} not approved` : ''}{p.withdrawn ? ` · ${p.withdrawn} withdrawn` : ''}{p.waiting ? ` · ${p.waiting} waiting` : ''}{p.last_day ? ` · last swap ${dmy(p.last_day)}` : ''}
                </Text>
              </View>
              {p.frequent && <Text style={s.badge} testID={`swap-summary-frequent-${p.employee_id}`}>Frequent</Text>}
              <Text style={[s.num, p.frequent && { color: '#B91C1C' }]} testID={`swap-summary-swaps-${p.employee_id}`}>{p.swaps}</Text>
            </View>
          ))}
        </View>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: '#E2E8F0', paddingHorizontal: 12, marginTop: 16, marginBottom: 14 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 12 },
  title: { flex: 1, fontSize: 13, fontWeight: '800', color: '#334155' },
  count: { fontSize: 11.5, fontWeight: '800', color: '#475569', backgroundColor: '#F1F5F9', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 2, overflow: 'hidden' },
  freqCount: { fontSize: 11, fontWeight: '800', color: '#B91C1C', backgroundColor: '#FEE2E2', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 2, overflow: 'hidden' },
  nav: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 14, paddingBottom: 6 },
  navBtn: { width: 30, height: 30, borderRadius: 15, backgroundColor: '#F1F5F9', alignItems: 'center', justifyContent: 'center' },
  navTxt: { fontSize: 13, fontWeight: '800', color: '#1E293B', minWidth: 84, textAlign: 'center' },
  note: { fontSize: 11.5, color: '#64748B', lineHeight: 17, paddingBottom: 8 },
  empty: { fontSize: 12.5, color: '#94A3B8', paddingBottom: 12 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 9, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  who: { fontSize: 13.5, fontWeight: '700', color: '#1E293B' },
  store: { fontSize: 11, fontWeight: '600', color: '#94A3B8' },
  sub: { fontSize: 11.5, color: '#64748B', marginTop: 2 },
  badge: { fontSize: 10.5, fontWeight: '800', color: '#B91C1C', backgroundColor: '#FEE2E2', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 3, overflow: 'hidden' },
  num: { fontSize: 17, fontWeight: '800', color: '#1E293B', minWidth: 26, textAlign: 'right' },
});
