/** pt.333 — "For whom" picker: search an active colleague by name / ID (GET /procurement/joiner-kit/people). */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TextInput, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';
import { api } from '../services/api';

export type Person = { employee_id: string; name: string; designation?: string; branch_id?: string; department?: string };

export function EmployeePicker({ value, onChange, me, label = 'For whom', hint, required, testID = 'for-employee' }:
  { value: Person | null; onChange: (p: Person | null) => void; me?: Person | null; label?: string; hint?: string; required?: boolean; testID?: string }) {
  const [q, setQ] = useState('');
  const [rows, setRows] = useState<Person[]>([]);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (q.trim().length < 2) { setRows([]); return; }
    let live = true;
    const t = setTimeout(async () => {
      setBusy(true);
      try {
        const r = await api.get('/procurement/joiner-kit/people', { params: { q: q.trim() } });
        if (live) setRows((r.data?.people || []).slice(0, 8));
      } catch { if (live) setRows([]); }
      finally { if (live) setBusy(false); }
    }, 250);
    return () => { live = false; clearTimeout(t); };
  }, [q]);

  const pick = (p: Person | null) => { onChange(p); setOpen(false); setQ(''); setRows([]); };
  const isMe = !!value && !!me && value.employee_id === me.employee_id;

  return (
    <View style={styles.wrap} testID={`${testID}-field`}>
      <Text style={styles.label}>{label}{required ? ' *' : ''}</Text>
      {!!hint && <Text style={styles.hint}>{hint}</Text>}
      {value && !open ? (
        <View style={styles.chosen} testID={`${testID}-chosen`}>
          <Ionicons name="person-circle-outline" size={22} color={Colors.primary} />
          <View style={{ flex: 1, minWidth: 0 }}>
            <Text style={styles.chosenName} numberOfLines={1}>{value.name}{isMe ? ' (me)' : ''}</Text>
            <Text style={styles.chosenMeta} numberOfLines={1}>{value.employee_id}{value.designation ? ` · ${value.designation}` : ''}{value.branch_id ? ` · ${value.branch_id}` : ''}</Text>
          </View>
          <TouchableOpacity onPress={() => setOpen(true)} style={styles.linkBtn} testID={`${testID}-change`}><Text style={styles.link}>Change</Text></TouchableOpacity>
          {!required && <TouchableOpacity onPress={() => pick(null)} style={styles.linkBtn} testID={`${testID}-clear`}><Ionicons name="close-circle" size={18} color={Colors.textSecondary} /></TouchableOpacity>}
        </View>
      ) : (
        <View>
          <View style={styles.searchRow}>
            <Ionicons name="search-outline" size={16} color={Colors.textSecondary} />
            <TextInput style={styles.search} value={q} onChangeText={(v) => { setQ(v); setOpen(true); }} placeholder="Type a name or employee ID" placeholderTextColor={Colors.textDisabled} autoFocus={open} testID={`${testID}-search`} />
            {busy && <ActivityIndicator size="small" color={Colors.primary} />}
          </View>
          {!!me && (!value || value.employee_id !== me.employee_id) && (
            <TouchableOpacity style={styles.meBtn} onPress={() => pick(me)} testID={`${testID}-me`}><Ionicons name="person-outline" size={14} color={Colors.primary} /><Text style={styles.meTxt}>For me ({me.name})</Text></TouchableOpacity>
          )}
          {rows.length > 0 && (
            <View style={styles.list} testID={`${testID}-results`}>
              {rows.map((p) => (
                <TouchableOpacity key={p.employee_id} style={styles.row} onPress={() => pick(p)} testID={`${testID}-opt-${p.employee_id}`}>
                  <Text style={styles.rowName}>{p.name}</Text>
                  <Text style={styles.rowMeta}>{p.employee_id}{p.designation ? ` · ${p.designation}` : ''}{p.branch_id ? ` · ${p.branch_id}` : ''}</Text>
                </TouchableOpacity>
              ))}
            </View>
          )}
          {q.trim().length >= 2 && !busy && rows.length === 0 && <Text style={styles.none} testID={`${testID}-none`}>No colleague matches “{q.trim()}”.</Text>}
          {open && !!value && <TouchableOpacity onPress={() => setOpen(false)} style={styles.linkBtn} testID={`${testID}-cancel`}><Text style={styles.link}>Keep {value.name}</Text></TouchableOpacity>}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { marginTop: 14 },
  label: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.6, marginBottom: 6 },
  hint: { fontSize: 12, color: Colors.textSecondary, marginBottom: 6, lineHeight: 17 },
  chosen: { flexDirection: 'row', alignItems: 'center', gap: 8, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground, borderRadius: 10, paddingHorizontal: 11, paddingVertical: 9 },
  chosenName: { fontSize: 13.5, fontWeight: '700', color: Colors.textPrimary },
  chosenMeta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 1 },
  linkBtn: { paddingHorizontal: 6, paddingVertical: 4 },
  link: { fontSize: 12, fontWeight: '700', color: Colors.primary, textDecorationLine: 'underline' },
  searchRow: { flexDirection: 'row', alignItems: 'center', gap: 8, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground, borderRadius: 10, paddingHorizontal: 11 },
  search: { flex: 1, paddingVertical: 9, fontSize: 13.5, color: Colors.textPrimary },
  meBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, alignSelf: 'flex-start', marginTop: 6, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: Colors.primary + '55', backgroundColor: Colors.primary + '0F' },
  meTxt: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  list: { marginTop: 6, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, backgroundColor: Colors.cardBackground, overflow: 'hidden' },
  row: { paddingHorizontal: 11, paddingVertical: 9, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  rowName: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  rowMeta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 1 },
  none: { fontSize: 12, color: Colors.textSecondary, marginTop: 6, fontStyle: 'italic' },
});
