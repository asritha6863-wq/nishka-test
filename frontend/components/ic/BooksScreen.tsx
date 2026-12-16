import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator, useWindowDimensions, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { HrShell } from '../hr/HrShell';
import { Card, INK, MUTED, ROSE } from '../hr/charts';
import { DateField } from '../DateField';
import { booksApi, BookReport, icErr, pickFile, saveBase64, XLSX_MIME } from '../../services/icApi';
import { tr } from '../../i18n';

export type BooksView = 'import' | 'journal' | BookReport;
const TITLES: Record<BooksView, [string, string]> = {
  import: ['Books import', 'Import the chart of accounts and the ledger entries from your accounting software (Excel or CSV).'],
  journal: ['Journal entry', 'Accounts: pick the ledgers and post a balanced entry. It shows at once in the ledger, trial balance and reports.'],
  'trial-balance': ['Trial balance', 'Opening, movement and closing balance of every account. Debits must equal credits.'],
  ledger: ['Ledger', 'Every entry of one account with its running balance.'],
  'profit-loss': ['Profit & loss', 'Income and expenses for the period.'],
  'balance-sheet': ['Balance sheet', 'Assets, liabilities and equity as at a date.'],
  'budget-vs-actual': ['Budget vs actual', 'The approved budget of each department against expense accounts booked to that cost centre.'],
};
const num = (v: any) => Number(v || 0);
const fmt = (v: any) => { const n = num(v); const t = Math.abs(n).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); return n < 0 ? `(${t})` : t; };
const blank = (v: any) => (num(v) === 0 ? '' : fmt(v));
const drcr = (v: any) => { const n = num(v); return n === 0 ? '0.00' : `${Math.abs(n).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${n > 0 ? 'Dr' : 'Cr'}`; };
const today = () => new Date().toISOString().slice(0, 10);
const isDay = (s: string) => /^\d{4}-\d{2}-\d{2}$/.test(s);

/** Internal Control books: import + trial balance, ledger, profit & loss, balance sheet, budget vs actual. Read only (the accounting software keeps the entries). */
export function BooksScreen({ view }: { view: BooksView }) {
  const router = useRouter();
  const params = useLocalSearchParams<{ code?: string; from?: string; to?: string }>();
  const { width } = useWindowDimensions();
  const wide = width >= 900;
  const [sum, setSum] = useState<any>(null);
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState('');
  const [okMsg, setOkMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const [from, setFrom] = useState(String(params.from || ''));
  const [to, setTo] = useState(String(params.to || today()));
  const [code, setCode] = useState(String(params.code || ''));
  const [fyId, setFyId] = useState('');
  const [accounts, setAccounts] = useState<any[] | null>(null);
  const [q, setQ] = useState('');
  const [openingDate, setOpeningDate] = useState('');
  const [title, sub] = TITLES[view];

  const loadSummary = useCallback(async () => {
    try { const s = await booksApi.summary(); setSum(s); if (!from) setFrom(s.opening_date || `${new Date().getFullYear()}-01-01`); if (!openingDate) setOpeningDate(s.opening_date || `${new Date().getFullYear()}-01-01`); return s; }
    catch (e) { setErr(icErr(e)); return null; }
  }, [from, openingDate]);
  useEffect(() => { loadSummary(); }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (view === 'ledger' || view === 'journal') booksApi.accounts().then(setAccounts).catch(() => setAccounts([])); }, [view]);

  const qp = useMemo(() => {
    if (view === 'balance-sheet') return { as_at: to };
    if (view === 'budget-vs-actual') return { fy_id: fyId || undefined };
    if (view === 'ledger') return { code, from, to };
    return { from, to };
  }, [view, from, to, code, fyId]);
  const ready = view === 'import' || view === 'journal' ? false : view === 'ledger' ? !!code && isDay(from) && isDay(to) : view === 'budget-vs-actual' ? true : view === 'balance-sheet' ? isDay(to) : isDay(from) && isDay(to);
  const loadReport = useCallback(async () => {
    if (!ready || !sum) return;
    setBusy(true); setErr('');
    try { setData(await booksApi.report(view as BookReport, qp)); } catch (e) { setData(null); setErr(icErr(e)); } finally { setBusy(false); }
  }, [ready, sum, view, qp]);
  useEffect(() => { loadReport(); }, [loadReport]);

  const excel = async () => {
    try { setBusy(true); const r = await booksApi.excel(view as BookReport, qp); saveBase64(r.filename, r.content_base64, XLSX_MIME); } catch (e) { setErr(icErr(e)); } finally { setBusy(false); }
  };
  const openLedger = (c: string) => router.push({ pathname: '/ic/books/ledger', params: { code: c, from: view === 'balance-sheet' ? sum?.opening_date || from : from, to } } as any);
  const presets: [string, () => [string, string]][] = [
    ['This month', () => { const d = new Date(); return [`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`, today()]; }],
    ['This year', () => [`${new Date().getFullYear()}-01-01`, today()]],
    ['From the start', () => [sum?.opening_date || from, today()]],
  ];

  const empty = !!sum && !sum.accounts;   // no ledgers yet: reports still open (zero), with the start-up box above
  return (
    <HrShell>
      <ScrollView contentContainerStyle={[s.page, wide && { maxWidth: 1200 }]} keyboardShouldPersistTaps="handled">
        <View style={s.titleRow}>
          <View style={{ flex: 1 }}><Text style={s.h1} testID="books-title">{tr(title)}</Text><Text style={s.sub}>{tr(sub)}</Text></View>
          {view !== 'import' && view !== 'journal' && <TouchableOpacity style={[s.ghostBtn, busy && { opacity: 0.6 }]} disabled={busy || !data} onPress={excel} testID="books-excel">
            <Ionicons name="download-outline" size={16} color={ROSE} /><Text style={s.ghostTxt}>{tr("Excel")}</Text></TouchableOpacity>}
        </View>
        {!!err && <Text style={s.err} testID="books-error">{err}</Text>}
        {!!okMsg && <Text style={s.ok} testID="books-ok">{okMsg}</Text>}
        {!sum && !err && <ActivityIndicator color={ROSE} />}

        {empty && <StartBooks sum={sum} onDone={async () => { await loadSummary(); booksApi.accounts().then(setAccounts).catch(() => {}); loadReport(); }} setErr={setErr} setOk={setOkMsg} />}

        {view !== 'import' && view !== 'journal' && sum && (
          <Card style={s.card}>
            <View style={s.filters}>
              {view === 'budget-vs-actual' ? (
                <View style={s.wrap}>{(sum.years || []).map((y: any) => {
                  const on = (data?.fy?.fy_id || fyId) === y.fy_id;
                  return <TouchableOpacity key={y.fy_id} style={[s.chip, on && s.chipOn]} onPress={() => setFyId(y.fy_id)} testID={`books-fy-${y.fy_id}`}><Text style={[s.chipTxt, on && { color: '#fff' }]}>{y.name}</Text></TouchableOpacity>;
                })}{!(sum.years || []).length && <Text style={s.note}>{tr("No financial year yet (Financial year & budget).")}</Text>}</View>
              ) : (<>
                {view !== 'balance-sheet' && <DateBox label={tr("From")} value={from} onChange={setFrom} id="books-from" />}
                <DateBox label={view === 'balance-sheet' ? 'As at' : 'To'} value={to} onChange={setTo} id="books-to" />
                {view !== 'balance-sheet' && <View style={s.wrap}>{presets.map(([l, fn]) => (
                  <TouchableOpacity key={l} style={s.chip} onPress={() => { const [a, b] = fn(); setFrom(a); setTo(b); }} testID={`books-preset-${l.replace(/\s/g, '-')}`}><Text style={s.chipTxt}>{tr(l)}</Text></TouchableOpacity>))}</View>}
              </>)}
              {busy && <ActivityIndicator color={ROSE} />}
            </View>
            {view === 'ledger' && <AccountPicker accounts={accounts} q={q} setQ={setQ} code={code} onPick={(c) => { setCode(c); setQ(''); }} />}
            <Text style={s.note}>{tr("Books from")} {sum.opening_date || from} · {sum.accounts} accounts · {sum.entries} entries{sum.last_date ? ` · last entry ${sum.last_date}` : ''}</Text>
          </Card>)}

        {view === 'import' && sum && <ImportView sum={sum} reload={loadSummary} setErr={setErr} setOk={setOkMsg} openingDate={openingDate} setOpeningDate={setOpeningDate} />}
        {view === 'journal' && sum && !empty && <JournalView sum={sum} accounts={accounts} setErr={setErr} setOk={setOkMsg} reloadSummary={loadSummary} onLedger={openLedger} />}
        {view === 'trial-balance' && data?.rows && <TrialBalance d={data} wide={wide} onAccount={openLedger} />}
        {view === 'ledger' && data?.account && <Ledger d={data} wide={wide} />}
        {view === 'ledger' && !code && sum && !empty && <Text style={s.note}>{tr("Choose an account above.")}</Text>}
        {view === 'ledger' && empty && <Text style={s.note}>{tr("No ledgers yet. Set up the chart of accounts above, then choose a ledger here.")}</Text>}
        {view === 'profit-loss' && data?.income && <Statement wide={wide} onAccount={openLedger} parts={[['Income', data.income, data.total_income], ['Expenses', data.expenses, data.total_expenses]]}
          bottom={[[num(data.net_profit) >= 0 ? 'Net profit' : 'Net loss', data.net_profit, num(data.net_profit) >= 0 ? '#2E7D32' : '#C62828']]} />}
        {view === 'balance-sheet' && data?.assets && <Statement wide={wide} onAccount={openLedger}
          parts={[['Assets', data.assets, data.total_assets], ['Liabilities', data.liabilities, data.total_liabilities], ['Equity', data.equity, data.total_equity, ['Profit / loss to date', data.profit_to_date]]]}
          bottom={[['Liabilities + equity', String(num(data.total_liabilities) + num(data.total_equity)), INK],
                   num(data.difference) === 0 ? ['Balanced: assets = liabilities + equity', '', '#2E7D32'] : ['Out of balance by', data.difference, '#C62828']]} />}
        {view === 'budget-vs-actual' && data?.rows && <BudgetVsActual d={data} />}
      </ScrollView>
    </HrShell>
  );
}

function JournalView({ sum, accounts, setErr, setOk, reloadSummary, onLedger }: { sum: any; accounts: any[] | null; setErr: (s: string) => void; setOk: (s: string) => void; reloadSummary: () => Promise<any>; onLedger: (c: string) => void }) {
  type L = { code: string; debit: string; credit: string; cc: string; q: string };
  const blankL = (): L => ({ code: '', debit: '', credit: '', cc: '', q: '' });
  const [date, setDate] = useState(today());
  const [vno, setVno] = useState('');
  const [narr, setNarr] = useState('');
  const [lines, setLines] = useState<L[]>([blankL(), blankL()]);
  const [busy, setBusy] = useState(false);
  const [list, setList] = useState<any[] | null>(null);
  const loadList = useCallback(() => { booksApi.journals().then(setList).catch(() => setList([])); }, []);
  useEffect(() => { loadList(); }, [loadList]);
  const amt = (v: string) => Math.round((Number(String(v).replace(/,/g, '')) || 0) * 100);
  const tdr = lines.reduce((a, l) => a + amt(l.debit), 0), tcr = lines.reduce((a, l) => a + amt(l.credit), 0);
  const balanced = tdr > 0 && tdr === tcr;
  const name = (c: string) => (accounts || []).find(a => a.code === c)?.name || '';
  const set = (i: number, p: Partial<L>) => setLines(ls => ls.map((l, j) => (j === i ? { ...l, ...p } : l)));
  const post = async () => {
    setErr(''); setOk(''); setBusy(true);
    try {
      const r = await booksApi.postJournal({ date, voucher_no: vno, narration: narr, lines: lines.filter(l => l.code || l.debit || l.credit).map(l => ({ code: l.code, debit: l.debit || '0', credit: l.credit || '0', cost_centre: l.cc })) });
      setOk(`${r.voucher_no} posted on ${r.date}: ${fmt(r.total)} (${r.lines} lines).`);
      setVno(''); setNarr(''); setLines([blankL(), blankL()]); loadList(); reloadSummary();
    } catch (e) { setErr(icErr(e)); } finally { setBusy(false); }
  };
  if (!sum.can_journal) return <Card style={s.card}><Text style={s.note}>{tr("Only Accounts (Finance), the Internal Controller or the Admin can post journal entries. You can read the list below.")}</Text></Card>;
  return (<>
    <Card style={s.card}>
      <Text style={s.h2}>{tr("New journal entry")}</Text>
      {!!sum.closed_until && <Text style={s.note} testID="jv-closed">{tr("Books are closed up to")} {sum.closed_until}. {tr('Entries must be dated after that.')}</Text>}
      <View style={s.row}>
        <View style={{ gap: 3 }}><Text style={s.lbl}>{tr("Date")}</Text><DateField value={date} onChange={setDate} style={s.in} testID="jv-date" max={today()} min={sum.closed_until ? nextDay(sum.closed_until) : sum.opening_date} placeholder={tr("Journal date")} /></View>
        <View style={{ gap: 3 }}><Text style={s.lbl}>{tr("Voucher no. (optional)")}</Text><TextInput style={[s.in, { width: 150 }]} value={vno} onChangeText={setVno} placeholder={tr("auto: JV-2026-0001")} testID="jv-no" /></View>
        <View style={{ gap: 3, flex: 1, minWidth: 220 }}><Text style={s.lbl}>{tr("Narration")}</Text><TextInput style={s.in} value={narr} onChangeText={setNarr} placeholder={tr("What is this entry for?")} testID="jv-narration" /></View>
      </View>
      <Text style={[s.lbl, { marginTop: 14 }]}>{tr("Lines · pick the ledger, then a debit or a credit")}</Text>
      {lines.map((l, i) => {
        const t = l.q.trim().toLowerCase();
        const hits = t ? (accounts || []).filter(a => `${a.code} ${a.name} ${a.group}`.toLowerCase().includes(t)).slice(0, 8) : [];
        return (
          <View key={i} style={s.jvLine} testID={`jv-line-${i}`}>
            <View style={{ flex: 2.2, minWidth: 200 }}>
              <TextInput style={s.in} value={l.q} onChangeText={q => set(i, { q })} placeholder={l.code ? `${l.code} · ${name(l.code)}` : tr('Search ledger (code or name)')}
                placeholderTextColor={l.code ? INK : '#a8999e'} testID={`jv-acc-${i}`} />
              {hits.map(a => (
                <TouchableOpacity key={a.code} style={s.hit} onPress={() => set(i, { code: a.code, q: '' })} testID={`jv-acc-${i}-${a.code}`}>
                  <Text style={s.code}>{a.code}</Text><Text style={[s.txt, { flex: 1 }]} numberOfLines={1}>{a.name}</Text><Text style={s.note}>{a.group || a.type}</Text>
                </TouchableOpacity>))}
            </View>
            <TextInput style={[s.in, s.amtIn]} value={l.debit} onChangeText={v => set(i, { debit: v.replace(/[^0-9.]/g, ''), credit: v ? '' : l.credit })} placeholder={tr("Debit")} keyboardType="decimal-pad" testID={`jv-dr-${i}`} />
            <TextInput style={[s.in, s.amtIn]} value={l.credit} onChangeText={v => set(i, { credit: v.replace(/[^0-9.]/g, ''), debit: v ? '' : l.debit })} placeholder={tr("Credit")} keyboardType="decimal-pad" testID={`jv-cr-${i}`} />
            <TextInput style={[s.in, { width: 110 }]} value={l.cc} onChangeText={v => set(i, { cc: v.toUpperCase() })} placeholder={tr("Dept (opt.)")} autoCapitalize="characters" testID={`jv-cc-${i}`} />
            {lines.length > 2 && <TouchableOpacity onPress={() => setLines(ls => ls.filter((_, j) => j !== i))} accessibilityLabel="Remove line" testID={`jv-rm-${i}`}><Ionicons name="trash-outline" size={18} color="#C62828" /></TouchableOpacity>}
          </View>);
      })}
      <TouchableOpacity onPress={() => setLines(ls => [...ls, blankL()])} testID="jv-add"><Text style={s.link}>{tr("+ Add a line")}</Text></TouchableOpacity>
      <View style={[s.jvTot, { backgroundColor: balanced ? '#E8F5E9' : '#FFF5F5' }]} testID="jv-totals">
        <Text style={s.txt}>{tr("Debits")} {fmt(tdr / 100)} · {tr('Credits')} {fmt(tcr / 100)}</Text>
        <Text style={{ fontWeight: '800', color: balanced ? '#2E7D32' : '#C62828' }}>{balanced ? tr('Balanced') : tdr || tcr ? `${tr('Difference')} ${fmt(Math.abs(tdr - tcr) / 100)}` : tr('Enter the amounts')}</Text>
      </View>
      <TouchableOpacity style={[s.btn, { marginTop: 12, alignSelf: 'flex-start' }, (!balanced || busy) && { opacity: 0.5 }]} disabled={!balanced || busy} onPress={post} testID="jv-post">
        {busy ? <ActivityIndicator color="#fff" /> : <Text style={s.btnTxt}>{tr("Post journal entry")}</Text>}</TouchableOpacity>
      <Text style={s.note}>{tr("A posted entry is never edited. To correct it, Reverse it below and post the right one. Department (cost centre) on an expense line counts in Budget vs actual.")}</Text>
    </Card>
    <Card style={s.card}>
      <Text style={s.h2}>{tr("Recent journal entries")}</Text>
      {!list && <ActivityIndicator color={ROSE} />}
      {list?.length === 0 && <Text style={s.note}>{tr("No journal entries yet.")}</Text>}
      {(list || []).map(j => (
        <View key={j.batch_id} style={s.batch} testID={`jv-item-${j.voucher_no}`}>
          <View style={{ flex: 1 }}>
            <Text style={[s.txt, { fontWeight: '800' }, j.reversed_by_batch && { textDecorationLine: 'line-through', color: MUTED }]}>{j.voucher_no} · {j.date} · {fmt(j.total)}</Text>
            <Text style={s.note}>{j.narration} · {j.by_name}{j.reversed_by_batch ? ` · reversed by ${j.reversed_by_name || ''}` : ''}</Text>
            {j.lines.map((l: any, k: number) => (
              <TouchableOpacity key={k} onPress={() => onLedger(l.code)}><Text style={[s.note, { color: ROSE }]}>{l.code} {l.name}{l.cost_centre ? ` (${l.cost_centre})` : ''}: {num(l.dr) ? `Dr ${fmt(l.dr)}` : `Cr ${fmt(l.cr)}`}</Text></TouchableOpacity>))}
          </View>
          {sum.can_journal && !j.reversed_by_batch && !j.reverses && (
            <TouchableOpacity style={s.undo} testID={`jv-reverse-${j.voucher_no}`} onPress={async () => {
              if (typeof window !== 'undefined' && window.confirm && !window.confirm(`Reverse ${j.voucher_no}? A new entry with debits and credits swapped is posted today.`)) return;
              try { const r = await booksApi.reverse(j.batch_id, ''); setOk(`${j.voucher_no} reversed by ${r.voucher_no}.`); loadList(); reloadSummary(); } catch (e) { setErr(icErr(e)); }
            }}><Text style={s.undoTxt}>{tr("Reverse")}</Text></TouchableOpacity>)}
        </View>))}
    </Card>
  </>);
}

const nextDay = (d: string) => { const x = new Date(d + 'T00:00:00Z'); x.setUTCDate(x.getUTCDate() + 1); return x.toISOString().slice(0, 10); };

/** Month closing (Internal Controller): nothing can be posted, imported, undone or reversed on a closed date. */
function CloseCard({ sum, go, busy }: { sum: any; go: (k: string, fn: () => Promise<string>) => void; busy: string }) {
  const y = new Date(); y.setDate(0);   // last day of the previous month
  const [until, setUntil] = useState(y.toISOString().slice(0, 10));
  const [reason, setReason] = useState('');
  return (
    <Card style={s.card}>
      <Text style={s.h2}>{tr("Month closing")}</Text>
      <Text style={s.txt} testID="books-closed-until">{sum.closed_until ? `${tr('Books are closed up to')} ${sum.closed_until}.` : tr('No period is closed yet.')}</Text>
      <Text style={s.note}>{tr("After closing, nobody can post, import, undo or reverse an entry dated on or before that day. Reopening needs a reason and is recorded.")}</Text>
      {sum.can_close && (<>
        <View style={s.row}>
          <View style={{ gap: 3 }}><Text style={s.lbl}>{tr("Close up to")}</Text><DateField value={until} onChange={setUntil} style={s.in} testID="books-close-date" placeholder={tr("Close up to")} /></View>
          <TouchableOpacity style={[s.btn, !!busy && { opacity: 0.6 }]} disabled={!!busy} testID="books-close" onPress={() => go('close', async () => { const r = await booksApi.close(until, reason); return `Books closed up to ${r.closed_until}.`; })}>
            <Text style={s.btnTxt}>{tr("Close books")}</Text></TouchableOpacity>
        </View>
        {!!sum.closed_until && (
          <View style={s.row}>
            <View style={{ gap: 3, flex: 1, minWidth: 220 }}><Text style={s.lbl}>{tr("Reason to reopen")}</Text><TextInput style={s.in} value={reason} onChangeText={setReason} placeholder={tr("e.g. late supplier invoice for November")} testID="books-reopen-reason" /></View>
            <TouchableOpacity style={[s.ghostBtn, !!busy && { opacity: 0.6 }]} disabled={!!busy} testID="books-reopen" onPress={() => go('reopen', async () => { await booksApi.close('', reason); return 'Books reopened.'; })}>
              <Text style={s.ghostTxt}>{tr("Reopen all")}</Text></TouchableOpacity>
          </View>)}
      </>)}
      {(sum.close_history || []).slice(0, 3).map((h: any, i: number) => (
        <Text key={i} style={s.note}>{String(h.at).slice(0, 16).replace('T', ' ')} · {h.by_name} {h.action} {h.to ? `up to ${h.to}` : 'all periods'}{h.reason ? ` · ${h.reason}` : ''}</Text>))}
    </Card>
  );
}

/** No ledgers yet: one tap gives the standard chart of accounts (or import your own). Shown above every report, never a redirect. */
function StartBooks({ sum, onDone, setErr, setOk }: { sum: any; onDone: () => void; setErr: (s: string) => void; setOk: (s: string) => void }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const can = sum.can_import || sum.can_journal;
  return (
    <Card style={{ ...s.card, borderColor: '#F6D28B', backgroundColor: '#FFFBF0' }}>
      <Text style={s.h2} testID="books-empty">{tr("No ledgers yet")}</Text>
      <Text style={s.txt}>{tr("The reports below show zero until the books have ledgers.")} {can ? 'Start with the standard chart of accounts (cash, bank, stock, creditors, VAT, sales, salaries, rent and more), or import your own from the accounting software.' : 'The Internal Controller or Accounts sets them up.'}</Text>
      {can && (
        <View style={s.row}>
          <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} testID="books-setup-standard" onPress={async () => {
            setBusy(true); setErr('');
            try { const r = await booksApi.setupStandard(); setOk(`${r.saved} ledgers ready (books from ${r.opening_date}). You can post journal entries now.`); onDone(); }
            catch (e) { setErr(icErr(e)); } finally { setBusy(false); }
          }}>{busy ? <ActivityIndicator color="#fff" /> : <Text style={s.btnTxt}>{tr("Use the standard chart of accounts")}</Text>}</TouchableOpacity>
          {sum.can_import && <TouchableOpacity style={s.ghostBtn} onPress={() => router.replace('/ic/books' as any)} testID="books-import-own"><Text style={s.ghostTxt}>{tr("Import my own")}</Text></TouchableOpacity>}
        </View>)}
    </Card>
  );
}

function DateBox({ label, value, onChange, id }: { label: string; value: string; onChange: (v: string) => void; id: string }) {
  return (
    <View style={{ gap: 3 }}>
      <Text style={s.lbl}>{tr(label)}</Text>
      <DateField value={value} onChange={onChange} style={s.in} testID={id} placeholder={label} />
    </View>
  );
}

function AccountPicker({ accounts, q, setQ, code, onPick }: { accounts: any[] | null; q: string; setQ: (v: string) => void; code: string; onPick: (c: string) => void }) {
  const cur = (accounts || []).find(a => a.code === code);
  const t = q.trim().toLowerCase();
  const hits = t ? (accounts || []).filter(a => `${a.code} ${a.name} ${a.group}`.toLowerCase().includes(t)).slice(0, 12) : [];
  return (
    <View style={{ marginTop: 10 }}>
      <Text style={s.lbl}>{tr("Account")}</Text>
      <View style={s.searchWrap}>
        <Ionicons name="search-outline" size={16} color={MUTED} />
        <TextInput style={[s.search, Platform.OS === 'web' ? ({ outlineStyle: 'none' } as any) : null]} value={q} onChangeText={setQ}
          placeholder={cur ? `${cur.code} · ${cur.name}` : tr('Search an account by code or name')} placeholderTextColor={cur ? INK : '#a8999e'} testID="books-account-search" />
      </View>
      {hits.map(a => (
        <TouchableOpacity key={a.code} style={s.hit} onPress={() => onPick(a.code)} testID={`books-account-${a.code}`}>
          <Text style={s.code}>{a.code}</Text><Text style={[s.txt, { flex: 1 }]} numberOfLines={1}>{a.name}</Text><Text style={s.note}>{a.group || a.type}</Text>
        </TouchableOpacity>))}
      {!accounts && <ActivityIndicator color={ROSE} />}
    </View>
  );
}

/** a simple table: header + rows, scrolls sideways on phones */
function Table({ cols, rows, wide, foot, testID }: { cols: [string, number, ('l' | 'r')?][]; rows: { cells: (string | React.ReactNode)[]; onPress?: () => void; bold?: boolean; key: string }[]; wide: boolean; foot?: (string | React.ReactNode)[]; testID?: string }) {
  const minW = cols.reduce((a, [, w]) => a + w, 0);
  const Row = ({ cells, head, bold, onPress, k }: any) => {
    const body = (
      <View style={[s.tr, head && s.th, bold && s.tfoot]}>
        {cells.map((c: any, i: number) => (
          <View key={i} style={{ flex: cols[i][1], minWidth: wide ? undefined : cols[i][1] * 1.0, paddingHorizontal: 6 }}>
            {typeof c === 'string' ? <Text style={[s.td, cols[i][2] === 'r' && { textAlign: 'right' }, (head || bold) && { fontWeight: '800' }, onPress && i < 2 && { color: ROSE }]} numberOfLines={2}>{c}</Text> : c}
          </View>))}
      </View>);
    return onPress ? <TouchableOpacity onPress={onPress} testID={k}>{body}</TouchableOpacity> : body;
  };
  const inner = (
    <View style={{ minWidth: wide ? undefined : minW }} testID={testID}>
      <Row head cells={cols.map(c => c[0])} />
      {rows.map(r => <Row key={r.key} k={r.key} cells={r.cells} bold={r.bold} onPress={r.onPress} />)}
      {foot && <Row bold cells={foot} />}
    </View>);
  return <Card style={s.card}>{wide ? inner : <ScrollView horizontal>{inner}</ScrollView>}</Card>;
}

function TrialBalance({ d, wide, onAccount }: { d: any; wide: boolean; onAccount: (c: string) => void }) {
  const t = d.totals;
  return (<>
    <View style={[s.badge, { backgroundColor: d.balanced ? '#E8F5E9' : '#FFEBEE' }]} testID="tb-balanced">
      <Ionicons name={d.balanced ? 'checkmark-circle' : 'alert-circle'} size={16} color={d.balanced ? '#2E7D32' : '#C62828'} />
      <Text style={{ color: d.balanced ? '#2E7D32' : '#C62828', fontWeight: '800' }}>{tr(d.balanced ? 'Balanced: debits equal credits' : 'Not balanced: check the imports')}</Text>
    </View>
    {d.rows.length === 0 ? <Text style={s.note}>{tr("No balances in this period.")}</Text> : (
      <Table wide={wide} testID="tb-table" cols={[['Code', 70], ['Account', 220], ['Opening Dr', 110, 'r'], ['Opening Cr', 110, 'r'], ['Debit', 110, 'r'], ['Credit', 110, 'r'], ['Closing Dr', 110, 'r'], ['Closing Cr', 110, 'r']]}
        rows={d.rows.map((r: any) => ({ key: `tb-${r.code}`, onPress: () => onAccount(r.code), cells: [r.code, r.name, blank(r.open_dr), blank(r.open_cr), blank(r.dr), blank(r.cr), blank(r.close_dr), blank(r.close_cr)] }))}
        foot={['', 'Total', fmt(t.odr), fmt(t.ocr), fmt(t.dr), fmt(t.cr), fmt(t.cdr), fmt(t.ccr)]} />)}
    <Text style={s.note}>{tr("Tap an account to open its ledger.")}</Text>
  </>);
}

function Ledger({ d, wide }: { d: any; wide: boolean }) {
  return (<>
    <Card style={s.card}><Text style={s.h2} testID="ledger-account">{d.account.code} · {d.account.name}</Text>
      <View style={s.stats}>
        <Stat label={tr("Opening")} value={drcr(d.opening)} id="ledger-opening" /><Stat label={tr("Debits")} value={fmt(d.total_dr)} /><Stat label={tr("Credits")} value={fmt(d.total_cr)} />
        <Stat label={tr("Closing")} value={drcr(d.closing)} id="ledger-closing" />
      </View></Card>
    <Table wide={wide} testID="ledger-table" cols={[['Date', 95], ['Voucher', 100], ['Narration', 240], ['Cost centre', 100], ['Debit', 110, 'r'], ['Credit', 110, 'r'], ['Balance', 130, 'r']]}
      rows={[{ key: 'op', bold: true, cells: [d.from, '', 'Opening balance', '', '', '', drcr(d.opening)] },
             ...d.rows.map((r: any, i: number) => ({ key: `lg-${i}`, cells: [r.date, r.voucher_no, r.narration || r.voucher_type, r.cost_centre, blank(r.dr), blank(r.cr), drcr(r.balance)] }))]}
      foot={[d.to, '', 'Closing balance', '', fmt(d.total_dr), fmt(d.total_cr), drcr(d.closing)]} />
    {d.truncated && <Text style={s.note}>{tr("Only the first 5,000 of")} {d.count} lines are shown. The Excel download has the same lines; pick a shorter period for the rest.</Text>}
  </>);
}

function Statement({ parts, bottom, wide, onAccount }: { parts: [string, any[], string, [string, string]?][]; bottom: [string, string, string][]; wide: boolean; onAccount: (c: string) => void }) {
  return (<>
    <View style={wide ? { flexDirection: 'row', gap: 14, alignItems: 'flex-start', flexWrap: 'wrap' } : undefined}>
      {parts.map(([title, groups, total, extra]) => (
        <Card key={title} style={wide ? { ...s.card, flex: 1, minWidth: 320 } : s.card}>
          <Text style={s.h2}>{tr(title)}</Text>
          {groups.length === 0 && !extra && <Text style={s.note}>{tr("Nothing in this section.")}</Text>}
          {groups.map((g: any) => (
            <View key={g.group} style={{ marginBottom: 10 }}>
              <Text style={s.grp}>{g.group}</Text>
              {g.accounts.map((a: any) => (
                <TouchableOpacity key={a.code} style={s.line} onPress={() => onAccount(a.code)} testID={`st-${a.code}`}>
                  <Text style={[s.txt, { flex: 1, color: ROSE }]} numberOfLines={1}>{a.name}</Text><Text style={s.amt}>{fmt(a.amount)}</Text>
                </TouchableOpacity>))}
              <View style={[s.line, s.sub2]}><Text style={[s.note, { flex: 1 }]}>{tr("Total")} {g.group}</Text><Text style={[s.amt, { fontWeight: '800' }]}>{fmt(g.total)}</Text></View>
            </View>))}
          {extra && <View style={s.line}><Text style={[s.txt, { flex: 1 }]}>{extra[0]}</Text><Text style={s.amt} testID="st-profit-to-date">{fmt(extra[1])}</Text></View>}
          <View style={[s.line, s.total]}><Text style={[s.h2, { flex: 1, marginBottom: 0 }]}>{tr("Total")} {title.toLowerCase()}</Text><Text style={[s.amt, { fontWeight: '800', fontSize: 15 }]} testID={`st-total-${title.toLowerCase()}`}>{fmt(total)}</Text></View>
        </Card>))}
    </View>
    <Card style={s.card}>{bottom.map(([l, v, c]) => (
      <View key={l} style={s.line}><Text style={[s.h2, { flex: 1, marginBottom: 0, color: c }]}>{tr(l)}</Text>{v !== '' && <Text style={[s.amt, { fontWeight: '800', fontSize: 16, color: c }]} testID={`st-bottom-${l.split(' ')[0].toLowerCase()}`}>{fmt(v)}</Text>}</View>))}</Card>
  </>);
}

function BudgetVsActual({ d }: { d: any }) {
  return (<>
    <Text style={s.note} testID="bva-basis">{d.fy.name} ({d.fy.start} to {d.fy.end}) · budget: {d.basis}</Text>
    <View style={s.stats}>
      <Stat label={tr("Budget")} value={fmt(d.total_budget)} id="bva-total-budget" /><Stat label={tr("Actual")} value={fmt(d.total_actual)} id="bva-total-actual" />
      <Stat label={tr("Left")} value={fmt(d.total_variance)} warn={num(d.total_variance) < 0} />
    </View>
    {d.rows.length === 0 && <Text style={s.note}>{tr("No budget and no expenses booked to a cost centre in this year.")}</Text>}
    {d.rows.map((r: any) => {
      const used = r.used_pct;
      const col = used == null ? '#C62828' : used > 100 ? '#C62828' : used >= 80 ? '#F57C00' : '#2E7D32';
      return (
        <Card key={r.department} style={{ ...s.card, marginBottom: 10 }}>
          <View style={{ flexDirection: 'row', alignItems: 'center' }}>
            <Text style={[s.h2, { flex: 1, marginBottom: 0 }]} testID={`bva-${r.department}`}>{r.department}</Text>
            <Text style={[s.pill, { color: col, backgroundColor: col + '22' }]}>{used == null ? 'No budget' : `${used}% used`}</Text>
          </View>
          <View style={s.bar}><View style={[s.fill, { width: `${Math.min(100, used ?? 100)}%`, backgroundColor: col }]} /></View>
          <Text style={s.note}>{tr("Budget")} {fmt(r.budget)} · Actual {fmt(r.actual)} · {num(r.variance) < 0 ? `Over by ${fmt(-num(r.variance))}` : `Left ${fmt(r.variance)}`}</Text>
        </Card>);
    })}
  </>);
}

function Stat({ label, value, warn, id }: { label: string; value: string; warn?: boolean; id?: string }) {
  return (<View style={[s.stat, warn && { borderColor: '#F5C2C2', backgroundColor: '#FFF5F5' }]}><Text style={[s.statVal, warn && { color: '#C62828' }]} testID={id}>{value}</Text><Text style={s.note}>{tr(label)}</Text></View>);
}

function ImportView({ sum, reload, setErr, setOk, openingDate, setOpeningDate }: { sum: any; reload: () => Promise<any>; setErr: (s: string) => void; setOk: (s: string) => void; openingDate: string; setOpeningDate: (s: string) => void }) {
  const [busy, setBusy] = useState('');
  const go = async (k: string, fn: () => Promise<string>) => {
    setBusy(k); setErr(''); setOk('');
    try { setOk(await fn()); await reload(); } catch (e: any) { if (e?.response) setErr(icErr(e)); else if (e?.message) setErr(e.message); } finally { setBusy(''); }
  };
  const tpl = (kind: 'accounts' | 'entries') => go(`t-${kind}`, async () => { const t = await booksApi.template(kind); saveBase64(t.filename, t.content_base64, XLSX_MIME); return 'Template downloaded.'; });
  const Btn = ({ t, k, onPress, ghost }: any) => (
    <TouchableOpacity style={[ghost ? s.ghostBtn : s.btn, !!busy && { opacity: 0.6 }]} disabled={!!busy} onPress={onPress} testID={`books-${k}`}>
      {busy === k ? <ActivityIndicator color={ghost ? ROSE : '#fff'} size="small" /> : <Text style={ghost ? s.ghostTxt : s.btnTxt}>{t}</Text>}</TouchableOpacity>);
  return (<>
    <View style={s.stats}>
      <Stat label={tr("Accounts")} value={String(sum.accounts)} id="books-n-accounts" /><Stat label={tr("Entries")} value={String(sum.entries)} id="books-n-entries" />
      <Stat label={tr("Opening date")} value={sum.opening_date || '-'} /><Stat label={tr("Last entry")} value={sum.last_date || '-'} />
    </View>
    {sum.can_import ? (<>
      <Card style={s.card}>
        <Text style={s.h2}>{tr("1. Chart of accounts")}</Text>
        <Text style={s.note}>{tr("Code, Name, Type (Asset, Liability, Equity, Income, Expense, or a Tally group like Sundry Debtors), Group and the opening balance. Import it again any time to add or update accounts.")}</Text>
        <View style={s.row}>
          <View style={{ gap: 3 }}><Text style={s.lbl}>{tr("Opening balances as at")}</Text>
            <DateField value={openingDate} onChange={setOpeningDate} style={s.in} testID="books-opening-date" placeholder={tr("Opening date")} /></View>
          <Btn t={tr("Import chart of accounts")} k="import-accounts" onPress={() => go('import-accounts', async () => {
            if (!isDay(openingDate)) throw new Error('Enter the opening date as YYYY-MM-DD.');
            const f = await pickFile(); const r = await booksApi.importAccounts(f, openingDate);
            return `${f.name}: ${r.saved} accounts saved (${r.new} new). Opening date ${r.opening_date}.`; })} />
          <Btn ghost t={tr("Template")} k="template-accounts" onPress={() => tpl('accounts')} />
        </View>
      </Card>
      <Card style={s.card}>
        <Text style={s.note} testID="books-auto-note">{tr("Purchase invoices approved by Finance and supplier payments post to the books by themselves (expense + VAT / creditors, then creditors / bank).")} {tr('Uploaded sales post once a day per store (receipts to allocate / sales). VAT and cost of sales are not in the sales file: post them by journal.')}</Text>
        <Text style={s.h2}>{tr("2. Ledger entries")}</Text>
        <Text style={s.note}>{tr("Date, Voucher No, Voucher Type, Account (code or name), Debit, Credit, Narration, Cost Centre. Each voucher must balance. A voucher already in the books is refused, so a month can be imported only once.")}</Text>
        <View style={s.row}>
          <Btn t={tr("Import ledger entries")} k="import-entries" onPress={() => go('import-entries', async () => {
            const f = await pickFile(); const r = await booksApi.importEntries(f);
            return `${f.name}: ${r.saved} lines in ${r.vouchers} vouchers saved (${r.from} to ${r.to}, total ${fmt(r.total)}).`; })} />
          <Btn ghost t={tr("Template")} k="template-entries" onPress={() => tpl('entries')} />
        </View>
      </Card>
    </>) : <Card style={s.card}><Text style={s.note}>{tr("Only the Internal Controller imports. You can open every report.")}</Text></Card>}
    <CloseCard sum={sum} go={go} busy={busy} />
    <Card style={s.card}>
      <Text style={s.h2}>{tr("Imports")}</Text>
      {(sum.batches || []).length === 0 && <Text style={s.note}>{tr("Nothing imported yet.")}</Text>}
      {(sum.batches || []).map((b: any) => (
        <View key={b.batch_id} style={s.batch} testID={`books-batch-${b.batch_id}`}>
          <Ionicons name={b.kind === 'accounts' ? 'list-outline' : 'document-text-outline'} size={18} color={b.status === 'active' ? ROSE : '#bbb'} />
          <View style={{ flex: 1 }}>
            <Text style={[s.txt, b.status !== 'active' && { textDecorationLine: 'line-through', color: MUTED }]}>{b.kind === 'accounts' ? 'Chart of accounts' : b.kind === 'purchase' ? 'From Procurement' : b.kind === 'sales' ? 'From Sales' : b.kind === 'journal' ? 'Journal entry' : 'Ledger entries'} · {b.filename || b.voucher_no || b.batch_id}</Text>
            <Text style={s.note}>{b.rows} rows{b.kind === 'entries' ? ` · ${b.from} to ${b.to} · ${fmt(b.total)}` : ''} · {b.by_name} · {String(b.at || '').slice(0, 16).replace('T', ' ')}{b.status === 'undone' ? ` · undone by ${b.undone_by_name || ''}` : ''}</Text>
          </View>
          {sum.can_import && b.kind === 'entries' && b.status === 'active' && (
            <TouchableOpacity style={s.undo} disabled={!!busy} testID={`books-undo-${b.batch_id}`} onPress={() => {
              if (typeof window !== 'undefined' && window.confirm && !window.confirm(`Undo this import? Its ${b.rows} lines leave every report. You can import the file again later.`)) return;
              go(`u-${b.batch_id}`, async () => { await booksApi.undo(b.batch_id); return 'Import undone.'; });
            }}><Text style={s.undoTxt}>{tr("Undo")}</Text></TouchableOpacity>)}
        </View>))}
    </Card>
  </>);
}

const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 100, maxWidth: 900, width: '100%', alignSelf: 'center' },
  titleRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 12, marginBottom: 12 },
  h1: { fontSize: 24, fontWeight: '800', color: INK }, sub: { color: MUTED, marginTop: 3 }, h2: { fontSize: 16, fontWeight: '800', color: INK, marginBottom: 8 },
  card: { marginBottom: 14 }, filters: { flexDirection: 'row', flexWrap: 'wrap', gap: 12, alignItems: 'flex-end' },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 }, row: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, alignItems: 'flex-end', marginTop: 10 },
  chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 12, paddingVertical: 7, borderRadius: 16, borderWidth: 1, borderColor: '#e6dcdf', backgroundColor: '#fff' }, chipOn: { backgroundColor: ROSE, borderColor: ROSE }, chipTxt: { color: INK, fontSize: 13 },
  lbl: { fontSize: 11.5, fontWeight: '800', color: MUTED, textTransform: 'uppercase', letterSpacing: 0.4 },
  in: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, color: INK, backgroundColor: '#fff' },
  searchWrap: { flexDirection: 'row', alignItems: 'center', gap: 8, borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 10, paddingHorizontal: 12, marginTop: 3, maxWidth: 520 },
  search: { flex: 1, paddingVertical: 9, fontSize: 14, color: INK },
  hit: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 8, paddingHorizontal: 6, borderBottomWidth: 1, borderBottomColor: '#f3eaed', maxWidth: 520 },
  code: { color: ROSE, fontWeight: '800', width: 70 },
  txt: { color: INK, fontSize: 13 }, note: { fontSize: 12, color: MUTED, marginTop: 4 }, link: { paddingVertical: 8, color: ROSE, fontWeight: '700', marginTop: 8 },
  err: { color: '#C62828', fontWeight: '700', marginBottom: 10 }, ok: { color: '#2E7D32', fontWeight: '700', marginBottom: 10 },
  btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 10, paddingHorizontal: 16, alignItems: 'center', minWidth: 120 }, btnTxt: { color: '#fff', fontWeight: '800' },
  ghostBtn: { flexDirection: 'row', gap: 6, alignItems: 'center', justifyContent: 'center', borderWidth: 1, borderColor: ROSE, backgroundColor: '#fff', borderRadius: 10, paddingVertical: 9, paddingHorizontal: 14 },
  ghostTxt: { color: ROSE, fontWeight: '800' },
  badge: { flexDirection: 'row', alignItems: 'center', gap: 6, alignSelf: 'flex-start', paddingHorizontal: 12, paddingVertical: 6, borderRadius: 14, marginBottom: 10 },
  tr: { flexDirection: 'row', paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: '#f3eaed', alignItems: 'center' }, th: { backgroundColor: '#FBF5F7', borderBottomColor: '#ead9de' },
  tfoot: { backgroundColor: '#FBF5F7', borderTopWidth: 1, borderTopColor: '#ead9de' }, td: { fontSize: 12.5, color: INK },
  grp: { fontSize: 12, fontWeight: '800', color: MUTED, textTransform: 'uppercase', letterSpacing: 0.4, marginBottom: 4 },
  line: { flexDirection: 'row', alignItems: 'center', paddingVertical: 5, gap: 10 }, sub2: { borderTopWidth: 1, borderTopColor: '#f3eaed' },
  total: { borderTopWidth: 2, borderTopColor: INK, marginTop: 6, paddingTop: 8 }, amt: { color: INK, fontSize: 13, minWidth: 110, textAlign: 'right' },
  stats: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, marginBottom: 14 },
  stat: { flexGrow: 1, flexBasis: 150, backgroundColor: '#fff', borderWidth: 1, borderColor: '#f0dde3', borderRadius: 12, padding: 12 }, statVal: { fontSize: 18, fontWeight: '800', color: INK },
  pill: { fontSize: 11.5, fontWeight: '800', paddingHorizontal: 9, paddingVertical: 4, borderRadius: 10, overflow: 'hidden' },
  bar: { height: 8, backgroundColor: '#f1e6e9', borderRadius: 4, marginTop: 8, overflow: 'hidden' }, fill: { height: 8, borderRadius: 4 },
  batch: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 9, borderBottomWidth: 1, borderBottomColor: '#f3eaed' },
  jvLine: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, alignItems: 'flex-start', marginTop: 8 }, amtIn: { width: 120, textAlign: 'right' },
  jvTot: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', gap: 8, marginTop: 12, padding: 10, borderRadius: 10 },
  undo: { borderWidth: 1, borderColor: '#C62828', borderRadius: 8, paddingHorizontal: 12, paddingVertical: 6 }, undoTxt: { color: '#C62828', fontWeight: '800', fontSize: 12 },
});
