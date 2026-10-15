/** pt.355 — file / edit an expense claim: per diem auto-suggested, out-of-pocket lines, advance deducted → net payable
 *  pt.371 — Mismatch guard: lines whose amount differs from the receipt must be corrected or confirmed before submission */
import React, { useEffect, useState } from 'react';
import { View, Text, TouchableOpacity, TextInput, Modal, ScrollView, ActivityIndicator, Image } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { st, Amt, CurName, CurText, Chips, Field, Row, ddmmyyyy, snapPhoto, postFile, notify, Snap, TRAVEL_BLUE } from './shared';

type Ocr = { note: string; currency?: string | null; ok: boolean; reading?: boolean };
type Item = { item_id?: string; type: string; description: string; date: string; amount: string; photo?: Snap | null; ocr?: Ocr | null; suggested?: boolean; bill_id?: string; bill_name?: string; ocrRaw?: any; confirmed?: boolean };
type Guard = { j: number; receipt: number; line: number; desc: string };
const blank = (): Item => ({ type: 'taxi', description: '', date: '', amount: '' });
const toInput = (iso?: string | null) => (iso ? ddmmyyyy(iso) : '');
const fmt = (v: number) => v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** receipt amount the form already knows (snapped photo OCR or the pre-attached bill) vs the typed amount — same rule as the server */
const mismatchOf = (it: Item, cur: string): { receipt: number; line: number } | null => {
  const o = it.ocrRaw;
  if (!o?.ok || !(Number(o.amount) > 0) || (o.currency && o.currency !== cur)) return null;
  const line = Number(it.amount) || 0; const receipt = Number(o.amount);
  return Math.abs(line - receipt) > Math.max(0.5, 0.02 * Math.max(line, receipt)) ? { receipt, line } : null;
};

export function ClaimForm({ visible, d, claim, onClose, onSaved }: { visible: boolean; d: any; claim?: any; onClose: () => void; onSaved: () => void }) {
  const [sug, setSug] = useState<any>(null);
  const [cur, setCur] = useState('AED');
  const [items, setItems] = useState<Item[]>([]);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [guard, setGuard] = useState<Guard[] | null>(null);
  useEffect(() => {
    if (!visible) return;
    setErr(''); setSug(null); setGuard(null);
    api.get(`/travel/requests/${d.trip_id}/claims/suggest`).then((r) => {
      setSug(r.data);
      if (claim) { setCur(claim.currency); setNote(claim.note || ''); setItems((claim.items || []).map((i: any) => ({ item_id: i.item_id, type: i.type, description: i.description, date: toInput(i.date), amount: String(i.amount), bill_id: i.bill_id, ocrRaw: i.receipt_check?.receipt_amount ? { ok: true, amount: i.receipt_check.receipt_amount, currency: claim.currency } : undefined }))); }
      else { setCur(r.data.currency); setNote(''); setItems([...(r.data.items || []).map((i: any) => ({ type: i.type, description: i.description, date: toInput(i.date), amount: String(i.amount), suggested: !i.bill_id, bill_id: i.bill_id, bill_name: i.bill_name, ocrRaw: i.bill_id ? i.bill_ocr : undefined, ocr: i.bill_id ? { ok: !!i.bill_ocr?.ok, currency: i.bill_ocr?.currency, note: i.bill_ocr?.ok ? 'Read from the bill you attached — check the figures' : 'Bill attached · amount not read — type it' } : undefined })), blank()]); }
    }).catch((e) => setErr(e?.response?.data?.detail || 'Could not load the claim details'));
  }, [visible]);
  const total = items.reduce((a, i) => a + (Number(i.amount) || 0), 0);
  const adv = Number(sug?.advance || 0);
  // typing into a suggested (estimate) line makes it the traveler's own — OCR then stops overriding it; a new amount needs a fresh confirmation
  const upd = (idx: number, k: keyof Item, v: string) => setItems((r) => r.map((x, j) => (j === idx ? { ...x, [k]: v, ...(k === 'amount' || k === 'date' || k === 'description' ? { suggested: false } : {}), ...(k === 'amount' ? { confirmed: false } : {}) } : x)));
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
          suggested: false, confirmed: false,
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
  const send = async (list: Item[]) => {
    const keptIdx = list.map((_, j) => j).filter((j) => Number(list[j].amount) > 0);
    const kept = keptIdx.map((j) => list[j]);
    const lines = kept.map((i) => ({ item_id: i.item_id, type: i.type, description: i.description.trim(), date: i.date.trim() || null, amount: Number(i.amount), bill_id: i.bill_id || null, confirm_mismatch: !!i.confirmed }));
    if (!lines.length) { setErr('Add at least one expense line with an amount'); return; }
    // Mismatch guard (client side): receipt figures the form already knows
    const pending: Guard[] = keptIdx.map((j) => ({ j, m: mismatchOf(list[j], cur), it: list[j] })).filter((x) => x.m && !x.it.confirmed)
      .map((x) => ({ j: x.j, receipt: x.m!.receipt, line: x.m!.line, desc: x.it.description || x.it.type }));
    if (pending.length) { setGuard(pending); return; }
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
    } catch (e: any) {
      const det = e?.response?.data?.detail;
      if (det?.code === 'receipt_mismatch') {
        // server knows receipts the form does not (bills / receipts already on the line) → same prompt
        setGuard((det.mismatches || []).map((m: any) => ({ j: keptIdx[m.index], receipt: Number(m.receipt_amount), line: Number(m.line_amount), desc: m.description || '' })));
        setItems((rows) => rows.map((x, j) => { const m = (det.mismatches || []).find((mm: any) => keptIdx[mm.index] === j); return m ? { ...x, ocrRaw: { ok: true, amount: Number(m.receipt_amount), currency: cur } } : x; }));
      } else setErr(typeof det === 'string' ? det : det?.message || 'Could not submit the claim');
    } finally { setBusy(false); }
  };
  const useReceipt = (g: Guard) => {
    const next = items.map((x, j) => (j === g.j ? { ...x, amount: String(g.receipt), confirmed: false } : x));
    setItems(next);
    const rest = (guard || []).filter((x) => x.j !== g.j);
    if (rest.length) setGuard(rest); else { setGuard(null); send(next); }
  };
  const keepMine = () => {
    const js = new Set((guard || []).map((g) => g.j));
    const next = items.map((x, j) => (js.has(j) ? { ...x, confirmed: true } : x));
    setItems(next); setGuard(null); send(next);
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
          {guard ? (
            <ScrollView contentContainerStyle={{ gap: 10, paddingBottom: 10 }} testID="claim-mismatch-guard">
              <View style={[st.warn, { flexDirection: 'row', gap: 8, alignItems: 'center' }]}>
                <Ionicons name="alert-circle-outline" size={18} color="#B45309" />
                <Text style={[st.warnTxt, { flex: 1 }]}>{guard.length} line{guard.length > 1 ? 's' : ''} differ{guard.length > 1 ? '' : 's'} from the receipt. Use the receipt amount, or confirm your figure — the approver will see both.</Text>
              </View>
              {guard.map((g) => {
                const diff = g.line - g.receipt;
                return (
                  <View key={g.j} style={{ borderWidth: 1, borderColor: '#FCD34D', backgroundColor: '#FFFBEB', borderRadius: 12, padding: 10, gap: 6 }} testID={`claim-guard-${g.j}`}>
                    <Text style={{ fontSize: 13, fontWeight: '800', color: Colors.textPrimary }} numberOfLines={2}>Line {g.j + 1} · {g.desc}</Text>
                    <Text style={{ fontSize: 12.5, color: '#92400E', fontWeight: '700' }} testID={`claim-guard-${g.j}-note`}>Receipt says {cur} {fmt(g.receipt)} — you entered {cur} {fmt(g.line)} ({diff > 0 ? 'over' : 'under'} by {fmt(Math.abs(diff))})</Text>
                    <TouchableOpacity style={[st.btn, { paddingVertical: 8 }]} onPress={() => useReceipt(g)} disabled={busy} testID={`claim-guard-${g.j}-use-receipt`}><Ionicons name="checkmark-circle-outline" size={15} color="#fff" /><Text style={st.btnTxt}>Use receipt amount · {cur} {fmt(g.receipt)}</Text></TouchableOpacity>
                  </View>
                );
              })}
              <TouchableOpacity style={[st.btnGhost, { borderColor: '#F59E0B' }]} onPress={keepMine} disabled={busy} testID="claim-guard-keep"><Ionicons name="hand-left-outline" size={15} color="#B45309" /><Text style={[st.btnGhostTxt, { color: '#B45309' }]}>{busy ? 'Submitting…' : `Keep my amount${guard.length > 1 ? 's' : ''} & submit`}</Text></TouchableOpacity>
              <TouchableOpacity style={st.btnGhost} onPress={() => setGuard(null)} disabled={busy} testID="claim-guard-back"><Ionicons name="arrow-back" size={15} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Back to the lines</Text></TouchableOpacity>
              <Text style={st.hint}>Keeping your figure is fine when the receipt is partial (e.g. a tip or toll not printed). Finance sees "Traveler confirmed the difference" on the line.</Text>
            </ScrollView>
          ) : !sug && !err ? <ActivityIndicator color={TRAVEL_BLUE} style={{ marginVertical: 20 }} /> : (
            <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ gap: 10, paddingBottom: 10 }}>
              {!!sug?.blocked && <View style={st.warn}><Text style={st.warnTxt} testID="claim-blocked">{sug.blocked}</Text></View>}
              <Field label="Currency"><Chips options={(sug?.currencies || ['AED', 'INR', 'USD']).map((c: string) => ({ key: c, label: c }))} value={cur} onChange={setCur} testID="claim-cur" /></Field>
              <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 6 }}><Text style={st.hint}>Amounts in</Text><CurName cur={cur} size={12} color={Colors.textSecondary} />{cur !== 'AED' && <CurText text={`· ${sug?.fx_text?.[cur] || ''}`} style={st.hint} />}</View>
              {items.map((it, i) => {
                const mm = mismatchOf(it, cur);
                return (
                <View key={i} style={{ borderWidth: 1, borderColor: mm && !it.confirmed ? '#FCD34D' : Colors.border, borderRadius: 12, padding: 10, gap: 8 }} testID={`claim-line-${i}`}>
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
                  {!!mm && (
                    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 5 }} testID={`claim-line-${i}-mismatch`}>
                      <Ionicons name={it.confirmed ? 'hand-left-outline' : 'alert-circle-outline'} size={13} color="#B45309" />
                      <Text style={{ fontSize: 11.5, fontWeight: '700', color: '#B45309', flex: 1 }} numberOfLines={2}>{it.confirmed ? 'You confirmed this amount differs from the receipt' : `Receipt says ${cur} ${fmt(mm.receipt)} — you'll be asked to confirm`}</Text>
                    </View>
                  )}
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
                          <TouchableOpacity onPress={() => patch(i, { photo: null, ocr: null, ocrRaw: undefined, confirmed: false })} testID={`claim-line-${i}-photo-remove`}><Ionicons name="close-circle" size={20} color="#DC2626" /></TouchableOpacity>
                        </>
                      ) : (
                        <TouchableOpacity onPress={() => snap(i)} style={{ flexDirection: 'row', alignItems: 'center', gap: 6, paddingVertical: 6, paddingHorizontal: 10, borderRadius: 999, borderWidth: 1, borderColor: '#C7D2FE', backgroundColor: '#F5F7FF' }} testID={`claim-line-${i}-snap`}>
                          <Ionicons name="camera-outline" size={16} color={TRAVEL_BLUE} /><Text style={{ fontSize: 12.5, fontWeight: '700', color: TRAVEL_BLUE }}>Snap receipt</Text>
                        </TouchableOpacity>
                      )}
                    </View>
                  )}
                </View>
                );
              })}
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
              <TouchableOpacity style={st.btn} onPress={() => send(items)} disabled={busy || !!sug?.blocked} testID="claim-submit"><Ionicons name="paper-plane-outline" size={16} color="#fff" /><Text style={st.btnTxt}>{busy ? 'Submitting…' : claim ? 'Resubmit claim' : 'Submit claim'}</Text></TouchableOpacity>
            </ScrollView>
          )}
        </View>
      </View>
    </Modal>
  );
}
