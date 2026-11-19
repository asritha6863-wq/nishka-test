/** pt.546 — phone: the POs Vibin / 007 / Tharique can back-date (search by PO, request or supplier, tap to set the date).
 *  pt.548 — drafts and issued POs (an issued PO gets a new version; the PDF is re-sent). */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { DhText } from '../Dirham';
import { isoToDisplayDate } from '../../utils/dateFormat';
import { money } from './shared';
import { PoDateSheet, DatedPo } from './PoDateSheet';
import { useAuthStore } from '../../store/authStore';

type DraftPo = DatedPo & { pr_number?: string; branch?: string; supplier?: { name?: string }; total?: number; currency?: string; created_by?: { name?: string; employee_id?: string } };
const SHOW = 30;

export function DraftPoDates({ refresh }: { refresh?: unknown }) {
  const [rows, setRows] = useState<DraftPo[] | null>(null);
  const [q, setQ] = useState('');
  const [pick, setPick] = useState<DraftPo | null>(null);
  const [done, setDone] = useState('');
  const myId = String(useAuthStore((st: any) => st.user?.employee_id) || '');
  const load = useCallback(async () => {
    try { const r = (await api.get('/procurement/purchase-orders/draft-dates')).data; setRows(r.can_set ? r.rows : null); }
    catch { setRows(null); }
  }, []);
  useEffect(() => { load(); }, [load, refresh]);
  if (!rows || !rows.length) return null;
  const s = q.trim().toLowerCase();
  const shown = rows.filter((r) => !s || [r.number, r.pr_number, r.supplier?.name].some((x) => (x || '').toLowerCase().includes(s)));
  return (
    <View style={styles.card} testID="draft-po-dates">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
        <Ionicons name="calendar" size={16} color={Colors.primary} />
        <Text style={styles.title}>Back-date a PO ({s ? `${shown.length} of ${rows.length}` : rows.length})</Text>
      </View>
      <Text style={styles.sub}>A supplier asked for an earlier PO date? Tap the PO, pick 7 / 10 days back (or any date) and give a reason. Draft: the buyer is told to issue it. Already issued: a new PDF version is made — re-send it to the supplier.</Text>
      <TextInput style={styles.search} value={q} onChangeText={setQ} placeholder="Search PO, request or supplier" placeholderTextColor="#9CA3AF" testID="draft-po-search" />
      {!!done && <Text style={styles.done} testID="draft-po-done">{done}</Text>}
      {shown.slice(0, SHOW).map((r) => (
        <TouchableOpacity key={r.po_id} style={styles.row} onPress={() => setPick(r)} testID={`draft-po-${r.po_id}`}>
          <View style={{ flex: 1 }}>
            <Text style={styles.num}>{r.number}<Text style={styles.meta}> · {r.supplier?.name || 'supplier'}</Text>{r.status && r.status !== 'draft' ? <Text style={styles.issued} testID={`draft-po-status-${r.po_id}`}>  {r.status.replace('_', ' ')}</Text> : null}</Text>
            <Text style={styles.meta}>{[r.pr_number, r.branch, r.created_by?.name && `by ${r.created_by.name}`].filter(Boolean).join(' · ')}</Text>
            {!!r.po_date && <Text style={styles.dated} testID={`draft-po-dated-${r.po_id}`}>Dated {isoToDisplayDate(r.po_date)}{r.po_date_reason ? ` · ${r.po_date_reason}` : ''}</Text>}
          </View>
          <DhText style={styles.amt} text={money(r.total || 0, r.currency || 'AED')} />
          <Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} />
        </TouchableOpacity>
      ))}
      {!shown.length && <Text style={styles.meta}>No draft PO matches “{q}”.</Text>}
      {shown.length > SHOW && <Text style={styles.meta} testID="draft-po-more">Showing {SHOW} of {shown.length} — search to find the others.</Text>}
      <PoDateSheet po={pick} onClose={() => setPick(null)} onSaved={(cleared) => {
        const mine = String(pick?.created_by?.employee_id || '') === myId;
        const issued = !!pick?.status && pick.status !== 'draft';
        setDone(`${pick?.number} — ${cleared ? 'PO date back to the real date' : 'PO date saved'}${issued ? '. Re-send the new PDF to the supplier.' : mine ? '. Issue it when ready.' : ', the buyer has been told to issue it.'}`);
        load();
      }} />
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12, gap: 6 },
  title: { fontSize: 14, fontWeight: '900', color: Colors.textPrimary, flex: 1 },
  sub: { fontSize: 11.5, color: Colors.textSecondary, lineHeight: 16 },
  search: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 11, paddingVertical: 8, fontSize: 13, color: Colors.textPrimary },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 9, borderTopWidth: 1, borderTopColor: Colors.border },
  num: { fontSize: 13, fontWeight: '900', color: Colors.textPrimary },
  meta: { fontSize: 11, color: Colors.textSecondary, fontWeight: '500' },
  dated: { fontSize: 11, color: '#B45309', fontWeight: '800', marginTop: 2 },
  issued: { fontSize: 10.5, color: '#047857', fontWeight: '800', textTransform: 'uppercase' },
  amt: { fontSize: 12.5, fontWeight: '900', color: Colors.textPrimary },
  done: { fontSize: 12, color: '#047857', fontWeight: '800' },
});
