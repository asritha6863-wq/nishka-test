/**
 * pt.646 — Set Targets: 'Someone from your store missing?' The store's manager / director puts a person of their own store who is
 * hidden by the job-title rule (cashier, trainee …) on the target list, and takes them off again. Hides itself for everyone else.
 */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';

interface Staff { employee_id: string; name: string; designation: string; department: string; branch: string; reason: string; on_list: boolean; cannot: string | null; added_by?: { name?: string } | null }

export function AddStoreStaffCard({ onChanged }: { onChanged: () => void }) {
  const [rows, setRows] = useState<Staff[] | null>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const load = useCallback(async () => {
    try { setRows((await api.get('/sales-dashboard/targets/hidden-staff', { timeout: 25000 })).data.staff || []); } catch { setRows(null); }
  }, []);
  useEffect(() => { load(); }, [load]);
  if (!rows?.length) return null;
  const toggle = async (p: Staff) => {
    setBusy(p.employee_id); setMsg(null);
    try {
      await api.post(`/sales-dashboard/targets/hidden-staff/${p.employee_id}`, { include: !p.on_list }, { timeout: 25000 });
      setMsg({ ok: true, text: p.on_list ? `${p.name} is off the target list` : `${p.name} is on the target list — set the target below` });
      await load(); onChanged();
    } catch (e: any) { setMsg({ ok: false, text: e?.response?.data?.detail || 'Could not save' }); }
    setBusy(null);
  };
  const added = rows.filter((p) => p.on_list).length;
  return (
    <View style={s.card} testID="add-store-staff-card">
      <TouchableOpacity style={s.head} onPress={() => setOpen(!open)} testID="add-store-staff-toggle">
        <Ionicons name="person-add-outline" size={17} color="#0F6E9E" />
        <View style={{ flex: 1 }}>
          <Text style={s.title}>Someone from your store missing?</Text>
          <Text style={s.sub} testID="add-store-staff-count">{rows.length} {rows.length === 1 ? 'person is' : 'people are'} not on the list by job title{added ? ` · ${added} added by hand` : ''}</Text>
        </View>
        <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={16} color="#64748B" />
      </TouchableOpacity>
      {!!msg && <Text style={[s.msg, { color: msg.ok ? '#047857' : '#B91C1C' }]} testID="add-store-staff-msg">{msg.text}</Text>}
      {open && rows.map((p) => (
        <View key={p.employee_id} style={s.row} testID={`add-store-staff-row-${p.employee_id}`}>
          <View style={{ flex: 1 }}>
            <Text style={s.name}>{p.name} <Text style={s.id}>({p.employee_id})</Text></Text>
            <Text style={s.sub}>{[p.designation, p.branch].filter(Boolean).join(' · ')}</Text>
            <Text style={s.why}>{p.cannot || (p.on_list ? `Added by hand${p.added_by?.name ? ` by ${p.added_by.name}` : ''}` : p.reason)}</Text>
          </View>
          {!p.cannot && (
            <TouchableOpacity style={[s.btn, p.on_list && s.btnOff]} disabled={busy === p.employee_id} onPress={() => toggle(p)} testID={`add-store-staff-btn-${p.employee_id}`}>
              {busy === p.employee_id ? <ActivityIndicator size="small" color={p.on_list ? '#475569' : '#fff'} /> : <Text style={[s.btnTxt, p.on_list && { color: '#475569' }]}>{p.on_list ? 'Take off' : 'Add to targets'}</Text>}
            </TouchableOpacity>
          )}
        </View>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: '#F0F9FF', borderWidth: 1, borderColor: '#BAE6FD', borderRadius: 12, padding: 12, marginBottom: 12 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { fontSize: 13, fontWeight: '800', color: '#0C4A6E' },
  sub: { fontSize: 11.5, color: '#475569', marginTop: 1 },
  msg: { fontSize: 12, fontWeight: '700', marginTop: 8 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingTop: 10, marginTop: 10, borderTopWidth: 1, borderTopColor: '#E0F2FE' },
  name: { fontSize: 13, fontWeight: '800', color: '#0F172A' },
  id: { fontSize: 11, fontWeight: '600', color: '#64748B' },
  why: { fontSize: 11, color: '#92400E', marginTop: 2, lineHeight: 15 },
  btn: { backgroundColor: '#0F6E9E', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 7, minWidth: 96, alignItems: 'center' },
  btnOff: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#CBD5E1' },
  btnTxt: { color: '#fff', fontSize: 12, fontWeight: '800' },
});
