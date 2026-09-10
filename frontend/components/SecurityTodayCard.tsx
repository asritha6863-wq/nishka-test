import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { LinearGradient } from 'expo-linear-gradient';
import { useRouter } from 'expo-router';
import { api } from '../services/api';
import Colors from '../constants/Colors';

interface Today {
  blocked_24h: number; blocked_people_24h: number; new_devices_24h: number; geo_flags_24h: number;
  outside_uae_24h: number; locks_24h: number; locks_now: number; screenshots_24h: number; logins_24h: number;
  recent: { kind: 'blocked' | 'device' | 'geo' | 'lock'; at: string; who: string; employee_id: string; text: string }[];
}

const fmtTime = (iso: string) => {
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '';
  const p = (n: number) => String(n).padStart(2, '0');
  return `${p(d.getDate())}/${p(d.getMonth() + 1)} ${p(d.getHours())}:${p(d.getMinutes())}`;
};

const KIND: Record<string, { icon: any; color: string; label: string }> = {
  blocked: { icon: 'hand-left', color: '#DC2626', label: 'Blocked' },
  device: { icon: 'phone-portrait', color: '#0284C7', label: 'New device' },
  geo: { icon: 'location', color: '#0F766E', label: 'Location' },
  lock: { icon: 'lock-closed', color: '#B45309', label: 'Auto-lock' },
};

/** "Security today" — 24h at-a-glance for admins / leadership (hidden when the
 *  server says the viewer isn't allowed). Tap to expand the latest events. */
export function SecurityTodayCard() {
  const router = useRouter();
  const [data, setData] = useState<Today | null>(null);
  const [allowed, setAllowed] = useState(true);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const openList = (kind: string) => router.push({ pathname: '/security-events', params: { kind } } as any);

  const load = useCallback(async () => {
    try {
      const r = await api.get('/security/today', { timeout: 20000 });
      setData(r.data);
      setAllowed(true);
    } catch (e: any) {
      if (e?.response?.status === 403) setAllowed(false);
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { load(); }, [load]);

  if (!allowed) return null;
  if (loading) {
    return <View style={styles.loading} testID="security-today-loading"><ActivityIndicator color={Colors.primary} size="small" /></View>;
  }
  if (!data) return null;

  const quiet = !data.blocked_24h && !data.new_devices_24h && !data.geo_flags_24h && !data.locks_24h && !data.locks_now;
  const tiles = [
    { k: 'blocked', v: data.blocked_24h, l: 'Blocked', sub: data.blocked_people_24h ? `${data.blocked_people_24h} people` : 'attempts', color: '#DC2626', testid: 'security-today-blocked' },
    { k: 'device', v: data.new_devices_24h, l: 'New devices', sub: 'sign-ins', color: '#0284C7', testid: 'security-today-devices' },
    { k: 'geo', v: data.geo_flags_24h, l: 'Location', sub: data.outside_uae_24h ? `${data.outside_uae_24h} outside UAE` : 'flags', color: '#0F766E', testid: 'security-today-geo' },
    { k: 'lock', v: data.locks_now || data.locks_24h, l: data.locks_now ? 'Locked now' : 'Auto-locks', sub: data.locks_now ? `${data.locks_24h} today` : 'today', color: '#B45309', testid: 'security-today-locks' },
  ];

  return (
    <View style={styles.card} testID="security-today-card">
      <LinearGradient colors={quiet ? ['#065F46', '#047857'] : ['#7F1D1D', '#B91C1C']} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }} style={styles.headerBar}>
        <View style={styles.headerLeft}>
          <View style={styles.headerIcon}><Ionicons name="shield-checkmark" size={18} color="#fff" /></View>
          <View>
            <Text style={styles.title}>Security today</Text>
            <Text style={styles.subtitle}>{quiet ? 'All quiet · ' : ''}{data.logins_24h} sign-ins · {data.screenshots_24h} screenshot attempts · last 24h</Text>
          </View>
        </View>
        <TouchableOpacity onPress={load} testID="security-today-refresh" style={styles.refreshBtn}>
          <Ionicons name="refresh" size={16} color="#fff" />
        </TouchableOpacity>
      </LinearGradient>

      <View style={styles.tiles}>
        {tiles.map((t) => (
          <TouchableOpacity key={t.k} onPress={() => openList(t.k)} activeOpacity={0.7}
            style={[styles.tile, t.v ? { borderTopColor: t.color } : { borderTopColor: '#D1D5DB' }]} testID={t.testid}>
            <Text style={[styles.tileValue, t.v ? { color: t.color } : { color: '#9CA3AF' }]}>{t.v}</Text>
            <Text style={styles.tileLabel}>{t.l}</Text>
            <Text style={styles.tileSub}>{t.sub}</Text>
            <Ionicons name="chevron-forward" size={11} color="#9CA3AF" style={styles.tileChevron} />
          </TouchableOpacity>
        ))}
      </View>

      {data.recent.length > 0 && (
        <>
          <TouchableOpacity style={styles.toggle} onPress={() => setOpen((o) => !o)} testID="security-today-toggle">
            <Text style={styles.toggleText}>{open ? 'Hide latest events' : `Show latest ${data.recent.length} events`}</Text>
            <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={14} color={Colors.primary} />
          </TouchableOpacity>
          {open && data.recent.map((r, i) => {
            const k = KIND[r.kind] || KIND.blocked;
            return (
              <TouchableOpacity key={`${r.at}-${i}`} style={styles.eventRow} onPress={() => openList(r.kind)} activeOpacity={0.7} testID={`security-today-event-${i}`}>
                <View style={[styles.eventIcon, { backgroundColor: k.color + '1A' }]}><Ionicons name={k.icon} size={13} color={k.color} /></View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.eventWho}><Text style={{ color: k.color, fontWeight: '800' }}>{k.label}</Text> · {r.who} <Text style={styles.eventId}>{r.employee_id}</Text></Text>
                  <Text style={styles.eventText}>{r.text}</Text>
                </View>
                <Text style={styles.eventTime}>{fmtTime(r.at)}</Text>
              </TouchableOpacity>
            );
          })}
          <Text style={styles.hint}>Tap a tile or event for the full list</Text>
        </>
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
  tiles: { flexDirection: 'row', gap: 8, padding: 12 },
  tile: { flex: 1, backgroundColor: '#F9FAFB', borderRadius: 10, paddingVertical: 10, paddingHorizontal: 6, alignItems: 'center', borderTopWidth: 3 },
  tileValue: { fontSize: 22, fontWeight: '800' },
  tileLabel: { fontSize: 11, fontWeight: '700', color: Colors.textPrimary, marginTop: 2 },
  tileSub: { fontSize: 10, color: Colors.textSecondary, marginTop: 1 },
  tileChevron: { position: 'absolute', top: 6, right: 5 },
  toggle: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, paddingVertical: 8, borderTopWidth: 1, borderTopColor: Colors.border },
  toggleText: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  eventRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 14, paddingVertical: 8, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  eventIcon: { width: 26, height: 26, borderRadius: 8, alignItems: 'center', justifyContent: 'center' },
  eventWho: { fontSize: 12, color: Colors.textPrimary, fontWeight: '600' },
  eventId: { fontSize: 11, color: Colors.textSecondary, fontWeight: '400' },
  eventText: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  eventTime: { fontSize: 10, color: Colors.textSecondary },
  hint: { fontSize: 10, color: Colors.textSecondary, textAlign: 'center', paddingVertical: 8 },
});
