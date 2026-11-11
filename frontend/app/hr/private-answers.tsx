import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, ScrollView, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { confirmDialog } from '../../utils/dialog';

const dmy = (s?: string) => { const d = s ? new Date(s) : null; return d && !isNaN(d.getTime()) ? `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear()}` : ''; };

function Answer({ r, i }: { r: any; i: number }) {
  const [open, setOpen] = useState(false);
  return (
    <View style={st.card} testID={`pa-response-${i}`}>
      <TouchableOpacity style={st.row} onPress={() => setOpen(!open)} testID={`pa-toggle-${i}`}>
        <View style={{ flex: 1 }}>
          <Text style={st.name}>{r.employee_name || r.employee_id}</Text>
          <Text style={st.sub}>{r.employee_id} · {r.branch_id || '—'}{r.submitted_at ? ` · ${dmy(r.submitted_at)}` : ''}</Text>
        </View>
        <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={18} color={Colors.textSecondary} />
      </TouchableOpacity>
      {open && r.answers.map((a: any, k: number) => (
        <View key={k} style={st.qa}><Text style={st.q}>{k + 1}. {a.question}</Text><Text style={st.a}>{a.answer || '—'}</Text></View>
      ))}
      {open && !!r.comments && <View style={st.qa}><Text style={st.q}>Comments</Text><Text style={st.a}>{r.comments}</Text></View>}
    </View>
  );
}

// pt.509 — the owner (007) reads sealed answers, then deletes them for good
export default function PrivateAnswersScreen() {
  const router = useRouter();
  const [seals, setSeals] = useState<any[] | null>(null);
  const [data, setData] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  const load = useCallback(async () => {
    try {
      const l = (await api.get('/forms/private-answers')).data || [];
      setSeals(l);
      setData(l.length ? (await api.get(`/forms/private-answers/${l[0].seal_id}`)).data : null);
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load'); setSeals([]); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const remove = async () => {
    if (!data || !(await confirmDialog('Delete these answers?', `All ${data.count} answers to "${data.title}" will be deleted for good. Nobody can read them afterwards.`, 'Delete'))) return;
    setBusy(true);
    try { await api.post(`/forms/private-answers/${data.seal_id}/delete`); await load(); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not delete'); } finally { setBusy(false); }
  };

  return (
    <SafeAreaView style={st.safe} edges={['top']} testID="private-answers-screen">
      <View style={st.header}><BackButton testID="pa-back" /><Text style={st.title}>Private answers</Text><View style={{ width: 40 }} /></View>
      {seals === null ? <ActivityIndicator style={{ marginTop: 40 }} color={Colors.primary} /> : (
        <ScrollView contentContainerStyle={{ padding: 16, gap: 10, paddingBottom: 40 }}>
          {!!err && <Text style={st.err} testID="pa-error">{err}</Text>}
          {!data ? <Text style={st.empty} testID="pa-empty">No private answers. Everything has been deleted.</Text> : <>
            <View style={st.lock}><Ionicons name="lock-closed" size={14} color="#1F2937" /><Text style={st.lockTxt}>Only you can read these. HR and managers cannot see them.</Text></View>
            <Text style={st.form} testID="pa-form-title">{data.title}</Text>
            <Text style={st.sub} testID="pa-count">{data.count} answer{data.count === 1 ? '' : 's'} · tap a name to read</Text>
            {data.responses.map((r: any, i: number) => <Answer key={r.employee_id || i} r={r} i={i} />)}
            <TouchableOpacity style={[st.del, busy && { opacity: 0.6 }]} onPress={remove} disabled={busy} testID="pa-delete-btn">
              <Ionicons name="trash-outline" size={16} color="#fff" /><Text style={st.delTxt}>{busy ? 'Deleting…' : `Delete all ${data.count} answers`}</Text>
            </TouchableOpacity>
          </>}
          {!data && <TouchableOpacity onPress={() => router.back()} testID="pa-done"><Text style={st.link}>Back to home</Text></TouchableOpacity>}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const st = StyleSheet.create({
  safe: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 12, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { fontSize: 17, fontWeight: '800', color: Colors.textPrimary },
  lock: { flexDirection: 'row', gap: 8, alignItems: 'center', backgroundColor: '#F3F4F6', borderRadius: 10, padding: 10 },
  lockTxt: { fontSize: 12, color: '#1F2937', flex: 1 },
  form: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary, marginTop: 4 },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, padding: 12, gap: 8 },
  row: { flexDirection: 'row', alignItems: 'center' },
  name: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  sub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  qa: { borderTopWidth: 1, borderTopColor: Colors.border, paddingTop: 8 },
  q: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary },
  a: { fontSize: 13.5, color: Colors.textPrimary, marginTop: 3 },
  del: { flexDirection: 'row', gap: 8, alignItems: 'center', justifyContent: 'center', backgroundColor: '#B91C1C', borderRadius: 12, paddingVertical: 13, marginTop: 8 },
  delTxt: { color: '#fff', fontWeight: '800', fontSize: 14 },
  empty: { fontSize: 14, color: Colors.textSecondary, textAlign: 'center', marginTop: 30 },
  err: { color: '#B91C1C', fontSize: 13 },
  link: { color: Colors.primary, fontWeight: '700', textAlign: 'center', marginTop: 10 },
});
