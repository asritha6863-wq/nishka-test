import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, SafeAreaView, ActivityIndicator } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';
import * as Clipboard from 'expo-clipboard';
import { HrShell } from '../../../components/hr/HrShell';
import { Colors } from '../../../constants/Colors';
import { BackButton } from '../../../components/BackButton';
import { hrApi, errText } from '../../../services/hrApi';
import { showAlert } from '../../../utils/dialog';
import { tr } from '../../../i18n';

export default function OpenJobs() {
  const router = useRouter();
  const [items, setItems] = useState<any[]>([]);
  const [q, setQ] = useState('');
  const [err, setErr] = useState('');
  const [loading, setLoading] = useState(true);
  const load = useCallback(async (query = q) => {
    try { setErr(''); setItems((await hrApi.jobs({ q: query || undefined })).items); } catch (e) { setErr(errText(e)); } finally { setLoading(false); }
  }, [q]);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  // the company's careers site when the server has one set (CAREERS_SITE_URL), else this app's own apply page
  const applyLink = (j: any) => j.public_url || `${typeof window !== 'undefined' && window.location ? window.location.origin : ''}/apply/${j.apply_slug}`;
  const STATUS: Record<string, string> = { ready: 'READY TO PUBLISH', open: 'ON THE CAREERS SITE', closed: 'CLOSED', filled: 'FILLED' };

  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.scroll}>
        <View style={s.header}><BackButton /><Text style={s.title}>{tr("Jobs")}</Text></View>
        <TextInput style={s.search} placeholder={tr("Search title, code, department")} value={q} onChangeText={setQ} onSubmitEditing={() => load(q)} returnKeyType="search" />
        {loading && <ActivityIndicator color={Colors.primary} />}
        {!!err && <Text style={s.err}>{err}</Text>}
        {!loading && !err && items.length === 0 && <Text style={tr(s.empty)}>{tr("No jobs yet. A job opens when a vacancy request is approved.")}</Text>}
        {items.map(j => (
          <TouchableOpacity key={j.job_id} style={s.card} onPress={() => router.push(`/hr/jobs/${j.job_id}` as any)} testID={`job-${j.job_code}`}>
            <Text style={[s.code, j.status === 'ready' && s.ready]} testID={`job-status-${j.job_code}`}>{j.job_code} · {tr(STATUS[j.status] || String(j.status).toUpperCase())}</Text>
            <Text style={s.cardTitle}>{j.title}</Text>
            <Text style={s.sub}>{j.department} · {j.location || '-'} · {j.openings} opening{j.openings === 1 ? '' : 's'}</Text>
            <Text style={s.sub}>{tr("Interviews:")} {(j.interview_levels || []).join(' → ').replace(/_/g, ' ')}</Text>
            {j.status === 'ready' ? (
              <Text style={[s.linkTxt, { marginTop: 10 }]}>{tr("Check the job description and publish it")} →</Text>
            ) : (
              <TouchableOpacity style={s.link} onPress={async () => { await Clipboard.setStringAsync(applyLink(j)); showAlert('Copied', 'The apply link is copied.'); }}>
                <Text style={s.linkTxt}>{tr("Copy apply link")}</Text>
              </TouchableOpacity>
            )}
          </TouchableOpacity>
        ))}
      </ScrollView>
    </HrShell>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  scroll: { padding: 16, paddingBottom: 80, maxWidth: 780, width: '100%', alignSelf: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 12 },
  title: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary },
  search: { backgroundColor: '#fff', borderRadius: 8, borderWidth: 1, borderColor: Colors.border, padding: 10, marginBottom: 12 },
  card: { backgroundColor: '#fff', borderRadius: 10, padding: 12, marginBottom: 10, borderWidth: 1, borderColor: Colors.border },
  code: { fontSize: 11.5, color: Colors.textSecondary, fontWeight: '700' }, ready: { color: '#B45309' }, cardTitle: { fontSize: 17, fontWeight: '700', color: Colors.textPrimary, marginVertical: 2 },
  sub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  link: { paddingVertical: 8, marginTop: 10, alignSelf: 'flex-start' }, linkTxt: { color: Colors.primary, fontWeight: '700' },
  err: { color: Colors.error }, empty: { color: Colors.textSecondary, textAlign: 'center', marginTop: 30 },
});
