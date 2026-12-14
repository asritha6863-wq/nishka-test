/** pt.645 — Subscriptions: apps / services paid regularly. Listed once under the company they are paid to; the bill is raised
 *  for approval by itself on the bill day, or with one tap after a reminder.
 *  pt.646 — monthly / every 3 months / yearly, the seller's invoice forwarded by e-mail, and the spend month by month. */
import React, { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Plus, Pencil, Repeat, MousePointerClick, Pause, Play, CircleSlash, ChevronDown, AlertTriangle, RotateCcw, Mail, Paperclip } from 'lucide-react';
import { get, post } from '../api';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Empty, Badge, Notice, Stat, useToast } from '../ui';
import { money, moneyText, fmtDate } from '../format';
import { SubscriptionModal, blankSub, subToForm } from '../components/SubscriptionModal.jsx';
import { SubscriptionSpend } from '../components/SubscriptionSpend.jsx';

const dayOf = (iso) => fmtDate(iso);

function State({ s, busy, onRaise, onEdit, onAct, nav }) {
  const month = s.month_label.split(' ')[0];
  const what = s.frequency === 'monthly' ? `${month} bill` : `Bill for ${s.period_label}`;
  const raiseBtn = (label, primary) => s.can_raise && <button className={`${primary ? 'btn-primary' : 'btn-ghost'} btn-sm`} disabled={busy} onClick={() => onRaise(s)} data-testid={`sub-raise-${s.sub_id}`}>{label}</button>;
  const billLink = s.bill && <button type="button" className="num font-bold text-brand" onClick={() => nav(`/requisitions/${s.bill.pr_id}`)} data-testid={`sub-bill-${s.sub_id}`}>{s.bill.number}</button>;
  if (s.state === 'ended') return <span className="text-ink/50">Ended {dayOf(s.ended_at)}</span>;
  if (s.state === 'seller_missing') return <div className="flex flex-wrap items-center gap-2"><span className="text-amber font-bold">No bill is raised until the seller is added</span>{s.can_edit && <button className="btn-primary btn-sm" onClick={() => onEdit(s)} data-testid={`sub-add-seller-${s.sub_id}`}>Add the seller</button>}</div>;
  if (s.state === 'paused') return <div className="flex flex-wrap items-center gap-2"><span className="text-ink/60 font-bold">Paused — no bill is raised</span>{s.can_edit && <button className="btn-ghost btn-sm" onClick={() => onAct(s, 'resume')} data-testid={`sub-resume-${s.sub_id}`}><Play size={13} /> Resume</button>}</div>;
  if (s.state === 'raised') return <div><div className="flex flex-wrap items-center gap-2"><span>{what}</span>{billLink}<Badge status={s.bill.status} /></div><div className="text-[11.5px] text-ink/50 mt-0.5">Next bill {dayOf(s.next_date)}</div></div>;
  if (s.state === 'retry') return <div className="flex flex-wrap items-center gap-2"><span>{what}</span>{billLink}<Badge status={s.bill.status} />{raiseBtn(<><RotateCcw size={13} /> Raise again</>, true)}</div>;
  if (s.state === 'starts_later') return <span className="text-ink/60">Starts {s.first_month_label} · first bill {dayOf(s.next_date)}</span>;
  if (s.state === 'due') return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="font-bold text-rust">{what} due since {dayOf(s.due_date)}</span>
      {s.mode === 'auto' ? <><span className="text-[11.5px] text-ink/50">raises by itself at the next hourly check</span>{raiseBtn('Raise now', false)}</> : raiseBtn(`Raise ${month} bill`, true)}
    </div>);
  return <div className="flex flex-wrap items-center gap-2"><span className="text-ink/70">Next bill {dayOf(s.next_date)}</span>{raiseBtn('Raise now', false)}</div>;
}

function Row({ s, busy, onRaise, onEdit, onAct, nav }) {
  const [open, setOpen] = useState(false);
  const ModeIcon = s.mode === 'auto' ? Repeat : MousePointerClick;
  return (
    <li className={`px-4 py-3.5 ${s.state === 'ended' || s.state === 'paused' ? 'opacity-70' : ''}`} data-testid={`sub-row-${s.sub_id}`}>
      <div className="flex flex-wrap items-start gap-x-5 gap-y-2 text-[13px]">
        <div className="min-w-[230px] flex-1">
          <div className="font-extrabold text-[14px]" data-testid={`sub-name-${s.sub_id}`}>{s.name} <span className="num text-[11px] text-ink/40 font-semibold">{s.number}</span></div>
          {s.supplier_name ? <div className="text-ink/70" data-testid={`sub-seller-${s.sub_id}`}>paid to <b>{s.supplier_name}</b></div>
            : <div className="text-amber font-bold inline-flex items-center gap-1" data-testid={`sub-no-seller-${s.sub_id}`}><AlertTriangle size={13} /> Seller not added yet</div>}
          <div className="text-[11.5px] text-ink/50 mt-0.5">{[s.category_name, s.branch, s.for_department && `for ${s.for_department}`, s.owner?.name, s.paid_by && `paid by ${s.paid_by}`].filter(Boolean).join(' · ')}</div>
        </div>
        <div className="min-w-[130px]">
          <div className="font-extrabold" data-testid={`sub-amount-${s.sub_id}`}>{money(s.amount_incl_vat, s.currency)}</div>
          <div className="text-[11.5px] text-ink/50" data-testid={`sub-per-${s.sub_id}`}>{s.per} · bill day {s.bill_day}</div>
        </div>
        <div className="min-w-[130px]"><span className={`pill ${s.mode === 'auto' ? 'bg-brand-soft text-brand' : 'bg-paper-2 text-ink/70'}`} data-testid={`sub-mode-pill-${s.sub_id}`}><ModeIcon size={11} /> {s.mode_label}</span>
          {s.frequency !== 'monthly' && <div className="mt-1"><span className="pill bg-amber-soft text-amber" data-testid={`sub-frequency-pill-${s.sub_id}`}>{s.frequency_label}</span></div>}</div>
        <div className="min-w-[250px] flex-1"><div data-testid={`sub-state-${s.sub_id}`}><State s={s} busy={busy} onRaise={onRaise} onEdit={onEdit} onAct={onAct} nav={nav} /></div>
          {!!s.invoices_waiting && <div className="text-[11.5px] font-bold text-brand mt-1 inline-flex items-center gap-1" data-testid={`sub-waiting-${s.sub_id}`}><Paperclip size={12} /> {s.invoices_waiting} forwarded invoice{s.invoices_waiting === 1 ? '' : 's'} kept — attached when the bill is raised</div>}</div>
        <div className="flex items-center gap-0.5 text-ink/45">
          {!!s.bills.length && <button type="button" className="p-1.5 rounded-lg hover:bg-ink/5" title="Bills so far" onClick={() => setOpen(!open)} data-testid={`sub-bills-toggle-${s.sub_id}`}><ChevronDown size={15} className={`transition-transform ${open ? 'rotate-180' : ''}`} /></button>}
          {s.can_edit && s.state !== 'ended' && <button type="button" className="p-1.5 rounded-lg hover:bg-ink/5" title="Edit" onClick={() => onEdit(s)} data-testid={`sub-edit-${s.sub_id}`}><Pencil size={14} /></button>}
          {s.can_edit && s.is_active && s.state !== 'ended' && <button type="button" className="p-1.5 rounded-lg hover:bg-ink/5" title="Pause — no bill is raised while paused" onClick={() => onAct(s, 'pause')} data-testid={`sub-pause-${s.sub_id}`}><Pause size={14} /></button>}
          {s.can_edit && s.state !== 'ended' && <button type="button" className="p-1.5 rounded-lg hover:bg-ink/5" title="End this subscription" onClick={() => onAct(s, 'end', `End ${s.name}? No more bills are raised for it. Bills already raised stay as they are.`)} data-testid={`sub-end-${s.sub_id}`}><CircleSlash size={14} /></button>}
          {s.can_edit && s.state === 'ended' && <button type="button" className="btn-ghost btn-sm" onClick={() => onAct(s, 'reopen')} data-testid={`sub-reopen-${s.sub_id}`}>Re-open</button>}
        </div>
      </div>
      {open && (
        <ul className="mt-3 ml-1 border-l-2 border-ink/10 pl-4 space-y-1 text-[12.5px]" data-testid={`sub-bills-${s.sub_id}`}>{s.bills.map((b) => (
          <li key={b.pr_id} className="flex flex-wrap items-center gap-2">
            <span className="w-28 text-ink/60">{b.month_label}</span>
            <button type="button" className="num font-bold text-brand" onClick={() => nav(`/requisitions/${b.pr_id}`)} data-testid={`sub-bill-row-${b.number}`}>{b.number}</button>
            <Badge status={b.status} /><span className="text-ink/60">{money(b.amount, b.currency)}</span>
          </li>))}</ul>)}
    </li>
  );
}

export default function Subscriptions() {
  const nav = useNavigate();
  const toast = useToast();
  const { me } = useAuth();
  const [sp, setSp] = useSearchParams();
  const [d, setD] = useState(null);
  const [err, setErr] = useState('');
  const [showEnded, setShowEnded] = useState(false);
  const [lk, setLk] = useState(null);
  const [suppliers, setSuppliers] = useState([]);
  const [edit, setEdit] = useState(null);
  const [busy, setBusy] = useState(null);
  const [raisedN, setRaisedN] = useState(0);
  const load = () => get(`/api/procurement/subscriptions?include_ended=${showEnded}`).then(setD).catch((e) => setErr(e.detail || 'Could not load'));
  useEffect(() => { load(); }, [showEnded]);
  useEffect(() => {
    get('/api/procurement/suppliers').then((r) => setSuppliers(r.suppliers || [])).catch(() => {});
    get('/api/procurement/lookups').then((l) => {
      setLk(l);
      if (sp.get('new')) {   // opened from a 'not a supplier' card on the Suppliers page
        setEdit(blankSub(l, me, { name: sp.get('name') || '', amount_incl_vat: sp.get('amount') || '', currency: sp.get('currency') || 'AED', notes: sp.get('notes') || '' }));
        setSp({}, { replace: true });
      }
    }).catch(() => {});
  }, []);
  const act = async (s, action, ask) => {
    if (ask && !window.confirm(ask)) return;
    try { await post(`/api/procurement/subscriptions/${s.sub_id}/state`, { action }); toast(`${s.name} ${{ pause: 'paused', resume: 'resumed', end: 'ended', reopen: 're-opened' }[action]}`, 'success'); await load(); } catch (e) { toast(e.detail || 'Could not save', 'error'); }
  };
  const raise = async (s) => {
    setBusy(s.sub_id);
    try { const r = await post(`/api/procurement/subscriptions/${s.sub_id}/raise`); toast(`${r.number} raised — the bill for ${s.name} is with the approvers`, 'success'); setRaisedN((n) => n + 1); } catch (e) { toast(e.detail || 'Could not raise the bill', 'error'); }
    await load(); setBusy(null);
  };
  if (err) return <Notice tone="error" testId="subs-error">{err}</Notice>;
  if (!d) return <Spinner />;
  const t = d.totals;
  return (
    <>
      <PageHeader eyebrow="Paid regularly" title="Subscriptions"
        sub="Apps and services you pay for every month, every 3 months or every year. A subscription is not a supplier: it is listed here once, under the company it is paid to, and its bill is raised for approval — by itself on the bill day, or with one tap after a reminder."
        actions={<button className="btn-primary" disabled={!lk} onClick={() => setEdit(blankSub(lk, me))} data-testid="new-subscription-btn"><Plus size={16} /> New subscription</button>} />
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-4">
        <Stat label="Running" value={t.running} sub={d.can_manage_all ? 'across the company' : 'in your name'} testId="subs-stat-running" />
        <Stat label="Every month" value={money(t.monthly_aed)} sub={`${moneyText(t.yearly_aed)} a year · incl. VAT`} tone="brand" testId="subs-stat-monthly" />
        <Stat label={`${d.month_label.split(' ')[0]} bills to raise`} value={t.due} sub={t.due ? 'due now — see below' : 'nothing waiting'} tone={t.due ? 'rust' : 'moss'} testId="subs-stat-due" />
      </div>
      {!!t.seller_missing && <div className="mb-4"><Notice tone="warn" testId="subs-seller-missing">{t.seller_missing} subscription{t.seller_missing === 1 ? ' has' : 's have'} no seller yet. Add the company it is paid to — a bill is never raised without the real seller.</Notice></div>}
      {!!d.invoice_mailbox && !!d.subscriptions.length && (
        <div className="mb-4 rounded-xl border border-brand/20 bg-brand-soft/40 px-4 py-3 text-[12.5px] text-ink/75 flex items-start gap-2.5" data-testid="subs-invoice-hint">
          <Mail size={15} className="text-brand mt-0.5 shrink-0" />
          <span>Got the seller's invoice by e-mail? Forward it to <b className="num" data-testid="subs-invoice-mailbox">{d.invoice_mailbox}</b> with the subscription's number in the subject (e.g. {d.subscriptions[0].number}) — it attaches itself to the bill. The person responsible, Procurement and Finance can do this.</span>
        </div>)}
      <Card title={`Subscriptions · ${d.subscriptions.length}`} pad={false} className="rise" testId="subs-card"
        right={<label className="flex items-center gap-2 text-[12.5px] font-semibold text-ink/60"><input type="checkbox" checked={showEnded} onChange={(e) => setShowEnded(e.target.checked)} data-testid="subs-show-ended" /> Show ended</label>}>
        {!d.subscriptions.length ? <div className="p-6"><Empty title="No subscriptions yet" hint="Add each app or service once — Canva, ChatGPT, Zoom, a domain — with the company it is paid to and what it costs." /></div>
          : <ul className="divide-y divide-ink/[0.06]">{d.subscriptions.map((s) => <Row key={s.sub_id} s={s} busy={busy === s.sub_id} onRaise={raise} onEdit={(x) => setEdit(subToForm(x))} onAct={act} nav={nav} />)}</ul>}
      </Card>
      {!!d.repeating.length && (
        <Card title={`Bills ticked “Repeats monthly” · ${d.repeating.length}`} pad={false} className="rise rise-1 mt-4" testId="subs-repeating">
          <div className="px-4 pt-3 text-[12px] text-ink/55">These bills repeat every month but are not on the list above. Add one and its bill is raised from here — the old reminder on the 1st stops for it.</div>
          <ul className="divide-y divide-ink/[0.06] mt-2">{d.repeating.map((r) => (
            <li key={r.template_id} className="flex flex-wrap items-center gap-3 px-4 py-2.5 text-[13px]" data-testid={`subs-repeat-row-${r.template_id}`}>
              <div className="min-w-[220px] flex-1"><b>{r.supplier_name}</b> <span className="text-ink/55">{r.description}</span><div className="text-[11.5px] text-ink/50">{[r.category_name, r.branch, r.for_department && `for ${r.for_department}`, r.requested_by?.name, `last ${r.number}`].filter(Boolean).join(' · ')}</div></div>
              <div className="font-bold">{money(r.amount_incl_vat, r.currency)}</div>
              <button className="btn-ghost btn-sm" disabled={!lk} data-testid={`subs-repeat-add-${r.template_id}`}
                onClick={() => setEdit(blankSub(lk, me, { name: r.description || '', supplier_id: r.supplier_id || null, supplier_name: r.supplier_name || '', amount_incl_vat: r.amount_incl_vat, currency: r.currency || 'AED', category_id: r.category_id, branch: r.branch, for_department: r.for_department || '', owner_id: d.can_manage_all ? (r.requested_by?.employee_id || me?.employee_id) : me?.employee_id }))}><Plus size={13} /> Add to Subscriptions</button>
            </li>))}</ul>
        </Card>)}
      <SubscriptionSpend refreshKey={raisedN} />
      <SubscriptionModal form={edit} lookups={lk} suppliers={suppliers} month={d.month} canManageAll={d.can_manage_all} me={me} onClose={() => setEdit(null)} onSaved={load} />
    </>
  );
}
