/** pt.355 — file / edit an expense claim: per diem auto-suggested, out-of-pocket lines, advance deducted → net payable */
import React, { useEffect, useState } from 'react';
import { View, Text, TouchableOpacity, TextInput, Modal, ScrollView, ActivityIndicator, Image } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { st, Amt, CurName, CurText, Chips, Field, Row, ddmmyyyy, snapPhoto, postFile, notify, Snap, TRAVEL_BLUE } from './shared';

type Ocr = { note: string; currency?: string | null; ok: boolean; reading?: boolean };
type Item = { item_id?: string; type: string; description: string; date: string; amount: string; photo?: Snap | null; ocr?: Ocr | null; suggested?: boolean; bill_id?: string; bill_name?: string; ocrRaw?: any };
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
      else { setCur(r.data.currency); setNote(''); setItems([...(r.data.items || []).map((i: any) => ({ type: i.type, description: i.description, date: toInput(i.date), amount: String(i.amount), suggested: !i.bill_id, bill_id: i.bill_id, bill_name: i.bill_name, ocr: i.bill_id ? { ok: !!i.bill_ocr?.ok, currency: i.bill_ocr?.currency, note: i.bill_ocr?.ok ? 'Read from the bill you attached — check the figures' : 'Bill attached · amount not read — type it' } : undefined })), blank()]); }
    }).catch((e) => setErr(e?.response?.data?.detail || 'Could not load the claim details'));
  }, [visible]);
  const total = items.reduce((a, i) => a + (Number(i.amount) || 0), 0);
  const adv = Number(sug?.advance || 0);
  // typing into a suggested (estimate) line makes it the traveler's own — OCR then stops overriding it
  const upd = (idx: number, k: keyof Item, v: string) => setItems((r) => r.map((x, j) => (j === idx ? { ...x, [k]: v, ...(k === 'amount' || k === 'date' || k === 'description' ? { suggested: false } : {}) } : x)));
  const patch = (idx: number, p: Partial<Item>) => setItems((r) => r.map((x, j) => (j === idx ? { ...x, ...p } : x)));
  const snap = async (idx: number) => {
    let p: Snap | null = null;
    try { p = await snapPhoto(); } catch { notify('Camera', 'Could not open the camera.'); return; }
    if (!p) return;
    patch(idx, { photo: p, ocr: { note: 'Reading the receipt…', ok: false, reading: true } });
    // pt.369 — vision OCR pre-fills amount / date / merchant; the traveler can still edit everything
    try {
      const r = await postFile('/travel/receipts/read', p.uri, p.name, p.type);
      setItems((rows) => rows.map((x, j) => {
        if (j !== idx) return x;
        const fresh = !x.description.trim() && !(Number(x.amount) > 0);
        const est = !!x.suggested;   // estimate line (e.g. ground fare from the request) → the receipt's real figures win
        return {
          ...x,
          suggested: false,
          amount: r.ok && (est || !(Number(x.amount) > 0)) ? String(r.amount) : x.amount,
          date: r.date_ddmmyyyy && (est || !x.date.trim()) ? r.date_ddmmyyyy : x.date,
          description: r.merchant && (est || !x.description.trim()) ? (est && x.description.trim() ? `${x.description.trim()} · ${r.merchant}` : r.merchant) : x.description,
          type: fresh && r.type && x.type !== 'per_diem' ? r.type : x.type,
          ocr: { ok: !!r.ok, currency: r.currency, note: r.ok ? 'Read from the receipt — check the figures' : (r.note || 'Could not read the receipt — type the amount') },
          ocrRaw: r,
        };
      }));
    } catch (e: any) { patch(idx, { ocr: { ok: false, note: e?.response?.data?.detail || 'Could not read the receipt — type the amount' } }); }
  };
  const submit = async () => {
    const kept = items.filter((i) => Number(i.amount) > 0);
    const lines = kept.map((i) => ({ item_id: i.item_id, type: i.type, description: i.description.trim(), date: i.date.trim() || null, amount: Number(i.amount), bill_id: i.bill_id || null }));
    if (!lines.length) { setErr('Add at least one expense line with an amount'); return; }
    setBusy(true); setErr('');
    try {
      const r = claim ? await api.put(`/travel/claims/${claim.claim_id}`, { currency: cur, items: lines, note }) : await api.post(`/travel/requests/${d.trip_id}/claims`, { currency: cur, items: lines, note });
      // pt.368 — receipts snapped while filling the form go straight onto their lines (same order as sent)
      const saved = r.data?.items || [];
      let failed = 0;
      for (let i = 0; i < kept.length; i++) {
        const ph = kept[i].photo; const id = saved[i]?.item_id;
        if (!ph || !id) continue;
        try { await postFile(`/travel/claims/${r.data.claim_id}/receipt?item_id=${encodeURIComponent(id)}`, ph.uri, ph.name, ph.type, kept[i].ocrRaw ? { ocr_json: JSON.stringify(kept[i].ocrRaw) } : undefined); } catch { failed += 1; }
      }
      if (failed) notify('Claim saved', `${failed} receipt photo(s) could not be uploaded — add them from the claim with "+ Add receipt".`);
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
                  {it.type !== 'per_diem' && it.bill_id && (
                    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }} testID={`claim-line-${i}-bill`}>
                      <Ionicons name="receipt-outline" size={14} color="#16A34A" />
                      <Text style={{ fontSize: 11.5, fontWeight: '700', color: '#16A34A', flex: 1 }} numberOfLines={2}>Taxi bill attached · {it.bill_name}{it.ocr ? ` · ${it.ocr.note}` : ''}</Text>
                    </View>
                  )}
                  {it.type !== 'per_diem' && !it.bill_id && (
                    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
                      {it.photo ? (
                        <>
                          <Image source={{ uri: it.photo.uri }} style={{ width: 44, height: 44, borderRadius: 8, backgroundColor: '#EEF2FF' }} testID={`claim-line-${i}-photo`} />
                          <View style={{ flex: 1, gap: 2 }}>
                            <Text style={st.hint} numberOfLines={1}>Receipt photo attached · uploads with the claim</Text>
                            {!!it.ocr && (
                              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 5 }} testID={`claim-line-${i}-ocr`}>
                                {it.ocr.reading ? <ActivityIndicator size="small" color={TRAVEL_BLUE} /> : <Ionicons name={it.ocr.ok ? 'sparkles-outline' : 'alert-circle-outline'} size={13} color={it.ocr.ok ? TRAVEL_BLUE : '#D97706'} />}
                                <Text style={{ fontSize: 11.5, fontWeight: '700', color: it.ocr.ok ? TRAVEL_BLUE : '#D97706', flex: 1 }} numberOfLines={2}>{it.ocr.note}{it.ocr.ok && it.ocr.currency && it.ocr.currency !== cur ? ` · receipt is in ${it.ocr.currency}, claim is in ${cur}` : ''}</Text>
                              </View>
                            )}
                          </View>
                          <TouchableOpacity onPress={() => upd(i, 'photo', null as any)} testID={`claim-line-${i}-photo-remove`}><Ionicons name="close-circle" size={20} color="#DC2626" /></TouchableOpacity>
                        </>
                      ) : (
                        <TouchableOpacity onPress={() => snap(i)} style={{ flexDirection: 'row', alignItems: 'center', gap: 6, paddingVertical: 6, paddingHorizontal: 10, borderRadius: 999, borderWidth: 1, borderColor: '#C7D2FE', backgroundColor: '#F5F7FF' }} testID={`claim-line-${i}-snap`}>
                          <Ionicons name="camera-outline" size={16} color={TRAVEL_BLUE} /><Text style={{ fontSize: 12.5, fontWeight: '700', color: TRAVEL_BLUE }}>Snap receipt</Text>
                        </TouchableOpacity>
                      )}
                    </View>
                  )}
                </View>
              ))}
              <TouchableOpacity style={st.btnGhost} onPress={() => setItems((r) => [...r, blank()])} testID="claim-add-line"><Ionicons name="add" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Add expense line</Text></TouchableOpacity>
              <Field label="Note (optional)"><TextInput style={[st.input, { minHeight: 56, textAlignVertical: 'top' }]} value={note} onChangeText={setNote} multiline placeholderTextColor={Colors.textDisabled} testID="claim-note" /></Field>
              <View style={[st.info, { gap: 4 }]} testID="claim-totals">
                <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><Text style={st.infoTxt}>Total claimed</Text><Amt v={total} cur={cur} size={14} testID="claim-total" /></View>
                {adv > 0 && <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><Text style={st.infoTxt}>Advance received (deducted)</Text><Amt v={-adv} cur={sug?.advance_currency || cur} size={13} bold={false} /></View>}
                <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><Text style={[st.infoTxt, { fontWeight: '800' }]}>Net payable to you</Text><Amt v={total - adv} cur={cur} size={15} testID="claim-net" /></View>
                {adv > 0 && sug?.advance_currency !== cur && <Text style={st.hint}>The advance was paid in {sug?.advance_currency} — Accounts converts it at the Settings rate.</Text>}
                <Text style={st.hint}>Snap a photo of each receipt now, or add it later from the claim. Your line approver (store head / HOD) approves, then Accounts settles.</Text>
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
