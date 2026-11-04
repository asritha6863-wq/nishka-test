/**
 * pt.458 — credit a "Direct" (no salesperson on the POS invoice) scheme to one of the store's staff.
 * The assignment is stored per invoice and survives every future POS report upload.
 */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, Modal, TouchableOpacity, ScrollView, ActivityIndicator, TextInput } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';

type Row = { invoice_number: string; customer: string; scheme_type: string; branch: string; seller: string; seller_id?: string; direct?: boolean; seller_assigned?: boolean };
type Props = { row: Row | null; onClose: () => void; onSaved: (res: any) => void };

export const AssignSellerSheet = ({ row, onClose, onSaved }: Props) => {
  const [staff, setStaff] = useState<any[] | null>(null);
  const [q, setQ] = useState('');
  const [pick, setPick] = useState('');
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    if (!row) return;
    setStaff(null); setPick(row.seller_id || ''); setErr(''); setQ('');
    api.get('/scheme-customers/assignable-sellers', { params: { branch: row.branch } })
      .then(r => setStaff(r.data?.rows || []))
      .catch(e => { setStaff([]); setErr(e?.response?.data?.detail || 'Could not load the store staff'); });
  }, [row?.invoice_number]);

  const save = async (clear = false) => {
    if (!row) return;
    if (!clear && !pick) { setErr('Pick a salesperson first'); return; }
    setSaving(true); setErr('');
    try {
      const r = await api.post(`/scheme-customers/${encodeURIComponent(row.invoice_number)}/assign-seller`, { employee_id: clear ? '' : pick });
      onSaved(r.data);
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not save'); }
    finally { setSaving(false); }
  };

  const list = (staff || []).filter(u => !q || `${u.name} ${u.employee_id}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <Modal visible={!!row} transparent animationType="slide" onRequestClose={onClose}>
      <View style={s.overlay}>
        <View style={s.sheet} testID="sc-assign-sheet">
          <View style={s.head}>
            <Ionicons name="person-add" size={16} color="#7E22CE" />
            <Text style={s.title}>Assign salesperson</Text>
            <TouchableOpacity onPress={onClose} testID="sc-assign-close" style={{ padding: 4 }}><Ionicons name="close" size={20} color="#6B7280" /></TouchableOpacity>
          </View>
          {!!row && (
            <Text style={s.sub}><Text style={{ fontWeight: '700' }}>{row.customer}</Text> · {row.scheme_type} · {row.branch} · {row.invoice_number}{'\n'}Now: <Text style={{ fontWeight: '700', color: row.direct ? '#92400E' : '#111827' }}>{row.direct ? 'Direct — no salesperson on the POS invoice' : row.seller}</Text></Text>
          )}
          <TextInput style={s.search} placeholder={`Search staff of ${row?.branch || 'the store'}`} placeholderTextColor="#9CA3AF" value={q} onChangeText={setQ} testID="sc-assign-search" />
          {staff === null ? <ActivityIndicator color="#7E22CE" style={{ marginVertical: 16 }} /> : (
            <ScrollView style={{ maxHeight: 300 }}>
              {list.length === 0 && <Text style={s.empty}>No active staff found for {row?.branch}.</Text>}
              {list.map(u => (
                <TouchableOpacity key={u.employee_id} onPress={() => setPick(u.employee_id)} style={[s.opt, pick === u.employee_id && s.optOn]} testID={`sc-assign-opt-${u.employee_id}`}>
                  <Ionicons name={pick === u.employee_id ? 'radio-button-on' : 'radio-button-off'} size={16} color={pick === u.employee_id ? '#7E22CE' : '#9CA3AF'} />
                  <View style={{ flex: 1 }}>
                    <Text style={s.optName}>{u.name} <Text style={{ color: '#6B7280', fontWeight: '400' }}>({u.employee_id})</Text></Text>
                    {!!u.designation && <Text style={s.optMeta}>{u.designation}</Text>}
                  </View>
                </TouchableOpacity>
              ))}
            </ScrollView>
          )}
          <Text style={s.note}>Kept on every future upload · counts for the seller in the leaderboard, targets and incentive sheet.</Text>
          {!!err && <Text style={s.err} testID="sc-assign-error">{err}</Text>}
          <View style={s.actions}>
            {!!row?.seller_assigned && (
              <TouchableOpacity onPress={() => save(true)} disabled={saving} style={s.clearBtn} testID="sc-assign-clear"><Text style={s.clearText}>Back to POS value</Text></TouchableOpacity>
            )}
            <View style={{ flex: 1 }} />
            <TouchableOpacity onPress={() => save(false)} disabled={saving || !pick || pick === (row?.seller_id || '')} style={[s.saveBtn, (saving || !pick || pick === (row?.seller_id || '')) && { opacity: 0.5 }]} testID="sc-assign-save">
              {saving ? <ActivityIndicator color="#FFF" size="small" /> : <Text style={s.saveText}>Assign</Text>}
            </TouchableOpacity>
          </View>
        </View>
      </View>
    </Modal>
  );
};

const s = StyleSheet.create({
  overlay: { flex: 1, backgroundColor: 'rgba(15,17,30,0.55)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#FFF', borderTopLeftRadius: 16, borderTopRightRadius: 16, padding: 16, paddingBottom: 28 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { flex: 1, fontSize: 15, fontWeight: '800', color: '#7E22CE' },
  sub: { fontSize: 12.5, color: '#475569', marginTop: 6, lineHeight: 18 },
  search: { backgroundColor: '#F3F4F6', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 8, fontSize: 13, color: '#111827', marginTop: 10, marginBottom: 6 },
  opt: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 9, paddingHorizontal: 6, borderRadius: 8 },
  optOn: { backgroundColor: '#FAF5FF' },
  optName: { fontSize: 13.5, fontWeight: '700', color: '#111827' },
  optMeta: { fontSize: 11, color: '#6B7280' },
  empty: { fontSize: 12.5, color: '#9CA3AF', textAlign: 'center', paddingVertical: 14 },
  note: { fontSize: 11, color: '#94A3B8', marginTop: 8 },
  err: { fontSize: 12, color: '#B42318', marginTop: 6, fontWeight: '600' },
  actions: { flexDirection: 'row', alignItems: 'center', marginTop: 12, gap: 8 },
  clearBtn: { borderWidth: 1, borderColor: '#FECACA', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 8 },
  clearText: { fontSize: 12, fontWeight: '700', color: '#B42318' },
  saveBtn: { backgroundColor: '#7E22CE', borderRadius: 999, paddingHorizontal: 18, paddingVertical: 9, minWidth: 90, alignItems: 'center' },
  saveText: { fontSize: 13, fontWeight: '800', color: '#FFF' },
});
