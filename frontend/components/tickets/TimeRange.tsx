/** pt.614 — start and end time of a training, picked with taps (hour · minutes · am / pm) and kept as 24-hour 'HH:MM'.
 *  A length chip sets the end from the start. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

export const time12 = (t?: string) => { if (!t) return ''; const h = +t.slice(0, 2); return `${h % 12 || 12}:${t.slice(3)} ${h < 12 ? 'am' : 'pm'}`; };
const pad = (n: number) => String(n).padStart(2, '0');
const HOURS = [7, 8, 9, 10, 11, 12, 1, 2, 3, 4, 5, 6];
const MINS = ['00', '15', '30', '45'];
const LENGTHS = [{ key: '1', label: '1 hour', mins: 60 }, { key: '2', label: '2 hours', mins: 120 }, { key: '3', label: '3 hours', mins: 180 }, { key: 'half', label: 'Half day', mins: 240 }, { key: 'full', label: 'Full day', mins: 480 }];
const plus = (t: string, mins: number) => { const m = Math.min(+t.slice(0, 2) * 60 + +t.slice(3) + mins, 23 * 60 + 45); return `${pad(Math.floor(m / 60))}:${pad(m % 60)}`; };

interface Props { start: string; end: string; onStart: (v: string) => void; onEnd: (v: string) => void; testID: string }

export function TimeRange({ start, end, onStart, onEnd, testID }: Props) {
  const [pick, setPick] = useState<'' | 'start' | 'end'>('');
  const value = pick === 'start' ? start : end;
  const change = pick === 'start' ? onStart : onEnd;
  const cur = value ? { h: +value.slice(0, 2) % 12 || 12, m: value.slice(3), pm: +value.slice(0, 2) >= 12 } : null;
  const put = (h: number, m: string, pm: boolean) => change(`${pad((h % 12) + (pm ? 12 : 0))}:${m}`);
  const chip = (on: boolean, label: string, onPress: () => void, id: string, off = false) => (
    <TouchableOpacity key={id} disabled={off} onPress={onPress} style={[s.chip, on && s.chipOn, off && { opacity: 0.4 }]} testID={`${testID}-${id}`}>
      <Text style={[s.chipTxt, on && s.chipTxtOn]}>{label}</Text>
    </TouchableOpacity>
  );
  const box = (k: 'start' | 'end', v: string, label: string) => (
    <TouchableOpacity style={[s.box, pick === k && s.boxOn]} onPress={() => setPick(pick === k ? '' : k)} testID={`${testID}-${k}`}>
      <Ionicons name="time-outline" size={16} color="#92400E" />
      <Text style={[s.boxTxt, !v && { color: '#94A3B8' }]}>{v ? time12(v) : label}</Text>
    </TouchableOpacity>
  );
  return (
    <View>
      <View style={s.row}>{box('start', start, 'Starts')}{box('end', end, 'Ends')}</View>
      {pick !== '' && (
        <View style={s.panel} testID={`${testID}-panel`}>
          <Text style={s.hint}>{pick === 'start' ? 'Start' : 'End'} — hour</Text>
          <View style={s.wrap}>{HOURS.map((h) => chip(cur?.h === h, String(h), () => put(h, cur?.m || '00', cur ? cur.pm : h === 12 || h < 7), `h-${h}`))}</View>
          <Text style={s.hint}>Minutes · am / pm</Text>
          <View style={s.wrap}>
            {MINS.map((m) => chip(cur?.m === m, `:${m}`, () => cur && put(cur.h, m, cur.pm), `m-${m}`, !cur))}
            {chip(!!cur && !cur.pm, 'am', () => cur && put(cur.h, cur.m, false), 'am', !cur)}
            {chip(!!cur && cur.pm, 'pm', () => cur && put(cur.h, cur.m, true), 'pm', !cur)}
            {chip(false, 'Done', () => setPick(''), 'done')}
          </View>
        </View>
      )}
      <View style={[s.wrap, { marginTop: 6 }]}>
        {LENGTHS.map((l) => chip(!!start && end === plus(start, l.mins), l.label, () => onEnd(plus(start, l.mins)), `len-${l.key}`, !start))}
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  row: { flexDirection: 'row', gap: 8 },
  box: { flex: 1, flexDirection: 'row', alignItems: 'center', gap: 6, borderWidth: 1, borderColor: '#E2E8F0', backgroundColor: '#fff', borderRadius: 10, padding: 10 },
  boxOn: { borderColor: '#B45309' },
  boxTxt: { fontSize: 14, fontWeight: '700', color: '#1E293B' },
  panel: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#FCD34D', borderRadius: 10, padding: 8, marginTop: 6 },
  hint: { fontSize: 11, fontWeight: '700', color: '#64748B', marginBottom: 4, marginTop: 2 },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { minWidth: 40, alignItems: 'center', borderWidth: 1, borderColor: '#E2E8F0', backgroundColor: '#F8FAFC', borderRadius: 999, paddingVertical: 6, paddingHorizontal: 10 },
  chipOn: { borderColor: '#B45309', backgroundColor: '#B45309' },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: '#334155' },
  chipTxtOn: { color: '#fff' },
});
