/** pt.355 — expense claims on a trip: list · file / edit · receipts · line-manager decision · Accounts settlement */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as DocumentPicker from 'expo-document-picker';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { st, notify, confirmAsk, openFile, postFile, snapPhoto, Amt, CurText, Pill, CommentSheet, ddmmyyyy, dateTime, TRAVEL_BLUE } from './shared';
import { ClaimForm } from './ClaimForm';

const CLAIM_COLOR: Record<string, string> = { submitted: '#0369A1', approved: '#7C3AED', returned: '#D97706', rejected: '#DC2626', settled: '#16A34A', withdrawn: '#6B7280' };
const SHOW_FOR = ['booked', 'bill_submitted', 'paid'];
const showClaims = (d: any) => SHOW_FOR.includes(d.status) || (d.travel_mode === 'ground' && d.status === 'approved');

function Claim({ c, d, reload }: { c: any; d: any; reload: () => void }) {
  const [mode, setMode] = useState<'approve' | 'return' | 'reject' | 'settle' | null>(null);
  const [edit, setEdit] = useState(false);
  const [busy, setBusy] = useState(false);
  const can = c.can || {};
  const receipt = async (itemId: string) => {
    try {
      const r = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'image/*'], multiple: false, copyToCacheDirectory: true });
      if (r.canceled || !r.assets?.[0]) return;
      setBusy(true);
      await postFile(`/travel/claims/${c.claim_id}/receipt?item_id=${encodeURIComponent(itemId)}`, r.assets[0].uri, r.assets[0].name, r.assets[0].mimeType || 'application/pdf');
      reload();
    } catch (e: any) { notify('Upload failed', e?.response?.data?.detail || 'Could not upload the receipt'); } finally { setBusy(false); }
  };
  const snap = async (itemId: string) => {
    try {
      const p = await snapPhoto();
      if (!p) return;
      setBusy(true);
      await postFile(`/travel/claims/${c.claim_id}/receipt?item_id=${encodeURIComponent(itemId)}`, p.uri, p.name, p.type);
      reload();
    } catch (e: any) { notify('Upload failed', e?.response?.data?.detail || 'Could not upload the receipt photo'); } finally { setBusy(false); }
  };
  const withdraw = async () => {
    if (!(await confirmAsk(`Withdraw claim ${c.number}?`))) return;
    try { await api.post(`/travel/claims/${c.claim_id}/withdraw`, {}); reload(); } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not withdraw'); }
  };
  const go = async (comment: string) => {
    if (mode === 'settle') await api.post(`/travel/claims/${c.claim_id}/settle`, { payment_ref: comment });
    else await api.post(`/travel/claims/${c.claim_id}/decide`, { action: mode, comment });
    notify('Done', mode === 'settle' ? 'Claim settled' : mode === 'approve' ? 'Claim approved — sent to Accounts' : mode === 'return' ? 'Returned to the traveler' : 'Claim rejected');
    reload();
  };
  return (
    <View style={{ borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 10, gap: 6 }} testID={`claim-${c.number}`}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <Text style={{ fontWeight: '800', fontSize: 13.5, color: Colors.textPrimary, fontVariant: ['tabular-nums'] }}>{c.number}</Text>
        <Pill text={c.status_label} color={CLAIM_COLOR[c.status] || '#6B7280'} testID={`claim-${c.number}-status`} />
        {c.mismatches > 0 && <Pill text={`${c.mismatches} receipt mismatch${c.mismatches > 1 ? 'es' : ''}`} color="#B45309" testID={`claim-${c.number}-mismatches`} />}
        {c.confirmed_mismatches > 0 && <Pill text={`${c.confirmed_mismatches} difference${c.confirmed_mismatches > 1 ? 's' : ''} confirmed`} color="#4338CA" testID={`claim-${c.number}-confirmed`} />}
        <View style={{ flex: 1 }} />
        <Amt v={c.net_payable} cur={c.currency} size={15} testID={`claim-${c.number}-net`} />
      </View>
      <Text style={st.hint}>{c.name} · submitted {dateTime(c.submitted_at)}{c.advance_deducted > 0 ? ' · advance deducted' : ''}</Text>
      {(c.items || []).map((it: any) => (
        <View key={it.item_id} style={{ paddingVertical: 4, borderTopWidth: 0.5, borderTopColor: Colors.border, gap: 3 }} testID={`claim-item-${it.item_id}`}>
          <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 6 }}>
            <Text style={{ flex: 1, fontSize: 12.5, color: Colors.textPrimary }}><Text style={{ fontWeight: '700' }}>{it.type_label}</Text> · {it.description}{it.date ? ` · ${ddmmyyyy(it.date)}` : ''}</Text>
            <Amt v={it.amount} cur={c.currency} size={12.5} bold={false} />
          </View>
          {it.receipt_check?.status === 'mismatch' && (
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#FEF3C7', borderRadius: 6, paddingHorizontal: 8, paddingVertical: 4 }} testID={`claim-item-${it.item_id}-mismatch`}>
              <Ionicons name="alert-circle-outline" size={13} color="#B45309" /><Text style={{ fontSize: 11.5, fontWeight: '700', color: '#92400E', flex: 1 }}>{it.receipt_check.note}</Text>
            </View>
          )}
          {it.receipt_check?.status === 'confirmed' && (
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#EEF2FF', borderRadius: 6, paddingHorizontal: 8, paddingVertical: 4 }} testID={`claim-item-${it.item_id}-confirmed`}>
              <Ionicons name="hand-left-outline" size={13} color="#4338CA" /><Text style={{ fontSize: 11.5, fontWeight: '700', color: '#3730A3', flex: 1 }}>{it.receipt_check.note}</Text>
            </View>
          )}
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
            {it.receipt_check?.status === 'match' && <View style={{ flexDirection: 'row', alignItems: 'center', gap: 3 }} testID={`claim-item-${it.item_id}-match`}><Ionicons name="checkmark-circle" size={13} color="#16A34A" /><Text style={{ fontSize: 11, color: '#16A34A', fontWeight: '700' }}>matches receipt</Text></View>}
            {(it.receipts || []).map((f: any) => <TouchableOpacity key={f.file_id} onPress={() => openFile(f.file_id)} style={{ flexDirection: 'row', alignItems: 'center', gap: 3 }} testID={`receipt-${f.file_id}`}><Ionicons name="receipt-outline" size={13} color={TRAVEL_BLUE} /><Text style={{ fontSize: 11.5, color: TRAVEL_BLUE, fontWeight: '700' }} numberOfLines={1}>{f.name}</Text></TouchableOpacity>)}
            {can.receipt && <TouchableOpacity onPress={() => snap(it.item_id)} disabled={busy} style={{ flexDirection: 'row', alignItems: 'center', gap: 3 }} testID={`claim-item-${it.item_id}-snap`}><Ionicons name="camera-outline" size={14} color={TRAVEL_BLUE} /><Text style={{ fontSize: 11.5, color: TRAVEL_BLUE, fontWeight: '700' }}>{busy ? 'Uploading…' : 'Snap'}</Text></TouchableOpacity>}
            {can.receipt && <TouchableOpacity onPress={() => receipt(it.item_id)} disabled={busy} testID={`claim-item-${it.item_id}-receipt`}><Text style={{ fontSize: 11.5, color: TRAVEL_BLUE, fontWeight: '700' }}>+ Add receipt</Text></TouchableOpacity>}
          </View>
        </View>
      ))}
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', borderTopWidth: 0.5, borderTopColor: Colors.border, paddingTop: 4 }}><Text style={st.hint}>Total {c.advance_deducted > 0 ? '· advance deducted ' : ''}</Text><View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 6 }}><Amt v={c.total} cur={c.currency} size={12.5} bold={false} />{c.advance_deducted > 0 && <Amt v={-c.advance_deducted} cur={c.currency} size={12.5} bold={false} color="#DC2626" />}</View></View>
      {!!c.note && <Text style={{ fontSize: 12, color: Colors.textSecondary }}>Note: {c.note}</Text>}
      {c.decision && <CurText text={`${c.decision.action === 'approve' ? 'Approved' : c.decision.action === 'return' ? 'Returned' : 'Rejected'} by ${c.decision.by?.name} · ${dateTime(c.decision.at)}${c.decision.comment ? ` — ${c.decision.comment}` : ''}`} style={{ fontSize: 12, color: c.decision.action === 'approve' ? '#16A34A' : '#B45309', fontWeight: '600' }} testID={`claim-${c.number}-decision`} />}
      {c.settlement && <Text style={{ fontSize: 12, color: '#16A34A', fontWeight: '600' }} testID={`claim-${c.number}-settlement`}>Paid by {c.settlement.by?.name} · ref {c.settlement.payment_ref} · {ddmmyyyy(c.settlement.paid_on)}</Text>}
      {(can.decide || can.settle || can.edit || can.withdraw) && (
        <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap', marginTop: 2 }}>
          {can.decide && <>
            <TouchableOpacity style={[st.btn, { flex: 1, backgroundColor: '#16A34A', paddingVertical: 9 }]} onPress={() => setMode('approve')} testID={`claim-${c.number}-approve`}><Ionicons name="checkmark" size={15} color="#fff" /><Text style={st.btnTxt}>Approve</Text></TouchableOpacity>
            <TouchableOpacity style={[st.btnGhost, { paddingVertical: 8 }]} onPress={() => setMode('return')} testID={`claim-${c.number}-return`}><Text style={st.btnGhostTxt}>Return</Text></TouchableOpacity>
            <TouchableOpacity style={[st.btnDanger, { paddingVertical: 8 }]} onPress={() => setMode('reject')} testID={`claim-${c.number}-reject`}><Text style={st.btnDangerTxt}>Reject</Text></TouchableOpacity>
          </>}
          {can.settle && <TouchableOpacity style={[st.btn, { flex: 1, paddingVertical: 9 }]} onPress={() => setMode('settle')} testID={`claim-${c.number}-settle`}><Ionicons name="cash-outline" size={15} color="#fff" /><Text style={st.btnTxt}>Settle · record payment</Text></TouchableOpacity>}
          {can.edit && <TouchableOpacity style={[st.btnGhost, { flex: 1, paddingVertical: 8 }]} onPress={() => setEdit(true)} testID={`claim-${c.number}-edit`}><Ionicons name="create-outline" size={15} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Edit & resubmit</Text></TouchableOpacity>}
          {can.withdraw && <TouchableOpacity style={[st.btnDanger, { paddingVertical: 8 }]} onPress={withdraw} testID={`claim-${c.number}-withdraw`}><Text style={st.btnDangerTxt}>Withdraw</Text></TouchableOpacity>}
        </View>
      )}
      <CommentSheet visible={!!mode} title={mode === 'settle' ? `Settle ${c.number} — payment reference` : mode === 'approve' ? `Approve ${c.number}` : mode === 'return' ? `Return ${c.number} to the traveler` : `Reject ${c.number}`}
        hint={mode === 'settle' ? 'Enter the bank / cash payment reference. The traveler and the approver are told.' : undefined} need={mode !== 'approve'} danger={mode === 'reject'}
        submitLabel={mode === 'settle' ? 'Mark as paid' : mode === 'approve' ? 'Approve' : mode === 'return' ? 'Return' : 'Reject'} onClose={() => setMode(null)} onSubmit={go} testID="claim-sheet" />
      <ClaimForm visible={edit} d={d} claim={c} onClose={() => setEdit(false)} onSaved={reload} />
    </View>
  );
}

export function ClaimsCard({ d, reload }: { d: any; reload: () => void }) {
  const [data, setData] = useState<any>(null);
  const [open, setOpen] = useState(false);
  const show = showClaims(d);
  const load = useCallback(async () => { if (!show) return; try { const r = await api.get(`/travel/requests/${d.trip_id}/claims`); setData(r.data); } catch { /* keep */ } }, [d.trip_id, d.status, show]);
  useEffect(() => { load(); }, [load, d.updated_at]);
  if (!show || !data) return null;
  const claims: any[] = data.claims || [];
  if (!claims.length && !data.can_claim && !data.blocked) return null;
  return (
    <View style={st.card} testID="claims-card">
      <View style={{ flexDirection: 'row', alignItems: 'center' }}><Text style={[st.section, { flex: 1 }]}>Expense claims{claims.length ? ` · ${claims.length}` : ''}</Text></View>
      {!claims.length && <Text style={st.hint}>No claims yet. Per diem is suggested automatically; add taxi, meals, visa or other out-of-pocket costs and attach receipts.</Text>}
      {claims.map((c) => <Claim key={c.claim_id} c={c} d={d} reload={() => { load(); reload(); }} />)}
      {data.can_claim && <TouchableOpacity style={st.btn} onPress={() => setOpen(true)} testID="claim-new"><Ionicons name="wallet-outline" size={16} color="#fff" /><Text style={st.btnTxt}>File an expense claim</Text></TouchableOpacity>}
      {!!data.blocked && !data.can_claim && <Text style={st.hint} testID="claims-blocked">{data.blocked}</Text>}
      <ClaimForm visible={open} d={d} onClose={() => setOpen(false)} onSaved={() => { load(); reload(); }} />
    </View>
  );
}
