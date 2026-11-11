import React, { useCallback, useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { LinearGradient } from 'expo-linear-gradient';
import { api } from '../services/api';
import Colors from '../constants/Colors';

type Tick = 'read' | 'delivered' | 'sent' | 'awaiting' | 'not_sent' | 'failed' | 'undelivered' | 'rejected';
interface Row { name: string; employee_id?: string; phone_masked?: string; scope?: string; tick: Tick; at?: string | null; error?: string | null; nudged_at?: string | null; streak?: number; on_time_days?: number; send_days?: number }
interface Board {
  day: string; report_date?: string; last_sent?: { report_date: string; sent_at?: string; sent_label?: string; sent_by?: string; send_count?: number } | null; showing_last?: boolean; next_report_date?: string; whatsapp_enabled: boolean; enabled: boolean; fire_time_uae: string; report_sent_at: string | null;
  send_count: number; sent_by?: string | null; sending: boolean; receipts_active: boolean; rows: Row[];
  summary: { total: number; read: number; delivered: number; sent: number; awaiting: number; failed: number; reached: number };
  nudge?: { enabled: boolean; fire_time_uae: string; mode: string; done: boolean; reason?: string | null; ran_at?: string | null; nudged_count: number; can_nudge: boolean;
    escalation?: { enabled: boolean; time_uae: string; ids: string[]; done: boolean; reason?: string | null; at?: string | null; unread_count: number } };
}

const TICK: Record<string, { glyph: string; color: string; label: string }> = {
  read: { glyph: '✓✓', color: '#0EA5E9', label: 'Read' },
  delivered: { glyph: '✓✓', color: '#6B7280', label: 'Delivered' },
  sent: { glyph: '✓', color: '#9CA3AF', label: 'Sent' },
  awaiting: { glyph: '⏳', color: '#D97706', label: 'Awaiting' },
  not_sent: { glyph: '—', color: '#9CA3AF', label: 'Not sent' },
  failed: { glyph: '✗', color: '#DC2626', label: 'Failed' },
  undelivered: { glyph: '✗', color: '#DC2626', label: 'Undelivered' },
  rejected: { glyph: '✗', color: '#DC2626', label: 'Rejected' },
};

const gst = (iso?: string | null) => {
  if (!iso) return '';
  try { return new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Dubai' }); } catch { return ''; }
};
const shortName = (n: string) => { const p = String(n || '').trim().split(/\s+/); return p.length > 2 ? `${p[0]} ${p[1]}` : p.join(' '); };

/** pt.268 — "Daily Sales delivery" board for leadership: who got today's
 *  WhatsApp report (✓ sent · ✓✓ delivered · blue ✓✓ read). Hides on 403;
 *  refreshes every 60 s while mounted. */
export function DeliveryTickBoardCard() {
  const [data, setData] = useState<Board | null>(null);
  const [allowed, setAllowed] = useState(true);
  const [loading, setLoading] = useState(true);
  const timer = useRef<any>(null);

  const load = useCallback(async () => {
    try {
      const r = await api.get('/sales-report/tick-board', { timeout: 20000 });
      setData(r.data);
      setAllowed(true);
    } catch (e: any) {
      if (e?.response?.status === 403) setAllowed(false);
    } finally { setLoading(false); }
  }, []);

  useEffect(() => {
    load();
    timer.current = setInterval(load, 60000);
    return () => { if (timer.current) clearInterval(timer.current); };
  }, [load]);

  if (!allowed) return null;
  if (loading) return <View style={styles.loading} testID="tick-board-loading"><ActivityIndicator color={Colors.primary} size="small" /></View>;
  if (!data || !data.whatsapp_enabled) return null;

  const sm = data.summary;
  const last = data.showing_last ? data.last_sent : null; // pt.501 — before today's send the card shows the previous report
  const sent = !!data.report_sent_at || !!last;
  const allReached = sent && sm.total > 0 && sm.reached === sm.total;
  const colors: [string, string] = !sent ? ['#334155', '#475569'] : allReached ? ['#065F46', '#047857'] : sm.failed ? ['#7F1D1D', '#B91C1C'] : ['#92400E', '#B45309'];
  const subtitle = data.sending ? 'Sending now…'
    : last ? `Sent ${last.sent_label || ''} UAE${last.sent_by ? ` by ${shortName(last.sent_by)}` : ''} · next report (sales of ${data.next_report_date}) at ${data.fire_time_uae || '—'} UAE`
    : !sent ? `Not sent yet · scheduled ${data.fire_time_uae || '—'} UAE`
      : `Sent ${gst(data.report_sent_at)} UAE${data.sent_by ? ` by ${shortName(data.sent_by)}` : ''}${data.send_count > 1 ? ` · ${data.send_count} sends` : ''}`;
  const chips: [string, number][] = [['read', sm.read], ['delivered', sm.delivered], ['sent', sm.sent], ['awaiting', sm.awaiting], ['failed', sm.failed]];

  return (
    <View style={styles.card} testID="tick-board-card">
      <LinearGradient colors={colors} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }} style={styles.headerBar}>
        <View style={styles.headerLeft}>
          <View style={styles.headerIcon}><Ionicons name="logo-whatsapp" size={18} color="#fff" /></View>
          <View style={{ flex: 1 }}>
            <Text style={styles.title} testID="tick-board-title">Daily Sales delivery · sales of {data.report_date || data.day}</Text>
            <Text style={styles.subtitle} testID="tick-board-subtitle">{subtitle}</Text>
          </View>
        </View>
        <TouchableOpacity onPress={load} testID="tick-board-refresh" style={styles.refreshBtn}>
          <Ionicons name="refresh" size={16} color="#fff" />
        </TouchableOpacity>
      </LinearGradient>

      <View style={styles.chips}>
        {chips.map(([k, n]) => {
          const t = TICK[k];
          return (
            <View key={k} style={[styles.chip, n ? { backgroundColor: t.color + '1A', borderColor: t.color + '55' } : null]} testID={`tick-board-sum-${k}`}>
              <Text style={[styles.chipGlyph, { color: n ? t.color : '#94A3B8' }]}>{t.glyph}</Text>
              <Text style={[styles.chipTxt, { color: n ? t.color : '#94A3B8' }]}>{n} {t.label.toLowerCase()}</Text>
            </View>
          );
        })}
      </View>

      <View style={styles.rows} testID="tick-board-rows">
        {data.rows.map((r, i) => {
          const t = TICK[r.tick] || TICK.sent;
          const real = r.tick === 'read' || r.tick === 'delivered';
          return (
            <View key={`${r.employee_id || r.name}-${i}`} style={[styles.row, real && { backgroundColor: t.color + '10', borderColor: t.color + '55' }]} testID={`tick-board-row-${r.employee_id || i}`}>
              <Text style={[styles.glyph, { color: t.color }]} testID={`tick-board-glyph-${r.employee_id || i}`}>{t.glyph}</Text>
              <Text style={styles.name} numberOfLines={1}>{shortName(r.name)}{r.employee_id ? <Text style={styles.eid}> #{r.employee_id}</Text> : null}</Text>
              {!!r.at && <Text style={styles.time}>{gst(r.at)}</Text>}
              {!!r.nudged_at && <Ionicons name="notifications" size={11} color="#D97706" testID={`tick-board-nudged-${r.employee_id || i}`} />}
              {data.receipts_active && (r.streak || 0) > 0 && (
                <Text style={styles.streak} testID={`tick-board-streak-${r.employee_id || i}`}>🔥{r.streak}</Text>
              )}
            </View>
          );
        })}
      </View>

      {!!data.nudge && (
        <Text style={styles.nudgeLine} testID="tick-board-nudge-line">
          <Ionicons name="notifications-outline" size={11} color="#D97706" />{' '}
          {!data.nudge.enabled ? `Read nudge off · turn on in Portal → Email Settings (${data.nudge.fire_time_uae || '19:00'} UAE)`
            : data.nudge.done && data.nudge.reason === 'receipts_inactive' ? 'Read nudge skipped today — receipts not flowing yet'
              : data.nudge.done ? `Read nudge ran ${gst(data.nudge.ran_at)} · ${data.nudge.reason || ''}`
                : data.nudge.nudged_count ? `${data.nudge.nudged_count} nudged manually · auto nudge ${data.nudge.fire_time_uae} UAE`
                  : `Read nudge at ${data.nudge.fire_time_uae} UAE for anyone still ${data.nudge.mode === 'not_delivered' ? 'undelivered' : 'unread'}`}
          {data.nudge.enabled && data.nudge.escalation?.enabled ? (
            <Text testID="tick-board-esc-note">
              {data.nudge.escalation.done && data.nudge.escalation.reason === 'all_read' ? ` · ${data.nudge.escalation.time_uae} check: everyone had read`
                : data.nudge.escalation.done && (data.nudge.escalation.reason || '').startsWith('escalated') ? ` · escalated ${data.nudge.escalation.unread_count} unread to #${data.nudge.escalation.ids.join(', #')}`
                  : ` · still-unread names → #${data.nudge.escalation.ids.join(', #')} at ${data.nudge.escalation.time_uae}`}
            </Text>
          ) : null}
        </Text>
      )}

      {!data.receipts_active && (
        <Text style={styles.note} testID="tick-board-webhook-note">
          Grey ✓ = accepted by Engati only. Real ✓✓ delivered / <Text style={{ color: '#0EA5E9', fontWeight: '700' }}>✓✓ read</Text> ticks appear once the ConnectPanels status webhook is wired (Portal → Email Settings → Daily Sales → Check recipients).
        </Text>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  loading: { backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 16, marginBottom: 12, alignItems: 'center', borderWidth: 1, borderColor: Colors.border },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, marginBottom: 12, borderWidth: 1, borderColor: Colors.border, overflow: 'hidden' },
  headerBar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 14, paddingVertical: 12 },
  headerLeft: { flexDirection: 'row', alignItems: 'center', gap: 10, flex: 1 },
  headerIcon: { width: 32, height: 32, borderRadius: 10, backgroundColor: 'rgba(255,255,255,0.18)', alignItems: 'center', justifyContent: 'center' },
  title: { color: '#fff', fontSize: 15, fontWeight: '800', letterSpacing: 0.2 },
  subtitle: { color: 'rgba(255,255,255,0.85)', fontSize: 11, marginTop: 1 },
  refreshBtn: { width: 30, height: 30, borderRadius: 15, backgroundColor: 'rgba(255,255,255,0.15)', alignItems: 'center', justifyContent: 'center' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, paddingHorizontal: 12, paddingTop: 10 },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999, borderWidth: 1, borderColor: '#E2E8F0', backgroundColor: '#F8FAFC' },
  chipGlyph: { fontSize: 11, fontWeight: '900', letterSpacing: -2 },
  chipTxt: { fontSize: 10, fontWeight: '700' },
  rows: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, padding: 12 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 9, paddingVertical: 5, borderRadius: 999, borderWidth: 1, borderColor: '#E5E7EB', backgroundColor: '#F9FAFB', maxWidth: '100%' },
  glyph: { fontSize: 13, fontWeight: '900', letterSpacing: -2, minWidth: 18 },
  name: { fontSize: 11, fontWeight: '600', color: Colors.textPrimary, maxWidth: 170 },
  eid: { fontSize: 10, color: Colors.textSecondary, fontWeight: '400' },
  time: { fontSize: 10, color: '#94A3B8' },
  streak: { fontSize: 10, fontWeight: '800', color: '#EA580C' },
  nudgeLine: { fontSize: 10, color: '#475569', paddingHorizontal: 12, paddingBottom: 8 },
  note: { fontSize: 10, color: '#92400E', backgroundColor: '#FFFBEB', paddingHorizontal: 12, paddingVertical: 7, borderTopWidth: 1, borderTopColor: '#FDE68A' },
});
