/**
 * pt.392 — Seller scheme leaderboard on the mobile Scheme Customers screen.
 * Sellers see their own store's ranking (and their rank); management sees their stores.
 */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';

const fmt = (n: number) => Math.round(n || 0).toLocaleString();
const pctColor = (v: number | null) => (v == null ? '#9CA3AF' : v >= 80 ? '#047857' : v >= 60 ? '#B45309' : '#B91C1C');

export function SellerLeaderboard({ branch, onPickSeller }: { branch?: string; onPickSeller?: (id: string, name: string) => void }) {
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState(false);
  const [open, setOpen] = useState(true);
  const [showAll, setShowAll] = useState(false);

  useEffect(() => {
    let alive = true;
    setData(null); setErr(false);
    api.get('/scheme-customers/sellers', { params: { branch: branch || undefined } })
      .then(r => { if (alive) setData(r.data); })
      .catch(() => { if (alive) setErr(true); });
    return () => { alive = false; };
  }, [branch]);

  if (err) return null;
  const rows: any[] = data?.rows || [];
  const me = data?.me;
  const myRow = rows.find(r => r.is_me);
  const visible = showAll ? rows : rows.slice(0, 5);
  const showMine = myRow && !visible.some(r => r.is_me);

  return (
    <View style={s.card} testID="sc-leaderboard">
      <TouchableOpacity onPress={() => setOpen(!open)} style={s.head} testID="sc-leaderboard-toggle">
        <Ionicons name="podium" size={15} color="#9D174D" />
        <Text style={s.title}>Seller leaderboard{data?.stores?.length ? ` · ${data.stores.join(' / ')}` : ''}</Text>
        {!!myRow && <View style={s.myPill} testID="sc-my-rank"><Text style={s.myPillText}>You #{myRow.rank} of {rows.length}</Text></View>}
        <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={15} color="#6B7280" />
      </TouchableOpacity>
      {open && (
        !data ? <ActivityIndicator color="#9D174D" style={{ marginVertical: 10 }} /> : (
          <View>
            <Text style={s.hint}>On-time = running schemes paid up to date ÷ (up to date + overdue / stopped). Fewer than {data.min_rated} rated schemes ranks last.</Text>
            {[...visible, ...(showMine ? [myRow] : [])].map((r: any) => (
              <TouchableOpacity key={r.seller_id || r.seller} disabled={!onPickSeller} activeOpacity={onPickSeller ? 0.6 : 1} onPress={() => onPickSeller && onPickSeller(r.seller_id, r.seller)} style={[s.row, r.is_me && s.rowMe]} testID={`sc-lb-row-${r.seller_id || r.seller}`}>
                <Text style={[s.rank, r.rank <= 3 && { color: '#B45309' }]}>{r.rank <= 3 ? ['🥇', '🥈', '🥉'][r.rank - 1] : `#${r.rank}`}</Text>
                <View style={{ flex: 1 }}>
                  <Text style={s.name} numberOfLines={1}>{r.seller}{r.is_me ? ' (you)' : ''}</Text>
                  <Text style={s.meta}>{r.running} running · {r.on_time} up to date · {r.overdue} overdue{r.amount_due ? ` · AED ${fmt(r.amount_due)} due` : ''}{r.small_sample ? ` · ${r.rated} rated` : ''}</Text>
                </View>
                <Text style={[s.pct, { color: pctColor(r.on_time_pct) }]}>{r.on_time_pct == null ? '—' : `${Math.round(r.on_time_pct)}%`}</Text>
              </TouchableOpacity>
            ))}
            {rows.length > 5 && (
              <TouchableOpacity onPress={() => setShowAll(!showAll)} style={s.more} testID="sc-leaderboard-more">
                <Text style={s.moreText}>{showAll ? 'Show top 5' : `Show all ${rows.length} sellers`}</Text>
              </TouchableOpacity>
            )}
            {!!me && !myRow && data?.mode !== 'management' && data?.mode !== 'store_head' && <Text style={s.hint}>You have no scheme customers in this report yet.</Text>}
          </View>
        )
      )}
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: '#FFF', borderRadius: 10, padding: 10, marginBottom: 8, borderWidth: 1, borderColor: '#FBCFE8' },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  title: { flex: 1, fontSize: 12.5, fontWeight: '800', color: '#831843' },
  myPill: { backgroundColor: '#9D174D', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 2 },
  myPillText: { color: '#FFF', fontSize: 10, fontWeight: '800' },
  hint: { fontSize: 10, color: '#9CA3AF', marginTop: 4, marginBottom: 4 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 6, borderTopWidth: 1, borderTopColor: '#F3F4F6' },
  rowMe: { backgroundColor: '#FDF2F8', marginHorizontal: -6, paddingHorizontal: 6, borderRadius: 8 },
  rank: { width: 30, fontSize: 12, fontWeight: '800', color: '#6B7280', textAlign: 'center' },
  name: { fontSize: 12, fontWeight: '700', color: '#111827' },
  meta: { fontSize: 10, color: '#6B7280', marginTop: 1 },
  pct: { fontSize: 13, fontWeight: '800', minWidth: 42, textAlign: 'right' },
  more: { alignSelf: 'center', marginTop: 6, paddingHorizontal: 12, paddingVertical: 5, borderRadius: 999, backgroundColor: '#F3F4F6' },
  moreText: { fontSize: 11, fontWeight: '700', color: '#374151' },
});
