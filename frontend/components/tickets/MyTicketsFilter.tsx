import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ScrollView } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';

// pt.536 — My Tickets: work-to-do first (default), then waiting on others, waiting for the store, closed last
export type Bucket = 'active' | 'pending' | 'confirm' | 'closed' | 'all';
export type SortMode = 'urgent' | 'oldest';
type T = { status: string; priority: string; created_at: string; emergency?: boolean; proc_todo?: boolean };

const STATUS_BUCKET: Record<string, Bucket> = {
  pending_approval: 'pending', waiting_user: 'pending', pending_procurement: 'pending', ready_for_collection: 'pending',
  pending_confirmation: 'confirm', resolved: 'confirm', closed: 'closed', rejected: 'closed', cancelled: 'closed',
};
const BUCKETS: { key: Bucket; label: string }[] = [
  { key: 'active', label: 'To work on' }, { key: 'pending', label: 'Pending' }, { key: 'confirm', label: 'Awaiting store' }, { key: 'closed', label: 'Closed' }, { key: 'all', label: 'All' },
];
const ORDER: Bucket[] = ['active', 'pending', 'confirm', 'closed'];
const RANK: Record<string, number> = { critical: 0, high: 1, medium: 2, low: 3 };
const ts = (s: string) => { const d = new Date(/[zZ]|[+-]\d{2}:?\d{2}$/.test(s || '') ? s : `${s}Z`).getTime(); return isNaN(d) ? 0 : d; };

// proc_todo — the purchase behind the ticket is fully approved and I raise its PO: that is work to do, not 'Pending'
export const bucketOf = (t: T): Bucket => (t.proc_todo ? 'active' : STATUS_BUCKET[t.status] || 'active');

export function arrangeTickets<X extends T>(list: X[], bucket: Bucket, sort: SortMode): X[] {
  const picked = bucket === 'all' ? list : list.filter((t) => bucketOf(t) === bucket);
  return [...picked].sort((a, b) => {
    const ba = ORDER.indexOf(bucketOf(a)), bb = ORDER.indexOf(bucketOf(b));
    if (ba !== bb) return ba - bb;
    if (bucketOf(a) === 'closed') return ts(b.created_at) - ts(a.created_at);  // newest closed first, always at the bottom
    if (sort === 'urgent') {
      const ea = a.emergency ? 0 : 1, eb = b.emergency ? 0 : 1;
      if (ea !== eb) return ea - eb;
      const pa = RANK[a.priority] ?? 9, pb = RANK[b.priority] ?? 9;
      if (pa !== pb) return pa - pb;
    }
    return ts(a.created_at) - ts(b.created_at);
  });
}

export function MyTicketsFilter({ tickets, bucket, sort, onBucket, onSort }: { tickets: T[]; bucket: Bucket; sort: SortMode; onBucket: (b: Bucket) => void; onSort: (s: SortMode) => void }) {
  const count = (b: Bucket) => (b === 'all' ? tickets.length : tickets.filter((t) => bucketOf(t) === b).length);
  return (
    <View style={styles.wrap} testID="my-tickets-filter">
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.row}>
        {BUCKETS.map((b) => {
          const on = bucket === b.key;
          return (
            <TouchableOpacity key={b.key} onPress={() => onBucket(b.key)} style={[styles.chip, on && styles.chipOn]} testID={`my-tickets-filter-${b.key}`}>
              <Text style={[styles.chipText, on && styles.chipTextOn]}>{b.label}</Text>
              <View style={[styles.badge, on && styles.badgeOn]}><Text style={[styles.badgeText, on && { color: Colors.primary }]} testID={`my-tickets-count-${b.key}`}>{count(b.key)}</Text></View>
            </TouchableOpacity>
          );
        })}
      </ScrollView>
      {bucket !== 'closed' && (
        <View style={styles.sortRow}>
          <Ionicons name="swap-vertical" size={14} color={Colors.textSecondary} />
          {(['urgent', 'oldest'] as SortMode[]).map((m) => (
            <TouchableOpacity key={m} onPress={() => onSort(m)} style={[styles.sort, sort === m && styles.sortOn]} testID={`my-tickets-sort-${m}`}>
              <Text style={[styles.sortText, sort === m && styles.sortTextOn]}>{m === 'urgent' ? 'Most urgent first' : 'Oldest first'}</Text>
            </TouchableOpacity>
          ))}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { marginBottom: 12 },
  row: { gap: 8, paddingRight: 8 },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 6, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 7, backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipText: { fontSize: 12.5, fontWeight: '700', color: Colors.textSecondary },
  chipTextOn: { color: '#fff' },
  badge: { minWidth: 20, height: 18, borderRadius: 9, paddingHorizontal: 5, alignItems: 'center', justifyContent: 'center', backgroundColor: Colors.background },
  badgeOn: { backgroundColor: '#fff' },
  badgeText: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary },
  sortRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 10 },
  sort: { borderRadius: 999, paddingHorizontal: 10, paddingVertical: 4 },
  sortOn: { backgroundColor: '#EDE9FE' },
  sortText: { fontSize: 12, color: Colors.textSecondary, fontWeight: '600' },
  sortTextOn: { color: '#5B21B6', fontWeight: '800' },
});
