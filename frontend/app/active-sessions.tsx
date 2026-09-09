import React, { useState, useCallback, useEffect } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { sessionAPI } from '../services/api';
import { confirmDialog, showAlert } from '../utils/dialog';
import Colors from '../constants/Colors';

function fmtDMYHM(iso?: string): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '—';
  const p = (n: number) => String(n).padStart(2, '0');
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

function viaLabel(v?: string): string {
  return v === 'otp' ? 'WhatsApp OTP' : v === 'biometric' ? 'Face ID / Fingerprint' : v === 'password-change' ? 'Password change' : 'Password';
}

const PlatformIcon = ({ platform }: { platform?: string }) => {
  const p = (platform || '').toLowerCase();
  const name: any = p === 'ios' || p === 'android' ? 'phone-portrait-outline' : p === 'web' ? 'globe-outline' : 'desktop-outline';
  return <Ionicons name={name} size={20} color={Colors.primary} />;
};

export default function ActiveSessions() {
  const router = useRouter();
  const [rows, setRows] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [busy, setBusy] = useState<string>('');

  const load = useCallback(async () => {
    try {
      const r = await sessionAPI.list();
      setRows(r.data?.sessions || []);
    } catch { setRows([]); } finally { setLoading(false); setRefreshing(false); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const others = rows.filter((s) => !s.current);

  const signOutOne = async (s: any) => {
    const ok = await confirmDialog('Sign out this device?', `"${s.device_label || 'This session'}" will be signed out immediately and will need a password to sign in again.`, 'Sign out');
    if (!ok) return;
    setBusy(s.sid);
    try { await sessionAPI.revoke(s.sid); await load(); }
    catch (e: any) { showAlert('Error', e?.response?.data?.detail || 'Could not sign out that device.'); }
    finally { setBusy(''); }
  };

  const signOutOthers = async () => {
    const ok = await confirmDialog('Sign out all other devices?', `${others.length} other sign-in(s) will be ended. This device stays signed in.`, 'Sign out others');
    if (!ok) return;
    setBusy('others');
    try { const r = await sessionAPI.revokeOthers(); showAlert('Done', `Signed out ${r.data?.revoked ?? others.length} other device(s).`); await load(); }
    catch (e: any) { showAlert('Error', e?.response?.data?.detail || 'Could not sign out other devices.'); }
    finally { setBusy(''); }
  };

  return (
    <SafeAreaView style={styles.container} testID="active-sessions-screen">
      <View style={styles.headerBar}>
        <TouchableOpacity onPress={() => router.back()} testID="as-back-btn" style={styles.backBtn}>
          <Text style={styles.backText}>{'‹ Back'}</Text>
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Active Sessions</Text>
        <View style={{ width: 56 }} />
      </View>

      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ padding: 20 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} tintColor={Colors.primary} colors={[Colors.primary]} />}>
        <Text style={styles.intro}>
          Every place you are currently signed in to Nishka One. Don't recognise one? Sign it out — it will need your password to get back in.
        </Text>

        {loading ? (
          <View style={styles.center}><ActivityIndicator color={Colors.primary} /></View>
        ) : rows.length === 0 ? (
          <View style={styles.emptyCard} testID="as-empty"><Text style={styles.emptyText}>No active sessions found.</Text></View>
        ) : rows.map((s, i) => (
          <View key={s.sid || i} style={[styles.card, s.current && styles.cardCurrent]} testID={`as-session-${i}`}>
            <View style={styles.iconWrap}><PlatformIcon platform={s.platform} /></View>
            <View style={{ flex: 1, paddingRight: 10 }}>
              <View style={styles.nameRow}>
                <Text style={styles.devName} testID={`as-session-label-${i}`}>{s.device_label || 'Unknown device'}</Text>
                {s.current && (
                  <View style={styles.thisBadge} testID={`as-this-device-${i}`}>
                    <Ionicons name="shield-checkmark" size={11} color={Colors.primary} />
                    <Text style={styles.thisBadgeText}>This device</Text>
                  </View>
                )}
              </View>
              <Text style={styles.meta}>Signed in {fmtDMYHM(s.created_at)} · {viaLabel(s.via)}</Text>
              <Text style={styles.meta}>Last active {fmtDMYHM(s.last_seen_at)}{s.ip ? ` · IP ${s.ip}` : ''}</Text>
            </View>
            {!s.current && (
              <TouchableOpacity style={[styles.outBtn, busy === s.sid && { opacity: 0.5 }]} disabled={!!busy}
                onPress={() => signOutOne(s)} testID={`as-signout-${i}`}>
                <Ionicons name="log-out-outline" size={14} color={Colors.error} />
                <Text style={styles.outText}>{busy === s.sid ? '...' : 'Sign out'}</Text>
              </TouchableOpacity>
            )}
          </View>
        ))}

        {others.length > 0 && (
          <TouchableOpacity style={[styles.allBtn, busy === 'others' && { opacity: 0.6 }]} disabled={!!busy}
            onPress={signOutOthers} testID="as-signout-others-btn">
            <Ionicons name="log-out-outline" size={16} color="#fff" />
            <Text style={styles.allBtnText}>Sign out all other devices ({others.length})</Text>
          </TouchableOpacity>
        )}
        <View style={{ height: 40 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  headerBar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingVertical: 14, backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border },
  backBtn: { width: 56 },
  backText: { fontSize: 16, color: Colors.primary, fontWeight: '600' },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  intro: { fontSize: 13, color: Colors.textSecondary, lineHeight: 19, marginBottom: 18 },
  center: { paddingVertical: 40, alignItems: 'center' },
  emptyCard: { backgroundColor: Colors.cardBackground, borderRadius: 16, padding: 24, borderWidth: 1, borderColor: Colors.border, alignItems: 'center' },
  emptyText: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center' },
  card: { flexDirection: 'row', alignItems: 'center', backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 14, marginBottom: 12, borderWidth: 1, borderColor: Colors.border },
  cardCurrent: { borderColor: Colors.primary, borderWidth: 1.5 },
  iconWrap: { width: 40, height: 40, borderRadius: 12, backgroundColor: Colors.primaryLight, alignItems: 'center', justifyContent: 'center', marginRight: 12 },
  nameRow: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 4 },
  devName: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  thisBadge: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: Colors.primaryLight, borderRadius: 10, paddingHorizontal: 8, paddingVertical: 2 },
  thisBadgeText: { fontSize: 10, fontWeight: '700', color: Colors.primary, letterSpacing: 0.3 },
  meta: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  outBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, borderWidth: 1.5, borderColor: Colors.error, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 8 },
  outText: { fontSize: 12, fontWeight: '700', color: Colors.error },
  allBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: Colors.error, borderRadius: 12, paddingVertical: 14, marginTop: 8 },
  allBtnText: { color: '#fff', fontSize: 14, fontWeight: '700' },
});
