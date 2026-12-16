import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, useWindowDimensions } from 'react-native';
import Colors from '../../constants/Colors';
import { openAuthedUrl } from '../../services/api';
import { Report, ReportRow, workApi, errText, addDays, isoDay, dmy, hm } from '../../services/tasksApi';

type Preset = '7' | '30' | 'month' | 'last_month';
const range = (p: Preset): [string, string] => {
  const t = new Date(); const today = isoDay(t);
  if (p === '7') return [addDays(today, -6), today];
  if (p === '30') return [addDays(today, -29), today];
  if (p === 'month') return [isoDay(new Date(t.getFullYear(), t.getMonth(), 1)), today];
  return [isoDay(new Date(t.getFullYear(), t.getMonth() - 1, 1)), isoDay(new Date(t.getFullYear(), t.getMonth(), 0))];
};

/** Reports: pending, overdue and completed by employee and by branch, with hours logged; Excel for people allowed to download. */
export function ReportsView({ branch, reloadKey }: { branch?: string; reloadKey: number }) {
  const { width } = useWindowDimensions();
  const wide = width >= 900;
  const [preset, setPreset] = useState<Preset>('30');
  const [data, setData] = useState<Report | null>(null);
  const [err, setErr] = useState('');
  const [from, to] = range(preset);
  const params = { date_from: from, date_to: to, branch_id: branch };
  const load = useCallback(async () => {
    try { setData(await workApi.report(params)); setErr(''); } catch (e) { setErr(errText(e, 'The report could not be loaded.')); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [from, to, branch]);
  useEffect(() => { load(); }, [load, reloadKey]);

  const cols: [keyof ReportRow, string][] = [['pending', 'Pending'], ['overdue', 'Overdue'], ['completed', 'Completed'], ['on_time_percent', 'On time'], ['minutes', 'Time']];
  const val = (r: ReportRow, k: keyof ReportRow) => (k === 'minutes' ? hm(r.minutes) : k === 'on_time_percent' ? (r.on_time_percent == null ? '—' : `${r.on_time_percent}%`) : String(r[k]));
  const table = (title: string, rows: (ReportRow & { label: string; sub?: string; key: string })[], id: string) => (
    <View style={s.tableWrap} testID={id}>
      <Text style={s.sTitle}>{title}</Text>
      <ScrollView horizontal showsHorizontalScrollIndicator={!wide} contentContainerStyle={{ minWidth: wide ? '100%' as any : 560 }}>
        <View style={{ flex: 1 }}>
          <View style={[s.tr, s.th]}><Text style={[s.tdName, s.thTxt]}>{id === 'rep-branch' ? 'Branch' : 'Employee'}</Text>{cols.map(([k, l]) => <Text key={k} style={[s.td, s.thTxt]}>{l}</Text>)}</View>
          {rows.length === 0 ? <Text style={s.muted}>No tasks in these dates.</Text> : rows.map(r => (
            <View key={r.key} style={s.tr} testID={`${id}-${r.key}`}>
              <View style={s.tdName}><Text style={s.name} numberOfLines={1}>{r.label}</Text>{r.sub ? <Text style={s.muted}>{r.sub}</Text> : null}</View>
              {cols.map(([k]) => <Text key={k} style={[s.td, k === 'overdue' && r.overdue > 0 && { color: '#C62828', fontWeight: '800' }]}>{val(r, k)}</Text>)}
            </View>
          ))}
        </View>
      </ScrollView>
    </View>
  );
  return (
    <ScrollView contentContainerStyle={s.wrap} testID="tasks-reports">
      <View style={s.chips}>
        {([['7', 'Last 7 days'], ['30', 'Last 30 days'], ['month', 'This month'], ['last_month', 'Last month']] as [Preset, string][]).map(([k, l]) => (
          <TouchableOpacity key={k} style={[s.chip, preset === k && s.chipOn]} onPress={() => setPreset(k)} testID={`rep-range-${k}`}>
            <Text style={preset === k ? s.chipOnTxt : s.chipTxt}>{l}</Text>
          </TouchableOpacity>
        ))}
      </View>
      <Text style={s.muted}>Completed and time count {dmy(from)} – {dmy(to)}. Pending and overdue are as of today{branch ? ` · ${branch}` : ''}.</Text>
      {err ? <Text style={s.err}>{err}</Text> : null}
      {!data ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 20 }} /> : (
        <>
          <View style={s.cards}>
            <Card n={String(data.totals.pending)} label="Pending" color="#C77700" />
            <Card n={String(data.totals.overdue)} label="Overdue" color="#C62828" />
            <Card n={String(data.totals.completed)} label="Completed" color="#2E7D32" />
            <Card n={data.totals.on_time_percent == null ? '—' : `${data.totals.on_time_percent}%`} label="On time" color={Colors.primary} />
            <Card n={hm(data.totals.minutes)} label="Time logged" color="#7C3AED" />
          </View>
          {data.can_export ? (
            <TouchableOpacity style={s.primary} onPress={() => openAuthedUrl(workApi.exportUrl(params))} testID="rep-export">
              <Text style={s.primaryTxt}>Download Excel</Text>
            </TouchableOpacity>
          ) : <Text style={s.muted} testID="rep-no-export">Excel download is not available for your role. You can still see the report here.</Text>}
          {table('By employee', data.by_employee.map(r => ({ ...r, key: r.employee_id, label: r.name, sub: [r.employee_id, r.branch_id].filter(Boolean).join(' · ') })), 'rep-emp')}
          {table('By branch', data.by_branch.map(r => ({ ...r, key: r.branch_id, label: r.branch_id })), 'rep-branch')}
        </>
      )}
      <View style={{ height: 80 }} />
    </ScrollView>
  );
}

const Card = ({ n, label, color }: { n: string; label: string; color: string }) => (
  <View style={s.card}><Text style={[s.cardN, { color }]}>{n}</Text><Text style={s.cardL}>{label}</Text></View>
);

const s = StyleSheet.create({
  wrap: { paddingHorizontal: 16, paddingTop: 6 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 6 },
  chip: { paddingHorizontal: 14, minHeight: 38, justifyContent: 'center', borderRadius: 19, backgroundColor: '#fff', borderWidth: 1, borderColor: '#EADDE1' },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { fontSize: 13, fontWeight: '700', color: '#7A6A70' },
  chipOnTxt: { fontSize: 13, fontWeight: '700', color: '#fff' },
  muted: { fontSize: 12, color: '#7A6A70', marginVertical: 4 },
  err: { color: '#C62828', marginVertical: 8 },
  cards: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginVertical: 10 },
  card: { flexGrow: 1, flexBasis: 120, backgroundColor: '#fff', borderRadius: 12, padding: 12, borderWidth: 1, borderColor: '#F0E4E7' },
  cardN: { fontSize: 22, fontWeight: '800' },
  cardL: { fontSize: 12, color: '#7A6A70', marginTop: 2 },
  primary: { alignSelf: 'flex-start', backgroundColor: Colors.primary, borderRadius: 10, minHeight: 44, paddingHorizontal: 16, justifyContent: 'center', marginBottom: 6 },
  primaryTxt: { color: '#fff', fontWeight: '800' },
  tableWrap: { marginTop: 12, backgroundColor: '#fff', borderRadius: 12, padding: 12, borderWidth: 1, borderColor: '#F0E4E7' },
  sTitle: { fontSize: 15, fontWeight: '800', color: Colors.deepPlum, marginBottom: 6 },
  tr: { flexDirection: 'row', alignItems: 'center', minHeight: 44, borderBottomWidth: 1, borderBottomColor: '#F3ECEE' },
  th: { minHeight: 34 },
  thTxt: { fontSize: 11.5, fontWeight: '800', color: '#9A8A90' },
  tdName: { flex: 2, minWidth: 150, paddingRight: 8 },
  td: { flex: 1, minWidth: 74, fontSize: 13, color: Colors.deepPlum, textAlign: 'right' },
  name: { fontSize: 13, fontWeight: '700', color: Colors.deepPlum },
});
