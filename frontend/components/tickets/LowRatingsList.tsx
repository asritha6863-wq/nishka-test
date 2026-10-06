/** pt.331 — "Low ratings · last 30 days" for the Escalation Board: who rated what, who was told, one-tap "Called the store". */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { notify } from '../assets/shared';
import { logFollowUp, FollowUp } from './LowRatingFollowUp';

type Row = { ticket_id: string; title: string; store: string; status: string; rating: number; comment: string; rated_by: string; rated_ddmm: string; owner: string; told: string[]; follow_up: FollowUp; can_follow_up: boolean };

export function LowRatingsList() {
  const router = useRouter();
  const [data, setData] = useState<{ rows: Row[]; open: number; rule: string; days: number } | null>(null);
  const [busy, setBusy] = useState('');
  const [err, setErr] = useState('');
  const load = useCallback(async () => {
    try { const r = await api.get('/tickets/escalation/low-ratings?days=30', { timeout: 20000 }); setData(r.data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load low ratings'); }
  }, []);
  useEffect(() => { load(); }, [load]);
  const call = async (id: string) => {
    setBusy(id);
    try { const r = await logFollowUp(id, ''); notify(r.already ? 'Already logged' : 'Logged', r.already ? `${r.follow_up?.by_name} already called on ${r.follow_up?.at_ddmm}.` : 'Follow-up recorded — the store has been told.'); await load(); }
    catch (e: any) { notify('Could not log', e?.response?.data?.detail || 'Please try again'); }
    finally { setBusy(''); }
  };
  return (
    <View style={styles.wrap} testID="esc-board-low-ratings">
      <View style={styles.head}>
        <Ionicons name="star-half-outline" size={16} color="#B91C1C" />
        <Text style={styles.title}>Low ratings · last 30 days{data ? ` · ${data.rows.length}` : ''}</Text>
        {!!data?.open && <View style={styles.badge} testID="esc-low-open"><Text style={styles.badgeTxt}>{data.open} to call</Text></View>}
      </View>
      {!!data?.rule && <Text style={styles.rule}>{data.rule}</Text>}
      {!data && !err ? <ActivityIndicator color={Colors.primary} style={{ marginVertical: 8 }} /> : err ? <Text style={styles.err} testID="esc-low-error">{err}</Text>
        : data!.rows.length === 0 ? <Text style={styles.empty} testID="esc-low-empty">No low ratings in the last 30 days.</Text>
        : data!.rows.map((r) => (
          <View key={r.ticket_id} style={styles.row} testID={`esc-low-${r.ticket_id}`}>
            <TouchableOpacity onPress={() => router.push(`/tickets/${r.ticket_id}`)} testID={`esc-low-open-${r.ticket_id}`}>
              <Text style={styles.rowTitle}>{'★'.repeat(r.rating || 0)}{'☆'.repeat(5 - (r.rating || 0))} {r.rating}/5 · {r.ticket_id} · {r.store}</Text>
              <Text style={styles.rowTxt} numberOfLines={2}>{r.title}{r.comment ? ` — “${r.comment}”` : ''}</Text>
              <Text style={styles.rowMeta}>Rated by {r.rated_by || 'the store'} · {r.rated_ddmm} · owner {r.owner || '—'} · told {(r.told || []).join(', ') || '—'}</Text>
            </TouchableOpacity>
            {r.follow_up ? <Text style={styles.done} testID={`esc-low-done-${r.ticket_id}`}>📞 {r.follow_up.by_name} called · {r.follow_up.at_ddmm}{r.follow_up.note ? ` — ${r.follow_up.note}` : ''}</Text>
              : r.can_follow_up ? (
                <TouchableOpacity style={styles.btn} onPress={() => call(r.ticket_id)} disabled={busy === r.ticket_id} testID={`esc-low-call-${r.ticket_id}`}>
                  {busy === r.ticket_id ? <ActivityIndicator size="small" color="#fff" /> : <><Ionicons name="call" size={14} color="#fff" /><Text style={styles.btnTxt}>Called the store</Text></>}
                </TouchableOpacity>
              ) : <Text style={styles.pending} testID={`esc-low-pending-${r.ticket_id}`}>Follow-up call pending</Text>}
          </View>
        ))}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { marginTop: 14 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 2 },
  title: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary, flex: 1 },
  badge: { backgroundColor: '#B91C1C', borderRadius: 6, paddingHorizontal: 7, paddingVertical: 2 },
  badgeTxt: { color: '#fff', fontSize: 10.5, fontWeight: '800' },
  rule: { fontSize: 11.5, color: Colors.textSecondary, fontStyle: 'italic', marginBottom: 8 },
  err: { color: '#B91C1C', fontSize: 12.5 },
  empty: { fontSize: 12.5, color: Colors.textSecondary, marginBottom: 8 },
  row: { backgroundColor: '#FFF1F2', borderWidth: 1, borderColor: '#FECACA', borderRadius: 12, padding: 12, marginBottom: 8 },
  rowTitle: { fontSize: 13, fontWeight: '800', color: '#B91C1C' },
  rowTxt: { fontSize: 12.5, color: Colors.textPrimary, marginTop: 2 },
  rowMeta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 3 },
  done: { fontSize: 12, color: '#047857', fontWeight: '700', marginTop: 8 },
  pending: { fontSize: 11.5, color: Colors.textSecondary, fontStyle: 'italic', marginTop: 8 },
  btn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: '#B91C1C', borderRadius: 10, paddingVertical: 10, marginTop: 10 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
});
