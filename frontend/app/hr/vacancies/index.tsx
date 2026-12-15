import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, SafeAreaView, ActivityIndicator, RefreshControl } from 'react-native';
import { useRouter, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { HrShell } from '../../../components/hr/HrShell';
import { Colors } from '../../../constants/Colors';
import { BackButton } from '../../../components/BackButton';
import { hrApi, HrAccess, STATUS_COLOR, STATUS_LABEL, errText } from '../../../services/hrApi';
import { tr } from '../../../i18n';

const TABS = ['all', 'draft', 'ic_review', 'chairman_review', 'returned', 'approved', 'rejected', 'cancelled'];

export default function VacancyList() {
  const router = useRouter();
  const [me, setMe] = useState<HrAccess | null>(null);
  const url = useLocalSearchParams<{ status?: string; q?: string }>();
  const [tab, setTab] = useState(url.status && TABS.includes(String(url.status)) ? String(url.status) : 'all');
  const [q, setQ] = useState(String(url.q || ''));
  const [mine, setMine] = useState(false);
  const [data, setData] = useState<any>({ items: [], total: 0, counts: {} });
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState('');

  const load = useCallback(async (p = 1, t = tab, query = q, m = mine) => {
    try {
      setErr('');
      const params: any = { page: p, page_size: 20 };
      if (t !== 'all') params.status = t;
      if (query.trim()) params.q = query.trim();
      if (m) params.mine = true;
      setData(await hrApi.vacancies(params));
      setPage(p);
    } catch (e) { setErr(errText(e)); } finally { setLoading(false); }
  }, [tab, q, mine]);

  useFocusEffect(useCallback(() => { hrApi.me().then(setMe).catch(() => {}); load(1); }, [load]));

  const canRaise = !!me && (me.is_admin || me.departments_headed.length > 0);
  const pages = Math.max(1, Math.ceil((data.total || 0) / 20));

  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.scroll} refreshControl={<RefreshControl refreshing={false} onRefresh={() => load(page)} />}>
        <View style={s.header}>
          <BackButton />
          <Text style={s.title}>{tr("Vacancy requests")}</Text>
          {canRaise && <TouchableOpacity style={s.newBtn} onPress={() => router.push('/hr/vacancies/new' as any)} testID="vac-new"><Text style={s.newTxt}>{tr("+ New")}</Text></TouchableOpacity>}
        </View>
        <TextInput style={s.search} placeholder={tr("Search title, code, department, person")} value={q} onChangeText={setQ}
          onSubmitEditing={() => load(1)} returnKeyType="search" testID="vac-search" />
        <View style={s.rowWrap}>
          <TouchableOpacity style={[s.chip, mine && s.chipOn]} onPress={() => { setMine(!mine); load(1, tab, q, !mine); }}>
            <Text style={[s.chipTxt, mine && s.chipTxtOn]}>{tr("Raised by me")}</Text>
          </TouchableOpacity>
        </View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 10 }}>
          {TABS.map(t => {
            const n = t === 'all' ? Object.values<number>(data.counts || {}).reduce((a, b) => a + b, 0) : (data.counts || {})[t] || 0;
            return (
              <TouchableOpacity key={t} style={[s.chip, tab === t && s.chipOn]} onPress={() => { setTab(t); load(1, t); }} testID={`vac-tab-${t}`}>
                <Text style={[s.chipTxt, tab === t && s.chipTxtOn]}>{t === 'all' ? 'All' : STATUS_LABEL[t]} {n ? `(${n})` : ''}</Text>
              </TouchableOpacity>
            );
          })}
        </ScrollView>
        {loading && <ActivityIndicator color={Colors.primary} style={{ marginTop: 30 }} />}
        {!!err && <Text style={s.err}>{err}</Text>}
        {!loading && !err && data.items.length === 0 && <Text style={tr(s.empty)}>{tr("No requests found.")}</Text>}
        {data.items.map((v: any) => (
          <TouchableOpacity key={v.vacancy_id} style={s.card} onPress={() => router.push(`/hr/vacancies/${v.vacancy_id}` as any)} testID={`vac-${v.job_code}`}>
            <View style={{ flex: 1 }}>
              <Text style={s.code}>{v.job_code}</Text>
              <Text style={s.cardTitle}>{v.title}</Text>
              <Text style={s.sub}>{v.department} · {v.headcount} {v.headcount === 1 ? 'person' : 'people'} · by {v.requested_by_name}</Text>
            </View>
            <View style={[s.badge, { backgroundColor: (STATUS_COLOR[v.status] || '#999') + '22' }]}>
              <Text style={[s.badgeTxt, { color: STATUS_COLOR[v.status] || '#999' }]}>{STATUS_LABEL[v.status] || v.status}</Text>
            </View>
          </TouchableOpacity>
        ))}
        {pages > 1 && (
          <View style={s.pager}>
            <TouchableOpacity disabled={page <= 1} onPress={() => load(page - 1)}><Text style={[s.pgTxt, page <= 1 && { opacity: 0.3 }]}>{tr("‹ Previous")}</Text></TouchableOpacity>
            <Text style={s.sub}>{tr("Page")} {page} of {pages}</Text>
            <TouchableOpacity disabled={page >= pages} onPress={() => load(page + 1)}><Text style={[s.pgTxt, page >= pages && { opacity: 0.3 }]}>{tr("Next ›")}</Text></TouchableOpacity>
          </View>
        )}
      </ScrollView>
    </HrShell>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  scroll: { padding: 16, paddingBottom: 80, maxWidth: 820, width: '100%', alignSelf: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 12 },
  title: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary, flex: 1 },
  newBtn: { backgroundColor: Colors.primary, paddingHorizontal: 14, paddingVertical: 8, borderRadius: 8 },
  newTxt: { color: '#fff', fontWeight: '700' },
  search: { backgroundColor: '#fff', borderRadius: 8, borderWidth: 1, borderColor: Colors.border, padding: 10, marginBottom: 10 },
  rowWrap: { flexDirection: 'row', flexWrap: 'wrap', marginBottom: 8 },
  chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 12, paddingVertical: 7, borderRadius: 16, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff', marginRight: 8 },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { color: Colors.textPrimary, fontSize: 13 },
  chipTxtOn: { color: '#fff', fontWeight: '600' },
  card: { flexDirection: 'row', alignItems: 'center', backgroundColor: '#fff', borderRadius: 10, padding: 12, marginBottom: 8, borderWidth: 1, borderColor: Colors.border, gap: 8 },
  code: { fontSize: 11.5, color: Colors.textSecondary, fontWeight: '600' },
  cardTitle: { fontSize: 16, fontWeight: '600', color: Colors.textPrimary },
  sub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  badge: { paddingHorizontal: 8, paddingVertical: 4, borderRadius: 10, maxWidth: 130 },
  badgeTxt: { fontSize: 11.5, fontWeight: '700', textAlign: 'center' },
  err: { color: Colors.error, marginVertical: 12 },
  empty: { color: Colors.textSecondary, textAlign: 'center', marginTop: 30 },
  pager: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 12 },
  pgTxt: { color: Colors.primary, fontWeight: '600' },
});
