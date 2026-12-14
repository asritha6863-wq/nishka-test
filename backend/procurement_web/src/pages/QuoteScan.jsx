import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ScanLine, Plus, Trash2, FileText, CheckCircle2, Send, ArrowLeft, Clock3, Smartphone, Globe, MessageCircle } from 'lucide-react';
import { get, post, upload, openFile } from '../api';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Field, Input, Select, Textarea, useToast, Notice, Empty } from '../ui';
import { money, fmtDate } from '../format';
import { SupplierPicker } from '../components/SupplierPicker';
import { DateInput } from '../components/DateInput';
import { DueFields, dueBody, dueReady } from '../components/IssueDue';

/* pt.434 — Scan a supplier quotation (PDF / photo) → review what was read → request + quotation + PO in one go.
   Admins: PO created at once. Everyone else: the request goes through the normal approval chain, PO auto-raised on approval. */
const VIA_ICON = { web: Globe, app: Smartphone, whatsapp: MessageCircle };
const blankLine = () => ({ line_id: Math.random().toString(36).slice(2, 10), description: '', brand: '', model: '', qty: 1, unit: 'pcs', list_price: 0, discount: 0, item_id: '' });
/* pt.580 — price before discount × qty − discount = net amount (before VAT) */
const lineNet = (l) => Math.round((Number(l.qty || 0) * Number(l.list_price || 0) - Number(l.discount || 0)) * 100) / 100;

/* pt.435 — straight from the result: issue the fresh PO (signatures permitting) and e-mail the PDF to the supplier */
function EmailPoCard({ po, onSent }) {
  const toast = useToast();
  const [to, setTo] = useState(po.supplier?.email || '');
  const [due, setDue] = useState({ value: po.due_suggestion || '', skip: false });  // pt.568 — payment due date asked on issue
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null);
  const [error, setError] = useState('');
  const send = async () => {
    setBusy(true); setError('');
    try {
      const r = await post(`/api/procurement/purchase-orders/${po.po_id}/issue-and-email`, { to: to.trim() || undefined, note: note.trim() || undefined, ...(po.status === 'draft' ? dueBody(due.value, due.skip) : {}) });
      if (!r.ok) { setError(r.error || 'Could not send'); onSent?.(r); return; }
      setDone(r); onSent?.(r);
      toast(r.status === 'suppressed' ? `Logged — e-mail to ${r.to} is suppressed on this preview (Safety Mode)` : `PO e-mailed to ${r.to}`, 'success'); // date-fmt-ok (e-mail recipient)
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  };
  if (done) return (
    <Card className="mt-4" testId="qs-email-done">
      <Notice tone="success" testId="qs-email-done-note">{done.issued_now ? `${po.number} issued and ` : ''}{done.status === 'suppressed' ? `e-mail to ${done.to} logged (suppressed on this preview)` : `PDF e-mailed to ${done.to}`}{done.cc_names?.length ? ` · copied to ${done.cc_names.join(', ')}` : ''}. The supplier can confirm the order and delivery date from the e-mail.</Notice>{/* date-fmt-ok (e-mail recipient) */}
    </Card>
  );
  return (
    <Card title="E-mail the PO to the supplier" className="mt-4" testId="qs-email-card">
      <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] items-end">
        <Field label="Supplier e-mail" hint={po.supplier?.email ? 'From the supplier card' : 'The supplier has no e-mail on file — type one'}><Input value={to} onChange={(e) => setTo(e.target.value)} placeholder="orders@supplier.ae" data-testid="qs-email-to" /></Field>
        <Field label="Note to the supplier (optional)"><Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. please confirm the delivery date" data-testid="qs-email-note" /></Field>
        <button className="btn-primary" disabled={busy || !to.trim() || (po.status === 'draft' && !dueReady(due.value, due.skip))} onClick={send} data-testid="qs-email-send"><Send size={15} /> {busy ? 'Sending…' : po.status === 'draft' ? 'Issue & e-mail PO' : 'E-mail PO'}</button>
      </div>
      {po.status === 'draft' && <div className="mt-3 max-w-sm"><DueFields value={due.value} skip={due.skip} onChange={(v) => setDue({ ...due, value: v })} onSkip={(v) => setDue({ ...due, skip: v })} terms={po.payment_terms} testPrefix="qs-due" /></div>}
      <div className="text-[11.5px] text-ink/50 mt-2">The PO is issued first (signatures must be in place), then the PDF goes to the supplier with you and the procurement team in copy. Several e-mails? Separate them with a comma.</div>
      {error && <div className="mt-3"><Notice tone="error" testId="qs-email-error">{error}</Notice></div>}
    </Card>
  );
}

/* the price read for each line of the request: the whole line where the request prices it so, else the net price per unit */
const attachPrices = (att) => Object.fromEntries((att?.lines || []).map((l) => {
  const q = l.quoted;
  if (!q) return [l.line_id, ''];
  if (l.price_is_total) return [l.line_id, q.total ?? ''];
  const per = q.total != null && Number(q.qty) > 0 ? Math.round(Number(q.total) / Number(q.qty) * 10000) / 10000 : q.unit_price;
  return [l.line_id, per ?? ''];
}));

function AttachLines({ att, prices, setPrices, net, vat, total, aed, diff }) {
  const cur = att.currency || 'AED';
  const pct = att.approved_total ? Math.round(Math.abs(diff) / att.approved_total * 1000) / 10 : null;
  return (
    <Card title={`Prices for ${att.number}`} testId="qs-attach-lines-card">
      <div className="overflow-x-auto">
        <table className="w-full text-[13px]" data-testid="qs-attach-lines">
          <thead><tr><th className="th">Item on the request</th><th className="th text-right">Qty</th><th className="th text-right">Request price</th><th className="th">Read from the quotation</th><th className="th text-right">Quoted price ({cur}, before VAT)</th></tr></thead>
          <tbody>{att.lines.map((l) => (
            <tr key={l.line_id} data-testid={`qs-attach-line-${l.line_id}`}>
              <td className="td font-semibold">{l.description}{(l.brand || l.model) && <div className="text-[11px] text-ink/50 font-normal">{[l.brand, l.model].filter(Boolean).join(' · ')}</div>}</td>
              <td className="td text-right num">{Number(l.qty)} {l.unit}</td>
              <td className="td text-right num text-ink/55">{money(l.price_is_total ? l.est_total : l.est_unit_price, cur)}{l.price_is_total && <div className="text-[10.5px]">line total</div>}</td>
              <td className="td text-[12px] text-ink/60">{l.quoted ? <>{l.quoted.description}{l.quoted.qty != null && Number(l.quoted.qty) !== Number(l.qty) ? <span className="text-amber font-semibold"> · quoted qty {Number(l.quoted.qty)}</span> : ''}</> : <span className="text-amber font-semibold">not found on the quotation — type the price</span>}</td>
              <td className="td w-40"><Input type="number" min="0" step="any" className="text-right !px-2" value={prices[l.line_id] ?? ''} onChange={(e) => setPrices((p) => ({ ...p, [l.line_id]: e.target.value }))} data-testid={`qs-attach-price-${l.line_id}`} />{l.price_is_total && <div className="text-[10.5px] text-ink/45 text-right">whole line</div>}</td>
            </tr>))}</tbody>
        </table>
      </div>
      {att.unmatched?.length > 0 && <div className="mt-3"><Notice tone="warn" testId="qs-attach-unmatched">{att.unmatched.length} line(s) on the quotation are not on the request and are left out: {att.unmatched.map((u) => u.description).filter(Boolean).join('; ')}. To order them, edit the request first.</Notice></div>}
      <div className="flex flex-wrap justify-end items-center gap-x-6 gap-y-2 mt-3 text-[13px]">
        <div>Subtotal <b className="num" data-testid="qs-attach-subtotal">{money(net, cur)}</b></div>
        <div>{Number(att.vat_pct) > 0 ? `VAT ${Number(att.vat_pct)}%` : 'No VAT'} <b className="num" data-testid="qs-attach-vat">{money(vat, cur)}</b></div>
        <div>Quotation total <b className="num text-[15px]" data-testid="qs-attach-total">{money(total, cur)}</b>{cur !== 'AED' && <span className="text-ink/50"> · {money(aed)}</span>}</div>
      </div>
      {diff != null && net > 0 && <div className="mt-3"><Notice tone={diff > 1 ? 'warn' : 'success'} testId="qs-attach-variance">
        {diff > 1 ? <><b>{money(diff)}{pct != null ? ` (${pct}%)` : ''} above</b> the approved {money(att.approved_total)}. This is allowed — the difference is written on the request and shown to the people who sign the PO.</>
          : diff < -1 ? <><b>{money(-diff)}{pct != null ? ` (${pct}%)` : ''} below</b> the approved {money(att.approved_total)}.</> : <>Same as the approved {money(att.approved_total)}.</>}
      </Notice></div>}
      {diff == null && <div className="text-[11.5px] text-ink/50 mt-2" data-testid="qs-attach-in-approval">The request is still in approval (estimate {money(att.est_total)}) — selecting this quotation re-prices it.</div>}
    </Card>
  );
}

export default function QuoteScan() {
  const nav = useNavigate();
  const toast = useToast();
  const { caps } = useAuth();
  const [sp, setSp] = useSearchParams();
  const scanId = sp.get('scan_id');
  const prId = sp.get('pr_id') || '';   // the quotation is for an EXISTING request → it is attached to it (and, once approved, becomes its PO)
  const go = (o = {}) => setSp(prId ? { ...o, pr_id: prId } : o);
  const [target, setTarget] = useState(null);
  const [prices, setPrices] = useState({});
  const fileRef = useRef(null);
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState(null);
  const [scan, setScan] = useState(null);
  const [donePo, setDonePo] = useState(null);
  const [lk, setLk] = useState({ branches: [], categories: [], departments: [] });
  const [suppliers, setSuppliers] = useState([]);
  const [form, setForm] = useState(null);
  const [saving, setSaving] = useState(false);
  const [result, setResult] = useState(null);

  useEffect(() => {
    Promise.all([get('/api/procurement/lookups'), get('/api/procurement/suppliers').catch(() => ({ suppliers: [] }))])
      .then(([l, s]) => { setLk(l); setSuppliers(s.suppliers || []); }).catch(() => {});
  }, []);
  const loadPending = () => get('/api/procurement/quote-scan?status=pending').then((r) => setPending(r.scans || [])).catch(() => setPending([]));
  useEffect(() => { if (!scanId) { setScan(null); setForm(null); setResult(null); setDonePo(null); loadPending(); } }, [scanId]);
  useEffect(() => { if (!prId) { setTarget(null); return; } get(`/api/procurement/requisitions/${prId}`).then(setTarget).catch((e) => toast(e.message, 'error')); }, [prId]);
  useEffect(() => {  // pt.435 — a reopened completed scan still offers to e-mail the PO it created
    if (!scan?.po_id || scan.status === 'pending' || result) { setDonePo(null); return; }
    get(`/api/procurement/purchase-orders/${scan.po_id}`).then(setDonePo).catch(() => setDonePo(null));
  }, [scan?.po_id, scan?.status, result]);
  useEffect(() => {
    if (!scanId) return;
    setBusy(true);
    get(`/api/procurement/quote-scan/${scanId}${prId ? `?pr_id=${prId}` : ''}`).then((s) => { setScan(s); setForm(toForm(s)); setPrices(attachPrices(s.attach)); }).catch((e) => { toast(e.message, 'error'); go(); }).finally(() => setBusy(false));
  }, [scanId]);

  const toForm = (s) => ({
    branch: s.default_branch || lk.branches?.[0] || 'HO', category_id: s.category_suggest || '', department: '', needed_by: '', justification: '',
    supplier_id: s.supplier_match?.supplier_id || '', supplier_name: s.supplier_match?.name || s.supplier?.name || '', match_why: s.supplier_match?.why || '',
    sup: { contact_person: s.supplier?.contact_person || '', phone: s.supplier?.phone || '', email: s.supplier?.email || '', address: s.supplier?.address || '', trn: s.supplier?.trn || '' },
    quote_ref: s.ref_no || '', quote_date: s.doc_date || '', valid_until: s.valid_until || '', payment_terms: s.payment_terms || '', delivery_days: s.delivery_days ?? '',
    expected_delivery: '', notes: s.notes || '',
    lines: (s.lines || []).map((l) => ({ ...l, list_price: l.list_price ?? l.unit_price ?? 0, discount: l.discount || 0, item_id: l.item_match?.item_id || '' })),
    vat_applies: s.vat_applies ?? (s.check?.vat_pct ?? 5) > 0, final_amount: s.check?.doc_final ?? '',
  });

  const pick = async (files) => {
    const file = files?.[0];
    if (fileRef.current) fileRef.current.value = '';
    if (!file) return;
    setBusy(true);
    try {
      const s = await upload(`/api/procurement/quote-scan/upload?via=web${prId ? `&pr_id=${prId}` : ''}`, file);
      toast(`Read ${s.lines?.length || 0} line(s) from ${s.supplier?.name || 'the document'} — please check every value.`, 'success');
      go({ scan_id: s.scan_id });
    } catch (e) { toast(e.message, 'error'); } finally { setBusy(false); }
  };

  const setL = (i, patch) => setForm((f) => ({ ...f, lines: f.lines.map((l, j) => (j === i ? { ...l, ...patch } : l)) }));
  const subtotal = useMemo(() => (form?.lines || []).reduce((a, l) => a + lineNet(l), 0), [form]);
  const discTotal = useMemo(() => (form?.lines || []).reduce((a, l) => a + Number(l.discount || 0), 0), [form]);
  const qcur = ['AED', 'USD', 'INR'].includes(String(scan?.currency || '').toUpperCase()) ? String(scan.currency).toUpperCase() : 'AED';
  const vatPct = form?.vat_applies ? Number(lk.vat_pct ?? 5) : 0;
  const vat = Math.round(subtotal * vatPct) / 100;
  const totalIncl = Math.round((subtotal + vat) * 100) / 100;
  // pt.580 — owner: blocked until the lines + VAT equal the document's final amount (every scanned line kept); fewer lines = a partial order
  const complete = !!form && form.lines.length >= (scan?.lines?.length || 0);
  const finalNum = form?.final_amount === '' || form?.final_amount == null ? null : Number(form.final_amount);
  const badLine = (form?.lines || []).find((l) => lineNet(l) < 0);
  const mismatch = !!form && complete && (finalNum == null || Math.abs(totalIncl - finalNum) > 1);

  const create = async () => {
    if (!form.lines.length) return toast('Keep at least one line', 'error');
    if (form.lines.some((l) => !l.description.trim())) return toast('Every line needs a description', 'error');
    if (!form.supplier_id && !form.supplier_name.trim()) return toast('Who is the quotation from?', 'error');
    if (badLine) return toast(`${badLine.description || 'A line'}: the discount is more than the price`, 'error');
    if (mismatch) return toast('The lines + VAT must equal the final amount on the document', 'error');
    setSaving(true);
    try {
      const body = {
        branch: form.branch, category_id: form.category_id || null, department: form.department, needed_by: form.needed_by || null, justification: form.justification,
        supplier: { supplier_id: form.supplier_id || null, name: form.supplier_name, ...form.sup, payment_terms: form.payment_terms },
        quote_ref: form.quote_ref, quote_date: form.quote_date || null, valid_until: form.valid_until || null, payment_terms: form.payment_terms,
        delivery_days: form.delivery_days === '' ? null : Number(form.delivery_days), expected_delivery: form.expected_delivery || null, notes: form.notes,
        lines: form.lines.map((l) => { const net = lineNet(l), q = Number(l.qty) || 1, d = Number(l.discount || 0); return ({ description: l.description.trim(), brand: l.brand || '', model: l.model || '', qty: Number(l.qty), unit: l.unit || 'pcs', unit_price: Math.round(net / q * 10000) / 10000, line_total: net, list_price: d > 0 ? Number(l.list_price || 0) : null, discount: d > 0 ? d : null, item_id: l.item_id || null }); }),
        vat_applies: !!form.vat_applies, final_amount: finalNum,
      };
      const r = await post(`/api/procurement/quote-scan/${scanId}/create`, body);
      setResult(r);
      toast(r.mode === 'po_created' ? `${r.po.number} created` : `${r.pr.number} sent for approval`, 'success');
    } catch (e) { toast(e.message, 'error'); } finally { setSaving(false); }
  };

  const discard = async () => {
    if (!window.confirm('Discard this scan? Nothing has been created yet.')) return;
    try { await post(`/api/procurement/quote-scan/${scanId}/discard`); toast('Scan discarded', 'info'); go(); } catch (e) { toast(e.message, 'error'); }
  };

  // ── a quotation for an existing request: the request's own lines, each with the price read off the document ──
  const att = scan?.status === 'pending' ? scan?.attach || null : null;
  const attNet = att ? att.lines.reduce((a, l) => { const p = Number(prices[l.line_id]); return a + (p > 0 ? (l.price_is_total ? p : Math.round(Number(l.qty || 0) * p * 100) / 100) : 0); }, 0) : 0;
  const attVat = Math.round(attNet * Number(att?.vat_pct || 0)) / 100;
  const attTotal = Math.round((attNet + attVat) * 100) / 100;
  const attAed = !att ? 0 : att.currency === 'AED' ? attTotal : (att.fx_per_aed > 0 ? Math.round(attTotal / att.fx_per_aed * 100) / 100 : 0);
  const attDiff = att?.approved_total != null ? Math.round((attAed - att.approved_total) * 100) / 100 : null;
  const attachQuote = async (createPo) => {
    if (!form.supplier_id && !form.supplier_name.trim()) return toast('Who is the quotation from?', 'error');
    const lines = att.lines.filter((l) => Number(prices[l.line_id]) > 0).map((l) => (l.price_is_total ? { line_id: l.line_id, unit_price: 0, line_total: Number(prices[l.line_id]) } : { line_id: l.line_id, unit_price: Number(prices[l.line_id]) }));
    if (!lines.length) return toast('Type the quoted price for at least one item of the request', 'error');
    setSaving(true);
    try {
      const r = await post(`/api/procurement/quote-scan/${scanId}/attach`, {
        pr_id: att.pr_id, supplier: { supplier_id: form.supplier_id || null, name: form.supplier_name, ...form.sup, payment_terms: form.payment_terms },
        quote_ref: form.quote_ref, quote_date: form.quote_date || null, valid_until: form.valid_until || null, payment_terms: form.payment_terms,
        delivery_days: form.delivery_days === '' ? null : Number(form.delivery_days), expected_delivery: form.expected_delivery || null, notes: form.notes, lines, create_po: !!createPo });
      setResult(r);
      toast(r.po ? `${r.po.number} created from the quotation` : `Quotation attached to ${r.pr.number}`, 'success');
    } catch (e) { toast(e.message, 'error'); } finally { setSaving(false); }
  };

  if (!caps.quote_scanner && !prId) return <Notice tone="warn" testId="qs-forbidden">Quotation scanning is for the procurement team and the named quote scanners (Procurement → Settings).</Notice>;

  if (result) {
    const po = result.po, pr = result.pr;
    return (
      <>
        <PageHeader eyebrow="Ordering" title={po ? `${po.number} created` : result.mode === 'attached' ? `Quotation attached to ${pr.number}` : `${pr.number} sent for approval`} />
        <Card testId="qs-result">
          <div className="flex items-start gap-3">
            <CheckCircle2 size={28} className="text-moss shrink-0" />
            <div className="text-[13.5px] flex-1">
              {po ? <p>The purchase order to <b>{po.supplier?.name}</b> for <b>{money(po.total)}</b>{Number(po.vat_amount) > 0 ? ' incl. VAT' : ''} is ready — e-mail it to the supplier below, or open it to check the print details first.</p>
                : result.mode === 'attached' ? <p data-testid="qs-attached-text">The quotation from <b>{result.quote?.supplier_name}</b> for <b>{money(result.quote?.total, result.quote?.currency)}</b> is on request <b>{pr.number}</b> and selected — the request is re-priced from it.{pr.status === 'approved' ? ' Create the purchase order from the request when you are ready.' : ' The purchase order can be raised once the request is fully approved.'}</p>
                : <p>Request <b>{pr.number}</b> ({money(pr.est_total)}{Number(pr.est_vat) > 0 ? ' incl. VAT' : ''} to <b>{pr.selected_supplier_name}</b>) is now with <b>{result.next_stage}</b>. The purchase order is raised automatically the moment the chain approves — you'll get a message.</p>}
              {result.variance && result.variance.state !== 'same' && <p className={`mt-2 font-semibold ${result.variance.state === 'over' ? 'text-rust' : 'text-moss'}`} data-testid="qs-result-variance">{result.variance.text}{result.variance.state === 'over' ? ' — allowed; the difference is written on the request and shown to the people who sign the PO.' : '.'}</p>}
              {result.po_error && <div className="mt-2"><Notice tone="warn" testId="qs-po-error">The quotation is attached, but the purchase order was not created: {result.po_error}</Notice></div>}
              <div className="flex flex-wrap gap-2 mt-4">
                {po && <button className="btn-primary" onClick={() => nav(`/purchase-orders/${po.po_id}`)} data-testid="qs-open-po">Open {po.number}</button>}
                <button className="btn-ghost" onClick={() => nav(`/requisitions/${pr.pr_id}`)} data-testid="qs-open-pr">Open request {pr.number}</button>
                <button className="btn-ghost" onClick={() => { setResult(null); go(); }} data-testid="qs-scan-another"><ScanLine size={14} /> Scan another quotation</button>
              </div>
            </div>
          </div>
        </Card>
        {po && <EmailPoCard po={po} onSent={(r) => setResult((x) => ({ ...x, po: r.po || x.po }))} />}
      </>
    );
  }

  return (
    <>
      <PageHeader eyebrow="Ordering" title={prId ? `Quotation for ${target?.number || 'the request'}` : 'Scan quotation → PO'} sub={prId ? 'Upload the supplier quotation; check the prices read for each item of the request; it is attached to the request — and becomes its purchase order once the request is approved.' : caps.admin ? 'Upload the supplier quotation; check what was read; the purchase order is created at once.' : 'Upload the supplier quotation; check what was read; it goes for approval and the PO is raised automatically when approved.'}
        actions={prId ? <button className="btn-ghost" onClick={() => nav(`/requisitions/${prId}`)} data-testid="qs-back-request"><ArrowLeft size={14} /> Back to {target?.number || 'the request'}</button> : scanId ? <button className="btn-ghost" onClick={() => setSp({})} data-testid="qs-back"><ArrowLeft size={14} /> All scans</button> : null} />
      <input ref={fileRef} type="file" className="hidden" accept=".pdf,.jpg,.jpeg,.png,.webp,.heic" onChange={(e) => pick(e.target.files)} data-testid="qs-file-input" />
      {!scanId && prId && target && (
        <div className="mb-4"><Notice tone="info" testId="qs-target">
          <b className="num">{target.number}</b> · {target.branch}{target.category_name ? ` · ${target.category_name}` : ''} · {target.lines?.length || 0} item(s){target.approved_est_total != null ? <> · approved amount <b className="num">{money(target.approved_est_total)}</b> incl. VAT. A higher quotation is allowed — the difference is shown.</> : <> · still in approval (estimate <b className="num">{money(target.est_total)}</b>).</>}
        </Notice></div>
      )}
      {!scanId && (
        <>
          <Card className="rise" testId="qs-dropzone">
            <div className="flex flex-col items-center justify-center py-10 text-center border-2 border-dashed border-ink/15 rounded-2xl"
              onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); pick(e.dataTransfer.files); }}>
              <div className="w-14 h-14 rounded-2xl bg-brand-soft flex items-center justify-center text-brand-deep mb-3"><ScanLine size={26} /></div>
              <div className="font-extrabold text-[15px]">Drop the supplier's quotation here</div>
              <div className="text-[12.5px] text-ink/55 mt-1 max-w-md">PDF or a sharp photo (jpg, png). Supplier, items, quantities, prices and terms are read for you — you check and edit before anything is created. You can also WhatsApp the PDF to the Nishka number with the word <b>quote</b>.</div>
              <button className="btn-primary mt-4" disabled={busy} onClick={() => fileRef.current?.click()} data-testid="qs-pick-btn">{busy ? 'Reading the quotation…' : 'Choose file'}</button>
            </div>
          </Card>
          {!prId && <Card title="Scans waiting to become a PO" className="mt-4" testId="qs-pending">
            {pending == null ? <Spinner /> : pending.length === 0 ? <Empty title="No scans waiting" hint="Quotations you scan here, in the app or on WhatsApp appear here until you create the PO." /> : (
              <div className="divide-y divide-ink/5">
                {pending.map((s) => { const I = VIA_ICON[s.via] || Globe; return (
                  <button key={s.scan_id} className="w-full text-left flex items-center gap-3 py-2.5 hover:bg-paper-2/60 rounded-lg px-2" onClick={() => setSp(s.for_pr_id ? { scan_id: s.scan_id, pr_id: s.for_pr_id } : { scan_id: s.scan_id })} data-testid={`qs-pending-${s.scan_id}`}>
                    <I size={15} className="text-ink/40 shrink-0" />
                    <div className="flex-1 min-w-0"><div className="font-bold truncate">{s.supplier?.name || 'Supplier not read'} <span className="text-ink/40 font-normal">· {s.ref_no || 'no ref'}</span></div>
                      <div className="text-[11.5px] text-ink/50">{s.lines?.length || 0} line(s) · {s.file?.name} · {fmtDate(s.created_at)}{s.created_by?.name ? ` · ${s.created_by.name}` : ''}</div></div>
                    <b className="num">{s.total != null ? money(s.total) : '—'}{s.check && <span className="block text-[10.5px] text-ink/45 font-normal text-right">incl. VAT</span>}</b>
                  </button>); })}
              </div>
            )}
          </Card>}
        </>
      )}
      {scanId && scan && scan.status !== 'pending' && !busy && (
        <Card testId="qs-done">
          <Notice tone={scan.status === 'discarded' ? 'warn' : 'success'} testId="qs-done-note">
            {scan.status === 'discarded' ? <>This scan was discarded — nothing was created from it.</> : scan.mode === 'attached' ? <>This quotation is attached to request <b>{scan.pr_number}</b>.</> : <>This quotation has already been turned into <b>{scan.po_number ? `purchase order ${scan.po_number}` : `request ${scan.pr_number}`}</b>{scan.mode === 'sent_for_approval' && !scan.po_number ? ' — it is in the approval chain; the PO is raised automatically when approved.' : '.'}</>}
          </Notice>
          <div className="flex flex-wrap gap-2 mt-3">
            {scan.po_id && <button className="btn-primary" onClick={() => nav(`/purchase-orders/${scan.po_id}`)} data-testid="qs-done-open-po">Open {scan.po_number}</button>}
            {scan.pr_id && <button className="btn-ghost" onClick={() => nav(`/requisitions/${scan.pr_id}`)} data-testid="qs-done-open-pr">Open request {scan.pr_number}</button>}
            <button className="btn-ghost" onClick={() => go()} data-testid="qs-done-back"><ScanLine size={14} /> Scan another quotation</button>
          </div>
          {donePo && !donePo.emailed_to && ['draft', 'issued'].includes(donePo.status) && <EmailPoCard po={donePo} onSent={(r) => setDonePo(r.po || donePo)} />}
        </Card>
      )}
      {scanId && (!scan || scan.status === 'pending') && (busy || !form || !scan ? <Spinner label="Reading the quotation…" /> : (
        <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
          <div className="space-y-4">
            {scan.doc_type && scan.doc_type !== 'quotation' && scan.doc_type !== 'proforma' && <Notice tone="warn" testId="qs-doctype">This looks like a <b>{scan.doc_type.replace('_', ' ')}</b>, not a quotation — check the lines carefully before creating a PO.</Notice>}
            {scan.already_used && <Notice tone="warn" testId="qs-already-used">{scan.already_used_text} <button className="underline font-semibold" onClick={() => nav(`/requisitions/${scan.already_used.pr_id}`)} data-testid="qs-already-used-open">Open {scan.already_used.pr_number}</button></Notice>}
            <Card title="Supplier" testId="qs-supplier-card">
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Supplier" className="sm:col-span-2" hint={form.supplier_id ? <span data-testid="qs-supplier-hint">Registered supplier{form.match_why ? ` — already on the list: ${form.match_why} as on this quotation` : ''}</span> : 'New supplier — will be added to the supplier master'}>
                  <SupplierPicker value={form.supplier_name} suppliers={suppliers} testId="qs-supplier" onChange={(v) => setForm((f) => ({ ...f, supplier_name: v, supplier_id: '', match_why: '' }))}
                    onPick={(x) => x?.supplier && setForm((f) => ({ ...f, match_why: '', supplier_id: x.supplier.supplier_id, supplier_name: x.supplier.name, sup: { contact_person: x.supplier.contact_person || '', phone: x.supplier.phone || '', email: x.supplier.email || '', address: x.supplier.address || '', trn: x.supplier.trn || '' } }))} />
                </Field>
                <Field label="TRN"><Input value={form.sup.trn} onChange={(e) => setForm((f) => ({ ...f, sup: { ...f.sup, trn: e.target.value } }))} data-testid="qs-trn" /></Field>
                <Field label="Phone"><Input value={form.sup.phone} onChange={(e) => setForm((f) => ({ ...f, sup: { ...f.sup, phone: e.target.value } }))} data-testid="qs-phone" /></Field>
                <Field label="E-mail"><Input value={form.sup.email} onChange={(e) => setForm((f) => ({ ...f, sup: { ...f.sup, email: e.target.value } }))} data-testid="qs-email" /></Field>
                <Field label="Contact person"><Input value={form.sup.contact_person} onChange={(e) => setForm((f) => ({ ...f, sup: { ...f.sup, contact_person: e.target.value } }))} data-testid="qs-contact" /></Field>
                <Field label="Address" className="sm:col-span-2"><Input value={form.sup.address} onChange={(e) => setForm((f) => ({ ...f, sup: { ...f.sup, address: e.target.value } }))} data-testid="qs-address" /></Field>
              </div>
            </Card>
            {att && <AttachLines att={att} prices={prices} setPrices={setPrices} net={attNet} vat={attVat} total={attTotal} aed={attAed} diff={attDiff} />}
            {!att && <Card title="Items quoted" right={<button className="btn-ghost btn-sm" onClick={() => setForm((f) => ({ ...f, lines: [...f.lines, blankLine()] }))} data-testid="qs-add-line"><Plus size={14} /> Add line</button>} testId="qs-lines-card">
              <div className="overflow-x-auto">
                <table className="w-full text-[13px]" data-testid="qs-lines">
                  <thead><tr><th className="th">Description</th><th className="th">Brand</th><th className="th">Model</th><th className="th text-right">Qty</th><th className="th">Unit</th><th className="th text-right">Price / unit</th><th className="th text-right">Discount</th><th className="th text-right">Net amount</th><th className="th" /></tr></thead>
                  <tbody>
                    {form.lines.map((l, i) => (
                      <tr key={l.line_id} data-testid={`qs-line-${i}`}>
                        <td className="td min-w-[220px]"><Input value={l.description} onChange={(e) => setL(i, { description: e.target.value })} data-testid={`qs-line-desc-${i}`} />{l.item_match && <div className="text-[10.5px] text-moss mt-0.5">catalogue: {l.item_match.name}</div>}</td>
                        <td className="td w-28"><Input value={l.brand} onChange={(e) => setL(i, { brand: e.target.value })} data-testid={`qs-line-brand-${i}`} /></td>
                        <td className="td w-28"><Input value={l.model} onChange={(e) => setL(i, { model: e.target.value })} data-testid={`qs-line-model-${i}`} /></td>
                        <td className="td w-28"><Input type="number" min="0.001" step="any" className="text-right !px-2" value={l.qty} onChange={(e) => setL(i, { qty: e.target.value })} data-testid={`qs-line-qty-${i}`} /></td>
                        <td className="td w-24"><Input className="!px-2" value={l.unit} onChange={(e) => setL(i, { unit: e.target.value })} data-testid={`qs-line-unit-${i}`} /></td>
                        <td className="td w-32"><Input type="number" min="0" step="any" className="text-right !px-2" value={l.list_price} onChange={(e) => setL(i, { list_price: e.target.value })} data-testid={`qs-line-price-${i}`} /></td>
                        <td className="td w-28"><Input type="number" min="0" step="any" className="text-right !px-2" value={l.discount} onChange={(e) => setL(i, { discount: e.target.value })} data-testid={`qs-line-discount-${i}`} /></td>
                        <td className={`td text-right num font-bold ${lineNet(l) < 0 ? 'text-rust' : ''}`} data-testid={`qs-line-total-${i}`}>{money(lineNet(l), qcur)}</td>
                        <td className="td"><button className="text-ink/40 hover:text-rust" onClick={() => setForm((f) => ({ ...f, lines: f.lines.filter((_, j) => j !== i) }))} data-testid={`qs-line-del-${i}`} aria-label="Remove line"><Trash2 size={14} /></button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="flex flex-wrap justify-end items-center gap-x-6 gap-y-2 mt-3 text-[13px]">
                {discTotal > 0 && <div>Discount <b className="num" data-testid="qs-discount-total">− {money(discTotal, qcur)}</b></div>}
                <div>Subtotal (after discount) <b className="num" data-testid="qs-subtotal">{money(subtotal, qcur)}</b></div>
                <label className="flex items-center gap-1.5 cursor-pointer"><input type="checkbox" checked={!!form.vat_applies} onChange={(e) => setForm((f) => ({ ...f, vat_applies: e.target.checked }))} data-testid="qs-vat-applies" /> {form.vat_applies ? `VAT ${Number(lk.vat_pct ?? 5)}%` : 'No VAT'} <b className="num" data-testid="qs-vat">{money(vat, qcur)}</b></label>
                <div>Total incl. VAT <b className="num text-[15px]" data-testid="qs-total">{money(totalIncl, qcur)}</b></div>
              </div>
              <div className="mt-3 grid gap-2 sm:grid-cols-[260px_1fr] items-end" data-testid="qs-final-box">
                <Field label="Final amount on the document (incl. VAT)" hint={scan.check?.printed_total != null ? <span data-testid="qs-printed-total">Read off the document: {money(scan.check.printed_total, qcur)}{scan.check.vat_extra && scan.check.doc_final != null && Math.abs(scan.check.doc_final - scan.check.printed_total) > 1 ? ' before VAT (VAT charged extra)' : ''}</span> : 'Not read — type it from the document'}>
                  <Input type="number" min="0" step="any" className="text-right" value={form.final_amount} onChange={(e) => setForm((f) => ({ ...f, final_amount: e.target.value }))} data-testid="qs-final-amount" />
                </Field>
                <div className="text-[11.5px] text-ink/55 space-y-0.5" data-testid="qs-check-notes">{(scan.check?.notes || []).map((n, k) => <div key={k}>• {n}</div>)}{scan.check?.second_look && <div>• Read twice — the numbers were checked a second time</div>}</div>
              </div>
              {!complete && <Notice tone="info" testId="qs-partial">Partial order — {form.lines.length} of {scan.lines?.length || 0} quoted line(s) kept, so the document's final amount is not compared. Each line's price, discount and amount still has to add up.</Notice>}
              {mismatch && <Notice tone="error" testId="qs-total-mismatch">{finalNum == null ? <>Type the <b>final amount</b> printed on the document (incl. VAT) to continue.</> : <>The lines add up to <b>{money(totalIncl, qcur)}</b>{vat > 0 ? ' incl. VAT' : ''}, but the document's final amount is <b>{money(finalNum, qcur)}</b> (difference {money(totalIncl - finalNum, qcur)}). Check the prices, discounts and VAT against the PDF — the order can't be created until they match.</>}</Notice>}
            </Card>}
          </div>
          <div className="space-y-4">
            <Card title="Document" testId="qs-doc-card">
              <button className="flex items-center gap-2 text-[13px] text-brand-deep hover:underline" onClick={() => openFile(scan.file_id)} data-testid="qs-open-file"><FileText size={15} /> {scan.file?.name}</button>
              <div className="text-[11.5px] text-ink/50 mt-1">{scan.pages_scanned} page(s) read{scan.confidence != null ? ` · confidence ${Math.round(scan.confidence * 100)}%` : ''} · via {scan.via}</div>
              <div className="grid gap-3 mt-3">
                <Field label="Quotation ref"><Input value={form.quote_ref} onChange={(e) => setForm((f) => ({ ...f, quote_ref: e.target.value }))} data-testid="qs-ref" /></Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field label="Quote date"><DateInput value={form.quote_date} onChange={(e) => setForm((f) => ({ ...f, quote_date: e.target.value }))} data-testid="qs-date" /></Field>
                  <Field label="Valid until"><DateInput value={form.valid_until} onChange={(e) => setForm((f) => ({ ...f, valid_until: e.target.value }))} data-testid="qs-valid" /></Field>
                </div>
                <Field label="Payment terms"><Input value={form.payment_terms} onChange={(e) => setForm((f) => ({ ...f, payment_terms: e.target.value }))} data-testid="qs-terms" /></Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field label="Delivery (days)"><Input type="number" min="0" value={form.delivery_days} onChange={(e) => setForm((f) => ({ ...f, delivery_days: e.target.value }))} data-testid="qs-delivery-days" /></Field>
                  <Field label="Expected delivery"><DateInput value={form.expected_delivery} onChange={(e) => setForm((f) => ({ ...f, expected_delivery: e.target.value }))} data-testid="qs-expected" /></Field>
                </div>
                <Field label="Notes"><Textarea value={form.notes} onChange={(e) => setForm((f) => ({ ...f, notes: e.target.value }))} data-testid="qs-notes" /></Field>
              </div>
            </Card>
            {att && <Card testId="qs-attach-actions">
              <Notice tone="info" testId="qs-attach-note">{att.can_create_po ? <>Request <b className="num">{att.number}</b> is fully approved — attach the quotation and raise the purchase order from it in one go, or only attach it.</> : <>Request <b className="num">{att.number}</b> is still in approval — the quotation is attached and selected now; the purchase order is raised once it is approved.</>}</Notice>
              <div className="flex flex-col gap-2 mt-3">
                {att.can_create_po && <button className="btn-primary w-full" disabled={saving || !!scan.already_used} onClick={() => attachQuote(true)} data-testid="qs-attach-create-po">{saving ? 'Saving…' : <><CheckCircle2 size={15} /> Attach & create the purchase order</>}</button>}
                <button className={att.can_create_po ? 'btn-ghost w-full' : 'btn-primary w-full'} disabled={saving || !!scan.already_used} onClick={() => attachQuote(false)} data-testid="qs-attach">{saving ? 'Saving…' : `Attach to ${att.number}`}</button>
                <button className="btn-ghost w-full" disabled={saving} onClick={discard} data-testid="qs-discard">Discard scan</button>
              </div>
            </Card>}
            {!att && <Card title="Request" testId="qs-request-card">
              <div className="grid gap-3">
                <Field label="Deliver to (store)"><Select value={form.branch} onChange={(e) => setForm((f) => ({ ...f, branch: e.target.value }))} data-testid="qs-branch">{(lk.branches || []).map((b) => <option key={b} value={b}>{b}</option>)}{!lk.branches?.includes(form.branch) && <option value={form.branch}>{form.branch}</option>}</Select></Field>
                <Field label="Category" hint={scan.category_suggest ? 'Suggested from the items' : ''}><Select value={form.category_id} onChange={(e) => setForm((f) => ({ ...f, category_id: e.target.value }))} data-testid="qs-category"><option value="">Auto-detect</option>{(lk.categories || []).map((c) => <option key={c.category_id} value={c.category_id}>{c.name}</option>)}</Select></Field>
                <Field label="Needed by"><DateInput value={form.needed_by} onChange={(e) => setForm((f) => ({ ...f, needed_by: e.target.value }))} data-testid="qs-needed-by" /></Field>
                <Field label="Why / justification"><Textarea value={form.justification} placeholder="Optional — defaults to 'Supplier quotation … (scanned)'" onChange={(e) => setForm((f) => ({ ...f, justification: e.target.value }))} data-testid="qs-justification" /></Field>
              </div>
            </Card>}
            {!att && <Card testId="qs-actions">
              <Notice tone={caps.admin ? 'success' : 'info'} testId="qs-mode-note">{caps.admin ? <><b>Admin</b> — the purchase order is created immediately, no approval needed.</> : <><Clock3 size={13} className="inline -mt-0.5" /> Goes through the normal approval chain; the PO is raised automatically once approved.</>}</Notice>
              <div className="flex flex-col gap-2 mt-3">
                <button className="btn-primary w-full" disabled={saving || !!scan.already_used || mismatch || !!badLine} onClick={create} data-testid="qs-create">{saving ? 'Creating…' : caps.admin ? <><CheckCircle2 size={15} /> Create purchase order</> : <><Send size={15} /> Create & send for approval</>}</button>
                <button className="btn-ghost w-full" disabled={saving} onClick={discard} data-testid="qs-discard">Discard scan</button>
              </div>
            </Card>}
          </div>
        </div>
      ))}
    </>
  );
}
