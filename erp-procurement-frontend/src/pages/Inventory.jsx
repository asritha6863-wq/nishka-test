import React, { useEffect, useState } from 'react';
import { Plus, ArrowLeftRight, Pencil } from 'lucide-react';
import { get, post, put } from '../api';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Table, Tabs, Modal, Field, Input, Select, useToast, useAsync, Empty, Notice } from '../ui';
import { money, fmtDateTime, qty } from '../format';

const blankItem = { name: '', code: '', category: 'General', unit: 'pcs', default_price: 0, reorder_level: 0, is_active: true };
const MV = { IN: 'bg-moss-soft text-moss', OUT: 'bg-rust-soft text-rust', ADJUST: 'bg-amber-soft text-amber', TRANSFER_IN: 'bg-sky-soft text-sky', TRANSFER_OUT: 'bg-sky-soft text-sky' };

export default function Inventory() {
  const toast = useToast();
  const { caps, me } = useAuth();
  const [tab, setTab] = useState('stock');
  const [branch, setBranch] = useState('');
  const [lk, setLk] = useState({ branches: [] });
  const stock = useAsync(() => get(`/api/procurement/inventory/stock${branch ? `?branch=${encodeURIComponent(branch)}` : ''}`), [branch]);
  const moves = useAsync(() => get(`/api/procurement/inventory/movements?limit=300${branch ? `&branch=${encodeURIComponent(branch)}` : ''}`), [branch]);
  const items = useAsync(() => get('/api/procurement/items?include_inactive=true'), []);
  const [item, setItem] = useState(null);
  const [mv, setMv] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  useEffect(() => { get('/api/procurement/lookups').then(setLk); }, []);
  const canPost = caps.procurement || caps.manager || caps.admin;

  const saveItem = async () => { setBusy(true); setErr(''); try { const b = { ...item, default_price: Number(item.default_price || 0), reorder_level: Number(item.reorder_level || 0) }; if (item.item_id) await put(`/api/procurement/items/${item.item_id}`, b); else await post('/api/procurement/items', b); toast('Item saved', 'success'); setItem(null); items.reload(); stock.reload(); } catch (e) { setErr(e.detail); } finally { setBusy(false); } };
  const saveMv = async () => { setBusy(true); setErr(''); try { await post('/api/procurement/inventory/movements', { ...mv, qty: Number(mv.qty), unit_cost: Number(mv.unit_cost || 0), to_branch: mv.type === 'TRANSFER' ? mv.to_branch : null }); toast('Movement posted', 'success'); setMv(null); stock.reload(); moves.reload(); } catch (e) { setErr(e.detail); } finally { setBusy(false); } };
  const branches = caps.all_branches ? lk.branches : Array.from(new Set([me?.branch_id, ...(me?.assigned_branches || [])].filter(Boolean)));

  return (
    <>
      <PageHeader eyebrow="Stock" title="Inventory" sub="Stock on hand per store from goods receipts and manual movements. Items master defines what can be requisitioned."
        actions={canPost && <>
          <button className="btn-ghost" onClick={() => { setErr(''); setMv({ type: 'IN', item_id: '', branch: branches[0] || '', to_branch: '', qty: 1, unit_cost: '', reason: '' }); }} data-testid="new-movement-btn"><ArrowLeftRight size={16} /> Post movement</button>
          {caps.procurement && <button className="btn-primary" onClick={() => { setErr(''); setItem({ ...blankItem }); }} data-testid="new-item-btn"><Plus size={16} /> Add item</button>}
        </>} />
      <div className="flex flex-wrap items-center gap-3">
        <Tabs tabs={[{ value: 'stock', label: 'Stock on hand', count: stock.data?.stock?.length }, { value: 'movements', label: 'Movements', count: moves.data?.movements?.length }, { value: 'items', label: 'Items master', count: items.data?.items?.length }]} value={tab} onChange={setTab} testId="inv-tabs" />
        {tab !== 'items' && <Select className="!w-56 mb-4 ml-auto" value={branch} onChange={(e) => setBranch(e.target.value)} data-testid="inventory-branch"><option value="">All stores</option>{branches.map((b) => <option key={b} value={b}>{b}</option>)}</Select>}
      </div>
      {tab === 'stock' && <Card pad={false} className="rise" testId="stock-card">{stock.loading ? <Spinner /> : (
        <Table testId="stock-table" rows={stock.data?.stock || []} rowKey={(r) => `${r.item_id}-${r.branch}`} empty={<Empty title="No stock yet" hint="Stock appears when goods are received against a PO or a movement is posted." />} cols={[
          { h: 'Item', render: (r) => <><div className="font-semibold">{r.item_name}</div><div className="text-[11px] text-ink/45 num">{r.item_code} {r.category && `· ${r.category}`}</div></> },
          { h: 'Store', key: 'branch' },
          { h: 'On hand', right: true, render: (r) => <span className={`font-extrabold ${r.qty < 0 ? 'text-rust' : r.below_reorder ? 'text-amber' : ''}`}>{qty(r.qty)} <span className="text-[11px] font-normal text-ink/50">{r.unit}</span>{r.below_reorder && <div className="text-[10px] uppercase tracking-wide text-amber">below reorder {qty(r.reorder_level)}</div>}</span> },
          { h: 'Value', right: true, render: (r) => money(r.value) },
          { h: 'Last movement', render: (r) => fmtDateTime(r.last_movement) },
        ]} />)}</Card>}
      {tab === 'movements' && <Card pad={false} className="rise" testId="movements-card">{moves.loading ? <Spinner /> : (
        <Table testId="movements-table" rows={moves.data?.movements || []} rowKey={(m) => m.mv_id} empty={<Empty title="No movements yet" />} cols={[
          { h: 'When', render: (m) => fmtDateTime(m.at) },
          { h: 'Type', render: (m) => <span className={`pill ${MV[m.type] || 'bg-ink/5'}`}>{m.type.replace('_', ' ')}</span> },
          { h: 'Item', render: (m) => <span className="font-semibold">{m.item_name}</span> },
          { h: 'Store', render: (m) => <>{m.branch}{m.to_branch && <span className="text-ink/45"> → {m.to_branch}</span>}{m.from_branch && <span className="text-ink/45"> ← {m.from_branch}</span>}</> },
          { h: 'Qty', right: true, render: (m) => <b className={['OUT', 'TRANSFER_OUT'].includes(m.type) || m.qty < 0 ? 'text-rust' : 'text-moss'}>{['OUT', 'TRANSFER_OUT'].includes(m.type) ? '−' : m.qty < 0 ? '' : '+'}{qty(m.qty)}</b> },
          { h: 'Unit cost', right: true, render: (m) => money(m.unit_cost) },
          { h: 'Reference', render: (m) => <>{m.ref_number ? <span className="num">{m.ref_number}</span> : <span className="text-ink/40">manual</span>}<div className="text-[11.5px] text-ink/50">{m.reason}</div></> },
          { h: 'By', render: (m) => m.by?.name },
        ]} />)}</Card>}
      {tab === 'items' && <Card pad={false} className="rise" testId="items-card">{items.loading ? <Spinner /> : (
        <Table testId="items-table" rows={items.data?.items || []} rowKey={(i) => i.item_id} onRow={caps.procurement ? (i) => { setErr(''); setItem({ ...i }); } : undefined} empty={<Empty title="No catalogue items" hint="Items make requisitions consistent and let stock roll up per item." />} cols={[
          { h: 'Code', render: (i) => <span className="num">{i.code}</span> },
          { h: 'Item', render: (i) => <span className="font-semibold">{i.name}{i.is_active === false && <span className="pill bg-ink/5 text-ink/50 ml-2">inactive</span>}</span> },
          { h: 'Category', key: 'category' }, { h: 'Unit', key: 'unit' },
          { h: 'Default price', right: true, render: (i) => money(i.default_price) },
          { h: 'Reorder level', right: true, render: (i) => qty(i.reorder_level) },
          { h: '', render: () => caps.procurement && <Pencil size={14} className="text-ink/35" /> },
        ]} />)}</Card>}

      <Modal open={!!item} onClose={() => setItem(null)} title={item?.item_id ? `Edit ${item.name}` : 'New catalogue item'} width="max-w-lg" testId="item-modal">
        {item && <>
          {err && <div className="mb-3"><Notice tone="error" testId="item-error">{err}</Notice></div>}
          <div className="grid sm:grid-cols-2 gap-3">
            <Field label="Name" className="sm:col-span-2"><Input value={item.name} onChange={(e) => setItem({ ...item, name: e.target.value })} data-testid="item-name" autoFocus /></Field>
            <Field label="Code" hint="Blank = auto"><Input value={item.code} onChange={(e) => setItem({ ...item, code: e.target.value })} data-testid="item-code" /></Field>
            <Field label="Category"><Input value={item.category} onChange={(e) => setItem({ ...item, category: e.target.value })} data-testid="item-category" /></Field>
            <Field label="Unit"><Input value={item.unit} onChange={(e) => setItem({ ...item, unit: e.target.value })} data-testid="item-unit" /></Field>
            <Field label="Default price (AED)"><Input type="number" step="any" value={item.default_price} onChange={(e) => setItem({ ...item, default_price: e.target.value })} data-testid="item-price" /></Field>
            <Field label="Reorder level"><Input type="number" step="any" value={item.reorder_level} onChange={(e) => setItem({ ...item, reorder_level: e.target.value })} data-testid="item-reorder" /></Field>
            <label className="flex items-center gap-2 text-[13px] font-semibold self-end"><input type="checkbox" checked={item.is_active !== false} onChange={(e) => setItem({ ...item, is_active: e.target.checked })} /> Active</label>
          </div>
          <div className="flex justify-end gap-2 mt-5"><button className="btn-ghost" onClick={() => setItem(null)}>Cancel</button><button className="btn-primary" disabled={busy || !item.name.trim()} onClick={saveItem} data-testid="item-save">Save item</button></div>
        </>}
      </Modal>
      <Modal open={!!mv} onClose={() => setMv(null)} title="Post stock movement" width="max-w-lg" testId="movement-modal">
        {mv && <>
          {err && <div className="mb-3"><Notice tone="error" testId="movement-error">{err}</Notice></div>}
          <div className="grid sm:grid-cols-2 gap-3">
            <Field label="Type"><Select value={mv.type} onChange={(e) => setMv({ ...mv, type: e.target.value })} data-testid="mv-type"><option value="IN">IN — receive without PO</option><option value="OUT">OUT — consume / issue</option><option value="ADJUST">ADJUST — count correction</option><option value="TRANSFER">TRANSFER — between stores</option></Select></Field>
            <Field label="Item"><Select value={mv.item_id} onChange={(e) => setMv({ ...mv, item_id: e.target.value })} data-testid="mv-item"><option value="">Select…</option>{(items.data?.items || []).filter((i) => i.is_active !== false).map((i) => <option key={i.item_id} value={i.item_id}>{i.code} · {i.name}</option>)}</Select></Field>
            <Field label={mv.type === 'TRANSFER' ? 'From store' : 'Store'}><Select value={mv.branch} onChange={(e) => setMv({ ...mv, branch: e.target.value })} data-testid="mv-branch"><option value="">Select…</option>{branches.map((b) => <option key={b} value={b}>{b}</option>)}</Select></Field>
            {mv.type === 'TRANSFER' && <Field label="To store"><Select value={mv.to_branch} onChange={(e) => setMv({ ...mv, to_branch: e.target.value })} data-testid="mv-to-branch"><option value="">Select…</option>{lk.branches.filter((b) => b !== mv.branch).map((b) => <option key={b} value={b}>{b}</option>)}</Select></Field>}
            <Field label="Quantity" hint={mv.type === 'ADJUST' ? 'Start the reason with “-” to post a negative correction' : undefined}><Input type="number" step="any" min="0.001" value={mv.qty} onChange={(e) => setMv({ ...mv, qty: e.target.value })} data-testid="mv-qty" /></Field>
            <Field label="Unit cost (AED)"><Input type="number" step="any" value={mv.unit_cost} onChange={(e) => setMv({ ...mv, unit_cost: e.target.value })} placeholder="item default" data-testid="mv-cost" /></Field>
            <Field label="Reason" className="sm:col-span-2"><Input value={mv.reason} onChange={(e) => setMv({ ...mv, reason: e.target.value })} data-testid="mv-reason" placeholder="e.g. Opening stock count / Issued to Barsha counter" /></Field>
          </div>
          <div className="flex justify-end gap-2 mt-5"><button className="btn-ghost" onClick={() => setMv(null)}>Cancel</button><button className="btn-primary" disabled={busy || !mv.item_id || !mv.branch || !(Number(mv.qty) > 0)} onClick={saveMv} data-testid="mv-save">Post movement</button></div>
        </>}
      </Modal>
    </>
  );
}
