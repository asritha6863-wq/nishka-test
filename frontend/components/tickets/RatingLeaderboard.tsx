// pt.594 — monthly store-rating leaderboard for IT: the full table for admins / directors / helpdesk leads, own rank for each IT person.
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';

type Row = { employee_id: string; name: string; rank: number; avg: number; rated: number; five: number; low: number };
type Board = { month: string; full: boolean; of: number; rows: Row[]; mine?: Row | null; low_max: number };

const shift = (m: string, by: number) => { const [y, mo] = m.split('-').map(Number); const d = new Date(Date.UTC(y, mo - 1 + by, 1)); return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}`; };
const label = (m: string) => { const [y, mo] = m.split('-').map(Number); return new Date(Date.UTC(y, mo - 1, 1)).toLocaleDateString('en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' }); };

export function RatingLeaderboard() {
  const me = useAuthStore((s) => s.user?.employee_id);
  const [month, setMonth] = useState('');
  const [d, setD] = useState<Board | null>(null);
  const [err, setErr] = useState('');
  const load = useCallback(async (m: string) => {
    setErr('');
    try { const r = await api.get('/tickets/escalation/rating-leaderboard', { params: m ? { month: m } : {} }); setD(r.data); setMonth(r.data.month); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the leaderboard'); }
  }, []);
  useEffect(() => { load(''); }, [load]);
  if (err) return <Text style={s.err} testID="rating-lb-error">{err}</Text>;
  if (!d) return <ActivityIndicator style={{ marginVertical: 16 }} color={Colors.primary} />;
  return (
    <View style={s.card} testID="rating-leaderboard">
      <View style={s.head}>
        <Ionicons name="trophy-outline" size={18} color={Colors.primary} />
        <Text style={s.title}>Store rating leaderboard</Text>
        <TouchableOpacity onPress={() => load(shift(month, -1))} testID="rating-lb-prev" style={s.nav}><Ionicons name="chevron-back" size={16} color={Colors.textPrimary} /></TouchableOpacity>
        <Text style={s.month} testID="rating-lb-month">{label(month)}</Text>
        <TouchableOpacity onPress={() => load(shift(month, 1))} testID="rating-lb-next" style={s.nav}><Ionicons name="chevron-forward" size={16} color={Colors.textPrimary} /></TouchableOpacity>
      </View>
      {!d.full ? (
        d.mine ? (
          <View style={s.mine} testID="rating-lb-mine">
            <Text style={s.rank}>#{d.mine.rank}</Text>
            <Text style={s.mineTxt}>of {d.of} IT staff · ★ {d.mine.avg} from {d.mine.rated} rating{d.mine.rated === 1 ? '' : 's'}{d.mine.low ? ` · ${d.mine.low} low` : ''}</Text>
          </View>
        ) : <Text style={s.empty} testID="rating-lb-empty">No store ratings for you this month yet.</Text>
      ) : d.rows.length === 0 ? <Text style={s.empty} testID="rating-lb-empty">No store ratings this month yet.</Text> : (
        d.rows.map((r) => (
          <View key={r.employee_id} style={[s.row, r.employee_id === me && s.rowMe]} testID={`rating-lb-row-${r.employee_id}`}>
            <Text style={[s.pos, r.rank <= 3 && { color: Colors.primary }]}>#{r.rank}</Text>
            <Text style={s.name} numberOfLines={1}>{r.name}</Text>
            <Text style={s.avg}>★ {r.avg}</Text>
            <Text style={s.meta}>{r.rated} · {r.five}×5★{r.low ? ` · ${r.low} low` : ''}</Text>
          </View>
        ))
      )}
      <Text style={s.foot}>Average store rating on tickets confirmed this month · low = {d.low_max}★ or less</Text>
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 14, marginTop: 14, marginHorizontal: 16, marginBottom: 16, borderWidth: 1, borderColor: '#F3E8EC' },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 10 },
  title: { flex: 1, fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  nav: { padding: 4 },
  month: { fontSize: 12.5, fontWeight: '700', color: Colors.textSecondary },
  mine: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#FDF2F5', borderRadius: 10, padding: 12 },
  rank: { fontSize: 26, fontWeight: '900', color: Colors.primary },
  mineTxt: { flex: 1, fontSize: 13, color: Colors.textPrimary },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: '#F3F4F6' },
  rowMe: { backgroundColor: '#FDF2F5' },
  pos: { width: 34, fontWeight: '900', color: Colors.textSecondary },
  name: { flex: 1, fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  avg: { fontSize: 13, fontWeight: '800', color: '#B45309' },
  meta: { fontSize: 11, color: Colors.textSecondary, minWidth: 86, textAlign: 'right' },
  empty: { fontSize: 13, color: Colors.textSecondary, paddingVertical: 6 },
  foot: { fontSize: 11, color: Colors.textDisabled, marginTop: 8 },
  err: { fontSize: 12.5, color: '#B91C1C', marginTop: 12 },
});
