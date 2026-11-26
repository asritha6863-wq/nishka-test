/** pt.604 — Shared mobiles on the phone: active staff records that carry the same mobile number, with one action — switch off
 *  the duplicate record (soft, enable again from the staff list). Super Admin / 007 / portal admins / HR (the server enforces it). */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { confirmDialog } from '../../utils/dialog';

interface Person { employee_id: string; name: string; role: string; designation: string; department: string; branch: string; field: string; used_for_messages: boolean; last_seen?: string; locked: string }
interface Group { number: string; count: number; people: Person[] }
interface Off { employee_id: string; name: string; at?: string; by: string; reason: string }
const MODES: [string, string][] = [['messages', 'Number messages go to'], ['all', 'Every phone field']];
const ddmm = (v?: string) => (v ? String(v).slice(0, 10).split('-').reverse().join('/') : 'never');

export default function SharedMobilesScreen() {
  const [mode, setMode] = useState('messages');
  const [data, setData] = useState<{ groups: Group[]; records: number; switched_off: Off[] } | null>(null);
  const [err, setErr] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState('');
  const [loading, setLoading] = useState(false);
  const load = useCallback(async () => {
    setLoading(true);
    try { setData((await api.get('/shared-mobiles', { params: { mode } })).data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the list'); }
    finally { setLoading(false); }
  }, [mode]);
  useEffect(() => { load(); }, [load]);
  const switchOff = async (g: Group, p: Person) => {
    const ok = await confirmDialog(`Switch off ${p.name} (${p.employee_id})?`, 'They will not be able to sign in or get messages. Nothing is deleted — "Enable again" on this screen brings them back.', 'Switch off');
    if (!ok) return;
    setBusy(p.employee_id);
    try {
      const r = await api.post('/shared-mobiles/switch-off', { employee_id: p.employee_id, number: g.number, reason: `Duplicate record — shares ${g.number}` });
      setNote(r.data.message); setErr(''); await load();
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not switch off'); }
    finally { setBusy(''); }
  };
  const enable = async (o: Off) => {
    if (!(await confirmDialog(`Enable ${o.name} (${o.employee_id}) again?`, 'They can sign in and get messages again.', 'Enable'))) return;
    setBusy(o.employee_id);
    try { setNote((await api.post('/shared-mobiles/enable', { employee_id: o.employee_id })).data.message); setErr(''); await load(); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not enable'); }
    finally { setBusy(''); }
  };
  const groups = data?.groups || [];
  const off = data?.switched_off || [];
  return (
    <SafeAreaView style={s.container} testID="shared-mobiles-screen">
      <View style={s.header}>
        <BackButton testID="shared-mobiles-back" />
        <View style={{ flex: 1 }}><Text style={s.title}>Shared mobiles</Text><Text style={s.sub}>Staff records that carry the same mobile number</Text></View>
      </View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 10 }} refreshControl={<RefreshControl refreshing={loading && !!data} onRefresh={load} tintColor={Colors.primary} />}>
        <View style={s.modes}>
          {MODES.map(([k, l]) => (
            <TouchableOpacity key={k} onPress={() => setMode(k)} style={[s.chip, mode === k && s.chipOn]} testID={`shared-mobiles-mode-${k}`}>
              <Text style={[s.chipTxt, mode === k && { color: '#fff' }]}>{l}</Text>
            </TouchableOpacity>
          ))}
        </View>
        {!!note && <Text style={s.ok} testID="shared-mobiles-note">{note}</Text>}
        {!!err && <Text style={s.err} testID="shared-mobiles-error">{err}</Text>}
        {loading && !data && <ActivityIndicator color={Colors.primary} style={{ marginTop: 24 }} />}
        {data && <Text style={s.summary} testID="shared-mobiles-summary">{groups.length ? `${groups.length} number${groups.length === 1 ? '' : 's'} on ${data.records} staff records` : 'No number is on two active staff records.'}</Text>}
        {groups.map((g, gi) => <GroupCard key={g.number} g={g} gi={gi} mode={mode} busy={busy} onOff={switchOff} />)}
        {data && groups.length > 0 && <Text style={s.hint}>WhatsApp now goes once per number. Switch off a record only when it is a duplicate of the same person.</Text>}
        {off.length > 0 && <OffList off={off} busy={busy} onEnable={enable} />}
      </ScrollView>
    </SafeAreaView>
  );
}

function OffList({ off, busy, onEnable }: { off: Off[]; busy: string; onEnable: (o: Off) => void }) {
  return (
    <View style={s.offCard} testID="shared-mobiles-off-list">
      <Text style={s.offHead}>Switched off here ({off.length})</Text>
      {off.map((o) => (
        <View key={o.employee_id} style={s.row} testID={`shared-mobiles-off-${o.employee_id}`}>
          <View style={{ flex: 1 }}>
            <Text style={s.name}>{o.name} <Text style={s.meta}>({o.employee_id})</Text></Text>
            <Text style={s.meta}>{ddmm(o.at)}{o.by ? ` by ${o.by}` : ''}{o.reason ? ` · ${o.reason}` : ''}</Text>
          </View>
          <TouchableOpacity style={s.onBtn} disabled={!!busy} onPress={() => onEnable(o)} testID={`shared-mobiles-enable-${o.employee_id}`}>
            {busy === o.employee_id ? <ActivityIndicator size="small" color="#fff" /> : <Text style={s.offTxt}>Enable again</Text>}
          </TouchableOpacity>
        </View>
      ))}
    </View>
  );
}

function GroupCard({ g, gi, mode, busy, onOff }: { g: Group; gi: number; mode: string; busy: string; onOff: (g: Group, p: Person) => void }) {
  return (
    <View style={s.card} testID={`shared-mobiles-group-${gi}`}>
      <View style={s.cardHead}><Ionicons name="phone-portrait-outline" size={15} color="#9D174D" /><Text style={s.number}>{g.number}</Text><Text style={s.count}>{g.count} records</Text></View>
      {g.people.map((p) => (
        <View key={`${p.employee_id}-${p.field}`} style={s.row} testID={`shared-mobiles-row-${p.employee_id}-${gi}`}>
          <View style={{ flex: 1 }}>
            <Text style={s.name}>{p.name} <Text style={s.meta}>({p.employee_id})</Text></Text>
            <Text style={s.meta}>{[p.role, p.designation, p.branch].filter(Boolean).join(' · ')}</Text>
            <Text style={s.meta}>{p.field}{mode === 'all' && p.used_for_messages ? ' · messages go here' : ''} · last on the app {ddmm(p.last_seen)}</Text>
          </View>
          {p.locked ? <Text style={s.locked} testID={`shared-mobiles-locked-${p.employee_id}-${gi}`}>{p.locked}</Text> : (
            <TouchableOpacity style={s.offBtn} disabled={!!busy} onPress={() => onOff(g, p)} testID={`shared-mobiles-switch-off-${p.employee_id}-${gi}`}>
              {busy === p.employee_id ? <ActivityIndicator size="small" color="#fff" /> : <Text style={s.offTxt}>Switch off</Text>}
            </TouchableOpacity>
          )}
        </View>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  title: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  sub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 3 },
  modes: { flexDirection: 'row', gap: 6, flexWrap: 'wrap' },
  chip: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 6, backgroundColor: '#fff' },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: '#475569' },
  summary: { fontSize: 13.5, fontWeight: '800', color: '#9D174D' },
  hint: { fontSize: 12, color: Colors.textSecondary, lineHeight: 17 },
  ok: { fontSize: 12.5, color: '#047857', fontWeight: '700' },
  err: { fontSize: 13, color: '#B91C1C', fontWeight: '600' },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: '#FBCFE8', padding: 12, gap: 8 },
  cardHead: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  number: { fontSize: 14.5, fontWeight: '800', color: Colors.textPrimary, flex: 1 },
  count: { fontSize: 11.5, color: '#9D174D', fontWeight: '700' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: Colors.border, paddingTop: 8 },
  name: { fontSize: 13.5, fontWeight: '700', color: Colors.textPrimary },
  meta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 1, fontWeight: '400' },
  locked: { fontSize: 10.5, color: Colors.textDisabled, maxWidth: 120, textAlign: 'right' },
  offBtn: { backgroundColor: '#F97316', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 7, minWidth: 84, alignItems: 'center' },
  offTxt: { color: '#fff', fontWeight: '800', fontSize: 12 },
  onBtn: { backgroundColor: '#047857', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 7, minWidth: 96, alignItems: 'center' },
  offCard: { backgroundColor: '#FFF7ED', borderRadius: 14, borderWidth: 1, borderColor: '#FED7AA', padding: 12, gap: 8 },
  offHead: { fontSize: 13, fontWeight: '800', color: '#9A3412' },
});
