import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { Plus, Trash2, Save, Send, PauseCircle, Boxes, Paperclip, X, FileText, Image as ImageIcon, ShoppingCart, PackageOpen, Receipt, Sparkles, ScanLine, Repeat, Wallet, UserPlus } from 'lucide-react';
import { NewJoinerModal } from '../NewJoinerModal';
import { get, post, put, upload } from '../api';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Field, Input, Select, Textarea, useToast, Notice } from '../ui';
import { money, TYPES } from '../format';
import { Dh, Cur, fmt2 } from '../components/Money.jsx';
import CurrencyCard, { rateInput, perAedOf, toAed, currencyPatch } from '../components/CurrencyCard.jsx';
import { BillSupplierNotice, registerFromScan } from '../components/BillScanSupplier.jsx';
import { bankFromScan } from '../components/BankCheck.jsx';
import { SupplierModal, toForm } from '../components/SupplierModal';
import { PriceMode, Weights, lineTotal, linePayload, OrnamentPick, SealChoice, guessOrnament, ornamentMissing } from '../components/LineExtras.jsx';
import DuplicateWarning from '../components/DuplicateWarning.jsx';
import { DateInput } from '../components/DateInput';
import { SupplyPicker } from '../components/SupplyKind.jsx';

/* pt.333 — "For whom": pick an active colleague (IT's setup & hand-over ticket is opened in their name) */
function PersonPicker({ value, onChange, testId = 'pr-for' }) {
  const [q, setQ] = useState('');
  const [people, setPeople] = useState([]);
  useEffect(() => {
    if (q.trim().length < 2) { setPeople([]); return; }
    const t = setTimeout(() => get(`/api/procurement/joiner-kit/people?q=${encodeURIComponent(q.trim())}`).then((r) => setPeople((r.people || []).slice(0, 8))).catch(() => setPeople([])), 250);
    return () => clearTimeout(t);
  }, [q]);
  if (value) return (
    <div className="flex items-center gap-2 rounded-lg border border-ink/15 bg-white px-3 py-2 text-[13px]" data-testid={`${testId}-chosen`}>
      <span className="flex-1"><b>{value.name}</b> <span className="text-ink/50">{value.employee_id}{value.designation ? ` · ${value.designation}` : ''}{value.branch_id ? ` · ${value.branch_id}` : ''}</span></span>
      <button type="button" className="text-ink/50 hover:text-ink" onClick={() => onChange(null)} aria-label="Clear" data-testid={`${testId}-clear`}><X size={14} /></button>
    </div>
  );
  return (
    <div className="relative">
      <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Type a name or employee ID" data-testid={`${testId}-search`} />
      {people.length > 0 && (
        <div className="absolute z-20 mt-1 w-full rounded-lg border border-ink/15 bg-white shadow-lg max-h-56 overflow-auto" data-testid={`${testId}-results`}>
          {people.map((p) => (
            <button key={p.employee_id} type="button" className="block w-full text-left px-3 py-2 text-[13px] hover:bg-brand-soft/40" onClick={() => { onChange(p); setQ(''); setPeople([]); }} data-testid={`${testId}-opt-${p.employee_id}`}>
              <b>{p.name}</b> <span className="text-ink/50">{p.employee_id}{p.designation ? ` · ${p.designation}` : ''}{p.branch_id ? ` · ${p.branch_id}` : ''}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

const blankLine = () => ({ line_id: Math.random().toString(36).slice(2, 10), item_id: '', description: '', brand: '', model: '', qty: 1, unit: 'pcs', est_unit_price: 0, price_is_total: false, gross_weight: '', net_weight: '' });
const gramsText = (v) => `${Number(v || 0).toLocaleString('en-AE', { maximumFractionDigits: 3 })} g`;
const TYPE_ICON = { purchase: ShoppingCart, issue: PackageOpen, bill: Receipt };
const MAX_FILES = 6;

/* pt.283 — request type · category · catalogue chips · for-department · bill · attachments */
export default function RequisitionForm() {
  const { id } = useParams();
  const nav = useNavigate();
  const toast = useToast();
  const { me, caps } = useAuth();
  const [sp] = useSearchParams();
  const stockReview = sp.get('stock_category') ? { category: sp.get('stock_category'), turn: Number(sp.get('turn')) || null, goal: Number(sp.get('goal')) || null, avg_stock: Number(sp.get('avg_stock')) || null, proposal: Number(sp.get('proposal')) || null, unit: sp.get('unit') || '', from: sp.get('from') || '', to: sp.get('to') || '', status: sp.get('status') || '' } : null;
  const [lk, setLk] = useState({ branches: [], categories: [], departments: [], department_heads: {}, ho_branch: 'HO' });
  const [catalogue, setCatalogue] = useState({});
  const [suppliers, setSuppliers] = useState([]);
  const [scanSup, setScanSup] = useState(null);   // pt.555 — supplier registered / to register from a scanned bill
  const [supEdit, setSupEdit] = useState(null);
  const [holds, setHolds] = useState([]);
  const [scan, setScan] = useState({ busy: false, result: null }); // pt.284 — bill photo scan
  const scanRef = useRef(null);
  const [recurringDue, setRecurringDue] = useState([]); // pt.285 — my monthly bills not raised yet this month
  const [budgets, setBudgets] = useState(null); // pt.285 — {rows} when the user may see budgets
  const [repeatOf, setRepeatOf] = useState(null);
  // pt.552 — every stock request goes to Diamond Ornaments (each line says gold / studded / silver / platinum / other); `reorder=<category>` = PO-owner shortcut
  const stockCategoryId = () => 'diamond_stock';
  const reorder = sp.get('reorder') || '';
  const [usual, setUsual] = useState([]);
  const [joinerOpen, setJoinerOpen] = useState(sp.get('joiner') === '1'); // pt.329 — New Joiner Kit
  const [joiner, setJoiner] = useState(null);
  const [forEmployee, setForEmployee] = useState(null); // pt.333
  const applyJoiner = ({ joiner: j, lines, category_id, title, steps, branch }) => {
    setJoiner({ ...j, steps, title });
    setForm((f) => ({ ...f, request_type: 'purchase', category_id: category_id || f.category_id, for_department: '', branch: (branch || f.branch || '').toUpperCase(), priority: f.priority === 'normal' ? 'high' : f.priority,
      justification: f.justification || `${title}. Kit per the ${j.designation} access profile${steps?.length ? ` — IT to set up: ${steps.join(', ')}` : ''}.`,
      lines: lines.map((l) => ({ ...blankLine(), item_id: l.item_id, description: l.description, brand: l.brand || '', model: l.model || '', qty: l.qty, unit: l.unit || 'pcs', est_unit_price: l.est_unit_price || 0 })) }));
  };
  const [form, setForm] = useState({
    request_type: sp.get('type') || 'purchase', supply_kind: '', category_id: reorder || (stockReview ? stockCategoryId(stockReview.category) : ''), for_department: '',
    branch: (sp.get('branch') || (reorder ? 'HO' : '') || me?.branch_id || '').toUpperCase(), department: me?.department || '', needed_by: '', priority: sp.get('priority') || 'normal',
    justification: sp.get('justification') || '', lines: [sp.get('line') ? { ...blankLine(), description: sp.get('line') } : blankLine()],
    bill: { supplier_id: '', supplier_name: '', bill_no: '', bill_date: '', amount_incl_vat: '', vat_amount: '', description: '' },
    recurring: false,
    currency: 'AED', fx_rate: '', fx_keep: null, fx_keep_typed: '', vat_applies: true, payment_condition: '', // pt.544
    company_seal: true, // pt.552
  });
  const [files, setFiles] = useState([]); // {file_id, name, size, uploading?}
  const [suggested, setSuggested] = useState(null);
  const [loading, setLoading] = useState(!!id);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const fileRef = useRef(null);

  const applyTemplate = (t) => {
    setForm((f) => ({ ...f, request_type: 'bill', category_id: t.category_id || f.category_id, for_department: t.for_department || '', branch: (t.branch || f.branch || '').toUpperCase(), priority: t.priority || 'normal',
      justification: t.justification || f.justification, recurring: true, ...currencyPatch(t.currency || 'AED', lk),
      bill: { supplier_id: t.supplier_id || '', supplier_name: t.supplier_name || '', bill_no: '', bill_date: '', amount_incl_vat: t.amount_incl_vat ?? '', vat_amount: t.vat_amount ?? '', description: t.description || '' } }));
    setRepeatOf(t);
    toast(`Pre-filled from ${t.number} (${t.supplier_name}) — add this month's bill number, date and attach the bill.`, 'success');
  };
  useEffect(() => {
    Promise.all([get('/api/procurement/lookups'), get('/api/procurement/catalogue'), get('/api/procurement/suppliers').catch(() => ({ suppliers: [] }))])
      .then(([l, c, s]) => {
        setLk(l); setCatalogue(c.by_category || {}); setSuppliers(s.suppliers || []);
        // pt.322 — reorder shortcut: every catalogue line of the category ready, just type the quantities
        if (reorder && !id) {
          const items = (c.by_category || {})[reorder] || [];
          const cat = (l.categories || []).find((x) => x.category_id === reorder);
          setForm((f) => ({ ...f, category_id: reorder, request_type: 'purchase', branch: f.branch || (l.ho_branch || 'HO'),
            justification: f.justification || `Stock reorder — ${cat?.name || reorder}`,
            lines: items.length ? items.map((it) => ({ ...blankLine(), item_id: it.item_id, description: it.name, unit: it.unit || 'pcs', est_unit_price: it.default_price || 0 })) : f.lines }));
          get(`/api/procurement/categories/${reorder}/usual-suppliers`).then((r) => setUsual(r.suppliers || [])).catch(() => setUsual([]));
        }
      });
    if (!id) {
      get('/api/procurement/recurring-bills').then((r) => {
        setRecurringDue(r.due || []);
        const rep = sp.get('repeat');
        if (rep) { const t = (r.templates || []).find((x) => x.template_id === rep); if (t) applyTemplate(t); }
      }).catch(() => {});
      get('/api/procurement/budgets').then(setBudgets).catch(() => setBudgets(null));
    }
    if (id) get(`/api/procurement/requisitions/${id}`).then((pr) => {
      const cur = pr.currency || 'AED';
      setForm({ request_type: pr.request_type || 'purchase', supply_kind: pr.supply_kind || '', category_id: pr.category_id || '', for_department: pr.for_department || '', branch: pr.branch, department: pr.department || '', needed_by: pr.needed_by || '', priority: pr.priority, justification: pr.justification || '', recurring: pr.recurring === 'monthly',
        currency: cur, fx_rate: cur === 'AED' ? '' : rateInput(cur, pr.fx_per_aed), fx_keep: cur === 'AED' ? null : pr.fx_per_aed, fx_keep_typed: cur === 'AED' ? '' : rateInput(cur, pr.fx_per_aed),
        vat_applies: pr.vat_applies ?? cur === 'AED', payment_condition: pr.payment_condition || '', company_seal: pr.company_seal !== false,
        lines: (pr.request_type === 'bill' && pr.lines.length === 1 && pr.lines[0].unit === 'bill') ? [blankLine()] : pr.lines.map((l) => ({ ...l, item_id: l.item_id || '', est_unit_price: l.price_is_total ? l.est_total : l.est_unit_price, gross_weight: l.gross_weight ?? '', net_weight: l.net_weight ?? '', ornament_type: l.ornament_type || '', ornament_other: l.ornament_other || '', ornament_manual: !!l.ornament_type, price_mode_manual: true })),
        bill: { supplier_id: '', supplier_name: '', bill_no: '', bill_date: '', amount_incl_vat: '', vat_amount: '', description: '', ...(pr.bill || {}), vat_amount: pr.bill?.vat_amount ?? '' } });
      setFiles(pr.attachments || []);
      setForEmployee(pr.for_employee || null);
      setLoading(false);
    }).catch((e) => { setErr(e.detail); setLoading(false); });
  }, [id]);
  useEffect(() => {
    if (!form.branch) { setHolds([]); return; }
    get(`/api/procurement/reorder-holds?branch=${encodeURIComponent(form.branch)}`).then((r) => setHolds(r.holds || [])).catch(() => setHolds([]));
  }, [form.branch]);

  // auto-suggest the category from what the requester types (debounced) — only while no category was picked by hand
  const typed = useMemo(() => [...form.lines.map((l) => l.description), form.justification, form.bill.description].filter(Boolean).join(' '), [form.lines, form.justification, form.bill.description]);
  useEffect(() => {
    if (!typed.trim()) { setSuggested(null); return; }
    const t = setTimeout(() => get(`/api/procurement/categories/suggest?q=${encodeURIComponent(typed)}`).then((r) => setSuggested(r.category_id || null)).catch(() => {}), 350);
    return () => clearTimeout(t);
  }, [typed]);
  const effectiveCategory = form.category_id || suggested || '';
  const category = lk.categories.find((c) => c.category_id === effectiveCategory);
  const hitHolds = holds.filter((h) => (stockReview?.category || '').toUpperCase() === h.category || form.lines.some((l) => String(l.description || '').toUpperCase().includes(h.category)));

  const setLine = (i, patch) => setForm((f) => ({ ...f, lines: f.lines.map((l, j) => (j === i ? { ...l, ...patch } : l)) }));
  const addChip = (it) => setForm((f) => {
    const blankIdx = f.lines.findIndex((l) => !String(l.description || '').trim());
    const line = { ...blankLine(), item_id: it.item_id, description: it.name, unit: it.unit || 'pcs', est_unit_price: it.default_price || 0, ornament_type: guessOrnament(it.name, lk.ornament_types) };
    const lines = blankIdx >= 0 ? f.lines.map((l, j) => (j === blankIdx ? { ...l, ...line, line_id: l.line_id } : l)) : [...f.lines, line];
    return { ...f, lines };
  });
  const pickType = (t) => setForm((f) => ({ ...f, request_type: t, lines: t === 'purchase' ? f.lines : f.lines.map((l) => ({ ...l, price_is_total: false })) }));
  const pickCategory = (cid) => setForm((f) => ({ ...f, category_id: f.category_id === cid ? '' : cid, request_type: f.request_type || 'purchase' }));

  const onFiles = async (list) => {
    const arr = Array.from(list || []).slice(0, MAX_FILES - files.length);
    for (const file of arr) {
      const tmp = { file_id: `tmp-${Math.random()}`, name: file.name, size: file.size, uploading: true };
      setFiles((fs) => [...fs, tmp]);
      try {
        const saved = await upload(id ? `/api/procurement/requisitions/${id}/attachments` : '/api/procurement/attachments', file);
        setFiles((fs) => fs.map((x) => (x.file_id === tmp.file_id ? saved : x)));
      } catch (e) {
        setFiles((fs) => fs.filter((x) => x.file_id !== tmp.file_id));
        toast(e.detail || `Could not upload ${file.name}`, 'error');
      }
    }
    if (fileRef.current) fileRef.current.value = '';
  };

  const isBill = form.request_type === 'bill';
  const billAmt = Number(form.bill.amount_incl_vat || 0);
  // pt.544 — purchases may be in USD / INR; approval limits + budgets always use the AED value
  const isPurchase = form.request_type === 'purchase';
  // pt.580 — every amount (approval limits, budgets) includes VAT
  const linesTotal = form.lines.reduce((s, l) => s + lineTotal(l), 0);
  const formVatPct = isPurchase && form.vat_applies ? Number(lk.vat_pct ?? 5) : 0;
  const formVat = Math.round(linesTotal * formVatPct) / 100;
  const total = isBill ? billAmt : Math.round((linesTotal + formVat) * 100) / 100;
  const cur = isPurchase || isBill ? (form.currency || 'AED') : 'AED';   // pt.555 — bills in AED or USD too
  const perAed = perAedOf({ ...form, currency: cur });
  const totalAed = cur === 'AED' ? total : toAed(total, cur, perAed);
  const withWeights = isPurchase && (lk.weight_categories || []).includes(effectiveCategory);
  const withOrnaments = isPurchase && (lk.ornament_categories || []).includes(effectiveCategory);   // pt.552
  useEffect(() => {   // pt.552 — gold / diamond lines start as 'Total value (no ×)'; a line keeps what was picked by hand
    setForm((f) => (f.lines.some((l) => !l.price_mode_manual && !!l.price_is_total !== withOrnaments) ? { ...f, lines: f.lines.map((l) => (l.price_mode_manual ? l : { ...l, price_is_total: withOrnaments })) } : f));   // leaving gold / diamond → back to per piece
  }, [withOrnaments, form.lines.length]);
  const weightSum = (k) => form.lines.reduce((s, l) => s + Number(l[k] || 0), 0);
  const branches = caps.all_branches ? lk.branches : Array.from(new Set([me?.branch_id, ...(me?.assigned_branches || [])].filter(Boolean)));
  const deptHead = form.for_department ? (lk.department_heads || {})[form.for_department] : null;
  const hasHeadStep = (category?.owner_ids || []).length > 0 || (deptHead && deptHead.employee_id !== me?.employee_id);
  const headStepLabel = deptHead && !(category?.owner_ids || []).length ? 'Dept Head' : deptHead ? 'Category & Dept Heads' : 'Category Head';
  const mdLimit = Number(me?.settings?.md_threshold || 0);
  const hasTechStep = (category?.validator_ids || []).some((v) => v !== me?.employee_id && !(category?.owner_ids || []).includes(v));
  const chain = (me?.chains?.[form.request_type] || me?.chain || []).filter((c) => (c.key !== 'pending_category_head' || hasHeadStep) && (c.key !== 'pending_tech_validation' || hasTechStep) && (c.key !== 'pending_md' || (mdLimit > 0 && totalAed > mdLimit))).map((c) => (c.key === 'pending_category_head' ? { ...c, label: headStepLabel } : c));
  const chainEnd = { purchase: 'Procurement raises the PO → goods received → invoice → bill cleared', issue: `${lk.ho_branch || 'HO'} store issues the items`, bill: 'lands in Invoices for payment' }[form.request_type];
  // pt.285 — budget headroom for the chosen category (only for people allowed to see budgets)
  const budgetRow = budgets?.rows?.find((r) => r.category_id === effectiveCategory);
  const budgetInfo = budgetRow && (budgetRow.amount || budgetRow.branches?.[form.branch]) && form.request_type !== 'issue' ? (() => {
    const out = [];
    if (budgetRow.amount) out.push({ label: 'company', budget: budgetRow.amount, spent: budgetRow.spent });
    if (budgetRow.branches?.[form.branch]) out.push({ label: form.branch, budget: budgetRow.branches[form.branch], spent: budgetRow.spent_branches?.[form.branch] || 0 });
    return out.map((l) => ({ ...l, after: l.spent + totalAed, over: l.spent + totalAed > l.budget + 0.005 }));
  })() : null;

  // pt.284 — apply a bill scan: fill the bill block (and match a registered supplier), keep the file as an attachment
  const linkSupplier = (s) => { setSuppliers((list) => (list.some((x) => x.supplier_id === s.supplier_id) ? list : [...list, s].sort((a, b) => a.name.localeCompare(b.name)))); setForm((f) => ({ ...f, bill: { ...f.bill, supplier_id: s.supplier_id, supplier_name: s.name } })); };
  const registerScanned = async (r) => {   // pt.555 — an unknown biller is registered from the bill (or a pre-filled form opens)
    if (!caps.supplier_editor) { setScanSup({ kind: 'noperm', name: r.supplier_name }); return; }
    const res = await registerFromScan(r);
    if (res.ok) { linkSupplier(res.supplier); setScanSup({ kind: 'created', supplier: res.supplier }); toast(`${res.supplier.name} registered as a new supplier from the bill`, 'success'); }
    else setScanSup({ kind: 'failed', error: res.error, draft: res.draft });
  };
  const applyScan = (r) => {
    const sup = r.supplier_match || suppliers.find((s) => r.supplier_name && s.name.toLowerCase() === r.supplier_name.toLowerCase());
    const c = String(r.currency || 'AED').toUpperCase();
    if ((lk.bill_currencies || ['AED', 'USD', 'INR']).includes(c)) setForm((f) => ({ ...f, ...currencyPatch(c, lk) }));
    else toast(`The bill is in ${c} — bills are paid in AED, USD or INR. Pick the currency and check the amount.`, 'info');
    setScanSup(null);
    if (!sup && r.supplier_name) registerScanned(r);
    setForm((f) => ({ ...f, request_type: 'bill', bill: { ...f.bill, bank: bankFromScan(r.supplier_details),   // pt.556 — checked against the supplier card
      supplier_id: sup?.supplier_id || f.bill.supplier_id, supplier_name: r.supplier_name || f.bill.supplier_name, bill_no: r.bill_no || f.bill.bill_no,
      bill_date: r.bill_date || f.bill.bill_date, amount_incl_vat: r.amount_incl_vat ?? f.bill.amount_incl_vat, vat_amount: r.vat_amount ?? f.bill.vat_amount, description: r.description || f.bill.description } }));
    setScan({ busy: false, result: r });
    const got = ['supplier_name', 'bill_no', 'bill_date', 'amount_incl_vat'].filter((k) => r[k] != null && r[k] !== '').length;
    toast(got >= 3 ? <>Bill read — {r.supplier_name || 'supplier'} · {r.bill_no || ''} · {money(r.amount_incl_vat || 0, ['AED', 'USD', 'INR'].includes(String(r.currency || '').toUpperCase()) ? String(r.currency).toUpperCase() : 'AED')}. Check the values before submitting.</> : 'Bill partly read — fill in the missing fields.', got >= 3 ? 'success' : 'info');
  };
  const scanUpload = async (list) => {
    const file = Array.from(list || [])[0];
    if (scanRef.current) scanRef.current.value = '';
    if (!file) return;
    setScan({ busy: true, result: null });
    try {
      const r = await upload('/api/procurement/bill-scan/upload', file);
      if (r.file && !id) setFiles((fs) => [...fs, r.file]);
      else if (r.file && id) { /* attach to the existing PR too */ try { await upload(`/api/procurement/requisitions/${id}/attachments`, file); } catch { /* ignore */ } }
      applyScan(r);
    } catch (e) { setScan({ busy: false, result: null }); toast(e.detail || 'Could not read the bill', 'error'); }
  };
  const scanExisting = async (f) => {
    setScan({ busy: true, result: null });
    try { applyScan(await post('/api/procurement/bill-scan', { file_id: f.file_id })); }
    catch (e) { setScan({ busy: false, result: null }); toast(e.detail || 'Could not read the bill', 'error'); }
  };

  const save = async (submit) => {
    setErr('');
    if (isBill && (!form.bill.bill_no.trim() || !(billAmt > 0) || !(form.bill.supplier_id || form.bill.supplier_name.trim()))) { setErr('Bill approval needs the supplier, the bill number and the bill amount (incl. VAT).'); return; }
    if (!isBill && !form.lines.some((l) => String(l.description || '').trim())) { setErr('Add at least one item.'); return; }
    if (isPurchase && submit && !form.supply_kind) { setErr('Is this goods or a service? Pick one under “What kind of request?”.'); return; }   // pt.590
    if (files.some((f) => f.uploading)) { setErr('Wait for the attachments to finish uploading.'); return; }
    if (cur !== 'AED' && !(perAed > 0)) { setErr(`Type the ${cur} exchange rate — it converts the request to AED for approval limits and budgets.`); return; }
    if (withWeights && form.lines.some((l) => l.gross_weight !== '' && l.net_weight !== '' && l.gross_weight != null && l.net_weight != null && Number(l.net_weight) > Number(l.gross_weight))) { setErr('Net weight cannot be more than gross weight.'); return; }
    if (withOrnaments && form.lines.some((l) => String(l.description || '').trim() && ornamentMissing(l))) { setErr('Pick the ornament type for every line (gold, studded / diamond, silver, platinum — or Other and type it).'); return; }
    setBusy(true);
    try {
      const lines = form.lines.filter((l) => String(l.description || '').trim()).map((l) => linePayload(l, withWeights, withOrnaments));
      const { fx_rate, fx_keep, fx_keep_typed, ...rest } = form; // eslint-disable-line no-unused-vars
      const body = { ...rest, supply_kind: isPurchase ? (form.supply_kind || null) : null, currency: cur, fx_per_aed: cur === 'AED' ? null : perAed, vat_applies: isPurchase ? !!form.vat_applies : null, payment_condition: isPurchase ? (form.payment_condition || '') : null, recurring: isBill && form.recurring ? 'monthly' : null, lines, category_id: effectiveCategory || null, needed_by: form.needed_by || null, submit, stock_review: id ? undefined : stockReview,
        bill: isBill ? { ...form.bill, supplier_id: form.bill.supplier_id || null, bill_date: form.bill.bill_date || null, amount_incl_vat: billAmt, vat_amount: form.bill.vat_amount === '' ? null : Number(form.bill.vat_amount) } : null,
        attachment_ids: id ? [] : files.filter((f) => !f.uploading).map((f) => f.file_id),
        new_joiner: joiner ? { employee_id: joiner.employee_id || null, name: joiner.name, designation: joiner.designation, start_date: joiner.start_date || null } : undefined,
        for_employee: joiner ? undefined : (forEmployee ? { employee_id: forEmployee.employee_id } : (id ? {} : undefined)) };
      const pr = id ? await put(`/api/procurement/requisitions/${id}`, body) : await post('/api/procurement/requisitions', body);
      toast(submit ? `${pr.number} submitted — ${pr.stage_label || 'approvers notified'}` : `${pr.number} saved as draft`, 'success');
      nav(`/requisitions/${pr.pr_id}`);
    } catch (e) { setErr(e.detail || 'Could not save'); } finally { setBusy(false); }
  };

  if (loading) return <Spinner />;
  const chips = catalogue[effectiveCategory] || [];
  return (
    <>
      <PageHeader eyebrow="Requisition" title={id ? 'Edit requisition' : 'New requisition'} sub="Purchases, HO-store issues and bill approvals for any store or department — pick the type, tap the items, attach the paperwork." />
      {err && <div className="mb-4"><Notice tone="error" testId="pr-form-error">{err}</Notice></div>}
      <NewJoinerModal open={joinerOpen} onClose={() => setJoinerOpen(false)} onApply={applyJoiner} branches={branches} defaultBranch={form.branch || me?.branch_id || ''} />
      {!id && !joiner && !isBill && (
        <div className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-dashed border-brand/40 bg-brand-soft/30 px-4 py-3" data-testid="pr-joiner-cta">
          <UserPlus size={16} className="text-brand-deep" />
          <div className="text-[12.5px] flex-1"><b>Someone new starting?</b> One tap fills the laptop, phone and software their designation needs — and tells IT which logins to create.</div>
          <button type="button" className="btn-primary btn-sm" onClick={() => setJoinerOpen(true)} data-testid="pr-joiner-open"><UserPlus size={14} /> New joiner kit</button>
        </div>
      )}
      {joiner && <div className="mb-4"><Notice tone="info" testId="pr-joiner-note"><span className="inline-flex items-start gap-1.5 flex-wrap"><UserPlus size={14} className="mt-0.5" /> <span><b>New joiner kit</b> — {joiner.name}{joiner.employee_id ? ` (${joiner.employee_id})` : ' (ID not created yet)'} · {joiner.designation}{joiner.start_date ? ` · starts ${joiner.start_date.split('-').reverse().join('/')}` : ''}. {joiner.steps?.length ? <>IT will set up: {joiner.steps.join(' · ')}.</> : null} Adjust quantities if needed and submit. <button type="button" className="underline" onClick={() => { setJoiner(null); setJoinerOpen(true); }} data-testid="pr-joiner-change">change</button></span></span></Notice></div>}
      {reorder && !id && <div className="mb-4"><Notice tone="info" testId="pr-reorder-note"><span className="inline-flex items-start gap-1.5 flex-wrap"><Boxes size={14} className="mt-0.5" /> <span><b>Reorder stock</b> — {lk.categories.find((c) => c.category_id === reorder)?.name || reorder} · HO · purchase. Set the quantities (remove lines you don't need) and submit.{usual.length ? <span className="block mt-1" data-testid="pr-reorder-suppliers">Usual suppliers: <b>{usual.map((u) => `${u.name} (${u.orders} PO${u.orders === 1 ? '' : 's'})`).join(', ')}</b> — pick one when you record the quotation / PO.</span> : <span className="block mt-1 text-ink/50">No purchase orders for this category yet — suppliers will be suggested here once the first PO is issued.</span>}</span></span></Notice></div>}
      {stockReview && <div className="mb-4"><Notice tone="info" testId="pr-stock-review"><span className="inline-flex items-center gap-1.5"><Boxes size={14} /> From Stock Turn · <b>{stockReview.category}</b>{stockReview.status ? ` · ${stockReview.status}` : ''}{stockReview.turn != null ? ` · turn ${stockReview.turn.toFixed(2)}× vs goal ${stockReview.goal ?? '—'}×` : ''}</span></Notice></div>}
      {hitHolds.length > 0 && (
        <div className="mb-4"><Notice tone="warn" testId="pr-hold-warning">
          <div className="flex items-start gap-2"><PauseCircle size={16} className="mt-0.5 shrink-0" /><div>
            <div className="font-bold">Reorders on hold at {form.branch}</div>
            {hitHolds.map((h) => <div key={h.hold_id} data-testid={`pr-hold-${h.category}`}>• {h.category}{h.note ? ` — “${h.note}”` : ''} ({h.by_name || 'procurement'})</div>)}
            <div className="text-[12px] opacity-80 mt-1">You can still submit; approvers will see this hold flagged on the requisition.</div>
          </div></div>
        </Notice></div>
      )}
      {holds.length > 0 && !hitHolds.length && <div className="mb-3 text-[12px] text-amber" data-testid="pr-hold-hint">{holds.length} categor{holds.length === 1 ? 'y is' : 'ies are'} on reorder hold at {form.branch}: {holds.map((h) => h.category).join(', ')}</div>}

      {!id && recurringDue.length > 0 && !repeatOf && (
        <div className="mb-4"><Card title={`Your monthly bills · ${recurringDue.length} not raised yet this month`} className="rise" testId="pr-recurring-chips">
          <div className="flex flex-wrap gap-2">{recurringDue.map((t) => (
            <button key={t.template_id} type="button" className="pill !py-1.5 !px-3 bg-sky-soft text-sky hover:bg-sky hover:text-white inline-flex items-center gap-1.5" onClick={() => applyTemplate(t)} data-testid={`pr-repeat-${t.template_id}`}>
              <Repeat size={12} /> {t.supplier_name} · {money(t.amount_incl_vat)}<span className="opacity-70 text-[10.5px]">last {t.number}</span>
            </button>))}</div>
          <div className="text-[11.5px] text-ink/50 mt-2">One tap pre-fills supplier, amount, category and department — add the new bill number, date and attach the bill.</div>
        </Card></div>
      )}
      {repeatOf && <div className="mb-4"><Notice tone="info" testId="pr-repeat-note"><span className="inline-flex items-center gap-1.5"><Repeat size={14} /> Repeating <b>{repeatOf.number}</b> ({repeatOf.supplier_name}, {money(repeatOf.amount_incl_vat)}) — last bill {repeatOf.last_bill_no || '—'}{repeatOf.last_bill_date ? ` dated ${repeatOf.last_bill_date.split('-').reverse().join('/')}` : ''}. Enter this month's bill number and date.</span></Notice></div>}
      <div className="grid lg:grid-cols-[1fr_320px] gap-4 items-start">
        <div className="space-y-4">
          <Card title="What kind of request?" className="rise" testId="pr-form-type">
            <div className="grid sm:grid-cols-3 gap-2">
              {Object.entries(TYPES).map(([k, t]) => { const Icon = TYPE_ICON[k]; const on = form.request_type === k; return (
                <button key={k} type="button" onClick={() => pickType(k)} data-testid={`pr-type-${k}`} aria-pressed={on}
                  className={`text-left rounded-xl border p-3 transition-colors ${on ? 'border-brand bg-brand-soft/60 ring-2 ring-brand/30' : 'border-ink/10 hover:border-ink/25 bg-white'}`}>
                  <div className={`flex items-center gap-2 font-extrabold text-[13px] ${on ? 'text-brand-deep' : 'text-ink'}`}><Icon size={16} /> {t.label}</div>
                  <div className="text-[11.5px] text-ink/55 mt-1 leading-snug">{t.hint}</div>
                </button>); })}
            </div>
            {isPurchase && <SupplyPicker value={form.supply_kind} onChange={(k) => setForm((f) => ({ ...f, supply_kind: k }))} />}
          </Card>

          <Card title="Category" className="rise rise-1" testId="pr-form-category" right={suggested && !form.category_id ? <span className="pill bg-moss-soft text-moss inline-flex items-center gap-1" data-testid="pr-category-suggested"><Sparkles size={12} /> suggested from your text</span> : null}>
            <div className="flex flex-wrap gap-2">
              {lk.categories.map((c) => { const on = effectiveCategory === c.category_id; return (
                <button key={c.category_id} type="button" onClick={() => pickCategory(c.category_id)} data-testid={`pr-category-${c.category_id}`} aria-pressed={on}
                  className={`pill !py-1.5 !px-3 border transition-colors ${on ? 'text-white border-transparent' : 'bg-white border-ink/10 text-ink/70 hover:border-ink/30'}`} style={on ? { backgroundColor: c.color } : undefined}>
                  {c.name}{(c.owner_ids || []).length ? <span className={`ml-1 text-[10px] ${on ? 'opacity-80' : 'text-ink/40'}`}>· head approves</span> : null}
                </button>); })}
            </div>
            {category && (category.owners || []).length > 0 && <div className="text-[12px] text-ink/55 mt-3" data-testid="pr-category-owner-note">Category Head <b>{category.owners.map((o) => o.name).join(', ')}</b> approves {category.name} requests after the Store Head.</div>}
            {budgetInfo && (
              <div className={`mt-3 rounded-xl px-3 py-2 text-[12px] ${budgetInfo.some((l) => l.over) ? 'bg-rust-soft text-rust' : 'bg-moss-soft text-moss'}`} data-testid="pr-budget-hint">
                <span className="inline-flex items-center gap-1.5 font-bold"><Wallet size={13} /> {budgets.month.slice(5)}/{budgets.month.slice(0, 4)} budget · {category?.name}</span>
                {budgetInfo.map((l) => <div key={l.label} data-testid={`pr-budget-hint-${l.label === 'company' ? 'company' : 'store'}`}>{l.label}: {money(l.spent)} approved of {money(l.budget)}{total > 0 ? <> → <b>{money(l.after)}</b> with this request{l.over ? ' — over budget, Finance will need an override note' : ''}</> : null}</div>)}
              </div>
            )}
          </Card>

          <Card title="Request details" className="rise rise-1" testId="pr-form-details">
            <div className="grid sm:grid-cols-2 gap-4">
              <Field label={form.request_type === 'issue' ? 'Issue to store' : 'Store / deliver to'}><Select value={form.branch} onChange={(e) => setForm({ ...form, branch: e.target.value })} data-testid="pr-branch" disabled={!caps.all_branches && branches.length <= 1}>
                <option value="">Select store…</option>{branches.map((b) => <option key={b} value={b}>{b}</option>)}</Select></Field>
              {!isBill && form.request_type !== 'issue' && !joiner && (
                <Field label="For whom" hint="The colleague the item is for — IT's setup & hand-over ticket opens in their name"><PersonPicker value={forEmployee} onChange={setForEmployee} /></Field>
              )}
              <Field label="For department" hint="Who will use it — leave blank for the store itself">
                <Input list="pr-dept-list" value={form.for_department} onChange={(e) => setForm({ ...form, for_department: e.target.value.toUpperCase() })} placeholder="e.g. IT, MARKETING, HR" data-testid="pr-for-department" />
                <datalist id="pr-dept-list">{(lk.departments || []).map((d) => <option key={d} value={d} />)}</datalist>
              </Field>
              <Field label="Needed by"><DateInput value={form.needed_by} onChange={(e) => setForm({ ...form, needed_by: e.target.value })} data-testid="pr-needed-by" /></Field>
              <Field label="Priority"><Select value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })} data-testid="pr-priority">
                {['low', 'normal', 'high', 'urgent'].map((p) => <option key={p} value={p}>{p[0].toUpperCase() + p.slice(1)}</option>)}</Select></Field>
            </div>
            {(lk.departments || []).length > 0 && (
              <div className="flex flex-wrap gap-1.5 mt-3" data-testid="pr-dept-chips">
                {lk.departments.slice(0, 12).map((d) => <button key={d} type="button" className={`pill !py-1 border ${form.for_department === d ? 'bg-ink text-white border-ink' : 'bg-white border-ink/10 text-ink/60 hover:border-ink/30'}`} onClick={() => setForm({ ...form, for_department: form.for_department === d ? '' : d })} data-testid={`pr-dept-${d.replace(/[^A-Z0-9]+/g, '-')}`}>{d}</button>)}
              </div>
            )}
            {deptHead && <div className="text-[12px] text-ink/55 mt-2" data-testid="pr-dept-head-note">{deptHead.employee_id === me?.employee_id ? <>You head <b>{form.for_department}</b> — no extra approval step is added.</> : <>Dept Head <b>{deptHead.name}</b> approves {form.for_department} requests after the Store Head.</>}</div>}
            <Field label="Justification" className="mt-4" hint="Why is this needed? Approvers read this first."><Textarea value={form.justification} onChange={(e) => setForm({ ...form, justification: e.target.value })} data-testid="pr-justification" placeholder={isBill ? 'e.g. Radio campaign for the Eid promotion, approved verbally by Marketing' : 'e.g. Display trays for the new silver counter opening 1 July'} /></Field>
          </Card>

          {isPurchase && (
            <Card title="Currency, VAT, payment & seal" className="rise rise-1" testId="pr-form-currency">
              <CurrencyCard form={form} setForm={setForm} lk={lk} total={total} />
              <div className="mt-4 pt-4 border-t border-ink/5"><SealChoice value={form.company_seal !== false} onChange={(v) => setForm({ ...form, company_seal: v })} testId="pr-company-seal" /></div>
            </Card>
          )}

          {isBill && (
            <Card title="Bill details" className="rise rise-2" testId="pr-form-bill" right={<>
              <input ref={scanRef} type="file" className="hidden" accept=".pdf,.jpg,.jpeg,.png,.webp" onChange={(e) => scanUpload(e.target.files)} data-testid="pr-scan-input" />
              <button className="btn-primary btn-sm" disabled={scan.busy} onClick={() => scanRef.current?.click()} data-testid="pr-scan-btn"><ScanLine size={14} /> {scan.busy ? 'Reading the bill…' : 'Scan bill photo / PDF'}</button>
            </>}>
              <div className="text-[12px] text-ink/55 mb-3" data-testid="pr-scan-hint">{scan.busy ? 'Reading supplier, bill number, date and amounts from the file…' : scan.result ? <span className="text-moss font-semibold">Filled from the scan{scan.result.confidence != null ? ` (confidence ${Math.round(scan.result.confidence * 100)}%)` : ''} — please check every value before you submit.</span> : 'Snap or upload the bill and the fields below fill themselves; the file is attached automatically.'}</div>
              <div className="mb-4 pb-4 border-b border-ink/5"><CurrencyCard form={form} setForm={setForm} lk={lk} total={total} billMode /></div>
              <div className="grid sm:grid-cols-2 gap-4">
                <Field label="Supplier (registered)"><Select value={form.bill.supplier_id} onChange={(e) => setForm({ ...form, bill: { ...form.bill, supplier_id: e.target.value, supplier_name: suppliers.find((s) => s.supplier_id === e.target.value)?.name || form.bill.supplier_name } })} data-testid="pr-bill-supplier"><option value="">Not registered — type the name →</option>{suppliers.map((s) => <option key={s.supplier_id} value={s.supplier_id}>{s.name}</option>)}</Select></Field>
                <Field label="Supplier / biller name"><Input value={form.bill.supplier_name} onChange={(e) => setForm({ ...form, bill: { ...form.bill, supplier_name: e.target.value } })} placeholder="e.g. Gulf Radio FZ LLC" data-testid="pr-bill-supplier-name" /></Field>
                <BillSupplierNotice state={scanSup} onReview={() => setSupEdit(scanSup.kind === 'created' ? toForm(scanSup.supplier) : scanSup.draft)} />
                <Field label="Bill / invoice number"><Input value={form.bill.bill_no} onChange={(e) => setForm({ ...form, bill: { ...form.bill, bill_no: e.target.value } })} data-testid="pr-bill-no" /></Field>
                <Field label="Bill date"><DateInput value={form.bill.bill_date || ''} onChange={(e) => setForm({ ...form, bill: { ...form.bill, bill_date: e.target.value } })} data-testid="pr-bill-date" /></Field>
                <Field label={`Amount incl. VAT (${cur})`}><Input type="number" min="0" step="any" value={form.bill.amount_incl_vat} onChange={(e) => setForm({ ...form, bill: { ...form.bill, amount_incl_vat: e.target.value } })} data-testid="pr-bill-amount" /></Field>
                <Field label="VAT amount" hint={cur === 'AED' ? `Blank = worked out from the ${me?.settings?.vat_pct ?? 5}% VAT setting` : 'Blank = no VAT (foreign bill)'}><Input type="number" min="0" step="any" value={form.bill.vat_amount} onChange={(e) => setForm({ ...form, bill: { ...form.bill, vat_amount: e.target.value } })} data-testid="pr-bill-vat" /></Field>
                <Field label="What is the bill for?" className="sm:col-span-2"><Input value={form.bill.description} onChange={(e) => setForm({ ...form, bill: { ...form.bill, description: e.target.value } })} placeholder="e.g. 30-second radio spots, 1–15 Sept" data-testid="pr-bill-desc" /></Field>
              </div>
              <label className="flex items-start gap-2 mt-4 text-[13px] font-semibold cursor-pointer" data-testid="pr-recurring-label">
                <input type="checkbox" className="mt-0.5" checked={!!form.recurring} onChange={(e) => setForm({ ...form, recurring: e.target.checked })} data-testid="pr-recurring" />
                <span><span className="inline-flex items-center gap-1.5"><Repeat size={13} /> Repeats monthly</span><span className="block text-[11.5px] text-ink/50 font-normal">Next month you'll get a one-tap "repeat" chip here (and a reminder on the 1st) with supplier, amount, category and department pre-filled. An app or service paid every month? Add it once under <b>Subscriptions</b> instead — its bill is then raised every month by itself or with one tap.</span></span>
              </label>
            </Card>
          )}

          <Card title={isBill ? 'Line detail (optional)' : form.request_type === 'issue' ? `Items to issue from ${lk.ho_branch || 'HO'}` : 'Items'} className="rise rise-2" testId="pr-form-lines" right={<button className="btn-ghost btn-sm" onClick={() => setForm((f) => ({ ...f, lines: [...f.lines, blankLine()] }))} data-testid="pr-add-line"><Plus size={14} /> Add line</button>}>
            {chips.length > 0 && (
              <div className="mb-3" data-testid="pr-catalogue-chips">
                <div className="label">Tap to add · {category?.name}</div>
                <div className="flex flex-wrap gap-1.5">{chips.map((it) => <button key={it.item_id} type="button" className="pill !py-1 bg-paper-2 text-ink/75 hover:bg-brand-soft hover:text-brand-deep border border-transparent" onClick={() => addChip(it)} data-testid={`pr-chip-${it.code}`}>+ {it.name}</button>)}</div>
              </div>
            )}
            <div className="space-y-3">
              {form.lines.map((l, i) => (
                <div key={l.line_id} className="grid grid-cols-12 gap-2 items-end rounded-xl bg-paper/70 p-3" data-testid={`pr-line-${i}`}>
                  <Field label="Description" className="col-span-12 sm:col-span-6"><Input value={l.description} onChange={(e) => setLine(i, { description: e.target.value, item_id: '', ...(withOrnaments && !l.ornament_manual ? { ornament_type: guessOrnament(e.target.value, lk.ornament_types) || l.ornament_type || '' } : {}) })} placeholder={isBill ? 'e.g. Radio spots × 20' : 'What exactly is needed, e.g. Laptop'} data-testid={`pr-line-desc-${i}`} /></Field>
                  {!isBill && <Field label="Brand" className="col-span-6 sm:col-span-3"><Input value={l.brand || ''} onChange={(e) => setLine(i, { brand: e.target.value })} placeholder="e.g. Dell" data-testid={`pr-line-brand-${i}`} /></Field>}
                  {!isBill && <Field label="Model no." className="col-span-6 sm:col-span-3"><Input value={l.model || ''} onChange={(e) => setLine(i, { model: e.target.value })} placeholder="e.g. Latitude 5440" data-testid={`pr-line-model-${i}`} /></Field>}
                  <Field label={withOrnaments ? 'Pieces' : 'Qty'} className={`col-span-4 ${withOrnaments ? 'sm:col-span-3' : 'sm:col-span-2'}`}><Input type="number" min="0.001" step="any" value={l.qty} onChange={(e) => setLine(i, { qty: e.target.value })} data-testid={`pr-line-qty-${i}`} /></Field>
                  {!withOrnaments && <Field label="Unit" className="col-span-4 sm:col-span-1"><Input value={l.unit} onChange={(e) => setLine(i, { unit: e.target.value })} data-testid={`pr-line-unit-${i}`} /></Field>}
                  <Field label={form.request_type === 'issue' ? 'Value / unit' : <span>{l.price_is_total ? 'Line total' : 'Est. price'} <Cur cur={cur} /></span>} className="col-span-4 sm:col-span-2"><Input type="number" min="0" step="any" value={l.est_unit_price} onChange={(e) => setLine(i, { est_unit_price: e.target.value })} data-testid={`pr-line-price-${i}`} /></Field>
                  <div className="col-span-12 sm:col-span-1 flex justify-end"><button className="p-2 rounded-lg text-rust hover:bg-rust-soft" onClick={() => setForm((f) => ({ ...f, lines: f.lines.length > 1 ? f.lines.filter((_, j) => j !== i) : [blankLine()] }))} data-testid={`pr-line-remove-${i}`} aria-label="Remove line"><Trash2 size={16} /></button></div>
                  {isPurchase && (
                    <div className="col-span-12 flex flex-wrap items-center gap-3" data-testid={`pr-line-extras-${i}`}>
                      <PriceMode line={l} onChange={(p) => setLine(i, p)} testId={`pr-line-pricemode-${i}`} pieces={withOrnaments} />
                      <span className="text-[11.5px] text-ink/55 num" data-testid={`pr-line-total-${i}`}>{l.price_is_total
                        ? <>≈ <Cur cur={cur} />{fmt2(Number(l.qty) > 0 ? lineTotal(l) / Number(l.qty) : 0)} per {withOrnaments ? 'piece' : l.unit || 'unit'}</>
                        : <>Line total <Cur cur={cur} />{fmt2(lineTotal(l))}</>}</span>
                    </div>
                  )}
                  {withOrnaments && <OrnamentPick line={l} types={lk.ornament_types} onChange={(p) => setLine(i, p)} i={i} />}
                  {withWeights && <Weights line={l} onChange={(p) => setLine(i, p)} i={i} />}
                  {l.item_id && <div className="col-span-12 -mt-1 text-[11px] text-moss" data-testid={`pr-line-catalogue-${i}`}>✓ catalogue item</div>}
                </div>
              ))}
            </div>
            {!isBill && <DuplicateWarning texts={form.lines.map((l) => l.description)} exclude={id} />}
          </Card>

          <Card title={`Attachments · ${files.length}`} className="rise rise-3" testId="pr-form-attachments" right={<button className="btn-ghost btn-sm" disabled={files.length >= MAX_FILES} onClick={() => fileRef.current?.click()} data-testid="pr-attach-btn"><Paperclip size={14} /> Attach bill / photo</button>}>
            <input ref={fileRef} type="file" className="hidden" multiple accept=".pdf,.jpg,.jpeg,.png,.webp,.heic,.heif,.xlsx,.xls,.docx" onChange={(e) => onFiles(e.target.files)} data-testid="pr-attach-input" />
            {!files.length ? <div className="text-[12.5px] text-ink/50">{isBill ? 'Attach the bill (PDF or photo) — Finance needs it to pay.' : 'Optional — quotation, photo of the broken item, sample, brochure… up to 10 MB each.'}</div> : (
              <ul className="flex flex-wrap gap-2">{files.map((f) => (
                <li key={f.file_id} className="pill bg-paper-2 text-ink/80 !py-1.5 !pl-2.5 inline-flex items-center gap-1.5" data-testid={`pr-file-${f.file_id}`}>
                  {/\.(jpe?g|png|webp|heic|heif)$/i.test(f.name) ? <ImageIcon size={13} /> : <FileText size={13} />}<span className="max-w-[200px] truncate">{f.name}</span>
                  <span className="text-ink/40 text-[10.5px]">{f.uploading ? 'uploading…' : `${Math.max(1, Math.round((f.size || 0) / 1024))} KB`}</span>
                  {isBill && !f.uploading && /\.(pdf|jpe?g|png|webp)$/i.test(f.name) && <button className="ml-1 text-[10.5px] font-bold text-brand-deep hover:underline" disabled={scan.busy} onClick={() => scanExisting(f)} data-testid={`pr-file-scan-${f.file_id}`}>Scan</button>}
                  {!f.uploading && !id && <button className="ml-1 rounded-full hover:bg-ink/10 p-0.5" onClick={() => setFiles((fs) => fs.filter((x) => x.file_id !== f.file_id))} aria-label="Remove" data-testid={`pr-file-remove-${f.file_id}`}><X size={12} /></button>}
                </li>))}</ul>
            )}
          </Card>
        </div>

        <Card title="Summary" className="rise rise-2 lg:sticky lg:top-6" testId="pr-form-summary">
          <div className="flex justify-between text-[13px] py-1"><span className="text-ink/60">Type</span><span className="font-bold" data-testid="pr-form-type-label">{TYPES[form.request_type]?.label}</span></div>
          <div className="flex justify-between text-[13px] py-1"><span className="text-ink/60">Category</span><span className="font-bold text-right" data-testid="pr-form-category-label">{category?.name || <span className="text-ink/40">auto from text</span>}</span></div>
          {form.for_department && <div className="flex justify-between text-[13px] py-1"><span className="text-ink/60">For</span><span className="font-bold">{form.for_department}</span></div>}
          <div className="flex justify-between text-[13px] py-1"><span className="text-ink/60">{isBill ? 'Bill' : 'Lines'}</span><span className="num font-bold">{isBill ? (form.bill.bill_no || '—') : form.lines.filter((l) => String(l.description || '').trim()).length}</span></div>
          {formVat > 0 && <>
            <div className="flex justify-between text-[13px] py-1"><span className="text-ink/60">Subtotal (before VAT)</span><span className="num font-bold" data-testid="pr-form-subtotal">{money(linesTotal, cur)}</span></div>
            <div className="flex justify-between text-[13px] py-1"><span className="text-ink/60">VAT {formVatPct}%</span><span className="num font-bold" data-testid="pr-form-vat-amount">{money(formVat, cur)}</span></div>
          </>}
          <div className="flex justify-between text-[13px] py-1"><span className="text-ink/60">{isBill ? 'Bill amount incl. VAT' : formVat > 0 ? 'Total incl. VAT' : 'Estimated total'}</span><span className="num font-extrabold text-lg" data-testid="pr-form-total">{money(total, cur)}</span></div>
          {cur !== 'AED' && <div className="flex justify-between text-[13px] py-1"><span className="text-ink/60">AED value</span><span className="num font-bold" data-testid="pr-form-total-aed">{money(totalAed)}</span></div>}
          {isPurchase && <div className="flex justify-between text-[13px] py-1"><span className="text-ink/60">VAT</span><span className="font-bold" data-testid="pr-form-vat-label">{form.vat_applies ? `${lk.vat_pct ?? 5}% added` : 'No VAT'}</span></div>}
          {isPurchase && form.payment_condition && <div className="flex justify-between gap-3 text-[13px] py-1"><span className="text-ink/60 shrink-0">Payment</span><span className="font-bold text-right" data-testid="pr-form-paycond-label">{form.payment_condition}</span></div>}
          {isPurchase && <div className="flex justify-between text-[13px] py-1"><span className="text-ink/60">Company seal</span><span className="font-bold" data-testid="pr-form-seal-label">{form.company_seal !== false ? 'Yes' : 'No'}</span></div>}
          {withWeights && (weightSum('gross_weight') > 0 || weightSum('net_weight') > 0) && <div className="flex justify-between text-[13px] py-1"><span className="text-ink/60">Gross / net weight</span><span className="num font-bold" data-testid="pr-form-weights">{gramsText(weightSum('gross_weight'))} / {gramsText(weightSum('net_weight'))}</span></div>}
          <div className="flex justify-between text-[13px] py-1"><span className="text-ink/60">Attachments</span><span className="num font-bold">{files.length}</span></div>
          {isBill && form.recurring && <div className="flex justify-between text-[13px] py-1"><span className="text-ink/60">Repeats</span><span className="font-bold text-sky" data-testid="pr-form-recurring-label">🔁 monthly</span></div>}
          <div className="mt-2 text-[12px] text-ink/50" data-testid="pr-form-chain-note">Chain: Requester → {chain.map((c) => c.label.replace(' approval', '').replace('HO store issue', `${lk.ho_branch || 'HO'} store`)).join(' → ')} → {chainEnd}.</div>
          {!isBill && form.request_type !== 'issue' && mdLimit > 0 && <div className="mt-1 text-[11.5px]" data-testid="pr-form-md-note">{totalAed > mdLimit ? <span className="text-brand-deep font-bold">Above <Dh />{mdLimit.toLocaleString('en-AE')} — the Managing Director approves after Operations.</span> : <span className="text-ink/45">Up to <Dh />{mdLimit.toLocaleString('en-AE')} the Operations Head's approval is final; above it the Managing Director also approves.</span>}</div>}
          <div className="flex flex-col gap-2 mt-4">
            {err && <div className="text-[12px] text-rust font-semibold" data-testid="pr-form-error-summary">{err}</div>}
            <button className="btn-primary justify-center" disabled={busy || !form.branch} onClick={() => save(true)} data-testid="pr-submit"><Send size={15} /> Submit for approval</button>
            <button className="btn-ghost justify-center" disabled={busy || !form.branch} onClick={() => save(false)} data-testid="pr-save-draft"><Save size={15} /> Save as draft</button>
            <button className="btn-ghost justify-center !border-0" onClick={() => nav(-1)} data-testid="pr-cancel">Cancel</button>
          </div>
        </Card>
      </div>
      <SupplierModal edit={supEdit} setEdit={setSupEdit} onSaved={async (saved) => { if (saved?.supplier_id) { linkSupplier(saved); setScanSup({ kind: 'created', supplier: saved }); } toast(`${saved?.name || 'Supplier'} saved`, 'success'); }} />
    </>
  );
}
