import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

// pt.505 — one person on the Staff Attendance board
export const PILL: Record<string, [string, string]> = {
  not_in: ['#FEE2E2', '#B42318'], absent: ['#FEE2E2', '#B42318'], late: ['#FEF3C7', '#92400E'], no_punch_in: ['#FFEDD5', '#C2410C'],
  on_time: ['#DCFCE7', '#047857'], present: ['#DCFCE7', '#047857'], worked_on_off: ['#EDE9FE', '#5B21B6'], not_due: ['#F1F5F9', '#475569'],
  on_leave: ['#E0F2FE', '#0369A1'], weekly_off: ['#F1F5F9', '#475569'], holiday: ['#F1F5F9', '#475569'],
};

const Punch = ({ label, time, src, place, testID }: { label: string; time?: string; src?: string; place?: string; testID: string }) => (
  <View style={s.punch} testID={testID}>
    <Text style={s.punchLabel}>{label}</Text>
    <Text style={s.punchTime}>{time || '--:--'}</Text>
    {src ? (
      <View style={[s.src, { backgroundColor: src === 'machine' ? '#E0F2FE' : '#FCE7F3' }]}>
        <Ionicons name={src === 'machine' ? 'finger-print' : 'phone-portrait-outline'} size={10} color={src === 'machine' ? '#0369A1' : '#BE185D'} />
        <Text style={[s.srcText, { color: src === 'machine' ? '#0369A1' : '#BE185D' }]}>{src === 'machine' ? 'Machine' : 'App'}{place ? ` · ${place}` : ''}</Text>
      </View>
    ) : null}
  </View>
);

export function BoardRow({ x }: { x: any }) {
  const p = PILL[x.status] || ['#F1F5F9', '#475569'];
  const extra = x.status === 'late' ? ` +${x.late_min} min` : '';
  const hours = x.hours_text || (x.still_in ? `on duty ${x.hours_so_far_text || ''}` : null);
  const showTimes = x.check_in || x.check_out;
  return (
    <View style={s.card} testID={`board-row-${x.employee_id}`}>
      <View style={s.top}>
        <View style={{ flex: 1 }}>
          <Text style={s.name} numberOfLines={1}>{x.name}</Text>
          <Text style={s.sub} numberOfLines={1}>{x.employee_id}{x.designation ? ` · ${x.designation}` : ''}</Text>
        </View>
        <View style={[s.pill, { backgroundColor: p[0] }]} testID={`board-status-${x.employee_id}`}>
          <Text style={[s.pillText, { color: p[1] }]}>{x.status_label}{extra}</Text>
        </View>
      </View>
      {x.duty ? <Text style={s.duty}>Duty: {x.duty}</Text> : null}
      {showTimes ? (
        <View style={s.times}>
          <Punch label="IN" time={x.check_in} src={x.in_source} place={x.in_place} testID={`board-in-${x.employee_id}`} />
          <Punch label="OUT" time={x.check_out} src={x.out_source} place={x.out_place} testID={`board-out-${x.employee_id}`} />
          {hours ? <Text style={[s.hours, x.still_in && !x.hours_text ? { color: '#047857' } : null]} testID={`board-hours-${x.employee_id}`}>{hours}</Text> : null}
        </View>
      ) : null}
      {x.geo_flag ? <Text style={s.flag}>📍 {x.geo_flag}</Text> : null}
      {x.note ? <Text style={s.note}>{x.note}</Text> : null}
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 12, padding: 12, marginBottom: 8 },
  top: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  name: { fontSize: 14, fontWeight: '700', color: '#1E293B' },
  sub: { fontSize: 11, color: '#64748b', marginTop: 1 },
  pill: { borderRadius: 6, paddingHorizontal: 8, paddingVertical: 3 },
  pillText: { fontSize: 11, fontWeight: '700' },
  duty: { fontSize: 11.5, color: '#475569', marginTop: 6 },
  times: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 10, marginTop: 8 },
  punch: { flexDirection: 'row', alignItems: 'center', gap: 5 },
  punchLabel: { fontSize: 10, fontWeight: '800', color: '#94A3B8' },
  punchTime: { fontSize: 13, fontWeight: '700', color: '#1E293B' },
  src: { flexDirection: 'row', alignItems: 'center', gap: 3, borderRadius: 6, paddingHorizontal: 5, paddingVertical: 1 },
  srcText: { fontSize: 10, fontWeight: '700' },
  hours: { fontSize: 12, fontWeight: '600', color: '#475569', marginLeft: 'auto' },
  flag: { fontSize: 11, color: '#92400E', marginTop: 5 },
  note: { fontSize: 11, color: '#64748b', marginTop: 4 },
});
