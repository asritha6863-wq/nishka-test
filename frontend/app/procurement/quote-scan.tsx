/**
 * pt.434 — Scan a supplier quotation (PDF / photo) → review what was read → request + quotation + PO in one go.
 * Admins: PO created at once. Others: normal approval chain, PO raised automatically on approval.
 * Opened from Procurement (Scan quote) and from the WhatsApp reply link (/procurement/quote-scan?scan_id=…).
 */
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator, Platform, Alert } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import * as ImagePicker from 'expo-image-picker';
import * as DocumentPicker from 'expo-document-picker';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { DateInput } from '../../components/DateInput';

type Line = { line_id: string; description: string; brand: string; model: string; qty: string; unit: string; list_price: string; discount: string; item_id: string | null; item_match?: { name: string } | null };
type Check = { ok?: boolean; problem?: string | null; vat_pct?: number; vat_extra?: boolean; doc_final?: number | null; printed_total?: number | null; notes?: string[]; second_look?: boolean };
type Scan = {
  scan_id: string; status: string; via: string; doc_type: string; file?: { name: string }; supplier: { name: string; trn: string; phone: string; email: string; address: string; contact_person: string };
  supplier_match?: { supplier_id: string; name: string } | null; ref_no: string; doc_date: string | null; valid_until: string | null; payment_terms: string; delivery_days: number | null;
  currency: string; lines: any[]; subtotal: number | null; vat_amount: number | null; total: number | null; notes: string; confidence: number | null; category_suggest: string; pages_scanned: number;
  vat_applies?: boolean; check?: Check;
  direct_po: boolean; default_branch: string; created_at: string; created_by?: { name: string };
  mode?: string; pr_id?: string | null; pr_number?: string | null; po_id?: string | null; po_number?: string | null;
  already_used?: { pr_id: string; pr_number: string; po_number?: string | null } | null; already_used_text?: string;
  attach?: Attach | null;
};
/** the quotation is for an EXISTING request: its own lines, each with the price read off the document */
type AttachRow = { line_id: string; description: string; brand?: string; model?: string; qty: number; unit?: string; price_is_total?: boolean; est_unit_price?: number; est_total?: number; quoted?: { description?: string; qty?: number; unit_price?: number; total?: number } | null };
type Attach = { pr_id: string; number: string; status: string; currency: string; fx_per_aed: number; vat_pct: number; approved_total?: number | null; est_total?: number; lines: AttachRow[]; unmatched?: { description?: string }[]; can_create_po: boolean };
const attachPrices = (a?: Attach | null): Record<string, string> => Object.fromEntries((a?.lines || []).map((l) => {
  const q = l.quoted;
  if (!q) return [l.line_id, ''];
  if (l.price_is_total) return [l.line_id, q.total != null ? String(q.total) : ''];
  const per = q.total != null && Number(q.qty) > 0 ? Math.round((Number(q.total) / Number(q.qty)) * 10000) / 10000 : q.unit_price;
  return [l.line_id, per != null ? String(per) : ''];
}));
const money = (n: number, cur = 'AED') => `${cur} ${Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
/** pt.580 — price before discount × qty − discount = net amount (before VAT) */
const lineNet = (l: Line) => Math.round(((Number(l.qty) || 0) * (Number(l.list_price) || 0) - (Number(l.discount) || 0)) * 100) / 100;
const newId = () => Math.random().toString(36).slice(2, 10);

/** pt.435 — from the result: issue the fresh PO (signatures permitting) and e-mail the PDF to the supplier */
function EmailPoBlock({ po }: { po: any }) {
  const [to, setTo] = useState<string>(po?.supplier?.email || '');
  const [note, setNote] = useState('');
  const [due, setDue] = useState<string>(po?.payment_due?.date || po?.due_suggestion || '');   // pt.568 — payment due date asked when the PO is issued
  const [noDue, setNoDue] = useState(false);
  const draft = po.status === 'draft';
  const dueOk = !draft || noDue || !!due;
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<any>(null);
  const [err, setErr] = useState('');
  const send = async () => {
    setBusy(true); setErr('');
    try {
      const r = (await api.post(`/procurement/purchase-orders/${po.po_id}/issue-and-email`, { to: to.trim() || undefined, note: note.trim() || undefined, ...(draft ? (noDue ? { no_due_date: true } : { payment_due_date: due }) : {}) }, { timeout: 90000 })).data;
      if (!r.ok) { setErr(r.error || 'Could not send'); return; }
      setDone(r);
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not send'); }
    finally { setBusy(false); }
  };
  if (done) return <Text style={[styles.modeTxt, { color: '#065F46' }]} testID="quote-scan-email-done">{done.issued_now ? `${po.number} issued · ` : ''}{done.status === 'suppressed' ? `e-mail to ${done.to} logged (suppressed on this preview)` : `PDF e-mailed to ${done.to}`}{done.cc_names?.length ? ` · cc ${done.cc_names.join(', ')}` : ''}</Text>; // date-fmt-ok (e-mail recipient)
  return (
    <View style={{ gap: 6, marginTop: 6 }} testID="quote-scan-email-block">
      <Text style={styles.label}>E-mail the PO to the supplier</Text>
      <TextInput value={to} onChangeText={setTo} style={styles.input} placeholder="orders@supplier.ae, accounts@supplier.ae" placeholderTextColor="#9CA3AF" autoCapitalize="none" keyboardType="email-address" testID="quote-scan-email-to" />
      <TextInput value={note} onChangeText={setNote} style={styles.input} placeholder="Note to the supplier (optional)" placeholderTextColor="#9CA3AF" testID="quote-scan-email-note" />
      {draft && (
        <View testID="quote-scan-due">
          <Text style={styles.label}>Payment due date{po.payment_terms ? ` · terms: ${po.payment_terms}` : ''}</Text>
          {!noDue && <DateInput value={due} onChangeISO={setDue} style={styles.input} placeholderTextColor="#9CA3AF" testID="quote-scan-due-input" />}
          <TouchableOpacity style={{ flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 6 }} onPress={() => setNoDue(!noDue)} testID="quote-scan-due-skip">
            <Ionicons name={noDue ? 'checkbox' : 'square-outline'} size={18} color={noDue ? '#0F766E' : '#6B7280'} /><Text style={styles.hint}>No due date — skip it for this PO</Text>
          </TouchableOpacity>
        </View>
      )}
      {!!err && <Text style={styles.err} testID="quote-scan-email-error">{err}</Text>}
      <TouchableOpacity style={[styles.primary, (busy || !to.trim() || !dueOk) && { opacity: 0.6 }]} disabled={busy || !to.trim() || !dueOk} onPress={send} testID="quote-scan-email-send"><Text style={styles.primaryTxt}>{busy ? 'Sending…' : po.status === 'draft' ? 'Issue & e-mail PO' : 'E-mail PO'}</Text></TouchableOpacity>
      <Text style={styles.hint}>The PO is issued first (signatures must be in place), then the PDF goes to the supplier with you and the procurement team in copy.</Text>
    </View>
  );
}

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

export default function QuoteScanScreen() {
  const router = useRouter();
  const params = useLocalSearchParams<{ scan_id?: string; pr_id?: string }>();
  const prId = params.pr_id ? String(params.pr_id) : '';
  const [prices, setPrices] = useState<Record<string, string>>({});
  const [scanId, setScanId] = useState<string | null>(params.scan_id ? String(params.scan_id) : null);
  useEffect(() => { if (params.scan_id) setScanId(String(params.scan_id)); }, [params.scan_id]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [pending, setPending] = useState<Scan[] | null>(null);
  const [scan, setScan] = useState<Scan | null>(null);
  const [lk, setLk] = useState<{ branches: string[]; categories: { category_id: string; name: string }[]; vat_pct?: number }>({ branches: [], categories: [] });
  const [suppliers, setSuppliers] = useState<{ supplier_id: string; name: string }[]>([]);
  const [result, setResult] = useState<any>(null);
  // form
  const [branch, setBranch] = useState('');
  const [categoryId, setCategoryId] = useState('');
  const [supplierId, setSupplierId] = useState('');
  const [supplierName, setSupplierName] = useState('');
  const [sup, setSup] = useState({ trn: '', phone: '', email: '', address: '', contact_person: '' });
  const [ref, setRef] = useState('');
  const [terms, setTerms] = useState('');
  const [deliveryDays, setDeliveryDays] = useState('');
  const [notes, setNotes] = useState('');
  const [justification, setJustification] = useState('');
  const [lines, setLines] = useState<Line[]>([]);
  const [vatOn, setVatOn] = useState(true);
  const [finalAmount, setFinalAmount] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.get('/procurement/lookups', { timeout: 20000 }).then((r) => setLk({ branches: r.data.branches || [], categories: r.data.categories || [], vat_pct: r.data.vat_pct })).catch(() => {});
    api.get('/procurement/suppliers', { timeout: 20000 }).then((r) => setSuppliers(r.data.suppliers || [])).catch(() => {});
  }, []);
  const loadPending = useCallback(async () => { try { setPending((await api.get('/procurement/quote-scan?status=pending', { timeout: 20000 })).data.scans || []); } catch { setPending([]); } }, []);
  useEffect(() => { if (!scanId) { setScan(null); setResult(null); loadPending(); } }, [scanId, loadPending]);
  useEffect(() => {
    if (!scanId) return;
    setBusy(true); setError('');
    api.get(`/procurement/quote-scan/${scanId}${prId ? `?pr_id=${prId}` : ''}`, { timeout: 30000 }).then((r) => applyScan(r.data)).catch((e) => { setError(e?.response?.data?.detail || 'Could not open this scan.'); setScanId(null); }).finally(() => setBusy(false));
  }, [scanId]); // eslint-disable-line react-hooks/exhaustive-deps

  const applyScan = (s: Scan) => {
    setScan(s);
    setBranch(s.default_branch || 'HO'); setCategoryId(s.category_suggest || '');
    setSupplierId(s.supplier_match?.supplier_id || ''); setSupplierName(s.supplier_match?.name || s.supplier?.name || '');
    setSup({ trn: s.supplier?.trn || '', phone: s.supplier?.phone || '', email: s.supplier?.email || '', address: s.supplier?.address || '', contact_person: s.supplier?.contact_person || '' });
    setRef(s.ref_no || ''); setTerms(s.payment_terms || ''); setDeliveryDays(s.delivery_days != null ? String(s.delivery_days) : ''); setNotes(s.notes || ''); setJustification('');
    setLines((s.lines || []).map((l: any) => ({ line_id: l.line_id || newId(), description: l.description || '', brand: l.brand || '', model: l.model || '', qty: String(l.qty ?? 1), unit: l.unit || 'pcs', list_price: String(l.list_price ?? l.unit_price ?? 0), discount: String(l.discount || 0), item_id: l.item_match?.item_id || null, item_match: l.item_match })));
    setVatOn(s.vat_applies ?? (s.check?.vat_pct ?? 5) > 0);
    setFinalAmount(s.check?.doc_final != null ? String(s.check.doc_final) : '');
    setPrices(attachPrices(s.attach));
  };

  const pick = async (kind: 'photo' | 'camera' | 'file') => {
    let picked: { uri: string; name: string; type: string } | null = null;
    try {
      if (kind === 'file') {
        const r = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'image/*'], multiple: false, copyToCacheDirectory: true });
        if (!r.canceled && r.assets?.[0]) picked = { uri: r.assets[0].uri, name: r.assets[0].name, type: r.assets[0].mimeType || 'application/pdf' };
      } else {
        if (Platform.OS !== 'web') {
          const { status } = kind === 'camera' ? await ImagePicker.requestCameraPermissionsAsync() : await ImagePicker.requestMediaLibraryPermissionsAsync();
          if (status !== 'granted') { setError(kind === 'camera' ? 'Camera permission is needed to photograph the quotation.' : 'Photo permission is needed.'); return; }
        }
        const r = kind === 'camera' ? await ImagePicker.launchCameraAsync({ quality: 0.8 }) : await ImagePicker.launchImageLibraryAsync({ mediaTypes: ImagePicker.MediaTypeOptions.Images, quality: 0.8 });
        if (!r.canceled && r.assets?.[0]) picked = { uri: r.assets[0].uri, name: (r.assets[0] as any).fileName || `quotation_${Date.now()}.jpg`, type: r.assets[0].mimeType || 'image/jpeg' };
      }
    } catch { setError('Could not open the picker.'); return; }
    if (!picked) return;
    setBusy(true); setError('');
    try {
      const s = await postFile(`/procurement/quote-scan/upload?via=app${prId ? `&pr_id=${prId}` : ''}`, picked.uri, picked.name, picked.type);
      setScanId(s.scan_id);
      router.setParams({ scan_id: s.scan_id });
    } catch (e: any) { setError(e?.response?.data?.detail || 'Could not read the quotation — try a sharper photo or the PDF.'); }
    finally { setBusy(false); }
  };

  const setL = (i: number, patch: Partial<Line>) => setLines((ls) => ls.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  const cur = scan?.currency || 'AED';
  const vatPct = vatOn ? Number(lk.vat_pct ?? 5) : 0;
  const subtotal = useMemo(() => lines.reduce((a, l) => a + lineNet(l), 0), [lines]);
  const discTotal = useMemo(() => lines.reduce((a, l) => a + (Number(l.discount) || 0), 0), [lines]);
  const vat = Math.round(subtotal * vatPct) / 100;
  const total = Math.round((subtotal + vat) * 100) / 100;
  // pt.580 — owner: blocked until the lines + VAT equal the document's final amount (every scanned line kept); fewer lines = a partial order
  const complete = lines.length >= (scan?.lines?.length || 0);
  const finalNum = finalAmount.trim() === '' ? null : Number(finalAmount);
  const badLine = lines.find((l) => lineNet(l) < 0);
  const mismatch = !!scan && complete && (finalNum == null || Number.isNaN(finalNum) || Math.abs(total - finalNum) > 1);
  const supMatches = useMemo(() => { const q = supplierName.trim().toLowerCase(); return q.length < 2 || supplierId ? [] : suppliers.filter((s) => s.name.toLowerCase().includes(q)).slice(0, 5); }, [supplierName, supplierId, suppliers]);

  const create = async () => {
    if (!scanId) return;
    if (!lines.length) { setError('Keep at least one line.'); return; }
    if (lines.some((l) => !l.description.trim())) { setError('Every line needs a description.'); return; }
    if (lines.some((l) => !(Number(l.qty) > 0))) { setError('Every line needs a quantity above zero.'); return; }
    if (!supplierId && !supplierName.trim()) { setError('Who is the quotation from?'); return; }
    if (badLine) { setError(`${badLine.description || 'A line'}: the discount is more than the price.`); return; }
    if (mismatch) { setError('The lines + VAT must equal the final amount on the document.'); return; }
    setSaving(true); setError('');
    try {
      const body = {
        branch, category_id: categoryId || null, justification, supplier: { supplier_id: supplierId || null, name: supplierName, ...sup, payment_terms: terms },
        quote_ref: ref, quote_date: scan?.doc_date || null, valid_until: scan?.valid_until || null, payment_terms: terms, delivery_days: deliveryDays === '' ? null : Number(deliveryDays), notes,
        lines: lines.map((l) => { const net = lineNet(l), q = Number(l.qty) || 1, d = Number(l.discount) || 0; return { description: l.description.trim(), brand: l.brand, model: l.model, qty: Number(l.qty), unit: l.unit || 'pcs', unit_price: Math.round((net / q) * 10000) / 10000, line_total: net, list_price: d > 0 ? Number(l.list_price) || 0 : null, discount: d > 0 ? d : null, item_id: l.item_id || null }; }),
        vat_applies: vatOn, final_amount: finalNum,
      };
      setResult((await api.post(`/procurement/quote-scan/${scanId}/create`, body, { timeout: 90000 })).data);
    } catch (e: any) { setError(e?.response?.data?.detail || 'Could not create — please try again.'); }
    finally { setSaving(false); }
  };
  const discard = () => {
    const go = async () => { try { await api.post(`/procurement/quote-scan/${scanId}/discard`, {}, { timeout: 20000 }); clearScan(); } catch (e: any) { setError(e?.response?.data?.detail || 'Could not discard.'); } };
    if (Platform.OS === 'web') { if (window.confirm('Discard this scan? Nothing has been created yet.')) go(); }
    else Alert.alert('Discard scan?', 'Nothing has been created yet.', [{ text: 'Keep' }, { text: 'Discard', style: 'destructive', onPress: go }]);
  };
  const clearScan = () => { setScanId(null); router.setParams({ scan_id: '' }); };
  // ── attach mode ──
  const att = scan?.status === 'pending' ? scan?.attach || null : null;
  const attNet = att ? att.lines.reduce((a, l) => { const p = Number(prices[l.line_id]); return a + (p > 0 ? (l.price_is_total ? p : Math.round(Number(l.qty || 0) * p * 100) / 100) : 0); }, 0) : 0;
  const attTotal = Math.round(attNet * (100 + Number(att?.vat_pct || 0))) / 100;
  const attAed = !att ? 0 : att.currency === 'AED' ? attTotal : att.fx_per_aed > 0 ? Math.round((attTotal / att.fx_per_aed) * 100) / 100 : 0;
  const attDiff = att?.approved_total != null ? Math.round((attAed - att.approved_total) * 100) / 100 : null;
  const attachQuote = async (createPo: boolean) => {
    if (!scanId || !att) return;
    if (!supplierId && !supplierName.trim()) { setError('Who is the quotation from?'); return; }
    const ls = att.lines.filter((l) => Number(prices[l.line_id]) > 0).map((l) => (l.price_is_total ? { line_id: l.line_id, unit_price: 0, line_total: Number(prices[l.line_id]) } : { line_id: l.line_id, unit_price: Number(prices[l.line_id]) }));
    if (!ls.length) { setError('Type the quoted price for at least one item of the request.'); return; }
    setSaving(true); setError('');
    try {
      setResult((await api.post(`/procurement/quote-scan/${scanId}/attach`, { pr_id: att.pr_id, supplier: { supplier_id: supplierId || null, name: supplierName, ...sup, payment_terms: terms }, quote_ref: ref, quote_date: scan?.doc_date || null, valid_until: scan?.valid_until || null,
        payment_terms: terms, delivery_days: deliveryDays === '' ? null : Number(deliveryDays), notes, lines: ls, create_po: createPo }, { timeout: 90000 })).data);
    } catch (e: any) { setError(e?.response?.data?.detail || 'Could not save — please try again.'); }
    finally { setSaving(false); }
  };

  return (
    <SafeAreaView style={styles.container} testID="quote-scan-screen">
      <View style={styles.header}>
        <BackButton testID="quote-scan-back" />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle} testID="quote-scan-title">{prId ? `Quotation for ${att?.number || 'the request'}` : 'Scan quotation → PO'}</Text>
          <Text style={styles.headerSub}>{prId ? 'Check the price read for each item · attached to the request' : scan && scan.status === 'pending' ? (scan.direct_po ? 'Check what was read · the PO is created at once' : 'Check what was read · goes for approval, PO raised automatically') : 'Supplier quotation PDF or photo → purchase order'}</Text>
        </View>
        {!!scanId && !result && !prId && <TouchableOpacity onPress={clearScan} testID="quote-scan-all"><Text style={styles.link}>All scans</Text></TouchableOpacity>}
      </View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 80, gap: 12 }} keyboardShouldPersistTaps="handled">
        {!!error && <Text style={styles.err} testID="quote-scan-error">{error}</Text>}
        {result ? (
          <View style={[styles.card, { backgroundColor: '#ECFDF5', borderColor: '#A7F3D0' }]} testID="quote-scan-result">
            <Ionicons name="checkmark-circle" size={30} color="#16A34A" />
            <Text style={styles.resultTitle} testID="quote-scan-result-title">{result.po ? `${result.po.number} created` : result.mode === 'attached' ? `Quotation attached to ${result.pr.number}` : `${result.pr.number} sent for approval`}</Text>
            {!!result.variance && result.variance.state !== 'same' && <Text style={[styles.modeTxt, { color: result.variance.state === 'over' ? '#B45309' : '#065F46' }]} testID="quote-scan-result-variance">{result.variance.text}{result.variance.state === 'over' ? ' — allowed; the people who sign the PO see the difference.' : '.'}</Text>}
            {!!result.po_error && <Text style={styles.warn} testID="quote-scan-po-error">The quotation is attached, but the purchase order was not created: {result.po_error}</Text>}
            <Text style={styles.muted}>{result.mode === 'attached' ? `The quotation from ${result.quote?.supplier_name || 'the supplier'} is on the request and selected.${result.pr.status === 'approved' ? ' Raise the purchase order from the request when you are ready.' : ' The purchase order can be raised once the request is fully approved.'}` : result.po ? `Purchase order to ${result.po.supplier?.name} for ${money(result.po.total, result.po.currency || 'AED')}${Number(result.po.vat_amount) > 0 ? ' incl. VAT' : ''} is ready — e-mail it to the supplier below or issue it from the request.` : `Now with ${result.next_stage}. The purchase order is raised automatically the moment the chain approves — you'll get a message.`}</Text>
            {!!result.po && <EmailPoBlock po={result.po} />}
            <TouchableOpacity style={styles.primary} onPress={() => router.replace(`/procurement/${result.pr.pr_id}` as any)} testID="quote-scan-open-pr"><Text style={styles.primaryTxt}>Open request {result.pr.number}</Text></TouchableOpacity>
            {!prId && <TouchableOpacity style={styles.ghost} onPress={() => { setResult(null); clearScan(); }} testID="quote-scan-another"><Text style={styles.ghostTxt}>Scan another quotation</Text></TouchableOpacity>}
          </View>
        ) : busy ? (
          <View style={styles.centerFill}><ActivityIndicator color={Colors.primary} /><Text style={[styles.muted, { marginTop: 10 }]} testID="quote-scan-busy">Reading the quotation…</Text></View>
        ) : !scanId ? (
          <>
            <View style={styles.card} testID="quote-scan-picker">
              <Ionicons name="scan-outline" size={30} color={Colors.primary} />
              <Text style={styles.cardTitle}>{prId ? 'Supplier quotation for this request' : 'Supplier quotation'}</Text>
              <Text style={styles.muted}>{prId ? 'The prices are read and matched to the items of the request. You check them; the quotation is attached to the request — a higher amount than approved is allowed, the difference is shown.' : 'Supplier, items, quantities, prices and terms are read for you. You check and edit before anything is created.'}</Text>
              <View style={styles.pickRow}>
                {Platform.OS !== 'web' && <TouchableOpacity style={styles.pickBtn} onPress={() => pick('camera')} testID="quote-scan-camera"><Ionicons name="camera-outline" size={18} color={Colors.primary} /><Text style={styles.pickTxt}>Camera</Text></TouchableOpacity>}
                <TouchableOpacity style={styles.pickBtn} onPress={() => pick('photo')} testID="quote-scan-photo"><Ionicons name="image-outline" size={18} color={Colors.primary} /><Text style={styles.pickTxt}>Photo</Text></TouchableOpacity>
                <TouchableOpacity style={styles.pickBtn} onPress={() => pick('file')} testID="quote-scan-file"><Ionicons name="document-outline" size={18} color={Colors.primary} /><Text style={styles.pickTxt}>PDF / file</Text></TouchableOpacity>
              </View>
              <Text style={styles.hint}>Or WhatsApp the PDF to the Nishka number with the word “quote” — the review link comes back to you.</Text>
            </View>
            {!prId && <View style={styles.card} testID="quote-scan-pending">
              <Text style={styles.cardTitle}>Scans waiting to become a PO</Text>
              {pending == null ? <ActivityIndicator color={Colors.primary} /> : pending.length === 0 ? <Text style={styles.muted} testID="quote-scan-pending-empty">Nothing waiting.</Text> : pending.map((s) => (
                <TouchableOpacity key={s.scan_id} style={styles.pendingRow} onPress={() => setScanId(s.scan_id)} testID={`quote-scan-pending-${s.scan_id}`}>
                  <Ionicons name={s.via === 'whatsapp' ? 'logo-whatsapp' : s.via === 'web' ? 'globe-outline' : 'phone-portrait-outline'} size={16} color={Colors.textSecondary} />
                  <View style={{ flex: 1 }}><Text style={styles.pendingName} numberOfLines={1}>{s.supplier?.name || 'Supplier not read'} · {s.ref_no || 'no ref'}</Text><Text style={styles.muted}>{s.lines?.length || 0} line(s){s.created_by?.name ? ` · ${s.created_by.name}` : ''}</Text></View>
                  <Text style={styles.pendingAmt}>{s.total != null ? money(s.total, s.currency || 'AED') : '—'}</Text>
                </TouchableOpacity>
              ))}
            </View>}
          </>
        ) : scan && scan.status !== 'pending' ? (
          <View style={[styles.card, scan.status === 'discarded' ? { backgroundColor: '#FFFBEB', borderColor: '#FDE68A' } : { backgroundColor: '#ECFDF5', borderColor: '#A7F3D0' }]} testID="quote-scan-done">
            <Text style={styles.modeTxt} testID="quote-scan-done-text">{scan.status === 'discarded' ? 'This scan was discarded — nothing was created from it.' : scan.mode === 'attached' ? `This quotation is attached to request ${scan.pr_number}.` : `This quotation has already been turned into ${scan.po_number ? `purchase order ${scan.po_number}` : `request ${scan.pr_number}`}${scan.mode === 'sent_for_approval' && !scan.po_number ? ' — it is in the approval chain; the PO is raised automatically when approved.' : '.'}`}</Text>
            {!!scan.pr_id && <TouchableOpacity style={styles.primary} onPress={() => router.replace(`/procurement/${scan.pr_id}` as any)} testID="quote-scan-done-open-pr"><Text style={styles.primaryTxt}>Open request {scan.pr_number}</Text></TouchableOpacity>}
            <TouchableOpacity style={styles.ghost} onPress={clearScan} testID="quote-scan-done-back"><Text style={styles.ghostTxt}>Scan another quotation</Text></TouchableOpacity>
          </View>
        ) : scan && (
          <>
            {scan.doc_type && !['quotation', 'proforma'].includes(scan.doc_type) && <Text style={styles.warn} testID="quote-scan-doctype">This looks like a {scan.doc_type.replace('_', ' ')}, not a quotation — check the lines carefully.</Text>}
            {!!scan.already_used && (
              <TouchableOpacity onPress={() => router.replace(`/procurement/${scan.already_used!.pr_id}` as any)} testID="quote-scan-already-used">
                <Text style={styles.warn}>{scan.already_used_text} Tap to open {scan.already_used.pr_number}.</Text>
              </TouchableOpacity>
            )}
            <View style={styles.card} testID="quote-scan-supplier">
              <Text style={styles.cardTitle}>Supplier</Text>
              <Text style={styles.label}>Name</Text>
              <TextInput value={supplierName} onChangeText={(v) => { setSupplierName(v); setSupplierId(''); }} style={styles.input} placeholder="Supplier name" placeholderTextColor="#9CA3AF" testID="quote-scan-supplier-name" />
              {supMatches.map((s) => <TouchableOpacity key={s.supplier_id} style={styles.match} onPress={() => { setSupplierId(s.supplier_id); setSupplierName(s.name); }} testID={`quote-scan-supplier-pick-${s.supplier_id}`}><Ionicons name="business-outline" size={13} color={Colors.textSecondary} /><Text style={styles.matchTxt}>{s.name}</Text></TouchableOpacity>)}
              <Text style={styles.hint} testID="quote-scan-supplier-state">{supplierId ? 'Registered supplier' : 'New supplier — will be added to the supplier master'}</Text>
              <View style={styles.two}>
                <View style={{ flex: 1 }}><Text style={styles.label}>TRN</Text><TextInput value={sup.trn} onChangeText={(v) => setSup({ ...sup, trn: v })} style={styles.input} testID="quote-scan-trn" /></View>
                <View style={{ flex: 1 }}><Text style={styles.label}>Phone</Text><TextInput value={sup.phone} onChangeText={(v) => setSup({ ...sup, phone: v })} style={styles.input} testID="quote-scan-phone" /></View>
              </View>
              <Text style={styles.label}>E-mail</Text><TextInput value={sup.email} onChangeText={(v) => setSup({ ...sup, email: v })} style={styles.input} autoCapitalize="none" testID="quote-scan-email" />
            </View>
            {!!att && (
              <View style={styles.card} testID="quote-scan-attach-lines">
                <Text style={styles.cardTitle}>Prices for {att.number}</Text>
                {att.lines.map((l) => (
                  <View key={l.line_id} style={styles.lineBox} testID={`quote-scan-attach-line-${l.line_id}`}>
                    <Text style={styles.pendingName}>{l.description}</Text>
                    <Text style={styles.muted}>{Number(l.qty)} {l.unit || 'pcs'} · on the request {money(Number(l.price_is_total ? l.est_total : l.est_unit_price) || 0, att.currency)}{l.price_is_total ? ' (line total)' : ' each'}</Text>
                    <Text style={[styles.hint, !l.quoted && { color: '#B45309', fontWeight: '700' }]}>{l.quoted ? `Read: ${l.quoted.description || ''}${l.quoted.qty != null && Number(l.quoted.qty) !== Number(l.qty) ? ` · quoted qty ${Number(l.quoted.qty)}` : ''}` : 'Not found on the quotation — type the price'}</Text>
                    <Text style={styles.miniLabel}>{l.price_is_total ? 'Quoted price — whole line (before VAT)' : 'Quoted price per unit (before VAT)'}</Text>
                    <TextInput value={prices[l.line_id] ?? ''} onChangeText={(v) => setPrices((p) => ({ ...p, [l.line_id]: v }))} keyboardType="decimal-pad" style={styles.input} testID={`quote-scan-attach-price-${l.line_id}`} />
                  </View>
                ))}
                {!!att.unmatched?.length && <Text style={styles.warn} testID="quote-scan-attach-unmatched">{att.unmatched.length} line(s) on the quotation are not on the request and are left out: {att.unmatched.map((u) => u.description).filter(Boolean).join('; ')}</Text>}
                <View style={styles.totals}>
                  <Text style={styles.muted} testID="quote-scan-attach-subtotal">Subtotal {money(attNet, att.currency)} · {Number(att.vat_pct) > 0 ? `VAT ${Number(att.vat_pct)}%` : 'No VAT'}</Text>
                  <Text style={styles.grand} testID="quote-scan-attach-total">{money(attTotal, att.currency)}</Text>
                  <Text style={styles.hint}>Quotation total incl. VAT{att.currency !== 'AED' ? ` · ${money(attAed)}` : ''}</Text>
                </View>
                {attDiff != null && attNet > 0 && (
                  <Text style={attDiff > 1 ? styles.warn : styles.info} testID="quote-scan-attach-variance">
                    {attDiff > 1 ? `${money(attDiff)} above the approved ${money(att.approved_total || 0)}. This is allowed — the difference is written on the request and shown to the people who sign the PO.`
                      : attDiff < -1 ? `${money(-attDiff)} below the approved ${money(att.approved_total || 0)}.` : `Same as the approved ${money(att.approved_total || 0)}.`}
                  </Text>
                )}
                {attDiff == null && <Text style={styles.hint} testID="quote-scan-attach-in-approval">The request is still in approval (estimate {money(att.est_total || 0)}) — selecting this quotation re-prices it.</Text>}
              </View>
            )}
            {!att && <View style={styles.card} testID="quote-scan-lines">
              <View style={styles.rowBetween}><Text style={styles.cardTitle}>Items quoted</Text><TouchableOpacity onPress={() => setLines((ls) => [...ls, { line_id: newId(), description: '', brand: '', model: '', qty: '1', unit: 'pcs', list_price: '0', discount: '0', item_id: null }])} testID="quote-scan-add-line"><Text style={styles.link}>+ Add line</Text></TouchableOpacity></View>
              {lines.map((l, i) => (
                <View key={l.line_id} style={styles.lineBox} testID={`quote-scan-line-${i}`}>
                  <View style={styles.rowBetween}>
                    <TextInput value={l.description} onChangeText={(v) => setL(i, { description: v })} style={[styles.input, { flex: 1 }]} placeholder="Description" placeholderTextColor="#9CA3AF" testID={`quote-scan-line-desc-${i}`} />
                    <TouchableOpacity onPress={() => setLines((ls) => ls.filter((_, j) => j !== i))} style={{ padding: 6 }} testID={`quote-scan-line-del-${i}`}><Ionicons name="trash-outline" size={17} color="#DC2626" /></TouchableOpacity>
                  </View>
                  {!!l.item_match && <Text style={styles.catalogue}>catalogue: {l.item_match.name}</Text>}
                  <View style={styles.two}>
                    <View style={{ flex: 1 }}><Text style={styles.miniLabel}>Brand</Text><TextInput value={l.brand} onChangeText={(v) => setL(i, { brand: v })} style={styles.input} testID={`quote-scan-line-brand-${i}`} /></View>
                    <View style={{ flex: 1 }}><Text style={styles.miniLabel}>Model</Text><TextInput value={l.model} onChangeText={(v) => setL(i, { model: v })} style={styles.input} testID={`quote-scan-line-model-${i}`} /></View>
                  </View>
                  <View style={styles.two}>
                    <View style={{ flex: 1 }}><Text style={styles.miniLabel}>Qty</Text><TextInput value={l.qty} onChangeText={(v) => setL(i, { qty: v })} keyboardType="decimal-pad" style={styles.input} testID={`quote-scan-line-qty-${i}`} /></View>
                    <View style={{ flex: 1 }}><Text style={styles.miniLabel}>Unit</Text><TextInput value={l.unit} onChangeText={(v) => setL(i, { unit: v })} style={styles.input} testID={`quote-scan-line-unit-${i}`} /></View>
                  </View>
                  <View style={styles.two}>
                    <View style={{ flex: 1 }}><Text style={styles.miniLabel}>Price / unit</Text><TextInput value={l.list_price} onChangeText={(v) => setL(i, { list_price: v })} keyboardType="decimal-pad" style={styles.input} testID={`quote-scan-line-price-${i}`} /></View>
                    <View style={{ flex: 1 }}><Text style={styles.miniLabel}>Discount (line)</Text><TextInput value={l.discount} onChangeText={(v) => setL(i, { discount: v })} keyboardType="decimal-pad" style={styles.input} testID={`quote-scan-line-discount-${i}`} /></View>
                  </View>
                  <Text style={[styles.lineTotal, lineNet(l) < 0 && { color: '#DC2626' }]} testID={`quote-scan-line-total-${i}`}>Net {money(lineNet(l), cur)}</Text>
                </View>
              ))}
              <View style={styles.totals}>
                {discTotal > 0 && <Text style={styles.muted} testID="quote-scan-discount-total">Discount − {money(discTotal, cur)}</Text>}
                <Text style={styles.muted} testID="quote-scan-subtotal">Subtotal (after discount) {money(subtotal, cur)}</Text>
                <TouchableOpacity style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }} onPress={() => setVatOn(!vatOn)} testID="quote-scan-vat-toggle">
                  <Ionicons name={vatOn ? 'checkbox' : 'square-outline'} size={17} color={vatOn ? '#0F766E' : '#6B7280'} /><Text style={styles.muted} testID="quote-scan-vat">{vatOn ? `VAT ${Number(lk.vat_pct ?? 5)}%` : 'No VAT'} {money(vat, cur)}</Text>
                </TouchableOpacity>
                <Text style={styles.grand} testID="quote-scan-total">{money(total, cur)}</Text>
                <Text style={styles.hint}>Total incl. VAT</Text>
              </View>
              <Text style={styles.label}>Final amount on the document (incl. VAT)</Text>
              <TextInput value={finalAmount} onChangeText={setFinalAmount} keyboardType="decimal-pad" style={styles.input} placeholder="Type it from the document" placeholderTextColor="#9CA3AF" testID="quote-scan-final-amount" />
              <Text style={styles.hint}>{scan.check?.printed_total != null ? `Read off the document: ${money(scan.check.printed_total, cur)}${scan.check.vat_extra && scan.check.doc_final != null && Math.abs(scan.check.doc_final - scan.check.printed_total) > 1 ? ' before VAT (VAT charged extra)' : ''}` : 'Not read — type it from the document'}</Text>
              {(scan.check?.notes || []).map((n, k) => <Text key={k} style={styles.hint} testID={`quote-scan-check-note-${k}`}>• {n}</Text>)}
              {!complete && <Text style={styles.info} testID="quote-scan-partial">Partial order — {lines.length} of {scan.lines?.length || 0} quoted line(s) kept, so the document's final amount is not compared.</Text>}
              {mismatch && <Text style={styles.err} testID="quote-scan-total-mismatch">{finalNum == null || Number.isNaN(finalNum) ? 'Type the final amount printed on the document (incl. VAT) to continue.' : `The lines add up to ${money(total, cur)} incl. VAT, but the document's final amount is ${money(finalNum, cur)} (difference ${money(total - finalNum, cur)}). Check the prices, discounts and VAT — the order can't be created until they match.`}</Text>}
            </View>}
            <View style={styles.card} testID="quote-scan-terms">
              <Text style={styles.cardTitle}>Document · {scan.file?.name}</Text>
              <Text style={styles.label}>Quotation ref</Text><TextInput value={ref} onChangeText={setRef} style={styles.input} testID="quote-scan-ref" />
              <View style={styles.two}>
                <View style={{ flex: 2 }}><Text style={styles.label}>Payment terms</Text><TextInput value={terms} onChangeText={setTerms} style={styles.input} testID="quote-scan-payment-terms" /></View>
                <View style={{ flex: 1 }}><Text style={styles.label}>Delivery days</Text><TextInput value={deliveryDays} onChangeText={setDeliveryDays} keyboardType="number-pad" style={styles.input} testID="quote-scan-delivery-days" /></View>
              </View>
              <Text style={styles.label}>Notes</Text><TextInput value={notes} onChangeText={setNotes} style={styles.input} testID="quote-scan-notes" />
            </View>
            {!!att && (
              <View style={[styles.card, { backgroundColor: '#F0FDFA', borderColor: '#99F6E4' }]} testID="quote-scan-attach-actions">
                <Text style={styles.modeTxt}>{att.can_create_po ? `${att.number} is fully approved — attach the quotation and raise the purchase order from it in one go, or only attach it.` : `${att.number} is still in approval — the quotation is attached and selected now; the purchase order is raised once it is approved.`}</Text>
                {att.can_create_po && <TouchableOpacity style={[styles.primary, (saving || !!scan.already_used) && { opacity: 0.6 }]} disabled={saving || !!scan.already_used} onPress={() => attachQuote(true)} testID="quote-scan-attach-create-po"><Text style={styles.primaryTxt}>{saving ? 'Saving…' : 'Attach & raise the purchase order'}</Text></TouchableOpacity>}
                <TouchableOpacity style={[att.can_create_po ? styles.ghost : styles.primary, (saving || !!scan.already_used) && { opacity: 0.6 }]} disabled={saving || !!scan.already_used} onPress={() => attachQuote(false)} testID="quote-scan-attach"><Text style={att.can_create_po ? styles.ghostTxt : styles.primaryTxt}>{saving ? 'Saving…' : `Attach to ${att.number}`}</Text></TouchableOpacity>
                <TouchableOpacity style={styles.ghost} disabled={saving} onPress={discard} testID="quote-scan-discard"><Text style={styles.ghostTxt}>Discard scan</Text></TouchableOpacity>
              </View>
            )}
            {!att && <View style={styles.card} testID="quote-scan-request">
              <Text style={styles.cardTitle}>Request</Text>
              <Text style={styles.label}>Deliver to (store)</Text>
              <View style={styles.chips}>{Array.from(new Set([branch, ...lk.branches])).filter(Boolean).map((b) => <TouchableOpacity key={b} onPress={() => setBranch(b)} style={[styles.chip, branch === b && styles.chipOn]} testID={`quote-scan-branch-${b}`}><Text style={[styles.chipTxt, branch === b && styles.chipTxtOn]}>{b}</Text></TouchableOpacity>)}</View>
              <Text style={styles.label}>Category</Text>
              <View style={styles.chips}>{lk.categories.map((c) => <TouchableOpacity key={c.category_id} onPress={() => setCategoryId(c.category_id)} style={[styles.chip, categoryId === c.category_id && styles.chipOn]} testID={`quote-scan-category-${c.category_id}`}><Text style={[styles.chipTxt, categoryId === c.category_id && styles.chipTxtOn]}>{c.name}</Text></TouchableOpacity>)}</View>
              <Text style={styles.label}>Why / justification (optional)</Text><TextInput value={justification} onChangeText={setJustification} style={styles.input} placeholder={`Supplier quotation ${ref} (scanned)`} placeholderTextColor="#9CA3AF" testID="quote-scan-justification" />
            </View>}
            {!att && <View style={[styles.card, { backgroundColor: scan.direct_po ? '#ECFDF5' : '#EFF6FF', borderColor: scan.direct_po ? '#A7F3D0' : '#BFDBFE' }]} testID="quote-scan-mode">
              <Text style={styles.modeTxt}>{scan.direct_po ? 'Admin — the purchase order is created immediately, no approval needed.' : 'Goes through the normal approval chain; the PO is raised automatically once approved.'}</Text>
              <TouchableOpacity style={[styles.primary, (saving || !!scan.already_used || mismatch || !!badLine) && { opacity: 0.6 }]} disabled={saving || !!scan.already_used || mismatch || !!badLine} onPress={create} testID="quote-scan-create"><Text style={styles.primaryTxt}>{saving ? 'Creating…' : scan.direct_po ? 'Create purchase order' : 'Create & send for approval'}</Text></TouchableOpacity>
              <TouchableOpacity style={styles.ghost} disabled={saving} onPress={discard} testID="quote-scan-discard"><Text style={styles.ghostTxt}>Discard scan</Text></TouchableOpacity>
            </View>}
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  centerFill: { paddingVertical: 60, alignItems: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 17, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  link: { fontSize: 12.5, fontWeight: '800', color: Colors.primary },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 14, gap: 6 },
  cardTitle: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  muted: { fontSize: 12, color: Colors.textSecondary, lineHeight: 17 },
  hint: { fontSize: 11, color: Colors.textSecondary, marginTop: 4 },
  err: { color: '#B91C1C', backgroundColor: '#FEF2F2', borderRadius: 10, padding: 10, fontSize: 12.5, fontWeight: '600' },
  warn: { color: '#92400E', backgroundColor: '#FFFBEB', borderRadius: 10, padding: 10, fontSize: 12, fontWeight: '600' },
  info: { color: '#1E40AF', backgroundColor: '#EFF6FF', borderRadius: 10, padding: 10, fontSize: 12, fontWeight: '600', marginTop: 6 },
  pickRow: { flexDirection: 'row', gap: 8, marginTop: 8 },
  pickBtn: { flex: 1, alignItems: 'center', gap: 4, paddingVertical: 12, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#FDF2F5' },
  pickTxt: { fontSize: 12, fontWeight: '800', color: Colors.primary },
  pendingRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 8, borderTopWidth: 1, borderTopColor: Colors.border },
  pendingName: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  pendingAmt: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  label: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.6, marginTop: 8, marginBottom: 4 },
  miniLabel: { fontSize: 10, fontWeight: '700', color: Colors.textSecondary, marginBottom: 3, marginTop: 6 },
  input: { backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 11, paddingVertical: 9, fontSize: 13.5, color: Colors.textPrimary },
  two: { flexDirection: 'row', gap: 8 },
  rowBetween: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  match: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingVertical: 7, paddingHorizontal: 10, borderRadius: 8, backgroundColor: '#F9FAFB', borderWidth: 1, borderColor: Colors.border },
  matchTxt: { fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary },
  lineBox: { borderTopWidth: 1, borderTopColor: Colors.border, paddingTop: 10, marginTop: 6 },
  catalogue: { fontSize: 10.5, color: '#065F46', fontWeight: '700', marginTop: 3 },
  lineTotal: { textAlign: 'right', fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary, marginTop: 6 },
  totals: { borderTopWidth: 1, borderTopColor: Colors.border, paddingTop: 10, marginTop: 8, alignItems: 'flex-end', gap: 2 },
  grand: { fontSize: 18, fontWeight: '900', color: Colors.textPrimary },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { paddingHorizontal: 11, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { fontSize: 12, fontWeight: '700', color: Colors.textPrimary },
  chipTxtOn: { color: '#fff' },
  modeTxt: { fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary, lineHeight: 18 },
  primary: { backgroundColor: Colors.primary, borderRadius: 12, paddingVertical: 13, alignItems: 'center', marginTop: 8 },
  primaryTxt: { color: '#fff', fontWeight: '800', fontSize: 14 },
  ghost: { borderRadius: 12, paddingVertical: 11, alignItems: 'center', borderWidth: 1, borderColor: Colors.border, marginTop: 4 },
  ghostTxt: { color: Colors.textPrimary, fontWeight: '700', fontSize: 13 },
  resultTitle: { fontSize: 17, fontWeight: '900', color: '#065F46' },
});
