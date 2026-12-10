import React, { useState, useCallback, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Platform,
  RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAuthStore } from '../store/authStore';
import { getDeviceId, listTrustedDevices, revokeTrustedDevice } from '../services/device';
import { disableBiometric } from '../services/biometric';
import { confirmDialog, showAlert } from '../utils/dialog';
import Colors from '../constants/Colors';

function fmtDMY(iso?: string): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '—';
  const dd = String(d.getDate()).padStart(2, '0');
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  return `${dd}/${mm}/${d.getFullYear()}`;
}

export default function TrustedDevices() {
  const router = useRouter();
  const { user } = useAuthStore();
  const [devices, setDevices] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [currentId, setCurrentId] = useState<string>('');
  const [revoking, setRevoking] = useState<string>('');

  const load = useCallback(async () => {
    if (!user?.employee_id) { setLoading(false); return; }
    try {
      const cid = await getDeviceId();
      setCurrentId(cid);
      const list = await listTrustedDevices(user.employee_id);
      setDevices(list);
    } catch {
      setDevices([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [user?.employee_id]);

  useEffect(() => { load(); }, [load]);

  const onRefresh = () => { setRefreshing(true); load(); };

  const revoke = async (dev: any) => {
    if (!user?.employee_id) return;
    const isCurrent = dev.device_id === currentId;
    const ok = await confirmDialog(
      isCurrent ? 'Turn off on this device?' : 'Revoke this device?',
      isCurrent
        ? 'Biometric quick sign-in will be turned off on THIS device. You can re-enable it after signing in with your password.'
        : `"${dev.device_name || 'this device'}" will no longer sign in with biometrics — it will be asked for a password next time.`,
      'Revoke'
    );
    if (!ok) return;
    setRevoking(dev.device_id);
    try {
      await revokeTrustedDevice(user.employee_id, dev.device_id);
      if (isCurrent) { try { await disableBiometric(); } catch {} }
      showAlert('Done', isCurrent ? 'Quick sign-in turned off on this device.' : 'Device revoked.');
      await load();
    } catch (e: any) {
      showAlert('Error', e?.response?.data?.detail || 'Could not revoke the device.');
    } finally {
      setRevoking('');
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.headerBar}>
        <TouchableOpacity onPress={() => router.back()} data-testid="td-back-btn" style={styles.backBtn}>
          <Text style={styles.backText}>{'‹ Back'}</Text>
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Trusted Devices</Text>
        <View style={{ width: 56 }} />
      </View>

      <ScrollView
        style={styles.scroll}
        contentContainerStyle={{ padding: 20 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} colors={[Colors.primary]} />}
      >
        <Text style={styles.intro}>
          Phones where you've turned on Face ID / fingerprint quick sign-in, and computers you trusted after the admin-portal sign-in code.
          Revoke any device you no longer use or have lost — it will be asked for your password (and code) next time.
        </Text>

        {loading ? (
          <View style={styles.center}><ActivityIndicator color={Colors.primary} /></View>
        ) : devices.length === 0 ? (
          <View style={styles.emptyCard} data-testid="td-empty">
            <Text style={styles.emptyTitle}>No trusted devices yet</Text>
            <Text style={styles.emptyText}>
              {Platform.OS === 'web'
                ? 'Biometric quick sign-in works on the Nishka One mobile app. Turn it on from your phone and the device will appear here.'
                : 'Turn on biometric sign-in from the login screen and this device will appear here.'}
            </Text>
          </View>
        ) : (
          devices.map((d, i) => {
            const isCurrent = d.device_id === currentId;
            return (
              <View key={d.device_id || i} style={styles.card} data-testid={`td-device-${i}`}>
                <View style={{ flex: 1, paddingRight: 12 }}>
                  <View style={styles.nameRow}>
                    <Text style={styles.devName} data-testid={`td-device-name-${i}`}>{d.device_name || 'Unknown device'}</Text>
                    {isCurrent && (
                      <View style={styles.thisBadge} data-testid={`td-this-device-${i}`}>
                        <Text style={styles.thisBadgeText}>This device</Text>
                      </View>
                    )}
                  </View>
                  <Text style={styles.meta}>
                    {d.kind === 'computer' ? 'COMPUTER · ' : d.kind === 'app' ? 'APP · NO SIGN-IN CODE · ' : 'PHONE · '}{(d.platform || '').toString().toUpperCase()}{d.os_version ? ` ${d.os_version}` : ''}
                    {(d.kind === 'computer' || d.kind === 'app') && d.trusted_until ? ` · until ${fmtDMY(d.trusted_until)}` : ''}
                  </Text>
                  <Text style={styles.meta}>Enabled {fmtDMY(d.enabled_at)} · Last used {fmtDMY(d.last_used_at)}</Text>
                </View>
                <TouchableOpacity
                  style={[styles.revokeBtn, revoking === d.device_id && { opacity: 0.5 }]}
                  disabled={!!revoking}
                  onPress={() => revoke(d)}
                  data-testid={`td-revoke-${i}`}
                >
                  <Text style={styles.revokeText}>{revoking === d.device_id ? '...' : 'Revoke'}</Text>
                </TouchableOpacity>
              </View>
            );
          })
        )}

        <View style={{ height: 40 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  headerBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 14,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backBtn: { width: 56 },
  backText: { fontSize: 16, color: Colors.primary, fontWeight: '600' },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  scroll: { flex: 1 },
  intro: { fontSize: 13, color: Colors.textSecondary, lineHeight: 19, marginBottom: 18 },
  center: { paddingVertical: 40, alignItems: 'center' },
  emptyCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 24,
    borderWidth: 1,
    borderColor: Colors.border,
    alignItems: 'center',
  },
  emptyTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, marginBottom: 8 },
  emptyText: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center', lineHeight: 19 },
  card: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 14,
    padding: 16,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  nameRow: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 4 },
  devName: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary },
  thisBadge: {
    backgroundColor: Colors.primaryLight,
    borderRadius: 10,
    paddingHorizontal: 8,
    paddingVertical: 2,
  },
  thisBadgeText: { fontSize: 10, fontWeight: '700', color: Colors.primary, letterSpacing: 0.3 },
  meta: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  revokeBtn: {
    borderWidth: 1.5,
    borderColor: Colors.error,
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 8,
  },
  revokeText: { fontSize: 13, fontWeight: '700', color: Colors.error },
});
