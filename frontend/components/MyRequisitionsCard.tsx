import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Linking, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter, useFocusEffect } from 'expo-router';
import { api } from '../services/api';
import Colors from '../constants/Colors';

interface Step { key: string; label: string; state: 'done' | 'current' | 'todo' | 'failed' }
interface Row {
  pr_id: string; number: string; branch: string; status: string; status_label: string; est_total: number;
  priority?: string; needed_by?: string | null; updated_at?: string; requested_by?: string; is_mine: boolean; last_note?: string; steps: Step[];
  is_aging?: boolean; aging_days?: number;
}
interface Summary {
  has_data: boolean; can_raise?: boolean; open: Row[]; recent: Row[]; inbox_count: number; can_approve: boolean; scope: 'stores' | 'mine';
  counts: { draft: number; pending: number; approved: number; po_created: number; rejected: number; total_open: number };
  portal_route: string;
}

const STEP_COLOR: Record<Step['state'], string> = { done: '#16A34A', current: '#C04365', todo: '#D1D5DB', failed: '#DC2626' };
const money = (n: number) => `AED ${Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}`;
const ddmmyyyy = (iso?: string | null) => {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return String(iso);
  const p = (n: number) => (n < 10 ? '0' : '') + n;
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()}`;
};
const portalUrl = (route: string) => `${String(api.defaults.baseURL || '').replace(/\/api\/?$/, '')}${route}`;
const openPortal = (route: string) => {
  const url = portalUrl(route);
  if (Platform.OS === 'web' && typeof window !== 'undefined') window.open(url, '_blank', 'noopener');
  else Linking.openURL(url).catch(() => {});
};

function Chain({ steps, id }: { steps: Step[]; id: string }) {
  return (
    <View style={styles.chain} testID={`my-pr-chain-${id}`}>
      {steps.map((s, i) => (
        <View key={s.key} style={styles.chainStep}>
          <View style={styles.chainNode}>
            {i > 0 && <View style={[styles.chainLine, { backgroundColor: STEP_COLOR[steps[i - 1].state === 'done' ? 'done' : 'todo'] }]} />}
            <View style={[styles.dot, { backgroundColor: STEP_COLOR[s.state] }, s.state === 'current' && styles.dotCurrent]}>
              {s.state === 'done' && <Ionicons name="checkmark" size={9} color="#fff" />}
              {s.state === 'failed' && <Ionicons name="close" size={9} color="#fff" />}
            </View>
          </View>
          <Text style={[styles.chainLbl, s.state === 'current' && { color: '#C04365', fontWeight: '800' }, s.state === 'failed' && { color: '#DC2626' }]} numberOfLines={1}>{s.label}</Text>
        </View>
      ))}
    </View>
  );
}

/** pt.275 — "My Requisitions": store managers (and any requester) see their open
 *  purchase requisitions with the approval chain; approvers also see how many
 *  are waiting on them. Hides itself when the person has nothing in Procurement. */
export function MyRequisitionsCard() {
  const router = useRouter();
  const [d, setD] = useState<Summary | null>(null);
  const [showAll, setShowAll] = useState(false);
  const load = useCallback(async () => {
    try { const r = await api.get('/procurement/my-summary', { timeout: 20000 }); setD(r.data); } catch { setD(null); }
  }, []);
  useEffect(() => { load(); }, [load]);
  // pt.276 — refresh when coming back from the New Requisition screen
  useFocusEffect(useCallback(() => { load(); }, [load]));

  if (!d || (!d.has_data && !d.can_raise)) return null;
  const rows = showAll ? d.open : d.open.slice(0, 3);
  const c = d.counts;

  return (
    <View style={styles.card} testID="my-requisitions-card">
      <View style={styles.head}>
        <View style={styles.iconWrap}><Ionicons name="cart-outline" size={16} color="#fff" /></View>
        <View style={{ flex: 1 }}>
          <Text style={styles.title}>{d.scope === 'stores' ? 'My store requisitions' : 'My requisitions'}</Text>
          <Text style={styles.sub} testID="my-pr-counts">{c.total_open} open · {c.pending} awaiting approval · {c.approved} approved · {c.po_created} ordered</Text>
        </View>
        {d.can_raise && (
          <TouchableOpacity style={styles.newBtn} onPress={() => router.push('/procurement/new-requisition')} testID="my-pr-new">
            <Ionicons name="add" size={14} color="#fff" />
            <Text style={styles.newBtnTxt}>New</Text>
          </TouchableOpacity>
        )}
        <TouchableOpacity onPress={load} testID="my-pr-refresh" hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}>
          <Ionicons name="refresh" size={15} color={Colors.textSecondary} />
        </TouchableOpacity>
      </View>

      {d.inbox_count > 0 && (
        <TouchableOpacity style={styles.inbox} onPress={() => openPortal('/api/portal?page=procurement&route=/approvals')} testID="my-pr-inbox">
          <Ionicons name="alert-circle" size={15} color="#92400E" />
          <Text style={styles.inboxTxt}>{d.inbox_count} requisition{d.inbox_count === 1 ? '' : 's'} waiting for your approval</Text>
          <Ionicons name="chevron-forward" size={14} color="#92400E" />
        </TouchableOpacity>
      )}

      {rows.length === 0 && <Text style={styles.empty} testID="my-pr-empty">{d.can_raise ? 'Nothing open right now — tap New to raise a requisition for your store.' : 'Nothing open right now.'}</Text>}
      {rows.map((r) => (
        <TouchableOpacity key={r.pr_id} style={styles.row} onPress={() => openPortal(`/api/portal?page=procurement&route=/requisitions/${r.pr_id}`)} testID={`my-pr-row-${r.number}`}>
          <View style={styles.rowTop}>
            <Text style={styles.num}>{r.number}</Text>
            <Text style={styles.branch}>{r.branch}</Text>
            {!r.is_mine && !!r.requested_by && <Text style={styles.by} numberOfLines={1}>by {r.requested_by}</Text>}
            <Text style={styles.amt}>{money(r.est_total)}</Text>
          </View>
          <View style={styles.rowMid}>
            <View style={[styles.statusPill, r.status === 'draft' && styles.pillGrey, (r.status === 'approved' || r.status === 'po_created') && styles.pillGreen]}>
              <Text style={[styles.statusTxt, r.status === 'draft' && { color: '#475569' }, (r.status === 'approved' || r.status === 'po_created') && { color: '#065F46' }]} testID={`my-pr-status-${r.number}`}>{r.status_label}</Text>
            </View>
            {!!r.is_aging && <View style={styles.agingPill} testID={`my-pr-aging-${r.number}`}><Ionicons name="hourglass-outline" size={10} color="#92400E" /><Text style={styles.agingTxt}>{r.aging_days} working days</Text></View>}
            {!!r.needed_by && <Text style={styles.meta}>needed by {ddmmyyyy(r.needed_by)}</Text>}
          </View>
          <Chain steps={r.steps} id={r.number} />
          {!!r.last_note && <Text style={styles.note} numberOfLines={2}>“{r.last_note}”</Text>}
        </TouchableOpacity>
      ))}
      {d.open.length > 3 && (
        <TouchableOpacity onPress={() => setShowAll((v) => !v)} testID="my-pr-toggle" style={{ paddingVertical: 6 }}>
          <Text style={styles.link}>{showAll ? 'Show fewer' : `Show all ${d.open.length} open`}</Text>
        </TouchableOpacity>
      )}

      {d.recent.length > 0 && (
        <View style={styles.recent} testID="my-pr-recent">
          <Text style={styles.recentTitle}>Recently closed</Text>
          {d.recent.slice(0, 3).map((r) => (
            <Text key={r.pr_id} style={styles.recentRow} numberOfLines={1}>
              <Text style={{ fontWeight: '700' }}>{r.number}</Text> · {r.branch} · <Text style={{ color: r.status === 'rejected' ? '#DC2626' : Colors.textSecondary }}>{r.status_label}</Text>{r.last_note ? ` — ${r.last_note}` : ''}
            </Text>
          ))}
        </View>
      )}

      <TouchableOpacity style={styles.footer} onPress={() => openPortal(d.portal_route)} testID="my-pr-open-portal">
        <Ionicons name="open-outline" size={13} color={Colors.primary} />
        <Text style={styles.link}>Open Procurement in the portal</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12, marginBottom: 12 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 8 },
  iconWrap: { width: 26, height: 26, borderRadius: 8, backgroundColor: '#0F6E9E', alignItems: 'center', justifyContent: 'center' },
  title: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary, letterSpacing: 0.2 },
  sub: { fontSize: 10.5, color: Colors.textSecondary, marginTop: 1 },
  inbox: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#FFFBEB', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 7, marginBottom: 8 },
  inboxTxt: { flex: 1, fontSize: 12, fontWeight: '700', color: '#92400E' },
  empty: { fontSize: 12, color: Colors.textSecondary, paddingVertical: 6 },
  row: { borderTopWidth: 1, borderTopColor: '#F1F5F9', paddingVertical: 9 },
  rowTop: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  num: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  branch: { fontSize: 10.5, fontWeight: '700', color: '#0F6E9E', backgroundColor: '#E4F1F8', borderRadius: 6, paddingHorizontal: 6, paddingVertical: 1 },
  by: { flex: 1, fontSize: 10.5, color: Colors.textSecondary },
  amt: { marginLeft: 'auto', fontSize: 12, fontWeight: '800', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  rowMid: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 5 },
  statusPill: { backgroundColor: '#FDF2F5', borderRadius: 6, paddingHorizontal: 7, paddingVertical: 2 },
  pillGrey: { backgroundColor: '#F1F5F9' },
  pillGreen: { backgroundColor: '#ECFDF5' },
  statusTxt: { fontSize: 11, fontWeight: '700', color: '#C04365' },
  meta: { fontSize: 10.5, color: Colors.textSecondary },
  agingPill: { flexDirection: 'row', alignItems: 'center', gap: 3, backgroundColor: '#FEF3C7', borderRadius: 6, paddingHorizontal: 6, paddingVertical: 2 },
  agingTxt: { fontSize: 10, fontWeight: '700', color: '#92400E' },
  newBtn: { flexDirection: 'row', alignItems: 'center', gap: 2, backgroundColor: Colors.primary, borderRadius: 8, paddingHorizontal: 9, paddingVertical: 5, marginRight: 6 },
  newBtnTxt: { color: '#fff', fontSize: 11.5, fontWeight: '800' },
  chain: { flexDirection: 'row', marginTop: 8 },
  chainStep: { flex: 1, alignItems: 'center' },
  chainNode: { width: '100%', alignItems: 'center', justifyContent: 'center', height: 16 },
  chainLine: { position: 'absolute', left: 0, right: '50%', top: 7, height: 2 },
  dot: { width: 14, height: 14, borderRadius: 7, alignItems: 'center', justifyContent: 'center' },
  dotCurrent: { borderWidth: 3, borderColor: '#F8E8EC' },
  chainLbl: { fontSize: 8.5, color: Colors.textSecondary, marginTop: 3, textAlign: 'center' },
  note: { fontSize: 11, color: '#92400E', marginTop: 6, fontStyle: 'italic' },
  link: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  recent: { borderTopWidth: 1, borderTopColor: '#F1F5F9', paddingTop: 8, marginTop: 4 },
  recentTitle: { fontSize: 9.5, color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.5, marginBottom: 3 },
  recentRow: { fontSize: 11.5, color: Colors.textPrimary, marginTop: 2 },
  footer: { flexDirection: 'row', alignItems: 'center', gap: 5, marginTop: 10, paddingTop: 8, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
});
