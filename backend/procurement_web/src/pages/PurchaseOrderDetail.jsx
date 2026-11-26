import React, { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams, Link } from 'react-router-dom';
import { Send, Ban, PackageCheck, Receipt, FileDown, CheckSquare, Printer, Save, Mail, PenLine, BellRing, AlertTriangle, ScanLine, MessageCircle, Share2, CalendarClock } from 'lucide-react';
import { get, post, put, openPdf, upload } from '../api';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Table, Badge, Modal, Field, Input, Textarea, useToast, Notice, useAsync, Empty } from '../ui';
import { money as fmtMoney, moneyText, fmtDate, fmtDateTime, qty, todayISO } from '../format';
import { DeliveryPill } from '../components/DeliveryPill';
import { DhText, CurName } from '../components/Money.jsx';
import { OnBehalfButtons } from '../components/SignaturesBoard';
import { SignaturePad, paintStrokes } from '../components/SignaturePad';
import { PaymentsCard } from '../components/PaymentsCard';
import { DocsCard, PureSummary } from '../components/DocsCard';
import { PoApprovalCard } from '../components/PoApproval';
import { SendToSupplierModal, ResendBanner } from '../components/SendToSupplier';
import { PoDateModal, PoDateNote, PoDateResend } from '../components/PoDate.jsx';
import { DateInput } from '../components/DateInput';
import { IssueModal, dueBody } from '../components/IssueDue';
import { EmailProblemBanner, FixContactsModal } from '../components/SupplierContacts';
import { OrnamentTag, SealChoice } from '../components/LineExtras.jsx';
import { SignedCopy } from '../components/SignedCopy.jsx';
import { RecordReply, fmtDubai } from '../components/SupplierReply.jsx';
import { ImportPrintFields, importSeed, importLineSeed, importLineBody, importBody } from '../components/ImportPrintFields.jsx';

/** pt.436 — tiny preview of the signature drawn for this goods receipt */
function SigPreview({ sig }) {
  const ref = useRef(null);
  useEffect(() => {
    const cv = ref.current; if (!cv || !sig) return;
    const ctx = cv.getContext('2d'); ctx.clearRect(0, 0, cv.width, cv.height);
    const k = cv.width / sig.width; ctx.save(); ctx.scale(k, k);
    paintStrokes(ctx, sig.strokes, sig.width, sig.height, { guide: false }); ctx.restore();
  }, [sig]);
  return <canvas ref={ref} width={140} height={Math.round(140 * (sig.height / sig.width))} className="rounded-lg bg-white border border-line/70" data-testid="grn-sign-preview" />;
}

const NOTIF_LABEL = { delivery_due: 'Delivery due reminder', delivery_overdue: 'Overdue delivery nudge', requester_po_issued: 'Requester told: PO issued', po_signature_needed: 'Signer reminded: upload signature', supplier_ack: 'Buyer told: supplier confirmed', supplier_query: 'Buyer told: supplier query' };

/** pt.345 — what the supplier said on the e-mail link (confirm + promised date, or a query) */
/* pt.584 — owner: with every e-mail and on the acceptance, show whether the supplier's WhatsApp went (sent · failed · no mobile) */
const waOk = (w) => w && (w.status === 'sent' || ((w.mode === 'share' || w.mode === 'link') && !w.status));   // share / link = sent from the user's own WhatsApp
const waText = (w) => {
  if (!w) return '';
  const st = String(w.status || '');
  if (w.mode === 'share') return `PDF shared from the phone${w.phone ? ` to +${w.phone}` : ''}`;
  if (w.mode === 'link' && !st) return `opened in WhatsApp${w.phone ? ` for +${w.phone}` : ''} · ${fmtDubai(w.at)}`;
  if (st === 'sent') return `sent to +${w.phone} · ${fmtDubai(w.at)}`;
  if (st === 'no_phone') return 'NOT sent — no mobile number on the supplier card';
  if (st === 'suppressed') return `not sent — preview (Safety Mode)${w.phone ? ` · +${w.phone}` : ''}`;
  if (st.startsWith('skipped')) return 'not sent — QA test PO';
  if (st.startsWith('failed')) return `FAILED${w.phone ? ` to +${w.phone}` : ''} — ${st.replace(/^failed:?\s*/, '') || 'unknown error'}`;
  return st || '—';
};
// the WhatsApp that went with an e-mail: its own record (pt.584), else a WhatsApp sent within 15 min after it
const waForMail = (po, mail) => {
  if (!mail) return null;
  if (mail.whatsapp) return mail.whatsapp;
  const t = new Date(mail.at).getTime();
  return (po.supplier_whatsapps || []).find((w) => { const d = new Date(w.at).getTime() - t; return d >= -60000 && d <= 900000; }) || null;
};
function WaLine({ w, testId }) {
  return (
    <div className={`inline-flex items-center gap-1 ${!w ? 'text-ink/45' : waOk(w) ? 'text-moss' : 'text-rust font-semibold'}`} data-testid={testId}>
      <MessageCircle size={11} /> WhatsApp: {w ? waText(w) : 'none sent with this e-mail'}
    </div>
  );
}

function SupplierAck({ ack, po }) {
  if (!ack?.status) return null;
  const was = (po?.supplier_whatsapps || []).filter((w) => !ack.at || String(w.at) <= String(ack.at));
  const lastW = was.slice(-1)[0];
  const ok = ack.status === 'confirmed';
  return (
    <div className={`mt-3 rounded-xl p-2.5 text-[12px] ${ok ? 'bg-moss-soft/60' : 'bg-amber-soft/70'}`} data-testid="po-supplier-ack">
      <b className={ok ? 'text-moss' : 'text-amber'}>{ok ? '✓ Supplier accepted the PO' : '❓ Supplier query'}</b> · <span data-testid="po-supplier-ack-at">{fmtDubai(ack.at)}</span> · {ack.name}
      <span className="text-ink/50" data-testid="po-supplier-ack-source"> · {ack.source === 'signed_copy' ? `signed & stamped copy · recorded by ${ack.by?.name || 'the team'}` : ack.source === 'email_recorded' ? `by e-mail reply · recorded by ${ack.by?.name || 'the team'}` : ack.source === 'email' ? 'by e-mail reply (read automatically)' : 'via the ACCEPT button in the e-mail'}</span>
      {ok && <div className="text-ink/70">{ack.delivery_date ? <>Delivery promised <b>{fmtDate(ack.delivery_date)}</b></> : 'No delivery date given'}</div>}
      {ack.note && <div className="text-ink/60">“{ack.note}”</div>}
      <div className="mt-1" data-testid="po-supplier-ack-whatsapp">
        {lastW ? <WaLine w={lastW} testId="po-supplier-ack-wa-line" /> : <span className="text-ink/45 inline-flex items-center gap-1"><MessageCircle size={11} /> WhatsApp: none was sent to the supplier before this</span>}
        {was.length > 1 && <span className="text-ink/45"> · {was.length} WhatsApp messages in all</span>}
      </div>
    </div>
  );
}

/** pt.352 — confirmation still awaited: reminders sent · next automatic reminder · one-tap "Remind supplier" */
function AckReminders({ po, onRemind, busy }) {
  const s = po.supplier_ack_state;
  if (!s || s.status !== 'awaiting') return null;
  const rems = po.supplier_ack_reminders || [];
  return (
    <div className="mt-3 rounded-xl bg-amber-soft/50 p-2.5 text-[12px]" data-testid="po-ack-waiting">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span><b className="text-amber">⏳ Awaiting supplier confirmation</b> · {s.waiting_days} working day{s.waiting_days === 1 ? '' : 's'} {rems.length ? 'since the last reminder' : 'since the PO e-mail'}</span>
        {po.can_remind_supplier && <button className="btn-ghost btn-sm text-amber" disabled={busy} onClick={onRemind} data-testid="po-ack-remind"><BellRing size={13} /> Remind supplier</button>}
      </div>
      <div className="text-ink/60 mt-1" data-testid="po-ack-reminders">
        {rems.length ? <>Reminder{rems.length > 1 ? 's' : ''} sent: {rems.map((r) => `#${r.n} ${fmtDate(r.at)}${r.auto ? ' (auto)' : ' (manual)'}${r.whatsapp && r.whatsapp !== 'skipped' ? ' · WhatsApp' : ''}${r.email && r.email !== 'skipped' ? ' · e-mail' : ''}${r.cc_names?.length && r.email && r.email !== 'skipped' ? ` (cc ${r.cc_names.join(', ')})` : ''}`).join(' · ')}.</> : 'No reminder sent yet.'}
        {' '}{s.exhausted ? `All ${s.max} automatic reminder${s.max === 1 ? '' : 's'} done${s.escalated ? ' and the buyer has been told' : ''} — use “Remind supplier” to nudge again.` : s.next_due_at ? `Next automatic reminder ${fmtDate(s.next_due_at)} (${s.auto_reminders}${s.max ? ` of ${s.max}` : ''} automatic so far; every ${s.after_working_days} working days${s.max ? '' : ' until confirmed'}).` : ''}
        {s.phone ? <span className="inline-flex items-center gap-1 ml-1"><MessageCircle size={11} /> WhatsApp +{s.phone}</span> : <span className="ml-1 text-ink/40">· no WhatsApp number on the supplier card</span>}
        {s.escalated && <span className="text-rust font-bold ml-1" data-testid="po-ack-escalated">· buyer told {fmtDate(s.escalated.at)} after {s.escalated.after_reminders} reminder(s)</span>}
      </div>
    </div>
  );
}

/** pt.352 — PO amounts vs the selected quotation / approved estimate. Warning only — never blocks Issue. */
function AuditBanner({ audit }) {
  if (!audit?.flags?.length) return null;
  const money = (v) => fmtMoney(v, audit.currency || 'AED');
  return (
    <div className="mb-4 rounded-2xl border border-amber/40 bg-amber-soft/60 p-4 rise" data-testid="po-audit-banner">
      <div className="font-extrabold text-amber inline-flex items-center gap-1.5 text-[13px]"><AlertTriangle size={15} /> Amount check · {audit.flags.length} warning{audit.flags.length > 1 ? 's' : ''}</div>
      <ul className="mt-1.5 space-y-1 text-[13px] text-ink/80">{audit.flags.map((f) => <li key={f.key} data-testid={`po-audit-flag-${f.key}`}>• <DhText text={f.text} /></li>)}</ul>
      {audit.quote && <div className="mt-2 text-[12px] text-ink/60">Quotation {audit.quote.quote_ref ? <span className="num">{audit.quote.quote_ref}</span> : ''} · {audit.quote.supplier_name} · {money(audit.quote.total)} incl. VAT → PO {money(audit.po_total)}{audit.diff_pct != null ? ` (${audit.diff > 0 ? '+' : ''}${audit.diff_pct}%)` : ''}. Tolerance {money(audit.tolerance)}. The PO can still be issued — the deviation is written into the PO history and the audit log.</div>}
    </div>
  );
}

/** pt.343/346 — the three signature boxes and whether each has an uploaded signature; blocks Issue / E-mail while incomplete.
 *  The signed-in signer can draw right here; admins · 007 · HR · Procurement team can draw / upload on another signer's behalf. */
function SignaturesBanner({ po, onRemind, busy, meId, canSignFor, onSigned }) {
  const [saving, setSaving] = useState(false);
  const s = po.signatures;
  if (!s || s.complete) return null;
  const closed = ['cancelled', 'closed'].includes(po.status);
  return (
    <div className="mb-4 rounded-2xl border border-amber/40 bg-amber-soft/60 p-4 rise" data-testid="po-signatures-banner">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="text-[13px] flex-1 min-w-[260px]">
          <div className="font-extrabold text-amber inline-flex items-center gap-1.5"><PenLine size={15} /> Signatures missing · {s.signed}/{s.total}</div>
          <ul className="mt-1.5 space-y-1.5 text-ink/80">{s.missing.map((m) => (
            <li key={m.label} className="flex flex-wrap items-center gap-2" data-testid={`po-signature-missing-${m.label.split(' ')[0].toLowerCase()}`}>
              <span><b>{m.label}</b>: {m.unmapped ? <span className="text-rust">not mapped — set the signer in Settings → Categories</span> : <>{m.name}{m.employee_id === meId && <span className="pill bg-amber text-white !py-0 ml-1">you</span>} <span className="text-ink/50">— no signature uploaded</span></>}</span>
              {!closed && <OnBehalfButtons signer={m} poId={po.po_id} canSignFor={canSignFor} meId={meId} onDone={onSigned} busy={busy || saving} setBusy={setSaving} />}
            </li>))}</ul>
          {!closed && <div className="text-[12px] text-ink/60 mt-2">“Issue to supplier” and “E-mail to supplier” stay blocked until every box has a signature (<Link to="/my-signature" className="underline" data-testid="po-signatures-my-link">My signature</Link> here, or Profile → Signature in the app).{canSignFor && ' Signatures you set for someone else are recorded in the PO history.'}{s.last_nudge?.at && <> Last reminder {fmtDateTime(s.last_nudge.at)} → {s.last_nudge.names}.</>}</div>}
        </div>
        {!closed && onRemind && <button className="btn-ghost text-amber" disabled={busy || saving} onClick={onRemind} data-testid="po-signatures-remind"><BellRing size={14} /> Remind signers</button>}
      </div>
    </div>
  );
}

export default function PurchaseOrderDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const toast = useToast();
  const { caps, me } = useAuth();
  const { data: po, loading, reload, setData: setPo } = useAsync(() => get(`/api/procurement/purchase-orders/${id}`), [id]);
  const [branches, setBranches] = useState([]);   // pt.514 — cost center picker
  const [payPicks, setPayPicks] = useState([]);   // pt.544 — payment-condition quick picks
  useEffect(() => { get('/api/procurement/lookups').then((l) => { setBranches(l.branches || []); setPayPicks(l.payment_conditions || []); }).catch(() => {}); }, []);
  const [modal, setModal] = useState(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [grn, setGrn] = useState({ delivery_note_no: '', received_at: todayISO(), notes: '', lines: {}, file_id: null });
  const [grnScan, setGrnScan] = useState({ busy: false, result: null });  // pt.435 — receive by photo
  const [dupAsk, setDupAsk] = useState(false);
  const [grnSig, setGrnSig] = useState(null);      // pt.436 — {strokes,width,height,preview} drawn in the GRN modal
  const [sigPad, setSigPad] = useState(false);
  const [sendProof, setSendProof] = useState(true);
  const [signGrn, setSignGrn] = useState(null);    // pt.436 — a posted GRN being signed afterwards
  const grnScanRef = useRef(null);
  const [inv, setInv] = useState({ supplier_invoice_no: '', invoice_date: todayISO(), due_date: '', vat_amount: '', notes: '', lines: {} });
  const [err, setErr] = useState('');
  const [pd, setPd] = useState({ lines: {}, valid_till: '', credit_days: 0, ref_no: '', ref_date: '' });  // pt.342 — PO PDF print details
  const [mailTo, setMailTo] = useState('');  // pt.343 — e-mail PO to supplier
  const [due, setDue] = useState({ value: '', skip: false });  // pt.568 — payment due date asked on issue
  const [mailNote, setMailNote] = useState('');

  const act = async (path, body, ok) => {
    setBusy(true); setErr('');
    try { const r = await post(path, body); toast(ok, 'success'); setModal(null); setNote(''); await reload(); return r; }
    catch (e) { setErr(e.detail || 'Action failed'); toast(e.detail || 'Action failed', 'error'); } finally { setBusy(false); }
  };

  if (loading) return <Spinner />;
  if (!po) return <Notice tone="error">Purchase order not found.</Notice>;
  const cur = po.currency || 'AED';   // pt.544 — the PO, its GRNs, invoices and payments are all in the PO currency
  const money = (v) => fmtMoney(v, cur);
  const grams = (v) => (v == null || v === '' ? '—' : `${qty(v)} g`);
  const remaining = (l) => Number(l.qty) - Number(l.received_qty || 0);
  const svc = po?.supply_kind === 'service';   // pt.590
  const invoiceable = (l) => Math.max(0, Number(l.received_qty || 0) - Number(l.invoiced_qty || 0));
  const openGrn = () => { setErr(''); setDupAsk(false); setGrnScan({ busy: false, result: null }); setGrnSig(null); setSigPad(false); setSendProof(true); setGrn({ delivery_note_no: '', received_at: todayISO(), notes: '', file_id: null, lines: Object.fromEntries(po.lines.map((l) => [l.line_id, { received_qty: remaining(l), rejected_qty: 0, remarks: '' }])) }); setModal('grn'); };
  const postGrn = async (allowDup) => {
    setBusy(true); setErr('');
    const body = { ...grn, received_at: grn.received_at ? `${grn.received_at}T12:00:00+04:00` : null, file_id: grn.file_id || undefined, allow_duplicate_note: !!allowDup,
      signature: grnSig ? { strokes: grnSig.strokes, width: grnSig.width, height: grnSig.height } : undefined, send_proof: grnSig ? sendProof : undefined,
      lines: po.lines.map((l) => ({ line_id: l.line_id, received_qty: Number(grn.lines[l.line_id]?.received_qty || 0), rejected_qty: Number(grn.lines[l.line_id]?.rejected_qty || 0), remarks: grn.lines[l.line_id]?.remarks || '' })) };
    try { const g = await post(`/api/procurement/purchase-orders/${id}/grn`, body); toast(g.signature ? `Goods receipt posted and signed${g.proof_sent ? ' — signed note on its way to the supplier' : ''}` : g.service ? 'Service confirmed as received / done' : 'Goods receipt posted — stock updated', 'success'); setModal(null); setDupAsk(false); await reload(); if (g.proof_sent) refreshSoon(); }
    catch (e) { setErr(e.detail || 'Action failed'); setDupAsk(e.status === 409); if (e.status !== 409) toast(e.detail || 'Action failed', 'error'); }
    finally { setBusy(false); }
  };
  // pt.436 — sign a posted receipt later / view the stamped sheet / (re)send it to the supplier; the proof goes out in the background → refresh shortly after
  const refreshSoon = () => { setTimeout(() => reload(), 4500); setTimeout(() => reload(), 12000); };
  const signLater = async (strokes, width, height) => {
    setBusy(true);
    try { await post(`/api/procurement/grns/${signGrn.grn_id}/sign`, { strokes, width, height, send_proof: sendProof }); toast(`${signGrn.number} signed${sendProof ? ' — signed note on its way to the supplier' : ''}`, 'success'); setSignGrn(null); await reload(); if (sendProof) refreshSoon(); }
    catch (e) { toast(e.detail || 'Could not save the signature', 'error'); } finally { setBusy(false); }
  };
  const sendProofNow = async (g) => {
    setBusy(true);
    try { const r = await post(`/api/procurement/grns/${g.grn_id}/proof/send`, {}); toast(r.message, r.ok ? 'success' : 'error'); await reload(); }
    catch (e) { toast(e.detail || 'Could not send the proof of delivery', 'error'); } finally { setBusy(false); }
  };
  const scanDeliveryNote = async (files) => {
    const file = files?.[0];
    if (grnScanRef.current) grnScanRef.current.value = '';
    if (!file) return;
    setGrnScan({ busy: true, result: null }); setErr('');
    try {
      const r = await upload(`/api/procurement/purchase-orders/${id}/grn-scan`, file);
      setGrnScan({ busy: false, result: r });
      setGrn((g) => ({ ...g, delivery_note_no: r.delivery_note_no || g.delivery_note_no, received_at: r.received_at || g.received_at, file_id: r.file?.file_id || null,
        notes: r.notes ? [g.notes, r.notes].filter(Boolean).join(' · ') : g.notes,
        lines: Object.fromEntries(r.lines.map((l) => [l.line_id, { ...(g.lines[l.line_id] || {}), received_qty: l.suggested_qty, rejected_qty: g.lines[l.line_id]?.rejected_qty || 0, remarks: g.lines[l.line_id]?.remarks || '' }])) }));
      toast(`${r.matched_count} of ${po.lines.length} line(s) matched from the delivery note — check the quantities`, r.matched_count ? 'success' : 'error');
    } catch (e) { setGrnScan({ busy: false, result: null }); setErr(e.detail || e.message || 'Could not read the delivery note'); }
  };
  const openPrint = () => { setErr(''); setPd({ lines: Object.fromEntries(po.lines.map((l) => [l.line_id, { brand: l.brand || '', model: l.model || '', description: l.description, is_asset: !!l.asset, gross_weight: l.gross_weight ?? '', net_weight: l.net_weight ?? '', ...(po.import_layout ? importLineSeed(l) : {}) }])), ...importSeed(po), valid_till: (po.valid_till || '').slice(0, 10), credit_days: po.credit_days ?? 0, ref_no: po.ref_no || '', ref_date: (po.ref_date || '').slice(0, 10), branch: po.branch || '', deliver_branch: po.deliver_branch || '', payment_condition: po.payment_condition || po.payment_terms || '' }); setModal('print'); };
  const wNum = (v) => (v === '' || v == null ? undefined : Number(v));
  const savePrint = async () => {
    setBusy(true); setErr('');
    try {
      await put(`/api/procurement/purchase-orders/${id}/print-details`, { lines: Object.entries(pd.lines).map(([line_id, v]) => ({ line_id, brand: v.brand, model: v.model ?? '', description: v.description, ...(po.asset_kind ? { is_asset: !!v.is_asset } : {}), ...(po.with_weights ? { gross_weight: wNum(v.gross_weight), net_weight: wNum(v.net_weight) } : {}), ...(po.import_layout ? importLineBody(v) : {}) })), ...(po.import_layout ? importBody(pd) : {}), valid_till: pd.valid_till || '', credit_days: Number(pd.credit_days || 0), ref_no: pd.ref_no || '', ref_date: pd.ref_date || '', branch: pd.branch || po.branch, deliver_branch: pd.deliver_branch ?? '', payment_condition: pd.payment_condition ?? '' });
      toast('Print details saved', 'success'); setModal(null); await reload();
    } catch (e) { setErr(e.detail || 'Save failed'); } finally { setBusy(false); }
  };
  const canPrintEdit = !!po?.can_manage && !['cancelled', 'closed', 'billed'].includes(po?.status);
  const setSeal = async (v) => { setBusy(true); try { setPo(await put(`/api/procurement/purchase-orders/${id}/company-seal`, { company_seal: v })); toast(v ? 'Company seal on — the PDF is stamped' : 'Company seal off — the PDF prints without it', 'success'); } catch (e) { toast(e.detail || 'Could not change the seal', 'error'); } finally { setBusy(false); } };
  const sigOk = po.signatures?.complete !== false;
  const sigTitle = sigOk ? undefined : `Blocked — signatures missing: ${po.signatures.missing.map((m) => m.label).join(', ')}`;
  const apOk = po.approval_state ? !!po.approval_state.approved : true;  // pt.516 — every approval box first
  const apTitle = apOk ? sigTitle : po.approval_state.waiting_on ? `Waiting for approval — ${po.approval_state.waiting_on.name || 'the signer'} (${po.approval_state.waiting_on.label})` : po.approval_state.status === 'rejected' ? 'Rejected — fix it and send it for approval again' : 'Send it for approval first';
  const sendMail = async (to) => {
    setBusy(true); setErr('');
    try {
      const r = await post(`/api/procurement/purchase-orders/${id}/email-supplier`, { to: to || undefined, note: mailNote || undefined });
      toast(r.status === 'suppressed' ? `Logged — e-mail to ${r.to} is suppressed on this preview (Safety Mode)` : `PO e-mailed to ${r.to}${r.cc_names?.length ? ` · cc ${r.cc_names.join(', ')}` : ''}`, 'success'); // date-fmt-ok (e-mail recipient)
      setModal(null); setMailNote(''); await reload();
    } catch (e) { setErr(e.detail || 'Could not send'); toast(e.detail || 'Could not send', 'error'); } finally { setBusy(false); }
  };
  const emailSupplier = () => { if (po.supplier?.email) sendMail(''); else { setErr(''); setMailTo(''); setModal('email'); } };
  const remindSigners = async () => { setBusy(true); try { const r = await post(`/api/procurement/purchase-orders/${id}/signatures/remind`, {}); toast(r.message, r.nudged?.length ? 'success' : 'error'); await reload(); } catch (e) { toast(e.detail || 'Could not remind', 'error'); } finally { setBusy(false); } };
  const remindSupplier = async () => { setBusy(true); try { const r = await post(`/api/procurement/purchase-orders/${id}/ack/remind`, {}); toast(r.message, 'success'); await reload(); } catch (e) { toast(e.detail || 'Could not remind the supplier', 'error'); } finally { setBusy(false); } };
  const openIssue = () => { setDue({ value: po.payment_due?.date || po.due_suggestion || '', skip: false }); setModal('issue'); };
  const issuePo = async () => {
    const r = await act(`/api/procurement/purchase-orders/${id}/issue`, dueBody(due.value, due.skip), `${po.number} issued to ${po.supplier?.name}`);
    if (r) setModal(null);
    if (r?.audit?.flags?.length) toast(<>Issued with {r.audit.flags.length} amount warning{r.audit.flags.length > 1 ? 's' : ''} — {r.audit.flags[0].text}</>, 'info');
  };
  const waAgain = async () => {   // pt.552 — one tap: e-mail the new PDF, then the company-WhatsApp note pointing to it; no e-mail / number → the Send window (share the PDF)
    const phone = String(po.supplier_ack_state?.phone || po.supplier?.phone || '').replace(/\D/g, '');
    if (!phone || !po.supplier?.email || !po.can_email) { setModal('send'); return; }
    setBusy(true);
    try {
      const m = await post(`/api/procurement/purchase-orders/${id}/email-supplier`, { wa_nudge: false });
      const w = await post(`/api/procurement/purchase-orders/${id}/whatsapp-supplier`, { phone, mode: 'send' });
      toast(`Version ${po.version} e-mailed to ${m.to} · WhatsApp note ${w.status === 'sent' ? `sent to +${w.phone}` : `— ${w.status}`}`, w.status === 'sent' ? 'success' : 'info'); // date-fmt-ok
      await reload();
    } catch (e) { toast(e.detail || 'Could not re-send — use E-mail or Send to supplier', 'error'); await reload(); } finally { setBusy(false); }
  };
  const lastMail = (po.supplier_emails || []).slice(-1)[0];
  const lastWa = (po.supplier_whatsapps || []).slice(-1)[0];
  const openInv = () => { setErr(''); setInv({ supplier_invoice_no: '', invoice_date: todayISO(), due_date: '', vat_amount: '', notes: '', lines: Object.fromEntries(po.lines.map((l) => [l.line_id, { qty: invoiceable(l), unit_price: l.unit_price }])) }); setModal('invoice'); };
  const invSubtotal = Object.values(inv.lines).reduce((s, l) => s + Number(l.qty || 0) * Number(l.unit_price || 0), 0);

  return (
    <>
      <PageHeader eyebrow={`Purchase order · ${po.branch}`} title={<span className="num">{po.number}</span>} sub={<span className="flex items-center gap-2"><Badge status={po.status} /> <span>{po.supplier?.name} · from <span className="num">{po.pr_number}</span></span></span>}
        actions={<>
          {me?.can_po_docs !== false && <button className="btn-ghost" onClick={() => openPdf(`/api/procurement/purchase-orders/${id}/pdf`)} data-testid="po-pdf-btn"><FileDown size={15} /> {po.is_bill ? 'Bill PO (PDF)' : 'Generate PO (PDF)'}</button>}
          {canPrintEdit && <button className="btn-ghost" onClick={openPrint} data-testid="po-print-details-btn"><Printer size={15} /> Print details</button>}
          {po.can_set_po_date && <button className="btn-ghost" onClick={() => setModal('podate')} data-testid="po-date-btn"><CalendarClock size={15} /> PO date</button>}
          {po.can_send_supplier && <button className="btn-success" disabled={busy || !sigOk} title={sigTitle} onClick={() => setModal('send')} data-testid="po-send-supplier-btn"><Share2 size={15} /> Send to supplier</button>}
          {po.can_email && <button className="btn-dark" disabled={busy || !sigOk} title={sigTitle} onClick={emailSupplier} data-testid="po-email-btn"><Mail size={15} /> {lastMail ? 'E-mail again' : po.is_bill ? 'Send to supplier for acceptance' : 'E-mail to supplier'}</button>}
          {po.status === 'draft' && po.can_manage && <button className="btn-primary" disabled={busy || !sigOk || !apOk} title={apTitle} onClick={openIssue} data-testid="po-issue-btn"><Send size={15} /> Issue to supplier</button>}
          {po.can_receive && <button className="btn-success" onClick={openGrn} data-testid="po-grn-btn"><PackageCheck size={15} /> {svc ? 'Confirm service received' : 'Receive goods'}</button>}
          {po.can_invoice && <button className="btn-dark" onClick={openInv} data-testid="po-invoice-btn"><Receipt size={15} /> Record invoice</button>}
          {['received', 'partially_received'].includes(po.status) && caps.procurement && <button className="btn-ghost" onClick={() => setModal('close')} data-testid="po-close-btn"><CheckSquare size={15} /> Close PO</button>}
          {['draft', 'issued'].includes(po.status) && caps.procurement && <button className="btn-ghost text-rust" onClick={() => setModal('cancel')} data-testid="po-cancel-btn"><Ban size={15} /> Cancel</button>}
        </>} />

      {po.is_bill && <div className="mb-4"><Notice tone={po.supplier_ack?.status === 'confirmed' ? 'success' : 'warn'} testId="po-bill-banner"><b data-testid="po-bill-send-state">{po.supplier_ack?.status === 'confirmed' ? `Bill PO — accepted by the supplier (${po.supplier_ack.name}).` : po.supplier_ack?.status === 'query' ? 'Bill PO — the supplier raised a query.' : lastMail ? 'Bill PO — e-mailed to the supplier for acceptance.' : 'Bill PO — not sent to the supplier yet (use “Send to supplier for acceptance”).'}</b> Supplier bill <span className="num">{po.bill?.bill_no || '—'}</span> · invoice <button className="num underline decoration-dotted font-bold" onClick={() => nav(`/invoices/${po.bill?.inv_id}`)} data-testid="po-bill-invoice-link">{po.bill?.inv_number}</button> · approved through <button className="num underline decoration-dotted font-bold" onClick={() => nav(`/requisitions/${po.pr_id}`)} data-testid="po-bill-pr-link">{po.pr_number}</button>. To get it paid, use <b>Ask for payment</b> below — the Finance head approves, Accounts pays and the invoice is settled.</Notice></div>}
      {<SignaturesBanner po={po} busy={busy} meId={me?.employee_id} canSignFor={!!(caps.admin || caps.procurement || ['007', '110'].includes(String(me?.employee_id)) || String(me?.role || '').toLowerCase() === 'hr')} onSigned={reload} onRemind={(caps.procurement || caps.admin || po.can_email) ? remindSigners : null} />}
      <AuditBanner audit={po.audit} />
      <EmailProblemBanner po={po} onFix={po.can_manage ? () => setModal('contacts') : null} />
      <ResendBanner po={po} busy={busy} canEmail={po.can_email && sigOk} canWa={po.can_send_supplier && sigOk} onEmail={emailSupplier} onWhatsApp={waAgain} />
      {!po.supplier_copy?.resend && <PoDateResend po={po} />}

      <div className="grid lg:grid-cols-[1fr_340px] gap-4 items-start">
        <div className="space-y-4">
          <Card title="Lines" pad={false} className="rise" testId="po-lines">
            <Table testId="po-lines-table" rows={po.lines} rowKey={(l) => l.line_id} cols={[
              { h: '#', render: (l, i) => <span className="text-ink/40">{i + 1}</span> },
              { h: 'Description', render: (l) => <><span className="font-semibold">{l.description}</span><OrnamentTag text={l.ornament_text} testId={`po-line-ornament-tag-${l.line_id}`} />{(l.brand || l.model) && <div className="text-[11px] text-ink/50" data-testid={`po-line-brand-${l.line_id}`}>{[l.brand && `Brand: ${l.brand}`, l.model && `Model: ${l.model}`].filter(Boolean).join(' · ')}</div>}{l.asset && <div className="mt-0.5"><span className="inline-flex items-center rounded-full bg-[#D83A5D]/10 px-2 py-0.5 text-[10.5px] font-semibold text-[#D83A5D]" data-testid={`po-line-asset-${l.line_id}`}>{(l.asset_tags || []).length ? `Asset · ${l.asset_tags.join(', ')}` : 'Company asset · tag on receipt'}</span></div>}</> },
              { h: po.with_weights ? 'Pieces' : 'Ordered', right: true, render: (l) => `${qty(l.qty)} ${po.with_weights ? 'pcs' : l.unit || ''}` },
              { h: 'Received', right: true, render: (l) => <span className={Number(l.received_qty) >= Number(l.qty) ? 'text-moss font-bold' : Number(l.received_qty) > 0 ? 'text-amber font-bold' : 'text-ink/40'}>{qty(l.received_qty)}</span> },
              { h: 'Invoiced', right: true, render: (l) => <span className="text-ink/60">{qty(l.invoiced_qty)}</span> },
              ...(po.with_weights ? [{ h: 'Gross / Net wt.', right: true, render: (l) => <span className="num text-[12px]" data-testid={`po-line-weights-${l.line_id}`}>{grams(l.gross_weight)} / {grams(l.net_weight)}</span> }] : []),
              { h: 'Unit price', right: true, render: (l) => <span className={l.price_is_total ? 'text-ink/50' : ''}>{Number(l.discount) > 0 && l.list_price != null ? <span data-testid={`po-line-list-price-${l.line_id}`}>{money(l.list_price)}</span> : money(l.unit_price)}</span> },
              ...(po.lines.some((l) => Number(l.discount) > 0) ? [{ h: 'Discount', right: true, render: (l) => (Number(l.discount) > 0 ? <span className="num text-moss" data-testid={`po-line-discount-${l.line_id}`}>− {money(l.discount)}</span> : <span className="text-ink/30">—</span>) }] : []),
              { h: po.lines.some((l) => Number(l.discount) > 0) ? 'Net amount' : 'Total', right: true, render: (l) => <><b>{money(l.total)}</b>{l.price_is_total && <div className="text-[10.5px] text-ink/45">priced for the line</div>}</> },
            ]} />
            <div className="px-4 py-3 border-t border-ink/[0.06] text-[13px] space-y-1">
              {Number(po.discount_total) > 0 && <div className="flex justify-end gap-6"><span className="text-ink/55">Discount included</span><span className="num w-32 text-right text-moss" data-testid="po-discount-total">− {money(po.discount_total)}</span></div>}
              <div className="flex justify-end gap-6"><span className="text-ink/55">Subtotal (before VAT)</span><span className="num w-32 text-right" data-testid="po-subtotal">{money(po.subtotal)}</span></div>
              <div className="flex justify-end gap-6"><span className="text-ink/55">VAT {po.vat_pct}%</span><span className="num w-32 text-right" data-testid="po-vat">{money(po.vat_amount)}</span></div>
              <div className="flex justify-end gap-6 font-extrabold text-base"><span>{Number(po.vat_amount) > 0 ? 'Total incl. VAT' : 'Total'}</span><span className="num w-32 text-right" data-testid="po-total">{money(po.total)}</span></div>
              {cur !== 'AED' && <div className="flex justify-end gap-6 text-[12px] text-ink/55" data-testid="po-total-aed"><span>AED value · <DhText text={po.fx_text || ''} /></span><span className="num w-32 text-right font-bold text-ink">{fmtMoney(po.total_aed)}</span></div>}
            </div>
          </Card>
          {!po.is_bill && <Card title={`${svc ? 'Service confirmations' : 'Goods receipts'} · ${po.grns.length}`} pad={false} className="rise rise-1" testId="po-grns">
            <Table testId="po-grn-table" rows={po.grns} rowKey={(g) => g.grn_id} empty={<Empty title="Nothing received yet" hint={po.status === 'draft' ? 'Issue the PO first.' : svc ? 'Use “Confirm service received” once the service is done (policy received, work finished…).' : 'Use “Receive goods” when the delivery arrives.'} />} cols={[
              { h: 'GRN', render: (g) => <span className="num font-bold">{g.number}</span> },
              { h: 'Received', render: (g) => fmtDate(g.received_at) },
              { h: 'By', render: (g) => g.received_by?.name },
              { h: 'Delivery note', key: 'delivery_note_no' },
              { h: 'Signed', render: (g) => g.signature ? <span className="inline-flex items-center gap-1 text-moss font-bold text-[12px]" data-testid={`grn-signed-${g.number}`}><PenLine size={12} /> {g.signature.name}</span> : <span className="text-ink/40 text-[12px]">—</span> },
              { h: 'Proof', render: (g) => (
                <span className="inline-flex flex-wrap gap-1" onClick={(e) => e.stopPropagation()}>
                  <button className="btn-ghost btn-sm" onClick={() => openPdf(`/api/procurement/grns/${g.grn_id}/proof`)} data-testid={`grn-proof-${g.number}`}><Printer size={12} /> Sheet</button>
                  {!g.signature && po.can_receive && <button className="btn-ghost btn-sm text-amber" disabled={busy} onClick={() => { setSendProof(true); setSignGrn(g); }} data-testid={`grn-sign-later-${g.number}`}><PenLine size={12} /> Sign</button>}
                  {g.signature && po.can_receive && <button className="btn-ghost btn-sm" disabled={busy} onClick={() => sendProofNow(g)} data-testid={`grn-send-proof-${g.number}`}><Send size={12} /> {g.proof_sent?.status === 'sent' || g.proof_sent?.status === 'suppressed' ? 'Re-send' : 'Send to supplier'}</button>}
                  {g.proof_sent && <span className="text-[11px] text-ink/50 self-center" data-testid={`grn-proof-status-${g.number}`}>{g.proof_sent.status === 'sending' ? 'sending…' : `WA ${g.proof_sent.whatsapp || '—'} · mail ${g.proof_sent.email || '—'}`}</span>}
                </span>) },
              { h: 'Units', right: true, render: (g) => qty(g.lines.reduce((s, l) => s + l.received_qty, 0)) },
              { h: 'Value', right: true, render: (g) => money(g.total_value) },
            ]} />
          </Card>}
          <Card title={`Supplier invoices · ${po.invoices.length}`} pad={false} className="rise rise-2" testId="po-invoices">
            <Table testId="po-inv-table" rows={po.invoices} rowKey={(i) => i.inv_id} onRow={(i) => nav(`/invoices/${i.inv_id}`)} empty={<Empty title="No invoices recorded" />} cols={[
              { h: 'Invoice', render: (i) => <><span className="num font-bold">{i.supplier_invoice_no}</span> <span className="text-[11px] text-ink/40 num">{i.number}</span></> },
              { h: 'Date', render: (i) => fmtDate(i.invoice_date) },
              { h: '3-way match', render: (i) => <Badge status={i.status}>{i.status === 'matched' ? 'matched' : i.status === 'mismatch' ? `${i.match?.issues?.length} issue(s)` : i.status}</Badge> },
              { h: 'Total', right: true, render: (i) => money(i.total) },
            ]} />
          </Card>
          <PaymentsCard po={po} canRequest={!!po.can_request_payment} canApprove={!!po.can_approve_payment} canPay={!!po.can_mark_paid} canStatement={!!po.can_send_statement} canPdf={me?.can_po_docs !== false} onChange={reload} />
        </div>
        <div className="space-y-4">
          {!po.is_bill && <PoApprovalCard po={po} onChanged={reload} />}
          <DocsCard title="PO documents" docs={po.attachments} uploadPath={`/api/procurement/purchase-orders/${po.po_id}/documents`} canUpload={!!po.can_manage && !['cancelled'].includes(po.status)} onChange={reload} testId="po-docs" />
          <Card title="Supplier" className="rise rise-1" testId="po-supplier">
            <button type="button" className="font-bold text-[15px] text-brand hover:underline text-left" onClick={() => nav(`/suppliers/${po.supplier_id}`)} data-testid="po-supplier-link">{po.supplier?.name}</button>
            <div className="text-[12.5px] text-ink/60 mt-1 space-y-0.5">{po.supplier?.contact_person && <div>{po.supplier.contact_person}</div>}{po.supplier?.phone && <div>{po.supplier.phone}</div>}{po.supplier?.email ? <div data-testid="po-supplier-email">{po.supplier.email}</div> : <div className="text-amber" data-testid="po-supplier-no-email">No e-mail on file</div>}{po.supplier?.website && <div>{po.supplier.website}</div>}{po.supplier?.address && <div>{po.supplier.address}</div>}{po.supplier?.trn && <div data-testid="po-supplier-tax">{po.supplier.tax_label || 'TRN'} {po.supplier.trn}</div>}</div>
            {lastMail && <div className="mt-3 rounded-xl bg-moss-soft/60 p-2.5 text-[12px]" data-testid="po-emailed-chip"><b className="text-moss">✉ PO e-mailed</b> · {fmtDateTime(lastMail.at)} → {lastMail.to}{lastMail.status === 'suppressed' && <span className="text-ink/50"> (suppressed on preview)</span>}{(po.supplier_emails || []).length > 1 && <span className="text-ink/50"> · sent {(po.supplier_emails || []).length}×</span>}<div className="text-ink/50">by {lastMail.by?.name} · PDF v{lastMail.version}{lastMail.cc_names?.length ? ` · cc ${lastMail.cc_names.join(', ')}` : ''}{!po.supplier_ack?.status && ' · awaiting supplier confirmation'}</div><WaLine w={waForMail(po, lastMail)} testId="po-emailed-whatsapp" /></div>}
            {lastWa && <div className={`mt-3 rounded-xl p-2.5 text-[12px] ${waOk(lastWa) ? 'bg-moss-soft/60' : 'bg-rust-soft/60'}`} data-testid="po-whatsapp-chip"><b className={`inline-flex items-center gap-1 ${waOk(lastWa) ? 'text-moss' : 'text-rust'}`}><MessageCircle size={12} /> {lastWa.mode === 'auto' ? 'WhatsApp with the e-mail (click ACCEPT)' : 'PO sent on WhatsApp'}</b> · {fmtDateTime(lastWa.at)}{lastWa.phone ? ` → +${lastWa.phone}` : ''} · {lastWa.mode === 'share' ? 'PDF shared from the phone' : lastWa.mode === 'auto' ? <span data-testid="po-whatsapp-status">{waText(lastWa)}</span> : <>message with PDF link{lastWa.status && lastWa.status !== 'sent' ? <span data-testid="po-whatsapp-status"> · {waText(lastWa)}</span> : ''}</>}<div className="text-ink/50">by {lastWa.by?.name}{(po.supplier_whatsapps || []).length > 1 ? ` · sent ${(po.supplier_whatsapps || []).length}×` : ''}{!po.supplier_ack?.status && ' · awaiting confirmation by e-mail'}</div></div>}
            <SupplierAck ack={po.supplier_ack} po={po} />
            <AckReminders po={po} busy={busy} onRemind={remindSupplier} />
            <RecordReply po={po} onChanged={reload} />
            <SignedCopy po={po} onChanged={reload} />
            <PureSummary rows={po.import_details?.pure_summary} />
          </Card>
          <Card title="Details" className="rise rise-2" testId="po-details">
            <dl className="text-[13px] space-y-2.5">{[['Status', <Badge status={po.status} />], ['Currency', <span data-testid="po-detail-currency"><CurName cur={cur} />{cur !== 'AED' && po.fx_text ? <span className="block text-[11px] text-ink/50 font-normal"><DhText text={po.fx_text} /></span> : null}</span>], ['Cost center', po.branch], ['Deliver to', <span data-testid="po-detail-deliver-to" title={[po.deliver_to?.address, po.deliver_to?.trade_licence && `Trade licence ${po.deliver_to.trade_licence}`, po.deliver_to?.phone, po.deliver_to?.email].filter(Boolean).join('\n')}>{po.deliver_to?.branch || po.deliver_branch || po.branch}{po.deliver_to?.address ? <span className="block text-[11px] text-ink/50 font-normal max-w-[220px] ml-auto">{po.deliver_to.address}{po.deliver_to.trade_licence ? ` · TL ${po.deliver_to.trade_licence}` : ''}</span> : <span className="block text-[11px] text-amber font-normal">no address in Branch Management</span>}</span>], ['Expected delivery', fmtDate(po.expected_delivery)], ['Delivery', <DeliveryPill d={po.delivery} />], ['Payment condition', <span data-testid="po-detail-paycond">{po.payment_condition || po.payment_terms || '—'}</span>], ['Valid till', po.valid_till ? fmtDate(po.valid_till) : '—'], ['Credit period', `${po.credit_days ?? 0} days`], ['Quotation ref', po.ref_no ? `${po.ref_no}${po.ref_date ? ' · ' + fmtDate(po.ref_date) : ''}` : '—'], ['PDF version', po.version ?? 0], ['PDF layout', <span data-testid="po-detail-layout">{po.import_layout ? 'Import of jewellery (landscape)' : 'Standard'}</span>],
              ['Approvals', <span data-testid="po-approval-state" className={po.approval_state?.approved ? 'text-moss' : po.approval_state?.status === 'rejected' ? 'text-rust' : 'text-amber'}>{po.is_bill || !po.approval_state || po.approval_state.status === 'not_needed' ? '—' : po.approval_state.approved ? '✓ all approved' : po.approval_state.status === 'rejected' ? 'rejected' : po.approval_state.status === 'pending' ? `${(po.approval_state.steps || []).filter((x) => x.state === 'approved').length}/${(po.approval_state.steps || []).length} approved` : 'not sent'}</span>],
              ['Signatures', po.signatures ? <span className={po.signatures.complete ? 'text-moss' : 'text-amber'} title={po.signatures.signers.map((s) => `${s.label}: ${s.name || 'not mapped'}${s.has_signature ? ' ✓' : ' ✗'}`).join('\n')} data-testid="po-signatures-state">{po.signatures.signed}/{po.signatures.total}{po.signatures.complete ? ' ✓' : ' missing'}</span> : '—'],
              ['E-mailed to supplier', <span data-testid="po-emailed-state">{lastMail ? `${fmtDate(lastMail.at)}${(po.supplier_emails || []).length > 1 ? ` ×${(po.supplier_emails || []).length}` : ''}` : '—'}</span>],
              ['WhatsApp to supplier', (() => { const w = lastWa || waForMail(po, lastMail); const n = (po.supplier_whatsapps || []).length; return <span data-testid="po-whatsapp-state" className={!w ? '' : waOk(w) ? 'text-moss' : 'text-rust'}>{!w ? (lastMail ? 'not sent' : '—') : waOk(w) ? `✓ ${fmtDate(w.at)}${n > 1 ? ` ×${n}` : ''}` : waText(w).split(' — ')[0]}</span>; })()],
              ['Supplier confirmation', <span data-testid="po-ack-state" className={po.supplier_ack?.status === 'confirmed' ? 'text-moss' : po.supplier_ack?.status === 'query' ? 'text-amber' : ''}>{po.supplier_ack?.status === 'confirmed' ? <>✓ {fmtDate(po.supplier_ack.at)}{po.supplier_ack.delivery_date ? ` · delivery ${fmtDate(po.supplier_ack.delivery_date)}` : ''}</> : po.supplier_ack?.status === 'query' ? `query ${fmtDate(po.supplier_ack.at)}` : lastMail ? `awaiting${(po.supplier_ack_reminders || []).length ? ` · ${(po.supplier_ack_reminders || []).length} reminder(s)` : ''}` : '—'}</span>],
              ['Amount check', <span data-testid="po-audit-state" className={po.audit?.flags?.length ? 'text-amber' : po.audit?.checked ? 'text-moss' : 'text-ink/40'} title={(po.audit?.flags || []).map((f) => f.text).join('\n')}>{po.audit?.flags?.length ? `⚠ ${po.audit.flags.length} warning${po.audit.flags.length > 1 ? 's' : ''}` : po.audit?.quote ? '✓ matches quotation' : po.audit?.checked ? '✓ within estimate' : '—'}</span>],
              ['Company seal', <span data-testid="po-detail-seal">{po.company_seal ? 'Yes' : 'No'}</span>],
              ['PO date', <span data-testid="po-detail-po-date">{fmtDate(po.po_date || po.issued_at || po.created_at)}<PoDateNote po={po} /></span>],
              ['Requested by', po.requested_by?.name], ['Created', fmtDateTime(po.created_at)], ['Issued', fmtDateTime(po.issued_at)], ['Received', `${po.received_pct}%`]].map(([k, v]) => (
              <div key={k} className="flex justify-between gap-3"><dt className="text-ink/50">{k}</dt><dd className="font-semibold text-right">{v}</dd></div>))}</dl>
            <div className="mt-4 rounded-xl border border-ink/10 p-3" data-testid="po-seal-box">
              <SealChoice value={!!po.company_seal} disabled={busy || !po.can_set_seal} onChange={setSeal} testId="po-seal" hint={po.seal_locked ? 'Fixed — this PO has already gone to the supplier.' : !po.can_set_seal ? 'Only the buyer, the PO approvers or an admin can change it.' : undefined} />
            </div>
            {po.notes && <div className="mt-4 rounded-xl bg-paper p-3 text-[13px]"><div className="label">Notes</div>{po.notes}</div>}
          </Card>
          <Card title={`Reminders sent · ${(po.notifications || []).length}`} className="rise rise-2" testId="po-notifications">
            {!(po.notifications || []).length ? <div className="text-[13px] text-ink/50">{po.expected_delivery ? 'No delivery reminders yet — the store manager, requester and procurement are reminded before the expected date and nudged the day after if the goods are not in.' : 'Set an expected delivery date on the PO to get delivery reminders.'}</div> : (
              <ul className="space-y-2.5 text-[12.5px]">{po.notifications.map((n) => (
                <li key={n.log_id} data-testid={`po-notif-${n.kind}`}>
                  <div className="flex justify-between gap-2"><b>{NOTIF_LABEL[n.kind] || n.kind.replace(/_/g, ' ')}</b><span className="text-ink/45 whitespace-nowrap">{fmtDateTime(n.at)}</span></div>
                  <div className="flex flex-wrap gap-1 mt-1">{(n.recipients || []).map((r) => (
                    <span key={r.employee_id} className="pill bg-paper-2 text-ink/70" title={`WhatsApp: ${r.whatsapp || 'off'} · E-mail: ${r.email || 'off'}`}>
                      {r.name?.split(' ').slice(0, 2).join(' ')} <span className="opacity-60 num">{r.employee_id}</span>
                      <span className={`ml-1 ${/sent|suppressed/.test(r.whatsapp || '') ? 'text-moss' : 'text-ink/35'}`}>WA</span>
                      <span className={`ml-1 ${/sent|suppressed/.test(r.email || '') ? 'text-moss' : 'text-ink/35'}`}>✉</span>
                    </span>))}
                    {!(n.recipients || []).length && <span className="text-ink/45 italic">nobody to notify</span>}</div>
                </li>))}</ul>
            )}
          </Card>
          <Card title="Timeline" className="rise rise-3" testId="po-timeline">
            <ul className="space-y-2 text-[12.5px]">{[...(po.history || [])].reverse().map((h, i) => (
              <li key={i} className="flex gap-2"><span className="w-2 h-2 rounded-full bg-brand mt-1.5 shrink-0" /><div><b className="capitalize">{h.action.replace(/_/g, ' ')}</b> <span className="text-ink/50">— {h.by?.name} · {fmtDateTime(h.at)}</span>{h.note && <div className="text-ink/60"><DhText text={h.note} /></div>}</div></li>))}</ul>
          </Card>
        </div>
      </div>

      <Modal open={modal === 'close' || modal === 'cancel'} onClose={() => setModal(null)} width="max-w-md" title={modal === 'close' ? 'Close purchase order' : 'Cancel purchase order'} testId="po-action-modal">
        {modal === 'cancel' && <Notice tone="warn">The requisition goes back to “Approved” so a new PO can be raised.</Notice>}
        <Field label={modal === 'close' ? 'Note (optional)' : 'Reason'} className="mt-3"><Textarea value={note} onChange={(e) => setNote(e.target.value)} data-testid="po-action-note" autoFocus /></Field>
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setModal(null)}>Back</button>
          <button className={modal === 'close' ? 'btn-dark' : 'btn-danger'} disabled={busy || (modal === 'cancel' && !note.trim())} data-testid="po-action-confirm" onClick={() => act(`/api/procurement/purchase-orders/${id}/${modal}`, { note }, modal === 'close' ? 'Purchase order closed' : 'Purchase order cancelled')}>Confirm</button></div>
      </Modal>

      <IssueModal po={po} open={modal === 'issue'} onClose={() => setModal(null)} onIssue={issuePo} busy={busy} value={due.value} skip={due.skip}
        setValue={(v) => setDue({ ...due, value: v })} setSkip={(v) => setDue({ ...due, skip: v })} />
      <FixContactsModal po={po} open={modal === 'contacts'} onClose={() => setModal(null)} canEmail={po.can_email && sigOk} onDone={() => { setModal(null); reload(); }} />
      <SendToSupplierModal po={po} open={modal === 'send'} onClose={() => setModal(null)} onEmail={po.can_email ? emailSupplier : null} onChanged={reload} />

      <Modal open={modal === 'email'} onClose={() => setModal(null)} width="max-w-md" title={po.is_bill ? `Send ${po.number} to the supplier for acceptance` : `E-mail ${po.number} to the supplier`} testId="po-email-modal">
        {err && <div className="mb-3"><Notice tone="error" testId="po-email-error">{err}</Notice></div>}
        <Notice tone="warn">{po.supplier?.name} has no e-mail address on file. Type one below — the PDF goes there now; add it on the supplier card so next time it is one tap.</Notice>
        <Field label="Supplier e-mail" hint="Several addresses? Separate them with a comma — any of them can confirm" className="mt-3"><Input value={mailTo} onChange={(e) => setMailTo(e.target.value)} placeholder="orders@supplier.com, accounts@supplier.com" data-testid="po-email-to" autoFocus /></Field>
        <Field label="Message (optional)" className="mt-3"><Textarea value={mailNote} onChange={(e) => setMailNote(e.target.value)} placeholder="Anything the supplier should know — delivery slot, contact at the store…" data-testid="po-email-note" /></Field>
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setModal(null)}>Back</button>
          <button className="btn-dark" disabled={busy || !mailTo.split(/[,;\s]+/).filter(Boolean).length || !mailTo.split(/[,;\s]+/).filter(Boolean).every((a) => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(a))} data-testid="po-email-send" onClick={() => sendMail(mailTo.trim())}><Mail size={15} /> Send PDF</button></div>
      </Modal>

      <PoDateModal po={po} open={modal === 'podate'} onClose={() => setModal(null)} onSaved={reload} />
      <Modal open={modal === 'print'} onClose={() => setModal(null)} title={`PO print details · ${po.number}`} testId="po-print-modal">
        {err && <div className="mb-3"><Notice tone="error" testId="po-print-error">{err}</Notice></div>}
        <Notice tone="info">These appear on the PO PDF only. Brand and the exact item wording print in the table; Valid till, Credit period and the quotation REF # fill the right-hand blocks.{po.status !== 'draft' && ' Saving on an issued PO raises the version number.'}</Notice>
        <div className="mt-4 overflow-x-auto"><table className="w-full text-[13px]"><thead><tr><th className="th">Item (as printed)</th><th className="th w-40">Brand name</th><th className="th w-44">Model no.</th>{po.with_weights && <th className="th w-32">Gross wt. (g)</th>}{po.with_weights && <th className="th w-32">Net wt. (g)</th>}{po.asset_kind && <th className="th w-28 text-center">Company asset</th>}</tr></thead>
          <tbody>{po.lines.map((l) => (<tr key={l.line_id}><td className="td"><Input value={pd.lines[l.line_id]?.description ?? l.description} onChange={(e) => setPd({ ...pd, lines: { ...pd.lines, [l.line_id]: { ...pd.lines[l.line_id], description: e.target.value } } })} data-testid={`po-print-desc-${l.line_id}`} /></td>
            <td className="td"><Input value={pd.lines[l.line_id]?.brand ?? ''} placeholder="e.g. APPLE" onChange={(e) => setPd({ ...pd, lines: { ...pd.lines, [l.line_id]: { ...pd.lines[l.line_id], brand: e.target.value } } })} data-testid={`po-print-brand-${l.line_id}`} /></td>
            <td className="td"><Input value={pd.lines[l.line_id]?.model ?? ''} placeholder="e.g. MacBook Air M3" onChange={(e) => setPd({ ...pd, lines: { ...pd.lines, [l.line_id]: { ...pd.lines[l.line_id], model: e.target.value } } })} data-testid={`po-print-model-${l.line_id}`} /></td>
            {po.with_weights && <td className="td"><Input type="number" min="0" step="any" value={pd.lines[l.line_id]?.gross_weight ?? ''} onChange={(e) => setPd({ ...pd, lines: { ...pd.lines, [l.line_id]: { ...pd.lines[l.line_id], gross_weight: e.target.value } } })} data-testid={`po-print-gross-${l.line_id}`} /></td>}
            {po.with_weights && <td className="td"><Input type="number" min="0" step="any" value={pd.lines[l.line_id]?.net_weight ?? ''} onChange={(e) => setPd({ ...pd, lines: { ...pd.lines, [l.line_id]: { ...pd.lines[l.line_id], net_weight: e.target.value } } })} data-testid={`po-print-net-${l.line_id}`} /></td>}
            {po.asset_kind && <td className="td text-center"><input type="checkbox" className="h-4 w-4 accent-[#D83A5D]" checked={!!pd.lines[l.line_id]?.is_asset} disabled={!!(l.asset_tags || []).length} title={(l.asset_tags || []).length ? `Tagged ${l.asset_tags.join(', ')}` : 'Gets an asset tag when the goods are received'} onChange={(e) => setPd({ ...pd, lines: { ...pd.lines, [l.line_id]: { ...pd.lines[l.line_id], is_asset: e.target.checked } } })} data-testid={`po-print-asset-${l.line_id}`} /></td>}</tr>))}</tbody></table></div>
        <p className="mt-2 text-[12px] text-ink/55" data-testid="po-print-asset-note">{po.asset_kind ? `Tick the lines that are company assets (${po.asset_kind === 'it' ? 'IT equipment' : 'furniture'}). Each unit gets an asset tag in the register when the goods are received.` : 'Company assets are only for IT or furniture purchases — display items, packaging and services are not assets.'}</p>
        <div className="grid sm:grid-cols-4 gap-3 mt-4">
          <Field label="Cost center (store)"><select className="input" value={pd.branch || po.branch} onChange={(e) => setPd({ ...pd, branch: e.target.value })} data-testid="po-print-branch">{[...new Set([po.branch, ...branches])].filter(Boolean).map((b) => <option key={b} value={b}>{b}</option>)}</select></Field>
          <Field label="Deliver to (store)" hint="Address · trade licence from Branch Management"><select className="input" value={pd.deliver_branch ?? ''} onChange={(e) => setPd({ ...pd, deliver_branch: e.target.value })} data-testid="po-print-deliver">{[['', `Same as cost center (${pd.branch || po.branch})`], ...[...new Set([po.deliver_branch, ...branches])].filter((b) => b && b !== (pd.branch || po.branch)).map((b) => [b, b])].map(([v, l]) => <option key={v || 'same'} value={v}>{l}</option>)}</select></Field>
          <Field label="Valid till"><DateInput value={pd.valid_till} onChange={(e) => setPd({ ...pd, valid_till: e.target.value })} data-testid="po-print-valid" /></Field>
          <Field label="Credit period (days)"><Input type="number" min="0" max="365" value={pd.credit_days} onChange={(e) => setPd({ ...pd, credit_days: e.target.value })} data-testid="po-print-credit" /></Field>
          <Field label="REF # (quotation)"><Input value={pd.ref_no} onChange={(e) => setPd({ ...pd, ref_no: e.target.value })} data-testid="po-print-ref" /></Field>
          <Field label="REF date"><DateInput value={pd.ref_date} onChange={(e) => setPd({ ...pd, ref_date: e.target.value })} data-testid="po-print-ref-date" /></Field>
          <Field label="Payment condition (printed on the PO)" className="sm:col-span-3" hint="Pick one or type your own">
            <Input list="po-paycond-list" value={pd.payment_condition ?? ''} onChange={(e) => setPd({ ...pd, payment_condition: e.target.value })} placeholder="e.g. Advance payment prior to delivery" data-testid="po-print-paycond" />
            <datalist id="po-paycond-list">{payPicks.map((x) => <option key={x} value={x} />)}</datalist>
            <div className="flex flex-wrap gap-1.5 mt-2">{payPicks.map((x, i) => <button key={x} type="button" onClick={() => setPd({ ...pd, payment_condition: x })} data-testid={`po-print-paycond-${i}`} className={`pill !py-1 border transition-colors ${pd.payment_condition === x ? 'bg-ink text-white border-ink' : 'bg-white border-ink/10 text-ink/60 hover:border-ink/30'}`}>{x}</button>)}</div>
          </Field>
        </div>
        {po.import_layout && <ImportPrintFields po={po} pd={pd} setPd={setPd} />}
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setModal(null)}>Back</button>
          <button className="btn-primary" disabled={busy} data-testid="po-print-save" onClick={savePrint}><Save size={15} /> Save print details</button></div>
      </Modal>

      <Modal open={modal === 'grn'} onClose={() => setModal(null)} title={`${svc ? 'Service received / done' : 'Goods receipt'} · ${po.number}`} testId="grn-modal">
        {svc && <div className="mb-3"><Notice tone="info" testId="grn-service-note">A service — confirm it was received / done. Nothing goes into stock. Attach the policy copy or completion note if you have it.</Notice></div>}
        {err && <div className="mb-3"><Notice tone="error" testId="grn-error">{err}</Notice></div>}
        {!svc && <div className="flex flex-wrap items-center gap-3 mb-4 rounded-xl bg-paper-2/70 px-4 py-3">
          <input ref={grnScanRef} type="file" className="hidden" accept=".pdf,.jpg,.jpeg,.png,.webp,.heic" capture="environment" onChange={(e) => scanDeliveryNote(e.target.files)} data-testid="grn-scan-input" />
          <button className="btn-primary btn-sm" disabled={grnScan.busy} onClick={() => grnScanRef.current?.click()} data-testid="grn-scan-btn"><ScanLine size={14} /> {grnScan.busy ? 'Reading the delivery note…' : 'Scan delivery note'}</button>
          <div className="text-[12px] text-ink/60 flex-1 min-w-[200px]" data-testid="grn-scan-hint">
            {grnScan.busy ? 'Reading DN number, date and delivered quantities…' : grnScan.result ? (
              <span className={grnScan.result.matched_count ? 'text-moss font-semibold' : 'text-rust font-semibold'}>
                {grnScan.result.matched_count} of {po.lines.length} line(s) filled from {grnScan.result.file?.name}{grnScan.result.confidence != null ? ` (confidence ${Math.round(grnScan.result.confidence * 100)}%)` : ''}
                {grnScan.result.supplier_matches === false ? ` · ⚠ the note says “${grnScan.result.supplier_name}”, not ${po.supplier?.name}` : ''}
                {grnScan.result.po_reference_matches === false ? ` · ⚠ it references ${grnScan.result.po_reference}` : ''}
                {grnScan.result.unmatched?.length ? ` · ${grnScan.result.unmatched.length} line(s) on the note are not on this PO: ${grnScan.result.unmatched.map((u) => `${u.description} × ${u.qty}`).join('; ')}` : ''}
                {grnScan.result.closed_count ? ` · ${grnScan.result.closed_count} line(s) on the note were already received in full` : ''}
                {grnScan.result.duplicate_of ? <span className="text-rust" data-testid="grn-scan-duplicate"> · ⚠ delivery note {grnScan.result.delivery_note_no} was already received on {grnScan.result.duplicate_of.number}</span> : ''}
              </span>
            ) : 'Photograph or upload the supplier\u2019s delivery note — the quantities below fill themselves for you to check.'}
          </div>
        </div>}
        <div className="grid sm:grid-cols-3 gap-3">
          <Field label={svc ? 'Reference (policy / job / certificate no.)' : 'Delivery note no.'}><Input value={grn.delivery_note_no} onChange={(e) => setGrn({ ...grn, delivery_note_no: e.target.value })} data-testid="grn-dn" /></Field>
          <Field label="Received on"><DateInput value={grn.received_at} onChange={(e) => setGrn({ ...grn, received_at: e.target.value })} data-testid="grn-date" /></Field>
          <Field label="Notes"><Input value={grn.notes} onChange={(e) => setGrn({ ...grn, notes: e.target.value })} /></Field>
        </div>
        <div className="mt-4 overflow-x-auto"><table className="w-full text-[13px]"><thead><tr><th className="th">Line</th><th className="th text-right">Ordered</th><th className="th text-right">Already in</th><th className="th text-right">Receive now</th><th className="th text-right">Rejected</th><th className="th">Remarks</th></tr></thead>
          <tbody>{po.lines.map((l) => { const m = grnScan.result?.lines?.find((x) => x.line_id === l.line_id)?.match; return (<tr key={l.line_id}><td className="td font-semibold">{l.description}{m && !m.closed && <div className={`text-[10.5px] font-semibold ${m.short || m.over ? 'text-amber' : 'text-moss'}`} data-testid={`grn-scan-match-${l.line_id}`}>on note: {qty(m.qty)} {m.unit || ''}{m.short ? ' · short delivery' : m.over ? ' · more than remaining' : ''}</div>}{m && m.closed && m.description && <div className="text-[10.5px] text-ink/45" data-testid={`grn-scan-closed-${l.line_id}`}>on note: {qty(m.qty)} {m.unit || ''} · already received in full</div>}{grnScan.result && !m && remaining(l) > 0 && <div className="text-[10.5px] text-ink/45" data-testid={`grn-scan-nomatch-${l.line_id}`}>not found on the note</div>}</td><td className="td text-right num">{qty(l.qty)}</td><td className="td text-right num text-ink/50">{qty(l.received_qty)}</td>
            <td className="td text-right"><Input type="number" min="0" max={remaining(l)} step="any" className="w-24 ml-auto text-right" value={grn.lines[l.line_id]?.received_qty ?? 0} onChange={(e) => setGrn({ ...grn, lines: { ...grn.lines, [l.line_id]: { ...grn.lines[l.line_id], received_qty: e.target.value } } })} data-testid={`grn-qty-${l.line_id}`} /></td>
            <td className="td text-right"><Input type="number" min="0" step="any" className="w-20 ml-auto text-right" value={grn.lines[l.line_id]?.rejected_qty ?? 0} onChange={(e) => setGrn({ ...grn, lines: { ...grn.lines, [l.line_id]: { ...grn.lines[l.line_id], rejected_qty: e.target.value } } })} /></td>
            <td className="td"><Input value={grn.lines[l.line_id]?.remarks ?? ''} onChange={(e) => setGrn({ ...grn, lines: { ...grn.lines, [l.line_id]: { ...grn.lines[l.line_id], remarks: e.target.value } } })} /></td></tr>); })}</tbody></table></div>
        <div className="rounded-xl border border-line/70 bg-paper/60 p-3 mt-3 text-[12.5px]" data-testid="grn-sign-block">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div><b className="inline-flex items-center gap-1.5"><PenLine size={14} /> Receiver's signature</b> <span className="text-ink/55">— optional. Signing stamps the delivery note “RECEIVED” with your signature and keeps it on the receipt.</span></div>
            <div className="flex items-center gap-2">
              {grnSig && <SigPreview sig={grnSig} />}
              <button type="button" className={grnSig ? 'btn-ghost btn-sm' : 'btn-dark btn-sm'} disabled={busy} onClick={() => setSigPad(true)} data-testid="grn-sign-btn"><PenLine size={13} /> {grnSig ? 'Sign again' : 'Sign now'}</button>
              {grnSig && <button type="button" className="btn-ghost btn-sm" onClick={() => setGrnSig(null)} data-testid="grn-sign-clear">Remove</button>}
            </div>
          </div>
          {grnSig && <label className="flex items-center gap-2 mt-2 font-semibold"><input type="checkbox" checked={sendProof} onChange={(e) => setSendProof(e.target.checked)} data-testid="grn-send-proof" /> Send the signed note to {po.supplier?.name} as proof of delivery (WhatsApp + e-mail)</label>}
        </div>
        <SignaturePad open={sigPad} onClose={() => setSigPad(false)} onSave={(strokes, width, height) => { setGrnSig({ strokes, width, height }); setSigPad(false); }} title="Sign for the goods received" subtitle={`${po.number} · ${po.supplier?.name}. Your signature is stamped on the delivery note.`} />
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setModal(null)}>Back</button>
          <button className="btn-success" disabled={busy} data-testid="grn-save" onClick={() => postGrn(false)}><PackageCheck size={15} /> {svc ? 'Confirm service received' : grnSig ? 'Post signed GRN' : 'Post GRN'}</button>
          {dupAsk && <button className="btn-ghost text-rust" disabled={busy} data-testid="grn-dup-confirm" onClick={() => postGrn(true)}>Yes, this is a second receipt against the same note — post anyway</button>}</div>
      </Modal>
      <SignaturePad open={!!signGrn} onClose={() => setSignGrn(null)} onSave={signLater} saving={busy} title={`Sign goods receipt ${signGrn?.number || ''}`} subtitle={`${po.number} · ${po.supplier?.name}. The stamped, signed note is kept on the receipt${sendProof ? ' and sent to the supplier' : ''}.`} />

      <Modal open={modal === 'invoice'} onClose={() => setModal(null)} title={`Record supplier invoice · ${po.number}`} testId="invoice-modal">
        {err && <div className="mb-3"><Notice tone="error" testId="invoice-error">{err}</Notice></div>}
        <Notice tone="info">The invoice is matched three ways on save: quantities against goods received (GRN), prices against the PO (±{po.vat_pct != null ? '' : ''}tolerance in Settings), and VAT against the PO rate.</Notice>
        <div className="grid sm:grid-cols-3 gap-3 mt-4">
          <Field label="Supplier invoice no."><Input value={inv.supplier_invoice_no} onChange={(e) => setInv({ ...inv, supplier_invoice_no: e.target.value })} data-testid="inv-number" autoFocus /></Field>
          <Field label="Invoice date"><DateInput value={inv.invoice_date} onChange={(e) => setInv({ ...inv, invoice_date: e.target.value })} data-testid="inv-date" /></Field>
          <Field label="Due date"><DateInput value={inv.due_date} onChange={(e) => setInv({ ...inv, due_date: e.target.value })} data-testid="inv-due" /></Field>
        </div>
        <div className="mt-4 overflow-x-auto"><table className="w-full text-[13px]"><thead><tr><th className="th">Line</th><th className="th text-right">Received</th><th className="th text-right">Un-invoiced</th><th className="th text-right">Invoice qty</th><th className="th text-right">Unit price</th><th className="th text-right">Total</th></tr></thead>
          <tbody>{po.lines.map((l) => (<tr key={l.line_id}><td className="td font-semibold">{l.description}<div className="text-[11px] text-ink/45">PO price {money(l.unit_price)}</div></td><td className="td text-right num">{qty(l.received_qty)}</td><td className="td text-right num text-ink/50">{qty(invoiceable(l))}</td>
            <td className="td text-right"><Input type="number" min="0" step="any" className="w-24 ml-auto text-right" value={inv.lines[l.line_id]?.qty ?? 0} onChange={(e) => setInv({ ...inv, lines: { ...inv.lines, [l.line_id]: { ...inv.lines[l.line_id], qty: e.target.value } } })} data-testid={`inv-qty-${l.line_id}`} /></td>
            <td className="td text-right"><Input type="number" min="0" step="any" className="w-28 ml-auto text-right" value={inv.lines[l.line_id]?.unit_price ?? 0} onChange={(e) => setInv({ ...inv, lines: { ...inv.lines, [l.line_id]: { ...inv.lines[l.line_id], unit_price: e.target.value } } })} data-testid={`inv-price-${l.line_id}`} /></td>
            <td className="td text-right num">{money(Number(inv.lines[l.line_id]?.qty || 0) * Number(inv.lines[l.line_id]?.unit_price || 0))}</td></tr>))}</tbody></table></div>
        <div className="grid sm:grid-cols-3 gap-3 mt-3 items-end">
          <Field label={`VAT amount (blank = ${po.vat_pct}% auto)`}><Input type="number" step="any" value={inv.vat_amount} onChange={(e) => setInv({ ...inv, vat_amount: e.target.value })} placeholder={moneyText(invSubtotal * po.vat_pct / 100, cur)} data-testid="inv-vat" /></Field>
          <Field label="Notes"><Input value={inv.notes} onChange={(e) => setInv({ ...inv, notes: e.target.value })} /></Field>
          <div className="text-right text-[13px]"><div className="text-ink/50">Subtotal</div><div className="num font-extrabold text-lg">{money(invSubtotal)}</div></div>
        </div>
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setModal(null)}>Back</button>
          <button className="btn-dark" disabled={busy || !inv.supplier_invoice_no.trim()} data-testid="inv-save" onClick={async () => { const r = await act(`/api/procurement/purchase-orders/${id}/invoices`, { supplier_invoice_no: inv.supplier_invoice_no, invoice_date: inv.invoice_date || null, due_date: inv.due_date || null, vat_amount: inv.vat_amount === '' ? null : Number(inv.vat_amount), notes: inv.notes, lines: po.lines.filter((l) => Number(inv.lines[l.line_id]?.qty || 0) > 0).map((l) => ({ line_id: l.line_id, qty: Number(inv.lines[l.line_id].qty), unit_price: Number(inv.lines[l.line_id].unit_price || 0) })) }, 'Invoice recorded and matched'); if (r?.inv_id) nav(`/invoices/${r.inv_id}`); }}><Receipt size={15} /> Save & match</button></div>
      </Modal>
    </>
  );
}
