/** pt.425 — "Phone alerts" card: turn browser / phone notifications on, see status, send a test. */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import Colors from '../constants/Colors';
import { api } from '../services/api';
import { useAuthStore } from '../store/authStore';
import { enablePush, disableWebPush, pushState, PushState } from '../services/push';

/** tiles — the tile Home look: full width, quiet border, plum button. */
export function PushAlertsCard({ compact = false, showPrefsLink = true, tiles = false }: { compact?: boolean; showPrefsLink?: boolean; tiles?: boolean }) {
  const user = useAuthStore((s) => s.user);
  const [state, setState] = useState<PushState>(pushState());
  const [status, setStatus] = useState<{ web_subscriptions: number; expo_tokens: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const load = useCallback(async () => { try { setStatus((await api.get('/push/status')).data); } catch { /* ignore */ } }, []);
  useEffect(() => { load(); }, [load]);
  if (!user) return null;
  const on = state === 'granted' && !!status && (status.web_subscriptions > 0 || status.expo_tokens > 0);
  if (compact && (on || state === 'unsupported' || state === 'denied')) return null;
  const enable = async () => {
    setBusy(true); setMsg('');
    try { const s = await enablePush(String(user.employee_id)); setState(s); await load(); setMsg(s === 'granted' ? 'Alerts are on for this device.' : s === 'denied' ? 'Notifications are blocked for this site — allow them in the browser settings and try again.' : 'This device cannot receive alerts from the web app.'); }
    catch (e: any) { setMsg(e?.response?.data?.detail || `Could not turn alerts on${e?.message ? ` — ${String(e.message).slice(0, 80)}` : ''}. Chrome, Edge or Samsung Internet on Android, or any desktop browser, work best.`); } finally { setBusy(false); }
  };
  const test = async () => { setBusy(true); try { await api.post('/push/test'); setMsg('Test alert sent — it should appear in a moment.'); } catch { setMsg('Could not send the test.'); } finally { setBusy(false); } };
  const off = async () => { setBusy(true); try { await disableWebPush(); setState(pushState()); await load(); setMsg('Alerts turned off for this device.'); } finally { setBusy(false); } };
  const iosHint = Platform.OS === 'web' && typeof navigator !== 'undefined' && /iPhone|iPad/i.test(navigator.userAgent) && !(window as any).navigator.standalone;
  return (
    <View style={[styles.card, compact && styles.compact, tiles && styles.tiles]} testID="push-alerts-card">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <Ionicons name={on ? 'notifications' : 'notifications-outline'} size={18} color={on ? '#047857' : Colors.primary} />
        <Text style={styles.title}>Phone alerts</Text>
        <Text style={[styles.pill, on ? styles.pillOn : styles.pillOff]} testID="push-alerts-state">{on ? 'On' : state === 'denied' ? 'Blocked' : state === 'unsupported' ? 'Not available' : 'Off'}</Text>
      </View>
      <Text style={styles.sub}>{on ? 'Approvals, returns and rejections on your requests pop up on this device the moment they happen.' : 'Get a notification on this device the moment a request of yours is approved, returned or rejected.'}</Text>
      {iosHint && !on && <Text style={styles.hint} testID="push-alerts-ios-hint">On iPhone: add Nishka One to the Home Screen first (Share → Add to Home Screen), then turn alerts on from there.</Text>}
      <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
        {!on && state !== 'unsupported' && <TouchableOpacity style={[styles.btn, tiles && styles.btnTiles, busy && { opacity: 0.6 }]} disabled={busy} onPress={enable} testID="push-alerts-enable">{busy ? <ActivityIndicator color="#fff" size="small" /> : <Ionicons name="notifications-outline" size={15} color="#fff" />}<Text style={styles.btnTxt}>Turn on alerts</Text></TouchableOpacity>}
        {on && <TouchableOpacity style={[styles.ghost, busy && { opacity: 0.6 }]} disabled={busy} onPress={test} testID="push-alerts-test"><Ionicons name="paper-plane-outline" size={15} color={Colors.primary} /><Text style={styles.ghostTxt}>Send a test</Text></TouchableOpacity>}
        {on && Platform.OS === 'web' && <TouchableOpacity style={[styles.ghost, busy && { opacity: 0.6 }]} disabled={busy} onPress={off} testID="push-alerts-off"><Text style={styles.ghostTxt}>Turn off here</Text></TouchableOpacity>}
        {showPrefsLink && <TouchableOpacity style={styles.ghost} onPress={() => router.push('/alerts' as any)} testID="push-alerts-prefs"><Ionicons name="options-outline" size={15} color={Colors.primary} /><Text style={styles.ghostTxt}>Choose which alerts</Text></TouchableOpacity>}
      </View>
      {!!msg && <Text style={styles.msg} testID="push-alerts-msg">{msg}</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 14, gap: 8 },
  compact: { marginHorizontal: 16, marginBottom: 12 },
  tiles: { marginHorizontal: 0, marginBottom: 0, borderColor: '#EADCDC' },
  btnTiles: { backgroundColor: '#B83A5E', alignSelf: 'flex-start' },
  title: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary, flex: 1 },
  pill: { fontSize: 11.5, fontWeight: '800', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 3, overflow: 'hidden' },
  pillOn: { backgroundColor: '#ECFDF5', color: '#047857' }, pillOff: { backgroundColor: '#F1F5F9', color: '#475569' },
  sub: { fontSize: 12.5, color: Colors.textSecondary, lineHeight: 17 },
  hint: { fontSize: 11.5, color: '#92400E', backgroundColor: '#FFFBEB', borderRadius: 8, padding: 8, lineHeight: 16 },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: Colors.primary, borderRadius: 999, paddingHorizontal: 16, paddingVertical: 9, minHeight: 42 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
  ghost: { flexDirection: 'row', alignItems: 'center', gap: 6, borderWidth: 1, borderColor: Colors.border, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 8 },
  ghostTxt: { color: Colors.primary, fontWeight: '800', fontSize: 12.5 },
  msg: { fontSize: 12, color: Colors.textPrimary, fontWeight: '600' },
});
