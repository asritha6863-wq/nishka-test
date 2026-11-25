import React, { useEffect, useState } from 'react';
import { Contact, Save, ChevronDown, Search } from 'lucide-react';
import { get, post, put } from '../api';
import { Card, Input, useToast } from '../ui';
import { fmtDate } from '../format';

/* pt.599 — active suppliers without an e-mail, mobile or WhatsApp (a PO cannot be issued to them): fill them right in the row. */
const FILTERS = [['all', 'All'], ['e-mail', 'No e-mail'], ['mobile', 'No mobile'], ['WhatsApp', 'No WhatsApp'], ['open', 'With open POs']];
const seed = (s) => ({ email: s.email || '', phone: s.phone || '', whatsapp: s.whatsapp || '' });

function ContactRow({ s, canEdit, onSaved }) {
  const toast = useToast();
  const [v, setV] = useState(seed(s));
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const set = (k) => (e) => { setV({ ...v, [k]: e.target.value }); setErr(''); };
  const changed = ['email', 'phone', 'whatsapp'].some((k) => v[k].trim() !== (s[k] || ''));
  const miss = (k) => s.missing.includes(k) ? '!border-amber bg-amber-soft/40' : '';
  const save = async () => {
    setBusy(true);
    try {
      const r = await put(`/api/procurement/supplier-contacts/${s.supplier_id}`, v);
      toast(r.supplier.missing.length ? `${s.name} saved — still missing ${r.supplier.missing.join(', ')}` : `${s.name} is complete${r.open_pos_updated ? ` · ${r.open_pos_updated} open PO${r.open_pos_updated === 1 ? '' : 's'} updated` : ''}`, 'success');
      onSaved(s.supplier_id, r.supplier);
    } catch (e) { setErr(e.detail || 'Save failed'); } finally { setBusy(false); }
  };
  return (
    <tr className="border-t border-ink/[0.06] align-top" data-testid={`sup-contacts-row-${s.supplier_id}`}>
      <td className="td min-w-[200px]">
        <div className="font-bold">{s.name}</div>
        <div className="text-[11px] text-ink/45 num">{s.code}{s.contact_person ? ` · ${s.contact_person}` : ''}</div>
        <div className="text-[11px] mt-0.5">
          {s.open_pos ? <span className="pill bg-rust/10 text-rust mr-1" data-testid={`sup-contacts-open-${s.supplier_id}`}>{s.open_pos} open PO{s.open_pos === 1 ? '' : 's'}</span> : null}
          <span className="text-ink/45">{s.po_count ? `${s.po_count} POs · last ${fmtDate(s.last_po_at)}` : 'no POs yet'}</span>
        </div>
      </td>
      <td className="td w-64"><Input className={miss('e-mail')} disabled={!canEdit} value={v.email} onChange={set('email')} placeholder="sales@supplier.com" data-testid={`sup-contacts-email-${s.supplier_id}`} /></td>
      <td className="td w-44"><Input className={miss('mobile')} disabled={!canEdit} value={v.phone} onChange={set('phone')} placeholder="+971 50 123 4567" data-testid={`sup-contacts-phone-${s.supplier_id}`} /></td>
      <td className="td w-48">
        <Input className={miss('WhatsApp')} disabled={!canEdit} value={v.whatsapp} onChange={set('whatsapp')} placeholder="+971 50 123 4567" data-testid={`sup-contacts-whatsapp-${s.supplier_id}`} />
        {canEdit && v.phone && !v.whatsapp && <button type="button" className="text-[11.5px] font-semibold text-rose-700 hover:underline mt-1" onClick={() => setV({ ...v, whatsapp: v.phone })} data-testid={`sup-contacts-same-${s.supplier_id}`}>Same as mobile</button>}
      </td>
      <td className="td w-28">
        {canEdit && <button className="btn-primary btn-sm" disabled={busy || !changed} onClick={save} data-testid={`sup-contacts-save-${s.supplier_id}`}><Save size={13} /> Save</button>}
        {err && <div className="text-[11px] text-rust font-semibold mt-1" data-testid={`sup-contacts-error-${s.supplier_id}`}>{err}</div>}
      </td>
    </tr>
  );
}

export function SupplierContactCheck({ onSaved }) {
  const toast = useToast();
  const [d, setD] = useState(null);
  const [bulk, setBulk] = useState(false);
  const [open, setOpen] = useState(false);
  const [f, setF] = useState('all');
  const [q, setQ] = useState('');
  const load = () => get('/api/procurement/supplier-contacts/missing').then(setD).catch(() => setD(null));
  useEffect(() => { load(); }, []);
  if (!d || !d.missing) return null;
  const rows = d.suppliers.filter((s) => (f === 'all' || (f === 'open' ? s.open_pos > 0 : s.missing.includes(f)))
    && (!q || `${s.name} ${s.code || ''}`.toLowerCase().includes(q.toLowerCase())));
  const count = (k) => (k === 'all' ? d.missing : k === 'open' ? d.with_open_pos : d.by_missing[k] || 0);
  const saved = (id, sup) => {
    setD((o) => {
      const list = sup.missing.length ? o.suppliers.map((x) => (x.supplier_id === id ? { ...x, ...sup } : x)) : o.suppliers.filter((x) => x.supplier_id !== id);
      const by = Object.fromEntries(['e-mail', 'mobile', 'WhatsApp'].map((k) => [k, list.filter((x) => x.missing.includes(k)).length]));
      return { ...o, suppliers: list, missing: list.length, by_missing: by, with_open_pos: list.filter((x) => x.open_pos).length };
    });
    onSaved && onSaved();
  };
  const copyable = d.suppliers.filter((s) => s.missing.includes('WhatsApp') && !s.missing.includes('mobile')).length;
  const copyAll = async () => {
    if (!window.confirm(`Use the mobile number as the WhatsApp number for ${copyable} supplier${copyable === 1 ? '' : 's'}?`)) return;
    setBulk(true);
    try {
      const r = await post('/api/procurement/supplier-contacts/whatsapp-from-mobile', {});
      toast(`WhatsApp filled from the mobile for ${r.updated} supplier${r.updated === 1 ? '' : 's'}`, 'success');
      await load();
      onSaved && onSaved();
    } catch (e) { toast(e.detail || 'Could not copy', 'error'); } finally { setBulk(false); }
  };
  return (
    <Card pad={false} className="rise mb-4 border-rust/30" testId="sup-contacts-check">
      <div className="flex flex-wrap items-center gap-3 px-4 py-3">
        <button type="button" className="flex items-center gap-2 font-extrabold text-[14px]" onClick={() => setOpen(!open)} data-testid="sup-contacts-toggle">
          <Contact size={16} className="text-rust" /> Suppliers missing contacts <span className="pill bg-rust/10 text-rust" data-testid="sup-contacts-count">{d.missing}</span>
          <ChevronDown size={15} className={`transition-transform ${open ? 'rotate-180' : ''}`} />
        </button>
        <span className="text-[12px] text-ink/55 flex-1 min-w-[240px]" data-testid="sup-contacts-summary">
          {d.missing} of {d.active} active suppliers are missing an e-mail, mobile or WhatsApp (no e-mail {d.by_missing['e-mail'] || 0} · no mobile {d.by_missing.mobile || 0} · no WhatsApp {d.by_missing.WhatsApp || 0}) — a PO cannot be issued to them{d.with_open_pos ? `; ${d.with_open_pos} have open POs` : ''}. Fill them before the next PO.
        </span>
        {open && d.can_edit && copyable > 0 && <button className="btn-ghost btn-sm" disabled={bulk} onClick={copyAll} data-testid="sup-contacts-copy-all">Use mobile as WhatsApp ({copyable})</button>}
        {!open && <button className="btn-primary btn-sm" onClick={() => setOpen(true)} data-testid="sup-contacts-open">Fill them</button>}
      </div>
      {open && (
        <>
          <div className="flex flex-wrap items-center gap-2 px-4 pb-3">
            {FILTERS.map(([k, label]) => (
              <button key={k} type="button" onClick={() => setF(k)} data-testid={`sup-contacts-filter-${k.toLowerCase()}`}
                className={`pill !px-3 !py-1 text-[12px] font-bold border ${f === k ? 'bg-ink text-white border-ink' : 'bg-white text-ink/70 border-ink/15 hover:border-ink/40'}`}>{label} · {count(k)}</button>
            ))}
            <div className="relative ml-auto w-60"><Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-ink/35" /><Input className="!pl-8 !py-1.5" placeholder="Search…" value={q} onChange={(e) => setQ(e.target.value)} data-testid="sup-contacts-search" /></div>
          </div>
          {!d.can_edit && <div className="px-4 pb-2 text-[12px] text-ink/55">Only procurement (or the people named under 'Can add / edit suppliers') can fill these.</div>}
          <div className="max-h-[460px] overflow-auto">
            <table className="w-full text-[13px]"><thead className="sticky top-0 bg-paper z-[1]"><tr><th className="th">Supplier</th><th className="th">E-mail</th><th className="th">Mobile</th><th className="th">WhatsApp</th><th className="th"></th></tr></thead>
              <tbody>{rows.map((s) => <ContactRow key={s.supplier_id} s={s} canEdit={d.can_edit} onSaved={saved} />)}</tbody>
            </table>
            {!rows.length && <div className="px-4 py-6 text-center text-[12.5px] text-ink/50" data-testid="sup-contacts-empty">Nothing in this filter.</div>}
          </div>
        </>
      )}
    </Card>
  );
}
