// pt.622 — bill names that differ from the HR name and are matched only by a guess: one tap saves the link (007, Jiji, SuperAdmin).
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';

type Row = { sales_name: string; employee_id: string; employee_name: string; how: string; bills: number; stores: string[] };

export const NameMismatchCard: React.FC<{ onLinked?: () => void }> = ({ onLinked }) => {
  const [data, setData] = useState<{ rows: Row[]; linked: number; can_link: boolean } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [note, setNote] = useState('');
  const [all, setAll] = useState(false);

  const load = useCallback(() => {
    api.get('/salesperson-aliases/mismatches', { timeout: 90000 }).then((r) => setData(r.data)).catch(() => setData(null));
  }, []);
  useEffect(() => { load(); }, [load]);

  const link = async (salesName?: string) => {
    setBusy(salesName || '*'); setNote('');
    try {
      const r = await api.post('/salesperson-aliases/mismatches/link', salesName ? { sales_name: salesName } : {}, { timeout: 120000 });
      const done = (r.data?.linked || []) as { sales_name: string; employee_name: string; employee_id: string }[];
      setNote(done.length === 1 ? `Linked: ${done[0].sales_name} → ${done[0].employee_name} (${done[0].employee_id})` : `Linked ${done.length} names`);
      load();
      onLinked?.();
    } catch (e: any) { setNote(e?.response?.data?.detail || 'Could not link.'); }
    finally { setBusy(null); }
  };

  if (!data?.can_link || (!data.rows.length && !note)) return null;
  const rows = all ? data.rows : data.rows.slice(0, 5);
  return (
    <View style={s.card} testID="name-mismatch-card">
      <View style={s.head}>
        <Ionicons name="link-outline" size={16} color="#92400E" />
        <Text style={s.title} testID="name-mismatch-title">
          {data.rows.length ? `${data.rows.length} bill name${data.rows.length === 1 ? '' : 's'} matched by guess — not saved` : 'Every bill name is linked'}
        </Text>
        {data.rows.length > 1 && (
          <TouchableOpacity style={s.allBtn} onPress={() => link()} disabled={!!busy} testID="name-mismatch-link-all">
            {busy === '*' ? <ActivityIndicator size="small" color="#fff" /> : <Text style={s.allBtnText}>Link all {data.rows.length}</Text>}
          </TouchableOpacity>
        )}
      </View>
      {data.rows.length > 0 && (
        <Text style={s.sub}>
          The name on the bills differs from the HR name. Today the bills reach the person only because nobody else has a similar name. Link saves it for good.
          {data.linked ? ` ${data.linked} other differing name${data.linked === 1 ? ' is' : 's are'} linked already.` : ''}
        </Text>
      )}
      {rows.map((r, i) => (
        <View key={r.sales_name} style={s.row} testID={`name-mismatch-row-${i}`}>
          <View style={{ flex: 1 }}>
            <Text style={s.names}>{r.sales_name} <Text style={s.arrow}>→</Text> {r.employee_name} ({r.employee_id})</Text>
            <Text style={s.meta}>{r.how} · {r.bills} bill{r.bills === 1 ? '' : 's'} in 6 months · {r.stores.join(', ')}</Text>
          </View>
          <TouchableOpacity style={s.linkBtn} onPress={() => link(r.sales_name)} disabled={!!busy} testID={`name-mismatch-link-${i}`}>
            {busy === r.sales_name ? <ActivityIndicator size="small" color="#92400E" /> : <Text style={s.linkBtnText}>Link</Text>}
          </TouchableOpacity>
        </View>
      ))}
      {data.rows.length > 5 && (
        <TouchableOpacity onPress={() => setAll(!all)} testID="name-mismatch-more">
          <Text style={s.more}>{all ? 'Show fewer' : `Show all ${data.rows.length}`}</Text>
        </TouchableOpacity>
      )}
      {note ? <Text style={s.note} testID="name-mismatch-note">{note}</Text> : null}
    </View>
  );
};

const s = StyleSheet.create({
  card: { backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FCD34D', borderRadius: 12, padding: 12, marginBottom: 12 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { flex: 1, fontWeight: '800', color: '#92400E', fontSize: 13 },
  sub: { color: '#78350F', fontSize: 11, marginTop: 4, lineHeight: 16 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingTop: 8, marginTop: 8, borderTopWidth: 1, borderTopColor: '#FDE68A' },
  names: { fontSize: 12, fontWeight: '700', color: '#1F2937' },
  arrow: { color: '#B45309' },
  meta: { fontSize: 11, color: '#92400E', marginTop: 1 },
  linkBtn: { borderWidth: 1, borderColor: '#B45309', borderRadius: 999, paddingHorizontal: 14, paddingVertical: 6, minWidth: 58, alignItems: 'center' },
  linkBtnText: { color: '#92400E', fontWeight: '800', fontSize: 12 },
  allBtn: { backgroundColor: '#B45309', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 6, minWidth: 80, alignItems: 'center' },
  allBtnText: { color: '#fff', fontWeight: '800', fontSize: 12 },
  more: { color: '#B45309', fontSize: 12, fontWeight: '700', marginTop: 8 },
  note: { fontSize: 12, color: '#166534', fontWeight: '700', marginTop: 8 },
});

export default NameMismatchCard;
