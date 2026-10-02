/** pt.308 — search-and-pick an employee (hand-over / "already in use by") */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TextInput, TouchableOpacity, Modal, FlatList, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { ASSET_TEAL } from './shared';

export interface Person { employee_id: string; name: string; department?: string; branch_id?: string }

export function PeoplePicker({ visible, onClose, onPick, title = 'Hand over to' }: { visible: boolean; onClose: () => void; onPick: (p: Person) => void; title?: string }) {
  const [q, setQ] = useState('');
  const [rows, setRows] = useState<Person[]>([]);
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    if (!visible) return;
    const t = setTimeout(async () => {
      setLoading(true);
      try { const r = await api.get('/assets/people', { params: { q } }); setRows(r.data?.people || []); } catch { setRows([]); } finally { setLoading(false); }
    }, 250);
    return () => clearTimeout(t);
  }, [q, visible]);
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={styles.overlay}>
        <View style={styles.sheet} testID="people-picker">
          <View style={styles.head}>
            <Text style={styles.title}>{title}</Text>
            <TouchableOpacity onPress={onClose} testID="people-picker-close"><Ionicons name="close" size={22} color={Colors.textPrimary} /></TouchableOpacity>
          </View>
          <TextInput style={styles.input} value={q} onChangeText={setQ} placeholder="Search name or employee ID" placeholderTextColor={Colors.textDisabled} autoFocus testID="people-picker-search" />
          {loading ? <ActivityIndicator color={ASSET_TEAL} style={{ marginVertical: 12 }} /> : (
            <FlatList data={rows} keyExtractor={(p) => p.employee_id} style={{ maxHeight: 360 }} keyboardShouldPersistTaps="handled"
              renderItem={({ item }) => (
                <TouchableOpacity style={styles.row} onPress={() => onPick(item)} testID={`people-pick-${item.employee_id}`}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.name}>{item.name}</Text>
                    <Text style={styles.meta}>{item.employee_id} · {item.department || '—'}{item.branch_id ? ` · ${item.branch_id}` : ''}</Text>
                  </View>
                  <Ionicons name="chevron-forward" size={16} color={Colors.textDisabled} />
                </TouchableOpacity>
              )}
              ListEmptyComponent={<Text style={styles.empty}>No one matches</Text>} />
          )}
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  overlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: Colors.cardBackground, borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 16, paddingBottom: 28 },
  head: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 },
  title: { fontSize: 16, fontWeight: '800', color: Colors.textPrimary },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, color: Colors.textPrimary, marginBottom: 8 },
  row: { flexDirection: 'row', alignItems: 'center', paddingVertical: 10, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: Colors.border },
  name: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary },
  meta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 1 },
  empty: { textAlign: 'center', color: Colors.textSecondary, paddingVertical: 16, fontSize: 13 },
});
