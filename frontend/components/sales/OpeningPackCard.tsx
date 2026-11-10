// pt.488 — Opening pack: a store whose staff have no GP target yet gets its Target-sheet GP shared by role, pre-filled for the director.
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import Aed from '../Aed';

const fmtEn = (n: number) => Math.round(n || 0).toLocaleString('en-US');

export type PackStaff = { sales_person: string; name: string; designation: string; tier: string; proposed_gp: number; current_scheme: number };
type Pack = { branch: string; label: string; store_gp: number; staff: PackStaff[]; ready: boolean };

export const OpeningPackCard: React.FC<{
  employeeId: string; year: number; month: number; canEdit: (branch: string) => boolean;
  onPrefill: (branch: string, staff: PackStaff[]) => void;
}> = ({ employeeId, year, month, canEdit, onPrefill }) => {
  const [packs, setPacks] = useState<Pack[]>([]);
  const [tiers, setTiers] = useState<{ tier: string; weight: number }[]>([]);
  const [done, setDone] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (!employeeId) return;
    setDone({});
    api.get('/sales-dashboard/targets/opening-pack', { params: { employee_id: employeeId, year, month }, timeout: 90000 })
      .then((r) => { setPacks((r.data?.packs || []).filter((p: Pack) => p.ready)); setTiers(r.data?.tiers || []); })
      .catch(() => setPacks([]));
  }, [employeeId, year, month]);

  const shown = packs.filter((p) => canEdit(p.branch));
  if (!shown.length) return null;
  const slug = (b: string) => b.replace(/\s+/g, '-').toLowerCase();

  return (
    <>
      {shown.map((p) => (
        <View key={p.branch} style={s.card} testID={`opening-pack-${slug(p.branch)}`}>
          <View style={s.head}>
            <Ionicons name="gift-outline" size={16} color="#92400E" />
            <Text style={s.title}>Opening pack · {p.branch}</Text>
          </View>
          <View style={s.line}>
            <Text style={s.sub}>Store GP target (Target sheet) </Text>
            <Aed amount={p.store_gp} size={12} color="#92400E" bold format={fmtEn} />
            <Text style={s.sub}> · no staff GP targets yet for {p.label}</Text>
          </View>
          <Text style={s.hint}>Shared by role: {tiers.map((t) => `${t.tier} ${t.weight}`).join(' · ')}</Text>
          {p.staff.map((st) => (
            <View key={st.sales_person} style={s.row} testID={`opening-pack-row-${slug(st.sales_person)}`}>
              <Text style={s.name} numberOfLines={1}>{st.name}</Text>
              <Text style={s.tier}>{st.tier}</Text>
              <Aed amount={st.proposed_gp} size={12} color="#111827" bold format={fmtEn} />
            </View>
          ))}
          {done[p.branch] ? (
            <Text style={s.done} testID={`opening-pack-done-${slug(p.branch)}`}>
              Pre-filled below — change any figure you need, type each person's scheme target, then press Save.
            </Text>
          ) : (
            <TouchableOpacity style={s.btn} onPress={() => { onPrefill(p.branch, p.staff); setDone((d) => ({ ...d, [p.branch]: true })); }}
              testID={`opening-pack-prefill-${slug(p.branch)}`}>
              <Ionicons name="color-wand-outline" size={14} color="#fff" />
              <Text style={s.btnText}>Pre-fill GP for {p.staff.length} staff</Text>
            </TouchableOpacity>
          )}
        </View>
      ))}
    </>
  );
};

const s = StyleSheet.create({
  card: { backgroundColor: '#FFFBEB', borderColor: '#FCD34D', borderWidth: 1, borderRadius: 12, padding: 12, marginBottom: 12 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 4 },
  title: { fontSize: 14, fontWeight: '800', color: '#92400E' },
  line: { flexDirection: 'row', alignItems: 'baseline', flexWrap: 'wrap' },
  sub: { fontSize: 12, color: '#78350F' },
  hint: { fontSize: 11, color: '#92400E', marginTop: 4, marginBottom: 6 },
  row: { flexDirection: 'row', alignItems: 'baseline', paddingVertical: 4, borderTopWidth: 1, borderTopColor: '#FDE68A', gap: 8 },
  name: { flex: 1, fontSize: 12, fontWeight: '600', color: '#111827' },
  tier: { fontSize: 11, color: '#6B7280', width: 110 },
  btn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: '#92400E', borderRadius: 999, paddingVertical: 9, marginTop: 8 },
  btnText: { color: '#fff', fontWeight: '700', fontSize: 13 },
  done: { fontSize: 12, color: '#065F46', fontWeight: '700', marginTop: 8 },
});

export default OpeningPackCard;
