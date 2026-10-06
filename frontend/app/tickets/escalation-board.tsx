import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { Board, BoardTicketRow, shortName } from '../../components/home/EscalationBoardCard';
import { ScorecardPanel } from '../../components/tickets/ScorecardPanel';
import { LowRatingsList } from '../../components/tickets/LowRatingsList';

/* pt.325 — full escalation board: every open emergency / escalated ticket, who was informed and when, reply nudges, recent closures. */
export default function EscalationBoardScreen() {
  const router = useRouter();
  const [data, setData] = useState<Board | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const r = await api.get('/tickets/escalation/board', { timeout: 20000 });
      setData(r.data); setError('');
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Could not load the board');
    } finally { setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const c = data?.counts || {};
  const tiles: [string, number, string][] = [['Open', c.open || 0, '#1F2937'], ['Emergency', c.emergency || 0, '#B91C1C'], ['Overdue', c.overdue || 0, '#7F1D1D'], ['Level 2', c.level_2 || 0, '#9A3412'], ['Level 3', c.level_3 || 0, '#7C2D12'], ['Silent 4 h+', c.silent || 0, '#B45309'], ['SLA breached', c.sla_breached || 0, '#92400E']];
  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.back} testID="esc-board-back"><Ionicons name="arrow-back" size={22} color={Colors.text} /></TouchableOpacity>
        <View style={{ flex: 1 }}>
          <Text style={styles.h1}>Escalation board</Text>
          <Text style={styles.h2} numberOfLines={2}>{data?.rule || 'Emergency and escalated helpdesk tickets'}</Text>
        </View>
        <TouchableOpacity onPress={() => router.push('/tickets/pm-register')} style={styles.pmBtn} testID="esc-board-pm-register"><Ionicons name="card-outline" size={15} color="#fff" /><Text style={styles.pmBtnTxt}>PM register</Text></TouchableOpacity>
      </View>
      <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 60 }} refreshControl={<RefreshControl refreshing={loading} onRefresh={load} />}>
        {loading && !data ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} /> : error ? (
          <Text style={styles.error} testID="esc-board-error">{error}</Text>
        ) : data && (
          <>
            <View style={styles.tiles} testID="esc-board-tiles">
              {tiles.map(([label, n, color]) => (
                <View key={label} style={[styles.tile, n ? { borderColor: color + '66' } : null]} testID={`esc-board-tile-${label.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`}>
                  <Text style={[styles.tileN, { color: n ? color : '#9CA3AF' }]}>{n}</Text>
                  <Text style={styles.tileL}>{label}</Text>
                </View>
              ))}
            </View>
            <Text style={styles.section}>Open now · {data.tickets.length}</Text>
            {data.tickets.length === 0 ? <Text style={styles.empty} testID="esc-board-full-empty">No emergency, escalated or SLA-breached tickets open right now.</Text>
              : data.tickets.map((r) => (
                <View key={r.ticket_id} style={{ marginBottom: 8 }}>
                  <BoardTicketRow r={r} onPress={() => router.push(`/tickets/${r.ticket_id}`)} />
                  {!!r.plan?.sentence && <Text style={styles.plan} testID={`esc-board-plan-${r.ticket_id}`}>{r.plan.sentence}</Text>}
                </View>
              ))}
            <Text style={styles.section}>Closed in the last 7 days · {data.recent_closed.length}</Text>
            {data.recent_closed.length === 0 ? <Text style={styles.empty}>Nothing closed yet.</Text>
              : data.recent_closed.map((r) => (
                <TouchableOpacity key={r.ticket_id} style={styles.closedRow} onPress={() => router.push(`/tickets/${r.ticket_id}`)} testID={`esc-board-closed-${r.ticket_id}`}>
                  <Ionicons name="checkmark-done-circle" size={16} color="#059669" />
                  <Text style={styles.closedTxt} numberOfLines={2}>{r.ticket_id} · {r.title} · {shortName(r.assigned_to_name)}{r.escalation_level > 1 ? ` · reached L${r.escalation_level}` : ''}{r.emergency ? ' · emergency' : ''}</Text>
                </TouchableOpacity>
              ))}
            {/* pt.331 — low ratings + one-tap follow-up */}
            <LowRatingsList />
            {/* pt.329 — monthly store scorecard with month-on-month trend */}
            <ScorecardPanel />
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: '#FAF7F7' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 12, paddingVertical: 10, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: '#F1E8E8' },
  back: { padding: 6 },
  pmBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#7F1D1D', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8 },
  pmBtnTxt: { color: '#fff', fontWeight: '800', fontSize: 12 },
  h1: { fontSize: 18, fontWeight: '800', color: Colors.text },
  h2: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
  tiles: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 14 },
  tile: { width: '31%', flexGrow: 1, backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#F1E8E8', paddingVertical: 10, alignItems: 'center' },
  tileN: { fontSize: 20, fontWeight: '800' },
  tileL: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
  section: { fontSize: 13, fontWeight: '800', color: Colors.text, marginTop: 8, marginBottom: 8 },
  empty: { fontSize: 12.5, color: Colors.textSecondary, marginBottom: 12 },
  plan: { fontSize: 11.5, color: '#1D4ED8', marginTop: 4, marginLeft: 4 },
  closedRow: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#fff', borderRadius: 10, borderWidth: 1, borderColor: '#F1E8E8', padding: 10, marginBottom: 6 },
  closedTxt: { flex: 1, fontSize: 12, color: Colors.textSecondary },
  error: { color: '#B91C1C', fontSize: 13, marginTop: 30, textAlign: 'center' },
});
