import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { HrShell } from '../../components/hr/HrShell';
import { DateField } from '../../components/DateField';
import { Card, INK, MUTED, ROSE } from '../../components/hr/charts';
import { icApi, icErr, saveBase64, pickFile, XLSX_MIME } from '../../services/icApi';
import { tr } from '../../i18n';

const FLAG: Record<string, [string, string]> = { ok: ['OK', '#2E7D32'], warn: ['80%+ used', '#F57C00'], over: ['Over budget', '#C62828'], no_budget: ['No budget', '#C62828'] };
const STATUS: Record<string, string> = { draft: 'Draft', submitted: 'Waiting for the Chairman', returned: 'Returned', approved: 'Approved' };
const nice = (v: string) => Number(v).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** Financial year and budget: the IC fills, the Chairman approves, everybody who may see it reads the report. */
export default function IcBudget() {
  const [me, setMe] = useState<any>(null);
  const [years, setYears] = useState<any[] | null>(null);
  const [fy, setFy] = useState<any>(null);
  const [rep, setRep] = useState<any>(null);
  const [tab, setTab] = useState<'budget' | 'report' | 'all'>('report');
  const [ov, setOv] = useState<any>(null);
  const [yearly, setYearly] = useState<Record<string, string>>({});
  const [open, setOpen] = useState<string>('');
  const [months, setMonths] = useState<string[]>([]);
  const [nf, setNf] = useState({ name: '', start: '', end: '' });
  const [cp, setCp] = useState({ from: '', pct: '10' });
  const [note, setNote] = useState(''); const [reason, setReason] = useState('');
  const [err, setErr] = useState(''); const [okMsg, setOkMsg] = useState(''); const [busy, setBusy] = useState(false);
  const [openDept, setOpenDept] = useState(''); const [buys, setBuys] = useState<Record<string, any[]>>({});
  const toggleDept = async (d: string) => {
    if (openDept === d) { setOpenDept(''); return; }
    setOpenDept(d);
    if (!buys[d]) { try { const r = await icApi.budgetPurchases(d, fy?.fy_id); setBuys(b => ({ ...b, [d]: r.items })); } catch (e) { setErr(icErr(e)); } }
  };

  const pick = useCallback(async (id: string) => {
    const y = await icApi.year(id); setFy(y); setRep(await icApi.report(id)); setYearly({}); setOpen('');
  }, []);
  const load = useCallback(async () => {
    try {
      setErr('');
      const a = await icApi.me(); setMe(a);
      const ys = await icApi.years(); setYears(ys);
      const cur = ys.find((y: any) => y.is_current) || ys[0];
      if (cur) await pick(fy?.fy_id || cur.fy_id); else { setFy(null); setRep(null); }
    } catch (e) { setErr(icErr(e)); }
  }, [pick, fy?.fy_id]);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const run = async (fn: () => Promise<any>, msg?: string) => {
    setBusy(true); setErr(''); setOkMsg('');
    try { const r = await fn(); if (msg) setOkMsg(msg); if (r && r.fy_id) { setFy(r); setRep(await icApi.report(r.fy_id)); setYears(await icApi.years()); } else if (r && r.fy) { setFy(r.fy); setRep(await icApi.report(r.fy.fy_id)); } return r; }
    catch (e) { setErr(icErr(e)); } finally { setBusy(false); }
  };
  const Btn = ({ t, onPress, red, ghost, id }: any) => (
    <TouchableOpacity style={[s.btn, ghost && s.ghost, red && { backgroundColor: '#C62828' }, busy && { opacity: 0.6 }]} disabled={busy} onPress={onPress} testID={id}><Text style={[s.btnTxt, ghost && { color: ROSE }]}>{t}</Text></TouchableOpacity>);
  const rows = (fy?.working || fy?.approved)?.rows || [];
  const shown = fy?.working || fy?.approved;
  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        <Text style={s.h1}>{tr("Financial year & budget")}</Text>
        <Text style={s.sub}>{tr("The Internal Controller prepares the budget of every department. The Chairman approves it. Amounts are in AED.")}</Text>
        {!!err && <Text style={s.err} testID="ic-error">{err}</Text>}
        {!!okMsg && <Text style={s.ok} testID="ic-ok">{okMsg}</Text>}
        {!years && !err && <ActivityIndicator color={ROSE} />}

        <View style={s.wrap}>{(years || []).map(y => (
          <TouchableOpacity key={y.fy_id} style={[s.chip, fy?.fy_id === y.fy_id && s.chipOn]} onPress={() => pick(y.fy_id)} testID={`ic-year-${y.fy_id}`}>
            <Text style={[s.chipTxt, fy?.fy_id === y.fy_id && { color: '#fff' }]}>{y.name}{y.is_current ? ' · current' : ''} · {STATUS[y.status]}</Text></TouchableOpacity>))}</View>

        {fy?.can_edit && (<Card style={{ marginBottom: 12, borderColor: ROSE }}>
          <Text style={s.h2}>{tr("Import budget ·")} {fy.name}</Text>
          <Text style={s.note}>{tr("Fill the Excel template (one row per department, one column per month) and import it. CSV works too. Every row is checked first; nothing is saved if a row is wrong.")}</Text>
          <View style={s.row}>
            <Btn t={tr("Import budget (Excel or CSV)")} id="ic-import-budget" onPress={async () => { try { const f = await pickFile('.xlsx,.csv'); await run(() => icApi.uploadFile(fy.fy_id, f), `${f.name}: checked and saved`); } catch (e: any) { if (e?.message) setErr(e.message); } }} />
            <Btn ghost t={tr("Download Excel template")} id="ic-template-xlsx" onPress={async () => { const t = await run(() => icApi.templateXlsx(fy.fy_id)); if (t) saveBase64(t.filename, t.content_base64, XLSX_MIME); }} />
          </View></Card>)}
        {fy && !fy.can_edit && me?.is_ic && <Text style={s.note}>{tr("To import a new budget for an approved year, start a revision (Budget tab).")}</Text>}

        {me?.is_ic && (<Card style={{ marginBottom: 12 }}><Text style={s.h2}>{tr("New financial year")}</Text>
          <View style={s.row}>
            <TextInput style={[s.in, { flex: 1, minWidth: 120 }]} placeholder={tr("Name (default FY 2027)")} value={nf.name} onChangeText={t => setNf({ ...nf, name: t })} testID="ic-new-name" />
            <DateField value={nf.start} onChange={t => setNf({ ...nf, start: t })} style={s.in} testID="ic-new-start" placeholder={tr("Start date")} />
            <DateField value={nf.end} onChange={t => setNf({ ...nf, end: t })} style={s.in} testID="ic-new-end" placeholder={tr("End date")} min={nf.start || undefined} />
            <Btn t={tr("Create")} id="ic-create" onPress={() => run(() => icApi.createYear({ name: nf.name || null, start: nf.start || null, end: nf.end || null }), 'Year created')} /></View></Card>)}

        {!fy && years && years.length === 0 && <Text style={s.note}>{tr("No financial year yet.")}</Text>}
        {fy && (<>
          <Text style={s.h2}>{fy.name} <Text style={s.note}>{fy.start} to {fy.end} · {STATUS[fy.status]}{fy.approved_version != null ? ` · approved version ${fy.approved_version === 0 ? 'original' : 'Revision ' + fy.approved_version}` : ''}</Text></Text>
          <View style={s.wrap}>{(['report', 'budget', 'all'] as const).map(k => (<TouchableOpacity key={k} style={[s.chip, tab === k && s.chipOn]} onPress={() => { setTab(k); if (k === 'all') icApi.overview().then(setOv).catch((e: any) => setErr(icErr(e))); }} testID={`ic-tab-${k}`}><Text style={[s.chipTxt, tab === k && { color: '#fff' }]}>{k === 'report' ? 'Report' : k === 'budget' ? 'Budget' : 'All budgets'}</Text></TouchableOpacity>))}</View>

          {tab === 'all' && (!ov ? <ActivityIndicator color={ROSE} /> : (<View testID="ic-all-budgets">
            <Card style={{ marginTop: 10 }}><Text style={s.h2}>{tr("Department budgets · yearly (")}{ov.fy || 'no year'})</Text>
              <Text style={s.note}>{ov.how.department}</Text>
              {ov.departments.length === 0 && <Text style={s.note}>{tr("No department budget yet.")}</Text>}
              {ov.departments.map((r: any) => (<View key={r.department} style={s.mrow}><Text style={[s.txt, { flex: 1.3, fontWeight: '700' }]}>{r.department}</Text>
                <Text style={[s.txt, { flex: 1 }]}>{tr("Budget")} {nice(r.budget)}</Text><Text style={[s.txt, { flex: 1 }]}>{tr("Used")} {nice(String(Number(r.actual) + Number(r.committed)))}</Text>
                <Text style={[s.txt, { flex: 1, color: r.flag === 'over' || r.flag === 'no_budget' ? '#C62828' : '#2E7D32', fontWeight: '800' }]}>{tr("Left")} {nice(r.remaining)}</Text></View>))}</Card>
            <Card style={{ marginTop: 10 }}><Text style={s.h2}>{tr("Category budgets · monthly (")}{ov.month})</Text>
              <Text style={s.note}>{ov.how.category}</Text>
              {ov.categories.length === 0 && <Text style={s.note}>{tr("No category budget set (or you see only your department).")}</Text>}
              {ov.categories.map((r: any) => (<View key={r.category} style={s.mrow}><Text style={[s.txt, { flex: 1.3, fontWeight: '700' }]}>{r.category}</Text>
                <Text style={[s.txt, { flex: 1 }]}>{tr("Budget")} {nice(r.budget)}</Text><Text style={[s.txt, { flex: 1 }]}>{tr("Spent")} {nice(r.spent)}</Text>
                <Text style={[s.txt, { flex: 1, fontWeight: '800' }]}>{tr("Left")} {nice(r.left)}</Text></View>))}</Card>
            <Text style={s.note}>{tr("One purchase counts in both: in its department's yearly budget and in its category's monthly budget.")}</Text>
          </View>))}
          {tab === 'report' && rep && (<>
            {!!rep.note && <Text style={s.warn} testID="ic-not-approved">{rep.note}</Text>}
            <View style={s.row}><Btn ghost t={tr("Excel")} id="ic-xlsx" onPress={async () => { const r = await run(() => icApi.exportReport(fy.fy_id, 'xlsx')); if (r) saveBase64(r.filename, r.content_base64, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'); }} />
              <Btn ghost t={tr("PDF")} id="ic-pdf" onPress={async () => { const r = await run(() => icApi.exportReport(fy.fy_id, 'pdf')); if (r) saveBase64(r.filename, r.content_base64, 'application/pdf'); }} /></View>
            {rep.rows.length === 0 && <Text style={s.note}>{tr("No budget and no spending yet.")}</Text>}
            {rep.rows.map((r: any) => { const [lbl, col] = FLAG[r.flag]; const used = r.pct_used ?? 0; return (
              <Card key={r.department} style={{ marginTop: 10, borderColor: r.flag === 'no_budget' || r.flag === 'over' ? '#C62828' : undefined }}>
                <TouchableOpacity onPress={() => toggleDept(r.department)} testID={`ic-dept-${r.department}`}>
                  <View style={s.row}><Text style={[s.name, { flex: 1 }]}>{r.department}</Text><Text style={[s.pill, { color: col, backgroundColor: col + '22' }]}>{tr(lbl)}</Text></View>
                  <View style={s.bar}><View style={[s.fill, { width: `${Math.min(100, used)}%`, backgroundColor: col }]} /></View>
                  <View style={s.figs}>
                    {([['Budget', r.budget], ['Actual', r.actual ?? r.spent], ['Committed', r.committed], ['In approval', r.in_approval ?? '0'], ['Left', r.remaining]] as const).map(([k, v]) => (
                      <View key={k} style={s.fig}><Text style={s.figV} testID={`ic-dept-${r.department}-${k.replace(' ', '-').toLowerCase()}`}>{nice(String(v))}</Text><Text style={s.note}>{k}</Text></View>))}
                  </View>
                  <Text style={s.note}>{r.pct_used != null ? `${r.pct_used}% used` : 'No budget'}{Number(r.over_by) > 0 ? ` · over by ${nice(r.over_by)}` : ''} · {openDept === r.department ? 'Hide' : 'Show'} the purchases</Text>
                </TouchableOpacity>
                {openDept === r.department && (
                  <View style={{ marginTop: 8 }} testID={`ic-dept-items-${r.department}`}>
                    {!buys[r.department] && <ActivityIndicator color={ROSE} />}
                    {buys[r.department]?.length === 0 && <Text style={s.note}>{tr("No purchases yet.")}</Text>}
                    {(buys[r.department] || []).map((p: any) => (
                      <View key={p.pr_id} style={s.buy}>
                        <Text style={[s.pill, { color: p.bucket === 'actual' ? '#2E7D32' : p.bucket === 'committed' ? '#1565C0' : '#8c7a80', backgroundColor: '#f4eef0' }]}>{p.bucket_label}</Text>
                        <View style={{ flex: 1 }}>
                          <Text style={s.txt}>{p.number} · {p.what || p.category}</Text>
                          <Text style={s.note}>{p.date} · {p.requested_by}{p.po_number ? ` · ${p.po_number}` : ''}{p.invoice_no ? ` · invoice ${p.invoice_no}` : ''}{p.over_budget_reason ? ` · over budget: ${p.over_budget_reason}` : ''}</Text>
                        </View>
                        <Text style={[s.txt, { fontWeight: '800' }]}>{nice(p.amount)}</Text>
                      </View>))}
                  </View>)}
              </Card>); })}
            <Text style={s.note}>{tr("Actual = invoiced. Committed = approved or PO raised (the PO amount once there is a PO). In approval = sent, not yet approved. Left = budget − actual − committed. A purchase that would go over needs a reason and the Chairman's approval.")}</Text>
            {rep.months?.length > 0 && (<Card style={{ marginTop: 12 }}><Text style={s.h2}>{tr("Month by month")}</Text>
              {rep.months.map((m: any) => (<View key={m.month} style={s.mrow}><Text style={[s.note, { width: 70 }]}>{m.month}</Text><Text style={[s.txt, { flex: 1 }]}>{tr("Budget")} {nice(m.budget)}</Text><Text style={[s.txt, { flex: 1 }]}>{tr("Spent")} {nice(m.spent)}</Text></View>))}</Card>)}
          </>)}

          {tab === 'budget' && shown && (<>
            {fy.working?.note ? <Text style={s.warn}>{tr("Chairman's note:")} {fy.working.note}</Text> : null}
            <Text style={s.note}>{fy.working ? `Working version: ${fy.working.kind === 'revision' ? 'Revision ' + fy.working.no : 'Original'} · ${STATUS[fy.working.status]}` : 'Approved budget (read only)'}{fy.working?.reason ? ` · ${fy.working.reason}` : ''}</Text>
            {rows.map((r: any) => (
              <Card key={r.department} style={{ marginTop: 10 }}>
                <View style={s.row}><Text style={[s.name, { flex: 1 }]}>{r.department}</Text><Text style={s.txt}>{nice(r.yearly)}</Text></View>
                {fy.can_edit && (<>
                  <View style={s.row}><TextInput style={[s.in, { flex: 1 }]} keyboardType="numeric" placeholder={tr("Yearly amount")} value={yearly[r.department] ?? ''} onChangeText={t => setYearly({ ...yearly, [r.department]: t })} testID={`ic-yearly-${r.department}`} />
                    <Btn t={tr("Set")} id={`ic-set-${r.department}`} onPress={() => run(() => icApi.setBudget(fy.fy_id, { department: r.department, yearly: yearly[r.department] || '0' }))} />
                    <Btn ghost t={tr("Months")} id={`ic-months-${r.department}`} onPress={() => { setOpen(open === r.department ? '' : r.department); setMonths(r.months); }} /></View>
                  {open === r.department && (<View><View style={s.wrap}>{fy.months.map((m: string, i: number) => (<View key={m} style={{ width: 96 }}><Text style={s.note}>{m}</Text>
                    <TextInput style={s.in} keyboardType="numeric" value={months[i] ?? ''} onChangeText={t => setMonths(months.map((x, j) => (j === i ? t : x)))} testID={`ic-month-${i}`} /></View>))}</View>
                    <Btn t={tr("Save months")} id="ic-save-months" onPress={() => run(() => icApi.setBudget(fy.fy_id, { department: r.department, months }))} /></View>)}
                </>)}
              </Card>))}
            <Text style={[s.h2, { marginTop: 12 }]}>{tr("Total")} {nice(shown.total)}</Text>

            {fy.can_edit && (<Card style={{ marginTop: 12 }}><Text style={s.h2}>{tr("Fill faster")}</Text>
              <Text style={s.note}>{tr("Copy last year's approved budget with a % change:")}</Text>
              <View style={s.row}><View style={s.wrap}>{(years || []).filter(y => y.fy_id !== fy.fy_id && y.approved_version != null).map(y => (<TouchableOpacity key={y.fy_id} style={[s.chip, cp.from === y.fy_id && s.chipOn]} onPress={() => setCp({ ...cp, from: y.fy_id })}><Text style={[s.chipTxt, cp.from === y.fy_id && { color: '#fff' }]}>{y.name}</Text></TouchableOpacity>))}</View></View>
              <View style={s.row}><TextInput style={[s.in, { width: 90 }]} value={cp.pct} onChangeText={t => setCp({ ...cp, pct: t })} testID="ic-copy-pct" /><Text style={s.note}>{tr("% change")}</Text>
                <Btn t={tr("Copy approved budget")} id="ic-copy" onPress={() => run(() => icApi.copy(fy.fy_id, cp.from, cp.pct), 'Copied')} /></View></Card>)}

            {fy.can_submit && <Btn t={tr("Send to the Chairman")} id="ic-submit" onPress={() => run(() => icApi.submit(fy.fy_id), 'Sent to the Chairman')} />}
            {fy.can_decide && (<Card style={{ marginTop: 12 }}><Text style={s.h2}>{tr("Chairman decision")}</Text><TextInput style={s.in} placeholder={tr("Note (required to return)")} value={note} onChangeText={setNote} testID="ic-note" />
              <View style={s.row}><Btn t={tr("Approve")} id="ic-approve" onPress={() => run(() => icApi.decide(fy.fy_id, true, note), 'Approved')} /><Btn red t={tr("Return")} id="ic-return" onPress={() => run(() => icApi.decide(fy.fy_id, false, note), 'Returned')} /></View></Card>)}
            {fy.can_revise && (<Card style={{ marginTop: 12 }}><Text style={s.h2}>{tr("Update the approved budget")}</Text><TextInput style={s.in} placeholder={tr("Why is it revised?")} value={reason} onChangeText={setReason} testID="ic-reason" />
              <Btn t={tr("Start a revision")} id="ic-revise" onPress={() => run(() => icApi.revise(fy.fy_id, reason), 'Revision started')} /></Card>)}
            {fy.history?.length > 0 && (<Card style={{ marginTop: 12 }}><Text style={s.h2}>{tr("History")}</Text>{fy.history.map((h: any, i: number) => <Text key={i} style={s.note}>{h.at?.slice(0, 16).replace('T', ' ')} · {h.by_name} · {h.action}{h.note ? ` · ${h.note}` : ''}</Text>)}</Card>)}
          </>)}
        </>)}
      </ScrollView>
    </HrShell>
  );
}
const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 100, maxWidth: 900, width: '100%', alignSelf: 'center' }, h1: { fontSize: 24, fontWeight: '800', color: INK }, sub: { color: MUTED, marginTop: 3, marginBottom: 14 }, h2: { fontSize: 16, fontWeight: '800', color: INK, marginBottom: 8 },
  row: { flexDirection: 'row', gap: 10, alignItems: 'center', marginTop: 8, flexWrap: 'wrap' }, wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 8 }, mrow: { flexDirection: 'row', gap: 8, paddingVertical: 3 },
  in: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 10, color: INK, backgroundColor: '#fff' }, name: { fontSize: 15, fontWeight: '800', color: INK }, txt: { color: INK, fontSize: 13 }, note: { fontSize: 12, color: MUTED, marginTop: 3, fontWeight: '400' },
  btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 10, paddingHorizontal: 16, alignItems: 'center', marginTop: 8 }, ghost: { backgroundColor: '#fff', borderWidth: 1, borderColor: ROSE }, btnTxt: { color: '#fff', fontWeight: '800' },
  err: { color: '#C62828', fontWeight: '700', marginBottom: 10 }, ok: { color: '#2E7D32', fontWeight: '700', marginBottom: 10 }, warn: { color: '#F57C00', fontWeight: '800', marginVertical: 8 },
  chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 14, paddingVertical: 7, borderRadius: 18, borderWidth: 1, borderColor: '#e6dcdf', backgroundColor: '#fff' }, chipOn: { backgroundColor: ROSE, borderColor: ROSE }, chipTxt: { color: INK, fontSize: 13 },
  figs: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 8 }, fig: { flexGrow: 1, flexBasis: 90 }, figV: { fontSize: 14, fontWeight: '800', color: INK },
  buy: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 7, borderTopWidth: 1, borderTopColor: '#f3eaed' },
  pill: { fontSize: 11.5, fontWeight: '800', paddingHorizontal: 9, paddingVertical: 4, borderRadius: 10, overflow: 'hidden' }, bar: { height: 8, backgroundColor: '#f1e6e9', borderRadius: 4, marginTop: 8, overflow: 'hidden' }, fill: { height: 8, borderRadius: 4 },
});
