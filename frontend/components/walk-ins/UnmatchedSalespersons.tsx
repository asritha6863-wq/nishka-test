import React, { useState, useCallback } from 'react';
import { View, Text, TouchableOpacity, Modal, TextInput, ScrollView, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { WColors } from './constants';
import { styles } from './styles';

// pt.290 — invoice salesperson names that resolve to nobody, with one-tap "Map to" (007 / 110 / SuperAdmin only).

type Suggestion = { employee_id: string; name: string; branch_id?: string; score: number };
type Row = { sales_name: string; bills: number; amount: number; suggestions: Suggestion[] };

interface Props {
  rows: Row[];
  canMap: boolean;
  requesterId?: string;
  onMapped: (salesName: string, employeeName: string) => void;
}

const firstName = (n: string) => (n || '').split(' ')[0];

export const UnmatchedSalespersons: React.FC<Props> = ({ rows, canMap, requesterId, onMapped }) => {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pickFor, setPickFor] = useState<string | null>(null);
  const [people, setPeople] = useState<any[] | null>(null);
  const [search, setSearch] = useState('');

  const doMap = useCallback(async (salesName: string, emp: { employee_id: string; name: string }) => {
    setBusy(salesName); setError(null);
    try {
      await api.post('/salesperson-aliases', { sales_name: salesName, employee_id: emp.employee_id, requester_id: requesterId });
      setPickFor(null);
      onMapped(salesName, emp.name);
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Could not save the mapping');
    } finally { setBusy(null); }
  }, [requesterId, onMapped]);

  const openPicker = (salesName: string) => {
    setPickFor(salesName); setSearch('');
    if (!people) api.get('/users').then((r) => setPeople((r.data || []).filter((u: any) => u.is_active !== false))).catch(() => setPeople([]));
  };

  if (!rows?.length) return null;
  const q = search.trim().toLowerCase();
  const filtered = (people || []).filter((u) => !q || (u.name || '').toLowerCase().includes(q) || String(u.employee_id).includes(q)).slice(0, 40);

  return (
    <View style={[styles.chartContainer, { borderLeftWidth: 3, borderLeftColor: '#F59E0B' }]} testID="sc-unmatched" data-testid="sc-unmatched">
      <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 4 }}>
        <Ionicons name="person-add-outline" size={16} color="#B45309" />
        <Text style={[styles.chartTitle, { marginLeft: 6, marginBottom: 0 }]}>Unmatched salespersons</Text>
      </View>
      <Text style={{ fontSize: 11, color: WColors.textLight, lineHeight: 15, marginBottom: 8 }}>
        These names on invoices don't match any employee, so their bills aren't counted for anyone.
        {canMap ? ' Tap a suggestion to map the name — it applies to every past and future upload.' : ' Ask 007, JIJI (HR) or SuperAdmin to map them.'}
      </Text>
      {error ? <Text style={{ fontSize: 11, color: '#DC2626', marginBottom: 6 }} testID="sc-map-error">{error}</Text> : null}
      {rows.map((r) => (
        <View key={r.sales_name} style={{ paddingVertical: 8, borderTopWidth: 0.5, borderTopColor: '#F3F4F6' }} testID={`sc-unmatched-${r.sales_name}`} data-testid={`sc-unmatched-${r.sales_name}`}>
          <View style={{ flexDirection: 'row', alignItems: 'center' }}>
            <Text style={{ flex: 1, fontSize: 12.5, fontWeight: '700', color: WColors.text }} numberOfLines={1}>{r.sales_name}</Text>
            <Text style={{ fontSize: 11, color: '#10B981', fontWeight: '700' }}>{r.bills} bill{r.bills === 1 ? '' : 's'}</Text>
            <Text style={{ fontSize: 10, color: WColors.textLight, marginLeft: 6 }}>AED {Math.round(r.amount || 0).toLocaleString()}</Text>
          </View>
          {canMap && (
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 6 }}>
              {(r.suggestions || []).map((sg) => (
                <TouchableOpacity
                  key={sg.employee_id}
                  disabled={busy === r.sales_name}
                  onPress={() => doMap(r.sales_name, sg)}
                  style={{ flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: WColors.primary, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 5, opacity: busy === r.sales_name ? 0.6 : 1 }}
                  testID={`sc-map-${r.sales_name}-${sg.employee_id}`}
                  data-testid={`sc-map-${r.sales_name}-${sg.employee_id}`}
                >
                  {busy === r.sales_name ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="link" size={11} color="#fff" />}
                  <Text style={{ fontSize: 11, fontWeight: '700', color: '#fff' }}>Map to {firstName(sg.name)} ({sg.employee_id}){sg.branch_id ? ` · ${sg.branch_id}` : ''}</Text>
                </TouchableOpacity>
              ))}
              <TouchableOpacity
                onPress={() => openPicker(r.sales_name)}
                style={{ borderRadius: 999, paddingHorizontal: 10, paddingVertical: 5, borderWidth: 1, borderColor: WColors.primary }}
                testID={`sc-map-other-${r.sales_name}`}
                data-testid={`sc-map-other-${r.sales_name}`}
              >
                <Text style={{ fontSize: 11, fontWeight: '700', color: WColors.primary }}>Other…</Text>
              </TouchableOpacity>
            </View>
          )}
        </View>
      ))}

      <Modal visible={!!pickFor} transparent animationType="fade" onRequestClose={() => setPickFor(null)}>
        <View style={{ flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'center', padding: 20 }}>
          <View style={{ backgroundColor: '#fff', borderRadius: 14, padding: 14, maxHeight: '80%' }} testID="sc-picker-modal" data-testid="sc-picker-modal">
            <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 8 }}>
              <Text style={{ flex: 1, fontSize: 14, fontWeight: '800', color: WColors.text }} numberOfLines={1}>Map “{pickFor}” to…</Text>
              <TouchableOpacity onPress={() => setPickFor(null)} testID="sc-picker-close" style={{ padding: 4 }}><Ionicons name="close" size={20} color={WColors.textLight} /></TouchableOpacity>
            </View>
            <TextInput
              value={search} onChangeText={setSearch} placeholder="Search name or ID" autoFocus
              style={{ borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, fontSize: 13, marginBottom: 8 }}
              testID="sc-picker-search" data-testid="sc-picker-search"
            />
            {people === null ? <ActivityIndicator color={WColors.primary} /> : (
              <ScrollView>
                {filtered.map((u) => (
                  <TouchableOpacity
                    key={u.employee_id}
                    onPress={() => pickFor && doMap(pickFor, u)}
                    style={{ paddingVertical: 9, borderBottomWidth: 0.5, borderBottomColor: '#F3F4F6' }}
                    testID={`sc-picker-option-${u.employee_id}`}
                    data-testid={`sc-picker-option-${u.employee_id}`}
                  >
                    <Text style={{ fontSize: 13, fontWeight: '600', color: WColors.text }}>{u.name}</Text>
                    <Text style={{ fontSize: 10.5, color: WColors.textLight }}>{u.employee_id} · {u.designation || u.role || ''}{u.branch_id ? ` · ${u.branch_id}` : ''}</Text>
                  </TouchableOpacity>
                ))}
                {!filtered.length && <Text style={[styles.noData, { padding: 16 }]}>No matching employee</Text>}
              </ScrollView>
            )}
          </View>
        </View>
      </Modal>
    </View>
  );
};
