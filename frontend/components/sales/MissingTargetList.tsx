// pt.623 — the people of the daily note (no GP target this month), store by store: tap a NAME to set the target, or give the reason.
import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

export type GapPerson = { employee_id: string; name: string; designation: string; sales_person: string; branch: string; reason?: string; reason_label?: string; note?: string; by?: string };
export type GapData = {
  scope: 'all' | 'stores' | 'none'; label: string; year: number; month: number; staff_missing: number; staff_reasoned: number;
  stores: { branch: string; missing: GapPerson[]; reasoned: GapPerson[] }[];
};

const Row: React.FC<{ p: GapPerson; onSet: (p: GapPerson) => void; onReason: (p: GapPerson) => void }> = ({ p, onSet, onReason }) => (
  <View style={s.row} testID={`${p.reason ? 'mt-reasoned' : 'mt-row'}-${p.employee_id}`}>
    <View style={{ flex: 1 }}>
      <TouchableOpacity style={s.nameBtn} onPress={() => onSet(p)} testID={`mt-name-${p.employee_id}`}>
        <Text style={s.name}>{p.name}</Text>
        <Ionicons name="create-outline" size={14} color="#9F1239" />
      </TouchableOpacity>
      <Text style={s.sub}>{p.designation || '—'} · {p.employee_id}</Text>
      {p.reason ? <Text style={s.why}>{p.reason_label}{p.note ? ` — ${p.note}` : ''}{p.by ? ` · by ${p.by}` : ''}</Text> : null}
    </View>
    <TouchableOpacity style={[s.chip, p.reason ? s.chipOn : null]} onPress={() => onReason(p)} testID={`mt-reason-${p.employee_id}`}>
      <Text style={[s.chipText, p.reason ? s.chipTextOn : null]}>{p.reason ? 'Change reason' : 'Give reason'}</Text>
    </TouchableOpacity>
  </View>
);

export const MissingTargetList: React.FC<{ data: GapData; onSet: (p: GapPerson) => void; onReason: (p: GapPerson) => void }> = ({ data, onSet, onReason }) => (
  <View testID="mt-list">
    <View style={s.summary} testID="mt-summary">
      <View style={s.top}>
        <Text style={s.big} testID="mt-count">{data.staff_missing}</Text>
        <Text style={s.bigLabel}>with no {data.label} GP target{data.scope === 'all' ? ' — every store' : ''}</Text>
        {data.staff_reasoned > 0 && <View style={s.pill}><Text style={s.pillText} testID="mt-reasoned-count">{data.staff_reasoned} reason given</Text></View>}
      </View>
      <Text style={s.hint}>Tap a name to set the GP target. No target expected (annual leave, new joiner …)? Tap Give reason — the person leaves the daily note.</Text>
    </View>
    {data.staff_missing === 0 && (
      <View style={s.allSet} testID="mt-all-set">
        <Ionicons name="checkmark-circle" size={26} color="#16A34A" />
        <Text style={s.allSetText}>Everyone has a GP target or a reason.</Text>
      </View>
    )}
    {data.stores.map((st) => (
      <View key={st.branch} testID={`mt-store-${st.branch}`}>
        <Text style={s.store}>{st.branch} · {st.missing.length} need a target{st.reasoned.length ? ` · ${st.reasoned.length} reason given` : ''}</Text>
        {st.missing.map((p) => <Row key={p.employee_id || p.name} p={p} onSet={onSet} onReason={onReason} />)}
        {st.reasoned.map((p) => <Row key={p.employee_id || p.name} p={p} onSet={onSet} onReason={onReason} />)}
      </View>
    ))}
  </View>
);

const s = StyleSheet.create({
  summary: { backgroundColor: '#fff', borderRadius: 14, padding: 16, borderWidth: 1, borderColor: '#E5E7EB', marginBottom: 14 },
  top: { flexDirection: 'row', alignItems: 'baseline', gap: 8 },
  big: { fontSize: 34, fontWeight: '900', color: '#B45309' },
  bigLabel: { fontSize: 12.5, color: '#6B7280', flex: 1 },
  pill: { backgroundColor: '#DBEAFE', borderRadius: 20, paddingHorizontal: 10, paddingVertical: 4 },
  pillText: { color: '#1D4ED8', fontWeight: '800', fontSize: 12 },
  hint: { fontSize: 12, color: '#6B7280', marginTop: 8, lineHeight: 17 },
  store: { fontSize: 12, fontWeight: '800', color: '#9F1239', letterSpacing: 0.6, marginTop: 10, marginBottom: 6 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#fff', borderRadius: 12, padding: 12, borderWidth: 1, borderColor: '#E5E7EB', marginBottom: 8 },
  nameBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, alignSelf: 'flex-start' },
  name: { fontSize: 14, fontWeight: '700', color: '#9F1239', textDecorationLine: 'underline' },
  sub: { fontSize: 11.5, color: '#6B7280', marginTop: 2 },
  why: { fontSize: 11.5, color: '#1D4ED8', marginTop: 3, fontWeight: '600' },
  chip: { borderWidth: 1, borderColor: '#B45309', borderRadius: 20, paddingHorizontal: 10, paddingVertical: 6 },
  chipOn: { borderColor: '#1D4ED8', backgroundColor: '#EFF6FF' },
  chipText: { fontSize: 11.5, fontWeight: '800', color: '#B45309' },
  chipTextOn: { color: '#1D4ED8' },
  allSet: { flexDirection: 'row', alignItems: 'center', gap: 8, padding: 14 },
  allSetText: { fontSize: 13, color: '#166534', fontWeight: '700' },
});

export default MissingTargetList;
