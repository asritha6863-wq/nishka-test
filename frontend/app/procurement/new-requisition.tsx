/**
 * pt.276 / pt.283 — Raise a request from the app: Purchase · Issue from HO store · Bill approval.
 * Category chips (auto-suggested while typing), one-tap catalogue chips, "for department",
 * bill block, photo / PDF attachments (Emergent Object Storage), save as draft or submit.
 */
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, ActivityIndicator, Alert, Platform, KeyboardAvoidingView,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import * as ImagePicker from 'expo-image-picker';
import * as DocumentPicker from 'expo-document-picker';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { EmployeePicker, Person } from '../../components/EmployeePicker';
import { api } from '../../services/api';
import { DateField } from '../../components/DateField';
import { useT } from '../../i18n';
import { isoToDisplayDate } from '../../utils/dateFormat';
import { DuplicateRequestWarning } from '../../components/procurement/DuplicateRequestWarning';
import { CurrencyBlock, FX_DEFAULT, FxState, FxLookups, perAedOf, toAed, fxMoney } from '../../components/procurement/CurrencyBlock';
import { PriceModeToggle, WeightInputs, weightError, OrnamentPick, SealToggle, guessOrnament, ornamentMissing, OrnType } from '../../components/procurement/LineExtras';
import { DhText } from '../../components/Dirham';

interface Line { description: string; brand?: string; model?: string; qty: string; unit: string; price: string; item_id?: string | null; price_is_total?: boolean; gross?: string; net?: string; ornament_type?: string; ornament_other?: string; ornament_manual?: boolean; price_mode_manual?: boolean }
interface Category { category_id: string; name: string; color: string; default_type: string; owner_ids: string[]; owners: { name: string }[] }
interface CatalogueItem { item_id: string; code: string; name: string; category: string; unit: string; default_price: number }
interface Attachment { file_id: string; name: string; size?: number; uploading?: boolean }
interface Hold { hold_id: string; branch: string; category: string; note: string; by_name?: string; at: string }
interface Template { template_id: string; number: string; branch: string; supplier_id?: string | null; supplier_name: string; amount_incl_vat: number; vat_amount?: number | null; description: string; category_id: string; category_name?: string; for_department: string; justification: string; priority: string; last_bill_no?: string; last_bill_date?: string; raised_this_month: boolean }
type RType = 'purchase' | 'issue' | 'bill';

const MAX_LINES = 8;
const MAX_FILES = 6;
const TYPES: { key: RType; label: string; icon: any; hint: string }[] = [
  { key: 'purchase', label: 'Purchase', icon: 'cart-outline', hint: 'Buy something new — Procurement raises the PO' },
  { key: 'issue', label: 'Issue from HO', icon: 'cube-outline', hint: 'Already in the HO store — they hand it over' },
  { key: 'bill', label: 'Bill approval', icon: 'receipt-outline', hint: 'A bill received — Finance approves & pays' },
];
const PRIORITIES: { key: string; label: string; color: string }[] = [
  { key: 'low', label: 'Low', color: '#64748B' }, { key: 'normal', label: 'Normal', color: '#0F6E9E' },
  { key: 'high', label: 'High', color: '#B45309' }, { key: 'urgent', label: 'Urgent', color: '#DC2626' },
];
const UNITS = ['pcs', 'box', 'roll', 'pack', 'set', 'kg', 'litre'];
const blankLine = (): Line => ({ description: '', brand: '', model: '', qty: '1', unit: 'pcs', price: '', item_id: null });
const money = (n: number, cur = 'AED') => fxMoney(n, cur);
const lineAmount = (l: Line) => (l.price_is_total ? Number(l.price) || 0 : (Number(l.qty) || 0) * (Number(l.price) || 0));

/** DD/MM/YYYY → YYYY-MM-DD (null when blank, undefined when invalid) */
function toISO(ddmmyyyy: string): string | null | undefined {
  const s = ddmmyyyy.trim();
  if (!s) return null;
  const m = s.match(/^(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{4})$/);
  if (!m) return undefined;
  const d = new Date(Number(m[3]), Number(m[2]) - 1, Number(m[1]));
  if (d.getFullYear() !== Number(m[3]) || d.getMonth() !== Number(m[2]) - 1 || d.getDate() !== Number(m[1])) return undefined;
  return `${m[3]}-${m[2].padStart(2, '0')}-${m[1].padStart(2, '0')}`;
}

async function postFile(path: string, uri: string, name: string, type: string): Promise<any> {
  const fd = new FormData();
  if (Platform.OS === 'web') {
    const blob = await (await fetch(uri)).blob();
    fd.append('file', new File([blob], name, { type: type || blob.type || 'application/octet-stream' }));
  } else {
    fd.append('file', { uri, name, type: type || 'application/octet-stream' } as any);
  }
  const r = await api.post(path, fd, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 120000, transformRequest: (d: any) => d });
  return r.data;
}
const uploadAttachment = (uri: string, name: string, type: string): Promise<Attachment> => postFile('/procurement/attachments', uri, name, type);
const isoToDDMMYYYY = (iso?: string | null) => (iso && /^\d{4}-\d{2}-\d{2}/.test(iso) ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : '');

export default function NewRequisition() {
  const router = useRouter();
  const { t: tr } = useT();
  const params = useLocalSearchParams<Record<string, string>>();
  const stockReview = useMemo(() => (params.stock_category ? {
    category: String(params.stock_category), turn: Number(params.turn) || null, goal: Number(params.goal) || null, avg_stock: Number(params.avg_stock) || null,
    proposal: Number(params.proposal) || null, unit: params.unit || '', from: params.from || '', to: params.to || '', status: params.status || '',
  } : null), [params.stock_category]);
  const [holds, setHolds] = useState<Hold[]>([]);
  const [loading, setLoading] = useState(true);
  const [branches, setBranches] = useState<string[]>([]);
  const [branch, setBranch] = useState('');
  const [rtype, setRtype] = useState<RType>((params.type as RType) || 'purchase');
  const [supply, setSupply] = useState<'' | 'goods' | 'service'>('');   // pt.590 — purchases: goods or a service (picked every time)
  const [categories, setCategories] = useState<Category[]>([]);
  const [catalogue, setCatalogue] = useState<Record<string, CatalogueItem[]>>({});
  const [departments, setDepartments] = useState<string[]>([]);
  const [deptHeads, setDeptHeads] = useState<Record<string, { employee_id: string; name: string }>>({});
  const [myId, setMyId] = useState('');
  const [hoBranch, setHoBranch] = useState('HO');
  const [scan, setScan] = useState<{ busy: boolean; result: any }>({ busy: false, result: null });
  const [recurring, setRecurring] = useState(false); // pt.285 — repeats monthly
  const [templates, setTemplates] = useState<Template[]>([]);
  const [repeatOf, setRepeatOf] = useState<Template | null>(null);
  const [chains, setChains] = useState<Record<string, { key: string; label: string; optional?: boolean }[]>>({});
  const [categoryId, setCategoryId] = useState(stockReview ? 'diamond_stock' : '');   // pt.552 — stock requests → Diamond Ornaments
  const [suggested, setSuggested] = useState<string | null>(null);
  const [forDept, setForDept] = useState('');
  const [forEmployee, setForEmployee] = useState<Person | null>(null); // pt.333 — for whom (pre-fills the IT setup ticket)
  const [priority, setPriority] = useState('normal');
  const [neededBy, setNeededBy] = useState('');
  const [justification, setJustification] = useState(String(params.justification || ''));
  const [lines, setLines] = useState<Line[]>([params.line ? { ...blankLine(), description: String(params.line) } : blankLine()]);
  const [bill, setBill] = useState({ supplier_name: '', bill_no: '', bill_date: '', amount: '', description: '' });
  const [files, setFiles] = useState<Attachment[]>([]);
  const [busy, setBusy] = useState<'draft' | 'submit' | null>(null);
  const [error, setError] = useState('');
  const [showAllChips, setShowAllChips] = useState(false);
  const [fxLk, setFxLk] = useState<FxLookups>({});  // pt.544 — currencies, company rates, payment conditions, weight categories
  const [fx, setFx] = useState<FxState>(FX_DEFAULT);
  const [orn, setOrn] = useState<{ cats: string[]; types: OrnType[] }>({ cats: [], types: [] });  // pt.552
  const [seal, setSeal] = useState(true);  // pt.552 — company seal on the PO
  const suggestTimer = useRef<any>(null);
  // pt.640 — one-page form: the item search, which lines show their extra fields, the extra options
  const [itemQuery, setItemQuery] = useState('');
  const [more, setMore] = useState<Record<number, boolean>>({});
  const [moreOpts, setMoreOpts] = useState(false);
  const [ownOpen, setOwnOpen] = useState(false);   // an empty "your own item" row is shown

  useEffect(() => {
    (async () => {
      try {
        const me = (await api.get('/procurement/me', { timeout: 20000 })).data;
        const lk = (await api.get('/procurement/lookups', { timeout: 20000 })).data;
        const list: string[] = me?.caps?.all_branches ? (lk?.branches || []) : Array.from(new Set([me?.branch_id, ...(me?.assigned_branches || [])].filter(Boolean).map((b: string) => String(b).toUpperCase())));
        setBranches(list);
        setCategories(lk?.categories || []);
        setDepartments(lk?.departments || []);
        setDeptHeads(lk?.department_heads || {});
        setMyId(String(me?.employee_id || ''));
        setHoBranch(lk?.ho_branch || 'HO');
        setFxLk({ currencies: lk?.currencies, fx_per_aed: lk?.fx_per_aed, fx_text: lk?.fx_text, payment_conditions: lk?.payment_conditions, vat_pct: lk?.vat_pct, weight_categories: lk?.weight_categories });
        setOrn({ cats: lk?.ornament_categories || [], types: lk?.ornament_types || [] });
        setChains(me?.chains || {});
        const want = String(params.branch || '').toUpperCase();
        setBranch(want && list.includes(want) ? want : list.length === 1 ? list[0] : (list.includes(String(me?.branch_id || '').toUpperCase()) ? String(me.branch_id).toUpperCase() : list[0] || ''));
        api.get('/procurement/catalogue', { timeout: 20000 }).then((r) => setCatalogue(r.data?.by_category || {})).catch(() => {});
        api.get('/procurement/recurring-bills', { timeout: 20000 }).then((r) => {
          const all: Template[] = r.data?.templates || [];
          setTemplates(all.filter((t) => !t.raised_this_month));
          const rep = String(params.repeat || '');
          if (rep) { const t = all.find((x) => x.template_id === rep); if (t) applyTemplate(t, list); }
        }).catch(() => {});
      } catch { setError('Could not load your stores. Pull back and try again.'); }
      finally { setLoading(false); }
    })();
  }, []);

  useEffect(() => {
    if (!branch) { setHolds([]); return; }
    api.get(`/procurement/reorder-holds?branch=${encodeURIComponent(branch)}`, { timeout: 15000 }).then((r) => setHolds(r.data?.holds || [])).catch(() => setHolds([]));
  }, [branch]);

  // auto-suggest the category from the typed text (debounced)
  const typed = useMemo(() => [...lines.map((l) => l.description), justification, bill.description].filter(Boolean).join(' '), [lines, justification, bill.description]);
  useEffect(() => {
    if (suggestTimer.current) clearTimeout(suggestTimer.current);
    if (!typed.trim()) { setSuggested(null); return; }
    suggestTimer.current = setTimeout(() => {
      api.get(`/procurement/categories/suggest?q=${encodeURIComponent(typed)}`, { timeout: 10000 }).then((r) => setSuggested(r.data?.category_id || null)).catch(() => {});
    }, 350);
    return () => suggestTimer.current && clearTimeout(suggestTimer.current);
  }, [typed]);
  const effectiveCategory = categoryId || suggested || '';
  const category = categories.find((c) => c.category_id === effectiveCategory);
  const chips = catalogue[effectiveCategory] || [];
  const hitHolds = useMemo(() => {
    const texts = lines.map((l) => l.description.toUpperCase());
    return holds.filter((h) => (stockReview?.category || '').toUpperCase() === h.category || texts.some((t) => t.includes(h.category)));
  }, [holds, lines, stockReview]);

  const isBill = rtype === 'bill';
  const billAmt = Number(bill.amount) || 0;
  const isPurchase = rtype === 'purchase';
  const amt = (l: Line) => lineAmount(isPurchase ? l : { ...l, price_is_total: false });
  const total = useMemo(() => (isBill ? billAmt : lines.reduce((s, l) => s + amt(l), 0)), [lines, isBill, billAmt, isPurchase]);  // eslint-disable-line react-hooks/exhaustive-deps
  // pt.580 — every procurement amount (approval limits, budgets) includes VAT
  const vatPct = isPurchase && fx.vat ? Number(fxLk?.vat_pct ?? 5) : 0;
  const vatAmt = Math.round(total * vatPct) / 100;
  const grand = Math.round((total + vatAmt) * 100) / 100;
  const cur = isPurchase ? fx.currency : 'AED';
  const perAed = perAedOf({ ...fx, currency: cur });
  const withWeights = isPurchase && (fxLk.weight_categories || []).includes(effectiveCategory);
  const withOrnaments = isPurchase && orn.cats.includes(effectiveCategory);
  // Internal Control: the department budget this request is charged to ('for department', else my own department)
  const [deptBud, setDeptBud] = useState<any>(null);
  const [overReason, setOverReason] = useState('');
  const aedTotal = isBill ? billAmt : toAed(grand, cur, perAed);
  useEffect(() => {
    if (rtype === 'issue') { setDeptBud(null); return; }
    const t = setTimeout(() => {
      api.get('/ic/purchase/dept-check', { params: { amount: aedTotal || 0, department: forDept || undefined } }).then((r) => setDeptBud(r.data)).catch(() => setDeptBud(null));
    }, 400);
    return () => clearTimeout(t);
  }, [aedTotal, forDept, rtype]);
  useEffect(() => {   // pt.552 — gold / diamond lines start as 'Total value (no ×)'; a line keeps what was picked by hand
    setLines((ls) => (ls.some((l) => !l.price_mode_manual && !!l.price_is_total !== withOrnaments) ? ls.map((l) => (l.price_mode_manual ? l : { ...l, price_is_total: withOrnaments })) : ls));   // leaving gold / diamond → back to per piece
  }, [withOrnaments, lines.length]);
  const setLine = (i: number, patch: Partial<Line>) => setLines((ls) => ls.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  const removeLine = (i: number) => setLines((ls) => (ls.length > 1 ? ls.filter((_, j) => j !== i) : [blankLine()]));
  const addChip = (it: CatalogueItem) => setLines((ls) => {
    const line: Line = { description: it.name, qty: '1', unit: it.unit || 'pcs', price: it.default_price ? String(it.default_price) : '', item_id: it.item_id, ornament_type: guessOrnament(it.name, orn.types) };
    const blank = ls.findIndex((l) => !l.description.trim());
    if (blank >= 0) return ls.map((l, j) => (j === blank ? line : l));
    return ls.length < MAX_LINES ? [...ls, line] : ls;
  });
  const pickCategory = (cid: string) => {
    setCategoryId((cur) => (cur === cid ? '' : cid));
    const c = categories.find((x) => x.category_id === cid);
    if (c?.default_type && !params.type && lines.every((l) => !l.description.trim())) setRtype(c.default_type as RType);
  };

  const addFiles = async (picked: { uri: string; name: string; type: string }[]) => {
    for (const p of picked.slice(0, MAX_FILES - files.length)) {
      const tmp: Attachment = { file_id: `tmp-${Math.random()}`, name: p.name, uploading: true };
      setFiles((fs) => [...fs, tmp]);
      try {
        const saved = await uploadAttachment(p.uri, p.name, p.type);
        setFiles((fs) => fs.map((f) => (f.file_id === tmp.file_id ? saved : f)));
      } catch (e: any) {
        setFiles((fs) => fs.filter((f) => f.file_id !== tmp.file_id));
        setError(e?.response?.data?.detail || `Could not upload ${p.name}`);
      }
    }
  };
  const pickPhoto = async () => {
    try {
      if (Platform.OS !== 'web') {
        const { status } = await ImagePicker.requestMediaLibraryPermissionsAsync();
        if (status !== 'granted') { setError('Photo permission is needed to attach a picture.'); return; }
      }
      const r = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ImagePicker.MediaTypeOptions.Images, allowsMultipleSelection: true, selectionLimit: MAX_FILES, quality: 0.7 });
      if (!r.canceled && r.assets?.length) await addFiles(r.assets.map((a, i) => ({ uri: a.uri, name: (a as any).fileName || `photo_${Date.now()}_${i}.jpg`, type: a.mimeType || 'image/jpeg' })));
    } catch { setError('Could not open the photo library.'); }
  };
  const pickDocument = async () => {
    try {
      const r = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'image/*'], multiple: true, copyToCacheDirectory: true });
      if (!r.canceled && r.assets?.length) await addFiles(r.assets.map((a) => ({ uri: a.uri, name: a.name, type: a.mimeType || 'application/pdf' })));
    } catch { setError('Could not open the file picker.'); }
  };

  // pt.284 — Bill Photo Scan: upload + read supplier / bill no / date / amount, keep the file attached
  const applyScan = (r: any) => {
    setBill((b) => ({ supplier_name: r.supplier_name || b.supplier_name, bill_no: r.bill_no || b.bill_no, bill_date: isoToDDMMYYYY(r.bill_date) || b.bill_date,
      amount: r.amount_incl_vat != null ? String(r.amount_incl_vat) : b.amount, description: r.description || b.description }));
    setScan({ busy: false, result: r });
    setError('');
  };
  const scanBill = async (pick: 'photo' | 'file') => {
    if (files.length >= MAX_FILES) { setError(`Remove an attachment first (max ${MAX_FILES}).`); return; }
    let picked: { uri: string; name: string; type: string } | null = null;
    try {
      if (pick === 'photo') {
        if (Platform.OS !== 'web') {
          const { status } = await ImagePicker.requestMediaLibraryPermissionsAsync();
          if (status !== 'granted') { setError('Photo permission is needed to scan a bill.'); return; }
        }
        const r = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ImagePicker.MediaTypeOptions.Images, quality: 0.8 });
        if (!r.canceled && r.assets?.[0]) picked = { uri: r.assets[0].uri, name: (r.assets[0] as any).fileName || `bill_${Date.now()}.jpg`, type: r.assets[0].mimeType || 'image/jpeg' };
      } else {
        const r = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'image/*'], multiple: false, copyToCacheDirectory: true });
        if (!r.canceled && r.assets?.[0]) picked = { uri: r.assets[0].uri, name: r.assets[0].name, type: r.assets[0].mimeType || 'application/pdf' };
      }
    } catch { setError('Could not open the picker.'); return; }
    if (!picked) return;
    setScan({ busy: true, result: null });
    try {
      const r = await postFile('/procurement/bill-scan/upload', picked.uri, picked.name, picked.type);
      if (r.file) setFiles((fs) => [...fs, r.file]);
      applyScan(r);
    } catch (e: any) {
      setScan({ busy: false, result: null });
      setError(e?.response?.data?.detail || 'Could not read the bill — type the details instead.');
    }
  };
  const scanExisting = async (f: Attachment) => {
    setScan({ busy: true, result: null });
    try { applyScan((await api.post('/procurement/bill-scan', { file_id: f.file_id }, { timeout: 90000 })).data); }
    catch (e: any) { setScan({ busy: false, result: null }); setError(e?.response?.data?.detail || 'Could not read the bill.'); }
  };
  // pt.285 — one-tap repeat of last month's bill (bill no / date / attachment left for the new bill)
  const applyTemplate = (t: Template, allowed?: string[]) => {
    setRtype('bill');
    setCategoryId(t.category_id || '');
    setForDept(t.for_department || '');
    setPriority(t.priority || 'normal');
    setJustification(t.justification || '');
    setBill({ supplier_name: t.supplier_name || '', bill_no: '', bill_date: '', amount: t.amount_incl_vat != null ? String(t.amount_incl_vat) : '', description: t.description || '' });
    setRecurring(true);
    setRepeatOf(t);
    setError('');
    const br = String(t.branch || '').toUpperCase();
    if (br && (!allowed || allowed.includes(br))) setBranch(br);
  };
  const deptHead = forDept ? deptHeads[forDept] : undefined;
  const hasHeadStep = (category?.owner_ids || []).length > 0 || (deptHead && deptHead.employee_id !== myId);
  const headStepLabel = deptHead && !(category?.owner_ids || []).length ? 'Dept Head' : deptHead ? 'Category & Dept Heads' : 'Category Head';

  const validate = (submitting = true): string => {
    if (!branch) return 'Choose the store this request is for.';
    if (submitting && rtype === 'purchase' && !supply) return 'Is this goods or a service? Pick one under “What kind of request?”.';
    const iso = toISO(neededBy);
    if (iso === undefined) return 'Needed-by date must be DD/MM/YYYY.';
    if (isBill) {
      if (!bill.supplier_name.trim()) return 'Who is the bill from?';
      if (!bill.bill_no.trim()) return 'Enter the bill / invoice number.';
      if (!(billAmt > 0)) return 'Enter the bill amount (incl. VAT).';
      if (bill.bill_date && toISO(bill.bill_date) === undefined) return 'Bill date must be DD/MM/YYYY.';
    } else {
      const filled = lines.filter((l) => l.description.trim());
      if (!filled.length) return 'Add at least one item.';
      for (const l of filled) {
        if (!(Number(l.qty) > 0)) return `Quantity for “${l.description.trim()}” must be more than 0.`;
        if (l.price !== '' && Number(l.price) < 0) return 'Estimated price cannot be negative.';
        if (withWeights && weightError(l)) return `“${l.description.trim()}”: net weight cannot be more than gross weight.`;
        if (withOrnaments && ornamentMissing(l)) return l.ornament_type === 'other' ? `“${l.description.trim()}”: type the ornament type for Other (e.g. Polki, Precious).` : `“${l.description.trim()}”: pick the ornament type (gold, studded / diamond, silver, platinum — or Other and type it).`;
      }
      if (cur !== 'AED' && !(perAed > 0)) return `Type the ${cur} exchange rate — it converts the request to AED for approval limits and budgets.`;
    }
    if (files.some((f) => f.uploading)) return 'Wait for the attachments to finish uploading.';
    return '';
  };

  const save = useCallback(async (submit: boolean) => {
    const err = validate(submit);
    if (err) { setError(err); return; }
    setError(''); setBusy(submit ? 'submit' : 'draft');
    try {
      const body: any = {
        branch, priority, request_type: rtype, category_id: effectiveCategory || null, for_department: forDept.trim(), needed_by: toISO(neededBy) || null,
        for_employee: forEmployee ? { employee_id: forEmployee.employee_id } : undefined,
        justification: justification.trim(), submit, stock_review: stockReview, attachment_ids: files.filter((f) => !f.uploading).map((f) => f.file_id),
        lines: lines.filter((l) => l.description.trim()).map((l) => {
          const whole = isPurchase && !!l.price_is_total;
          return { item_id: l.item_id || null, description: l.description.trim(), brand: (l.brand || '').trim(), model: (l.model || '').trim(), qty: Number(l.qty), unit: withOrnaments ? 'pcs' : l.unit || 'pcs',
            est_unit_price: whole ? 0 : Number(l.price) || 0, price_is_total: whole, line_total: whole ? Number(l.price) || 0 : null,
            gross_weight: withWeights && l.gross ? Number(l.gross) : null, net_weight: withWeights && l.net ? Number(l.net) : null,
            ornament_type: withOrnaments ? l.ornament_type || null : null, ornament_other: withOrnaments && l.ornament_type === 'other' ? (l.ornament_other || '').trim() : null };
        }),
        currency: cur, fx_per_aed: cur === 'AED' ? null : perAed, vat_applies: isPurchase ? fx.vat : null, payment_condition: isPurchase ? fx.cond.trim() : null, company_seal: isPurchase ? seal : null,
        bill: isBill ? { supplier_name: bill.supplier_name.trim(), bill_no: bill.bill_no.trim(), bill_date: toISO(bill.bill_date) || null, amount_incl_vat: billAmt, description: bill.description.trim() } : null,
        recurring: isBill && recurring ? 'monthly' : null,
        supply_kind: isPurchase ? (supply || null) : null,
        over_budget_reason: overReason.trim() || undefined,
      };
      const r = (await api.post('/procurement/requisitions', body, { timeout: 30000 })).data;
      const msg = submit
        ? `${r.number} submitted (${r.currency && r.currency !== 'AED' ? `${money(r.est_total_fc, r.currency)} ≈ ${money(r.est_total)}` : money(r.est_total)}) — now waiting for ${r.stage_label || 'approval'}. The approvers have been notified.`
        : `${r.number} saved as a draft. Open it under Procurement → Requests and tap Submit when ready.`;
      if (Platform.OS === 'web') { window.alert(msg); router.back(); }
      else Alert.alert(submit ? 'Request submitted' : 'Draft saved', msg, [{ text: 'OK', onPress: () => router.back() }]);
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Could not save the request. Please try again.');
    } finally { setBusy(null); }
  }, [supply, branch, priority, rtype, effectiveCategory, forDept, forEmployee, neededBy, justification, lines, bill, files, router, isBill, billAmt, recurring, cur, perAed, fx, isPurchase, withWeights, withOrnaments, seal, overReason]);

  const chain = (chains[rtype] || []).filter((c) => c.key !== 'pending_category_head' || hasHeadStep).map((c) => (c.key === 'pending_category_head' ? { ...c, label: headStepLabel } : c));
  const chainEnd = { purchase: 'PO', issue: `${hoBranch} issues`, bill: 'Invoices' }[rtype];
  const headerSub = `Requester → ${chain.map((c) => c.label.replace(' approval', '').replace('HO store issue', `${hoBranch} store`)).join(' → ')} → ${chainEnd}`;

  // ───────────── one-page layout: 1 What · 2 Category · 3 Items / Bill · 4 Details · Total ─────────────
  const allItems = useMemo(() => Object.values(catalogue).flat(), [catalogue]);
  const hits = useMemo(() => {
    const q = itemQuery.trim().toLowerCase();
    if (q.length < 2) return [];
    return allItems.filter((it) => `${it.name} ${it.code}`.toLowerCase().includes(q)).slice(0, 12);
  }, [itemQuery, allItems]);
  const qtyOf = (itemId: string) => Number(lines.find((l) => l.item_id === itemId)?.qty || 0);
  const bump = (it: CatalogueItem, d: number) => setLines((ls) => {
    const i = ls.findIndex((l) => l.item_id === it.item_id);
    if (i >= 0) {
      const q = Math.max(0, (Number(ls[i].qty) || 0) + d);
      if (q === 0) { const rest = ls.filter((_, j) => j !== i); return rest.length ? rest : [blankLine()]; }
      return ls.map((l, j) => (j === i ? { ...l, qty: String(q) } : l));
    }
    if (d <= 0) return ls;
    const line: Line = { description: it.name, qty: '1', unit: it.unit || 'pcs', price: it.default_price ? String(it.default_price) : '', item_id: it.item_id, ornament_type: guessOrnament(it.name, orn.types) };
    const blank = ls.findIndex((l) => !l.description.trim());
    if (blank >= 0) return ls.map((l, j) => (j === blank ? line : l));
    if (ls.length >= MAX_LINES) { setError(`A request can have at most ${MAX_LINES} items. Send this one and start another.`); return ls; }
    return [...ls, line];
  });
  const filledLines = lines.filter((l) => l.description.trim());
  const stepError = (s: number): string => {
    if (s === 0) {
      if (!branch) return 'Choose the store this request is for.';
      if (isPurchase && !supply) return 'Is it goods or a service? Pick one.';
    }
    if (s === 1 && !effectiveCategory) return 'Pick a category (or “Other”).';
    if (s === 2) {
      if (isBill) {
        if (!bill.supplier_name.trim()) return 'Who is the bill from?';
        if (!bill.bill_no.trim()) return 'Enter the bill / invoice number.';
        if (!(billAmt > 0)) return 'Enter the bill amount (incl. VAT).';
        if (bill.bill_date && toISO(bill.bill_date) === undefined) return 'Bill date must be DD/MM/YYYY.';
      } else {
        if (!filledLines.length) return 'Add at least one item: tap + on an item, or “Add something not in the list”.';
        for (const l of filledLines) if (!(Number(l.qty) > 0)) return `Quantity for “${l.description.trim()}” must be more than 0.`;
      }
    }
    if (s === 3 && toISO(neededBy) === undefined) return 'Needed-by date must be DD/MM/YYYY.';
    return '';
  };
  const submitAll = () => {   // every section is on the page: check them in order, show the first problem
    for (let i = 0; i < 4; i++) { const e = stepError(i); if (e) { setError(e); return; } }
    if (deptBud?.over && overReason.trim().length < 10) { setError(`${deptBud.headline}. Write why it is needed in "Why over budget" (10 characters at least): the Chairman approves it.`); return; }
    save(true);
  };
  const catIcon = (cid: string): any => ({ it: 'laptop-outline', stationery: 'document-text-outline', packaging: 'gift-outline', uniforms: 'shirt-outline',
    marketing: 'megaphone-outline', maintenance: 'construct-outline', cleaning: 'sparkles-outline', furniture: 'easel-outline', services: 'briefcase-outline',
    gold_stock: 'diamond-outline', diamond_stock: 'diamond-outline', other: 'ellipsis-horizontal-circle-outline' } as Record<string, string>)[cid] || 'pricetag-outline';
  const typeLabel = TYPES.find((t) => t.key === rtype)?.label || '';

  return (
    <SafeAreaView style={styles.container} testID="pr-new-screen">
      <View style={styles.header}>
        <BackButton testID="pr-new-back" />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>{tr('New request')}</Text>
          <Text style={styles.headerSub} numberOfLines={2} testID="pr-chain-note">{headerSub}</Text>
        </View>
      </View>
      {loading ? <View style={styles.centerFill}><ActivityIndicator size="large" color={Colors.primary} /></View> : (
        <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
          <ScrollView contentContainerStyle={styles.body} keyboardShouldPersistTaps="handled">

            {/* ───────── 1 · What ───────── */}
            {(
              <View testID="pr-step-what" style={styles.section}>
                <Text style={styles.stepTitle}>{tr('1. What do you need?')}</Text>
                {templates.length > 0 && !repeatOf && (
                  <View style={styles.repeatBox} testID="pr-recurring-chips">
                    <Text style={styles.repeatTitle}>Your monthly bills · {templates.length} not raised yet this month</Text>
                    <View style={styles.chips}>
                      {templates.map((t) => (
                        <TouchableOpacity key={t.template_id} style={styles.repeatChip} onPress={() => { applyTemplate(t, branches); }} testID={`pr-repeat-${t.template_id}`}>
                          <Ionicons name="repeat" size={12} color="#0F6E9E" /><Text style={styles.repeatChipTxt}>{t.supplier_name} · {money(t.amount_incl_vat)}</Text><Text style={styles.repeatChipSub}>last {t.number}</Text>
                        </TouchableOpacity>
                      ))}
                    </View>
                    <Text style={styles.repeatHint}>One tap fills supplier, amount, category and department — then add this month's bill number, date and the bill.</Text>
                  </View>
                )}
                {!!repeatOf && (
                  <View style={styles.reviewBox} testID="pr-repeat-note">
                    <Ionicons name="repeat" size={14} color="#1E40AF" />
                    <Text style={styles.reviewTxt}>Repeating <Text style={{ fontWeight: '800' }}>{repeatOf.number}</Text> ({repeatOf.supplier_name}, {money(repeatOf.amount_incl_vat)}).</Text>
                  </View>
                )}
                <View style={styles.bigCards}>
                  {TYPES.map((t) => (
                    <TouchableOpacity key={t.key} style={[styles.bigCard, rtype === t.key && styles.bigCardOn]} onPress={() => setRtype(t.key)} testID={`pr-type-${t.key}`}
                      accessibilityRole="radio" accessibilityState={{ selected: rtype === t.key }}>
                      <View style={[styles.bigIcon, rtype === t.key && { backgroundColor: Colors.primary }]}><Ionicons name={t.icon} size={22} color={rtype === t.key ? '#fff' : Colors.primary} /></View>
                      <View style={{ flex: 1 }}>
                        <Text style={[styles.bigLbl, rtype === t.key && { color: Colors.primary }]}>{tr(t.label)}</Text>
                        <Text style={styles.bigHint}>{t.hint}</Text>
                      </View>
                      <Ionicons name={rtype === t.key ? 'radio-button-on' : 'radio-button-off'} size={20} color={rtype === t.key ? Colors.primary : '#C9B8BE'} />
                    </TouchableOpacity>
                  ))}
                </View>
                {isPurchase && (
                  <>
                    <Text style={styles.label}>{tr('Goods or a service?')}</Text>
                    <View style={styles.twoCol} testID="pr-supply-kind">
                      {([['goods', 'Goods', 'cube-outline', 'Delivered items, go into stock'], ['service', 'Service', 'construct-outline', 'Repair, insurance, subscription…']] as const).map(([k, lbl, icon, hint]) => (
                        <TouchableOpacity key={k} style={[styles.halfCard, supply === k && styles.bigCardOn]} onPress={() => setSupply(k)} testID={`pr-supply-${k}`}>
                          <Ionicons name={icon} size={20} color={supply === k ? Colors.primary : Colors.textSecondary} />
                          <Text style={[styles.bigLbl, supply === k && { color: Colors.primary }]}>{tr(lbl)}</Text>
                          <Text style={styles.bigHint}>{hint}</Text>
                        </TouchableOpacity>
                      ))}
                    </View>
                  </>
                )}
                <Text style={styles.label}>{tr(rtype === 'issue' ? 'Issue to store' : 'For store')}</Text>
                {branches.length === 1 ? <Text style={styles.storeOne} testID={`pr-branch-${branches[0]}`}>{branches[0]}</Text> : (
                  <View style={styles.chips}>
                    {branches.map((b) => (
                      <TouchableOpacity key={b} style={[styles.chip, branch === b && styles.chipOn]} onPress={() => setBranch(b)} testID={`pr-branch-${b}`}>
                        <Text style={[styles.chipTxt, branch === b && styles.chipTxtOn]}>{b}</Text>
                      </TouchableOpacity>
                    ))}
                    {!branches.length && <Text style={styles.muted}>No store is linked to your account — ask HR to set your branch.</Text>}
                  </View>
                )}
              </View>
            )}

            {/* ───────── 2 · Category ───────── */}
            {(
              <View testID="pr-step-category" style={styles.section}>
                <Text style={styles.stepTitle}>{tr('2. Pick a category')}</Text>
                {!isBill && (
                  <>
                    <View style={styles.search}>
                      <Ionicons name="search" size={17} color="#9A8A90" />
                      <TextInput style={styles.searchIn} value={itemQuery} onChangeText={setItemQuery} placeholder="Or search an item, e.g. mouse, gift box, invoice roll" placeholderTextColor="#9CA3AF" testID="pr-item-search" />
                      {!!itemQuery && <TouchableOpacity onPress={() => setItemQuery('')} accessibilityLabel="Clear search"><Ionicons name="close-circle" size={17} color="#9A8A90" /></TouchableOpacity>}
                    </View>
                    {hits.length > 0 && (
                      <View style={styles.hitBox} testID="pr-item-hits">
                        {hits.map((it) => {
                          const c = categories.find((x) => x.category_id === it.category);
                          return (
                            <TouchableOpacity key={it.item_id} style={styles.hitRow} testID={`pr-hit-${it.code}`}
                              onPress={() => { setCategoryId(it.category); if (!qtyOf(it.item_id)) bump(it, 1); setItemQuery(''); setError(''); }}>
                              <Ionicons name={catIcon(it.category)} size={16} color={Colors.primary} />
                              <Text style={styles.hitTxt} numberOfLines={1}>{it.name}</Text>
                              <Text style={styles.hitCat} numberOfLines={1}>{c?.name || it.category}</Text>
                            </TouchableOpacity>
                          );
                        })}
                      </View>
                    )}
                    {itemQuery.trim().length >= 2 && hits.length === 0 && <Text style={styles.muted}>No item called “{itemQuery.trim()}”. Pick a category below and add it as your own item.</Text>}
                  </>
                )}
                <View style={styles.tiles}>
                  {categories.map((c) => {
                    const on = effectiveCategory === c.category_id;
                    const n = (catalogue[c.category_id] || []).length;
                    return (
                      <TouchableOpacity key={c.category_id} style={[styles.tile, on && { borderColor: c.color || Colors.primary, backgroundColor: '#FDF2F5', borderWidth: 2 }]}
                        onPress={() => { setCategoryId(c.category_id); const ct = categories.find((x) => x.category_id === c.category_id); if (ct?.default_type && !params.type && lines.every((l) => !l.description.trim()) && !repeatOf) setRtype(ct.default_type as RType); setError(''); }}
                        testID={`pr-category-${c.category_id}`}>
                        <View style={[styles.tileIcon, { backgroundColor: (c.color || Colors.primary) + '22' }]}><Ionicons name={catIcon(c.category_id)} size={22} color={c.color || Colors.primary} /></View>
                        <Text style={styles.tileLbl} numberOfLines={2}>{c.name}</Text>
                        <Text style={styles.tileSub}>{n ? `${n} items` : 'Type your own'}{(c.owner_ids || []).length ? ' · has a head' : ''}</Text>
                      </TouchableOpacity>
                    );
                  })}
                </View>
                {!!suggested && !categoryId && <Text style={styles.muted} testID="pr-category-suggested">Suggested from your text: {categories.find((c) => c.category_id === suggested)?.name}</Text>}
              </View>
            )}

            {/* ───────── 3 · Items (or the bill) ───────── */}
            {(!!effectiveCategory || isBill) && (
              <View testID="pr-step-items" style={styles.section}>
                <View style={styles.crumb}>
                  <Ionicons name={catIcon(effectiveCategory)} size={16} color={Colors.primary} />
                  <Text style={styles.crumbTxt}>{category?.name || 'No category'}</Text>
                </View>
                {!!category && (category.owners || []).length > 0 && <Text style={styles.ownerNote} testID="pr-category-owner-note">Category Head {category.owners.map((o) => o.name).join(', ')} approves after the Store Head.</Text>}

                {isBill && (
                  <View style={styles.billCard} testID="pr-bill-card">
                    <View style={styles.billHead}>
                      <Text style={styles.billTitle}>Bill details</Text>
                      <View style={{ flexDirection: 'row', gap: 6 }}>
                        <TouchableOpacity style={[styles.scanBtn, scan.busy && { opacity: 0.6 }]} disabled={scan.busy} onPress={() => scanBill('photo')} testID="pr-scan-photo"><Ionicons name="camera-outline" size={14} color="#fff" /><Text style={styles.scanTxt}>Scan photo</Text></TouchableOpacity>
                        <TouchableOpacity style={[styles.scanBtn, styles.scanBtnAlt, scan.busy && { opacity: 0.6 }]} disabled={scan.busy} onPress={() => scanBill('file')} testID="pr-scan-file"><Ionicons name="document-text-outline" size={14} color="#92400E" /><Text style={[styles.scanTxt, { color: '#92400E' }]}>PDF</Text></TouchableOpacity>
                      </View>
                    </View>
                    {scan.busy ? <View style={styles.scanRow} testID="pr-scan-busy"><ActivityIndicator size="small" color="#92400E" /><Text style={styles.scanHint}>Reading supplier, bill number, date and amount…</Text></View>
                      : scan.result ? <Text style={[styles.scanHint, { color: '#065F46' }]} testID="pr-scan-done">Filled from the scan{scan.result.confidence != null ? ` (${Math.round(scan.result.confidence * 100)}% confident)` : ''} — check every value.</Text>
                      : <Text style={styles.scanHint} testID="pr-scan-hint">Snap the bill and the boxes fill themselves; the photo is attached.</Text>}
                    <Text style={styles.miniLabel}>Supplier / biller</Text>
                    <TextInput style={styles.input} value={bill.supplier_name} onChangeText={(v) => setBill({ ...bill, supplier_name: v })} placeholder="e.g. Gulf Radio FZ LLC" placeholderTextColor="#9CA3AF" testID="pr-bill-supplier" />
                    <View style={styles.lineRow}>
                      <View style={{ flex: 1 }}><Text style={styles.miniLabel}>Bill / invoice no.</Text><TextInput style={styles.input} value={bill.bill_no} onChangeText={(v) => setBill({ ...bill, bill_no: v })} placeholder="INV-1234" placeholderTextColor="#9CA3AF" testID="pr-bill-no" /></View>
                      <View style={{ flex: 1 }}><Text style={styles.miniLabel}>Bill date (DD/MM/YYYY)</Text><DateField value={toISO(bill.bill_date) || ''} onChange={(iso) => setBill({ ...bill, bill_date: iso ? isoToDisplayDate(iso) : '' })} style={styles.input} testID="pr-bill-date" placeholder="Bill date" /></View>
                    </View>
                    <Text style={styles.miniLabel}>Amount incl. VAT (AED)</Text>
                    <TextInput style={styles.input} value={bill.amount} onChangeText={(v) => setBill({ ...bill, amount: v.replace(/[^0-9.]/g, '') })} placeholder="0.00" placeholderTextColor="#9CA3AF" keyboardType="decimal-pad" testID="pr-bill-amount" />
                    <Text style={styles.miniLabel}>What is the bill for?</Text>
                    <TextInput style={styles.input} value={bill.description} onChangeText={(v) => setBill({ ...bill, description: v })} placeholder="e.g. Radio spots for the Eid promotion" placeholderTextColor="#9CA3AF" testID="pr-bill-desc" />
                    <TouchableOpacity style={styles.recurringRow} onPress={() => setRecurring((v) => !v)} testID="pr-recurring" accessibilityRole="checkbox" accessibilityState={{ checked: recurring }}>
                      <Ionicons name={recurring ? 'checkbox' : 'square-outline'} size={20} color={recurring ? '#0F6E9E' : Colors.textSecondary} />
                      <View style={{ flex: 1 }}>
                        <Text style={styles.recurringTitle}>Repeats monthly</Text>
                        <Text style={styles.recurringSub}>Next month you get a one-tap “repeat” with supplier, amount, category and department filled in.</Text>
                      </View>
                    </TouchableOpacity>
                  </View>
                )}

                {!isBill && (
                  <>
                    <Text style={styles.stepTitle}>{rtype === 'issue' ? `3. What should ${hoBranch} hand over?` : tr('3. Choose the items')}</Text>
                    {chips.length > 0 ? (
                      <View style={styles.itemGrid} testID="pr-catalogue-chips">
                        {chips.map((it) => {
                          const q = qtyOf(it.item_id);
                          return (
                            <View key={it.item_id} style={[styles.itemCard, q > 0 && styles.itemCardOn]} testID={`pr-chip-${it.code}`}>
                              <TouchableOpacity style={{ flex: 1 }} onPress={() => bump(it, 1)} testID={`pr-item-add-${it.code}`} accessibilityLabel={`Add ${it.name}`}>
                                <Text style={styles.itemName} numberOfLines={2}>{it.name}</Text>
                                <Text style={styles.itemSub}>{it.unit || 'pcs'}{it.default_price ? ` · about ${money(it.default_price)}` : ''}</Text>
                              </TouchableOpacity>
                              {q > 0 ? (
                                <View style={styles.stepper}>
                                  <TouchableOpacity style={styles.stepBtn} onPress={() => bump(it, -1)} testID={`pr-item-minus-${it.code}`} accessibilityLabel={`One less ${it.name}`}><Ionicons name="remove" size={18} color={Colors.primary} /></TouchableOpacity>
                                  <Text style={styles.stepQty} testID={`pr-item-qty-${it.code}`}>{q}</Text>
                                  <TouchableOpacity style={styles.stepBtn} onPress={() => bump(it, 1)} testID={`pr-item-plus-${it.code}`} accessibilityLabel={`One more ${it.name}`}><Ionicons name="add" size={18} color={Colors.primary} /></TouchableOpacity>
                                </View>
                              ) : (
                                <TouchableOpacity style={styles.addBtn} onPress={() => bump(it, 1)} testID={`pr-item-plus-${it.code}`} accessibilityLabel={`Add ${it.name}`}><Ionicons name="add" size={20} color="#fff" /></TouchableOpacity>
                              )}
                            </View>
                          );
                        })}
                      </View>
                    ) : <Text style={styles.muted}>No ready items in this category — add your own below.</Text>}
                  </>
                )}

                {/* the request's lines: your list (or the bill's optional line detail) */}
                <Text style={styles.label}>{isBill ? 'Line detail (optional)' : `Your list (${filledLines.length}/${MAX_LINES})`}</Text>
                {lines.map((l, i) => {
                  // the starting empty row stays hidden while the category has ready items; "Add something not in the list" shows it
                  if (!isBill && !l.description.trim() && !ownOpen && chips.length > 0) return null;
                  const open = !!more[i];
                  return (
                    <View key={i} style={styles.lineCard} testID={`pr-line-${i}`}>
                      <View style={styles.lineHead}>
                        <Text style={styles.lineNo}>{l.item_id ? 'From the list' : 'Your own item'}</Text>
                        <TouchableOpacity onPress={() => removeLine(i)} testID={`pr-line-remove-${i}`} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }} accessibilityLabel="Remove item">
                          <Ionicons name="trash-outline" size={16} color="#DC2626" />
                        </TouchableOpacity>
                      </View>
                      <TextInput style={styles.input} value={l.description} onChangeText={(v) => setLine(i, { description: v, item_id: null, ...(withOrnaments && !l.ornament_manual ? { ornament_type: guessOrnament(v, orn.types) || l.ornament_type || '' } : {}) })}
                        placeholder={isBill ? 'e.g. Radio spots × 20' : 'What is it? e.g. Invoice roll 80mm'} placeholderTextColor="#9CA3AF" testID={`pr-line-desc-${i}`} />
                      <View style={styles.lineRow}>
                        <View style={{ flex: 1 }}>
                          <Text style={styles.miniLabel}>{withOrnaments ? 'Pieces' : `Qty (${l.unit || 'pcs'})`}</Text>
                          <View style={styles.qtyRow}>
                            <TouchableOpacity style={styles.stepBtn} onPress={() => setLine(i, { qty: String(Math.max(1, (Number(l.qty) || 1) - 1)) })} testID={`pr-line-minus-${i}`} accessibilityLabel="One less"><Ionicons name="remove" size={16} color={Colors.primary} /></TouchableOpacity>
                            <TextInput style={[styles.input, styles.qtyIn]} value={l.qty} onChangeText={(v) => setLine(i, { qty: v.replace(/[^0-9.]/g, '') })} keyboardType="decimal-pad" testID={`pr-line-qty-${i}`} />
                            <TouchableOpacity style={styles.stepBtn} onPress={() => setLine(i, { qty: String((Number(l.qty) || 0) + 1) })} testID={`pr-line-plus-${i}`} accessibilityLabel="One more"><Ionicons name="add" size={16} color={Colors.primary} /></TouchableOpacity>
                          </View>
                        </View>
                        <View style={{ flex: 1 }}>
                          <Text style={styles.miniLabel}>{rtype === 'issue' ? 'Value / unit' : isPurchase && l.price_is_total ? `Line total (${cur})` : `Price / ${withOrnaments ? 'piece' : 'unit'} (optional${cur !== 'AED' ? `, ${cur}` : ''})`}</Text>
                          <TextInput style={styles.input} value={l.price} onChangeText={(v) => setLine(i, { price: v.replace(/[^0-9.]/g, '') })} placeholder="0.00" placeholderTextColor="#9CA3AF" keyboardType="decimal-pad" testID={`pr-line-price-${i}`} />
                        </View>
                      </View>
                      {withOrnaments && <OrnamentPick line={l} types={orn.types} onChange={(p) => setLine(i, p)} i={i} />}
                      {withWeights && <WeightInputs line={l} onChange={(p) => setLine(i, p)} i={i} />}
                      {!isBill && (
                        <TouchableOpacity onPress={() => setMore((m) => ({ ...m, [i]: !m[i] }))} testID={`pr-line-more-${i}`}>
                          <Text style={styles.link}>{open ? 'Hide details' : 'More details (brand, model, unit)'}</Text>
                        </TouchableOpacity>
                      )}
                      {open && !isBill && (
                        <>
                          <View style={styles.lineRow}>
                            <View style={{ flex: 1 }}><Text style={styles.miniLabel}>Brand</Text><TextInput style={styles.input} value={l.brand || ''} onChangeText={(v) => setLine(i, { brand: v })} placeholder="e.g. Dell" placeholderTextColor="#9CA3AF" testID={`pr-line-brand-${i}`} /></View>
                            <View style={{ flex: 1.3 }}><Text style={styles.miniLabel}>Model no.</Text><TextInput style={styles.input} value={l.model || ''} onChangeText={(v) => setLine(i, { model: v })} placeholder="e.g. Latitude 5440" placeholderTextColor="#9CA3AF" testID={`pr-line-model-${i}`} /></View>
                          </View>
                          {!withOrnaments && (
                            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 4 }}>
                              {Array.from(new Set([l.unit, ...UNITS])).map((u) => (
                                <TouchableOpacity key={u} style={[styles.unitChip, l.unit === u && styles.unitChipOn]} onPress={() => setLine(i, { unit: u })} testID={`pr-line-unit-${i}-${u}`}>
                                  <Text style={[styles.unitTxt, l.unit === u && { color: '#fff' }]}>{u}</Text>
                                </TouchableOpacity>
                              ))}
                            </ScrollView>
                          )}
                          {isPurchase && <PriceModeToggle line={l} onChange={(p) => setLine(i, p)} testID={`pr-line-pricemode-${i}`} pieces={withOrnaments} />}
                        </>
                      )}
                      {!isBill && <DhText style={styles.lineTotal} testID={`pr-line-total-${i}`} text={isPurchase && l.price_is_total ? `≈ ${money(Number(l.qty) > 0 ? amt(l) / Number(l.qty) : 0, cur)} per ${withOrnaments ? 'piece' : l.unit || 'unit'}` : money(amt(l), cur)} />}
                    </View>
                  );
                })}
                {!isBill && <DuplicateRequestWarning texts={lines.map((l) => l.description)} />}
                {lines.length < MAX_LINES && (
                  <TouchableOpacity style={styles.addOwn} onPress={() => { setOwnOpen(true); setLines((ls) => { const b = ls.findIndex((l) => !l.description.trim()); return b >= 0 ? ls : [...ls, blankLine()]; }); }} testID="pr-add-line">
                    <Ionicons name="add-circle-outline" size={18} color={Colors.primary} />
                    <Text style={styles.addLineTxt}>{isBill ? 'Add a line' : tr('Add something not in the list')}</Text>
                  </TouchableOpacity>
                )}
                {!isBill && filledLines.length > 0 && <View style={styles.totalRow}><Text style={styles.totalLbl}>{tr('Estimated total')}</Text><DhText style={styles.totalVal} text={money(total, cur)} /></View>}
              </View>
            )}

            {/* ───────── 4 · Details ───────── */}
            {(
              <View testID="pr-step-details" style={styles.section}>
                <Text style={styles.stepTitle}>{tr('4. Details')}</Text>
                <Text style={styles.label}>{tr('How urgent?')}</Text>
                <View style={styles.chips}>
                  {PRIORITIES.map((p) => (
                    <TouchableOpacity key={p.key} style={[styles.chip, priority === p.key && { backgroundColor: p.color, borderColor: p.color }]} onPress={() => setPriority(p.key)} testID={`pr-priority-${p.key}`}>
                      <Text style={[styles.chipTxt, priority === p.key && styles.chipTxtOn]}>{tr(p.label)}</Text>
                    </TouchableOpacity>
                  ))}
                </View>
                <Text style={styles.label}>{tr('Needed by')} <Text style={styles.optional}>(optional, DD/MM/YYYY)</Text></Text>
                <DateField value={toISO(neededBy) || ''} onChange={(iso) => setNeededBy(iso ? isoToDisplayDate(iso) : '')} style={styles.input} testID="pr-needed-by" placeholder="Needed by" />
                <Text style={styles.label}>{tr('Why is it needed?')} <Text style={styles.optional}>(optional)</Text></Text>
                <TextInput style={[styles.input, { minHeight: 70, textAlignVertical: 'top' }]} multiline value={justification} onChangeText={setJustification} placeholder="A short reason for the approvers" placeholderTextColor="#9CA3AF" testID="pr-justification" />
                <Text style={styles.label}>{tr('Attachments')} <Text style={styles.optional}>({files.length}/{MAX_FILES}{isBill ? ' — attach the bill' : ', optional — a quote, a photo'})</Text></Text>
                <View style={styles.chips}>
                  <TouchableOpacity style={styles.attachBtn} onPress={pickPhoto} disabled={files.length >= MAX_FILES} testID="pr-attach-photo"><Ionicons name="image-outline" size={15} color={Colors.primary} /><Text style={styles.attachTxt}>Photo</Text></TouchableOpacity>
                  <TouchableOpacity style={styles.attachBtn} onPress={pickDocument} disabled={files.length >= MAX_FILES} testID="pr-attach-file"><Ionicons name="document-attach-outline" size={15} color={Colors.primary} /><Text style={styles.attachTxt}>PDF / file</Text></TouchableOpacity>
                </View>
                {files.length > 0 && (
                  <View style={[styles.chips, { marginTop: 8 }]}>
                    {files.map((f) => (
                      <View key={f.file_id} style={styles.fileChip} testID={`pr-file-${f.file_id}`}>
                        {f.uploading ? <ActivityIndicator size="small" color={Colors.primary} /> : <Ionicons name={/\.(jpe?g|png|webp|heic|heif)$/i.test(f.name) ? 'image' : 'document-text'} size={13} color={Colors.textSecondary} />}
                        <Text style={styles.fileTxt} numberOfLines={1}>{f.name}</Text>
                        {isBill && !f.uploading && /\.(pdf|jpe?g|png|webp)$/i.test(f.name) && (
                          <TouchableOpacity onPress={() => scanExisting(f)} disabled={scan.busy} testID={`pr-file-scan-${f.file_id}`}><Text style={styles.fileScan}>Scan</Text></TouchableOpacity>
                        )}
                        {!f.uploading && <TouchableOpacity onPress={() => setFiles((fs) => fs.filter((x) => x.file_id !== f.file_id))} testID={`pr-file-remove-${f.file_id}`}><Ionicons name="close-circle" size={15} color="#9CA3AF" /></TouchableOpacity>}
                      </View>
                    ))}
                  </View>
                )}
                {!!stockReview && (
                  <View style={styles.reviewBox} testID="pr-stock-review">
                    <Ionicons name="cube-outline" size={14} color="#1E40AF" />
                    <Text style={styles.reviewTxt}>From Stock Turn · <Text style={{ fontWeight: '800' }}>{stockReview.category}</Text>{stockReview.status ? ` · ${stockReview.status}` : ''}{stockReview.turn != null ? ` · turn ${stockReview.turn.toFixed(2)}× vs goal ${stockReview.goal ?? '—'}×` : ''}</Text>
                  </View>
                )}
                {hitHolds.length > 0 && (
                  <View style={styles.holdBox} testID="pr-hold-warning">
                    <Ionicons name="pause-circle" size={15} color="#92400E" />
                    <View style={{ flex: 1 }}>
                      <Text style={styles.holdTitle}>Reorders on hold at {branch}</Text>
                      {hitHolds.map((h) => <Text key={h.hold_id} style={styles.holdTxt} testID={`pr-hold-${h.category}`}>• {h.category}{h.note ? ` — “${h.note}”` : ''} ({h.by_name || 'procurement'})</Text>)}
                      <Text style={styles.holdSub}>You can still submit; approvers will see this hold.</Text>
                    </View>
                  </View>
                )}
                <TouchableOpacity style={styles.moreBtn} onPress={() => setMoreOpts((v) => !v)} testID="pr-more-options">
                  <Ionicons name={moreOpts ? 'chevron-up' : 'chevron-down'} size={16} color={Colors.primary} />
                  <Text style={styles.link}>{moreOpts ? 'Fewer options' : `More options (${[!isBill && rtype !== 'issue' ? 'for whom' : '', 'department', isPurchase ? 'currency, VAT, seal' : ''].filter(Boolean).join(', ')})`}</Text>
                </TouchableOpacity>
                {moreOpts && (
                  <View>
                    {!isBill && rtype !== 'issue' && (
                      <EmployeePicker value={forEmployee} onChange={setForEmployee} label="For whom (optional)" testID="pr-for"
                        hint="The colleague the item is for — IT's setup ticket is opened in their name." />
                    )}
                    <Text style={styles.label}>For department <Text style={styles.optional}>(optional)</Text></Text>
                    <View style={styles.chips}>
                      {departments.slice(0, 10).map((d) => (
                        <TouchableOpacity key={d} style={[styles.chipSm, forDept === d && styles.chipSmOn]} onPress={() => setForDept(forDept === d ? '' : d)} testID={`pr-dept-${d.replace(/[^A-Z0-9]+/g, '-')}`}>
                          <Text style={[styles.chipSmTxt, forDept === d && { color: '#fff' }]}>{d}</Text>
                        </TouchableOpacity>
                      ))}
                    </View>
                    <TextInput style={[styles.input, { marginTop: 6 }]} value={forDept} onChangeText={(v) => setForDept(v.toUpperCase())} placeholder="Or type a department (e.g. IT, MARKETING)" placeholderTextColor="#9CA3AF" autoCapitalize="characters" testID="pr-for-department" />
                    {!!deptHead && <Text style={styles.ownerNote} testID="pr-dept-head-note">{deptHead.employee_id === myId ? `You head ${forDept} — no extra approval step.` : `Dept Head ${deptHead.name} approves ${forDept} requests after the Store Head.`}</Text>}
                    {isPurchase && (
                      <>
                        <Text style={styles.label}>Currency, VAT, payment & seal</Text>
                        <CurrencyBlock value={fx} onChange={setFx} lk={fxLk} total={grand} />
                        <SealToggle value={seal} onChange={setSeal} />
                      </>
                    )}
                  </View>
                )}
              </View>
            )}

            {/* ───────── 5 · Check & send ───────── */}
            {(
              <View testID="pr-step-review" style={styles.section}>
                <Text style={styles.stepTitle}>{tr('Total and approvals')}</Text>
                {vatAmt > 0 && <View style={[styles.totalRow, { paddingBottom: 0 }]}><Text style={styles.totalLbl}>Subtotal · VAT {vatPct}%</Text><DhText style={[styles.totalVal, { fontSize: 13 }]} testID="pr-vat-split" text={`${money(total, cur)} + ${money(vatAmt, cur)}`} /></View>}
                <View style={styles.totalRow}>
                  <Text style={styles.totalLbl}>{isBill ? 'Bill amount incl. VAT' : tr(vatAmt > 0 ? 'Total incl. VAT' : 'Estimated total')}</Text>
                  <DhText style={styles.totalVal} testID="pr-total" text={money(grand, cur)} />
                </View>
                {cur !== 'AED' && <View style={[styles.totalRow, { marginTop: 4, paddingTop: 4, borderTopWidth: 0 }]}><Text style={styles.totalLbl}>AED value</Text><DhText style={[styles.totalVal, { fontSize: 14 }]} testID="pr-total-aed" text={money(toAed(grand, cur, perAed))} /></View>}
                {!!deptBud && rtype !== 'issue' && (
                  <View style={[styles.budBox, deptBud.over ? styles.budOver : deptBud.warn ? styles.budWarn : null]} testID="pr-dept-budget">
                    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                      <Ionicons name={deptBud.over ? 'alert-circle' : 'wallet-outline'} size={16} color={deptBud.over ? '#B91C1C' : deptBud.warn ? '#B45309' : '#065F46'} />
                      <Text style={styles.budTitle}>{tr('{d} budget', { d: deptBud.department })}{deptBud.fy ? ` · ${deptBud.fy}` : ''}</Text>
                    </View>
                    {deptBud.enforced ? (
                      <>
                        <Text style={styles.budLine}>{tr('Budget {b} · used {u} · left {l}', { b: money(Number(deptBud.budget)), u: money(Number(deptBud.actual) + Number(deptBud.committed)), l: money(Number(deptBud.left)) })}</Text>
                        <Text style={styles.budLine}>{tr('This request {a} → left after {l}', { a: money(Number(deptBud.this_request)), l: money(Number(deptBud.left_after)) })}{deptBud.pct_after != null ? ` (${deptBud.pct_after}%)` : ''}</Text>
                        {Number(deptBud.in_approval) > 0 && <Text style={styles.budSub}>Other requests still waiting for approval: {money(Number(deptBud.in_approval))}</Text>}
                        <Text style={[styles.budHead, deptBud.over && { color: '#B91C1C' }]} testID="pr-dept-budget-head">{deptBud.headline}</Text>
                      </>
                    ) : <Text style={styles.budSub}>{deptBud.headline}</Text>}
                    {!forDept && <Text style={styles.budSub}>{tr('Charged to your department. To charge another department, pick it under More options.')}</Text>}
                    {deptBud.over && (
                      <>
                        <Text style={styles.label}>{tr('Why over budget?')} <Text style={styles.optional}>{tr('(the Chairman approves it)')}</Text></Text>
                        <TextInput style={[styles.input, { minHeight: 60, textAlignVertical: 'top' }]} multiline value={overReason} onChangeText={setOverReason}
                          placeholder="Why it is needed now, and why it cannot wait" placeholderTextColor="#9CA3AF" testID="pr-over-reason" />
                      </>
                    )}
                  </View>
                )}
                <View style={styles.chainBox} testID="pr-review-chain">
                  <Ionicons name="git-network-outline" size={15} color="#1E40AF" />
                  <Text style={styles.reviewTxt}>{tr('After you send it:')} {headerSub.replace(/^Requester → /, '')}{deptBud?.over ? ' ' + tr('→ Chairman (over budget)') : ''}</Text>
                </View>
              </View>
            )}

            {!!error && <View style={styles.errorBox} testID="pr-error"><Ionicons name="alert-circle" size={15} color="#B91C1C" /><Text style={styles.errorTxt}>{error}</Text></View>}
          </ScrollView>
          <View style={styles.footer}>
            <TouchableOpacity style={[styles.btnGhost, busy && { opacity: 0.6 }]} disabled={!!busy} onPress={() => save(false)} testID="pr-save-draft">
              {busy === 'draft' ? <ActivityIndicator size="small" color={Colors.primary} /> : <Text style={styles.btnGhostTxt}>{tr('Save draft')}</Text>}
            </TouchableOpacity>
            <TouchableOpacity style={[styles.btnPrimary, busy && { opacity: 0.6 }]} disabled={!!busy} onPress={submitAll} testID="pr-submit">
              {busy === 'submit' ? <ActivityIndicator size="small" color="#fff" /> : (<><Ionicons name="send" size={14} color="#fff" /><Text style={styles.btnPrimaryTxt}>{tr('Submit')}</Text></>)}
            </TouchableOpacity>
          </View>
        </KeyboardAvoidingView>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  budBox: { borderWidth: 1, borderColor: '#A7F3D0', backgroundColor: '#ECFDF5', borderRadius: 12, padding: 12, marginTop: 12, gap: 3 },
  budWarn: { borderColor: '#FCD34D', backgroundColor: '#FFFBEB' }, budOver: { borderColor: '#FCA5A5', backgroundColor: '#FEF2F2' },
  budTitle: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary }, budLine: { fontSize: 13, color: Colors.textPrimary },
  budSub: { fontSize: 12, color: Colors.textSecondary }, budHead: { fontSize: 12.5, fontWeight: '700', color: '#065F46', marginTop: 2 },
  section: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 14, marginBottom: 14 },
  container: { flex: 1, backgroundColor: Colors.background },
  body: { padding: 14, paddingBottom: 120, width: '100%', maxWidth: 860, alignSelf: 'center' },
  stepBar: { flexDirection: 'row', paddingHorizontal: 10, paddingVertical: 10, backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border },
  stepItem: { flex: 1, alignItems: 'center', gap: 4, minHeight: 44 },
  stepDot: { width: 26, height: 26, borderRadius: 13, alignItems: 'center', justifyContent: 'center', backgroundColor: '#F1E6E9' },
  stepDotOn: { backgroundColor: Colors.primary },
  stepDotDone: { backgroundColor: '#2E7D32' },
  stepNum: { fontSize: 12, fontWeight: '800', color: Colors.textSecondary },
  stepLbl: { fontSize: 10.5, fontWeight: '700', color: Colors.textSecondary },
  stepLblOn: { color: Colors.primary, fontWeight: '800' },
  stepTitle: { fontSize: 19, fontWeight: '800', color: Colors.textPrimary, marginTop: 4, marginBottom: 10 },
  bigCards: { gap: 8 },
  bigCard: { flexDirection: 'row', alignItems: 'center', gap: 12, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground, padding: 14, minHeight: 64 },
  bigCardOn: { borderColor: Colors.primary, backgroundColor: '#FDF2F5', borderWidth: 2 },
  bigIcon: { width: 42, height: 42, borderRadius: 21, alignItems: 'center', justifyContent: 'center', backgroundColor: '#FBEFF2' },
  bigLbl: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  bigHint: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  twoCol: { flexDirection: 'row', gap: 8 },
  halfCard: { flex: 1, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground, padding: 12, gap: 4, minHeight: 88 },
  storeOne: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  search: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, paddingHorizontal: 12, minHeight: 46, marginBottom: 8 },
  searchIn: { flex: 1, fontSize: 14, color: Colors.textPrimary, paddingVertical: 10 },
  hitBox: { backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, marginBottom: 10 },
  hitRow: { flexDirection: 'row', alignItems: 'center', gap: 8, minHeight: 46, paddingHorizontal: 12, borderBottomWidth: 1, borderBottomColor: '#F3ECEE' },
  hitTxt: { flex: 1, fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  hitCat: { fontSize: 11, color: Colors.textSecondary, maxWidth: 140 },
  tiles: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  tile: { flexGrow: 1, flexBasis: 150, maxWidth: 260, minHeight: 110, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground, padding: 12, gap: 6 },
  tileIcon: { width: 40, height: 40, borderRadius: 12, alignItems: 'center', justifyContent: 'center' },
  tileLbl: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  tileSub: { fontSize: 11, color: Colors.textSecondary },
  crumb: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 4 },
  crumbTxt: { flex: 1, fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  link: { color: Colors.primary, fontWeight: '700', fontSize: 13, paddingVertical: 6 },
  itemGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 6 },
  itemCard: { flexGrow: 1, flexBasis: 160, maxWidth: 280, flexDirection: 'row', alignItems: 'center', gap: 8, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground, padding: 10, minHeight: 64 },
  itemCardOn: { borderColor: Colors.primary, backgroundColor: '#FDF2F5' },
  itemName: { fontSize: 13.5, fontWeight: '700', color: Colors.textPrimary },
  itemSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
  addBtn: { width: 36, height: 36, borderRadius: 18, backgroundColor: Colors.primary, alignItems: 'center', justifyContent: 'center' },
  stepper: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  stepBtn: { width: 34, height: 34, borderRadius: 17, borderWidth: 1, borderColor: Colors.primary, alignItems: 'center', justifyContent: 'center', backgroundColor: '#fff' },
  stepQty: { minWidth: 22, textAlign: 'center', fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  qtyRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  qtyIn: { flex: 1, textAlign: 'center', minWidth: 44 },
  addOwn: { flexDirection: 'row', alignItems: 'center', gap: 6, minHeight: 44, borderRadius: 12, borderWidth: 1, borderStyle: 'dashed', borderColor: Colors.primary, justifyContent: 'center', marginTop: 4 },
  moreBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 14, minHeight: 44 },
  sumCard: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, paddingHorizontal: 12 },
  sumRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 10, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: '#F3ECEE' },
  sumK: { width: 86, fontSize: 12, fontWeight: '700', color: Colors.textSecondary, paddingTop: 6 },
  sumV: { flex: 1, fontSize: 14, fontWeight: '700', color: Colors.textPrimary, paddingTop: 5 },
  sumItem: { flexDirection: 'row', justifyContent: 'space-between', gap: 8, paddingVertical: 4 },
  sumItemTxt: { flex: 1, fontSize: 13.5, color: Colors.textPrimary, fontWeight: '600' },
  sumItemAmt: { fontSize: 13, fontWeight: '700', color: Colors.textSecondary },
  chainBox: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#EFF6FF', borderRadius: 10, padding: 10, marginTop: 12 },
  centerFill: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 17, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  label: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.6, marginTop: 14, marginBottom: 6 },
  labelRow: { flexDirection: 'row', alignItems: 'flex-end', justifyContent: 'space-between', gap: 8 },
  optional: { textTransform: 'none', fontWeight: '600', letterSpacing: 0 },
  miniLabel: { fontSize: 10, fontWeight: '700', color: Colors.textSecondary, marginBottom: 3, marginTop: 6 },
  muted: { fontSize: 12, color: Colors.textSecondary },
  typeRow: { flexDirection: 'row', gap: 8 },
  typeCard: { flex: 1, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground, padding: 10, gap: 3 },
  typeCardOn: { borderColor: Colors.primary, backgroundColor: '#FDF2F5', borderWidth: 2 },
  typeLbl: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  typeHint: { fontSize: 10.5, color: Colors.textSecondary, lineHeight: 13 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 3, paddingHorizontal: 14, paddingVertical: 7, minHeight: 40, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary },
  chipTxtOn: { color: '#fff' },
  chipSm: { paddingHorizontal: 12, paddingVertical: 5, minHeight: 36, justifyContent: 'center', borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground },
  chipSmOn: { backgroundColor: '#1F2937', borderColor: '#1F2937' },
  chipSmTxt: { fontSize: 11, fontWeight: '700', color: Colors.textSecondary },
  suggestPill: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#ECFDF5', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 3, marginBottom: 6 },
  suggestTxt: { fontSize: 10.5, fontWeight: '700', color: '#065F46' },
  ownerNote: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 6 },
  input: { backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 11, paddingVertical: 9, fontSize: 13.5, color: Colors.textPrimary },
  billCard: { backgroundColor: '#FFFBEB', borderRadius: 12, borderWidth: 1, borderColor: '#FDE68A', padding: 10, marginTop: 14 },
  billTitle: { fontSize: 12.5, fontWeight: '800', color: '#92400E' },
  billHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  recurringRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 8, marginTop: 12, paddingTop: 10, borderTopWidth: 1, borderTopColor: '#FDE68A' },
  recurringTitle: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  recurringSub: { fontSize: 10.5, color: Colors.textSecondary, marginTop: 2, lineHeight: 14 },
  repeatBox: { backgroundColor: '#EFF6FF', borderRadius: 12, borderWidth: 1, borderColor: '#BFDBFE', padding: 10, marginBottom: 6 },
  repeatTitle: { fontSize: 11, fontWeight: '800', color: '#1E40AF', textTransform: 'uppercase', letterSpacing: 0.5, marginBottom: 6 },
  repeatChip: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingHorizontal: 10, paddingVertical: 7, borderRadius: 999, backgroundColor: '#fff', borderWidth: 1, borderColor: '#93C5FD' },
  repeatChipTxt: { fontSize: 12, fontWeight: '800', color: '#0F6E9E' },
  repeatChipSub: { fontSize: 10, color: Colors.textSecondary },
  repeatHint: { fontSize: 10.5, color: '#1E40AF', marginTop: 6 },
  scanBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#92400E', borderRadius: 999, paddingHorizontal: 10, paddingVertical: 6 },
  scanBtnAlt: { backgroundColor: '#FEF3C7', borderWidth: 1, borderColor: '#FCD34D' },
  scanTxt: { fontSize: 11.5, fontWeight: '800', color: '#fff' },
  scanRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 6 },
  scanHint: { fontSize: 11, color: '#A16207', marginTop: 6 },
  fileScan: { fontSize: 11, fontWeight: '800', color: Colors.primary },
  chipBox: { backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, padding: 10, marginBottom: 8 },
  chipBoxTitle: { fontSize: 10.5, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.5, marginBottom: 6 },
  catChip: { paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.background },
  catChipTxt: { fontSize: 12, fontWeight: '700', color: Colors.textPrimary },
  lineCard: { backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, padding: 10, marginBottom: 8, gap: 7 },
  lineHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  lineNo: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary },
  lineRow: { flexDirection: 'row', gap: 8, alignItems: 'flex-end' },
  unitChip: { paddingHorizontal: 8, paddingVertical: 8, borderRadius: 8, borderWidth: 1, borderColor: Colors.border },
  unitChipOn: { backgroundColor: '#0F6E9E', borderColor: '#0F6E9E' },
  unitTxt: { fontSize: 11.5, fontWeight: '700', color: Colors.textPrimary },
  lineTotal: { alignSelf: 'flex-end', fontSize: 11.5, fontWeight: '700', color: Colors.textSecondary, fontVariant: ['tabular-nums'] },
  addLine: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingVertical: 8 },
  addLineTxt: { fontSize: 12.5, fontWeight: '700', color: Colors.primary },
  attachBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 14, paddingVertical: 8, minHeight: 42, borderRadius: 10, borderWidth: 1, borderColor: Colors.primary, backgroundColor: Colors.cardBackground },
  attachTxt: { fontSize: 12.5, fontWeight: '700', color: Colors.primary },
  fileChip: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, maxWidth: '100%' },
  fileTxt: { fontSize: 11.5, fontWeight: '600', color: Colors.textPrimary, maxWidth: 180 },
  totalRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 16, paddingTop: 12, borderTopWidth: 1, borderTopColor: Colors.border },
  totalLbl: { fontSize: 12.5, color: Colors.textSecondary, fontWeight: '600' },
  totalVal: { fontSize: 18, fontWeight: '900', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  errorBox: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#FEF2F2', borderRadius: 10, padding: 10, marginTop: 12 },
  reviewBox: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#EFF6FF', borderRadius: 10, padding: 9, marginTop: 12 },
  reviewTxt: { flex: 1, fontSize: 12, color: '#1E40AF' },
  holdBox: { flexDirection: 'row', alignItems: 'flex-start', gap: 8, backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 10, padding: 10, marginTop: 10 },
  holdTitle: { fontSize: 12.5, fontWeight: '800', color: '#92400E' },
  holdTxt: { fontSize: 12, color: '#78350F', marginTop: 2 },
  holdSub: { fontSize: 11, color: '#A16207', marginTop: 4 },
  holdHint: { fontSize: 11, color: '#A16207', marginTop: 8 },
  errorTxt: { flex: 1, fontSize: 12.5, color: '#B91C1C', fontWeight: '600' },
  footer: { flexDirection: 'row', gap: 10, padding: 12, borderTopWidth: 1, borderTopColor: Colors.border, backgroundColor: Colors.cardBackground },
  btnGhost: { flex: 1, borderRadius: 12, borderWidth: 1, borderColor: Colors.primary, paddingVertical: 12, alignItems: 'center', justifyContent: 'center' },
  btnGhostTxt: { fontSize: 13.5, fontWeight: '800', color: Colors.primary },
  btnPrimary: { flex: 1.4, flexDirection: 'row', gap: 6, borderRadius: 12, backgroundColor: Colors.primary, paddingVertical: 12, alignItems: 'center', justifyContent: 'center' },
  btnPrimaryTxt: { fontSize: 13.5, fontWeight: '800', color: '#fff' },
});
