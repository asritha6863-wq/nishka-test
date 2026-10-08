/** pt.334 — Spare device check (IT side of a hardware / device-request ticket): in-stock IT Assets for that device type,
 *  one-tap hand-over to the person the ticket is for, or register a spare on the spot and hand it over. */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { notify } from '../assets/shared';

type Reserved = { ticket_id: string; ticket_number: string; by_name: string; at_ddmm: string; days_left: number; mine: boolean; note: string } | null;
type Spare = { asset_id: string; tag: string; type: string; type_label: string; brand: string; model: string; serial: string; branch: string; condition: string; purchased_ddmm: string; same_store: boolean; reserved: Reserved };
type Payload = { device_type: string | null; type_label: string; store: string; spares: Spare[]; can_act: boolean; beneficiary: { employee_id: string; name: string }; types: { key: string; label: string }[]; conditions: string[]; handed: any; reserved: Spare | null; reserve_days: number };

export function SparesBlock({ ticketId, onChanged }: { ticketId: string; onChanged: () => void }) {
  const [data, setData] = useState<Payload | null>(null);
  const [busy, setBusy] = useState('');
  const [reg, setReg] = useState(false);
  const [form, setForm] = useState({ type: '', brand: '', model: '', serial: '', condition: 'good', note: '' });
  const load = useCallback(async () => {
    try { const r = await api.get(`/tickets/${ticketId}/spares`); setData(r.data); if (r.data?.device_type) setForm((f) => ({ ...f, type: f.type || r.data.device_type })); } catch { setData(null); }
  }, [ticketId]);
  useEffect(() => { load(); }, [load]);
  if (!data || !data.can_act) return null;

  const handover = async (a: Spare) => {
    setBusy(a.asset_id);
    try {
      await api.post(`/tickets/${ticketId}/spares/${a.asset_id}/handover`, { note: '' });
      notify('Spare handed over', `${a.tag} → ${data.beneficiary.name}. They confirm receipt in My Assets; the ticket closes then.`);
      await load(); onChanged();
    } catch (e: any) { notify('Could not hand over', e?.response?.data?.detail || 'Please try again'); }
    finally { setBusy(''); }
  };
  // pt.339 — set a spare aside while it is being prepared (other tickets see it greyed and cannot take it)
  const reserve = async (a: Spare, release = false) => {
    setBusy(a.asset_id);
    try {
      await api.post(`/tickets/${ticketId}/spares/${a.asset_id}/${release ? 'release' : 'reserve'}`, { note: '' });
      notify(release ? 'Reservation released' : 'Spare reserved', release ? `${a.tag} is back in the pool.` : `${a.tag} is set aside for this ticket — released automatically after ${data.reserve_days} days if not handed over. ${data.beneficiary.name} has been told it is being prepared.`);
      await load(); onChanged();
    } catch (e: any) { notify(release ? 'Could not release' : 'Could not reserve', e?.response?.data?.detail || 'Please try again'); }
    finally { setBusy(''); }
  };
  const register = async () => {
    if (!form.type) { notify('Device type', 'Pick the device type first'); return; }
    if (!form.brand.trim() && !form.model.trim()) { notify('Brand or model', 'Give at least the brand or the model'); return; }
    setBusy('register');
    try {
      const r = await api.post(`/tickets/${ticketId}/spares/register`, { ...form, hand_over: true });
      notify('Registered & handed over', `${r.data?.asset?.tag} → ${data.beneficiary.name}.`);
      setReg(false); await load(); onChanged();
    } catch (e: any) { notify('Could not register', e?.response?.data?.detail || 'Please try again'); }
    finally { setBusy(''); }
  };

  return (
    <View style={styles.card} testID="ticket-spares">
      <View style={styles.head}>
        <Ionicons name="cube-outline" size={16} color="#0F766E" />
        <Text style={styles.title} testID="ticket-spares-title">Spares in IT stock · {data.type_label}{data.spares.length ? ` (${data.spares.length})` : ''}</Text>
      </View>
      <Text style={styles.hint} testID="ticket-spares-hint">Hand one over to {data.beneficiary.name} instead of buying — they tap Received in My Assets and the ticket closes.</Text>
      {data.spares.length === 0 && <Text style={styles.empty} testID="ticket-spares-empty">No spare {data.type_label.toLowerCase()} in IT stock{data.device_type ? '' : ' matching this request'} — keep “Replace (buy)” and send to Procurement, or register a spare below.</Text>}
      {data.spares.map((a) => {
        const other = !!a.reserved && !a.reserved.mine;
        const mine = !!a.reserved && a.reserved.mine;
        return (
          <View key={a.asset_id} style={[styles.row, other && styles.rowOther, mine && styles.rowMine]} testID={`ticket-spare-${a.tag}`}>
            <View style={{ flex: 1, minWidth: 0 }}>
              <Text style={[styles.tag, other && { color: Colors.textSecondary }]}>{a.tag} <Text style={styles.meta}>· {[a.brand, a.model].filter(Boolean).join(' ')}</Text></Text>
              <Text style={styles.meta} numberOfLines={1}>{a.branch}{a.same_store ? ' (this store)' : ''} · {a.condition}{a.serial ? ` · SN ${a.serial}` : ''}{a.purchased_ddmm ? ` · bought ${a.purchased_ddmm}` : ''}</Text>
              {other && <Text style={styles.resOther} testID={`ticket-spare-reserved-${a.tag}`}><Ionicons name="lock-closed" size={11} color="#B45309" /> Reserved for {a.reserved!.ticket_number} ({a.reserved!.by_name.split(' ')[0]}, {a.reserved!.at_ddmm}){a.reserved!.days_left ? ` · frees in ${a.reserved!.days_left} d` : ''}</Text>}
              {mine && <Text style={styles.resMine} testID={`ticket-spare-reserved-${a.tag}`}><Ionicons name="bookmark" size={11} color="#0F766E" /> Reserved for this ticket · {a.reserved!.at_ddmm} · frees in {a.reserved!.days_left} d if not handed over</Text>}
            </View>
            {other ? (
              <View style={[styles.btn, styles.btnOff]}><Ionicons name="lock-closed-outline" size={14} color="#9CA3AF" /><Text style={[styles.btnTxt, { color: '#9CA3AF' }]}>Reserved</Text></View>
            ) : (
              <View style={{ gap: 6, alignItems: 'flex-end' }}>
                <TouchableOpacity style={styles.btn} onPress={() => handover(a)} disabled={!!busy} testID={`ticket-spare-handover-${a.tag}`}>
                  {busy === a.asset_id ? <ActivityIndicator size="small" color="#fff" /> : <><Ionicons name="hand-left-outline" size={14} color="#fff" /><Text style={styles.btnTxt}>Hand over</Text></>}
                </TouchableOpacity>
                {mine ? (
                  <TouchableOpacity style={styles.ghost} onPress={() => reserve(a, true)} disabled={!!busy} testID={`ticket-spare-release-${a.tag}`}><Text style={styles.ghostTxt}>Release</Text></TouchableOpacity>
                ) : !data.reserved ? (
                  <TouchableOpacity style={styles.ghost} onPress={() => reserve(a)} disabled={!!busy} testID={`ticket-spare-reserve-${a.tag}`}><Ionicons name="bookmark-outline" size={12} color="#0F766E" /><Text style={styles.ghostTxt}>Reserve</Text></TouchableOpacity>
                ) : null}
              </View>
            )}
          </View>
        );
      })}
      {!reg ? (
        <TouchableOpacity onPress={() => setReg(true)} style={styles.linkBtn} testID="ticket-spares-register-open"><Ionicons name="add-circle-outline" size={15} color="#0F766E" /><Text style={styles.link}>Register a spare that is not in IT Assets yet</Text></TouchableOpacity>
      ) : (
        <View style={styles.regBox} testID="ticket-spares-register">
          <Text style={styles.regTitle}>Register & hand over</Text>
          <View style={styles.chips}>
            {data.types.map((t) => (
              <TouchableOpacity key={t.key} style={[styles.chip, form.type === t.key && styles.chipOn]} onPress={() => setForm({ ...form, type: t.key })} testID={`ticket-spares-type-${t.key}`}>
                <Text style={[styles.chipTxt, form.type === t.key && { color: '#fff' }]}>{t.label}</Text>
              </TouchableOpacity>
            ))}
          </View>
          <View style={styles.inputs}>
            <TextInput style={styles.input} value={form.brand} onChangeText={(v) => setForm({ ...form, brand: v })} placeholder="Brand (e.g. Dell)" placeholderTextColor={Colors.textDisabled} testID="ticket-spares-brand" />
            <TextInput style={styles.input} value={form.model} onChangeText={(v) => setForm({ ...form, model: v })} placeholder="Model" placeholderTextColor={Colors.textDisabled} testID="ticket-spares-model" />
          </View>
          <View style={styles.inputs}>
            <TextInput style={styles.input} value={form.serial} onChangeText={(v) => setForm({ ...form, serial: v })} placeholder="Serial (optional)" placeholderTextColor={Colors.textDisabled} testID="ticket-spares-serial" />
            <View style={[styles.input, { flexDirection: 'row', gap: 6, alignItems: 'center', paddingVertical: 4 }]}>
              {data.conditions.map((c) => (
                <TouchableOpacity key={c} onPress={() => setForm({ ...form, condition: c })} testID={`ticket-spares-cond-${c}`}><Text style={[styles.cond, form.condition === c && styles.condOn]}>{c}</Text></TouchableOpacity>
              ))}
            </View>
          </View>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <TouchableOpacity style={[styles.btn, { flex: 1, justifyContent: 'center' }]} onPress={register} disabled={busy === 'register'} testID="ticket-spares-register-btn">
              {busy === 'register' ? <ActivityIndicator size="small" color="#fff" /> : <><Ionicons name="checkmark" size={14} color="#fff" /><Text style={styles.btnTxt}>Register & hand over to {data.beneficiary.name.split(' ')[0]}</Text></>}
            </TouchableOpacity>
            <TouchableOpacity style={styles.cancel} onPress={() => setReg(false)} testID="ticket-spares-register-cancel"><Text style={styles.cancelTxt}>Cancel</Text></TouchableOpacity>
          </View>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderWidth: 1, borderColor: '#99F6E4', backgroundColor: '#F0FDFA', borderRadius: 12, padding: 12, marginBottom: 14 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  title: { fontSize: 13.5, fontWeight: '800', color: '#0F766E', flex: 1 },
  hint: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2, lineHeight: 16 },
  empty: { fontSize: 12, color: Colors.textSecondary, fontStyle: 'italic', marginTop: 8, lineHeight: 17 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#fff', borderRadius: 10, padding: 10, marginTop: 8 },
  rowOther: { backgroundColor: '#F9FAFB', opacity: 0.85 },
  rowMine: { borderWidth: 1.5, borderColor: '#0F766E' },
  resOther: { fontSize: 11, color: '#B45309', fontWeight: '700', marginTop: 3 },
  resMine: { fontSize: 11, color: '#0F766E', fontWeight: '700', marginTop: 3 },
  btnOff: { backgroundColor: '#E5E7EB' },
  ghost: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 8, paddingVertical: 4, borderRadius: 7, borderWidth: 1, borderColor: '#99F6E4', backgroundColor: '#fff' },
  ghostTxt: { fontSize: 11, fontWeight: '800', color: '#0F766E' },
  tag: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary },
  meta: { fontSize: 11.5, color: Colors.textSecondary, fontWeight: '500' },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#0F766E', borderRadius: 9, paddingHorizontal: 11, paddingVertical: 8 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 12 },
  linkBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, marginTop: 10 },
  link: { fontSize: 12, fontWeight: '700', color: '#0F766E', textDecorationLine: 'underline' },
  regBox: { marginTop: 10, backgroundColor: '#fff', borderRadius: 10, padding: 10, borderWidth: 1, borderColor: '#CCFBF1' },
  regTitle: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary, marginBottom: 6 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 8 },
  chip: { paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  chipOn: { backgroundColor: '#0F766E', borderColor: '#0F766E' },
  chipTxt: { fontSize: 11.5, fontWeight: '700', color: Colors.textPrimary },
  inputs: { flexDirection: 'row', gap: 8, marginBottom: 8 },
  input: { flex: 1, borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, fontSize: 12.5, color: Colors.textPrimary, backgroundColor: '#fff' },
  cond: { fontSize: 11.5, color: Colors.textSecondary, fontWeight: '700', paddingHorizontal: 6, paddingVertical: 3, borderRadius: 6 },
  condOn: { backgroundColor: '#CCFBF1', color: '#0F766E' },
  cancel: { paddingHorizontal: 12, justifyContent: 'center', borderRadius: 9, borderWidth: 1, borderColor: Colors.border },
  cancelTxt: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary },
});
