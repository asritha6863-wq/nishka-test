/**
 * pt.436 — Goods receipts against a PO on the request detail: who received, signed or not, the stamped sheet,
 * sign a posted receipt afterwards and (re)send the signed note to the supplier as proof of delivery.
 */
import React, { useCallback, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, Linking } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api, authedUrl } from '../../services/api';
import { SignaturePad, Pt } from '../SignaturePad';
import { DownloadOnly } from '../DownloadOnly';

type Grn = { grn_id: string; number: string; received_at?: string; received_by?: { name?: string }; delivery_note_no?: string; lines: { received_qty: number }[];
  signature?: { name: string; at: string } | null; proof_sent?: { status: string; whatsapp?: string; email?: string } | null };

const ddmm = (s?: string) => { if (!s) return ''; const d = new Date(s); return isNaN(+d) ? '' : `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear()}`; };

export function GrnList({ poId, canSign }: { poId: string; canSign: boolean }) {
  const [rows, setRows] = useState<Grn[] | null>(null);
  const [signing, setSigning] = useState<Grn | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState('');
  const load = useCallback(() => { api.get(`/procurement/grns?po_id=${poId}`, { timeout: 20000 }).then((r) => setRows(r.data.grns || [])).catch(() => setRows([])); }, [poId]);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  if (rows === null) return <ActivityIndicator size="small" color={Colors.primary} style={{ marginTop: 8 }} />;
  if (!rows.length) return null;
  const sign = async (strokes: Pt[][], width: number, height: number) => {
    if (!signing) return;
    setBusy(signing.grn_id); setMsg('');
    try { await api.post(`/procurement/grns/${signing.grn_id}/sign`, { strokes, width, height }, { timeout: 90000 }); setMsg(`${signing.number} signed — the stamped note is kept on the receipt and sent to the supplier.`); setSigning(null); load(); setTimeout(load, 5000); setTimeout(load, 12000); }
    catch (e: any) { setMsg(e?.response?.data?.detail || 'Could not save the signature.'); }
    finally { setBusy(null); }
  };
  const send = async (g: Grn) => {
    setBusy(g.grn_id); setMsg('');
    try { const r = (await api.post(`/procurement/grns/${g.grn_id}/proof/send`, {}, { timeout: 60000 })).data; setMsg(r.message || 'Sent'); load(); setTimeout(load, 5000); }
    catch (e: any) { setMsg(e?.response?.data?.detail || 'Could not send the proof of delivery.'); }
    finally { setBusy(null); }
  };
  return (
    <View style={styles.wrap} testID="pr-grn-list">
      <Text style={styles.title}>Goods receipts · {rows.length}</Text>
      {rows.map((g) => (
        <View key={g.grn_id} style={styles.row} testID={`pr-grn-${g.number}`}>
          <View style={{ flex: 1 }}>
            <Text style={styles.num}>{g.number} · {ddmm(g.received_at)}</Text>
            <Text style={styles.sub}>{g.lines.reduce((a, l) => a + Number(l.received_qty || 0), 0)} unit(s) · by {g.received_by?.name || '—'}{g.delivery_note_no ? ` · DN ${g.delivery_note_no}` : ''}</Text>
            {g.signature ? <Text style={[styles.sub, { color: '#065F46', fontWeight: '800' }]} testID={`pr-grn-signed-${g.number}`}>✍️ signed by {g.signature.name}{g.proof_sent ? ` · supplier: WA ${g.proof_sent.whatsapp || '—'} · mail ${g.proof_sent.email || '—'}` : ''}</Text>
              : <Text style={[styles.sub, { color: '#92400E' }]} testID={`pr-grn-unsigned-${g.number}`}>not signed</Text>}
          </View>
          <View style={{ gap: 6, alignItems: 'flex-end' }}>
            <DownloadOnly><TouchableOpacity style={styles.btnGhost} onPress={() => Linking.openURL(authedUrl(`${api.defaults.baseURL}/procurement/grns/${g.grn_id}/proof`))} testID={`pr-grn-proof-${g.number}`}><Ionicons name="document-text-outline" size={13} color={Colors.primary} /><Text style={styles.btnGhostTxt}>Sheet</Text></TouchableOpacity></DownloadOnly>
            {canSign && !g.signature && <TouchableOpacity style={styles.btn} disabled={busy === g.grn_id} onPress={() => setSigning(g)} testID={`pr-grn-sign-${g.number}`}><Ionicons name="create-outline" size={13} color="#fff" /><Text style={styles.btnTxt}>Sign</Text></TouchableOpacity>}
            {canSign && !!g.signature && <TouchableOpacity style={[styles.btn, { backgroundColor: '#0F766E' }]} disabled={busy === g.grn_id} onPress={() => send(g)} testID={`pr-grn-send-${g.number}`}>{busy === g.grn_id ? <ActivityIndicator size="small" color="#fff" /> : <><Ionicons name="send-outline" size={13} color="#fff" /><Text style={styles.btnTxt}>{g.proof_sent ? 'Re-send' : 'Send to supplier'}</Text></>}</TouchableOpacity>}
          </View>
        </View>
      ))}
      {!!msg && <Text style={styles.msg} testID="pr-grn-msg">{msg}</Text>}
      <SignaturePad visible={!!signing} onCancel={() => setSigning(null)} onSave={sign} saving={!!busy} title={`Sign goods receipt ${signing?.number || ''}`} subtitle="The stamped, signed delivery note is kept on the receipt and sent to the supplier as proof of delivery." />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { marginTop: 10, gap: 6 },
  title: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.6 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#F9FAFB', borderRadius: 10, padding: 8 },
  num: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  sub: { fontSize: 11, color: Colors.textSecondary, marginTop: 1, lineHeight: 14 },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#1F2937', borderRadius: 999, paddingHorizontal: 10, paddingVertical: 5 },
  btnTxt: { color: '#fff', fontSize: 11, fontWeight: '800' },
  btnGhost: { flexDirection: 'row', alignItems: 'center', gap: 4, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 5, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  btnGhostTxt: { color: Colors.primary, fontSize: 11, fontWeight: '800' },
  msg: { fontSize: 11.5, color: '#065F46', backgroundColor: '#ECFDF5', borderRadius: 8, padding: 8 },
});
