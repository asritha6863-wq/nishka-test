import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, Alert, Platform, RefreshControl, useWindowDimensions } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { Series, tasksApi, PRIORITY_COLOR, errText } from '../../services/tasksApi';

const ask = (title: string, msg: string): Promise<boolean> => new Promise(res => {
  if (Platform.OS === 'web') return res(window.confirm(`${title}\n\n${msg}`));
  Alert.alert(title, msg, [{ text: 'No', style: 'cancel', onPress: () => res(false) }, { text: 'Yes', style: 'destructive', onPress: () => res(true) }]);
});
const dmy = (iso?: string | null) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : '');

/** Repeating tasks: what repeats, for whom, and the next day a task will be made. Managers can pause, resume or stop. */
export function RecurringList({ nameOf, isAdmin, reloadKey, onChanged, onNew }: {
  nameOf: (id: string) => string; isAdmin: boolean; reloadKey: number; onChanged: () => void; onNew?: () => void;
}) {
  const { width } = useWindowDimensions();
  const wide = width >= 900;
  const [rows, setRows] = useState<Series[] | null>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState('');
  const [note, setNote] = useState('');
  const load = useCallback(async () => {
    try { setRows(await tasksApi.series()); setErr(''); } catch (e) { setErr(errText(e, 'Repeating tasks could not be loaded.')); }
  }, []);
  useEffect(() => { load(); }, [load, reloadKey]);

  const act = async (key: string, fn: () => Promise<any>, done?: string) => {
    setBusy(key);
    try { await fn(); if (done) setNote(done); await load(); onChanged(); }
    catch (e) { setNote(errText(e)); }
    finally { setBusy(''); }
  };

  if (!rows && !err) return <View style={s.center}><ActivityIndicator color={Colors.primary} /></View>;
  return (
    <ScrollView contentContainerStyle={s.wrap} refreshControl={<RefreshControl refreshing={false} onRefresh={load} />} testID="tasks-repeating">
      <Text style={s.intro}>Each repeating task makes a new task on its days, due the same day. Changes here only affect tasks still to come.</Text>
      <View style={s.bar}>
        {onNew && <TouchableOpacity style={s.primary} onPress={onNew} testID="repeat-new"><Text style={s.primaryTxt}>+ New repeating task</Text></TouchableOpacity>}
        {isAdmin && (
          <TouchableOpacity style={s.ghost} disabled={!!busy} testID="repeat-run-now"
            onPress={() => act('run', async () => { const r = await tasksApi.runSeries(); setNote(`${r.tasks_made} task(s) made for today.`); })}>
            {busy === 'run' ? <ActivityIndicator color={Colors.primary} size="small" /> : <Text style={s.ghostTxt}>Make today’s tasks now</Text>}
          </TouchableOpacity>
        )}
      </View>
      {note ? <Text style={s.note} testID="repeat-note">{note}</Text> : null}
      {err ? <TouchableOpacity onPress={load} style={s.err}><Text style={s.errTxt}>{err} Tap to try again.</Text></TouchableOpacity> : null}
      {rows && rows.length === 0 && <Text style={s.empty}>No repeating tasks yet. Choose “Repeat” when you create a task.</Text>}
      <View style={wide ? s.grid : undefined}>
        {(rows || []).map(r => (
          <View key={r.series_id} style={[s.card, wide && s.cell, !r.active && { opacity: 0.7 }]} testID={`repeat-${r.series_id}`}>
            <View style={s.head}>
              <Ionicons name="repeat" size={18} color={r.active ? Colors.primary : '#9A8A90'} />
              <Text style={s.title} numberOfLines={2}>{r.title}</Text>
              <View style={[s.pill, { backgroundColor: PRIORITY_COLOR[r.priority] + '14' }]}><Text style={[s.pillTxt, { color: PRIORITY_COLOR[r.priority] }]}>{r.priority}</Text></View>
            </View>
            <Text style={s.rule} testID={`repeat-label-${r.series_id}`}>{r.label}</Text>
            <Text style={s.meta}>For {r.assignees.map(nameOf).join(', ')}{r.branch_id ? ` · ${r.branch_id}` : ''} · set up by {nameOf(r.assigned_by)}</Text>
            <Text style={[s.meta, { fontWeight: '700' }]} testID={`repeat-next-${r.series_id}`}>
              {!r.active ? 'Paused' : r.ended ? 'Ended' : r.next_date ? `Next task: ${dmy(r.next_date)}` : 'No more days'} · {r.made} made so far
            </Text>
            {(r.checklist || []).length > 0 && <Text style={s.meta}>Checklist: {(r.checklist || []).length} lines</Text>}
            {r.can_manage && (
              <View style={s.actions}>
                <TouchableOpacity style={s.ghost} disabled={!!busy} testID={`repeat-toggle-${r.series_id}`}
                  onPress={() => act(r.series_id, () => tasksApi.updateSeries(r.series_id, { active: !r.active }), r.active ? 'Paused. No new tasks will be made.' : 'Resumed.')}>
                  {busy === r.series_id ? <ActivityIndicator color={Colors.primary} size="small" /> : <Text style={s.ghostTxt}>{r.active ? 'Pause' : 'Resume'}</Text>}
                </TouchableOpacity>
                <TouchableOpacity style={[s.ghost, { borderColor: '#E7B4B4' }]} disabled={!!busy} testID={`repeat-stop-${r.series_id}`}
                  onPress={async () => { if (await ask('Stop for good?', `"${r.title}" will make no more tasks. Tasks already made stay.`)) act(`rm-${r.series_id}`, () => tasksApi.removeSeries(r.series_id), 'Stopped.'); }}>
                  <Text style={[s.ghostTxt, { color: '#C62828' }]}>Stop</Text>
                </TouchableOpacity>
              </View>
            )}
          </View>
        ))}
      </View>
      <View style={{ height: 80 }} />
    </ScrollView>
  );
}

const s = StyleSheet.create({
  center: { padding: 40, alignItems: 'center' },
  wrap: { paddingHorizontal: 16, paddingTop: 6 },
  intro: { fontSize: 13, color: '#7A6A70', marginBottom: 10 },
  bar: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 10 },
  primary: { backgroundColor: Colors.primary, borderRadius: 10, minHeight: 44, paddingHorizontal: 14, justifyContent: 'center' },
  primaryTxt: { color: '#fff', fontWeight: '800', fontSize: 14 },
  ghost: { minHeight: 44, borderWidth: 1, borderColor: Colors.primaryLighter, borderRadius: 10, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 14, backgroundColor: '#fff' },
  ghostTxt: { color: Colors.primary, fontWeight: '700', fontSize: 13 },
  note: { backgroundColor: Colors.deepPlum, color: '#fff', borderRadius: 10, padding: 10, marginBottom: 10, fontSize: 13, overflow: 'hidden' },
  err: { backgroundColor: '#FDECEC', borderRadius: 10, padding: 10, marginBottom: 10 },
  errTxt: { color: '#B71C1C', fontSize: 13 },
  empty: { color: '#7A6A70', fontSize: 14, textAlign: 'center', paddingVertical: 30 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', marginHorizontal: -5 },
  cell: { width: '48%' as any, marginHorizontal: '1%' as any },
  card: { backgroundColor: '#fff', borderRadius: 12, padding: 14, marginBottom: 10, borderWidth: 1, borderColor: '#F0E4E7' },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { flex: 1, fontSize: 15, fontWeight: '800', color: Colors.deepPlum },
  pill: { paddingHorizontal: 8, paddingVertical: 2, borderRadius: 6 },
  pillTxt: { fontSize: 11.5, fontWeight: '700', textTransform: 'capitalize' },
  rule: { fontSize: 14, color: Colors.primary, fontWeight: '700', marginTop: 6 },
  meta: { fontSize: 12, color: '#7A6A70', marginTop: 4 },
  actions: { flexDirection: 'row', gap: 8, marginTop: 10 },
});
