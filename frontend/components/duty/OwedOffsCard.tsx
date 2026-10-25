import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';

// pt.423 — My Duty: my replacement offs — how many are still owed, when they were given, what HR closed (with the reason)
type Item = { owed_date: string; status: 'open' | 'given' | 'closed'; given_date?: string; same_week?: boolean; weeks_since?: number; overdue?: boolean; closed?: { name?: string; reason?: string; at?: string } };
type Owed = { weekly_off?: string | null; open: number; given: number; closed: number; overdue: number; items: Item[] };
const DOWS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const dd = (iso: string) => { const d = new Date(iso + 'T00:00:00'); return `${DOWS[d.getDay()]} ${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`; };

export function OwedOffsCard({ employeeId }: { employeeId: string }) {
  const [data, setData] = useState<Owed | null>(null);
  const [showClosed, setShowClosed] = useState(false);
  useEffect(() => {
    if (!employeeId) return;
    api.get('/duty-roster/my-owed', { params: { employee_id: employeeId } }).then((r) => setData(r.data)).catch(() => setData(null));
  }, [employeeId]);
  if (!data || !data.weekly_off || !data.items.length) return null;
  const visible = data.items.filter((i) => i.status !== 'closed' || showClosed);
  return (
    <View style={styles.card} testID="duty-owed">
      <View style={styles.head}>
        <Text style={styles.title}>My replacement offs</Text>
        <View style={[styles.pill, { backgroundColor: data.open ? '#FEF2F2' : '#F0FDF4' }]}><Text style={[styles.pillText, { color: data.open ? '#B91C1C' : '#047857' }]} testID="duty-owed-open">{data.open ? `${data.open} still owed` : 'nothing owed'}</Text></View>
      </View>
      <Text style={styles.sub} testID="duty-owed-summary">{data.given} given{data.closed ? ` · ${data.closed} closed by HR` : ''}{data.overdue ? ` · ${data.overdue} overdue (your manager is reminded every Monday)` : ''}</Text>
      {visible.map((i) => (
        <View key={i.owed_date} style={styles.row} testID={`duty-owed-item-${i.owed_date}`}>
          <Ionicons name={i.status === 'open' ? 'alert-circle' : i.status === 'given' ? 'checkmark-circle' : 'remove-circle'} size={15} color={i.status === 'open' ? '#B91C1C' : i.status === 'given' ? '#047857' : '#94A3B8'} />
          <Text style={[styles.rowText, i.status === 'closed' && { color: '#94A3B8' }]}>
            Worked my weekly off {dd(i.owed_date)} → {i.status === 'open' ? <Text style={{ color: '#B91C1C', fontWeight: '800' }}>replacement off still owed{i.weeks_since ? ` (${i.weeks_since} week${i.weeks_since === 1 ? '' : 's'})` : ''}</Text>
              : i.status === 'given' ? <Text style={{ color: '#047857', fontWeight: '700' }}>off given {dd(i.given_date || '')}{i.same_week ? ' (same week)' : ''}</Text>
              : <Text>closed by {i.closed?.name || 'HR'}{i.closed?.reason ? ` — ${i.closed.reason}` : ''}</Text>}
          </Text>
        </View>
      ))}
      {data.closed > 0 && <TouchableOpacity onPress={() => setShowClosed((v) => !v)} testID="duty-owed-toggle-closed"><Text style={styles.link}>{showClosed ? 'Hide closed' : `Show ${data.closed} closed by HR`}</Text></TouchableOpacity>}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: '#E2E8F0', padding: 14, marginBottom: 12 },
  head: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  title: { fontSize: 14, fontWeight: '800', color: '#1E293B' },
  pill: { borderRadius: 999, paddingHorizontal: 10, paddingVertical: 3 },
  pillText: { fontSize: 11.5, fontWeight: '800' },
  sub: { fontSize: 11.5, color: '#64748B', marginTop: 4 },
  row: { flexDirection: 'row', alignItems: 'flex-start', gap: 6, marginTop: 8 },
  rowText: { flex: 1, fontSize: 12, color: '#334155', lineHeight: 17 },
  link: { fontSize: 11.5, color: '#2563EB', fontWeight: '700', marginTop: 8 },
});
