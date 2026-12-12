/** The person who sources a request: scan the supplier's quotation onto it, see each quotation against the approved amount, raise the PO from one. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Platform, Alert } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { api } from '../../services/api';
import { money } from './shared';

type Quote = { quote_id: string; supplier_name?: string; total?: number; currency?: string; quote_ref?: string; selected?: boolean; is_selected?: boolean; vs_approved?: { state: string; text: string } | null };
type Props = { pr: { pr_id: string; number: string; po_ready?: boolean; approved_est_total?: number | null; quotations?: Quote[] }; cur: string; onDone: () => void };
const TEAL = '#0F766E';
const ask = (title: string, msg: string) => (Platform.OS === 'web' ? Promise.resolve(window.confirm(`${title}\n\n${msg}`))
  : new Promise<boolean>((res) => Alert.alert(title, msg, [{ text: 'Cancel', style: 'cancel', onPress: () => res(false) }, { text: 'Raise the PO', onPress: () => res(true) }])));

export function QuoteToPoCard({ pr, cur, onDone }: Props) {
  const [busy, setBusy] = useState('');
  const [err, setErr] = useState('');
  const quotes = pr.quotations || [];
  const raise = async (q: Quote) => {
    const over = q.vs_approved?.state === 'over' ? ` It is ${q.vs_approved.text} — allowed, the people who sign the PO see the difference.` : '';
    if (!(await ask(`Raise the PO for ${pr.number}?`, `From the quotation of ${q.supplier_name || 'the supplier'} · ${money(q.total || 0, q.currency || cur)}.${over}`))) return;
    setBusy(q.quote_id); setErr('');
    try { await api.post(`/procurement/requisitions/${pr.pr_id}/convert-to-po`, { quote_id: q.quote_id }, { timeout: 60000 }); onDone(); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not raise the purchase order. Please try again.'); }
    finally { setBusy(''); }
  };
  return (
    <View style={styles.card} testID="pr-detail-quote-po">
      <View style={styles.head}><Ionicons name="document-text-outline" size={16} color={TEAL} /><Text style={styles.title}>{pr.po_ready ? 'Your turn — raise the purchase order' : 'Supplier quotations'}</Text></View>
      {pr.po_ready && <Text style={styles.txt} testID="pr-detail-po-ready">Fully approved{pr.approved_est_total != null ? ` for ${money(pr.approved_est_total)} incl. VAT` : ''}. Put the supplier's quotation on the request, then raise the PO from it — a higher quotation is allowed, the difference is shown.</Text>}
      {quotes.map((q) => (
        <View key={q.quote_id} style={styles.quote} testID={`pr-detail-quote-${q.quote_id}`}>
          <View style={{ flex: 1 }}>
            <Text style={styles.qName}>{q.supplier_name || 'Supplier'}{q.is_selected || q.selected ? ' · selected' : ''}</Text>
            <Text style={styles.qSub}>{money(q.total || 0, q.currency || cur)} incl. VAT{q.quote_ref ? ` · ${q.quote_ref}` : ''}</Text>
            {!!q.vs_approved && <Text style={[styles.qVar, q.vs_approved.state === 'over' && { color: '#B45309' }, q.vs_approved.state === 'under' && { color: '#047857' }]} testID={`pr-detail-quote-variance-${q.quote_id}`}>{q.vs_approved.text}</Text>}
          </View>
          {pr.po_ready && (
            <TouchableOpacity style={[styles.raise, !!busy && { opacity: 0.5 }]} disabled={!!busy} onPress={() => raise(q)} testID={`pr-detail-quote-raise-${q.quote_id}`}>
              <Text style={styles.raiseTxt}>{busy === q.quote_id ? 'Raising…' : 'Raise PO'}</Text>
            </TouchableOpacity>
          )}
        </View>
      ))}
      {!!err && <Text style={styles.err} testID="pr-detail-quote-error">{err}</Text>}
      <TouchableOpacity style={styles.scan} onPress={() => router.push(`/procurement/quote-scan?pr_id=${pr.pr_id}` as any)} testID="pr-detail-scan-quote">
        <Ionicons name="scan-outline" size={15} color="#fff" /><Text style={styles.scanTxt}>{quotes.length ? 'Scan another quotation' : "Scan the supplier's quotation"}</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: '#F0FDFA', borderRadius: 14, borderWidth: 1, borderColor: '#99F6E4', padding: 12, gap: 6 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  title: { fontSize: 13.5, fontWeight: '800', color: TEAL, flex: 1 },
  txt: { fontSize: 12, color: '#134E4A', lineHeight: 17 },
  quote: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#fff', borderRadius: 10, borderWidth: 1, borderColor: '#CCFBF1', padding: 9 },
  qName: { fontSize: 12.5, fontWeight: '800', color: '#0F172A' },
  qSub: { fontSize: 11.5, color: '#475569', marginTop: 2 },
  qVar: { fontSize: 11.5, fontWeight: '700', color: '#475569', marginTop: 2 },
  raise: { backgroundColor: '#1F2937', borderRadius: 9, paddingHorizontal: 12, paddingVertical: 9 },
  raiseTxt: { color: '#fff', fontWeight: '800', fontSize: 12 },
  err: { color: '#B91C1C', backgroundColor: '#FEF2F2', borderRadius: 8, padding: 8, fontSize: 12, fontWeight: '600' },
  scan: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: TEAL, borderRadius: 10, paddingVertical: 11, marginTop: 2 },
  scanTxt: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
});
