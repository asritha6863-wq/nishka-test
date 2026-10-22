/** pt.401 — Gentle "update your app" banner for employees on an older app build (server decides via X-App-Build). */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Platform, Linking, AppState } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';

const SNOOZE_MS = 24 * 60 * 60 * 1000;

type Status = { needs_update: boolean; min_build: string; latest_build: string; message: string; update_url?: string | null; web_hint?: string };

export function AppUpdateBanner({ employeeId }: { employeeId?: string }) {
  const [status, setStatus] = useState<Status | null>(null);
  const [hidden, setHidden] = useState(true);

  const check = useCallback(async () => {
    if (!employeeId) return;
    try {
      const { data } = await api.get<Status>('/app-update', { timeout: 12000 });
      setStatus(data);
      if (!data?.needs_update) { setHidden(true); return; }
      const snoozedAt = Number((await AsyncStorage.getItem(`app_update_snooze_${data.latest_build}`)) || 0);
      setHidden(Date.now() - snoozedAt < SNOOZE_MS);
    } catch { setHidden(true); }
  }, [employeeId]);

  useEffect(() => {
    check();
    const sub = AppState.addEventListener('change', (st) => { if (st === 'active') check(); });
    return () => sub.remove();
  }, [check]);

  if (hidden || !status?.needs_update) return null;

  const onUpdate = () => {
    if (Platform.OS === 'web' && typeof window !== 'undefined') { window.location.reload(); return; }
    if (status.update_url) { Linking.openURL(status.update_url).catch(() => {}); }
  };
  const onLater = async () => {
    await AsyncStorage.setItem(`app_update_snooze_${status.latest_build}`, String(Date.now()));
    setHidden(true);
  };
  const hasAction = Platform.OS === 'web' || !!status.update_url;

  return (
    <View style={styles.wrap} testID="app-update-banner" data-testid="app-update-banner">
      <Ionicons name="cloud-download-outline" size={26} color="#1D4ED8" />
      <View style={{ flex: 1 }}>
        <Text style={styles.title} testID="app-update-title">Update available</Text>
        <Text style={styles.msg} testID="app-update-message">{status.message}</Text>
        {!hasAction && <Text style={styles.hint} testID="app-update-hint">Ask IT for the latest Nishka One build.</Text>}
        <View style={styles.row}>
          {hasAction && (
            <TouchableOpacity style={styles.btn} onPress={onUpdate} testID="app-update-now" data-testid="app-update-now">
              <Text style={styles.btnText}>{Platform.OS === 'web' ? 'Reload now' : 'Update now'}</Text>
            </TouchableOpacity>
          )}
          <TouchableOpacity style={styles.laterBtn} onPress={onLater} testID="app-update-later" data-testid="app-update-later">
            <Text style={styles.laterText}>Later</Text>
          </TouchableOpacity>
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { flexDirection: 'row', gap: 12, alignItems: 'flex-start', marginHorizontal: 16, marginBottom: 16, padding: 14, borderRadius: 16, backgroundColor: '#EFF6FF', borderWidth: 1, borderColor: '#BFDBFE' },
  title: { fontSize: 14, fontWeight: '800', color: '#1E3A8A' },
  msg: { fontSize: 12.5, color: '#1E40AF', marginTop: 3, lineHeight: 18 },
  hint: { fontSize: 11.5, color: '#3B82F6', marginTop: 4 },
  row: { flexDirection: 'row', gap: 10, marginTop: 10, alignItems: 'center' },
  btn: { backgroundColor: '#1D4ED8', paddingHorizontal: 14, paddingVertical: 7, borderRadius: 999 },
  btnText: { color: '#fff', fontSize: 12.5, fontWeight: '800' },
  laterBtn: { paddingHorizontal: 10, paddingVertical: 7 },
  laterText: { color: '#1E40AF', fontSize: 12.5, fontWeight: '700' },
});
