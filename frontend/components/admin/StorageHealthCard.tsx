/** pt.425 — Admin: is the file store healthy? External Emergent store vs. the database fallback (where uploads land when it is down). */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { Colors } from '../../constants/Colors';
import { api } from '../../services/api';

const mb = (b: number) => (b > 1024 * 1024 ? `${(b / 1024 / 1024).toFixed(1)} MB` : `${Math.round(b / 1024)} KB`);

export function StorageHealthCard() {
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    setBusy(true);
    try { setD((await api.get('/admin/storage-health', { timeout: 40000 })).data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not check the file store'); } finally { setBusy(false); }
  }, []);
  useEffect(() => { load(); }, [load]);
  const ext = d?.external;
  const ok = !!ext?.ok;
  return (
    <View style={styles.card} testID="storage-health-card">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <Ionicons name={ok ? 'cloud-done-outline' : d ? 'cloud-offline-outline' : 'cloud-outline'} size={20} color={ok ? '#047857' : d ? '#B45309' : Colors.textSecondary} />
        <Text style={styles.title}>File storage</Text>
        {d && <Text style={[styles.pill, ok ? styles.ok : styles.warn]} testID="storage-health-state">{ok ? 'External store OK' : d.active === 'database' ? 'Using database fallback' : 'Unavailable'}</Text>}
        <TouchableOpacity onPress={load} disabled={busy} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }} testID="storage-health-refresh">{busy ? <ActivityIndicator size="small" color={Colors.primary} /> : <Ionicons name="refresh" size={18} color={Colors.textSecondary} />}</TouchableOpacity>
      </View>
      {err ? <Text style={styles.err} testID="storage-health-error">{err}</Text> : d && (
        <>
          <Text style={styles.line}>Tickets, bills, passport copies and PO documents are uploaded to the external store. When it is down or the key is missing on the server, uploads are kept in the database instead — nothing is lost.</Text>
          {!ok && <Text style={styles.reason} testID="storage-health-reason">External store: {ext?.configured ? (ext?.error || 'not reachable') : 'EMERGENT_LLM_KEY is not set on this server (Render → Environment)'}</Text>}
          <Text style={styles.line} testID="storage-health-db">Database fallback: {d.database_fallback?.ok ? `${d.database_fallback.files} file(s) · ${mb(d.database_fallback.bytes || 0)}` : d.database_fallback?.error || 'not reachable'}</Text>
        </>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 14, gap: 8, marginBottom: 16 },
  title: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary, flex: 1 },
  pill: { fontSize: 11, fontWeight: '800', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 3, overflow: 'hidden' },
  ok: { backgroundColor: '#ECFDF5', color: '#047857' }, warn: { backgroundColor: '#FEF3C7', color: '#92400E' },
  line: { fontSize: 12, color: Colors.textSecondary, lineHeight: 17 },
  reason: { fontSize: 12, color: '#92400E', backgroundColor: '#FFFBEB', borderRadius: 8, padding: 8, lineHeight: 17 },
  err: { fontSize: 12, color: '#B91C1C' },
});
