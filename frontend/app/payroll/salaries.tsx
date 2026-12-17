// pt.526 — Employee Salaries (HR / Super Admin / 007, or whoever the Permission Center gives 'Employee Salaries'):
// see every active employee's salary, download the sheet, upload the filled sheet.
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TextInput, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { SalaryImportCard } from '../../components/payroll/SalaryImportCard';

import { TopBar } from '../../components/ui/TopBar';
const aed = (n: number) => Number(n || 0).toLocaleString('en-AE', { maximumFractionDigits: 2 });

export default function Salaries() {
  const [data, setData] = useState<any>(null);
  const [q, setQ] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setError('');
    try { setData((await api.get('/payroll/salary-sheet')).data); }
    catch (e: any) { setError(e?.response?.data?.detail || 'Could not load salaries'); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const rows = (data?.rows || []).filter((r: any) => !q.trim() || `${r.employee_id} ${r.name} ${r.branch}`.toLowerCase().includes(q.trim().toLowerCase()));
  const sm = data?.summary || {};

  return (
    <SafeAreaView style={s.container} testID="salaries-screen" edges={['bottom', 'left', 'right']}>
      <TopBar compact title="Employee Salaries" />
      {loading ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} /> : error ? <Text style={s.err} testID="salaries-error">{error}</Text> : (
        <ScrollView contentContainerStyle={{ padding: 14, gap: 12, paddingBottom: 60 }} refreshControl={<RefreshControl refreshing={false} onRefresh={load} />}>
          <View style={s.summary} testID="salaries-summary">
            <View style={s.sumItem}><Text style={s.sumN} testID="salaries-with">{sm.with_salary}/{sm.employees}</Text><Text style={s.sumL}>have a salary</Text></View>
            <View style={s.sumItem}><Text style={[s.sumN, sm.missing ? { color: '#B91C1C' } : null]} testID="salaries-missing">{sm.missing}</Text><Text style={s.sumL}>missing</Text></View>
            <View style={s.sumItem}><Text style={s.sumN} testID="salaries-total">{aed(sm.monthly_total)}</Text><Text style={s.sumL}>AED / month</Text></View>
          </View>
          {(data.can_update || data.can_export) && <SalaryImportCard canUpdate={data.can_update} canExport={data.can_export} onSaved={load} />}
          <TextInput value={q} onChangeText={setQ} placeholder="Search name, ID or branch" placeholderTextColor={Colors.textSecondary} style={s.search} testID="salaries-search" />
          {rows.map((r: any) => (
            <View key={r.employee_id} style={s.row} testID={`salary-row-${r.employee_id}`}>
              <View style={{ flex: 1 }}>
                <Text style={s.name}>{r.name} <Text style={s.id}>· {r.employee_id}</Text></Text>
                <Text style={s.sub}>{r.branch}{r.designation ? ` · ${r.designation}` : ''}</Text>
                {r.has_salary && <Text style={s.parts}>Basic {aed(r.basic)} · Housing {aed(r.housing)} · Transport {aed(r.transport)} · Other {aed(r.other)}</Text>}
              </View>
              <Text style={[s.gross, !r.has_salary && s.none]}>{r.has_salary ? aed(r.gross) : 'Not set'}</Text>
            </View>
          ))}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  title: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  err: { color: Colors.error, textAlign: 'center', margin: 30 },
  summary: { flexDirection: 'row', backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, paddingVertical: 12 },
  sumItem: { flex: 1, alignItems: 'center' },
  sumN: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  sumL: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
  search: { backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, color: Colors.textPrimary },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 12, borderWidth: 1, borderColor: '#F1E4E8' },
  name: { fontSize: 13.5, fontWeight: '700', color: Colors.textPrimary },
  id: { fontWeight: '500', color: Colors.textSecondary },
  sub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
  parts: { fontSize: 11, color: '#4B5563', marginTop: 4 },
  gross: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  none: { color: '#B91C1C', fontSize: 12 },
});
