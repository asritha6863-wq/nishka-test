/** pt.613 — pick colleagues by name or employee ID (only name + ID are shown): the staff who attend a training. */
import React, { useEffect, useState } from 'react';
import { View, Text, TextInput, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';

export type Staff = { employee_id: string; name: string };
interface Props { value: Staff[]; onChange: (v: Staff[]) => void; testID: string; chips?: boolean; placeholder?: string; endpoint?: string }

export function StaffPicker({ value, onChange, testID, chips = true, placeholder = 'Add staff — type a name or employee ID', endpoint = '/tickets/training/people' }: Props) {
  const [q, setQ] = useState('');
  const [rows, setRows] = useState<Staff[]>([]);
  useEffect(() => {
    if (q.trim().length < 2) return;
    let live = true;
    const t = setTimeout(() => api.get(endpoint, { params: { q: q.trim() } })
      .then((r) => live && setRows(r.data.people || [])).catch(() => live && setRows([])), 250);
    return () => { live = false; clearTimeout(t); };
  }, [q, endpoint]);
  const has = new Set(value.map((p) => p.employee_id));
  const found = q.trim().length < 2 ? [] : rows.filter((p) => !has.has(p.employee_id)).slice(0, 6);
  return (
    <View>
      {chips && value.length > 0 && (
        <View style={s.chips}>
          {value.map((p) => (
            <View key={p.employee_id} style={s.chip} testID={`${testID}-chip-${p.employee_id}`}>
              <Text style={s.chipTxt} numberOfLines={1}>{p.name} <Text style={s.id}>#{p.employee_id}</Text></Text>
              <TouchableOpacity onPress={() => onChange(value.filter((x) => x.employee_id !== p.employee_id))} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }} testID={`${testID}-remove-${p.employee_id}`}>
                <Ionicons name="close" size={15} color="#92400E" />
              </TouchableOpacity>
            </View>
          ))}
        </View>
      )}
      <View style={s.search}>
        <Ionicons name="search-outline" size={16} color={Colors.textSecondary} />
        <TextInput value={q} onChangeText={setQ} style={s.input} placeholder={placeholder} placeholderTextColor="#94A3B8" autoCapitalize="none" testID={`${testID}-search`} />
      </View>
      {found.map((p) => (
        <TouchableOpacity key={p.employee_id} style={s.row} onPress={() => { onChange([...value, p]); setQ(''); }} testID={`${testID}-add-${p.employee_id}`}>
          <Ionicons name="person-add-outline" size={15} color={Colors.primary} />
          <Text style={s.rowTxt} numberOfLines={1}>{p.name} <Text style={s.id}>#{p.employee_id}</Text></Text>
        </TouchableOpacity>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 6 },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 6, maxWidth: '100%', backgroundColor: '#FEF3C7', borderRadius: 999, paddingVertical: 5, paddingHorizontal: 10 },
  chipTxt: { flexShrink: 1, fontSize: 12.5, fontWeight: '700', color: '#78350F' },
  id: { fontWeight: '500', color: '#92400E' },
  search: { flexDirection: 'row', alignItems: 'center', gap: 6, borderWidth: 1, borderColor: '#E2E8F0', backgroundColor: '#fff', borderRadius: 10, paddingHorizontal: 10 },
  input: { flex: 1, paddingVertical: 9, fontSize: 14, color: '#1E293B' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 9, paddingHorizontal: 10, borderBottomWidth: 1, borderBottomColor: '#F1F5F9', backgroundColor: '#fff' },
  rowTxt: { flex: 1, fontSize: 13.5, fontWeight: '600', color: '#1E293B' },
});
