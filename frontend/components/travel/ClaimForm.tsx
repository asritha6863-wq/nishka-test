/** pt.355 — file / edit an expense claim: per diem auto-suggested, out-of-pocket lines, advance deducted → net payable */
import React, { useEffect, useState } from 'react';
import { View, Text, TouchableOpacity, TextInput, Modal, ScrollView, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { st, Amt, CurName, CurText, Chips, Field, Row, ddmmyyyy, TRAVEL_BLUE } from './shared';

type Item = { item_id?: string; type: string; description: string; date: string; amount: string };
const blank = (): Item => ({ type: 'taxi', description: '', date: '', amount: '' });
const toInput = (iso?: string | null) => (iso ? ddmmyyyy(iso) : '');

export function ClaimForm({ visible, d, claim, onClose, onSaved }: { visible: boolean; d: any; claim?: any; onClose: () => void; onSaved: () => void }) {
  const [sug, setSug] = useState<any>(null);
  const [cur, setCur] = useState('AED');
  const [items, setItems] = useState<Item[]>([]);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  useEffect(() => {
    if (!visible) return;
    setErr(''); setSug(null);
    api.get(`/travel/requests/${d.trip_id}/claims/suggest`).then((r) => {
      setSug(r.data);
      if (claim) { setCur(claim.currency); setNote(claim.note || ''); setItems((claim.items || []).map((i: any) => ({ item_id: i.item_id, type: i.type, description: i.description, date: toInput(i.date), amount: String(i.amount) }))); }
      else { setCur(r.data.currency); setNote(''); setItems([...(r.data.items || []).map((i: any) => ({ type: i.type, description: i.description, date: toInput(i.date), amount: String(i.amount) })), blank()]); }
    }).catch((e) => setErr(e?.response?.data?.detail || 'Could not load the claim details'));
  }, [visible]);
  const total = items.reduce((a, i) => a + (Number(i.amount) || 0), 0);
  const adv = Number(sug?.advance || 0);
  const upd = (idx: number, k: keyof Item, v: string) => setItems((r) => r.map((x, j) => (j === idx ? { ...x, [k]: v } : x)));
  const submit = async () => {
    const lines = items.filter((i) => Number(i.amount) > 0).map((i) => ({ item_id: i.item_id, type: i.type, description: i.description.trim(), date: i.date.trim() || null, amount: Number(i.amount) }));
    if (!lines.length) { setErr('Add at least one expense line with an amount'); return; }
    setBusy(true); setErr('');
    try {
      if (claim) await api.put(`/travel/claims/${claim.claim_id}`, { currency: cur, items: lines, note });
      else await api.post(`/travel/requests/${d.trip_id}/claims`, { currency: cur, items: lines, note });
      onSaved(); onClose();
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not submit the claim'); } finally { setBusy(false); }
  };
  const types = sug?.item_types || [];
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={st.overlay}>
        <View style={[st.sheet, { maxHeight: '94%' }]} testID="claim-form">
          <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 6 }}>
            <Text style={{ fontSize: 16, fontWeight: '800', color: Colors.textPrimary, flex: 1 }}>{claim ? `Edit claim ${claim.number}` : 'Expense claim'} · {d.number}</Text>
            <TouchableOpacity onPress={onClose} testID="claim-form-close"><Ionicons name="close" size={22} color={Colors.textPrimary} /></TouchableOpacity>
          </View>
          {!sug && !err ? <ActivityIndicator color={TRAVEL_BLUE} style={{ marginVertical: 20 }} /> : (
            <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ gap: 10, paddingBottom: 10 }}>
              {!!sug?.blocked && <View style={st.warn}><Text style={st.warnTxt} testID="claim-blocked">{sug.blocked}</Text></View>}
              <Field label="Currency"><Chips options={(sug?.currencies || ['AED', 'INR', 'USD']).map((c: string) => ({ key: c, label: c }))} value={cur} onChange={setCur} testID="claim-cur" /></Field>
              <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 6 }}><Text style={st.hint}>Amounts in</Text><CurName cur={cur} size={12} color={Colors.textSecondary} />{cur !== 'AED' && <CurText text={`· ${sug?.fx_text?.[cur] || ''}`} style={st.hint} />}</View>
              {items.map((it, i) => (
                <View key={i} style={{ borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 10, gap: 8 }} testID={`claim-line-${i}`}>
                  <View style={{ flexDirection: 'row', alignItems: 'center' }}>
                    <Text style={[st.label, { flex: 1 }]}>Line {i + 1}{it.type === 'per_diem' ? ' · per diem (suggested)' : ''}</Text>
                    <TouchableOpacity onPress={() => setItems((r) => r.filter((_, j) => j !== i))} testID={`claim-line-${i}-remove`}><Ionicons name="trash-outline" size={18} color="#DC2626" /></TouchableOpacity>
                  </View>
                  <Chips options={types} value={it.type} onChange={(k) => upd(i, 'type', k)} testID={`claim-line-${i}-type`} />
                  <TextInput style={st.input} value={it.description} onChangeText={(v) => upd(i, 'description', v)} placeholder="What was it for?" placeholderTextColor={Colors.textDisabled} testID={`claim-line-${i}-desc`} />
                  <Row>
                    <Field label="Date (DD/MM/YYYY)"><TextInput style={st.input} value={it.date} onChangeText={(v) => upd(i, 'date', v)} placeholder="DD/MM/YYYY" placeholderTextColor={Colors.textDisabled} testID={`claim-line-${i}-date`} /></Field>
                    <Field label="Amount"><TextInput style={st.input} value={it.amount} onChangeText={(v) => upd(i, 'amount', v.replace(/[^0-9.]/g, ''))} keyboardType="decimal-pad" placeholder="0.00" placeholderTextColor={Colors.textDisabled} testID={`claim-line-${i}-amount`} /></Field>
                  </Row>
                </View>
              ))}
              <TouchableOpacity style={st.btnGhost} onPress={() => setItems((r) => [...r, blank()])} testID="claim-add-line"><Ionicons name="add" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Add expense line</Text></TouchableOpacity>
              <Field label="Note (optional)"><TextInput style={[st.input, { minHeight: 56, textAlignVertical: 'top' }]} value={note} onChangeText={setNote} multiline placeholderTextColor={Colors.textDisabled} testID="claim-note" /></Field>
              <View style={[st.info, { gap: 4 }]} testID="claim-totals">
                <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><Text style={st.infoTxt}>Total claimed</Text><Amt v={total} cur={cur} size={14} testID="claim-total" /></View>
                {adv > 0 && <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><Text style={st.infoTxt}>Advance received (deducted)</Text><Amt v={-adv} cur={sug?.advance_currency || cur} size={13} bold={false} /></View>}
                <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><Text style={[st.infoTxt, { fontWeight: '800' }]}>Net payable to you</Text><Amt v={total - adv} cur={cur} size={15} testID="claim-net" /></View>
                {adv > 0 && sug?.advance_currency !== cur && <Text style={st.hint}>The advance was paid in {sug?.advance_currency} — Accounts converts it at the Settings rate.</Text>}
                <Text style={st.hint}>Add receipts after submitting — tap "Add receipt" on each line. Your line approver (store head / HOD) approves, then Accounts settles.</Text>
              </View>
              {!!err && <Text style={{ color: '#DC2626', fontSize: 12.5 }} testID="claim-form-error">{err}</Text>}
              <TouchableOpacity style={st.btn} onPress={submit} disabled={busy || !!sug?.blocked} testID="claim-submit"><Ionicons name="paper-plane-outline" size={16} color="#fff" /><Text style={st.btnTxt}>{busy ? 'Submitting…' : claim ? 'Resubmit claim' : 'Submit claim'}</Text></TouchableOpacity>
            </ScrollView>
          )}
        </View>
      </View>
    </Modal>
  );
}
