/** pt.309 — depreciation % per year by type (straight-line / reducing balance) + Monday digest settings */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { ASSET_TEAL, TYPE_ICONS, notify } from '../../components/assets/shared';

export default function AssetSettings() {
  const [s, setS] = useState<any>(null);
  const [rates, setRates] = useState<Record<string, string>>({});
  const [method, setMethod] = useState('straight_line');
  const [hour, setHour] = useState('9');
  const [enabled, setEnabled] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.get('/assets/settings').then((r) => {
      setS(r.data); setMethod(r.data.method); setHour(String(r.data.digest_hour_uae ?? 9)); setEnabled(r.data.digest_enabled !== false);
      setRates(Object.fromEntries(Object.entries(r.data.rates || {}).map(([k, v]) => [k, String(v)])));
    }).catch((e) => notify('Error', e?.response?.data?.detail || 'Could not load settings'));
  }, []);

  const save = async () => {
    const clean: Record<string, number> = {};
    for (const [k, v] of Object.entries(rates)) {
      const n = Number(v);
      if (isNaN(n) || n < 0 || n > 100) { notify('Error', `Depreciation for ${k} must be 0–100 %`); return; }
      clean[k] = n;
    }
    setSaving(true);
    try {
      const r = await api.put('/assets/settings', { method, rates: clean, digest_enabled: enabled, digest_hour_uae: Number(hour || 9) });
      setS(r.data); notify('Saved', 'Asset settings saved — book values update immediately.');
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not save'); } finally { setSaving(false); }
  };

  if (!s) return <SafeAreaView style={styles.container}><ActivityIndicator color={ASSET_TEAL} style={{ marginTop: 60 }} /></SafeAreaView>;
  const ro = !s.can_edit;
  return (
    <SafeAreaView style={styles.container} testID="asset-settings">
      <View style={styles.header}><BackButton testID="asset-settings-back" /><Text style={styles.headerTitle}>Asset settings</Text></View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 80, gap: 14 }} keyboardShouldPersistTaps="handled">
        <View style={styles.card}>
          <Text style={styles.cardTitle}>Depreciation</Text>
          <Text style={styles.hint}>Set the % of the purchase cost written off per year for each type. Book value is pro-rated by days, so you can read the value at the end of 2024, 2025, 2026… and today. Import from Excel with the real purchase dates (2023 is fine) and the schedule follows.</Text>
          <View style={styles.methods}>
            {[{ k: 'straight_line', l: 'Straight-line', d: 'same amount every year (cost × % × years)' }, { k: 'reducing_balance', l: 'Reducing balance', d: '% of the remaining value each year' }].map((m) => (
              <TouchableOpacity key={m.k} style={[styles.method, method === m.k && styles.methodOn]} onPress={() => !ro && setMethod(m.k)} testID={`asset-settings-method-${m.k}`}>
                <Ionicons name={method === m.k ? 'radio-button-on' : 'radio-button-off'} size={18} color={method === m.k ? ASSET_TEAL : Colors.textSecondary} />
                <View style={{ flex: 1 }}><Text style={styles.methodL}>{m.l}</Text><Text style={styles.methodD}>{m.d}</Text></View>
              </TouchableOpacity>
            ))}
          </View>
          {s.types.map((t: any) => (
            <View key={t.key} style={styles.rateRow} testID={`asset-settings-rate-${t.key}`}>
              <Ionicons name={TYPE_ICONS[t.key] || 'cube-outline'} size={16} color={ASSET_TEAL} />
              <Text style={styles.rateLabel}>{t.label}</Text>
              <TextInput style={[styles.rateInput, ro && { opacity: 0.6 }]} editable={!ro} value={rates[t.key] ?? ''} onChangeText={(v) => setRates({ ...rates, [t.key]: v })} keyboardType="numeric" testID={`asset-settings-rate-input-${t.key}`} />
              <Text style={styles.pct}>% / yr</Text>
            </View>
          ))}
        </View>
        <View style={styles.card}>
          <Text style={styles.cardTitle}>Monday digest to IT</Text>
          <Text style={styles.hint}>Every Monday the IT team gets warranties ending within 60 days (or expired) and licence / subscription renewals due — in-app, WhatsApp and e-mail.</Text>
          <View style={styles.rateRow}>
            <TouchableOpacity onPress={() => !ro && setEnabled(!enabled)} style={{ flexDirection: 'row', alignItems: 'center', gap: 8, flex: 1 }} testID="asset-settings-digest-toggle">
              <Ionicons name={enabled ? 'checkbox' : 'square-outline'} size={20} color={enabled ? ASSET_TEAL : Colors.textSecondary} /><Text style={styles.rateLabel}>Enabled</Text>
            </TouchableOpacity>
            <Text style={styles.pct}>at</Text>
            <TextInput style={[styles.rateInput, ro && { opacity: 0.6 }]} editable={!ro} value={hour} onChangeText={setHour} keyboardType="numeric" testID="asset-settings-digest-hour" />
            <Text style={styles.pct}>:00 UAE</Text>
          </View>
          {s.digest_last_sent && <Text style={styles.hint}>Last sent: week {s.digest_last_sent.week} · {s.digest_last_sent.sent} recipient(s)</Text>}
        </View>
        {!ro && (
          <TouchableOpacity style={styles.save} onPress={save} disabled={saving} testID="asset-settings-save">
            {saving ? <ActivityIndicator color="#fff" /> : <Text style={styles.saveTxt}>Save settings</Text>}
          </TouchableOpacity>
        )}
        {s.updated_at && <Text style={[styles.hint, { textAlign: 'center' }]}>Updated by {s.updated_by?.name || '—'}</Text>}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 14, borderWidth: 1, borderColor: Colors.border, gap: 8 },
  cardTitle: { fontSize: 13, fontWeight: '800', color: ASSET_TEAL, textTransform: 'uppercase', letterSpacing: 0.5 },
  hint: { fontSize: 12, color: Colors.textSecondary, lineHeight: 17 },
  methods: { gap: 6, marginVertical: 4 },
  method: { flexDirection: 'row', alignItems: 'center', gap: 10, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, padding: 10 },
  methodOn: { borderColor: ASSET_TEAL, backgroundColor: ASSET_TEAL + '0D' },
  methodL: { fontSize: 13.5, fontWeight: '700', color: Colors.textPrimary },
  methodD: { fontSize: 11.5, color: Colors.textSecondary },
  rateRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 4 },
  rateLabel: { flex: 1, fontSize: 13, color: Colors.textPrimary, fontWeight: '600' },
  rateInput: { width: 64, borderWidth: 1, borderColor: Colors.border, borderRadius: 8, paddingHorizontal: 8, paddingVertical: 6, fontSize: 13, color: Colors.textPrimary, textAlign: 'right' },
  pct: { fontSize: 12, color: Colors.textSecondary, width: 44 },
  save: { backgroundColor: ASSET_TEAL, borderRadius: 12, paddingVertical: 14, alignItems: 'center' },
  saveTxt: { color: '#fff', fontWeight: '800', fontSize: 15 },
});
