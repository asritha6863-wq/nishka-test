// pt.516 — "Who made the most mistakes": mistake-type tickets by the staff member picked on the ticket, most first.
// 007 / admins see everyone · store directors their stores · store managers their store · other leaders their team.
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

import { TopBar } from '../../components/ui/TopBar';
type Tk = { ticket_id: string; type_name?: string; title?: string; status?: string; at?: string; raised_by?: string };
type Fines = { mistakes: number; warnings_left: number; fines_total: number; month_fines: number; next_fine: number };
type Person = { rank: number; employee_id: string; name: string; designation?: string; store: string; count: number; amount: number; by_type: { code: string; name: string; count: number }[]; tickets: Tk[]; fines?: Fines | null };
type Data = { days: number; scope: { as: string; all: boolean; stores: string[] }; types: { code: string; name: string }[]; stores: string[]; total: number; people: number; unassigned: number; rows: Person[] };

const PERIODS = [7, 30, 90, 365];
const ddmm = (iso?: string) => { if (!iso) return ''; const d = new Date(iso); return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear()}`; };
const SCOPE: Record<string, string> = { admin: 'All stores', director: 'Your stores', manager: 'Your store', team: 'Your team' };

function Chip({ on, label, onPress, id }: { on: boolean; label: string; onPress: () => void; id: string }) {
  return <TouchableOpacity onPress={onPress} style={[s.chip, on && s.chipOn]} testID={id}><Text style={[s.chipTxt, on && { color: '#fff' }]}>{label}</Text></TouchableOpacity>;
}

function PersonCard({ p, i }: { p: Person; i: number }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  return (
    <View style={s.card} testID={`mistakes-row-${i}`}>
      <TouchableOpacity style={s.top} onPress={() => setOpen(!open)} testID={`mistakes-row-toggle-${i}`}>
        <Text style={[s.rank, i < 3 && { backgroundColor: '#FEE2E2', color: '#B91C1C' }]}>{p.rank}</Text>
        <View style={{ flex: 1, minWidth: 0 }}>
          <Text style={s.name} numberOfLines={1}>{p.name || p.employee_id}</Text>
          <Text style={s.meta} numberOfLines={1}>{p.employee_id}{p.designation ? ` · ${p.designation}` : ''} · {p.store || '—'}</Text>
        </View>
        <View style={{ alignItems: 'flex-end' }}>
          <Text style={s.count} testID={`mistakes-count-${i}`}>{p.count}</Text>
          <Text style={s.meta}>mistake{p.count === 1 ? '' : 's'}</Text>
        </View>
        <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={16} color={Colors.textSecondary} />
      </TouchableOpacity>
      <Text style={s.types}>{p.by_type.map((t) => `${t.name} × ${t.count}`).join(' · ')}{p.amount ? ` · AED ${p.amount.toLocaleString('en-AE')}` : ''}</Text>
      {!!p.fines && (
        <Text style={[s.types, { color: p.fines.warnings_left ? '#92400E' : '#B91C1C', fontWeight: '700' }]} testID={`mistakes-fines-${i}`}>
          {p.fines.warnings_left ? `${p.fines.warnings_left} warning${p.fines.warnings_left === 1 ? '' : 's'} left` : `No warnings left · next fine AED ${p.fines.next_fine}`}
          {p.fines.month_fines ? ` · fines this month AED ${p.fines.month_fines}` : ''}
        </Text>
      )}
      {open && p.tickets.map((t) => (
        <TouchableOpacity key={t.ticket_id} style={s.tk} onPress={() => router.push(`/tickets/${t.ticket_id}` as any)} testID={`mistakes-ticket-${t.ticket_id}`}>
          <Text style={s.tkId}>{t.ticket_id} · {ddmm(t.at)}</Text>
          <Text style={s.tkTitle} numberOfLines={1}>{t.title}</Text>
          <Text style={s.meta} numberOfLines={1}>{t.type_name} · raised by {t.raised_by} · {t.status}</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
}

export default function MistakesReportScreen() {
  const [days, setDays] = useState(30);
  const [store, setStore] = useState('');
  const [type, setType] = useState('');
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    setError('');
    try { setData((await api.get('/helpdesk/mistakes-report', { params: { days, store: store || undefined, type_code: type || undefined } })).data); }
    catch (e: any) { setError(e?.response?.data?.detail || 'Could not load the mistakes report'); setData(null); }
    finally { setLoading(false); setRefreshing(false); }
  }, [days, store, type]);
  useEffect(() => { setLoading(true); load(); }, [load]);

  return (
    <SafeAreaView style={s.container} testID="mistakes-screen" edges={['bottom', 'left', 'right']}>
      <TopBar compact title="Mistakes report" />
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.chips} style={{ flexGrow: 0 }}>
        {PERIODS.map((p) => <Chip key={p} on={days === p} label={p === 365 ? '1 year' : `${p} days`} onPress={() => setDays(p)} id={`mistakes-days-${p}`} />)}
      </ScrollView>
      {!!data && (data.stores.length > 1 || data.types.length > 1) && (
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.chips} style={{ flexGrow: 0 }}>
          {data.stores.length > 1 && <Chip on={!store} label="All stores" onPress={() => setStore('')} id="mistakes-store-all" />}
          {data.stores.length > 1 && data.stores.map((b) => <Chip key={b} on={store === b} label={b} onPress={() => setStore(b)} id={`mistakes-store-${b}`} />)}
          <Chip on={!type} label="All types" onPress={() => setType('')} id="mistakes-type-all" />
          {data.types.map((t) => <Chip key={t.code} on={type === t.code} label={t.name.split(' (')[0]} onPress={() => setType(t.code)} id={`mistakes-type-${t.code}`} />)}
        </ScrollView>
      )}
      {loading ? <ActivityIndicator style={{ marginTop: 40 }} color={Colors.primary} /> : error ? <Text style={s.error} testID="mistakes-error">{error}</Text> : data ? (
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 80 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
          <Text style={s.lead} testID="mistakes-scope">{SCOPE[data.scope.as] || 'Your scope'}{data.scope.stores.length ? ` (${data.scope.stores.join(', ')})` : ''} · last {data.days} days · {data.total} mistake ticket{data.total === 1 ? '' : 's'} · {data.people} staff{data.unassigned ? ` · ${data.unassigned} older ticket(s) without a staff member picked` : ''}</Text>
          {data.rows.length === 0 ? <Text style={s.empty} testID="mistakes-empty">No mistake tickets in this period.</Text> : data.rows.map((p, i) => <PersonCard key={p.employee_id} p={p} i={i} />)}
        </ScrollView>
      ) : null}
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 12, paddingVertical: 10 },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  chips: { paddingHorizontal: 16, gap: 8, paddingBottom: 8 },
  chip: { paddingVertical: 7, paddingHorizontal: 14, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { fontSize: 12.5, fontWeight: '600', color: Colors.textSecondary },
  lead: { fontSize: 13, color: Colors.textSecondary, marginBottom: 12 },
  empty: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center', marginTop: 20 },
  error: { margin: 24, fontSize: 14, color: '#B91C1C', textAlign: 'center' },
  card: { backgroundColor: '#fff', borderRadius: 14, padding: 12, borderWidth: 1, borderColor: Colors.border, marginBottom: 10 },
  top: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  rank: { width: 28, height: 28, borderRadius: 14, textAlign: 'center', lineHeight: 28, fontWeight: '800', fontSize: 13, backgroundColor: '#F1F5F9', color: Colors.textPrimary, overflow: 'hidden' },
  name: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  meta: { fontSize: 11.5, color: Colors.textSecondary },
  count: { fontSize: 20, fontWeight: '800', color: '#B91C1C' },
  types: { fontSize: 12, color: Colors.textPrimary, marginTop: 8 },
  tk: { borderTopWidth: 1, borderTopColor: '#F1F5F9', paddingVertical: 8, marginTop: 6 },
  tkId: { fontSize: 11.5, fontWeight: '700', color: Colors.primary },
  tkTitle: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary, marginTop: 2 },
});
