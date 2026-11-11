/** pt.502 — Home card: store licences (trade licence / Ejari / labour card) expiring within 60 days, as coloured countdowns. Hides itself when nothing is due. */
import React, { useCallback, useState } from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from 'expo-router';
import { api } from '../../services/api';

type Item = { store: string; kind: string; label: string; number?: string; expiry_date: string; days_left: number; submitted?: boolean };

const tone = (n: number) => (n <= 7 ? ['#FEE2E2', '#991B1B'] : n <= 30 ? ['#FFEDD5', '#9A3412'] : ['#FEF3C7', '#92400E']);
const left = (n: number) => (n < 0 ? `expired ${-n} d ago` : n === 0 ? 'expires today' : `${n} day${n === 1 ? '' : 's'} left`);
const ddmmyyyy = (iso: string) => iso.split('-').reverse().join('/');

export function LicenceRenewalsCard() {
  const [items, setItems] = useState<Item[]>([]);
  useFocusEffect(useCallback(() => {
    api.get('/branch-docs/my-due', { timeout: 15000 }).then((r) => setItems(r.data?.items || [])).catch(() => setItems([]));
  }, []));
  if (!items.length) return null;
  return (
    <View style={styles.card} testID="licence-renewals-card">
      <View style={styles.head}>
        <Ionicons name="document-text-outline" size={18} color="#C04365" />
        <Text style={styles.title}>Licence renewals</Text>
        <Text style={styles.count} testID="licence-renewals-count">{items.length}</Text>
      </View>
      {items.slice(0, 6).map((i) => {
        const [bg, fg] = tone(i.days_left);
        return (
          <View key={`${i.store}-${i.kind}`} style={styles.row} testID={`licence-renewal-${i.store}-${i.kind}`}>
            <View style={{ flex: 1 }}>
              <Text style={styles.store}>{i.store} · {i.label}</Text>
              <Text style={styles.sub}>{i.number ? `${i.number} · ` : ''}expires {ddmmyyyy(i.expiry_date)}{i.submitted ? ' · application submitted' : ''}</Text>
            </View>
            <Text style={[styles.pill, { backgroundColor: bg, color: fg }]} testID={`licence-renewal-days-${i.store}-${i.kind}`}>{left(i.days_left)}</Text>
          </View>
        );
      })}
      <Text style={styles.note}>Reminders go out at 60, 30, 14 and 7 days, on the day, then weekly until the new date is entered (portal → Branches → Licences & renewals).</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 16, padding: 14, borderWidth: 1, borderColor: '#F3E8EC' },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 6 },
  title: { flex: 1, fontSize: 15, fontWeight: '800', color: '#1F2937' },
  count: { backgroundColor: '#C04365', color: '#fff', fontWeight: '800', fontSize: 12, borderRadius: 999, paddingHorizontal: 8, paddingVertical: 1, overflow: 'hidden' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 7, borderTopWidth: 1, borderTopColor: '#F3F4F6' },
  store: { fontSize: 13, fontWeight: '700', color: '#1F2937' },
  sub: { fontSize: 11.5, color: '#6B7280', marginTop: 1 },
  pill: { fontSize: 11, fontWeight: '800', borderRadius: 999, paddingHorizontal: 9, paddingVertical: 3, overflow: 'hidden' },
  note: { fontSize: 11, color: '#9CA3AF', marginTop: 6 },
});
