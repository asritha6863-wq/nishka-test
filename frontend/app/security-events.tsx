import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../services/api';
import { confirmDialog, showAlert } from '../utils/dialog';
import Colors from '../constants/Colors';

type Kind = 'blocked' | 'device' | 'geo' | 'lock';
const META: Record<Kind, { title: string; icon: any; color: string; blurb: string }> = {
  blocked: { title: 'Blocked attempts', icon: 'hand-left', color: '#DC2626', blurb: 'Requests refused because the caller tried to act as another user. Every one was blocked.' },
  device: { title: 'New devices', icon: 'phone-portrait', color: '#0284C7', blurb: 'Sign-ins from a phone or browser the account had never used. The owner was nudged on WhatsApp.' },
  geo: { title: 'Location flags', icon: 'location', color: '#0F766E', blurb: 'Sign-ins from outside the UAE or from a new city. Declared travel (HR) does not flag.' },
  lock: { title: 'Auto-locks', icon: 'lock-closed', color: '#B45309', blurb: 'Accounts locked after repeated impersonation attempts. HR was notified.' },
};
const RANGES = [{ d: 1, l: '24h' }, { d: 7, l: '7 days' }, { d: 30, l: '30 days' }];

const fmt = (iso?: string) => {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '';
  const p = (n: number) => String(n).padStart(2, '0');
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`;
};

export default function SecurityEvents() {
  const router = useRouter();
  const params = useLocalSearchParams<{ kind?: string }>();
  const kind: Kind = (['blocked', 'device', 'geo', 'lock'].includes(String(params.kind)) ? params.kind : 'blocked') as Kind;
  const m = META[kind];
  const [days, setDays] = useState(1);
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [busy, setBusy] = useState('');

  const load = useCallback(async () => {
    try {
      const r = await api.get('/security/events', { params: { kind, days, limit: 300 }, timeout: 25000 });
      setData(r.data);
    } catch (e: any) {
      setData({ items: [], error: e?.response?.data?.detail || 'Could not load events' });
    } finally { setLoading(false); setRefreshing(false); }
  }, [kind, days]);

  useEffect(() => { setLoading(true); load(); }, [load]);

  const unlock = async (eid: string, name: string) => {
    const ok = await confirmDialog('Unlock account?', `${name} (${eid}) will be able to sign in again immediately.`, 'Unlock');
    if (!ok) return;
    setBusy(eid);
    try { await api.post(`/unlock-account/${eid}`); showAlert('Unlocked', `${name} can sign in again.`); await load(); }
    catch (e: any) { showAlert('Error', e?.response?.data?.detail || 'Could not unlock'); }
    finally { setBusy(''); }
  };

  const items: any[] = data?.items || [];
  const locks: any[] = data?.current_locks || [];

  return (
    <SafeAreaView style={styles.container} testID="security-events-screen">
      <View style={[styles.headerBar, { borderBottomColor: m.color }]}>
        <TouchableOpacity onPress={() => router.back()} testID="se-back-btn" style={styles.backBtn}>
          <Text style={styles.backText}>{'‹ Back'}</Text>
        </TouchableOpacity>
        <View style={styles.headerCenter}>
          <Ionicons name={m.icon} size={16} color={m.color} />
          <Text style={styles.headerTitle} testID="se-title">{m.title}</Text>
        </View>
        <View style={{ width: 56 }} />
      </View>

      <View style={styles.rangeRow}>
        {RANGES.map((r) => (
          <TouchableOpacity key={r.d} onPress={() => setDays(r.d)} testID={`se-range-${r.d}`}
            style={[styles.chip, days === r.d && { backgroundColor: m.color, borderColor: m.color }]}>
            <Text style={[styles.chipText, days === r.d && { color: '#fff' }]}>{r.l}</Text>
          </TouchableOpacity>
        ))}
        <Text style={styles.count} testID="se-count">{loading ? '' : `${items.length} event${items.length === 1 ? '' : 's'}`}</Text>
      </View>

      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ padding: 16, paddingBottom: 40 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} tintColor={Colors.primary} colors={[Colors.primary]} />}>
        <Text style={styles.blurb}>{m.blurb}</Text>

        {kind === 'lock' && locks.length > 0 && (
          <View style={styles.lockBox} testID="se-current-locks">
            <Text style={styles.lockBoxTitle}>Locked right now</Text>
            {locks.map((u, i) => (
              <View key={u.employee_id} style={styles.lockRow} testID={`se-lock-${i}`}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.who}>{u.name || u.employee_id} <Text style={styles.id}>{u.employee_id}</Text></Text>
                  <Text style={styles.sub}>{u.lock_attempt_count || '?'} blocked attempts · until {fmt(u.locked_until)}</Text>
                </View>
                {data?.can_unlock && (
                  <TouchableOpacity style={[styles.unlockBtn, busy === u.employee_id && { opacity: 0.5 }]} disabled={!!busy}
                    onPress={() => unlock(u.employee_id, u.name || u.employee_id)} testID={`se-unlock-${u.employee_id}`}>
                    <Ionicons name="lock-open-outline" size={13} color="#fff" />
                    <Text style={styles.unlockText}>Unlock</Text>
                  </TouchableOpacity>
                )}
              </View>
            ))}
          </View>
        )}

        {loading ? (
          <View style={styles.center}><ActivityIndicator color={m.color} /></View>
        ) : data?.error ? (
          <View style={styles.empty} testID="se-error"><Text style={styles.emptyText}>{data.error}</Text></View>
        ) : items.length === 0 ? (
          <View style={styles.empty} testID="se-empty">
            <Ionicons name="checkmark-circle" size={28} color="#16A34A" />
            <Text style={styles.emptyText}>Nothing in the last {days === 1 ? '24 hours' : `${days} days`}.</Text>
          </View>
        ) : items.map((it, i) => (
          <View key={`${it.at}-${i}`} style={styles.row} testID={`se-item-${i}`}>
            <View style={[styles.rowIcon, { backgroundColor: m.color + '1A' }]}>
              <Ionicons name={kind === 'geo' && it.flag === 'outside_uae' ? 'airplane' : m.icon} size={15} color={m.color} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.who}>{it.who} <Text style={styles.id}>{it.employee_id}</Text>{it.role ? <Text style={styles.id}> · {it.role}</Text> : null}</Text>
              <Text style={styles.text}>{it.text}</Text>
              {!!it.sub && <Text style={styles.sub}>{it.sub}</Text>}
              {!!it.meta && <Text style={styles.meta}>{it.meta}</Text>}
            </View>
            <Text style={styles.time}>{fmt(it.at)}</Text>
          </View>
        ))}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  headerBar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingVertical: 14, backgroundColor: Colors.cardBackground, borderBottomWidth: 2 },
  backBtn: { width: 56 },
  backText: { fontSize: 16, color: Colors.primary, fontWeight: '600' },
  headerCenter: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  headerTitle: { fontSize: 17, fontWeight: '700', color: Colors.textPrimary },
  rangeRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 16, paddingVertical: 10, backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border },
  chip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  chipText: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary },
  count: { marginLeft: 'auto', fontSize: 12, color: Colors.textSecondary, fontWeight: '600' },
  blurb: { fontSize: 12, color: Colors.textSecondary, lineHeight: 17, marginBottom: 14 },
  center: { paddingVertical: 40, alignItems: 'center' },
  empty: { alignItems: 'center', gap: 8, padding: 28, backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border },
  emptyText: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center' },
  row: { flexDirection: 'row', alignItems: 'flex-start', gap: 10, backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 12, marginBottom: 8, borderWidth: 1, borderColor: Colors.border },
  rowIcon: { width: 32, height: 32, borderRadius: 10, alignItems: 'center', justifyContent: 'center', marginTop: 2 },
  who: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  id: { fontSize: 11, color: Colors.textSecondary, fontWeight: '400' },
  text: { fontSize: 13, color: Colors.textPrimary, marginTop: 2 },
  sub: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
  meta: { fontSize: 10, color: '#9CA3AF', marginTop: 2 },
  time: { fontSize: 10, color: Colors.textSecondary, marginTop: 3 },
  lockBox: { backgroundColor: '#FFF7ED', borderColor: '#FDBA74', borderWidth: 1, borderRadius: 12, padding: 12, marginBottom: 14 },
  lockBoxTitle: { fontSize: 12, fontWeight: '800', color: '#9A3412', marginBottom: 6, letterSpacing: 0.3 },
  lockRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 8, borderTopWidth: 1, borderTopColor: '#FED7AA' },
  unlockBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#16A34A', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 8 },
  unlockText: { color: '#fff', fontSize: 12, fontWeight: '700' },
});
