// pt.617 — View As Staff: the bar that stays on top while Super Admin / 007 look at the app as another person (view only).
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Platform } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { router } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../store/authStore';
import { onViewAsEnded } from '../services/api';

// End the view: back to the viewer's own app. pt.619 — a one-click view closes the tab the portal opened (the sign-in screen when the
// browser keeps it open and nobody is signed in on this device).
export async function leaveViewAs() {
  const oneClick = !!useAuthStore.getState().viewAs?.token;
  await useAuthStore.getState().stopViewAs();
  if (oneClick && Platform.OS === 'web') { try { window.close(); } catch { /* ignore */ } }
  try { router.replace((useAuthStore.getState().user ? '/(tabs)' : '/login') as any); } catch { /* ignore */ }
}

export function ViewAsBanner() {
  const viewAs = useAuthStore((s) => s.viewAs);
  const user = useAuthStore((s) => s.user);
  const insets = useSafeAreaInsets();
  const [left, setLeft] = useState('');
  const exit = leaveViewAs;

  useEffect(() => {
    onViewAsEnded(() => { if (useAuthStore.getState().viewAs) exit(); });
    return () => onViewAsEnded(null);
  }, []);

  useEffect(() => {
    if (!viewAs) return;
    const tick = () => {
      const ms = new Date(viewAs.expires_at).getTime() - Date.now();
      if (!(ms > 0)) { exit(); return; }
      setLeft(`${Math.max(1, Math.ceil(ms / 60000))} min left`);
    };
    tick();
    const t = setInterval(tick, 20000);
    return () => clearInterval(t);
  }, [viewAs?.grant]);

  if (!viewAs || !user) return null;
  return (
    <View style={[s.bar, { paddingTop: insets.top + 7 }]} testID="view-as-banner">
      <Ionicons name="eye" size={16} color="#FBBF24" />
      <View style={{ flex: 1 }}>
        <Text style={s.title} numberOfLines={1} testID="view-as-banner-text">Viewing as {user.name} · #{user.employee_id}</Text>
        <Text style={s.sub} numberOfLines={1}>View only — nothing is saved or sent · <Text testID="view-as-time-left">{left}</Text></Text>
      </View>
      <TouchableOpacity style={s.exit} onPress={exit} testID="view-as-exit-btn" activeOpacity={0.8}>
        <Text style={s.exitTxt}>Exit view</Text>
      </TouchableOpacity>
    </View>
  );
}

const s = StyleSheet.create({
  bar: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#1E1B2E', paddingHorizontal: 14, paddingBottom: 7, zIndex: 10000 },
  title: { color: '#fff', fontSize: 13, fontWeight: '800' },
  sub: { color: '#CBD5E1', fontSize: 11.5, marginTop: 1 },
  exit: { backgroundColor: '#fff', borderRadius: 999, paddingVertical: 6, paddingHorizontal: 14 },
  exitTxt: { color: '#1E1B2E', fontSize: 12.5, fontWeight: '800' },
});
