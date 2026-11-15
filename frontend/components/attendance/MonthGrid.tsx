// pt.526 — calendar of the month (Mon → Sun) with the salary day codes; tap a day for punch times / late minutes.
import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import Colors from '../../constants/Colors';
import { halves } from './LateCard';

export const CODE_STYLE: Record<string, { bg: string; fg: string }> = {
  P: { bg: '#DCFCE7', fg: '#166534' }, HD: { bg: '#FEF9C3', fg: '#854D0E' }, A: { bg: '#FEE2E2', fg: '#991B1B' },
  WO: { bg: '#E0E7FF', fg: '#3730A3' }, H: { bg: '#F3E8FF', fg: '#6B21A8' }, AL: { bg: '#CFFAFE', fg: '#155E75' },
  SL: { bg: '#FFEDD5', fg: '#9A3412' }, UL: { bg: '#FECACA', fg: '#991B1B' }, OL: { bg: '#E0F2FE', fg: '#075985' },
  '-': { bg: '#F3F4F6', fg: '#9CA3AF' }, '': { bg: '#FFFFFF', fg: '#D1D5DB' },
};
const HEAD = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const DOW = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'];

export function MonthGrid({ days, picked, onPick }: { days: any[]; picked?: string; onPick: (d: any) => void }) {
  const lead = days.length ? DOW.indexOf(days[0].dow) : 0;
  const cells = [...Array(lead).fill(null), ...days];
  return (
    <View style={s.card} testID="my-month-grid">
      <View style={s.row}>{HEAD.map((h) => <Text key={h} style={s.head}>{h}</Text>)}</View>
      <View style={s.wrap}>
        {cells.map((d, i) => {
          if (!d) return <View key={`x${i}`} style={s.cell} />;
          const st = CODE_STYLE[d.code] || CODE_STYLE[''];
          return (
            <TouchableOpacity key={d.date} style={[s.cell, s.day, { backgroundColor: st.bg }, picked === d.date && s.picked]} onPress={() => onPick(d)} testID={`my-month-day-${d.date}`}>
              <Text style={s.num}>{Number(d.date.slice(8))}</Text>
              <Text style={[s.code, { color: st.fg }]}>{d.code || ' '}</Text>
              {!!d.late_min && <View style={[s.dot, { backgroundColor: d.late_cut ? '#7F1D1D' : d.late_counted ? '#DC2626' : '#F59E0B' }]} />}
            </TouchableOpacity>
          );
        })}
      </View>
      <Text style={s.legend}>P present · A absent · HD half day · WO week off · H holiday · AL/SL/OL/UL leave · red dot = late</Text>
    </View>
  );
}

export function DayDetail({ day }: { day: any }) {
  const dt = new Date(`${day.date}T00:00:00`);
  const line = (label: string, value?: string | number | null, id?: string) => value || value === 0 ? (
    <View style={s.dl} testID={id}><Text style={s.dk}>{label}</Text><Text style={s.dv}>{value}</Text></View>) : null;
  return (
    <View style={s.card} testID="my-month-day-detail">
      <Text style={s.dTitle}>{dt.toLocaleDateString('en-GB', { weekday: 'long', day: '2-digit', month: 'long' })} — {day.label || (day.code === '-' ? 'Before joining' : 'Not yet')}</Text>
      {line('Check in', day.in, 'my-month-detail-in')}
      {line('Check out', day.out, 'my-month-detail-out')}
      {line('Hours', day.hours ? `${Number(day.hours).toFixed(1)} h` : null)}
      {line('Late', day.late_min ? `${day.late_min} min (start ${day.start})${day.late_counted ? '' : ' · within the tolerance'}` : null, 'my-month-detail-late')}
      {line('Salary cut', day.late_cut ? `${halves(day.late_cut)} for late time` : null, 'my-month-detail-cut')}
      {line('Note', day.note)}
      {day.changed_by_hr && <Text style={s.hr}>Changed by HR</Text>}
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 12, borderWidth: 1, borderColor: Colors.border },
  row: { flexDirection: 'row' },
  head: { width: `${100 / 7}%`, textAlign: 'center', fontSize: 11, fontWeight: '700', color: Colors.textSecondary, marginBottom: 6 },
  wrap: { flexDirection: 'row', flexWrap: 'wrap' },
  cell: { width: `${100 / 7}%`, aspectRatio: 1, padding: 2 },
  day: { borderRadius: 8, alignItems: 'center', justifyContent: 'center', borderWidth: 2, borderColor: '#fff' },
  picked: { borderColor: Colors.primary },
  num: { fontSize: 10, color: Colors.textSecondary },
  code: { fontSize: 13, fontWeight: '800' },
  dot: { position: 'absolute', top: 4, right: 4, width: 6, height: 6, borderRadius: 3 },
  legend: { fontSize: 10.5, color: Colors.textSecondary, marginTop: 8, lineHeight: 15 },
  dTitle: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary, marginBottom: 6 },
  dl: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 4 },
  dk: { fontSize: 13, color: Colors.textSecondary },
  dv: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary, flexShrink: 1, textAlign: 'right', marginLeft: 12 },
  hr: { fontSize: 11, color: '#B45309', marginTop: 4 },
});
