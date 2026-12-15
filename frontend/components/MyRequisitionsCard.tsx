import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useRefreshOnReturn } from '../hooks/useRefreshOnReturn';
import { api } from '../services/api';
import Colors from '../constants/Colors';
import { Row, InboxRow, InboxItem, RequisitionRow, ActionModal, useRequisitionAction } from './procurement/shared';

interface Summary {
  has_data: boolean; can_raise?: boolean; open: Row[]; recent: Row[]; inbox_count: number; inbox?: InboxRow[]; can_approve: boolean; scope: 'stores' | 'mine';
  counts: { draft: number; pending: number; approved: number; po_created: number; rejected: number; total_open: number };
}

/** pt.275 — "My Requisitions": store managers (and any requester) see their open
 *  purchase requisitions with the approval chain; approvers also see how many
 *  are waiting on them. Hides itself when the person has nothing in Procurement.
 *  pt.424 — everything opens inside the app (Procurement module), no portal links. */
export function MyRequisitionsCard({ embedded = false }: { embedded?: boolean }) {
  const router = useRouter();
  const [d, setD] = useState<Summary | null>(null);
  const [showAll, setShowAll] = useState(false);
  const load = useCallback(async () => {
    try { const r = await api.get('/procurement/my-summary', { timeout: 20000 }); setD(r.data); } catch { setD(null); }
  }, []);
  useEffect(() => { load(); }, [load]);
  // pt.276 — refresh when coming back from the New Requisition screen; pt.644 — and when coming back to this browser tab (edited in the portal)
  useRefreshOnReturn(load);
  const act = useRequisitionAction(load);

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
        <View style={styles.inboxWrap} testID="my-pr-inbox">
          <View style={styles.inboxHead}>
            <Ionicons name="alert-circle" size={15} color="#92400E" />
            <Text style={styles.inboxTxt}>{d.inbox_count} requisition{d.inbox_count === 1 ? '' : 's'} waiting for your approval</Text>
            <TouchableOpacity onPress={() => router.push('/procurement?tab=approvals' as any)} testID="my-pr-inbox-all" hitSlop={{ top: 6, bottom: 6, left: 6, right: 6 }}>
              <Ionicons name="chevron-forward-circle-outline" size={16} color="#92400E" />
            </TouchableOpacity>
          </View>
          {(d.inbox || []).slice(0, embedded ? 50 : 3).map((r) => (
            <InboxItem key={r.pr_id} row={r} busy={act.busy === r.pr_id} onAct={(action) => act.startAction(r, action)} />
          ))}
          {!embedded && d.inbox_count > 3 && <TouchableOpacity onPress={() => router.push('/procurement?tab=approvals' as any)} testID="my-pr-inbox-more" style={{ paddingTop: 8 }}><Text style={[styles.link, { color: '#92400E' }]}>See all {d.inbox_count} in Approvals</Text></TouchableOpacity>}
        </View>
      )}

      {rows.length === 0 && <Text style={styles.empty} testID="my-pr-empty">{d.can_raise ? 'Nothing open right now — tap New to raise a requisition for your store.' : 'Nothing open right now.'}</Text>}
      {rows.map((r) => <RequisitionRow key={r.pr_id} r={r} />)}
      {d.open.length > 3 && (
        <TouchableOpacity onPress={() => setShowAll((v) => !v)} testID="my-pr-toggle" style={{ paddingVertical: 10 }}>
          <Text style={styles.link}>{showAll ? 'Show fewer' : `Show all ${d.open.length} open`}</Text>
        </TouchableOpacity>
      )}

      {d.recent.length > 0 && (
        <View style={styles.recent} testID="my-pr-recent">
          <Text style={styles.recentTitle}>Recently closed</Text>
          {d.recent.slice(0, 3).map((r) => (
            <TouchableOpacity key={r.pr_id} onPress={() => router.push(`/procurement/${r.pr_id}` as any)} testID={`my-pr-recent-${r.number}`}>
              <Text style={styles.recentRow} numberOfLines={1}>
                <Text style={{ fontWeight: '700' }}>{r.number}</Text> · {r.branch} · <Text style={{ color: r.status === 'rejected' ? '#DC2626' : Colors.textSecondary }}>{r.status_label}</Text>{r.last_note ? ` — ${r.last_note}` : ''}
              </Text>
            </TouchableOpacity>
          ))}
        </View>
      )}

      {!embedded && (
        <TouchableOpacity style={styles.footer} onPress={() => router.push('/procurement?tab=requests' as any)} testID="my-pr-open-module">
          <Ionicons name="cart-outline" size={13} color={Colors.primary} />
          <Text style={styles.link}>Open Procurement · all requests & approvals</Text>
          <Ionicons name="chevron-forward" size={13} color={Colors.primary} style={{ marginLeft: 'auto' }} />
        </TouchableOpacity>
      )}

      <ActionModal a={act} />
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12, marginBottom: 12 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 8 },
  iconWrap: { width: 26, height: 26, borderRadius: 8, backgroundColor: '#0F6E9E', alignItems: 'center', justifyContent: 'center' },
  title: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary, letterSpacing: 0.2 },
  sub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 1 },
  inboxWrap: { backgroundColor: '#FFFBEB', borderRadius: 10, padding: 10, marginBottom: 8, borderWidth: 1, borderColor: '#FDE68A' },
  inboxHead: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  inboxTxt: { flex: 1, fontSize: 12, fontWeight: '700', color: '#92400E' },
  empty: { fontSize: 12, color: Colors.textSecondary, paddingVertical: 6 },
  newBtn: { flexDirection: 'row', alignItems: 'center', gap: 2, backgroundColor: Colors.primary, borderRadius: 8, paddingHorizontal: 12, paddingVertical: 5, minHeight: 40, marginRight: 6 },
  newBtnTxt: { color: '#fff', fontSize: 11.5, fontWeight: '800' },
  link: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  recent: { borderTopWidth: 1, borderTopColor: '#F1F5F9', paddingTop: 8, marginTop: 4 },
  recentTitle: { fontSize: 11.5, color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.5, marginBottom: 3 },
  recentRow: { fontSize: 11.5, color: Colors.textPrimary, marginTop: 2 },
  footer: { flexDirection: 'row', alignItems: 'center', gap: 5, marginTop: 10, paddingTop: 8, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
});
