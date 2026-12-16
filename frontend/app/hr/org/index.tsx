import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { HrShell, useHrAccess } from '../../../components/hr/HrShell';
import { Card, INK, MUTED, ROSE } from '../../../components/hr/charts';
import { peopleApi, errText } from '../../../services/hrApi';
import { tr } from '../../../i18n';

type Node = any;

/** Company structure: posts in a tree. Everybody can read it; the HR Manager and Admin change it and place people. */
export default function OrgChart() {
  const me = useHrAccess();
  const manager = !!me && (me.is_admin || me.is_hr_manager);
  const [t, setT] = useState<any>(null);
  const [form, setForm] = useState<any>(null);          // {post_id?, title, department, parent_post_id, seats}
  const [place, setPlace] = useState<any>(null);        // {post_id, q, results}
  const [err, setErr] = useState('');
  const [ok, setOk] = useState('');
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => { try { setErr(''); setT(await peopleApi.tree()); } catch (e) { setErr(errText(e)); } }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const run = async (fn: () => Promise<any>, msg?: string) => { setBusy(true); setErr(''); setOk(''); try { await fn(); if (msg) setOk(msg); await load(); return true; } catch (e) { setErr(errText(e)); return false; } finally { setBusy(false); } };

  const find = async (q: string) => {
    setPlace((p: any) => ({ ...p, q }));
    if (q.trim().length < 2) return setPlace((p: any) => ({ ...p, results: [] }));
    try { const r = await peopleApi.list({ q: q.trim(), status: 'active', page_size: 6 }); setPlace((p: any) => ({ ...p, results: r.items })); } catch { /* ignore */ }
  };

  const Row = ({ n, depth }: { n: Node; depth: number }) => (
    <View>
      <View style={[s.node, { marginLeft: Math.min(depth, 6) * 18 }, !n.active && { opacity: 0.5 }]} testID={`post-${n.title}`}>
        <View style={{ flex: 1 }}>
          <Text style={s.title}>{n.title}{!n.active ? '  (closed)' : ''}</Text>
          <Text style={s.note}>{n.department || 'All departments'} · {n.seats} seat{n.seats === 1 ? '' : 's'}{n.vacant > 0 && n.active ? ` · ${n.vacant} vacant` : ''}</Text>
          {n.occupants.map((o: any) => <Text key={o.assignment_id} style={s.person}>● {o.full_name} <Text style={s.note}>({o.employee_code})</Text></Text>)}
          {n.pending.map((o: any) => <Text key={o.assignment_id} style={s.pending}>◌ {o.full_name} · waiting for approval</Text>)}
        </View>
        {manager && (
          <View style={{ alignItems: 'flex-end', gap: 6 }}>
            {n.active && <TouchableOpacity onPress={() => setPlace({ post_id: n.post_id, title: n.title, q: '', results: [] })} testID={`place-${n.title}`}><Text style={s.link}>{tr("Place a person")}</Text></TouchableOpacity>}
            {n.active && <TouchableOpacity onPress={() => setForm({ title: '', department: '', parent_post_id: n.post_id, seats: '1', parent_title: n.title })} testID={`sub-${n.title}`}><Text style={s.link}>{tr("+ Post below")}</Text></TouchableOpacity>}
            <TouchableOpacity onPress={() => setForm({ post_id: n.post_id, title: n.title, department: n.department || '', parent_post_id: n.parent_post_id, seats: String(n.seats) })}><Text style={s.link}>{tr("Edit")}</Text></TouchableOpacity>
            <TouchableOpacity onPress={() => run(() => peopleApi.postActive(n.post_id, !n.active))}><Text style={s.linkGrey}>{n.active ? 'Close' : 'Reopen'}</Text></TouchableOpacity>
          </View>)}
      </View>
      {n.children.map((c: Node) => <Row key={c.post_id} n={c} depth={depth + 1} />)}
    </View>
  );

  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        <View style={s.head}><View style={{ flex: 1 }}><Text style={s.h1}>{tr("Company structure")}</Text><Text style={s.sub}>{t ? `${t.total_posts} posts · ${t.filled_seats} filled · ${t.vacant_seats} vacant seats` : ''}</Text></View>
          {manager && <TouchableOpacity style={s.btn} onPress={() => setForm({ title: '', department: '', parent_post_id: null, seats: '1' })} testID="post-new"><Text style={s.btnTxt}>{tr("+ New top post")}</Text></TouchableOpacity>}</View>
        {!!err && <Text style={s.err} testID="org-error">{err}</Text>}
        {!!ok && <Text style={s.ok}>{ok}</Text>}

        {form && manager && (
          <Card style={{ marginBottom: 14 }}>
            <Text style={s.cap}>{form.post_id ? 'EDIT POST' : form.parent_title ? `NEW POST BELOW “${form.parent_title}”` : 'NEW TOP POST'}</Text>
            <TextInput style={s.in} placeholder={tr("Post title")} value={form.title} onChangeText={v => setForm({ ...form, title: v })} testID="post-title" />
            <TextInput style={s.in} placeholder={tr("Department (optional)")} autoCapitalize="characters" value={form.department} onChangeText={v => setForm({ ...form, department: v })} />
            <TextInput style={s.in} placeholder={tr("Seats")} keyboardType="number-pad" value={form.seats} onChangeText={v => setForm({ ...form, seats: v.replace(/\D/g, '') })} />
            <View style={s.rowBtns}>
              <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy} testID="post-save" onPress={async () => {
                const body = { title: form.title, department: form.department || null, parent_post_id: form.parent_post_id, seats: parseInt(form.seats || '1', 10) || 1 };
                if (await run(() => (form.post_id ? peopleApi.updatePost(form.post_id, body) : peopleApi.createPost(body)), 'Saved.')) setForm(null);
              }}><Text style={s.btnTxt}>{tr("Save")}</Text></TouchableOpacity>
              <TouchableOpacity onPress={() => setForm(null)}><Text style={s.linkGrey}>{tr("Cancel")}</Text></TouchableOpacity>
            </View>
          </Card>)}

        {place && manager && (
          <Card style={{ marginBottom: 14 }}>
            <Text style={s.cap}>{tr("PLACE A PERSON IN “")}{place.title}”</Text>
            <TextInput style={s.in} placeholder={tr("Search by name or code")} value={place.q} onChangeText={find} testID="place-search" />
            {(place.results || []).map((r: any) => (
              <TouchableOpacity key={r.employee_code} style={s.res} disabled={busy} testID={`pick-${r.employee_code}`}
                onPress={async () => { if (await run(() => peopleApi.assign({ post_id: place.post_id, employee_code: r.employee_code }), `${r.full_name} was proposed. The manager of the post will be asked to approve.`)) setPlace(null); }}>
                <Text style={s.person}>{r.full_name}</Text><Text style={s.note}>{r.employee_code} · {r.department}</Text></TouchableOpacity>))}
            <TouchableOpacity onPress={() => setPlace(null)}><Text style={s.linkGrey}>{tr("Cancel")}</Text></TouchableOpacity>
          </Card>)}

        {!t && !err && <ActivityIndicator color={ROSE} style={{ marginTop: 30 }} />}
        {t && t.roots.length === 0 && <Text style={tr(s.empty)}>{tr("No posts yet.")}{manager ? ' Start with the top post.' : ''}</Text>}
        {t && t.roots.map((n: Node) => <Row key={n.post_id} n={n} depth={0} />)}
      </ScrollView>
    </HrShell>
  );
}

const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 100, maxWidth: 900, width: '100%', alignSelf: 'center' }, head: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 14 },
  h1: { fontSize: 24, fontWeight: '800', color: INK }, sub: { color: MUTED, marginTop: 3 }, cap: { fontSize: 11.5, fontWeight: '800', color: INK, letterSpacing: 0.8, marginBottom: 6 },
  node: { flexDirection: 'row', gap: 10, backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#efe6e9', borderLeftWidth: 4, borderLeftColor: ROSE, padding: 12, marginBottom: 8 },
  title: { fontSize: 15, fontWeight: '800', color: INK }, note: { fontSize: 12, color: MUTED, marginTop: 2 }, person: { fontSize: 13, color: INK, marginTop: 4, fontWeight: '600' }, pending: { fontSize: 12, color: '#F57C00', marginTop: 4 },
  link: { paddingVertical: 8, color: ROSE, fontWeight: '800', fontSize: 12 }, linkGrey: { color: MUTED, fontWeight: '700', fontSize: 12 }, btn: { backgroundColor: ROSE, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 10 }, btnTxt: { color: '#fff', fontWeight: '800' }, dim: { opacity: 0.6 },
  in: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 10, fontSize: 14, color: INK, backgroundColor: '#fff', marginTop: 8 }, rowBtns: { flexDirection: 'row', alignItems: 'center', gap: 16, marginTop: 12 },
  res: { paddingVertical: 9, borderBottomWidth: 1, borderBottomColor: '#f4ecee' }, err: { color: '#C62828', fontWeight: '700', marginBottom: 10 }, ok: { color: '#2E7D32', fontWeight: '700', marginBottom: 10 }, empty: { color: MUTED, textAlign: 'center', marginTop: 30 },
});
