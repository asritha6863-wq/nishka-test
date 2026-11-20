/** pt.560 — SIM cost check: IT picks the network + package and its monthly cost on a SIM request; above the monthly limit
 * (AED 150 by default, editable by admins / the IT head) the ticket is flagged and the IT team is alerted. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TextInput, TouchableOpacity, ActivityIndicator, Platform, Alert } from 'react-native';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

const NETWORKS: [string, string][] = [['etisalat', 'e&'], ['du', 'du'], ['virgin', 'Virgin Mobile']];
const say = (t: string, m: string) => (Platform.OS === 'web' ? window.alert(m) : Alert.alert(t, m));

export function SimPackageCard({ ticket, canEdit, onSaved }: { ticket: any; canEdit: boolean; onSaved: () => void }) {
  const it = ticket?.sim_details?.it || null;
  const [cfg, setCfg] = useState<{ monthly_limit: number; can_edit: boolean } | null>(null);
  const [net, setNet] = useState(it?.network || ticket?.sim_details?.network || '');
  const [pkg, setPkg] = useState(it?.package || '');
  const [cost, setCost] = useState(it?.monthly_cost ? String(it.monthly_cost) : '');
  const [limit, setLimit] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get('/ticket-sim/settings').then((r) => { setCfg(r.data); setLimit(String(r.data.monthly_limit)); }).catch(() => {}); }, []);
  const lim = cfg?.monthly_limit ?? 150;
  const n = parseFloat(cost);
  const over = n > lim;
  const save = async () => {
    setBusy(true);
    try {
      const r = await api.post(`/ticket-sim/${ticket.ticket_id}/package`, { network: net, package: pkg.trim(), monthly_cost: n });
      say('Saved', r.data?.it?.over_limit ? `Saved — above the AED ${lim} limit${r.data.alerted?.length ? ', the IT team was alerted' : ''}.` : 'SIM package saved.');
      onSaved();
    } catch (e: any) { say('Error', e.response?.data?.detail || 'Could not save the package'); } finally { setBusy(false); }
  };
  const saveLimit = async () => {
    try { const r = await api.put('/ticket-sim/settings', { monthly_limit: parseFloat(limit) }); setCfg({ ...(cfg as any), monthly_limit: r.data.monthly_limit }); say('Saved', `Monthly limit is now AED ${r.data.monthly_limit}`); }
    catch (e: any) { say('Error', e.response?.data?.detail || 'Could not save the limit'); }
  };
  if (!canEdit && !it) return null;
  return (
    <View style={[s.box, it?.over_limit && s.boxOver]} testID="sim-package-card">
      <Text style={s.title}>SIM network & package (IT)</Text>
      {!!it && <Text style={[s.line, it.over_limit && { color: '#B91C1C' }]} testID="sim-package-text">{it.over_limit ? '⚠ ' : '✓ '}{it.text}{it.by_name ? ` · ${it.by_name}` : ''}</Text>}
      {canEdit && <>
        <View style={s.chips}>{NETWORKS.map(([k, l]) => <TouchableOpacity key={k} style={[s.chip, net === k && s.chipOn]} onPress={() => setNet(k)} testID={`sim-pkg-network-${k}`}><Text style={[s.chipTxt, net === k && { color: '#fff' }]}>{l}</Text></TouchableOpacity>)}</View>
        <TextInput style={s.input} value={pkg} onChangeText={setPkg} placeholder="Package, e.g. Business Freedom 150" placeholderTextColor={Colors.textDisabled} testID="sim-pkg-name" />
        <TextInput style={s.input} value={cost} onChangeText={setCost} keyboardType="decimal-pad" placeholder="Monthly cost (AED)" placeholderTextColor={Colors.textDisabled} testID="sim-pkg-cost" />
        <Text style={[s.hint, over && { color: '#B91C1C', fontWeight: '800' }]} testID="sim-pkg-limit-hint">{over ? `Above the AED ${lim} monthly limit — the IT team will be alerted` : `Monthly limit AED ${lim}`}</Text>
        <TouchableOpacity style={[s.btn, (!net || pkg.trim().length < 2 || !(n > 0) || busy) && { opacity: 0.5 }]} disabled={!net || pkg.trim().length < 2 || !(n > 0) || busy} onPress={save} testID="sim-pkg-save">
          {busy ? <ActivityIndicator color="#fff" /> : <Text style={s.btnTxt}>{it ? 'Update package' : 'Save package'}</Text>}
        </TouchableOpacity>
        {cfg?.can_edit && <View style={s.limitRow}>
          <Text style={s.hint}>Limit (AED / month)</Text>
          <TextInput style={[s.input, { flex: 1, marginTop: 0 }]} value={limit} onChangeText={setLimit} keyboardType="decimal-pad" testID="sim-limit-input" />
          <TouchableOpacity style={s.smallBtn} onPress={saveLimit} testID="sim-limit-save"><Text style={s.smallTxt}>Set</Text></TouchableOpacity>
        </View>}
      </>}
    </View>
  );
}

const s = StyleSheet.create({
  box: { backgroundColor: '#F0F9FF', borderRadius: 12, padding: 12, marginTop: 10, borderWidth: 1, borderColor: '#BAE6FD' },
  boxOver: { backgroundColor: '#FEF2F2', borderColor: '#FECACA' },
  title: { fontSize: 13, fontWeight: '800', color: '#075985' },
  line: { fontSize: 12.5, color: Colors.textPrimary, marginTop: 4, fontWeight: '600' },
  hint: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 6 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 8 },
  chip: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 999, paddingHorizontal: 11, paddingVertical: 6, backgroundColor: '#fff' },
  chipOn: { backgroundColor: '#0369A1', borderColor: '#0369A1' },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: '#475569' },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 8, fontSize: 14, color: Colors.textPrimary, backgroundColor: '#fff', marginTop: 8 },
  btn: { backgroundColor: '#0369A1', borderRadius: 999, paddingVertical: 10, alignItems: 'center', marginTop: 10 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 14 },
  limitRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 10 },
  smallBtn: { backgroundColor: '#E0F2FE', borderRadius: 8, paddingHorizontal: 12, paddingVertical: 8 },
  smallTxt: { color: '#075985', fontWeight: '800' },
});
