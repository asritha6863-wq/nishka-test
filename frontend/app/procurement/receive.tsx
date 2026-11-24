/**
 * pt.435 — Receive by photo: the store photographs the supplier's delivery note against an issued PO; the reader fills the
 * goods-receipt quantities line by line (matched to the PO), the store checks and posts the GRN. Route: /procurement/receive?po_id=…
 */
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator, Platform, Linking } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import * as ImagePicker from 'expo-image-picker';
import * as DocumentPicker from 'expo-document-picker';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { SignaturePad, Pt } from '../../components/SignaturePad';
import { api, authedUrl } from '../../services/api';
import { DownloadOnly } from '../../components/DownloadOnly';

type PoLine = { line_id: string; description: string; brand?: string; model?: string; qty: number; unit?: string; received_qty?: number };
type Po = { po_id: string; number: string; status: string; branch: string; pr_id?: string; supplier: { name: string }; lines: PoLine[]; can_receive?: boolean; supply_kind?: string };
type Match = { description?: string | null; qty: number; unit?: string | null; score: number; short?: boolean; over?: boolean; closed?: boolean };
type ScanRow = { line_id: string; suggested_qty: number; remaining: number; match: Match | null };
type Scan = { file?: { file_id: string; name: string }; delivery_note_no: string; received_at: string | null; supplier_name: string; supplier_matches: boolean; po_reference: string; po_reference_matches: boolean; notes: string; confidence: number | null; lines: ScanRow[]; unmatched: { description: string; qty: number; unit?: string }[]; matched_count: number; closed_count?: number; duplicate_of?: { number: string; received_at?: string | null } | null };

const qtyTxt = (n: number) => Number(n || 0).toLocaleString('en-AE', { maximumFractionDigits: 3 });
const todayISO = () => new Date().toISOString().slice(0, 10);

async function postFile(path: string, uri: string, name: string, type: string): Promise<any> {
  const fd = new FormData();
  if (Platform.OS === 'web') {
    const blob = await (await fetch(uri)).blob();
    fd.append('file', new File([blob], name, { type: type || blob.type || 'application/octet-stream' }));
  } else {
    fd.append('file', { uri, name, type: type || 'application/octet-stream' } as any);
  }
  return (await api.post(path, fd, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 150000, transformRequest: (d: any) => d })).data;
}

export default function ReceiveByPhoto() {
  const router = useRouter();
  const { po_id } = useLocalSearchParams<{ po_id: string }>();
  const [po, setPo] = useState<Po | null>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [scan, setScan] = useState<Scan | null>(null);
  const [dn, setDn] = useState('');
  const [date, setDate] = useState(todayISO());
  const [notes, setNotes] = useState('');
  const [qty, setQty] = useState<Record<string, string>>({});
  const [posting, setPosting] = useState(false);
  const [done, setDone] = useState<any>(null);
  const [dupAsk, setDupAsk] = useState(false);
  const [sig, setSig] = useState<{ strokes: Pt[][]; width: number; height: number } | null>(null);  // pt.436
  const [pad, setPad] = useState(false);
  const [sendProof, setSendProof] = useState(true);
  const [signing, setSigning] = useState(false);
  const pollProof = (grnId: string) => {  // the proof goes to the supplier in the background — refresh the done card a few times
    [4000, 9000, 16000].forEach((ms) => setTimeout(async () => { try { const rows = (await api.get(`/procurement/grns?po_id=${po_id}`, { timeout: 20000 })).data.grns || []; const g = rows.find((x: any) => x.grn_id === grnId); if (g) setDone((d: any) => (d && d.grn_id === grnId ? { ...d, proof_sent: g.proof_sent } : d)); } catch {} }, ms));
  };
  const signLater = async (strokes: Pt[][], width: number, height: number) => {
    if (!done) return;
    setSigning(true);
    try { const r = (await api.post(`/procurement/grns/${done.grn_id}/sign`, { strokes, width, height, send_proof: sendProof }, { timeout: 90000 })).data; setDone(r); setPad(false); if (r?.proof_sent?.status === 'sending') pollProof(r.grn_id); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not save the signature.'); }
    finally { setSigning(false); }
  };

  const load = useCallback(async () => {
    try {
      const p: Po = (await api.get(`/procurement/purchase-orders/${po_id}`, { timeout: 25000 })).data;
      setPo(p); setErr('');
      setQty(Object.fromEntries(p.lines.map((l) => [l.line_id, ''])));
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the purchase order'); }
  }, [po_id]);
  useEffect(() => { load(); }, [load]);

  const remaining = (l: PoLine) => Math.max(0, Number(l.qty) - Number(l.received_qty || 0));
  const applyScan = (r: Scan) => {
    setScan(r);
    if (r.delivery_note_no) setDn(r.delivery_note_no);
    if (r.received_at) setDate(r.received_at);
    if (r.notes) setNotes((n) => [n, r.notes].filter(Boolean).join(' · '));
    setQty(Object.fromEntries(r.lines.map((l) => [l.line_id, l.suggested_qty > 0 ? String(l.suggested_qty) : ''])));
  };
  const pick = async (kind: 'camera' | 'photo' | 'file') => {
    let picked: { uri: string; name: string; type: string } | null = null;
    try {
      if (kind === 'file') {
        const r = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'image/*'], multiple: false, copyToCacheDirectory: true });
        if (!r.canceled && r.assets?.[0]) picked = { uri: r.assets[0].uri, name: r.assets[0].name, type: r.assets[0].mimeType || 'application/pdf' };
      } else {
        if (Platform.OS !== 'web') {
          const { status } = kind === 'camera' ? await ImagePicker.requestCameraPermissionsAsync() : await ImagePicker.requestMediaLibraryPermissionsAsync();
          if (status !== 'granted') { setErr(kind === 'camera' ? 'Camera permission is needed to photograph the delivery note.' : 'Photo permission is needed.'); return; }
        }
        const r = kind === 'camera' ? await ImagePicker.launchCameraAsync({ quality: 0.8 }) : await ImagePicker.launchImageLibraryAsync({ mediaTypes: ImagePicker.MediaTypeOptions.Images, quality: 0.8 });
        if (!r.canceled && r.assets?.[0]) picked = { uri: r.assets[0].uri, name: (r.assets[0] as any).fileName || `delivery_note_${Date.now()}.jpg`, type: r.assets[0].mimeType || 'image/jpeg' };
      }
    } catch { setErr('Could not open the picker.'); return; }
    if (!picked) return;
    setBusy(true); setErr('');
    try { applyScan(await postFile(`/procurement/purchase-orders/${po_id}/grn-scan`, picked.uri, picked.name, picked.type)); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not read the delivery note — enter the quantities by hand.'); }
    finally { setBusy(false); }
  };
  const totalNow = useMemo(() => Object.values(qty).reduce((a, v) => a + (Number(v) || 0), 0), [qty]);
  const post = async (allowDup = false) => {
    if (!po) return;
    const lines = po.lines.map((l) => ({ line_id: l.line_id, received_qty: Number(qty[l.line_id]) || 0, rejected_qty: 0, remarks: '' }));
    if (!lines.some((l) => l.received_qty > 0)) { setErr('Enter a received quantity on at least one line.'); return; }
    const over = po.lines.find((l) => (Number(qty[l.line_id]) || 0) > remaining(l) + 1e-9);
    if (over) { setErr(`'${over.description}': you can receive at most ${qtyTxt(remaining(over))} more.`); return; }
    setPosting(true); setErr(''); setDupAsk(false);
    try {
      const r = (await api.post(`/procurement/purchase-orders/${po_id}/grn`, { delivery_note_no: dn, received_at: date ? `${date}T12:00:00+04:00` : null, notes, file_id: scan?.file?.file_id || undefined, allow_duplicate_note: allowDup, lines,
        signature: sig ? { strokes: sig.strokes, width: sig.width, height: sig.height } : undefined, send_proof: sig ? sendProof : undefined }, { timeout: 90000 })).data;
      setDone(r);
      if (r?.proof_sent?.status === 'sending') pollProof(r.grn_id);
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not post the goods receipt.'); setDupAsk(e?.response?.status === 409); }
    finally { setPosting(false); }
  };

  return (
    <SafeAreaView style={styles.container} testID="receive-screen">
      <View style={styles.header}>
        <BackButton testID="receive-back" />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>{po?.supply_kind === 'service' ? 'Service received' : 'Receive goods'}{po ? ` · ${po.number}` : ''}</Text>
          <Text style={styles.headerSub}>{po ? `${po.supplier?.name} → ${po.branch}` : 'Photograph the delivery note — quantities fill themselves'}</Text>
        </View>
      </View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 80, gap: 12 }} keyboardShouldPersistTaps="handled">
        {!!err && <Text style={styles.err} testID="receive-error">{err}</Text>}
        {!po && !err ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 30 }} /> : done ? (
          <View style={[styles.card, { backgroundColor: '#ECFDF5', borderColor: '#A7F3D0' }]} testID="receive-done">
            <Ionicons name="checkmark-circle" size={30} color="#16A34A" />
            <Text style={styles.resultTitle} testID="receive-done-title">{done.number} posted</Text>
            <Text style={styles.muted}>{qtyTxt(done.lines?.reduce((a: number, l: any) => a + Number(l.received_qty || 0), 0))} unit(s) received against {po?.number} — stock updated{done.delivery_note_file ? ` · delivery note ${done.delivery_note_file.name} kept on the request` : ''}.</Text>
            {done.signature ? (
              <View style={[styles.note, styles.noteOk]} testID="receive-done-signed">
                <Text style={styles.noteTxt}>✍️ Signed by {done.signature.name} — the stamped delivery note is kept on the receipt.</Text>
                {!!done.proof_sent && <Text style={styles.muted} testID="receive-done-proof">{done.proof_sent.status === 'sending' ? 'Proof of delivery is on its way to the supplier…' : `Proof of delivery → supplier: WhatsApp ${done.proof_sent.whatsapp || '—'} · e-mail ${done.proof_sent.email || '—'}`}</Text>}
                <DownloadOnly><TouchableOpacity style={[styles.primary, { backgroundColor: '#1F2937' }]} onPress={() => Linking.openURL(authedUrl(`${api.defaults.baseURL}/procurement/grns/${done.grn_id}/proof`))} testID="receive-done-open-proof"><Text style={styles.primaryTxt}>Open the signed note (PDF)</Text></TouchableOpacity></DownloadOnly>
              </View>
            ) : (
              <View style={[styles.note, styles.noteWarn]} testID="receive-done-unsigned">
                <Text style={styles.noteTxt}>Not signed yet — you can still sign now; the stamped note is kept on the receipt{sendProof ? ' and sent to the supplier' : ''}.</Text>
                <TouchableOpacity style={[styles.primary, { backgroundColor: '#1F2937' }]} onPress={() => setPad(true)} testID="receive-done-sign"><Text style={styles.primaryTxt}>Sign now</Text></TouchableOpacity>
              </View>
            )}
            {!!po?.pr_id && <TouchableOpacity style={styles.primary} onPress={() => router.replace(`/procurement/${po.pr_id}` as any)} testID="receive-open-pr"><Text style={styles.primaryTxt}>Open the request</Text></TouchableOpacity>}
          </View>
        ) : po && !po.can_receive ? (
          <Text style={styles.warn} testID="receive-not-allowed">{['issued', 'partially_received'].includes(po.status) ? 'Only the store manager or procurement can receive goods.' : `This purchase order is ${po.status.replace('_', ' ')} — goods can only be received against an issued PO.`}</Text>
        ) : po && (
          <>
            <View style={styles.card} testID="receive-picker">
              <Text style={styles.cardTitle}>Delivery note</Text>
              <Text style={styles.muted}>Photograph the supplier's delivery note (or upload its PDF). DN number, date and delivered quantities are read and matched to the PO lines below.</Text>
              {busy ? <View style={{ alignItems: 'center', paddingVertical: 14 }}><ActivityIndicator color={Colors.primary} /><Text style={[styles.muted, { marginTop: 8 }]} testID="receive-busy">Reading the delivery note…</Text></View> : (
                <View style={styles.pickRow}>
                  {Platform.OS !== 'web' && <TouchableOpacity style={styles.pickBtn} onPress={() => pick('camera')} testID="receive-camera"><Ionicons name="camera-outline" size={18} color={Colors.primary} /><Text style={styles.pickTxt}>Camera</Text></TouchableOpacity>}
                  <TouchableOpacity style={styles.pickBtn} onPress={() => pick('photo')} testID="receive-photo"><Ionicons name="image-outline" size={18} color={Colors.primary} /><Text style={styles.pickTxt}>Photo</Text></TouchableOpacity>
                  <TouchableOpacity style={styles.pickBtn} onPress={() => pick('file')} testID="receive-file"><Ionicons name="document-outline" size={18} color={Colors.primary} /><Text style={styles.pickTxt}>PDF / file</Text></TouchableOpacity>
                </View>
              )}
              {!!scan && (
                <View style={[styles.note, scan.matched_count ? styles.noteOk : styles.noteWarn]} testID="receive-scan-summary">
                  <Text style={styles.noteTxt}>{scan.matched_count} of {po.lines.length} line(s) filled from {scan.file?.name}{scan.confidence != null ? ` · confidence ${Math.round(scan.confidence * 100)}%` : ''}</Text>
                  {scan.supplier_matches === false && <Text style={styles.noteTxt} testID="receive-scan-supplier-warn">⚠ The note says “{scan.supplier_name}”, not {po.supplier?.name}.</Text>}
                  {scan.po_reference_matches === false && <Text style={styles.noteTxt} testID="receive-scan-po-warn">⚠ It references {scan.po_reference}, not {po.number}.</Text>}
                  {scan.unmatched.length > 0 && <Text style={styles.noteTxt} testID="receive-scan-unmatched">Not on this PO: {scan.unmatched.map((u) => `${u.description} × ${qtyTxt(u.qty)}`).join('; ')}</Text>}
                  {!!scan.closed_count && <Text style={styles.noteTxt} testID="receive-scan-closed">{scan.closed_count} line(s) on the note were already received in full.</Text>}
                  {!!scan.duplicate_of && <Text style={[styles.noteTxt, { color: '#B91C1C', fontWeight: '800' }]} testID="receive-scan-duplicate">⚠ Delivery note {scan.delivery_note_no} was already received on {scan.duplicate_of.number}.</Text>}
                </View>
              )}
              <View style={styles.two}>
                <View style={{ flex: 1.3 }}><Text style={styles.label}>Delivery note no.</Text><TextInput value={dn} onChangeText={setDn} style={styles.input} testID="receive-dn" /></View>
                <View style={{ flex: 1 }}><Text style={styles.label}>Received on</Text><TextInput value={date} onChangeText={setDate} style={styles.input} placeholder="YYYY-MM-DD" placeholderTextColor="#9CA3AF" testID="receive-date" /></View>
              </View>
              <Text style={styles.label}>Notes</Text><TextInput value={notes} onChangeText={setNotes} style={styles.input} placeholder="shortages, damages…" placeholderTextColor="#9CA3AF" testID="receive-notes" />
            </View>
            <View style={styles.card} testID="receive-lines">
              <Text style={styles.cardTitle}>Receive now</Text>
              {po.lines.map((l, i) => {
                const m = scan?.lines.find((x) => x.line_id === l.line_id)?.match;
                const rem = remaining(l);
                return (
                  <View key={l.line_id} style={styles.lineBox} testID={`receive-line-${i}`}>
                    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.lineDesc}>{l.description}</Text>
                        <Text style={styles.muted}>ordered {qtyTxt(l.qty)} · in {qtyTxt(l.received_qty || 0)} · remaining {qtyTxt(rem)} {l.unit || 'pcs'}</Text>
                        {m && !m.closed && <Text style={[styles.matchTxt, (m.short || m.over) && { color: '#92400E' }]} testID={`receive-match-${i}`}>on note: {qtyTxt(m.qty)} {m.unit || ''}{m.short ? ' · short delivery' : m.over ? ' · more than remaining' : ''}</Text>}
                        {m && m.closed && !!m.description && <Text style={[styles.muted, { fontStyle: 'italic' }]} testID={`receive-closed-${i}`}>on note: {qtyTxt(m.qty)} {m.unit || ''} · already received in full</Text>}
                        {!!scan && !m && rem > 0 && <Text style={[styles.muted, { fontStyle: 'italic' }]} testID={`receive-nomatch-${i}`}>not found on the note</Text>}
                      </View>
                      <TextInput value={qty[l.line_id] ?? ''} onChangeText={(v) => setQty((q) => ({ ...q, [l.line_id]: v }))} keyboardType="decimal-pad" editable={rem > 0} style={[styles.input, styles.qty, rem <= 0 && { opacity: 0.4 }]} placeholder={rem > 0 ? '0' : 'done'} placeholderTextColor="#9CA3AF" testID={`receive-qty-${i}`} />
                    </View>
                  </View>
                );
              })}
              <Text style={styles.total} testID="receive-total">{qtyTxt(totalNow)} unit(s) to receive</Text>
              <View style={[styles.note, sig ? styles.noteOk : { backgroundColor: '#F9FAFB' }]} testID="receive-sign-block">
                <Text style={styles.noteTxt}>✍️ Receiver's signature — optional. Signing stamps the delivery note “RECEIVED” with your signature.</Text>
                {sig && <Text style={styles.muted} testID="receive-signed">Signed ({sig.strokes.length} stroke{sig.strokes.length === 1 ? '' : 's'})</Text>}
                <View style={{ flexDirection: 'row', gap: 8 }}>
                  <TouchableOpacity style={[styles.primary, { flex: 1, backgroundColor: '#1F2937' }]} onPress={() => setPad(true)} testID="receive-sign-btn"><Text style={styles.primaryTxt}>{sig ? 'Sign again' : 'Sign now'}</Text></TouchableOpacity>
                  {sig && <TouchableOpacity style={[styles.primary, { flex: 1, backgroundColor: '#fff', borderWidth: 1, borderColor: '#B91C1C' }]} onPress={() => setSig(null)} testID="receive-sign-clear"><Text style={[styles.primaryTxt, { color: '#B91C1C' }]}>Remove</Text></TouchableOpacity>}
                </View>
                {sig && (
                  <TouchableOpacity style={{ flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 4 }} onPress={() => setSendProof((v) => !v)} testID="receive-send-proof">
                    <Ionicons name={sendProof ? 'checkbox' : 'square-outline'} size={20} color={sendProof ? '#16A34A' : '#9CA3AF'} />
                    <Text style={[styles.noteTxt, { flex: 1 }]}>Send the signed note to {po.supplier?.name} as proof of delivery (WhatsApp + e-mail)</Text>
                  </TouchableOpacity>
                )}
              </View>
              <TouchableOpacity style={[styles.primary, (posting || totalNow <= 0) && { opacity: 0.6 }]} disabled={posting || totalNow <= 0} onPress={() => post(false)} testID="receive-post"><Text style={styles.primaryTxt}>{posting ? 'Posting…' : po?.supply_kind === 'service' ? 'Confirm service received' : 'Post goods receipt'}</Text></TouchableOpacity>
              {dupAsk && <TouchableOpacity style={[styles.primary, { backgroundColor: '#B91C1C' }]} disabled={posting} onPress={() => post(true)} testID="receive-dup-confirm"><Text style={styles.primaryTxt}>Yes — second receipt against the same note, post anyway</Text></TouchableOpacity>}
            </View>
          </>
        )}
      </ScrollView>
      <SignaturePad visible={pad} onCancel={() => setPad(false)} saving={signing} title="Sign for the goods received" subtitle={`${po?.number || ''} · ${po?.supplier?.name || ''}. Your signature is stamped on the delivery note.`}
        onSave={(strokes, width, height) => { if (done) signLater(strokes, width, height); else { setSig({ strokes, width, height }); setPad(false); } }} />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 17, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 14, gap: 6 },
  cardTitle: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  muted: { fontSize: 12, color: Colors.textSecondary, lineHeight: 17 },
  err: { color: '#B91C1C', backgroundColor: '#FEF2F2', borderRadius: 10, padding: 10, fontSize: 12.5, fontWeight: '600' },
  warn: { color: '#92400E', backgroundColor: '#FFFBEB', borderRadius: 10, padding: 10, fontSize: 12.5, fontWeight: '600' },
  pickRow: { flexDirection: 'row', gap: 8, marginTop: 8 },
  pickBtn: { flex: 1, alignItems: 'center', gap: 4, paddingVertical: 12, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#FDF2F5' },
  pickTxt: { fontSize: 12, fontWeight: '800', color: Colors.primary },
  note: { borderRadius: 10, padding: 10, gap: 3, marginTop: 6 },
  noteOk: { backgroundColor: '#ECFDF5' },
  noteWarn: { backgroundColor: '#FFFBEB' },
  noteTxt: { fontSize: 12, fontWeight: '600', color: '#1F2937', lineHeight: 17 },
  label: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.6, marginTop: 8, marginBottom: 4 },
  input: { backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 11, paddingVertical: 9, fontSize: 13.5, color: Colors.textPrimary },
  qty: { width: 88, textAlign: 'right', fontWeight: '800' },
  two: { flexDirection: 'row', gap: 8 },
  lineBox: { borderTopWidth: 1, borderTopColor: Colors.border, paddingTop: 10, marginTop: 6 },
  lineDesc: { fontSize: 13.5, fontWeight: '700', color: Colors.textPrimary },
  matchTxt: { fontSize: 11.5, fontWeight: '700', color: '#065F46', marginTop: 2 },
  total: { textAlign: 'right', fontSize: 13, fontWeight: '800', color: Colors.textPrimary, marginTop: 10 },
  primary: { backgroundColor: Colors.primary, borderRadius: 12, paddingVertical: 13, alignItems: 'center', marginTop: 8 },
  primaryTxt: { color: '#fff', fontWeight: '800', fontSize: 14 },
  resultTitle: { fontSize: 17, fontWeight: '900', color: '#065F46' },
});
