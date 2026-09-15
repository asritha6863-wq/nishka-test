import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../services/api';
import Colors from '../constants/Colors';

interface Day { day: string; status: string; read: boolean; on_time: boolean; at?: string | null }
interface Streak {
  recipient: boolean; receipts_active?: boolean; day?: string;
  today?: { sent: boolean; tick: string; read: boolean; on_time: boolean; at?: string | null };
  streak?: number; on_time_days?: number; read_days?: number; send_days?: number; pct_on_time?: number; cutoff_hhmm?: string; days?: Day[];
}

const gst = (iso?: string | null) => {
  if (!iso) return '';
  try { return new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Dubai' }); } catch { return ''; }
};

/** pt.271 — "My Daily Sales read streak": every WhatsApp recipient of the Daily
 *  Sales report sees their own on-time badge, 🔥 streak and 7-day dots. Hides for
 *  everyone else. */
export function MyReadStreakCard() {
  const [d, setD] = useState<Streak | null>(null);
  const load = useCallback(async () => {
    try { const r = await api.get('/sales-report/my-read-streak', { timeout: 20000 }); setD(r.data); } catch { setD(null); }
  }, []);
  useEffect(() => { load(); }, [load]);

  if (!d || !d.recipient) return null;
  const t = d.today || { sent: false, tick: 'not_sent', read: false, on_time: false };
  const badge = !d.receipts_active
    ? { txt: 'Read tracking starts once the WhatsApp webhook is live', color: '#92400E', bg: '#FFFBEB', icon: 'time-outline' as const }
    : !t.sent ? { txt: 'Today\'s report not sent yet', color: '#475569', bg: '#F1F5F9', icon: 'hourglass-outline' as const }
      : t.on_time ? { txt: `Read on time today ✓ ${gst(t.at)}`, color: '#065F46', bg: '#ECFDF5', icon: 'checkmark-done-circle' as const }
        : t.read ? { txt: `Read today at ${gst(t.at)} (after ${d.cutoff_hhmm || '19:00'})`, color: '#1D4ED8', bg: '#EFF6FF', icon: 'checkmark-done-outline' as const }
          : { txt: `Not opened yet — read before ${d.cutoff_hhmm || '19:00'} to keep your streak`, color: '#92400E', bg: '#FFFBEB', icon: 'alert-circle-outline' as const };
  const streak = d.streak || 0;
  const n = d.send_days || 0;

  return (
    <View style={styles.card} testID="my-read-streak-card">
      <View style={styles.head}>
        <View style={styles.iconWrap}><Ionicons name="logo-whatsapp" size={16} color="#fff" /></View>
        <Text style={styles.title}>My Daily Sales read streak</Text>
        <TouchableOpacity onPress={load} testID="my-read-streak-refresh" hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}>
          <Ionicons name="refresh" size={15} color={Colors.textSecondary} />
        </TouchableOpacity>
      </View>
      <View style={[styles.badge, { backgroundColor: badge.bg }]} testID="my-read-streak-today">
        <Ionicons name={badge.icon} size={15} color={badge.color} />
        <Text style={[styles.badgeTxt, { color: badge.color }]}>{badge.txt}</Text>
      </View>
      <View style={styles.statsRow}>
        <View style={styles.stat} testID="my-read-streak-streak">
          <Text style={[styles.statVal, streak >= 3 && { color: '#EA580C' }]}>{streak >= 3 ? '🔥 ' : ''}{streak}</Text>
          <Text style={styles.statLbl}>day streak</Text>
        </View>
        <View style={styles.stat} testID="my-read-streak-week">
          <Text style={styles.statVal}>{d.on_time_days || 0}/{n}</Text>
          <Text style={styles.statLbl}>on time this week</Text>
        </View>
        <View style={styles.stat} testID="my-read-streak-pct">
          <Text style={[styles.statVal, { color: (d.pct_on_time || 0) >= 80 ? '#15803D' : (d.pct_on_time || 0) >= 50 ? '#B45309' : '#B91C1C' }]}>{d.pct_on_time || 0}%</Text>
          <Text style={styles.statLbl}>on-time rate</Text>
        </View>
        <View style={styles.dots} testID="my-read-streak-dots">
          {(d.days || []).map((x, i) => (
            <View key={i} style={[styles.dot, { backgroundColor: x.on_time ? '#22C55E' : x.read ? '#93C5FD' : '#E5E7EB' }]} />
          ))}
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12, marginBottom: 12 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 8 },
  iconWrap: { width: 26, height: 26, borderRadius: 8, backgroundColor: '#0F766E', alignItems: 'center', justifyContent: 'center' },
  title: { flex: 1, fontSize: 13, fontWeight: '800', color: Colors.textPrimary, letterSpacing: 0.2 },
  badge: { flexDirection: 'row', alignItems: 'center', gap: 6, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 7 },
  badgeTxt: { fontSize: 12, fontWeight: '600', flex: 1 },
  statsRow: { flexDirection: 'row', alignItems: 'center', gap: 14, marginTop: 10, flexWrap: 'wrap' },
  stat: { alignItems: 'flex-start' },
  statVal: { fontSize: 16, fontWeight: '800', color: Colors.textPrimary },
  statLbl: { fontSize: 9, color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.4 },
  dots: { flexDirection: 'row', gap: 4, marginLeft: 'auto' },
  dot: { width: 10, height: 10, borderRadius: 5 },
});
