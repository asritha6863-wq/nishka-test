import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, Modal, Alert, Platform, useWindowDimensions } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { Timesheet, workApi, errText, addDays, isoDay, parseDay, dmy, hm } from '../../services/tasksApi';

const ask = (title: string, msg: string): Promise<boolean> => new Promise(res => {
  if (Platform.OS === 'web') return res(window.confirm(`${title}\n\n${msg}`));
  Alert.alert(title, msg, [{ text: 'No', style: 'cancel', onPress: () => res(false) }, { text: 'Yes', style: 'destructive', onPress: () => res(true) }]);
});
const monday = (d = new Date()) => { const x = new Date(d.getFullYear(), d.getMonth(), d.getDate()); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return isoDay(x); };

/** Timesheet: one week at a time, hours per day and per task. Managers pick someone from their team / branch. */
export function TimesheetView({ myId, onOpenTask, reloadKey }: { myId: string; onOpenTask: (id: string) => void; reloadKey: number }) {
  const { width } = useWindowDimensions();
  const wide = width >= 900;
  const [from, setFrom] = useState(monday());
  const [who, setWho] = useState(myId);
  const [data, setData] = useState<Timesheet | null>(null);
  const [err, setErr] = useState('');
  const [pick, setPick] = useState(false);
  const to = addDays(from, 6);
  const load = useCallback(async () => {
    try { setData(await workApi.timesheet({ employee_id: who, date_from: from, date_to: to })); setErr(''); }
    catch (e) { setErr(errText(e, 'The timesheet could not be loaded.')); }
  }, [who, from, to]);
  useEffect(() => { load(); }, [load, reloadKey]);

  const days = Array.from({ length: 7 }, (_, i) => addDays(from, i));
  const max = Math.max(60, ...days.map(d => data?.by_day[d] || 0));
  return (
    <ScrollView contentContainerStyle={s.wrap} testID="tasks-timesheet">
      <View style={s.head}>
        <TouchableOpacity style={s.nav} onPress={() => setFrom(addDays(from, -7))} testID="ts-prev" accessibilityLabel="Previous week"><Ionicons name="chevron-back" size={20} color={Colors.primary} /></TouchableOpacity>
        <Text style={s.title} testID="ts-range">{dmy(from)} – {dmy(to)}</Text>
        <TouchableOpacity style={s.nav} onPress={() => setFrom(addDays(from, 7))} testID="ts-next" accessibilityLabel="Next week"><Ionicons name="chevron-forward" size={20} color={Colors.primary} /></TouchableOpacity>
      </View>
      {data?.people && (
        <TouchableOpacity style={s.person} onPress={() => setPick(true)} testID="ts-person">
          <Ionicons name="person-circle-outline" size={18} color={Colors.primary} /><Text style={s.personTxt}>{data.name}</Text><Text style={s.chev}>▾</Text>
        </TouchableOpacity>
      )}
      {err ? <Text style={s.err}>{err}</Text> : null}
      {!data ? <ActivityIndicator color={Colors.primary} /> : (
        <>
          <Text style={s.total} testID="ts-total">{hm(data.total_minutes)} this week</Text>
          <View style={s.bars}>
            {days.map(d => {
              const m = data.by_day[d] || 0;
              return (
                <View key={d} style={s.barCol} testID={`ts-day-${d}`}>
                  <Text style={s.barVal}>{m ? (m >= 60 ? `${(m / 60).toFixed(1)}h` : `${m}m`) : ''}</Text>
                  <View style={s.barTrack}><View style={[s.barFill, { height: `${Math.round((m / max) * 100)}%` as any }]} /></View>
                  <Text style={[s.barDay, d === isoDay(new Date()) && { color: Colors.primary, fontWeight: '800' }]}>{parseDay(d).toLocaleDateString('en-GB', { weekday: 'short' })}</Text>
                </View>
              );
            })}
          </View>
          <View style={wide ? { flexDirection: 'row', gap: 16, alignItems: 'flex-start' } : undefined}>
            <View style={wide ? { flex: 1 } : undefined}>
              <Text style={s.sTitle}>By task</Text>
              {data.by_task.length === 0 ? <Text style={s.muted}>No time logged this week.</Text> : data.by_task.map(t => (
                <TouchableOpacity key={t.task_id} style={s.row} onPress={() => onOpenTask(t.task_id)} testID={`ts-task-${t.task_id}`}>
                  <Text style={s.rowT} numberOfLines={1}>{t.title || t.task_id}</Text><Text style={s.rowV}>{hm(t.minutes)}</Text>
                </TouchableOpacity>
              ))}
            </View>
            <View style={wide ? { flex: 1 } : undefined}>
              <Text style={s.sTitle}>Entries</Text>
              {data.entries.length === 0 ? <Text style={s.muted}>Start the timer on a task, or add minutes by hand on the task.</Text> : data.entries.slice().reverse().map(e => (
                <View key={e.entry_id} style={s.entry} testID={`ts-entry-${e.entry_id}`}>
                  <View style={{ flex: 1 }}>
                    <Text style={s.rowT} numberOfLines={1}>{e.task_title || e.task_id}</Text>
                    <Text style={s.muted}>{dmy(e.date)} · {e.ended_at ? hm(e.minutes) : `running · ${hm(e.minutes_now)}`} · {e.source === 'timer' ? 'timer' : 'added by hand'}{e.note ? ` · ${e.note}` : ''}</Text>
                  </View>
                  {e.employee_id === myId && e.ended_at && (
                    <TouchableOpacity style={{ padding: 8 }} testID={`ts-remove-${e.entry_id}`} accessibilityLabel="Remove time entry"
                      onPress={async () => { if (await ask('Remove this time?', `${hm(e.minutes)} on ${e.task_title || ''}`)) { try { await workApi.removeTime(e.entry_id); load(); } catch (x) { setErr(errText(x)); } } }}>
                      <Ionicons name="trash-outline" size={18} color="#9A8A90" />
                    </TouchableOpacity>
                  )}
                </View>
              ))}
            </View>
          </View>
        </>
      )}
      <Modal visible={pick} transparent animationType="fade" onRequestClose={() => setPick(false)}>
        <TouchableOpacity style={s.sheetBg} activeOpacity={1} onPress={() => setPick(false)}>
          <View style={[s.sheet, wide && s.sheetWide]}>
            <Text style={s.sTitle}>Whose timesheet?</Text>
            <ScrollView style={{ maxHeight: 420 }}>
              {(data?.people || []).map(p => (
                <TouchableOpacity key={p.employee_id} style={s.row} onPress={() => { setWho(p.employee_id); setPick(false); }} testID={`ts-person-${p.employee_id}`}>
                  <Text style={[s.rowT, p.employee_id === who && { color: Colors.primary, fontWeight: '800' }]}>{p.name} <Text style={s.muted}>#{p.employee_id}</Text></Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
          </View>
        </TouchableOpacity>
      </Modal>
      <View style={{ height: 80 }} />
    </ScrollView>
  );
}

const s = StyleSheet.create({
  wrap: { paddingHorizontal: 16, paddingTop: 6 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 8 },
  nav: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center', borderRadius: 22, backgroundColor: '#fff', borderWidth: 1, borderColor: '#EADDE1' },
  title: { flex: 1, textAlign: 'center', fontSize: 16, fontWeight: '800', color: Colors.deepPlum },
  person: { flexDirection: 'row', alignItems: 'center', gap: 6, alignSelf: 'flex-start', backgroundColor: '#fff', borderRadius: 18, borderWidth: 1, borderColor: '#EADDE1', paddingHorizontal: 12, minHeight: 40, marginBottom: 8 },
  personTxt: { fontSize: 14, fontWeight: '700', color: Colors.deepPlum },
  chev: { color: '#9A8A90' },
  err: { color: '#C62828', marginBottom: 8 },
  total: { fontSize: 22, fontWeight: '800', color: Colors.primary, marginVertical: 6 },
  bars: { flexDirection: 'row', gap: 6, height: 150, alignItems: 'flex-end', backgroundColor: '#fff', borderRadius: 12, padding: 10, borderWidth: 1, borderColor: '#F0E4E7' },
  barCol: { flex: 1, alignItems: 'center', height: '100%' as any },
  barVal: { fontSize: 11.5, color: '#7A6A70', height: 14 },
  barTrack: { flex: 1, width: '70%' as any, justifyContent: 'flex-end', backgroundColor: '#F6EEF0', borderRadius: 6, overflow: 'hidden' },
  barFill: { backgroundColor: Colors.primary, borderRadius: 6 },
  barDay: { fontSize: 11.5, color: '#7A6A70', marginTop: 4 },
  sTitle: { fontSize: 15, fontWeight: '800', color: Colors.deepPlum, marginTop: 16, marginBottom: 6 },
  muted: { fontSize: 12, color: '#7A6A70' },
  row: { flexDirection: 'row', alignItems: 'center', minHeight: 44, borderBottomWidth: 1, borderBottomColor: '#F3ECEE', gap: 8 },
  rowT: { flex: 1, fontSize: 14, color: Colors.deepPlum, fontWeight: '600' },
  rowV: { fontSize: 13, fontWeight: '800', color: Colors.primary },
  entry: { flexDirection: 'row', alignItems: 'center', backgroundColor: '#fff', borderRadius: 10, padding: 10, marginBottom: 6, borderWidth: 1, borderColor: '#F0E4E7' },
  sheetBg: { flex: 1, backgroundColor: 'rgba(43,15,24,0.4)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 16, paddingBottom: 30 },
  sheetWide: { alignSelf: 'center', width: 420, borderRadius: 16, marginBottom: '20%' as any },
});
