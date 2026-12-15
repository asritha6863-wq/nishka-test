import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, useWindowDimensions } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { CalendarData, Task, workApi, STATUS_COLOR, errText, isoDay, parseDay, dmy, WEEKDAYS } from '../../services/tasksApi';
import { TaskCard } from './TaskCard';

/** Month calendar of tasks by due date (Monday first). Repeating tasks show on the days they will still be made. */
export function CalendarView({ params, nameOf, onOpenTask, reloadKey }: {
  params: Record<string, string | undefined>; nameOf: (id: string) => string; onOpenTask: (id: string) => void; reloadKey: number;
}) {
  const { width } = useWindowDimensions();
  const wide = width >= 900;
  const [month, setMonth] = useState(() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1); });
  const [data, setData] = useState<CalendarData | null>(null);
  const [err, setErr] = useState('');
  const [day, setDay] = useState<string | null>(null);
  const first = isoDay(month);
  const last = isoDay(new Date(month.getFullYear(), month.getMonth() + 1, 0));

  const load = useCallback(async () => {
    try { setData(await workApi.calendar({ ...params, start: first, end: last })); setErr(''); }
    catch (e) { setErr(errText(e, 'The calendar could not be loaded.')); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [first, last, JSON.stringify(params)]);
  useEffect(() => { load(); }, [load, reloadKey]);
  useEffect(() => { if (data && !day) setDay(data.today >= first && data.today <= last ? data.today : first); }, [data, day, first, last]);

  const byDay = useMemo(() => {
    const m: Record<string, { tasks: Task[]; planned: CalendarData['planned'] }> = {};
    (data?.tasks || []).forEach(t => { const k = (t.due_date || '').slice(0, 10); (m[k] = m[k] || { tasks: [], planned: [] }).tasks.push(t); });
    (data?.planned || []).forEach(p => { (m[p.date] = m[p.date] || { tasks: [], planned: [] }).planned.push(p); });
    return m;
  }, [data]);

  // grid: Monday-first weeks covering the month
  const lead = (month.getDay() + 6) % 7;
  const daysIn = parseDay(last).getDate();
  const cells: (string | null)[] = [...Array(lead).fill(null), ...Array.from({ length: daysIn }, (_, i) => isoDay(new Date(month.getFullYear(), month.getMonth(), i + 1)))];
  while (cells.length % 7) cells.push(null);
  const title = month.toLocaleDateString('en-GB', { month: 'long', year: 'numeric' });
  const sel = day ? byDay[day] : undefined;
  const cellH = wide ? 92 : 54;

  return (
    <ScrollView contentContainerStyle={s.wrap} testID="tasks-calendar">
      <View style={s.head}>
        <TouchableOpacity style={s.nav} onPress={() => { setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1)); setDay(null); }} testID="cal-prev" accessibilityLabel="Previous month">
          <Ionicons name="chevron-back" size={20} color={Colors.primary} /></TouchableOpacity>
        <Text style={s.title} testID="cal-title">{title}</Text>
        <TouchableOpacity style={s.nav} onPress={() => { setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1)); setDay(null); }} testID="cal-next" accessibilityLabel="Next month">
          <Ionicons name="chevron-forward" size={20} color={Colors.primary} /></TouchableOpacity>
        <TouchableOpacity style={s.todayBtn} onPress={() => { const d = new Date(); setMonth(new Date(d.getFullYear(), d.getMonth(), 1)); setDay(null); }} testID="cal-today"><Text style={s.todayTxt}>Today</Text></TouchableOpacity>
      </View>
      {err ? <Text style={s.err}>{err}</Text> : null}
      {!data ? <ActivityIndicator color={Colors.primary} /> : (
        <View style={wide ? { flexDirection: 'row', gap: 16, alignItems: 'flex-start' } : undefined}>
          <View style={wide ? { flex: 2 } : undefined}>
            <View style={s.week}>{WEEKDAYS.map(w => <Text key={w} style={s.wd}>{w}</Text>)}</View>
            <View style={s.grid}>
              {cells.map((c, i) => {
                if (!c) return <View key={`e${i}`} style={[s.cell, { height: cellH }, s.blank]} />;
                const info = byDay[c];
                const n = (info?.tasks.length || 0) + (info?.planned.length || 0);
                const late = info?.tasks.some(t => t.is_overdue);
                const isToday = c === data.today;
                return (
                  <TouchableOpacity key={c} style={[s.cell, { height: cellH }, day === c && s.sel, isToday && s.today]} onPress={() => setDay(c)} testID={`cal-day-${c}`}
                    accessibilityLabel={`${dmy(c)}, ${n} task${n === 1 ? '' : 's'}`}>
                    <Text style={[s.num, isToday && { color: Colors.primary, fontWeight: '800' }]}>{parseDay(c).getDate()}</Text>
                    {wide ? (
                      <View style={{ gap: 2 }}>
                        {(info?.tasks || []).slice(0, 2).map(t => (
                          <Text key={t.task_id} numberOfLines={1} style={[s.chipTxt, { color: t.is_overdue ? '#C62828' : STATUS_COLOR[t.status] }]}>● {t.title}</Text>
                        ))}
                        {(info?.planned || []).slice(0, Math.max(0, 2 - (info?.tasks.length || 0))).map(p => (
                          <Text key={p.series_id + p.date} numberOfLines={1} style={[s.chipTxt, { color: '#9A8A90' }]}>↻ {p.title}</Text>
                        ))}
                        {n > 2 && <Text style={s.more}>+{n - 2} more</Text>}
                      </View>
                    ) : n > 0 ? (
                      <View style={[s.badge, late && { backgroundColor: '#C62828' }]}><Text style={s.badgeTxt}>{n}</Text></View>
                    ) : null}
                  </TouchableOpacity>
                );
              })}
            </View>
          </View>
          <View style={wide ? { flex: 1 } : { marginTop: 14 }} testID="cal-day-list">
            <Text style={s.dayTitle}>{day ? parseDay(day).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' }) : ''}</Text>
            {!sel || (sel.tasks.length === 0 && sel.planned.length === 0) ? <Text style={s.emptyTxt}>Nothing due this day.</Text> : (
              <>
                {sel.tasks.map(t => <TaskCard key={t.task_id} task={t} today={data.today} nameOf={nameOf} onPress={() => onOpenTask(t.task_id)} compact />)}
                {sel.planned.map(p => (
                  <View key={p.series_id + p.date} style={s.planned} testID={`cal-planned-${p.series_id}`}>
                    <Text style={s.plannedT}>↻ {p.title}</Text>
                    <Text style={s.emptyTxt}>Repeating task · will be made that day for {p.assignees.map(nameOf).join(', ')}</Text>
                  </View>
                ))}
              </>
            )}
          </View>
        </View>
      )}
      <View style={{ height: 80 }} />
    </ScrollView>
  );
}

const s = StyleSheet.create({
  wrap: { paddingHorizontal: 16, paddingTop: 6 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 8 },
  nav: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center', borderRadius: 22, backgroundColor: '#fff', borderWidth: 1, borderColor: '#EADDE1' },
  title: { flex: 1, textAlign: 'center', fontSize: 17, fontWeight: '800', color: Colors.deepPlum },
  todayBtn: { minHeight: 44, paddingHorizontal: 14, justifyContent: 'center', borderRadius: 10, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.primaryLighter },
  todayTxt: { color: Colors.primary, fontWeight: '700' },
  err: { color: '#C62828', marginBottom: 8 },
  week: { flexDirection: 'row' },
  wd: { width: `${100 / 7}%` as any, textAlign: 'center', fontSize: 11.5, fontWeight: '700', color: '#9A8A90', paddingVertical: 4 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', backgroundColor: '#EADDE1', gap: 1, borderWidth: 1, borderColor: '#EADDE1', borderRadius: 10, overflow: 'hidden' },
  cell: { width: `${100 / 7 - 0.15}%` as any, backgroundColor: '#fff', padding: 4 },
  blank: { backgroundColor: '#FBF6F7' },
  sel: { backgroundColor: '#FBEFF2' },
  today: { borderWidth: 2, borderColor: Colors.primary },
  num: { fontSize: 12, color: Colors.deepPlum, fontWeight: '600' },
  chipTxt: { fontSize: 11.5, fontWeight: '600' },
  more: { fontSize: 11.5, color: '#9A8A90' },
  badge: { alignSelf: 'center', marginTop: 4, minWidth: 20, height: 20, borderRadius: 10, backgroundColor: Colors.primary, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 5 },
  badgeTxt: { color: '#fff', fontSize: 11.5, fontWeight: '800' },
  dayTitle: { fontSize: 15, fontWeight: '800', color: Colors.deepPlum, marginBottom: 8 },
  emptyTxt: { fontSize: 12, color: '#7A6A70' },
  planned: { backgroundColor: '#fff', borderRadius: 12, padding: 12, marginBottom: 8, borderWidth: 1, borderStyle: 'dashed', borderColor: '#D9C6CC' },
  plannedT: { fontSize: 14, fontWeight: '700', color: Colors.deepPlum },
});
