import React, { useCallback, useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { LinearGradient } from 'expo-linear-gradient';
import { useRouter } from 'expo-router';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';

export type BoardRow = {
  ticket_id: string; title: string; store?: string; type_name?: string; status: string; priority: string;
  emergency: boolean; emergency_due_ddmm?: string; overdue: boolean; assigned_to_name?: string; created_by_name?: string;
  days_open?: number | null; escalation_level: number; silent_hours?: number | null; sla?: { breached: boolean; hours_over: number; due_ddmm: string; cc_name?: string | null } | null;
  informed: { level: number; name?: string; ddmm?: string; via?: string }[];
  nudges: { n: number; ddmm?: string; to?: string }[];
  plan?: { sentence: string } | null;
};
export type Board = { as_of: string; counts: Record<string, number>; tickets: BoardRow[]; recent_closed: BoardRow[]; rule: string };

export const shortName = (n?: string) => (n || '').split(' ').slice(0, 2).join(' ');

export function BoardTicketRow({ r, onPress }: { r: BoardRow; onPress: () => void }) {
  return (
    <TouchableOpacity style={[styles.row, r.overdue && styles.rowOverdue]} onPress={onPress} testID={`esc-board-row-${r.ticket_id}`}>
      <View style={styles.rowTop}>
        <Text style={styles.rowId}>{r.ticket_id}</Text>
        {r.emergency && <View style={[styles.chip, { backgroundColor: '#B91C1C' }]} testID={`esc-board-em-${r.ticket_id}`}><Text style={styles.chipTxt}>{r.overdue ? 'EMERGENCY · OVERDUE' : `EMERGENCY · by ${r.emergency_due_ddmm}`}</Text></View>}
        {r.escalation_level > 1 && <View style={[styles.chip, { backgroundColor: '#7C2D12' }]} testID={`esc-board-lvl-${r.ticket_id}`}><Text style={styles.chipTxt}>LEVEL {r.escalation_level}</Text></View>}
        {(r.silent_hours || 0) >= 4 && <View style={[styles.chip, { backgroundColor: '#B45309' }]}><Text style={styles.chipTxt}>SILENT {Math.floor(r.silent_hours || 0)} h</Text></View>}
        {!!r.sla?.breached && <View style={[styles.chip, { backgroundColor: '#92400E' }]} testID={`esc-board-sla-${r.ticket_id}`}><Text style={styles.chipTxt}>SLA BREACHED · {r.sla.hours_over} h over{r.sla.cc_name ? ` · ${String(r.sla.cc_name).split(' ')[0]} copied` : ''}</Text></View>}
      </View>
      <Text style={styles.rowTitle} numberOfLines={1}>{r.title}</Text>
      <Text style={styles.rowMeta} numberOfLines={1}>{r.store} · {r.type_name} · {shortName(r.assigned_to_name) || 'unassigned'}{r.days_open != null ? ` · day ${r.days_open + 1}` : ''}</Text>
      {r.informed.map((h) => (
        <Text key={h.level} style={styles.rowInformed} numberOfLines={1} testID={`esc-board-informed-${r.ticket_id}-${h.level}`}>
          <Ionicons name="arrow-up-circle" size={11} color="#9A3412" /> L{h.level} {shortName(h.name)} informed {h.ddmm}{h.via ? ` · ${h.via}` : ''}
        </Text>
      ))}
      {r.nudges.length > 0 && (
        <Text style={styles.rowNudge} numberOfLines={1} testID={`esc-board-nudges-${r.ticket_id}`}>
          <Ionicons name="alarm" size={11} color="#B45309" /> {r.nudges.length} reply nudge{r.nudges.length > 1 ? 's' : ''} · last {r.nudges[r.nudges.length - 1].ddmm} → {r.nudges[r.nudges.length - 1].to}
        </Text>
      )}
    </TouchableOpacity>
  );
}

/* pt.325 — live board of emergency + escalated helpdesk tickets (IT team, routing contacts, directors, COO/MD). Hides on 403. */
export function EscalationBoardCard() {
  const router = useRouter();
  const [data, setData] = useState<Board | null>(null);
  const [allowed, setAllowed] = useState(true);
  const [loading, setLoading] = useState(true);
  const timer = useRef<any>(null);

  const load = useCallback(async () => {
    try {
      const r = await api.get('/tickets/escalation/board', { timeout: 20000 });
      setData(r.data);
      setAllowed(true);
    } catch (e: any) {
      if (e?.response?.status === 403) setAllowed(false);
    } finally { setLoading(false); }
  }, []);

  useEffect(() => {
    load();
    timer.current = setInterval(load, 120000);
    return () => { if (timer.current) clearInterval(timer.current); };
  }, [load]);

  if (!allowed) return null;
  if (loading) return <View style={styles.loading} testID="esc-board-loading"><ActivityIndicator color={Colors.primary} size="small" /></View>;
  if (!data) return null;
  const c = data.counts;
  const colors: [string, string] = c.overdue ? ['#7F1D1D', '#B91C1C'] : c.open ? ['#9A3412', '#C2410C'] : ['#065F46', '#047857'];
  const subtitle = c.open ? `${c.emergency} emergency · ${c.level_2 + c.level_3} escalated${c.overdue ? ` · ${c.overdue} overdue` : ''}${c.silent ? ` · ${c.silent} silent` : ''}${c.sla_breached ? ` · ${c.sla_breached} past SLA` : ''}` : `All clear · ${c.closed_7d} closed in the last 7 days`;
  const rows = data.tickets.slice(0, 4);
  return (
    <View style={styles.card} testID="esc-board-card">
      <LinearGradient colors={colors} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }} style={styles.headerBar}>
        <View style={styles.headerLeft}>
          <View style={styles.headerIcon}><Ionicons name="flame" size={18} color="#fff" /></View>
          <View style={{ flex: 1 }}>
            <Text style={styles.title}>Escalation board</Text>
            <Text style={styles.subtitle} testID="esc-board-subtitle">{subtitle}</Text>
          </View>
        </View>
        <TouchableOpacity onPress={load} testID="esc-board-refresh" style={styles.refreshBtn}><Ionicons name="refresh" size={16} color="#fff" /></TouchableOpacity>
      </LinearGradient>
      <View style={styles.body}>
        {rows.length === 0 ? (
          <Text style={styles.empty} testID="esc-board-empty">No emergency, escalated or SLA-breached tickets open right now.</Text>
        ) : rows.map((r) => <BoardTicketRow key={r.ticket_id} r={r} onPress={() => router.push(`/tickets/${r.ticket_id}`)} />)}
        <TouchableOpacity style={styles.more} onPress={() => router.push('/tickets/escalation-board')} testID="esc-board-open">
          <Text style={styles.moreTxt}>Open full board{data.tickets.length > rows.length ? ` · ${data.tickets.length - rows.length} more` : ''}</Text>
          <Ionicons name="chevron-forward" size={14} color={Colors.primary} />
        </TouchableOpacity>
        <TouchableOpacity style={styles.more} onPress={() => router.push('/tickets/pm-register')} testID="esc-board-pm-register-link">
          <Text style={styles.moreTxt}>Payment-mode corrections register</Text>
          <Ionicons name="chevron-forward" size={14} color={Colors.primary} />
        </TouchableOpacity>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  loading: { paddingVertical: 10, alignItems: 'center' },
  card: { backgroundColor: '#fff', borderRadius: 16, overflow: 'hidden', borderWidth: 1, borderColor: '#F1E8E8', shadowColor: '#000', shadowOpacity: 0.05, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 2 },
  headerBar: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 14, paddingVertical: 12, gap: 10 },
  headerLeft: { flexDirection: 'row', alignItems: 'center', gap: 10, flex: 1 },
  headerIcon: { width: 34, height: 34, borderRadius: 17, backgroundColor: 'rgba(255,255,255,0.18)', alignItems: 'center', justifyContent: 'center' },
  title: { color: '#fff', fontSize: 14, fontWeight: '800' },
  subtitle: { color: 'rgba(255,255,255,0.85)', fontSize: 11.5, marginTop: 2 },
  refreshBtn: { width: 30, height: 30, borderRadius: 15, backgroundColor: 'rgba(255,255,255,0.18)', alignItems: 'center', justifyContent: 'center' },
  body: { padding: 12, gap: 8 },
  empty: { fontSize: 12.5, color: Colors.textSecondary, paddingVertical: 6 },
  row: { borderWidth: 1, borderColor: '#F3E8E8', borderRadius: 12, padding: 10, gap: 3, backgroundColor: '#FFFBFB' },
  rowOverdue: { borderColor: '#FCA5A5', backgroundColor: '#FEF2F2' },
  rowTop: { flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' },
  rowId: { fontSize: 12, fontWeight: '800', color: Colors.text },
  chip: { paddingHorizontal: 7, paddingVertical: 2, borderRadius: 6 },
  chipTxt: { color: '#fff', fontSize: 9.5, fontWeight: '800', letterSpacing: 0.3 },
  rowTitle: { fontSize: 13, fontWeight: '600', color: Colors.text },
  rowMeta: { fontSize: 11.5, color: Colors.textSecondary },
  rowInformed: { fontSize: 11.5, color: '#9A3412' },
  rowNudge: { fontSize: 11.5, color: '#B45309' },
  more: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 4, paddingTop: 4 },
  moreTxt: { fontSize: 12.5, fontWeight: '700', color: Colors.primary },
});
