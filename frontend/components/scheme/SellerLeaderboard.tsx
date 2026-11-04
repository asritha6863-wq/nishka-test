/**
 * pt.392 — Seller scheme leaderboard on the mobile Scheme Customers screen.
 * Sellers see their own store's ranking (and their rank); management sees their stores.
 * pt.456 — two views: "On-time" (collections discipline) and "Month leader" (who opened the most new schemes in a
 * chosen month — Oct, Nov …), plus an honest name for the blank POS salesperson instead of a bare dash.
 */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, ScrollView } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';

const fmt = (n: number) => Math.round(n || 0).toLocaleString();
const pctColor = (v: number | null) => (v == null ? '#9CA3AF' : v >= 80 ? '#047857' : v >= 60 ? '#B45309' : '#B91C1C');
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const monthLabel = (ym: string) => `${MONTHS[parseInt(ym.slice(5, 7), 10) - 1] || ym.slice(5, 7)} ${ym.slice(0, 4)}`;

export function SellerLeaderboard({ branch, onPickSeller }: { branch?: string; onPickSeller?: (id: string, name: string) => void }) {
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState(false);
  const [open, setOpen] = useState(true);
  const [showAll, setShowAll] = useState(false);
  const [month, setMonth] = useState<string | null>(null); // null = on-time view

  useEffect(() => {
    let alive = true;
    setData(null); setErr(false);
    api.get('/scheme-customers/sellers', { params: { branch: branch || undefined, month: month || undefined } })
      .then(r => { if (alive) setData(r.data); })
      .catch(() => { if (alive) setErr(true); });
    return () => { alive = false; };
  }, [branch, month]);

  if (err) return null;
  const rows: any[] = data?.rows || [];
  const me = data?.me;
  const myRow = rows.find(r => r.is_me);
  const visible = showAll ? rows : rows.slice(0, 5);
  const showMine = myRow && !visible.some(r => r.is_me);
  const months: any[] = data?.months || [];
  const monthly = !!month;
  const leader = data?.leader;
  const unknown = data?.unknown_seller;

  return (
    <View style={s.card} testID="sc-leaderboard">
      <TouchableOpacity onPress={() => setOpen(!open)} style={s.head} testID="sc-leaderboard-toggle">
        <Ionicons name="podium" size={15} color="#9D174D" />
        <Text style={s.title}>Seller leaderboard{data?.stores?.length ? ` · ${data.stores.join(' / ')}` : ''}</Text>
        {!!myRow && <View style={s.myPill} testID="sc-my-rank"><Text style={s.myPillText}>You #{myRow.rank} of {rows.length}</Text></View>}
        <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={15} color="#6B7280" />
      </TouchableOpacity>
      {open && (
        <View>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={s.chips} contentContainerStyle={{ gap: 6 }}>
            <TouchableOpacity onPress={() => setMonth(null)} style={[s.chip, !monthly && s.chipOn]} testID="sc-lb-mode-ontime">
              <Text style={[s.chipText, !monthly && s.chipTextOn]}>On-time</Text>
            </TouchableOpacity>
            {months.map((m: any) => (
              <TouchableOpacity key={m.month} onPress={() => setMonth(m.month)} style={[s.chip, month === m.month && s.chipOn]} testID={`sc-lb-month-${m.month}`}>
                <Text style={[s.chipText, month === m.month && s.chipTextOn]}>{monthLabel(m.month)} · {m.joined}</Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
          {!data ? <ActivityIndicator color="#9D174D" style={{ marginVertical: 10 }} /> : (
            <View>
              {monthly ? (
                <View>
                  <Text style={s.hint}>Month leader = who opened the most new scheme customers in {monthLabel(month!)} (then by scheme value). Collections discipline is the On-time view.</Text>
                  {leader ? (
                    <View style={s.leaderBox} testID="sc-lb-leader">
                      <Text style={s.leaderLabel}>🥇 {monthLabel(month!)} leader</Text>
                      <Text style={s.leaderName}>{leader.seller}</Text>
                      <Text style={s.leaderMeta}>{leader.joined} new scheme{leader.joined === 1 ? '' : 's'} · AED {fmt(leader.scheme_value)} scheme value · {data.totals?.joined || 0} joined in total across {rows.length} sellers</Text>
                    </View>
                  ) : <Text style={s.hint}>No new scheme customers joined in {monthLabel(month!)} in this report.</Text>}
                </View>
              ) : (
                <Text style={s.hint}>On-time = running schemes paid up to date ÷ (up to date + overdue / stopped). Fewer than {data.min_rated} rated schemes ranks last.</Text>
              )}
              {[...visible, ...(showMine ? [myRow] : [])].map((r: any) => (
                <TouchableOpacity key={`${r.seller_id}|${r.seller}`} disabled={!onPickSeller} activeOpacity={onPickSeller ? 0.6 : 1} onPress={() => onPickSeller && onPickSeller(r.unknown ? 'direct' : r.seller_id, r.seller)} style={[s.row, r.is_me && s.rowMe, r.unknown && s.rowUnknown]} testID={`sc-lb-row-${r.seller_id || (r.unknown ? 'unknown' : r.seller)}`}>
                  <Text style={[s.rank, r.rank <= 3 && !r.unknown && { color: '#B45309' }]}>{r.unknown ? '?' : r.rank <= 3 ? ['🥇', '🥈', '🥉'][r.rank - 1] : `#${r.rank}`}</Text>
                  <View style={{ flex: 1 }}>
                    <Text style={[s.name, r.unknown && { color: '#92400E' }]} numberOfLines={1}>{r.seller}{r.is_me ? ' (you)' : ''}{r.unlinked ? ' · POS name not linked' : ''}</Text>
                    <Text style={s.meta}>
                      {monthly
                        ? `${r.total} joined · AED ${fmt(r.scheme_value)} scheme value${r.branch ? ` · ${r.branch}` : ''}`
                        : `${r.running} running · ${r.on_time} up to date · ${r.overdue} overdue${r.amount_due ? ` · AED ${fmt(r.amount_due)} due` : ''}${r.small_sample ? ` · ${r.rated} rated` : ''}`}
                    </Text>
                  </View>
                  {monthly
                    ? <Text style={[s.pct, { color: '#831843' }]}>{r.total}</Text>
                    : <Text style={[s.pct, { color: pctColor(r.on_time_pct) }]}>{r.on_time_pct == null ? '—' : `${Math.round(r.on_time_pct)}%`}</Text>}
                </TouchableOpacity>
              ))}
              {rows.length > 5 && (
                <TouchableOpacity onPress={() => setShowAll(!showAll)} style={s.more} testID="sc-leaderboard-more">
                  <Text style={s.moreText}>{showAll ? 'Show top 5' : `Show all ${rows.length} sellers`}</Text>
                </TouchableOpacity>
              )}
              {!!unknown && (
                <View style={s.unknownBox} testID="sc-lb-unknown-note">
                  <Ionicons name="help-circle" size={13} color="#92400E" />
                  <Text style={s.unknownText}>Direct = {unknown.total} scheme{unknown.total === 1 ? '' : 's'} with no salesperson on the POS invoice{unknown.branches ? ` (${unknown.branches})` : ''}. {unknown.hint}{onPickSeller ? ' Tap the Direct row to list them.' : ''}</Text>
                </View>
              )}
              {!!me && !myRow && data?.mode !== 'management' && data?.mode !== 'store_head' && <Text style={s.hint}>You have no scheme customers in this report yet.</Text>}
            </View>
          )}
        </View>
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
  chips: { marginTop: 8, marginBottom: 2, flexGrow: 0 },
  chip: { paddingHorizontal: 10, paddingVertical: 4, borderRadius: 999, backgroundColor: '#F3F4F6', borderWidth: 1, borderColor: '#E5E7EB' },
  chipOn: { backgroundColor: '#9D174D', borderColor: '#9D174D' },
  chipText: { fontSize: 11, fontWeight: '700', color: '#374151' },
  chipTextOn: { color: '#FFF' },
  hint: { fontSize: 10, color: '#9CA3AF', marginTop: 4, marginBottom: 4 },
  leaderBox: { backgroundColor: '#FDF2F8', borderRadius: 8, padding: 8, marginBottom: 6, borderWidth: 1, borderColor: '#FBCFE8' },
  leaderLabel: { fontSize: 10, fontWeight: '800', color: '#9D174D', textTransform: 'uppercase', letterSpacing: 0.4 },
  leaderName: { fontSize: 14, fontWeight: '800', color: '#111827', marginTop: 2 },
  leaderMeta: { fontSize: 10.5, color: '#6B7280', marginTop: 2 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 6, borderTopWidth: 1, borderTopColor: '#F3F4F6' },
  rowMe: { backgroundColor: '#FDF2F8', marginHorizontal: -6, paddingHorizontal: 6, borderRadius: 8 },
  rowUnknown: { opacity: 0.8 },
  rank: { width: 30, fontSize: 12, fontWeight: '800', color: '#6B7280', textAlign: 'center' },
  name: { fontSize: 12, fontWeight: '700', color: '#111827' },
  meta: { fontSize: 10, color: '#6B7280', marginTop: 1 },
  pct: { fontSize: 13, fontWeight: '800', minWidth: 42, textAlign: 'right' },
  more: { alignSelf: 'center', marginTop: 6, paddingHorizontal: 12, paddingVertical: 5, borderRadius: 999, backgroundColor: '#F3F4F6' },
  moreText: { fontSize: 11, fontWeight: '700', color: '#374151' },
  unknownBox: { flexDirection: 'row', gap: 6, alignItems: 'flex-start', backgroundColor: '#FFFBEB', borderRadius: 8, padding: 8, marginTop: 6, borderWidth: 1, borderColor: '#FDE68A' },
  unknownText: { flex: 1, fontSize: 10.5, color: '#92400E', lineHeight: 15 },
});
