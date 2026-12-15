import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, SafeAreaView, ActivityIndicator } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';
import { HrShell } from '../../components/hr/HrShell';
import { Colors } from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { recruitApi, errText } from '../../services/hrApi';
import { tr } from '../../i18n';

/** People kept for future jobs. Search looks inside the CV text too (a skill, a tool, a place). */
export default function TalentPool() {
  const router = useRouter();
  const [q, setQ] = useState('');
  const [data, setData] = useState<any>({ items: [], total: 0 });
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState('');
  const load = useCallback(async (p = 1, query = q) => {
    try { setErr(''); setData(await recruitApi.talentPool({ q: query || undefined, page: p, page_size: 20 })); setPage(p); } catch (e) { setErr(errText(e)); } finally { setLoading(false); }
  }, [q]);
  useFocusEffect(useCallback(() => { load(1); }, [load]));
  const pages = Math.max(1, Math.ceil((data.total || 0) / 20));
  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.scroll}>
        <View style={s.header}><BackButton /><Text style={s.title}>{tr("Talent pool")}</Text></View>
        <Text style={tr(s.hint)}>{tr("CVs kept for future jobs. When a new vacancy is approved, these are matched against it automatically.")}</Text>
        <TextInput style={s.search} placeholder={tr("Search name, email or a skill in the CV")} value={q} onChangeText={setQ} onSubmitEditing={() => load(1)} returnKeyType="search" testID="tp-search" />
        {loading && <ActivityIndicator color={Colors.primary} />}
        {!!err && <Text style={s.err}>{err}</Text>}
        {!loading && data.items.length === 0 && <Text style={tr(s.empty)}>{tr("Nobody in the talent pool yet. Open a candidate and choose “Keep in talent pool”.")}</Text>}
        <Text style={s.sub}>{data.total} {data.total === 1 ? 'person' : 'people'}</Text>
        {data.items.map((c: any) => (
          <TouchableOpacity key={c.candidate_id} style={s.card} onPress={() => router.push(`/hr/candidates/${c.candidate_id}` as any)}>
            <View style={{ flex: 1 }}><Text style={s.name}>{c.full_name}</Text><Text style={s.sub}>{c.email}</Text><Text style={s.sub}>{c.job_title ? `Applied: ${c.job_title}` : 'Uploaded to the CV bank'}</Text></View>
            <Text style={s.chev}>{'>'}</Text>
          </TouchableOpacity>
        ))}
        {pages > 1 && <View style={s.pager}>
          <TouchableOpacity disabled={page <= 1} onPress={() => load(page - 1)}><Text style={[s.pg, page <= 1 && { opacity: 0.3 }]}>{tr("‹ Previous")}</Text></TouchableOpacity>
          <Text style={s.sub}>{tr("Page")} {page} of {pages}</Text>
          <TouchableOpacity disabled={page >= pages} onPress={() => load(page + 1)}><Text style={[s.pg, page >= pages && { opacity: 0.3 }]}>{tr("Next ›")}</Text></TouchableOpacity></View>}
      </ScrollView>
    </HrShell>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background }, scroll: { padding: 16, paddingBottom: 80, maxWidth: 780, width: '100%', alignSelf: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 8 }, title: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary },
  hint: { color: Colors.textSecondary, fontSize: 13, marginBottom: 10 }, search: { backgroundColor: '#fff', borderRadius: 8, borderWidth: 1, borderColor: Colors.border, padding: 10, marginBottom: 10 },
  card: { flexDirection: 'row', alignItems: 'center', backgroundColor: '#fff', borderRadius: 10, padding: 12, marginTop: 8, borderWidth: 1, borderColor: Colors.border },
  name: { fontSize: 15, fontWeight: '600', color: Colors.textPrimary }, sub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 }, chev: { color: Colors.textSecondary, fontSize: 18 },
  pager: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 12 }, pg: { color: Colors.primary, fontWeight: '600' },
  err: { color: Colors.error }, empty: { color: Colors.textSecondary, textAlign: 'center', marginTop: 24 },
});
