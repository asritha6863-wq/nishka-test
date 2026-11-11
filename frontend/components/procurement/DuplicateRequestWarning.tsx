// pt.502 — while a new request is filled in: open requests (any store) that already carry the same items.
import React, { useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { api } from '../../services/api';

type Match = { pr_id: string; number: string; branch: string; status_label: string; item: string; qty?: number; you_typed: string; requested_by: string };

export function DuplicateRequestWarning({ texts, exclude }: { texts: string[]; exclude?: string }) {
  const router = useRouter();
  const [matches, setMatches] = useState<Match[]>([]);
  const timer = useRef<any>(null);
  const q = texts.map((t) => t.trim()).filter((t) => t.length >= 3).join('|');

  useEffect(() => {
    if (timer.current) clearTimeout(timer.current);
    if (!q) { setMatches([]); return; }
    timer.current = setTimeout(() => {
      api.get('/procurement/requisitions/similar', { params: { q, exclude: exclude || '' }, timeout: 10000 })
        .then((r) => setMatches(r.data?.matches || [])).catch(() => {});
    }, 600);
    return () => timer.current && clearTimeout(timer.current);
  }, [q, exclude]);

  if (!matches.length) return null;
  return (
    <View style={styles.box} testID="pr-duplicate-warning">
      <Ionicons name="copy-outline" size={15} color="#9A3412" />
      <View style={{ flex: 1 }}>
        <Text style={styles.title}>Already requested? {matches.length} open request{matches.length === 1 ? '' : 's'} with the same item{matches.length === 1 ? '' : 's'}</Text>
        {matches.map((m) => (
          <TouchableOpacity key={m.pr_id} onPress={() => router.push(`/procurement/${m.pr_id}` as any)} testID={`pr-duplicate-${m.number}`}>
            <Text style={styles.row}>• <Text style={styles.num}>{m.number}</Text> · {m.branch} · {m.status_label} — “{m.item}”{m.qty ? ` × ${m.qty}` : ''}{m.requested_by ? ` (${m.requested_by})` : ''}</Text>
          </TouchableOpacity>
        ))}
        <Text style={styles.sub}>Check these first so the same items are not ordered twice. You can still submit if this is a new need.</Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { flexDirection: 'row', alignItems: 'flex-start', gap: 8, backgroundColor: '#FFF7ED', borderWidth: 1, borderColor: '#FDBA74', borderRadius: 10, padding: 10, marginTop: 10 },
  title: { fontSize: 12.5, fontWeight: '800', color: '#9A3412' },
  row: { fontSize: 12, color: '#7C2D12', marginTop: 4 },
  num: { fontWeight: '800', textDecorationLine: 'underline' },
  sub: { fontSize: 11, color: '#9A3412', marginTop: 6 },
});
