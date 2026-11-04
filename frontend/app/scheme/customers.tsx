/**
 * pt.381 — Scheme Customers (CRM): every scheme customer with payments made, next due, overdue /
 * lapsed / withdrawn state and the incentive stage. Salesperson → own customers; store manager /
 * director → their stores; HR / head office → everyone.
 */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, TextInput, Linking, Platform } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { BackButton } from '../../components/BackButton';
import { isoToDisplayDate } from '../../utils/dateFormat';
import { SellerLeaderboard } from '../../components/scheme/SellerLeaderboard';
import { AssignSellerSheet } from '../../components/scheme/AssignSellerSheet';

const STATES: { key: string; label: string; color: string }[] = [
  { key: '', label: 'All', color: '#374151' },
  { key: 'overdue', label: 'Overdue', color: '#DC2626' },
  { key: 'lapsed', label: 'Stopped 3+ mo', color: '#7F1D1D' },
  { key: 'due_soon', label: 'Due in 7 days', color: '#D97706' },
  { key: 'pending', label: 'Pending', color: '#6B7280' },
  { key: 'active', label: 'Active', color: '#16A34A' },
  { key: 'transferred', label: 'Fund transfer (bought)', color: '#6366F1' },
  { key: 'withdrawn', label: 'Fund withdraw', color: '#9CA3AF' },
  { key: 'completed', label: 'Completed', color: '#2563EB' },
];
// pt.396 — due-date / payment buckets (same `fu` filters as the portal); store heads only ever see a filtered list
const FU_CHIPS: { key: string; label: string; color: string }[] = [
  { key: 'due_today', label: 'Due today', color: '#B45309' },
  { key: 'due_24h', label: 'Due in 24 h', color: '#B45309' },
  { key: 'due_7d', label: 'Due in 7 days', color: '#B45309' },
  { key: 'paid_recent', label: 'Paid since last report', color: '#0F766E' },
  { key: 'missed', label: 'Promise missed', color: '#B42318' },
];
const fmt = (n: number) => Math.round(n || 0).toLocaleString();
const stateOf = (k: string) => STATES.find(s => s.key === k) || STATES[0];

export default function SchemeCustomersPage() {
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [data, setData] = useState<any>(null);
  const [state, setState] = useState('');
  const [branch, setBranch] = useState('');
  const [streak, setStreak] = useState(0);
  const [q, setQ] = useState('');
  const [fu, setFu] = useState('');
  const [open, setOpen] = useState<string | null>(null);
  const [sellerF, setSellerF] = useState('');            // pt.458 — 'direct' = no salesperson on the POS invoice
  const [assign, setAssign] = useState<any | null>(null);  // row being credited to a salesperson
  const [lbKey, setLbKey] = useState(0);

  const load = useCallback(async () => {
    try {
      const r = await api.get('/scheme-customers', { params: { state: state || undefined, branch: branch || undefined, q: q || undefined, streak: streak || undefined, fu: fu || undefined, seller: sellerF || undefined, limit: 150 } });
      setData(r.data);
    } catch (e) { console.error('scheme customers', e); }
    finally { setLoading(false); setRefreshing(false); }
  }, [state, branch, q, streak, fu, sellerF]);
  const storeHead = !!data?.store_head;
  const fuCounts = data?.fu_counts || {};
  useEffect(() => { const t = setTimeout(load, q ? 350 : 0); return () => clearTimeout(t); }, [load, q]);

  const rows: any[] = data?.rows || [];
  const counts = data?.counts || {};
  const wa = (mobile?: string) => { if (!mobile) return; const n = String(mobile).replace(/\D/g, ''); Linking.openURL(`https://wa.me/${n.startsWith('971') ? n : '971' + n.replace(/^0/, '')}`); };

  return (
    <SafeAreaView style={styles.container} testID="scheme-customers-page">
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.title}>Scheme Customers</Text>
        <View style={{ width: 40 }} />
      </View>
      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ padding: 12, paddingBottom: 80 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
        {storeHead && (
          <View style={styles.storeHeadBanner} testID="sc-store-head-banner">
            <Ionicons name="storefront" size={14} color="#F59E0B" />
            <Text style={styles.storeHeadText}>Store head view — {(data?.store_branches || []).join(', ')}. Pick a filter below to see your customers; only the filtered list is shown.</Text>
          </View>
        )}
        {data && (
          <View style={styles.summary} testID="sc-summary">
            <Text style={styles.summaryText}>
              {data.all} customers{data.scope === 'mine' ? ' (yours)' : data.scope === 'branches' ? ' in your stores' : data.scope === 'store_head' ? ' in your store' : ''}
              {counts.overdue ? ` · ${counts.overdue} overdue` : ''}{counts.lapsed ? ` · ${counts.lapsed} stopped 3+ months` : ''}{counts.due_soon ? ` · ${counts.due_soon} due this week` : ''}
              {counts.streak_6 ? ` · ${counts.streak_6} locked (6+ paid)` : ''}{counts.streak_3 ? ` · ${counts.streak_3} at 3+ paid` : ''}
              {data.report?.report_as_of ? ` · report ${isoToDisplayDate(data.report.report_as_of)}` : ''}
            </Text>
            {data.my_payout && (
              <Text style={[styles.summaryText, { marginTop: 4, color: (data.my_payout.carry_out || 0) < 0 ? '#B91C1C' : '#065F46' }]} testID="sc-my-payout">
                My scheme incentive sheet {isoToDisplayDate(data.my_payout.week_start)}–{isoToDisplayDate(data.my_payout.week_end)}: AED {fmt(data.my_payout.gross)} earned
                {data.my_payout.deductions ? ` − AED ${fmt(data.my_payout.deductions)} deducted (${data.my_payout.clawbacks} closed / stopped early)` : ''}
                {data.my_payout.carry_in ? ` − AED ${fmt(Math.abs(data.my_payout.carry_in))} carried from earlier` : ''}
                {(data.my_payout.carry_out || 0) < 0 ? ` → balance −AED ${fmt(Math.abs(data.my_payout.carry_out))} will be deducted from your coming weeks` : ` → AED ${fmt(data.my_payout.payable)} ${data.my_payout.paid ? 'paid' : 'payable'}`}
              </Text>
            )}
          </View>
        )}
        {data && <SellerLeaderboard key={lbKey} branch={branch || undefined} onPickSeller={data.scope === 'mine' ? undefined : (id: string, name: string) => { if (id === 'direct') { setSellerF('direct'); setQ(''); } else { setSellerF(''); setQ(name); } }} />}
        <View style={styles.searchRow}>
          <Ionicons name="search" size={15} color="#9CA3AF" />
          <TextInput style={styles.search} placeholder="Customer, mobile, invoice or seller" placeholderTextColor="#9CA3AF" value={q} onChangeText={setQ} testID="sc-search" />
          {!!q && <TouchableOpacity onPress={() => setQ('')}><Ionicons name="close-circle" size={16} color="#9CA3AF" /></TouchableOpacity>}
        </View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 8 }}>
          <View style={{ flexDirection: 'row', gap: 6 }}>
            {STATES.filter(s => !(storeHead && s.key === '')).map(s => {
              const n = s.key ? counts[s.key] || 0 : data?.all || 0;
              return (
                <TouchableOpacity key={s.key || 'all'} onPress={() => setState(s.key)} style={[styles.chip, state === s.key && { backgroundColor: s.color }]} testID={`sc-state-${s.key || 'all'}`}>
                  <Text style={[styles.chipText, state === s.key && { color: '#FFF' }]}>{s.label} · {n}</Text>
                </TouchableOpacity>
              );
            })}
          </View>
        </ScrollView>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 8 }} testID="sc-fu-row">
          <View style={{ flexDirection: 'row', gap: 6, alignItems: 'center' }}>
            <Text style={styles.streakLabel}>Due / payments</Text>
            {FU_CHIPS.map(f => (
              <TouchableOpacity key={f.key} onPress={() => setFu(fu === f.key ? '' : f.key)} style={[styles.chip, { borderWidth: 1, borderStyle: 'dashed', borderColor: fu === f.key ? f.color : '#E5E7EB', backgroundColor: fu === f.key ? f.color : '#FFF' }]} testID={`sc-fu-${f.key}`}>
                <Text style={[styles.chipText, fu === f.key && { color: '#FFF' }]}>{f.label} · {fuCounts[f.key] || 0}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </ScrollView>
        <View style={{ flexDirection: 'row', gap: 6, marginBottom: 8, alignItems: 'center', flexWrap: 'wrap' }} testID="sc-streak-row">
          <Text style={styles.streakLabel}>Payment streak</Text>
          {[[3, '3+ paid · half safe', '#D97706'], [6, '6+ paid · locked', '#047857']].map(([k, label, color]: any) => (
            <TouchableOpacity key={k} onPress={() => setStreak(streak === k ? 0 : k)} style={[styles.chip, streak === k && { backgroundColor: color }]} testID={`sc-streak-${k}`}>
              <Ionicons name={k === 6 ? 'lock-closed' : 'shield-half'} size={11} color={streak === k ? '#FFF' : color} />
              <Text style={[styles.chipText, { marginLeft: 4 }, streak === k && { color: '#FFF' }]}>{label} · {counts[`streak_${k}`] || 0}</Text>
            </TouchableOpacity>
          ))}
          {data?.scope !== 'mine' && (data?.can_assign_seller || (data?.direct_count || 0) > 0) && (
            <TouchableOpacity onPress={() => setSellerF(sellerF === 'direct' ? '' : 'direct')} style={[styles.chip, { borderWidth: 1, borderStyle: 'dashed', borderColor: sellerF === 'direct' ? '#92400E' : '#FCD34D', backgroundColor: sellerF === 'direct' ? '#92400E' : '#FFFBEB' }]} testID="sc-direct-chip">
              <Ionicons name="help-circle" size={11} color={sellerF === 'direct' ? '#FFF' : '#92400E'} />
              <Text style={[styles.chipText, { marginLeft: 4, color: sellerF === 'direct' ? '#FFF' : '#92400E' }]}>Direct · no salesperson · {data?.direct_count || 0}</Text>
            </TouchableOpacity>
          )}
        </View>
        {data?.scope !== 'mine' && (data?.branches || []).length > 1 && (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 8 }}>
            <View style={{ flexDirection: 'row', gap: 6 }}>
              <TouchableOpacity onPress={() => setBranch('')} style={[styles.chip, !branch && styles.chipActive]} testID="sc-branch-all"><Text style={[styles.chipText, !branch && { color: '#FFF' }]}>All stores</Text></TouchableOpacity>
              {(data?.branches || []).map((b: string) => (
                <TouchableOpacity key={b} onPress={() => setBranch(b)} style={[styles.chip, branch === b && styles.chipActive]} testID={`sc-branch-${b}`}><Text style={[styles.chipText, branch === b && { color: '#FFF' }]}>{b}</Text></TouchableOpacity>
              ))}
            </View>
          </ScrollView>
        )}
        {loading ? <ActivityIndicator size="large" color={Colors.primary} style={{ marginTop: 40 }} /> : rows.length === 0 ? (
          <Text style={styles.empty} testID={data?.filter_required ? 'sc-filter-required' : 'sc-empty'}>{data?.filter_required ? "Pick a filter — Overdue, Due today, Due in 7 days, Stopped, Paid since last report, Promise missed — or search to see your store's customers." : 'No scheme customers match.'}</Text>
        ) : rows.map(r => {
          const st = stateOf(r.state);
          const exp = open === r.invoice_number;
          return (
            <TouchableOpacity key={r.invoice_number} onPress={() => setOpen(exp ? null : r.invoice_number)} style={styles.row} testID={`sc-row-${r.invoice_number}`}>
              <View style={[styles.stateBar, { backgroundColor: st.color }]} />
              <View style={{ flex: 1 }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                  <Text style={styles.name} numberOfLines={1}>{r.customer}</Text>
                  <View style={[styles.statePill, { backgroundColor: st.color + '22' }]}><Text style={[styles.statePillText, { color: st.color }]}>{r.state === 'overdue' ? `${r.days_overdue}d overdue` : st.label}</Text></View>
                  {r.streak === 6 ? (
                    <View style={[styles.statePill, { backgroundColor: '#D1FAE5', flexDirection: 'row', alignItems: 'center', gap: 3 }]} testID={`sc-streak-badge-${r.invoice_number}`}>
                      <Ionicons name="lock-closed" size={10} color="#047857" /><Text style={[styles.statePillText, { color: '#047857' }]}>6+ paid · locked</Text>
                    </View>
                  ) : r.streak === 3 ? (
                    <View style={[styles.statePill, { backgroundColor: '#FEF3C7', flexDirection: 'row', alignItems: 'center', gap: 3 }]} testID={`sc-streak-badge-${r.invoice_number}`}>
                      <Ionicons name="shield-half" size={10} color="#B45309" /><Text style={[styles.statePillText, { color: '#B45309' }]}>3+ paid</Text>
                    </View>
                  ) : null}
                </View>
                <Text style={styles.meta}>{r.scheme_type} · AED {fmt(r.inst_amount)}/mo · paid {r.paid_n}/{r.total_n || '—'} (AED {fmt(r.paid_amount)}) · next {isoToDisplayDate(r.next_payment_date) || '—'}{r.amount_due && (r.state === 'overdue' || r.state === 'lapsed') ? ` · AED ${fmt(r.amount_due)} to collect` : ''}</Text>
                <Text style={styles.meta2}>
                  {r.direct ? <Text style={{ color: '#92400E', fontWeight: '700' }} testID={`sc-direct-${r.invoice_number}`}>Direct · no salesperson</Text> : r.seller}
                  {r.seller_assigned ? <Text style={{ color: '#0F766E' }}> · assigned</Text> : null}
                  {data?.scope !== 'mine' ? ` · ${r.branch}` : ''} · joined {isoToDisplayDate(r.joined)} · {r.invoice_number}
                </Text>
                {exp && (
                  <View style={styles.detailBox}>
                    <Text style={styles.detail}>Last payment {isoToDisplayDate(r.last_payment_date) || '—'} · balance AED {fmt(r.balance)} · maturity {isoToDisplayDate(r.maturity) || '—'} · redemption {r.redemption_on || '—'}</Text>
                    <Text style={styles.detail}>
                      Incentive AED {(r.incentive?.amount || 0).toFixed(2)} · {r.incentive?.paid ? (r.incentive.externally ? 'paid (before system)' : 'paid') : 'not yet paid'}
                      {r.incentive?.clawback_pct ? ` · ${r.incentive.clawback_pct}% deducted` : ''}
                      {r.incentive?.stage === 'locked' ? ' · locked (6+ paid)' : r.incentive?.due_pct > (r.incentive?.clawback_pct || 0) ? ` · ${r.incentive.due_pct}% deduction due next Monday` : ''}
                    </Text>
                    <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
                      {!!r.mobile && (
                        <TouchableOpacity onPress={() => wa(r.mobile)} style={styles.waBtn} testID={`sc-wa-${r.invoice_number}`}>
                          <Ionicons name="logo-whatsapp" size={14} color="#FFF" /><Text style={styles.waText}>WhatsApp {r.mobile}</Text>
                        </TouchableOpacity>
                      )}
                      {!!data?.can_assign_seller && (
                        <TouchableOpacity onPress={() => setAssign(r)} style={[styles.waBtn, { backgroundColor: r.direct ? '#7E22CE' : '#F3F4F6' }]} testID={`sc-assign-${r.invoice_number}`}>
                          <Ionicons name="person-add" size={14} color={r.direct ? '#FFF' : '#7E22CE'} /><Text style={[styles.waText, !r.direct && { color: '#7E22CE' }]}>{r.direct ? 'Assign salesperson' : 'Change salesperson'}</Text>
                        </TouchableOpacity>
                      )}
                    </View>
                  </View>
                )}
              </View>
            </TouchableOpacity>
          );
        })}
        {data && data.total > rows.length && <Text style={styles.empty}>Showing {rows.length} of {data.total} — narrow the search to see the rest.</Text>}
      </ScrollView>
      <AssignSellerSheet row={assign} onClose={() => setAssign(null)} onSaved={() => { setAssign(null); setLbKey(k => k + 1); load(); }} />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 12, paddingVertical: 10, backgroundColor: '#FFF', borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { flex: 1, fontSize: 17, fontWeight: '800', color: Colors.textPrimary, textAlign: 'center' },
  summary: { padding: 10, borderRadius: 10, backgroundColor: '#FDF2F8', borderWidth: 1, borderColor: '#FBCFE8', marginBottom: 8 },
  summaryText: { fontSize: 12, fontWeight: '600', color: '#831843' },
  storeHeadBanner: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#1A1A2E', borderRadius: 10, padding: 10, marginBottom: 8 },
  storeHeadText: { flex: 1, fontSize: 11.5, color: '#FFF', fontWeight: '600' },
  searchRow: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#FFF', borderRadius: 10, paddingHorizontal: 10, paddingVertical: Platform.OS === 'web' ? 6 : 2, borderWidth: 1, borderColor: Colors.border, marginBottom: 8 },
  search: { flex: 1, fontSize: 13, color: Colors.textPrimary, paddingVertical: 6 },
  chip: { paddingHorizontal: 10, paddingVertical: 6, borderRadius: 14, backgroundColor: '#F3F4F6', flexDirection: 'row', alignItems: 'center' },
  chipActive: { backgroundColor: Colors.primary },
  chipText: { fontSize: 11, fontWeight: '700', color: Colors.textPrimary },
  streakLabel: { fontSize: 11, fontWeight: '700', color: '#6B7280', marginRight: 2 },
  empty: { textAlign: 'center', color: '#6B7280', padding: 20, fontSize: 12 },
  row: { flexDirection: 'row', gap: 10, backgroundColor: '#FFF', padding: 10, borderRadius: 10, marginBottom: 6 },
  stateBar: { width: 4, borderRadius: 2 },
  name: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary, flexShrink: 1 },
  statePill: { paddingHorizontal: 6, paddingVertical: 2, borderRadius: 6 },
  statePillText: { fontSize: 9, fontWeight: '800' },
  meta: { fontSize: 11, color: '#374151', marginTop: 2 },
  meta2: { fontSize: 10.5, color: '#9CA3AF', marginTop: 1 },
  detailBox: { marginTop: 6, padding: 8, borderRadius: 8, backgroundColor: '#F9FAFB', gap: 3 },
  detail: { fontSize: 11, color: '#374151' },
  waBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, alignSelf: 'flex-start', backgroundColor: '#25D366', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8, marginTop: 4 },
  waText: { color: '#FFF', fontSize: 11, fontWeight: '800' },
});
