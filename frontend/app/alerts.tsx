/** pt.427 — Alert preferences: per alert family, phone push and WhatsApp on/off. The bell always gets everything. */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, Switch, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';
import { BackButton } from '../components/BackButton';
import { api } from '../services/api';
import { PushAlertsCard } from '../components/PushAlertsCard';

type Cat = { key: string; label: string; description: string };
type Prefs = { push: Record<string, boolean>; whatsapp: Record<string, boolean> };

export default function AlertPreferences() {
  const [cats, setCats] = useState<Cat[]>([]);
  const [prefs, setPrefs] = useState<Prefs | null>(null);
  const [note, setNote] = useState('');
  const [saving, setSaving] = useState('');
  const [err, setErr] = useState('');
  const load = useCallback(async () => {
    try { const r = (await api.get('/push/prefs')).data; setCats(r.categories); setPrefs(r.prefs); setNote(r.mandatory_note); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load your preferences'); }
  }, []);
  useEffect(() => { load(); }, [load]);
  const toggle = async (ch: 'push' | 'whatsapp', key: string, v: boolean) => {
    if (!prefs) return;
    const next = { ...prefs, [ch]: { ...prefs[ch], [key]: v } };
    setPrefs(next); setSaving(`${ch}-${key}`);
    try { const r = (await api.put('/push/prefs', next)).data; setPrefs(r.prefs); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not save'); setPrefs(prefs); } finally { setSaving(''); }
  };
  return (
    <SafeAreaView style={styles.container} testID="alert-prefs">
      <View style={styles.header}>
        <BackButton testID="alert-prefs-back" />
        <View style={{ flex: 1 }}><Text style={styles.title}>Alert preferences</Text><Text style={styles.sub}>Choose what reaches your phone and WhatsApp</Text></View>
      </View>
      <ScrollView contentContainerStyle={{ padding: 16, gap: 14, paddingBottom: 60 }}>
        <PushAlertsCard showPrefsLink={false} />
        <View style={styles.info}><Ionicons name="notifications-outline" size={16} color="#1D4ED8" /><Text style={styles.infoTxt}>Everything always lands in the bell. Below you choose which families also pop up on your phone or arrive on WhatsApp.</Text></View>
        {err ? <Text style={styles.err} testID="alert-prefs-error">{err}</Text> : !prefs ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 30 }} /> : (
          <View style={styles.card}>
            <View style={[styles.row, styles.head]}>
              <Text style={[styles.cell, { flex: 1 }]}>Alert family</Text>
              <Text style={[styles.cell, styles.colHead]}>Phone</Text>
              <Text style={[styles.cell, styles.colHead]}>WhatsApp</Text>
            </View>
            {cats.map((c, i) => (
              <View key={c.key} style={[styles.row, i < cats.length - 1 && styles.rowLine]} testID={`alert-pref-${c.key}`}>
                <View style={{ flex: 1, paddingRight: 8 }}>
                  <Text style={styles.label}>{c.label}</Text>
                  <Text style={styles.desc}>{c.description}</Text>
                </View>
                <View style={styles.col}><Switch value={!!prefs.push[c.key]} onValueChange={(v) => toggle('push', c.key, v)} disabled={saving === `push-${c.key}`} trackColor={{ true: Colors.primary, false: '#CBD5E1' }} thumbColor="#fff" testID={`alert-pref-${c.key}-push`} /></View>
                <View style={styles.col}><Switch value={!!prefs.whatsapp[c.key]} onValueChange={(v) => toggle('whatsapp', c.key, v)} disabled={saving === `whatsapp-${c.key}`} trackColor={{ true: '#25D366', false: '#CBD5E1' }} thumbColor="#fff" testID={`alert-pref-${c.key}-whatsapp`} /></View>
              </View>
            ))}
          </View>
        )}
        {!!note && <Text style={styles.note} testID="alert-prefs-mandatory">{note}</Text>}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 12, paddingVertical: 10, backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { fontSize: 17, fontWeight: '800', color: Colors.textPrimary },
  sub: { fontSize: 12, color: Colors.textSecondary },
  info: { flexDirection: 'row', gap: 8, alignItems: 'flex-start', backgroundColor: '#EFF6FF', borderRadius: 12, padding: 12 },
  infoTxt: { flex: 1, fontSize: 12.5, color: '#1E3A8A', lineHeight: 17 },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, overflow: 'hidden' },
  row: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 12, paddingVertical: 12 },
  rowLine: { borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  head: { backgroundColor: '#F8FAFC', paddingVertical: 8 },
  cell: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.4 },
  colHead: { width: 74, textAlign: 'center' },
  col: { width: 74, alignItems: 'center' },
  label: { fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary },
  desc: { fontSize: 11.5, color: Colors.textSecondary, lineHeight: 15, marginTop: 2 },
  note: { fontSize: 12, color: Colors.textSecondary, textAlign: 'center', fontStyle: 'italic' },
  err: { fontSize: 12.5, color: '#B91C1C', textAlign: 'center' },
});
